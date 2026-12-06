"""Timezone handling: UTC storage, Europe/Rome presentation, DST boundaries.

2026 EU DST: clocks go forward Sun 29 Mar at 01:00 UTC (CET +01 → CEST +02) and back on
Sun 25 Oct at 01:00 UTC. The 2026 Japanese GP weekend straddles the March switch, which is
exactly the kind of case a naive "+1 hour" conversion gets wrong.
"""

from datetime import UTC, datetime, timedelta

import pytest

from motorsport_calendar.normalize.f1 import normalize_f1
from motorsport_calendar.timeutil import combine_utc, parse_aware, to_local
from tests.conftest import INGESTED_AT, load_fixture, make_snapshot

ROME = "Europe/Rome"


@pytest.mark.parametrize(
    ("utc", "local_wall", "offset_h"),
    [
        # Spring forward: 00:59 UTC is still winter time, 01:00 UTC is already summer time.
        (datetime(2026, 3, 29, 0, 59, tzinfo=UTC), "03-29 01:59", 1),
        (datetime(2026, 3, 29, 1, 0, tzinfo=UTC), "03-29 03:00", 2),
        # Fall back: the 02:00-03:00 wall-clock hour happens twice.
        (datetime(2026, 10, 25, 0, 59, tzinfo=UTC), "10-25 02:59", 2),
        (datetime(2026, 10, 25, 1, 0, tzinfo=UTC), "10-25 02:00", 1),
    ],
)
def test_dst_boundaries_europe_rome(utc: datetime, local_wall: str, offset_h: int) -> None:
    local = to_local(utc, ROME)
    assert local.strftime("%m-%d %H:%M") == local_wall
    assert local.utcoffset() == timedelta(hours=offset_h)
    # Round trip back to UTC is lossless.
    assert local.astimezone(UTC) == utc


def test_japanese_gp_weekend_straddles_dst_switch() -> None:
    events = normalize_f1(
        make_snapshot(load_fixture("f1/season_2026.json")), ingested_at=INGESTED_AT
    )
    japan = {e.session_key: e for e in events if e.round == 3}

    quali = to_local(japan["qualifying"].start_utc, ROME)  # Sat 28 Mar, before the switch
    race = to_local(japan["race"].start_utc, ROME)  # Sun 29 Mar, after the switch

    assert japan["race"].start_utc == datetime(2026, 3, 29, 5, 0, tzinfo=UTC)
    assert race.utcoffset() == timedelta(hours=2)
    assert race.hour == 7  # 05:00 UTC → 07:00 CEST (a fixed +1 would wrongly say 06:00)
    assert quali.utcoffset() == timedelta(hours=1)


def test_parse_aware_accepts_source_offset_styles() -> None:
    expected = datetime(2026, 5, 29, 8, 45, tzinfo=UTC)
    assert parse_aware("2026-05-29T08:45:00Z") == expected
    assert parse_aware("2026-05-29T10:45:00+02:00") == expected
    assert parse_aware("2026-05-29T10:45:00+0200") == expected  # MotoGP style, no colon
    assert combine_utc("2026-05-29", "08:45:00Z") == expected


def test_parse_aware_rejects_naive_timestamps() -> None:
    with pytest.raises(ValueError, match="offset"):
        parse_aware("2026-05-29T10:45:00")


def test_to_local_rejects_naive() -> None:
    with pytest.raises(ValueError):
        to_local(datetime(2026, 1, 1), ROME)  # noqa: DTZ001
