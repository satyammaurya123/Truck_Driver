"""The weather heatmap: the risk in each corridor cell, hour by hour from departure."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .entities import GeoPoint
from .enums import RiskLevel

# The slider runs from hour 0 to this hour. Hour 0 is the departure, not "now": a departure
# can be days ahead, and "now to now + 48 h" could miss the whole trip.
HEATMAP_LAST_HOUR = 48
HEATMAP_HOUR_COUNT = HEATMAP_LAST_HOUR + 1


@dataclass(frozen=True)
class HeatmapCell:
    """One corridor cell and its risk level at each hour of the slider."""

    center: GeoPoint
    levels: tuple[RiskLevel, ...]  # HEATMAP_HOUR_COUNT levels, hour 0 first


@dataclass(frozen=True)
class Heatmap:
    """Risk levels for square cells along the trip, for hours 0 to 48 after departure."""

    start_utc: datetime  # hour 0: the departure
    cell_size_deg: float
    cells: tuple[HeatmapCell, ...]


def heatmap_moments(start_utc: datetime) -> tuple[datetime, ...]:
    """The moment of each slider hour: start_utc, then every hour up to hour 48."""
    return tuple(start_utc + timedelta(hours=hour) for hour in range(HEATMAP_HOUR_COUNT))
