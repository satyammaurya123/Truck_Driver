"""Small builders for domain objects, so tests state only what they care about."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from apps.trips.domain.entities import GeoPoint, Route, RouteSegment
from apps.trips.domain.geo import distance_miles

DEPARTURE_UTC = datetime(2026, 12, 13, 12, tzinfo=UTC)


def route_through(
    points: Sequence[GeoPoint],
    segment_seconds: Sequence[int],
    *,
    segment_starts: Sequence[int] | None = None,
    departure_utc: datetime = DEPARTURE_UTC,
) -> Route:
    """A route along points, cut into segments that start at segment_starts.

    By default each pair of points is one segment. Segment miles are the line's
    real length, so a test can reason in degrees of latitude.
    """
    starts = list(segment_starts) if segment_starts is not None else list(range(len(points) - 1))
    ends = [*starts[1:], len(points) - 1]
    segments = tuple(
        RouteSegment(
            start_point_index=start,
            distance_miles=sum(distance_miles(a, b) for a, b in pairwise(points[start : end + 1])),
            duration_seconds=seconds,
        )
        for start, end, seconds in zip(starts, ends, segment_seconds, strict=True)
    )
    total_seconds = sum(segment_seconds)
    return Route(
        geometry=tuple(points),
        segments=segments,
        distance_miles=sum(segment.distance_miles for segment in segments),
        duration_seconds=total_seconds,
        departure_utc=departure_utc,
        arrival_utc=departure_utc + timedelta(seconds=total_seconds),
        notices=(),
    )
