"""Corridor grid: which cells the weather heatmap covers."""

from itertools import pairwise

from apps.trips.domain.corridor import CELL_SIZES_DEG, CORRIDOR_HALF_WIDTH_MILES, corridor_grid
from apps.trips.domain.entities import GeoPoint
from apps.trips.domain.geo import distance_miles, interpolate

QUARTER_DEGREE = 0.25
ONLY_QUARTER_DEGREE = (QUARTER_DEGREE,)
NO_LIMIT = 100_000
# Centers this close to the corridor's edge are skipped in the width check: the
# simplified line and the flat distance may put them on either side.
EDGE_SLACK_MILES = 1.0


def north_south_line() -> list[GeoPoint]:
    # Along a column of 0.25-degree cell centers, from 40 to 41 degrees north.
    return [GeoPoint(40.0 + step / 10, -100.125) for step in range(11)]


def quarter_degree_center(row: int, column: int) -> GeoPoint:
    return GeoPoint((row + 0.5) * QUARTER_DEGREE, (column + 0.5) * QUARTER_DEGREE)


def miles_to_line(point: GeoPoint, line: list[GeoPoint]) -> float:
    # Brute force with the haversine distance, along points under a mile apart.
    dense = [interpolate(a, b, step / 100) for a, b in pairwise(line) for step in range(101)]
    return min(distance_miles(point, other) for other in dense)


def test_counts_the_cells_along_a_straight_line() -> None:
    grid = corridor_grid(
        [north_south_line()], half_width_miles=20, cell_sizes_deg=ONLY_QUARTER_DEGREE
    )

    assert grid is not None
    # At 40.5 degrees north a 0.25-degree column is 13.1 miles wide: the line's column
    # and one on each side are in (the next ones are 26.3 miles away). Rows: 39.875 is
    # 8.6 miles before the start and 41.125 is 8.6 miles past the end.
    assert {center.lng for center in grid.centers} == {-100.375, -100.125, -99.875}
    assert {center.lat for center in grid.centers} == {
        39.875,
        40.125,
        40.375,
        40.625,
        40.875,
        41.125,
    }
    assert len(grid.centers) == 18


def test_keeps_exactly_the_centers_within_the_half_width() -> None:
    line = [GeoPoint(40.0, -100.0), GeoPoint(40.6, -99.3), GeoPoint(41.0, -98.0)]

    grid = corridor_grid([line], cell_sizes_deg=ONLY_QUARTER_DEGREE, max_cells=NO_LIMIT)

    assert grid is not None
    inside = set(grid.centers)
    # Every 0.25-degree center from 38.5 to 42.5 north and 101.5 to 96.5 west: well
    # past the corridor on every side.
    for row in range(154, 170):
        for column in range(-406, -386):
            center = quarter_degree_center(row, column)
            miles = miles_to_line(center, line)
            if abs(miles - CORRIDOR_HALF_WIDTH_MILES) < EDGE_SLACK_MILES:
                continue
            assert (center in inside) is (miles < CORRIDOR_HALF_WIDTH_MILES), center


def test_overlapping_routes_share_their_cells() -> None:
    line = north_south_line()
    beside = [GeoPoint(point.lat, point.lng + QUARTER_DEGREE) for point in line]

    one = corridor_grid([line], cell_sizes_deg=ONLY_QUARTER_DEGREE)
    same_twice = corridor_grid([line, line], cell_sizes_deg=ONLY_QUARTER_DEGREE)
    both = corridor_grid([line, beside], cell_sizes_deg=ONLY_QUARTER_DEGREE)

    assert one is not None and same_twice is not None and both is not None
    assert same_twice == one
    assert len(set(both.centers)) == len(both.centers)
    # One column east: 3 columns become 4, not 6.
    assert len(both.centers) == len(one.centers) * 4 // 3


def test_centers_sit_on_the_grid_in_order() -> None:
    grid = corridor_grid([north_south_line()], cell_sizes_deg=ONLY_QUARTER_DEGREE)

    assert grid is not None
    for center in grid.centers:
        assert (center.lat / QUARTER_DEGREE - 0.5).is_integer()
        assert (center.lng / QUARTER_DEGREE - 0.5).is_integer()
    assert list(grid.centers) == sorted(grid.centers, key=lambda c: (c.lat, c.lng))


def test_uses_a_larger_cell_when_the_finest_has_too_many() -> None:
    fine = corridor_grid([north_south_line()], cell_sizes_deg=ONLY_QUARTER_DEGREE)
    assert fine is not None

    grid = corridor_grid([north_south_line()], max_cells=len(fine.centers) - 1)

    assert grid is not None
    assert grid.cell_size_deg == CELL_SIZES_DEG[1]
    assert 0 < len(grid.centers) < len(fine.centers)


def test_none_when_even_the_largest_cell_has_too_many() -> None:
    coast_to_coast = [GeoPoint(35.0, -120.0), GeoPoint(40.0, -75.0)]

    assert corridor_grid([coast_to_coast], max_cells=5) is None


def test_a_one_point_line_gives_the_cells_around_the_point() -> None:
    point = GeoPoint(40.125, -100.125)  # a 0.25-degree center

    grid = corridor_grid([[point]], half_width_miles=15, cell_sizes_deg=ONLY_QUARTER_DEGREE)

    assert grid is not None
    # East and west neighbors are 13.2 miles away; north and south ones 17.3 miles.
    assert grid.centers == (GeoPoint(40.125, -100.375), point, GeoPoint(40.125, -99.875))


def test_no_lines_give_an_empty_grid_at_the_finest_size() -> None:
    grid = corridor_grid([])

    assert grid is not None
    assert grid.cell_size_deg == CELL_SIZES_DEG[0]
    assert grid.centers == ()


def test_cell_sizes_go_from_fine_to_coarse() -> None:
    assert list(CELL_SIZES_DEG) == sorted(CELL_SIZES_DEG)
