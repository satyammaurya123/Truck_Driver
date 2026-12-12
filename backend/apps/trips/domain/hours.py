"""Hour marks. Weather readings are hourly, on the hour, in UTC."""

from datetime import UTC, datetime, timedelta

ONE_HOUR = timedelta(hours=1)
HALF_AN_HOUR = ONE_HOUR / 2


def hour_at_or_after(moment: datetime) -> datetime:
    """The UTC hour mark at or after a moment: 13:00 for 12:20, and 13:00 for 13:00."""
    earlier_mark = _hour_at_or_before(moment)
    return earlier_mark if earlier_mark == moment else earlier_mark + ONE_HOUR


def nearest_hour(moment: datetime) -> datetime:
    """The closest UTC hour mark: 12:00 for 12:20, and 13:00 for 12:40.

    A moment exactly halfway, such as 12:30, goes to the later mark.
    """
    earlier_mark = _hour_at_or_before(moment)
    return earlier_mark if moment - earlier_mark < HALF_AN_HOUR else earlier_mark + ONE_HOUR


def _hour_at_or_before(moment: datetime) -> datetime:
    # Converting to UTC first keeps zones with half-hour offsets, such as India's,
    # on UTC hour marks.
    if moment.utcoffset() is None:
        raise ValueError("moment must be timezone-aware.")
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
