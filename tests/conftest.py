"""Fixtures for the AQUA Pernambuco tests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from custom_components.aqua_pernambuco.api import BASE_URL
from custom_components.aqua_pernambuco.model import UTILITY_TZ

AREA_ID = "D19"
AREA = {"ID": AREA_ID, "NOMABAST": "AREA DE TESTE", "NOMECALEND": "CALEND TESTE"}
OTHER_AREA = {"ID": "D29", "NOMABAST": "AREA VIZINHA", "NOMECALEND": "CALEND VIZINHO"}

AREAS_URL = f"{BASE_URL}/0/query"
CALENDAR_URL = f"{BASE_URL}/1/query"
REGISTRATION_URL = f"{BASE_URL}/2/query"
CDC_URL = f"{BASE_URL}/4/query"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in every test."""
    return


def wall_ms(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> int:
    """Encode a wall-clock time the way the service does (as if it were UTC)."""
    naive = datetime(year, month, day, hour, minute)
    return int((naive - datetime(1970, 1, 1)).total_seconds() * 1000)


def features(*attributes: dict[str, Any], exceeded: bool = False) -> dict[str, Any]:
    """Build a FeatureServer query response."""
    body: dict[str, Any] = {"features": [{"attributes": a} for a in attributes]}
    if exceeded:
        body["exceededTransferLimit"] = True
    return body


def calendar_rows() -> list[dict[str, Any]]:
    """Water all month with an interruption on 24/12 06:00 to 25/12 23:59."""
    return [
        {"Inicio": wall_ms(2026, 12, 1), "Termino": wall_ms(2026, 12, 24, 5, 59), "situacao": "Com água"},
        {"Inicio": wall_ms(2026, 12, 24, 6), "Termino": wall_ms(2026, 12, 25, 23, 59), "situacao": "Sem água"},
        {"Inicio": wall_ms(2026, 12, 26), "Termino": wall_ms(2026, 12, 31, 23, 59), "situacao": "Com água"},
    ]


def at(*args: int) -> datetime:
    """Return an aware datetime in the utility's time zone."""
    return datetime(*args, tzinfo=UTILITY_TZ)
