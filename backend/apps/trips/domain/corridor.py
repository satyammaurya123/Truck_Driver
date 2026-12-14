"""Grid cells along a trip's routes: where the weather heatmap is drawn."""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import pairwise

from .entities import GeoPoint
from .geo import MILES_PER_DEGREE_OF_LATITUDE, distance_to_segment_miles, simplify

# Square cells, finest first. The finest size that fits under MAX_HEATMAP_CELLS is
# used: a short trip gets a fine grid, and a long one stays inside the call limit.
CELL_SIZES_DEG = (0.25, 0.5, 1.0)
# A cell is in the corridor when its center is this close to any route.
CORRIDOR_HALF_WIDTH_MILES = 25.0
# Each cell is one weather forecast, and Open-Meteo counts every location as at least
# one call: 600 a minute on the free plan, shared with the checkpoints (Step 5a).
MAX_HEATMAP_CELLS = 250
# Routes are simplified before measuring, which is much faster. The simplified line
# stays within this distance of the real one, so the corridor's edge moves at most this.
ROUTE_SIMPLIFY_MILES = 1.0

type _Cell = tuple[int, int]  # (row, column): floor(lat / size), floor(lng / size)


@dataclass(frozen=True)
class CorridorGrid:
    """Square cells cell_size_deg wide whose centers lie near at least one route."""

    cell_size_deg: float
    centers: tuple[GeoPoint, ...]  # south to north, then west to east


def corridor_grid(
    lines: Sequence[Sequence[GeoPoint]],
    *,
    half_width_miles: float = CORRIDOR_HALF_WIDTH_MILES,
    cell_sizes_deg: Sequence[float] = CELL_SIZES_DEG,
    max_cells: int = MAX_HEATMAP_CELLS,
) -> CorridorGrid | None:
    """The finest grid of cells near the lines that has at most max_cells cells.

    A cell near two routes is counted once. None when even the largest size needs
    more than max_cells cells.
    """
    segments = [
        segment for line in lines for segment in _segments(simplify(line, ROUTE_SIMPLIFY_MILES))
    ]
    for size in cell_sizes_deg:
        cells = _cells_near(segments, size, half_width_miles, max_cells)
        if cells is not None:
            return CorridorGrid(size, tuple(_center(cell, size) for cell in sorted(cells)))
    return None


def _segments(line: Sequence[GeoPoint]) -> Iterator[tuple[GeoPoint, GeoPoint]]:
    if len(line) == 1:
        yield line[0], line[0]  # a one-point line is a point
    yield from pairwise(line)


def _cells_near(
    segments: Sequence[tuple[GeoPoint, GeoPoint]],
    size: float,
    half_width_miles: float,
    max_cells: int,
) -> set[_Cell] | None:
    """Cells whose centers are within half_width_miles of a segment; None past max_cells."""
    cells: set[_Cell] = set()
    for start, end in segments:
        for cell in _candidate_cells(start, end, size, half_width_miles):
            if cell in cells:
                continue
            if distance_to_segment_miles(_center(cell, size), start, end) <= half_width_miles:
                cells.add(cell)
                if len(cells) > max_cells:
                    return None  # stop early: this size is already too fine
    return cells


def _candidate_cells(
    start: GeoPoint, end: GeoPoint, size: float, half_width_miles: float
) -> Iterator[_Cell]:
    """Cells whose centers lie in the segment's box, widened by half_width_miles."""
    lat_margin = half_width_miles / MILES_PER_DEGREE_OF_LATITUDE
    south = min(start.lat, end.lat) - lat_margin
    north = max(start.lat, end.lat) + lat_margin
    # A degree of longitude is shortest at the edge farthest from the equator, so that
    # edge needs the widest margin in degrees.
    farthest_lat = max(abs(south), abs(north))
    lng_margin = half_width_miles / (
        MILES_PER_DEGREE_OF_LATITUDE * math.cos(math.radians(farthest_lat))
    )
    west = min(start.lng, end.lng) - lng_margin
    east = max(start.lng, end.lng) + lng_margin
    for row in range(_first_index(south, size), _last_index(north, size) + 1):
        for column in range(_first_index(west, size), _last_index(east, size) + 1):
            yield row, column


def _first_index(degrees: float, size: float) -> int:
    # The first cell whose center, (index + 0.5) * size, is at or past degrees.
    return math.ceil(degrees / size - 0.5)


def _last_index(degrees: float, size: float) -> int:
    # The last cell whose center is at or before degrees.
    return math.floor(degrees / size - 0.5)


def _center(cell: _Cell, size: float) -> GeoPoint:
    row, column = cell
    return GeoPoint((row + 0.5) * size, (column + 0.5) * size)
