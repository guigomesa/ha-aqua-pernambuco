"""Pure domain model for the AQUA Pernambuco supply calendar."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

UTILITY_TZ = ZoneInfo("America/Recife")
_EPOCH = datetime(1970, 1, 1)


class Situation(StrEnum):
    """Supply situation of an area at a given moment."""

    WATER = "com_agua"
    NO_WATER = "sem_agua"
    MAINTENANCE = "manutencao"


RAW_SITUATIONS: dict[str, Situation] = {
    "Com água": Situation.WATER,
    "Sem água": Situation.NO_WATER,
    "Manutenção": Situation.MAINTENANCE,
}

INTERRUPTIONS = frozenset({Situation.NO_WATER, Situation.MAINTENANCE})

# Same precedence the public site uses when periods overlap.
_PRIORITY = {Situation.NO_WATER: 3, Situation.MAINTENANCE: 2, Situation.WATER: 1}


@dataclass(frozen=True, slots=True)
class SupplyArea:
    """A supply area (polygon) of the utility."""

    area_id: str
    name: str
    calendar_name: str


@dataclass(frozen=True, slots=True)
class Period:
    """A calendar period; end is exclusive."""

    start: datetime
    end: datetime
    situation: Situation

    def covers(self, when: datetime) -> bool:
        """Return True when the period is in effect at the given moment."""
        return self.start <= when < self.end


def wall_clock_from_epoch_ms(value: int) -> datetime:
    """Convert the service's date value to an aware datetime.

    The service declares UTC but stores local wall-clock time (the public
    site reads it with getUTCHours), so the UTC fields are reinterpreted
    in the utility's time zone.
    """
    naive = _EPOCH + timedelta(milliseconds=value)
    return naive.replace(tzinfo=UTILITY_TZ)


def wall_clock_literal(when: datetime) -> str:
    """Format a moment as the service's TIMESTAMP literal (utility wall clock)."""
    return when.astimezone(UTILITY_TZ).strftime("%Y-%m-%d %H:%M:%S")


def period_from_attributes(attributes: dict) -> Period | None:
    """Build a period from a feature's attributes, or None when unusable."""
    start_ms = attributes.get("Inicio")
    end_ms = attributes.get("Termino")
    situation = RAW_SITUATIONS.get(str(attributes.get("situacao", "")).strip())
    if start_ms is None or end_ms is None or situation is None:
        return None
    start = wall_clock_from_epoch_ms(start_ms)
    end = wall_clock_from_epoch_ms(end_ms)
    # "Termino" is the last minute in effect (17:00 is followed by 17:01),
    # except an exact midnight, which does not take the next day (as the site).
    if (end.hour, end.minute) != (0, 0):
        end += timedelta(minutes=1)
    if end <= start:
        return None
    return Period(start=start, end=end, situation=situation)


def situation_at(periods: Iterable[Period], when: datetime) -> Situation | None:
    """Return the situation in effect, or None when no period covers the moment.

    The public site leaves uncovered minutes blank too, so nothing is assumed.
    """
    covering = [p.situation for p in periods if p.covers(when)]
    if not covering:
        return None
    return max(covering, key=_PRIORITY.__getitem__)


def interruption_at(periods: Iterable[Period], when: datetime) -> bool | None:
    """Return whether an interruption is announced for the moment.

    False when none is announced while the calendar is published beyond the
    moment; None once the published calendar has ended.
    """
    periods = list(periods)
    situation = situation_at(periods, when)
    if situation in INTERRUPTIONS:
        return True
    if situation is not None or any(p.end > when for p in periods):
        return False
    return None


def interruption_blocks(
    periods: Iterable[Period], *, same_situation: bool = False
) -> list[Period]:
    """Merge overlapping or adjacent interruptions into blocks.

    With same_situation, only interruptions of the same kind are merged;
    otherwise a block takes the highest-priority situation among its parts.
    """
    blocks: list[Period] = []
    for period in sorted(
        (p for p in periods if p.situation in INTERRUPTIONS),
        key=lambda p: (p.situation.value, p.start) if same_situation else p.start,
    ):
        last = blocks[-1] if blocks else None
        if (
            last is not None
            and period.start <= last.end
            and (not same_situation or period.situation is last.situation)
        ):
            situation = max(
                (last.situation, period.situation), key=_PRIORITY.__getitem__
            )
            blocks[-1] = Period(last.start, max(last.end, period.end), situation)
        else:
            blocks.append(period)
    return sorted(blocks, key=lambda p: p.start)


def current_or_next_interruption(
    periods: Iterable[Period], when: datetime
) -> Period | None:
    """Return the interruption in effect, or else the next one."""
    for block in interruption_blocks(periods):
        if block.end > when:
            return block
    return None


def next_boundary(periods: Iterable[Period], when: datetime) -> datetime | None:
    """Return the next moment at which the situation may change."""
    upcoming = [
        moment
        for period in periods
        for moment in (period.start, period.end)
        if moment > when
    ]
    return min(upcoming, default=None)


def published_until(periods: Iterable[Period]) -> datetime | None:
    """Return the end of the last published period."""
    return max((p.end for p in periods), default=None)
