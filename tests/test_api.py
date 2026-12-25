"""Tests for the FeatureServer client."""

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.aqua_pernambuco.api import (
    AquaPernambucoClient,
    CannotConnect,
    InvalidResponse,
    normalize_cdc,
    normalize_registration,
)

from .conftest import AREA, AREAS_URL, CALENDAR_URL, CDC_URL, REGISTRATION_URL, at, calendar_rows, features


def test_normalizers() -> None:
    assert normalize_cdc(" 12.345-6 ") == "123456"
    assert normalize_cdc("abc") is None
    assert normalize_registration("000123") == "123"
    assert normalize_registration("0000") is None
    assert normalize_registration("1" * 13) is None


async def test_get_periods_sends_wall_clock_filter(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(CALENDAR_URL, json=features(*calendar_rows()))
    client = AquaPernambucoClient(async_get_clientsession(hass))
    periods = await client.async_get_periods("D19", at(2026, 12, 20), at(2027, 1, 20))
    assert len(periods) == 3
    params = aioclient_mock.mock_calls[0][1].query
    assert params["where"] == (
        "ID = 'D19' AND Inicio < TIMESTAMP '2027-01-20 00:00:00'"
        " AND Termino >= TIMESTAMP '2026-12-20 00:00:00'"
    )


async def test_quotes_are_escaped(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(AREAS_URL, json=features())
    client = AquaPernambucoClient(async_get_clientsession(hass))
    assert await client.async_get_area("x' OR '1'='1") is None
    assert aioclient_mock.mock_calls[0][1].query["where"] == "ID = 'x'' OR ''1''=''1'"


async def test_pagination(hass: HomeAssistant, aioclient_mock) -> None:
    rows = calendar_rows()
    aioclient_mock.get(f"{CALENDAR_URL}?resultOffset=0", json=features(*rows[:2], exceeded=True))
    aioclient_mock.get(f"{CALENDAR_URL}?resultOffset=2000", json=features(rows[2]))
    client = AquaPernambucoClient(async_get_clientsession(hass))
    periods = await client.async_get_periods("D19", at(2026, 12, 1), at(2027, 1, 1))
    assert len(periods) == 3
    assert aioclient_mock.call_count == 2


async def test_lookups(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(CDC_URL, json=features({"ID_AREA": "D19 "}))
    aioclient_mock.get(REGISTRATION_URL, json=features())
    aioclient_mock.get(AREAS_URL, json=features(AREA, AREA))
    client = AquaPernambucoClient(async_get_clientsession(hass))
    assert await client.async_find_area_id_by_cdc("123") == "D19"
    assert await client.async_find_area_id_by_registration("9") is None
    areas = await client.async_find_areas_at(-8.0, -34.9, 100)
    assert [a.area_id for a in areas] == ["D19"]


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"exc": aiohttp.ClientError()}, CannotConnect),
        ({"exc": TimeoutError()}, CannotConnect),
        ({"status": 500}, CannotConnect),
        ({"text": "<html>ArcGIS Server Error</html>"}, InvalidResponse),
        ({"json": {"error": {"code": 400}}}, InvalidResponse),
        ({"json": {"nothing": True}}, InvalidResponse),
    ],
)
async def test_errors(hass: HomeAssistant, aioclient_mock, kwargs, error) -> None:
    aioclient_mock.get(AREAS_URL, **kwargs)
    client = AquaPernambucoClient(async_get_clientsession(hass))
    with pytest.raises(error):
        await client.async_get_area("D19")
