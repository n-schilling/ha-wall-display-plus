"""Fixes from the review of 0.1.4: stop, cleanup, state, CPU, language, downloads."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from homeassistant.components.media_player import (
    ATTR_MEDIA_CONTENT_ID,
    ATTR_MEDIA_CONTENT_TYPE,
    ATTR_MEDIA_EXTRA,
    DOMAIN as MP_DOMAIN,
    SERVICE_PLAY_MEDIA,
)
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_MEDIA_STOP, STATE_IDLE, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.wall_display_plus import sensor as sensor_module
from custom_components.wall_display_plus.api import (
    WallDisplayAuthError,
    WallDisplayUnsupportedError,
)
from custom_components.wall_display_plus.button import _engine_language
from custom_components.wall_display_plus.const import UPDATE_INTERVAL

from .conftest import MAC, FakeDisplay, own_file

TTS = "media-source://tts/tts.piper?message=Hallo&language=de_DE"


@pytest.fixture
def tts_audio():
    """Let the TTS engine return a few bytes of 'mp3'."""
    with patch(
        "custom_components.wall_display_plus.audio.tts.async_get_media_source_audio",
        AsyncMock(return_value=("mp3", b"ID3fake-audio")),
    ) as mock:
        yield mock


def _eid(hass: HomeAssistant, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, "wall_display_plus", f"{MAC}_{key}")
    assert entity_id
    return entity_id


async def _play(hass: HomeAssistant, extra: dict[str, Any] | None = None) -> None:
    data: dict[str, Any] = {
        ATTR_ENTITY_ID: _eid(hass, MP_DOMAIN, "speaker"),
        ATTR_MEDIA_CONTENT_ID: TTS,
        ATTR_MEDIA_CONTENT_TYPE: "music",
    }
    if extra is not None:
        data[ATTR_MEDIA_EXTRA] = extra
    await hass.services.async_call(MP_DOMAIN, SERVICE_PLAY_MEDIA, data, blocking=True)


async def _stop(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        MP_DOMAIN,
        SERVICE_MEDIA_STOP,
        {ATTR_ENTITY_ID: _eid(hass, MP_DOMAIN, "speaker")},
        blocking=True,
    )


async def test_stop_frees_the_display_and_the_volume(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry, tts_audio
) -> None:
    """After stop, the next announcement does not wait and the volume goes back at once."""
    display.clip_duration = 180
    await _play(hass, {"volume": 0.9})
    await _stop(hass)
    await hass.async_block_till_done()
    assert display.volume_writes == [9, 7]

    sleeps: list[float] = []
    real_sleep = __import__("asyncio").sleep

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        await real_sleep(0)

    with patch("custom_components.wall_display_plus.speaker.asyncio.sleep", fake_sleep):
        await _play(hass)
    assert not [s for s in sleeps if s > 1]
    assert len(display.played) == 2


async def test_cleanup_keeps_an_uncached_clip_still_to_play(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry, tts_audio
) -> None:
    """The cleanup does not delete an uncached clip that is still playing; orphans go."""
    display.clip_duration = 30
    await display.upload(own_file(setup_entry, "orphan.mp3"), "ALERT", b"x")
    await _play(hass, {"cache": False})
    assert await setup_entry.runtime_data.speaker.async_cleanup() == 1
    assert len(display.clips()) == 1  # the playing uncached clip
    assert display.by_name(own_file(setup_entry, "orphan.mp3")) is None


async def test_clip_end_does_not_touch_the_library(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry, tts_audio
) -> None:
    """At the end of a clip only the state changes; expired clips go in the daily run."""
    await _play(hass)
    await hass.async_block_till_done()
    await asyncio.sleep(0.1)  # the simulated clip lasts 50 ms of real time
    # The cache sensors follow the upload after a few seconds
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    calls = display.list_calls
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=12))
    await hass.async_block_till_done()
    assert display.list_calls == calls
    assert hass.states.get(_eid(hass, MP_DOMAIN, "speaker")).state == STATE_IDLE


async def test_cpu_temperature_only_when_enabled(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """The disabled CPU sensor costs no request."""
    await setup_entry.runtime_data.coordinator.async_refresh()
    assert display.cpu_calls == 0


async def test_cpu_temperature_failure_is_no_outage(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """A firmware without the temperature keeps the display available."""
    entity_id = _eid(hass, "sensor", "cpu_temperature")
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()

    async def unsupported() -> float | None:
        raise WallDisplayUnsupportedError("Sys.GetInternalTemperatures: -114")

    display.get_cpu_temperature = unsupported  # type: ignore[method-assign]
    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unknown"
    assert hass.states.get(_eid(hass, MP_DOMAIN, "speaker")).state != STATE_UNAVAILABLE

    async def denied() -> float | None:
        raise WallDisplayAuthError("The display rejected the password")

    display.get_cpu_temperature = denied  # type: ignore[method-assign]
    async_fire_time_changed(hass, dt_util.utcnow() + 2 * UPDATE_INTERVAL + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


def test_engine_without_default_language(hass: HomeAssistant) -> None:
    """An engine without fitting or default language gets the wanted one."""
    engine = SimpleNamespace(supported_languages=["en_US"], default_language=None)
    with patch(
        "custom_components.wall_display_plus.button.get_engine_instance", return_value=engine
    ):
        assert _engine_language(hass, "tts.x", "de") == "de"


async def test_broken_content_length(
    hass: HomeAssistant, aioclient_mock, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """A broken Content-Length header does not break the download."""
    aioclient_mock.get(
        "https://example.com/ding.mp3",
        content=b"ID3",
        headers={"Content-Type": "audio/mpeg", "Content-Length": "abc"},
    )
    await hass.services.async_call(
        MP_DOMAIN,
        SERVICE_PLAY_MEDIA,
        {
            ATTR_ENTITY_ID: _eid(hass, MP_DOMAIN, "speaker"),
            ATTR_MEDIA_CONTENT_ID: "https://example.com/ding.mp3",
            ATTR_MEDIA_CONTENT_TYPE: "music",
        },
        blocking=True,
    )
    assert display.played


async def test_changed_file_behind_the_same_url_is_uploaded_anew(
    hass: HomeAssistant, aioclient_mock, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """Downloads are cached by content: new content means a new clip, same content a hit."""
    url = "https://example.com/latest_message.mp3"

    async def play(content: bytes) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(url, content=content, headers={"Content-Type": "audio/mpeg"})
        await hass.services.async_call(
            MP_DOMAIN,
            SERVICE_PLAY_MEDIA,
            {
                ATTR_ENTITY_ID: _eid(hass, MP_DOMAIN, "speaker"),
                ATTR_MEDIA_CONTENT_ID: url,
                ATTR_MEDIA_CONTENT_TYPE: "music",
            },
            blocking=True,
        )

    await play(b"ID3-first-message")
    await play(b"ID3-second-message")
    await play(b"ID3-second-message")
    assert len(display.uploads) == 2
    assert len(display.played) == 3


async def test_cpu_temperature_on_a_new_entry(
    hass: HomeAssistant,
    display: FakeDisplay,
    config_entry: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A sensor that comes enabled shows its value at once, not one poll later.

    Home Assistant creates the entities after the first poll, so that poll
    cannot know yet that the sensor is enabled; this happens when a display
    is added again and the sensor was enabled before.
    """
    monkeypatch.setattr(
        sensor_module,
        "CPU_TEMPERATURE",
        replace(sensor_module.CPU_TEMPERATURE, entity_registry_enabled_default=True),
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert float(hass.states.get(_eid(hass, "sensor", "cpu_temperature")).state) == 44.4
    assert display.cpu_calls == 1


async def test_cpu_temperature_stops_when_disabled(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """Disabling the sensor again stops the requests."""
    registry = er.async_get(hass)
    entity_id = _eid(hass, "sensor", "cpu_temperature")
    registry.async_update_entity(entity_id, disabled_by=None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    coordinator = setup_entry.runtime_data.coordinator
    assert coordinator._read_cpu_temperature

    registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    assert not coordinator._read_cpu_temperature
    calls = display.cpu_calls
    await coordinator.async_refresh()
    assert display.cpu_calls == calls


async def test_cpu_temperature_start_reads_only_a_missing_value(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """A value already there is not read again; a rejected password is left to the poll."""
    coordinator = setup_entry.runtime_data.coordinator
    coordinator.async_set_updated_data(replace(coordinator.data, cpu_temperature=40.0))
    await coordinator.async_start_cpu_temperature()
    assert display.cpu_calls == 0

    async def denied() -> float | None:
        raise WallDisplayAuthError("The display rejected the password")

    display.get_cpu_temperature = denied  # type: ignore[method-assign]
    coordinator.async_set_updated_data(replace(coordinator.data, cpu_temperature=None))
    await coordinator.async_start_cpu_temperature()
    assert coordinator.data.cpu_temperature is None
    assert coordinator.last_update_success


async def test_cpu_temperature_on_a_restart(
    hass: HomeAssistant, display: FakeDisplay, setup_entry: MockConfigEntry
) -> None:
    """An enabled sensor is read by the first poll after a restart, once."""
    registry = er.async_get(hass)
    entity_id = _eid(hass, "sensor", "cpu_temperature")
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()
    calls = display.cpu_calls

    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()
    assert setup_entry.runtime_data.coordinator._read_cpu_temperature
    assert float(hass.states.get(entity_id).state) == 44.4
    assert display.cpu_calls == calls + 1
