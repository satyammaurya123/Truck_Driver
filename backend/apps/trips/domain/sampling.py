"""Checkpoints along a route: where the truck will be, and when."""

from bisect import bisect_right
from datetime import timedelta
from itertools import accumulate, pairwise

from .entities import Checkpoint, GeoPoint, Route
from .geo import distance_miles, interpolate


def checkpoint_miles(route_length_miles: float, interval_miles: float) -> list[float]:
    """Mile 0, every interval after it, and the end of the route."""
    if interval_miles <= 0:
        raise ValueError("interval_miles must be more than 0.")
    # Multiplying instead of adding keeps float error from building up.
    count = 0
    miles: list[float] = []
    while count * interval_miles < route_length_miles:
        miles.append(count * interval_miles)
        count += 1
    miles.append(route_length_miles)
    return miles


def sample_route(route: Route, interval_miles: float) -> tuple[Checkpoint, ...]:
    """Checkpoints at mile 0, every interval_miles, and the destination."""
    timeline = _RouteTimeline(route)
    return tuple(
        timeline.checkpoint_at(mile)
        for mile in checkpoint_miles(route.distance_miles, interval_miles)
    )


class _RouteTimeline:
    """Answers "where and when is the truck at mile m?" for one route.

    Miles and travel time come from the routing provider's segments, which are
    short enough that speed is nearly constant inside each. So a checkpoint 40%
    of the way through a segment gets 40% of that segment's travel time, and the
    point 40% of the way along that segment's polyline.
    """

    def __init__(self, route: Route) -> None:
        if not route.segments or not route.geometry:
            raise ValueError("A route needs at least one segment and one point.")
        self._route = route
        segments = route.segments
        self._segment_start_miles = list(
            accumulate((s.distance_miles for s in segments), initial=0.0)
        )
        self._segment_start_seconds = list(
            accumulate((s.duration_seconds for s in segments), initial=0)
        )
        # Distance along the drawn line to each point, to place checkpoints on it.
        self._line_miles = list(
            accumulate((distance_miles(a, b) for a, b in pairwise(route.geometry)), initial=0.0)
        )

    def checkpoint_at(self, mile: float) -> Checkpoint:
        index = self._segment_index(mile)
        segment = self._route.segments[index]
        fraction = 0.0
        if segment.distance_miles > 0:
            fraction = (mile - self._segment_start_miles[index]) / segment.distance_miles
            fraction = min(max(fraction, 0.0), 1.0)

        seconds = self._segment_start_seconds[index] + fraction * segment.duration_seconds
        return Checkpoint(
            mile=mile,
            point=self._point_in_segment(index, fraction),
            eta_utc=self._route.departure_utc + timedelta(seconds=seconds),
        )

    def _segment_index(self, mile: float) -> int:
        # The last segment that starts at or before the mile. A zero-length segment
        # shares its start with the next one, and bisect_right skips past it.
        index = bisect_right(self._segment_start_miles, mile) - 1
        return min(max(index, 0), len(self._route.segments) - 1)

    def _point_in_segment(self, index: int, fraction: float) -> GeoPoint:
        segments = self._route.segments
        first_point = segments[index].start_point_index
        is_last = index == len(segments) - 1
        last_point = (
            len(self._route.geometry) - 1 if is_last else segments[index + 1].start_point_index
        )
        start_miles, end_miles = self._line_miles[first_point], self._line_miles[last_point]
        return self._point_at_line_mile(start_miles + fraction * (end_miles - start_miles))

    def _point_at_line_mile(self, line_mile: float) -> GeoPoint:
        geometry = self._route.geometry
        index = bisect_right(self._line_miles, line_mile) - 1
        if index >= len(geometry) - 1:
            return geometry[-1]
        index = max(index, 0)
        step_miles = self._line_miles[index + 1] - self._line_miles[index]
        if step_miles == 0:
            return geometry[index]
        return interpolate(
            geometry[index], geometry[index + 1], (line_mile - self._line_miles[index]) / step_miles
        )
