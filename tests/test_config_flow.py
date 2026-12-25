"""Tests for the config flow."""

import aiohttp
import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.aqua_pernambuco.const import CONF_AREA_ID, DOMAIN

from .conftest import AREA, AREAS_URL, CALENDAR_URL, CDC_URL, OTHER_AREA, REGISTRATION_URL, calendar_rows, features


@pytest.fixture(autouse=True)
def mock_calendar(aioclient_mock) -> None:
    """The entry set up after a flow polls the calendar."""
    aioclient_mock.get(CALENDAR_URL, json=features(*calendar_rows()))


async def _start(hass: HomeAssistant, option: str) -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": option})


async def test_cdc_creates_entry_without_storing_cdc(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(CDC_URL, json=features({"ID_AREA": "D19"}))
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    result = await _start(hass, "cdc")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"cdc": "1234-5"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_AREA_ID: "D19"}
    assert result["result"].unique_id == "D19"
    assert aioclient_mock.mock_calls[0][1].query["where"] == "CDC = 12345"


async def test_cdc_errors(hass: HomeAssistant, aioclient_mock) -> None:
    result = await _start(hass, "cdc")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"cdc": "abc"})
    assert result["errors"] == {"cdc": "invalid_cdc"}

    aioclient_mock.get(CDC_URL, json=features())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"cdc": "999"})
    assert result["errors"] == {"base": "cdc_not_found"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(CDC_URL, exc=aiohttp.ClientError())
    aioclient_mock.get(CALENDAR_URL, json=features(*calendar_rows()))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"cdc": "999"})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_registration(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(REGISTRATION_URL, json=features({"ID_AREA": "D19"}))
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    result = await _start(hass, "registration")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"registration": "00042"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert aioclient_mock.mock_calls[0][1].query["where"] == "IMOV_ID = '42'"


async def test_location_single_area(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    result = await _start(hass, "location")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": {"latitude": -8.0, "longitude": -34.9}}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_AREA_ID: "D19"}


async def test_location_near_border_asks_and_preselects(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{AREAS_URL}?distance=100", json=features(OTHER_AREA, AREA))
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    result = await _start(hass, "location")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": {"latitude": -8.0, "longitude": -34.9}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "pick_area"
    assert result["description_placeholders"]["containing"] == "D19"
    schema_default = next(iter(result["data_schema"].schema)).default()
    assert schema_default == "D19"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_AREA_ID: "D29"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_AREA_ID: "D29"}


async def test_location_without_area(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(AREAS_URL, json=features())
    result = await _start(hass, "location")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": {"latitude": 0.0, "longitude": 0.0}}
    )
    assert result["errors"] == {"base": "no_area"}


async def test_already_configured(hass: HomeAssistant, aioclient_mock) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="D19", data={CONF_AREA_ID: "D19"}).add_to_hass(hass)
    aioclient_mock.get(AREAS_URL, json=features(AREA))
    result = await _start(hass, "location")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": {"latitude": -8.0, "longitude": -34.9}}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
