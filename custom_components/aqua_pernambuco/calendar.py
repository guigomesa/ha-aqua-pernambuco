"""Calendar of announced interruptions for the AQUA Pernambuco integration."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import AquaPernambucoConfigEntry, AquaPernambucoCoordinator
from .entity import AquaPernambucoEntity
from .model import Period, Situation, interruption_blocks

PARALLEL_UPDATES = 0

SUMMARIES = {
    Situation.NO_WATER: "Sem água",
    Situation.MAINTENANCE: "Manutenção",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquaPernambucoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the calendar."""
    async_add_entities([AquaPernambucoCalendar(entry.runtime_data)])


def _event(block: Period, area_name: str) -> CalendarEvent:
    return CalendarEvent(
        start=block.start,
        end=block.end,
        summary=SUMMARIES.get(block.situation, block.situation.value),
        description=f"Calendário público AQUA Pernambuco — {area_name}",
        uid=f"{block.start.isoformat()}_{block.situation.value}",
    )


class AquaPernambucoCalendar(AquaPernambucoEntity, CalendarEntity):
    """Announced interruptions (no water, maintenance) of a supply area."""

    def __init__(self, coordinator: AquaPernambucoCoordinator) -> None:
        super().__init__(coordinator, "interruptions")

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next interruption."""
        data = self.coordinator.data
        now = dt_util.now()
        block = next(
            (
                b
                for b in interruption_blocks(data.periods, same_situation=True)
                if b.end > now
            ),
            None,
        )
        return _event(block, data.area.name) if block else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return interruptions in a time range (within the fetched window)."""
        data = self.coordinator.data
        return [
            _event(block, data.area.name)
            for block in interruption_blocks(data.periods, same_situation=True)
            if block.start < end_date and block.end > start_date
        ]
