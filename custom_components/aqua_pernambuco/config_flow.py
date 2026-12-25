"""Config flow for the AQUA Pernambuco integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    LocationSelector,
    LocationSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .api import (
    AquaPernambucoClient,
    AquaPernambucoError,
    CannotConnect,
    normalize_cdc,
    normalize_registration,
)
from .const import (
    BORDER_CHECK_DISTANCE_M,
    CONF_AREA_ID,
    CONF_CDC,
    CONF_LOCATION,
    CONF_REGISTRATION,
    DOMAIN,
)
from .model import SupplyArea

_LOGGER = logging.getLogger(__name__)


class AquaPernambucoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Find the supply area of a home and add it."""

    VERSION = 1

    def __init__(self) -> None:
        self._candidates: list[SupplyArea] = []
        self._containing_area_id: str | None = None

    @property
    def _client(self) -> AquaPernambucoClient:
        return AquaPernambucoClient(async_get_clientsession(self.hass))

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how to find the supply area."""
        return self.async_show_menu(
            step_id="user", menu_options=[CONF_CDC, CONF_REGISTRATION, CONF_LOCATION]
        )

    async def async_step_cdc(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Find the area by the CDC printed on the water bill."""
        errors: dict[str, str] = {}
        if user_input is not None:
            cdc = normalize_cdc(user_input[CONF_CDC])
            if cdc is None:
                errors[CONF_CDC] = "invalid_cdc"
            elif result := await self._async_create_from_lookup(
                errors, self._client.async_find_area_id_by_cdc, cdc, "cdc_not_found"
            ):
                return result
        return self.async_show_form(
            step_id=CONF_CDC,
            data_schema=vol.Schema({vol.Required(CONF_CDC): TextSelector()}),
            errors=errors,
        )

    async def async_step_registration(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Find the area by the registration number (matrícula)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            registration = normalize_registration(user_input[CONF_REGISTRATION])
            if registration is None:
                errors[CONF_REGISTRATION] = "invalid_registration"
            elif result := await self._async_create_from_lookup(
                errors,
                self._client.async_find_area_id_by_registration,
                registration,
                "registration_not_found",
            ):
                return result
        return self.async_show_form(
            step_id=CONF_REGISTRATION,
            data_schema=vol.Schema({vol.Required(CONF_REGISTRATION): TextSelector()}),
            errors=errors,
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Find the area at a point on the map (the home by default)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            location = user_input[CONF_LOCATION]
            latitude = location[CONF_LATITUDE]
            longitude = location[CONF_LONGITUDE]
            try:
                containing = await self._client.async_find_areas_at(latitude, longitude)
                nearby = await self._client.async_find_areas_at(
                    latitude, longitude, BORDER_CHECK_DISTANCE_M
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except AquaPernambucoError:
                _LOGGER.exception("Unexpected response looking up supply areas")
                errors["base"] = "unknown"
            else:
                if not containing and not nearby:
                    errors["base"] = "no_area"
                elif len(containing) == 1 and len(nearby) <= 1:
                    return await self._async_create(containing[0])
                else:
                    self._containing_area_id = (
                        containing[0].area_id if len(containing) == 1 else None
                    )
                    unique = {a.area_id: a for a in [*containing, *nearby]}
                    self._candidates = sorted(
                        unique.values(),
                        key=lambda a: (a.area_id != self._containing_area_id, a.area_id),
                    )
                    return await self.async_step_pick_area()

        default = {
            CONF_LATITUDE: self.hass.config.latitude,
            CONF_LONGITUDE: self.hass.config.longitude,
        }
        return self.async_show_form(
            step_id=CONF_LOCATION,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION, default=default): LocationSelector(
                        LocationSelectorConfig(radius=False)
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_pick_area(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick among areas when the point is near a border."""
        if user_input is not None:
            area = next(
                a for a in self._candidates if a.area_id == user_input[CONF_AREA_ID]
            )
            return await self._async_create(area)
        options = [
            SelectOptionDict(value=a.area_id, label=f"{a.area_id} — {a.name}")
            for a in self._candidates
        ]
        return self.async_show_form(
            step_id="pick_area",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_AREA_ID, default=self._candidates[0].area_id
                    ): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
            description_placeholders={
                "containing": self._containing_area_id or "-",
                "distance": str(BORDER_CHECK_DISTANCE_M),
            },
        )

    async def _async_create_from_lookup(
        self,
        errors: dict[str, str],
        lookup: Callable[[str], Awaitable[str | None]],
        value: str,
        not_found: str,
    ) -> ConfigFlowResult | None:
        """Resolve an area ID with a lookup and create the entry."""
        try:
            area_id = await lookup(value)
            area = await self._client.async_get_area(area_id) if area_id else None
        except CannotConnect:
            errors["base"] = "cannot_connect"
            return None
        except AquaPernambucoError:
            _LOGGER.exception("Unexpected response looking up the supply area")
            errors["base"] = "unknown"
            return None
        if area is None:
            errors["base"] = not_found
            return None
        return await self._async_create(area)

    async def _async_create(self, area: SupplyArea) -> ConfigFlowResult:
        """Create the entry; only the area ID is stored, never CDC or location."""
        await self.async_set_unique_id(area.area_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"{area.area_id} — {area.name}",
            data={CONF_AREA_ID: area.area_id},
        )
