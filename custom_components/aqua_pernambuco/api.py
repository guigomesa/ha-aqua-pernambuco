"""Client for the AQUA Pernambuco public supply calendar (ArcGIS FeatureServer)."""

from __future__ import annotations

import asyncio
from datetime import datetime
import re
from typing import Any

import aiohttp

from .model import Period, SupplyArea, period_from_attributes, wall_clock_literal

BASE_URL = (
    "https://gis.aquapernambuco.com.br/server/rest/services/"
    "Calendario/Aqua_Calendario_Publico/FeatureServer"
)
LAYER_AREAS = 0
LAYER_CALENDAR = 1
LAYER_REGISTRATION = 2
LAYER_CDC = 4

REQUEST_TIMEOUT = 30
PAGE_SIZE = 2000
MAX_PAGES = 20


class AquaPernambucoError(Exception):
    """Base error for the client."""


class CannotConnect(AquaPernambucoError):
    """The service could not be reached."""


class InvalidResponse(AquaPernambucoError):
    """The service answered with an error or an unexpected body."""


def normalize_cdc(value: str) -> str | None:
    """Return the CDC as digits only, or None when invalid."""
    digits = re.sub(r"\D", "", value or "")
    return digits if 1 <= len(digits) <= 18 else None


def normalize_registration(value: str) -> str | None:
    """Return the registration (matrícula) as the site stores it, or None."""
    digits = re.sub(r"\D", "", value or "").lstrip("0")
    return digits if 1 <= len(digits) <= 12 else None


def _quote(value: str) -> str:
    return "'" + value.strip().replace("'", "''") + "'"


def _area_from_attributes(attributes: dict[str, Any]) -> SupplyArea | None:
    area_id = attributes.get("ID")
    if not area_id:
        return None
    return SupplyArea(
        area_id=str(area_id).strip(),
        name=str(attributes.get("NOMABAST") or area_id).strip(),
        calendar_name=str(attributes.get("NOMECALEND") or "").strip(),
    )


class AquaPernambucoClient:
    """Read-only client for the public calendar service."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str = BASE_URL) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")

    async def _query_page(self, layer: int, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}/{layer}/query"
        query = {"f": "json", "returnGeometry": "false", **params}
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.get(url, params=query)
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err
        except ValueError as err:
            raise InvalidResponse("response is not JSON") from err
        if not isinstance(data, dict):
            raise InvalidResponse("response is not an object")
        if "error" in data:
            raise InvalidResponse(str(data["error"]))
        if not isinstance(data.get("features"), list):
            raise InvalidResponse("response has no features")
        return data

    async def _query(self, layer: int, params: dict[str, Any]) -> list[dict[str, Any]]:
        """Query a layer, following pagination."""
        rows: list[dict[str, Any]] = []
        for page in range(MAX_PAGES):
            data = await self._query_page(
                layer,
                {**params, "resultOffset": page * PAGE_SIZE, "resultRecordCount": PAGE_SIZE},
            )
            rows.extend(
                feature["attributes"]
                for feature in data["features"]
                if isinstance(feature, dict) and isinstance(feature.get("attributes"), dict)
            )
            if not data.get("exceededTransferLimit"):
                return rows
        raise InvalidResponse("too many pages")

    async def async_get_area(self, area_id: str) -> SupplyArea | None:
        """Return the supply area with this ID."""
        rows = await self._query(
            LAYER_AREAS,
            {"where": f"ID = {_quote(area_id)}", "outFields": "ID,NOMABAST,NOMECALEND"},
        )
        areas = [a for a in map(_area_from_attributes, rows) if a]
        return areas[0] if areas else None

    async def async_find_areas_at(
        self, latitude: float, longitude: float, distance_m: float = 0
    ) -> list[SupplyArea]:
        """Return the supply areas at a point, or within a distance of it."""
        params: dict[str, Any] = {
            "geometry": f"{longitude},{latitude}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "ID,NOMABAST,NOMECALEND",
        }
        if distance_m > 0:
            params |= {"distance": distance_m, "units": "esriSRUnit_Meter"}
        rows = await self._query(LAYER_AREAS, params)
        unique: dict[str, SupplyArea] = {}
        for area in map(_area_from_attributes, rows):
            if area:
                unique.setdefault(area.area_id, area)
        return list(unique.values())

    async def async_find_area_id_by_cdc(self, cdc: str) -> str | None:
        """Return the area ID of a CDC (from the water bill)."""
        rows = await self._query(
            LAYER_CDC, {"where": f"CDC = {int(cdc)}", "outFields": "ID_AREA"}
        )
        return next((str(r["ID_AREA"]).strip() for r in rows if r.get("ID_AREA")), None)

    async def async_find_area_id_by_registration(self, registration: str) -> str | None:
        """Return the area ID of a registration number (matrícula)."""
        rows = await self._query(
            LAYER_REGISTRATION,
            {"where": f"IMOV_ID = {_quote(registration)}", "outFields": "ID_AREA"},
        )
        return next((str(r["ID_AREA"]).strip() for r in rows if r.get("ID_AREA")), None)

    async def async_get_periods(
        self, area_id: str, start: datetime, end: datetime
    ) -> list[Period]:
        """Return the calendar periods of an area that overlap [start, end)."""
        where = (
            f"ID = {_quote(area_id)}"
            f" AND Inicio < TIMESTAMP '{wall_clock_literal(end)}'"
            f" AND Termino >= TIMESTAMP '{wall_clock_literal(start)}'"
        )
        rows = await self._query(
            LAYER_CALENDAR,
            {"where": where, "outFields": "Inicio,Termino,situacao", "orderByFields": "Inicio"},
        )
        periods = [p for p in map(period_from_attributes, rows) if p]
        return sorted(periods, key=lambda p: p.start)
