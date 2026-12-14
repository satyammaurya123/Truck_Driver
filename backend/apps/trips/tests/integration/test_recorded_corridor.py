"""The corridor grid on the real recorded routes (Chicago to Denver), to check the constants."""

from apps.trips.domain.corridor import CELL_SIZES_DEG, MAX_HEATMAP_CELLS, corridor_grid

from .recorded import FakeServer, load_fixture
from .test_here_routing import FIXTURE, RECORDED_REQUEST, plan


def test_a_real_trip_fits_the_limit_at_half_a_degree() -> None:
    lines = [route.geometry for route in plan(FakeServer(load_fixture(FIXTURE)), RECORDED_REQUEST)]

    grid = corridor_grid(lines)

    # 0.25 degrees would need more cells than the limit allows, so 0.5 is used.
    assert corridor_grid(lines, cell_sizes_deg=CELL_SIZES_DEG[:1]) is None
    assert grid is not None
    assert grid.cell_size_deg == CELL_SIZES_DEG[1]
    assert 0 < len(grid.centers) <= MAX_HEATMAP_CELLS
