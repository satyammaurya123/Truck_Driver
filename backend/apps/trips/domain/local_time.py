"""Turns a driver's local clock time into UTC."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


class NonexistentLocalTimeError(ValueError):
    """The clock skips this time when daylight saving time starts."""


def local_to_utc(local: datetime, time_zone: str) -> datetime:
    """A wall-clock time in an IANA time zone, such as "America/Chicago", as UTC.

    When clocks go back, a time such as 01:30 happens twice; the first one, still
    on daylight saving time, is used. When clocks go forward, a time such as 02:30
    never happens, so it is refused.
    """
    if local.tzinfo is not None:
        raise ValueError("local must be a wall-clock time without a time zone.")
    zone = ZoneInfo(time_zone)
    # fold=0 is Python's default and means the first of two repeated times.
    as_utc = local.replace(tzinfo=zone).astimezone(UTC)
    # A skipped time does not survive the round trip: 02:30 comes back as 03:30.
    if as_utc.astimezone(zone).replace(tzinfo=None) != local:
        raise NonexistentLocalTimeError(
            f"{local:%Y-%m-%d %H:%M} does not exist in {time_zone}: "
            "the clocks skip it when daylight saving time starts."
        )
    return as_utc
