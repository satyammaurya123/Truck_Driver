"""Checkpoint miles, positions and ETAs along a route."""

from dataclasses import replace
from datetime import timedelta

import pytest

from apps.trips.domain.entities import GeoPoint, RouteSegment
from apps.trips.domain.sampling import checkpoint_miles, sample_route
from apps.trips.tests.builders import DEPARTURE_UTC, route_through

# Due north along one meridian, so latitude shows how far along a point is.
LNG = -100.0


def north(lat: float) -> GeoPoint:
    return GeoPoint(lat, LNG)


@pytest.mark.parametrize(
    ("length_miles", "interval_miles", "expected"),
    [
        (100.0, 25, [0.0, 25.0, 50.0, 75.0, 100.0]),  # the end falls on an interval
        (90.0, 25, [0.0, 25.0, 50.0, 75.0, 90.0]),  # the destination is added
        (10.0, 25, [0.0, 10.0]),  # shorter than one interval
        (0.3, 0.1, [0.0, 0.1, 0.2, 0.3]),  # 3 * 0.1 is 0.30000000000000004: no extra point
    ],
)
def test_checkpoints_at_start_every_interval_and_destination(
    length_miles: float, interval_miles: float, expected: list[float]
) -> None:
    assert checkpoint_miles(length_miles, interval_miles) == pytest.approx(expected)


def test_ten_mile_interval_on_a_long_route_ends_at_the_destination() -> None:
    miles = checkpoint_miles(1004.7, 10)

    assert len(miles) == 102  # 0, 10, ... 1000, then 1004.7
    assert miles[-1] == 1004.7


def test_interval_must_be_positive() -> None:
    with pytest.raises(ValueError, match="more than 0"):
        checkpoint_miles(100.0, 0)


def test_eta_follows_each_segments_own_speed() -> None:
    # Two equal stretches; the second takes twice as long (slower road).
    route = route_through([north(40.0), north(40.5), north(41.0)], [1800, 3600])

    checkpoints = sample_route(route, route.distance_miles / 4)

    minutes = [(c.eta_utc - DEPARTURE_UTC) / timedelta(minutes=1) for c in checkpoints]
    assert minutes == pytest.approx([0, 15, 30, 60, 90])
    assert [c.point.lat for c in checkpoints] == pytest.approx([40.0, 40.25, 40.5, 40.75, 41.0])


def test_last_checkpoint_is_the_destination_at_arrival_time() -> None:
    route = route_through([north(40.0), north(40.5), north(41.0)], [1800, 3600])

    last = sample_route(route, 25)[-1]

    assert last.mile == route.distance_miles
    assert (last.point.lat, last.point.lng) == pytest.approx((41.0, LNG))
    assert abs(last.eta_utc - route.arrival_utc) < timedelta(milliseconds=1)


def test_position_walks_the_polyline_inside_a_segment() -> None:
    # One segment over three unevenly spaced points: halfway is between 40.1 and 40.5.
    route = route_through([north(40.0), north(40.1), north(40.5)], [3600], segment_starts=[0])

    halfway = sample_route(route, route.distance_miles / 2)[1]

    assert halfway.point.lat == pytest.approx(40.25)
    assert halfway.eta_utc - DEPARTURE_UTC == timedelta(minutes=30)


def test_position_uses_the_segments_share_when_provider_miles_differ_from_the_line() -> None:
    # The provider says the first segment is 30 miles; the drawn line is about 34.5.
    # Mile 15 is half of that segment, so the checkpoint is half way along its line.
    route = route_through([north(40.0), north(40.5), north(41.0)], [1800, 1800])
    first, second = route.segments
    route = replace(
        route,
        segments=(replace(first, distance_miles=30.0), second),
        distance_miles=30.0 + second.distance_miles,
    )

    checkpoint = sample_route(route, 15)[1]

    assert checkpoint.mile == 15
    assert checkpoint.point.lat == pytest.approx(40.25)


def test_zero_length_segment_is_skipped_without_dividing_by_zero() -> None:
    route = route_through([north(40.0), north(41.0)], [3600])
    empty = RouteSegment(start_point_index=0, distance_miles=0.0, duration_seconds=0)
    route = replace(route, segments=(empty, *route.segments))

    checkpoints = sample_route(route, route.distance_miles / 2)

    assert [c.point.lat for c in checkpoints] == pytest.approx([40.0, 40.5, 41.0])
