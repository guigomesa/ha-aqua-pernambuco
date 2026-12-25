"""Sensors for the AQUA Pernambuco integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import AquaPernambucoConfigEntry, AquaPernambucoData
from .entity import AquaPernambucoEntity
from .model import Situation, current_or_next_interruption, published_until, situation_at

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AquaPernambucoSensorDescription(SensorEntityDescription):
    """Describes a sensor computed from the calendar at a moment."""

    value_fn: Callable[[AquaPernambucoData, datetime], str | datetime | None]


def _interruption_start(data: AquaPernambucoData, now: datetime) -> datetime | None:
    block = current_or_next_interruption(data.periods, now)
    return block.start if block else None


def _interruption_end(data: AquaPernambucoData, now: datetime) -> datetime | None:
    block = current_or_next_interruption(data.periods, now)
    return block.end if block else None


SENSORS: tuple[AquaPernambucoSensorDescription, ...] = (
    AquaPernambucoSensorDescription(
        key="situation",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in Situation],
        value_fn=lambda data, now: (
            s.value if (s := situation_at(data.periods, now)) else None
        ),
    ),
    AquaPernambucoSensorDescription(
        key="interruption_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_interruption_start,
    ),
    AquaPernambucoSensorDescription(
        key="interruption_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_interruption_end,
    ),
    AquaPernambucoSensorDescription(
        key="published_until",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data, now: published_until(data.periods),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquaPernambucoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        AquaPernambucoSensor(coordinator, description) for description in SENSORS
    )


class AquaPernambucoSensor(AquaPernambucoEntity, SensorEntity):
    """A sensor of one supply area."""

    entity_description: AquaPernambucoSensorDescription

    def __init__(self, coordinator, description: AquaPernambucoSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | datetime | None:
        """Return the value at this moment."""
        return self.entity_description.value_fn(self.coordinator.data, dt_util.now())
