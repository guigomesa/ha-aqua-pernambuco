"""Data update coordinator for the AQUA Pernambuco integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import AquaPernambucoClient, AquaPernambucoError
from .const import CONF_AREA_ID, DOMAIN, LOOKAHEAD, LOOKBACK, UPDATE_INTERVAL
from .model import Period, SupplyArea, next_boundary

_LOGGER = logging.getLogger(__name__)

type AquaPernambucoConfigEntry = ConfigEntry[AquaPernambucoCoordinator]


@dataclass(frozen=True, slots=True)
class AquaPernambucoData:
    """Calendar data of one supply area."""

    area: SupplyArea
    periods: list[Period]


class AquaPernambucoCoordinator(DataUpdateCoordinator[AquaPernambucoData]):
    """Polls the calendar and wakes entities when a period starts or ends."""

    config_entry: AquaPernambucoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AquaPernambucoConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.area_id: str = entry.data[CONF_AREA_ID]
        self.client = AquaPernambucoClient(async_get_clientsession(hass))
        self._area: SupplyArea | None = None
        self._unsub_boundary: CALLBACK_TYPE | None = None

    async def _async_update_data(self) -> AquaPernambucoData:
        now = dt_util.now()
        try:
            if self._area is None:
                self._area = await self.client.async_get_area(self.area_id)
                if self._area is None:
                    raise UpdateFailed(f"Supply area {self.area_id} no longer exists")
            periods = await self.client.async_get_periods(
                self.area_id, now - LOOKBACK, now + LOOKAHEAD
            )
        except AquaPernambucoError as err:
            raise UpdateFailed(f"Error fetching calendar: {err}") from err
        self._schedule_boundary(periods, now)
        return AquaPernambucoData(area=self._area, periods=periods)

    @callback
    def _schedule_boundary(self, periods: list[Period], now: datetime) -> None:
        """Refresh entity states exactly when the next period starts or ends."""
        self._cancel_boundary()
        boundary = next_boundary(periods, now)
        if boundary is None or boundary - now > UPDATE_INTERVAL:
            return
        self._unsub_boundary = async_track_point_in_time(
            self.hass, self._handle_boundary, boundary
        )

    @callback
    def _handle_boundary(self, now: datetime) -> None:
        self._unsub_boundary = None
        if self.data is not None:
            self.async_update_listeners()
            self._schedule_boundary(self.data.periods, now)

    @callback
    def _cancel_boundary(self) -> None:
        if self._unsub_boundary is not None:
            self._unsub_boundary()
            self._unsub_boundary = None

    async def async_shutdown(self) -> None:
        """Cancel the boundary timer."""
        self._cancel_boundary()
        await super().async_shutdown()
