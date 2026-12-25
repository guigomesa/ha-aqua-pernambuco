"""Tests for the pure calendar model."""

from datetime import UTC, datetime

from custom_components.aqua_pernambuco.model import (
    Period,
    Situation,
    current_or_next_interruption,
    interruption_at,
    interruption_blocks,
    next_boundary,
    period_from_attributes,
    published_until,
    situation_at,
    wall_clock_literal,
)

from .conftest import at, calendar_rows, wall_ms


def periods() -> list[Period]:
    return [p for p in map(period_from_attributes, calendar_rows()) if p]


def test_wall_clock_is_reinterpreted_in_utility_time_zone() -> None:
    period = period_from_attributes(
        {"Inicio": wall_ms(2026, 12, 24, 6), "Termino": wall_ms(2026, 12, 25, 23, 59), "situacao": "Sem água"}
    )
    assert period is not None
    assert period.start == at(2026, 12, 24, 6)
    # Last minute 23:59 means the period ends at midnight (exclusive).
    assert period.end == at(2026, 12, 26)
    assert period.situation is Situation.NO_WATER


def test_end_minute_is_inclusive_except_midnight() -> None:
    period = period_from_attributes(
        {"Inicio": wall_ms(2026, 12, 7), "Termino": wall_ms(2026, 12, 7, 17), "situacao": "Manutenção"}
    )
    assert period is not None
    assert period.end == at(2026, 12, 7, 17, 1)
    midnight = period_from_attributes(
        {"Inicio": wall_ms(2026, 12, 7), "Termino": wall_ms(2026, 12, 8), "situacao": "Sem água"}
    )
    assert midnight is not None
    assert midnight.end == at(2026, 12, 8)


def test_rows_one_minute_apart_leave_no_gap() -> None:
    rows = [
        {"Inicio": wall_ms(2026, 12, 7, 8), "Termino": wall_ms(2026, 12, 7, 17), "situacao": "Manutenção"},
        {"Inicio": wall_ms(2026, 12, 7, 17, 1), "Termino": wall_ms(2026, 12, 7, 20), "situacao": "Sem água"},
        {"Inicio": wall_ms(2026, 12, 7, 20, 1), "Termino": wall_ms(2026, 12, 7, 23, 59), "situacao": "Com água"},
    ]
    p = [x for x in map(period_from_attributes, rows) if x]
    assert situation_at(p, at(2026, 12, 7, 17, 0, 30)) is Situation.MAINTENANCE
    assert situation_at(p, at(2026, 12, 7, 17, 1)) is Situation.NO_WATER
    assert situation_at(p, at(2026, 12, 7, 20, 0, 30)) is Situation.NO_WATER
    assert situation_at(p, at(2026, 12, 7, 20, 1)) is Situation.WATER
    assert interruption_blocks(p) == [
        Period(at(2026, 12, 7, 8), at(2026, 12, 7, 20, 1), Situation.NO_WATER)
    ]
    assert interruption_blocks(p, same_situation=True) == [
        Period(at(2026, 12, 7, 8), at(2026, 12, 7, 17, 1), Situation.MAINTENANCE),
        Period(at(2026, 12, 7, 17, 1), at(2026, 12, 7, 20, 1), Situation.NO_WATER),
    ]


def test_unusable_rows_are_dropped() -> None:
    assert period_from_attributes({"Inicio": None, "Termino": 1, "situacao": "Com água"}) is None
    assert period_from_attributes({"Inicio": 1, "Termino": 2, "situacao": "Outra"}) is None
    assert period_from_attributes({"Inicio": 5, "Termino": 1, "situacao": "Com água"}) is None


def test_situation_follows_the_calendar() -> None:
    p = periods()
    assert situation_at(p, at(2026, 12, 23, 12)) is Situation.WATER
    assert situation_at(p, at(2026, 12, 24, 5, 59)) is Situation.WATER
    assert situation_at(p, at(2026, 12, 24, 6)) is Situation.NO_WATER
    assert situation_at(p, at(2026, 12, 25, 23, 59, 30)) is Situation.NO_WATER
    assert situation_at(p, at(2026, 12, 26)) is Situation.WATER


def test_situation_is_none_after_the_published_calendar() -> None:
    assert situation_at(periods(), at(2027, 1, 1)) is None
    assert situation_at([], at(2026, 12, 1)) is None


def test_uncovered_moment_is_unknown_but_not_an_interruption() -> None:
    p = [
        Period(at(2026, 12, 1, 6), at(2026, 12, 1, 18), Situation.WATER),
        Period(at(2026, 12, 2, 6), at(2026, 12, 2, 18), Situation.NO_WATER),
    ]
    assert situation_at(p, at(2026, 12, 1, 20)) is None
    assert interruption_at(p, at(2026, 12, 1, 20)) is False
    assert interruption_at(p, at(2026, 12, 2, 7)) is True
    assert interruption_at(p, at(2026, 12, 1, 7)) is False
    assert interruption_at(p, at(2026, 12, 3)) is None


def test_overlap_uses_site_priority() -> None:
    day = Period(at(2026, 12, 1), at(2026, 12, 2), Situation.WATER)
    maintenance = Period(at(2026, 12, 1, 8), at(2026, 12, 1, 12), Situation.MAINTENANCE)
    no_water = Period(at(2026, 12, 1, 10), at(2026, 12, 1, 11), Situation.NO_WATER)
    p = [day, maintenance, no_water]
    assert situation_at(p, at(2026, 12, 1, 9)) is Situation.MAINTENANCE
    assert situation_at(p, at(2026, 12, 1, 10, 30)) is Situation.NO_WATER


def test_adjacent_interruptions_are_merged() -> None:
    p = [
        Period(at(2026, 12, 1), at(2026, 12, 2), Situation.MAINTENANCE),
        Period(at(2026, 12, 2), at(2026, 12, 3), Situation.NO_WATER),
        Period(at(2026, 12, 10), at(2026, 12, 11), Situation.NO_WATER),
    ]
    blocks = interruption_blocks(p)
    assert blocks == [
        Period(at(2026, 12, 1), at(2026, 12, 3), Situation.NO_WATER),
        Period(at(2026, 12, 10), at(2026, 12, 11), Situation.NO_WATER),
    ]


def test_current_or_next_interruption() -> None:
    p = periods()
    expected = Period(at(2026, 12, 24, 6), at(2026, 12, 26), Situation.NO_WATER)
    assert current_or_next_interruption(p, at(2026, 12, 20)) == expected
    assert current_or_next_interruption(p, at(2026, 12, 25)) == expected
    assert current_or_next_interruption(p, at(2026, 12, 26)) is None


def test_next_boundary_and_published_until() -> None:
    p = periods()
    assert next_boundary(p, at(2026, 12, 24, 5)) == at(2026, 12, 24, 6)
    assert next_boundary(p, at(2027, 1, 2)) is None
    assert published_until(p) == at(2027, 1, 1)


def test_wall_clock_literal_uses_utility_time_zone() -> None:
    utc_moment = datetime(2026, 12, 24, 9, tzinfo=UTC)
    assert wall_clock_literal(utc_moment) == "2026-12-24 06:00:00"
