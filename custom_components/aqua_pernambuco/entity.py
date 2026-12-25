"""Base entity for the AQUA Pernambuco integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER, PUBLIC_SITE_URL
from .coordinator import AquaPernambucoCoordinator


class AquaPernambucoEntity(CoordinatorEntity[AquaPernambucoCoordinator]):
    """An entity of one supply area."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: AquaPernambucoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        area = coordinator.data.area
        self._attr_unique_id = f"{area.area_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, area.area_id)},
            name=f"Água {area.area_id}",
            manufacturer=MANUFACTURER,
            model=area.calendar_name or None,
            model_id=area.area_id,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=PUBLIC_SITE_URL,
        )
