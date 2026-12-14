"""Distances, offsets, overlap and line simplification."""

import pytest

from apps.trips.domain.entities import GeoPoint
from apps.trips.domain.geo import (
    distance_miles,
    distance_to_segment_miles,
    interpolate,
    point_beside_midpoint,
    share_near,
    simplify,
)

CHICAGO = GeoPoint(41.8781, -87.6298)
DENVER = GeoPoint(39.7392, -104.9903)


def test_distance_matches_known_values() -> None:
    assert distance_miles(GeoPoint(40.0, -100.0), GeoPoint(41.0, -100.0)) == pytest.approx(
        69.09, abs=0.01
    )  # one degree of latitude
    assert distance_miles(CHICAGO, DENVER) == pytest.approx(920, abs=5)  # straight line
    assert distance_miles(CHICAGO, CHICAGO) == 0


def test_interpolate_moves_along_the_line() -> None:
    a, b = GeoPoint(40.0, -100.0), GeoPoint(42.0, -96.0)

    assert interpolate(a, b, 0.25) == GeoPoint(40.5, -99.0)


@pytest.mark.parametrize(
    ("start", "end", "left", "expect_north", "expect_east"),
    [
        (GeoPoint(40.0, -101.0), GeoPoint(40.0, -99.0), True, True, None),  # east: left is north
        (GeoPoint(40.0, -101.0), GeoPoint(40.0, -99.0), False, False, None),  # right is south
        (GeoPoint(39.0, -100.0), GeoPoint(41.0, -100.0), True, None, False),  # north: left is west
    ],
)
def test_point_beside_midpoint_is_on_the_asked_side_at_the_asked_distance(
    start: GeoPoint,
    end: GeoPoint,
    left: bool,
    expect_north: bool | None,
    expect_east: bool | None,
) -> None:
    middle = interpolate(start, end, 0.5)

    point = point_beside_midpoint(start, end, 50, left=left)

    assert distance_miles(middle, point) == pytest.approx(50, rel=0.01)
    if expect_north is not None:
        assert (point.lat > middle.lat) is expect_north
    if expect_east is not None:
        assert (point.lng > middle.lng) is expect_east


def test_point_beside_needs_two_different_points() -> None:
    with pytest.raises(ValueError, match="different"):
        point_beside_midpoint(CHICAGO, CHICAGO, 50, left=True)


def test_share_near_counts_points_close_to_the_other_line() -> None:
    line = [GeoPoint(40.0, -100.0 + step / 10) for step in range(11)]
    half_on_it = [*line[:5], *(GeoPoint(41.0, point.lng) for point in line[5:10])]

    assert share_near(line, line, within_miles=1) == 1.0
    assert share_near(half_on_it, line, within_miles=1) == 0.5
    assert share_near([], line, within_miles=1) == 0.0


def test_simplify_drops_points_on_a_straight_line_and_keeps_the_ends() -> None:
    straight = [GeoPoint(40.0, -100.0 + step / 100) for step in range(50)]

    assert simplify(straight, tolerance_miles=0.01) == (straight[0], straight[-1])


def test_simplify_keeps_a_bend_larger_than_the_tolerance() -> None:
    bend = GeoPoint(40.01, -99.5)  # about 0.7 miles off the straight line
    points = [GeoPoint(40.0, -100.0), GeoPoint(40.0, -99.75), bend, GeoPoint(40.0, -99.0)]

    assert simplify(points, tolerance_miles=0.5) == (points[0], bend, points[-1])
    assert simplify(points, tolerance_miles=1.0) == (points[0], points[-1])


def test_simplify_leaves_short_lines_alone() -> None:
    two_points = [CHICAGO, DENVER]

    assert simplify(two_points, tolerance_miles=100) == (CHICAGO, DENVER)


def test_distance_to_segment_from_beside_it() -> None:
    start, end = GeoPoint(40.0, -101.0), GeoPoint(40.0, -99.0)
    north = GeoPoint(40.0 + 25 / 69.09, -100.0)  # 25 miles north of the middle

    assert distance_to_segment_miles(north, start, end) == pytest.approx(25, rel=0.01)
    assert distance_to_segment_miles(GeoPoint(40.0, -100.0), start, end) == pytest.approx(0)


def test_distance_to_segment_past_its_end_is_the_distance_to_the_end() -> None:
    start, end = GeoPoint(40.0, -101.0), GeoPoint(40.0, -100.0)
    past = GeoPoint(40.2, -99.8)

    assert distance_to_segment_miles(past, start, end) == pytest.approx(
        distance_miles(past, end), rel=0.01
    )


def test_distance_to_a_zero_length_segment_is_the_distance_to_its_point() -> None:
    point = GeoPoint(CHICAGO.lat + 0.2, CHICAGO.lng + 0.2)  # about 18 miles away

    assert distance_to_segment_miles(point, CHICAGO, CHICAGO) == pytest.approx(
        distance_miles(point, CHICAGO), rel=0.01
    )
