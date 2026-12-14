"""Local departure time to UTC, including daylight saving time changes."""

from datetime import UTC, datetime

import pytest

from apps.trips.domain.local_time import NonexistentLocalTimeError, local_to_utc

CHICAGO = "America/Chicago"


@pytest.mark.parametrize(
    ("local", "time_zone", "expected_utc"),
    [
        (datetime(2026, 12, 13, 6), CHICAGO, datetime(2026, 12, 13, 12, tzinfo=UTC)),  # CST
        (datetime(2026, 7, 1, 6), CHICAGO, datetime(2026, 7, 1, 11, tzinfo=UTC)),  # CDT
        # Clocks go back on 1 Nov 2026: 01:30 happens twice; the first (CDT) is used.
        (datetime(2026, 11, 1, 1, 30), CHICAGO, datetime(2026, 11, 1, 6, 30, tzinfo=UTC)),
        # Arizona has no daylight saving time, so 02:30 exists on 8 Mar 2026.
        (datetime(2026, 3, 8, 2, 30), "America/Phoenix", datetime(2026, 3, 8, 9, 30, tzinfo=UTC)),
    ],
)
def test_local_time_becomes_utc(local: datetime, time_zone: str, expected_utc: datetime) -> None:
    assert local_to_utc(local, time_zone) == expected_utc


def test_time_skipped_when_clocks_go_forward_is_refused() -> None:
    # Clocks jump from 02:00 to 03:00 on 8 Mar 2026 in Chicago.
    with pytest.raises(NonexistentLocalTimeError, match="does not exist"):
        local_to_utc(datetime(2026, 3, 8, 2, 30), CHICAGO)


def test_time_with_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="without a time zone"):
        local_to_utc(datetime(2026, 12, 13, 6, tzinfo=UTC), CHICAGO)
