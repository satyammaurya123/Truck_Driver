"""Distances and positions on the map, accurate enough for road trips."""

import math
from collections.abc import Sequence

from .entities import GeoPoint

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE_OF_LATITUDE = 69.09


def distance_miles(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance (haversine formula)."""
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    half_chord = (
        math.sin((lat_b - lat_a) / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin(math.radians(b.lng - a.lng) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(half_chord))


def interpolate(a: GeoPoint, b: GeoPoint, fraction: float) -> GeoPoint:
    """The point a fraction of the way from a to b.

    A straight line in degrees is close enough here: it is used between polyline
    points that are close together.
    """
    return GeoPoint(a.lat + (b.lat - a.lat) * fraction, a.lng + (b.lng - a.lng) * fraction)


def point_beside_midpoint(a: GeoPoint, b: GeoPoint, offset_miles: float, *, left: bool) -> GeoPoint:
    """A point offset_miles to the left or right of the straight line a-b, halfway along.

    Left and right are as seen when travelling from a to b.
    """
    middle = interpolate(a, b, 0.5)
    miles_per_degree_of_longitude = MILES_PER_DEGREE_OF_LATITUDE * math.cos(
        math.radians(middle.lat)
    )
    east_miles = (b.lng - a.lng) * miles_per_degree_of_longitude
    north_miles = (b.lat - a.lat) * MILES_PER_DEGREE_OF_LATITUDE
    length_miles = math.hypot(east_miles, north_miles)
    if length_miles == 0:
        raise ValueError("a and b must be different points.")

    # Turning the direction of travel 90 degrees to the left gives (-north, east).
    side = 1 if left else -1
    shift_north_miles = side * offset_miles * east_miles / length_miles
    shift_east_miles = side * offset_miles * -north_miles / length_miles
    return GeoPoint(
        middle.lat + shift_north_miles / MILES_PER_DEGREE_OF_LATITUDE,
        middle.lng + shift_east_miles / miles_per_degree_of_longitude,
    )


def share_near(
    points: Sequence[GeoPoint], other_points: Sequence[GeoPoint], within_miles: float
) -> float:
    """The share of points that lie within within_miles of any of other_points.

    Compares every pair. With points every few miles along a route that is a few
    hundred points each, which takes milliseconds.
    """
    if not points:
        return 0.0
    near_count = sum(
        1
        for point in points
        if any(distance_miles(point, other) <= within_miles for other in other_points)
    )
    return near_count / len(points)


def simplify(points: Sequence[GeoPoint], tolerance_miles: float) -> tuple[GeoPoint, ...]:
    """Drops points that move the line by less than tolerance_miles (Douglas-Peucker).

    The first and last points are always kept. Used only for drawing: sampling
    and ETAs use the full geometry.
    """
    if len(points) < 3:
        return tuple(points)
    # Flatten the whole line around its middle latitude. East-west scale is then off by
    # a few percent at the far ends of a long route, which only nudges the tolerance.
    middle_lat = sum(point.lat for point in points) / len(points)
    miles_per_degree_of_longitude = MILES_PER_DEGREE_OF_LATITUDE * math.cos(
        math.radians(middle_lat)
    )
    flat = [
        (point.lng * miles_per_degree_of_longitude, point.lat * MILES_PER_DEGREE_OF_LATITUDE)
        for point in points
    ]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True

    # A stack instead of recursion: a 10,000-point route could pass Python's depth limit.
    pending = [(0, len(points) - 1)]
    while pending:
        first, last = pending.pop()
        farthest_index, farthest_miles = None, tolerance_miles
        for index in range(first + 1, last):
            miles = _distance_to_segment(flat[index], flat[first], flat[last])
            if miles > farthest_miles:
                farthest_index, farthest_miles = index, miles
        if farthest_index is not None:
            keep[farthest_index] = True
            pending += [(first, farthest_index), (farthest_index, last)]

    return tuple(point for point, kept in zip(points, keep, strict=True) if kept)


def distance_to_segment_miles(point: GeoPoint, start: GeoPoint, end: GeoPoint) -> float:
    """Shortest distance from point to the straight segment start-end.

    Flattens around point's latitude. Route segments are straight in degrees and
    this flattening is linear in degrees, so the segment stays straight. The only
    error is the east-west scale: at US latitudes it is off by under 1% when the
    nearest point of the segment is within 25 miles.
    """
    miles_per_degree_of_longitude = MILES_PER_DEGREE_OF_LATITUDE * math.cos(math.radians(point.lat))

    def flat(p: GeoPoint) -> tuple[float, float]:
        return (p.lng * miles_per_degree_of_longitude, p.lat * MILES_PER_DEGREE_OF_LATITUDE)

    return _distance_to_segment(flat(point), flat(start), flat(end))


def _distance_to_segment(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    segment_x, segment_y = end[0] - start[0], end[1] - start[1]
    length_squared = segment_x**2 + segment_y**2
    if length_squared == 0:
        return math.dist(point, start)
    along = ((point[0] - start[0]) * segment_x + (point[1] - start[1]) * segment_y) / length_squared
    along = min(max(along, 0.0), 1.0)
    closest = (start[0] + along * segment_x, start[1] + along * segment_y)
    return math.dist(point, closest)
