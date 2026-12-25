"""Tests for the entities, driven by time."""

from datetime import datetime

from freezegun.api import FrozenDateTimeFactory
import aiohttp
import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.aqua_pernambuco.const import CONF_AREA_ID, DOMAIN, UPDATE_INTERVAL

from .conftest import AREA, AREAS_URL, CALENDAR_URL, at, calendar_rows, features

SITUATION = "sensor.agua_d19_abastecimento"
INTERRUPTION = "binary_sensor.agua_d19_interrupcao_anunciada"
START = "sensor.agua_d19_inicio_da_interrupcao"
END = "sensor.agua_d19_fim_da_interrupcao"
CALENDAR = "calendar.agua_d19_interrupcoes"


@pytest.fixture
async def setup(hass: HomeAssistant, aioclient_mock, freezer: FrozenDateTimeFactory):
    await hass.config.async_update(time_zone="America/Recife", language="pt-BR")
    hass.config.language = "pt-BR"
    freezer.move_to(at(2026, 12, 24, 5, 50))
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    aioclient_mock.get(CALENDAR_URL, json=features(*calendar_rows()))
    entry = MockConfigEntry(domain=DOMAIN, unique_id="D19", data={CONF_AREA_ID: "D19"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _ts(when: datetime) -> str:
    return dt_util.as_utc(when).isoformat()


async def test_states_flip_exactly_at_the_boundary(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    assert hass.states.get(SITUATION).state == "com_agua"
    assert hass.states.get(INTERRUPTION).state == STATE_OFF
    assert hass.states.get(START).state == _ts(at(2026, 12, 24, 6))
    assert hass.states.get(END).state == _ts(at(2026, 12, 26))
    assert hass.states.get(CALENDAR).state == STATE_OFF

    freezer.move_to(at(2026, 12, 24, 6, 0, 1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(SITUATION).state == "sem_agua"
    assert hass.states.get(INTERRUPTION).state == STATE_ON
    assert hass.states.get(CALENDAR).state == STATE_ON
    assert hass.states.get(CALENDAR).attributes["message"] == "Sem água"


async def test_calendar_events(hass: HomeAssistant, setup) -> None:
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": CALENDAR, "start_date_time": at(2026, 12, 1), "end_date_time": at(2027, 1, 1)},
        blocking=True,
        return_response=True,
    )
    events = response[CALENDAR]["events"]
    assert len(events) == 1
    assert events[0]["summary"] == "Sem água"


async def test_unavailable_when_service_fails(
    hass: HomeAssistant, setup, aioclient_mock, freezer: FrozenDateTimeFactory
) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(CALENDAR_URL, exc=aiohttp.ClientError())
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(SITUATION).state == STATE_UNAVAILABLE
    assert hass.states.get(INTERRUPTION).state == STATE_UNAVAILABLE


async def test_unknown_after_published_calendar(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(at(2027, 1, 1, 0, 1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(SITUATION).state == STATE_UNKNOWN
    assert hass.states.get(INTERRUPTION).state == STATE_UNKNOWN


async def test_unload(hass: HomeAssistant, setup) -> None:
    assert await hass.config_entries.async_unload(setup.entry_id)
    assert setup.state is ConfigEntryState.NOT_LOADED
