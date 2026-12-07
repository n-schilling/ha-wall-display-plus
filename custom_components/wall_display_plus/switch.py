"""Switches: motion or proximity wakes the screen, and the on/off screen settings."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import WakeSensor, WallDisplayError
from .coordinator import WallDisplayConfigEntry, ui_value
from .entity import WallDisplayEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class ScreenSwitchDescription(SwitchEntityDescription):
    """An on/off value in the display's screen configuration (Ui.GetConfig)."""

    path: tuple[str, ...]


SCREEN_SWITCHES: tuple[ScreenSwitchDescription, ...] = (
    ScreenSwitchDescription(key="dim_screen", path=("brightness", "auto_dim", "enable")),
    ScreenSwitchDescription(key="turn_screen_off", path=("brightness", "auto_off", "enable")),
    ScreenSwitchDescription(key="screen_saver", path=("screen_saver", "enable")),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WallDisplayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    entities: list[SwitchEntity] = [
        ScreenSwitch(entry, description) for description in SCREEN_SWITCHES
    ]
    if (sensor := entry.runtime_data.coordinator.wake_sensor) is not None:
        entities.append(WakesScreenSwitch(entry, sensor))
    async_add_entities(entities)


# The switch is named after what the sensor reacts to
WAKE_SWITCH_KEYS = {
    WakeSensor.MOTION: "motion_wakes_screen",
    WakeSensor.PROXIMITY: "proximity_wakes_screen",
}


class WakesScreenSwitch(WallDisplayEntity, SwitchEntity):
    """Whether motion or someone coming close to the display wakes the screen.

    Only for a display with such a sensor. Touch always wakes it. The value
    is written only when it really changes: every write makes the official
    integration for the display reload, and its entities are unavailable for
    a moment.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: WallDisplayConfigEntry, sensor: WakeSensor) -> None:
        """Initialize the switch."""
        super().__init__(entry, WAKE_SWITCH_KEYS[sensor])
        self._sensor = sensor

    @property
    def is_on(self) -> bool | None:
        """Return whether the sensor wakes the screen."""
        return self.coordinator.data.wake_screen

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Let the sensor wake the screen."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Only touch wakes the screen."""
        await self._async_set(False)

    async def _async_set(self, enabled: bool) -> None:
        client = self._entry.runtime_data.client
        try:
            current = (await client.get_wake_config(self._sensor)).get("wake_screen")
            if current != enabled:
                await client.set_wake_screen(self._sensor, enabled)
        except WallDisplayError as err:
            raise self.write_error(err, "set_failed") from err
        self.coordinator.async_set_updated_data(replace(self.coordinator.data, wake_screen=enabled))


class ScreenSwitch(WallDisplayEntity, SwitchEntity):
    """A screen setting that is on or off."""

    _attr_entity_category = EntityCategory.CONFIG
    entity_description: ScreenSwitchDescription

    def __init__(self, entry: WallDisplayConfigEntry, description: ScreenSwitchDescription) -> None:
        """Initialize the switch."""
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return whether the setting is on."""
        value = ui_value(self.coordinator.data, self.entity_description.path)
        return value if isinstance(value, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self._async_set(False)

    async def _async_set(self, enabled: bool) -> None:
        try:
            await self.coordinator.async_set_ui(self.entity_description.path, enabled)
        except WallDisplayError as err:
            raise self.write_error(err, "set_failed") from err
