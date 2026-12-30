"""Polling of the wall display."""

from __future__ import annotations

import asyncio
import copy
from dataclasses import dataclass, field, replace
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    DeviceInfo,
    WakeSensor,
    WallDisplayAuthError,
    WallDisplayClient,
    WallDisplayError,
    WallDisplayUnsupportedError,
)
from .const import (
    CONF_TYPE,
    DOMAIN,
    FREE_SPACE_RESERVE,
    RETRY_INTERVAL,
    TYPE_GROUP,
    UNAVAILABLE_AFTER_FAILURES,
    UPDATE_INTERVAL,
)
from .speaker import Speaker, owns

_LOGGER = logging.getLogger(__name__)

# Screen settings that are on or off with a timeout, and the timeout used when
# one is turned on and no other is known. The Wall Display X2i sets the
# timeout to 0 while the setting is off and refuses to turn it on with 0, so
# both are always written together: a timeout turns the setting on, and
# turning it on brings the last known timeout.
TIMED_SCREEN_SETTINGS: dict[tuple[str, ...], int] = {
    ("brightness", "auto_dim"): 30,
    ("brightness", "auto_off"): 60,
}

# Seconds to wait after a clip was uploaded or deleted before the cache
# sensors are read again; several changes in a row cost one request.
CACHE_STATS_COOLDOWN = 5.0


@dataclass(slots=True)
class DisplayState:
    """What the integration knows about the display."""

    wake_screen: bool | None
    media_status: dict[str, Any]
    device: DeviceInfo | None = None
    ui_config: dict[str, Any] = field(default_factory=dict)
    cpu_temperature: float | None = None
    cache_clips: int = 0
    cache_bytes: int = 0


@dataclass(slots=True)
class RuntimeData:
    """Objects shared by the platforms of one entry."""

    client: WallDisplayClient
    device: DeviceInfo
    coordinator: WallDisplayCoordinator
    speaker: Speaker


type WallDisplayConfigEntry = ConfigEntry[RuntimeData]


def is_group(entry: ConfigEntry[Any]) -> bool:
    """Return whether the entry is a speaker group instead of a display."""
    return entry.data.get(CONF_TYPE) == TYPE_GROUP


class DeviceChangedError(Exception):
    """Another device, or one without the password, answers at the address."""

    def __init__(self, key: str, placeholders: dict[str, str]) -> None:
        """Remember the translation key and its placeholders."""
        super().__init__(key)
        self.key = key
        self.placeholders = placeholders


def check_device(entry: ConfigEntry[Any], device: DeviceInfo) -> None:
    """Raise DeviceChangedError unless the device at the address is the configured one.

    Checked before anything is sent: a device with another MAC is a different
    display, and a device that no longer asks for the stored password may be
    another device that took over the address.
    """
    host = str(entry.data[CONF_HOST])
    if entry.unique_id and device.mac != entry.unique_id:
        raise DeviceChangedError("wrong_device", {"host": host, "mac": device.mac})
    if entry.data.get(CONF_PASSWORD) and not device.auth_enabled:
        raise DeviceChangedError("auth_disabled", {"host": host})


def device_issue_id(entry: ConfigEntry[Any]) -> str:
    """Return the id of the repair issue for a changed device at the address."""
    return f"device_changed_{entry.entry_id}"


def unsupported_issue_id(entry: ConfigEntry[Any]) -> str:
    """Return the id of the repair issue for an incompatible firmware."""
    return f"unsupported_firmware_{entry.entry_id}"


def storage_issue_id(entry: ConfigEntry[Any]) -> str:
    """Return the id of the repair issue for a display that is almost full."""
    return f"storage_full_{entry.entry_id}"


