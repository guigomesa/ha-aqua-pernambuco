"""Binary sensor for the AQUA Pernambuco integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import AquaPernambucoConfigEntry, AquaPernambucoCoordinator
from .entity import AquaPernambucoEntity
from .model import INTERRUPTIONS, situation_at

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquaPernambucoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensor."""
    async_add_entities([AquaPernambucoInterruptionSensor(entry.runtime_data)])


class AquaPernambucoInterruptionSensor(AquaPernambucoEntity, BinarySensorEntity):
    """On while the calendar announces no water or maintenance."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AquaPernambucoCoordinator) -> None:
        super().__init__(coordinator, "interruption")

    @property
    def is_on(self) -> bool | None:
        """Return True during an announced interruption."""
        situation = situation_at(self.coordinator.data.periods, dt_util.now())
        if situation is None:
            return None
        return situation in INTERRUPTIONS