@callback
def async_create_device_issue(
    hass: HomeAssistant, entry: ConfigEntry[Any], err: DeviceChangedError
) -> None:
    """Tell the user that nothing is sent to the device at the address."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        device_issue_id(entry),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=err.key,
        translation_placeholders={"title": entry.title, **err.placeholders},
    )


class WallDisplayCoordinator(DataUpdateCoordinator[DisplayState]):
    """Read the display's status and settings every 10 minutes.

    A single failed poll keeps the last values and is repeated after a minute;
    only several failed polls in a row make the entities unavailable.
    """

    config_entry: WallDisplayConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WallDisplayConfigEntry,
        client: WallDisplayClient,
        speaker: Speaker,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.speaker = speaker
        # The sensor that wakes the screen: motion (Wall Display XL), proximity
        # (Wall Display X2i) or none (Wall Display). The first poll finds out,
        # later polls never change it.
        self.wake_sensor: WakeSensor | None = None
        # Set while the CPU temperature sensor is enabled (it is not by
        # default). Known from the registry on a restart, so the first poll
        # reads it; a new entry starts it when the sensor is added.
        self._read_cpu_temperature = _cpu_sensor_enabled(hass, entry)
        self._wake_sensor_asked = False
        self._failures = 0
        # Bytes the clip needed that found the storage full
        self.storage_needed = 0
        # Screen settings are written as whole sections: one write at a time
        self._ui_lock = asyncio.Lock()
        # Last timeout above 0 of each timed screen setting
        self._timeouts = dict(TIMED_SCREEN_SETTINGS)
        self._cache_stats = Debouncer(
            hass,
            _LOGGER,
            cooldown=CACHE_STATS_COOLDOWN,
            immediate=False,
            function=self._async_refresh_cache_stats,
            background=True,
        )

    async def async_shutdown(self) -> None:
        """Stop the pending cache statistics as well."""
        await super().async_shutdown()
        self._cache_stats.async_shutdown()

    async def _async_update_data(self) -> DisplayState:
        try:
            state = await self._async_read()
        except DeviceChangedError as err:
            # Not a hiccup: the last values would be those of another device
            self.update_interval = RETRY_INTERVAL
            async_create_device_issue(self.hass, self.config_entry, err)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key=err.key,
                translation_placeholders=err.placeholders,
            ) from err
        except WallDisplayError as err:
            self._failures += 1
            self.update_interval = RETRY_INTERVAL
            if self.data is None or self._failures >= UNAVAILABLE_AFTER_FAILURES:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="update_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
            _LOGGER.debug("Poll %s failed, keeping the last values: %s", self._failures, err)
            return self.data
        self._failures = 0
        self.update_interval = UPDATE_INTERVAL
        ir.async_delete_issue(self.hass, DOMAIN, device_issue_id(self.config_entry))
        free = state.device.fs_free if state.device else None
        if free is not None and free - self.storage_needed >= FREE_SPACE_RESERVE:
            ir.async_delete_issue(self.hass, DOMAIN, storage_issue_id(self.config_entry))
        self._update_firmware(state.device)
        return state

    @callback
    def _update_firmware(self, device: DeviceInfo | None) -> None:
        """Show a firmware update on the device page without a reload."""
        if device is None or not device.firmware:
            return
        registry = dr.async_get(self.hass)
        entry = registry.async_get_device_by_identifier(
            (DOMAIN, device.mac), self.config_entry.entry_id
        )
        if entry is not None and entry.sw_version != device.firmware:
            registry.async_update_device(entry.id, sw_version=device.firmware)

    async def _async_read(self) -> DisplayState:
        try:
            device = await self.client.get_device_info()
            check_device(self.config_entry, device)
            wake_config = await self._async_wake_config()
            media = await self.client.get_media_status()
            ui_config = await self.client.get_ui_config()
            self._remember_timeouts(ui_config)
            ours = [i for i in await self.client.list_media() if owns(i.filename, self.speaker.tag)]
            cpu_temperature = await self._async_cpu_temperature()
        except WallDisplayAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        wake = wake_config.get("wake_screen")
        return DisplayState(
            wake_screen=wake if isinstance(wake, bool) else None,
            media_status=media,
            device=device,
            ui_config=ui_config,
            cpu_temperature=cpu_temperature,
            cache_clips=len(ours),
            cache_bytes=sum(i.size for i in ours),
        )

    async def _async_wake_config(self) -> dict[str, Any]:
        """Read the configuration of the sensor that wakes the screen.

        Only the first poll decides which sensor there is, by asking for each
        in turn. If the display later answers that it has none, the poll fails
        like any other and the switch keeps its value.
        """
        if self.wake_sensor is not None:
            return await self.client.get_wake_config(self.wake_sensor)
        if self._wake_sensor_asked:  # on an earlier poll, and there is none
            return {}
        for sensor in WakeSensor:
            try:
                config = await self.client.get_wake_config(sensor)
            except WallDisplayUnsupportedError:
                continue
            self.wake_sensor = sensor
            return config
        _LOGGER.debug("The display has no sensor that wakes the screen")
        self._wake_sensor_asked = True
        return {}

    async def _async_cpu_temperature(self) -> float | None:
        """Read the CPU temperature, only for an enabled sensor; failing is no error.

        The sensor is disabled by default, and the method is missing on some
        firmware: neither may cost a request or make the display unavailable.
        """
        if not self._read_cpu_temperature:
            return None
        try:
            return await self.client.get_cpu_temperature()
        except WallDisplayAuthError:
            raise
        except WallDisplayError as err:
            _LOGGER.debug("CPU temperature not available: %s", err)
            return None

    async def async_start_cpu_temperature(self) -> None:
        """Read the CPU temperature from now on, the first time at once.

        Called by the sensor when Home Assistant adds it, which it only does
        for an enabled sensor. That happens after the first poll, so without
        this read a new entry would show no value until the next poll.
        """
        self._read_cpu_temperature = True
        if self.data is None or self.data.cpu_temperature is not None:
            return
        try:
            value = await self._async_cpu_temperature()
        except WallDisplayAuthError:
            # The next poll reports it and starts re-authentication
            return
        if value is not None:
            self.async_set_updated_data(replace(self.data, cpu_temperature=value))

    @callback
    def stop_cpu_temperature(self) -> None:
        """Stop reading the CPU temperature (the sensor was disabled or removed)."""
        self._read_cpu_temperature = False

    async def async_set_ui(self, path: tuple[str, ...], value: Any) -> None:
        """Set one screen setting (path of at least two keys), only if it changes.

        Reads the current configuration first and sends the whole top-level
        section, as the display's web interface does. Every write makes the
        official integration for the display reload for a moment. A timed
        setting gets its switch and timeout together (TIMED_SCREEN_SETTINGS).
        """
        async with self._ui_lock:
            config = await self.client.get_ui_config()
            self._remember_timeouts(config)
            section = copy.deepcopy(config.get(path[0]))
            node = section = section if isinstance(section, dict) else {}
            for key in path[1:-1]:
                node = node.setdefault(key, {})
            before = dict(node)
            node[path[-1]] = value
            if path[:-1] in TIMED_SCREEN_SETTINGS:
                if path[-1] == "timeout":
                    node["enable"] = True
                elif path[-1] == "enable" and value and not node.get("timeout"):
                    node["timeout"] = self._timeouts[path[:-1]]
            if node == before:
                return
            await self.client.set_ui_config({path[0]: section})
            config[path[0]] = section
            self.async_set_updated_data(_replace_ui(self.data, config))

    def _remember_timeouts(self, config: dict[str, Any]) -> None:
        """Keep the timeouts above 0, to turn a setting on with them later."""
        for path in TIMED_SCREEN_SETTINGS:
            timeout = _lookup(config, (*path, "timeout"))
            if type(timeout) is int and timeout > 0:
                self._timeouts[path] = timeout

    async def async_request_cache_stats(self) -> None:
        """Read the cache sensors again soon, without a full poll."""
        await self._cache_stats.async_call()

    async def _async_refresh_cache_stats(self) -> None:
        """Count this integration's clips on the display (one request)."""
        if self.data is None or not self.last_update_success:
            return
        try:
            items = await self.client.list_media()
        except WallDisplayError as err:
            _LOGGER.debug("Cache statistics not updated: %s", err)
            return
        ours = [i for i in items if owns(i.filename, self.speaker.tag)]
        self.async_set_updated_data(
            replace(self.data, cache_clips=len(ours), cache_bytes=sum(i.size for i in ours))
        )


def ui_value(state: DisplayState, path: tuple[str, ...]) -> Any:
    """Return a value of the screen configuration, None if missing."""
    return _lookup(state.ui_config, path)


def _lookup(config: dict[str, Any], path: tuple[str, ...]) -> Any:
    """Return the value at the path of nested sections, None if missing."""
    node: Any = config
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _cpu_sensor_enabled(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """Return whether the entry's CPU temperature sensor exists and is enabled."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}_cpu_temperature")
    entity = registry.async_get(entity_id) if entity_id else None
    return entity is not None and not entity.disabled


def _replace_ui(state: DisplayState, config: dict[str, Any]) -> DisplayState:
    new = copy.copy(state)
    new.ui_config = config
    return new
