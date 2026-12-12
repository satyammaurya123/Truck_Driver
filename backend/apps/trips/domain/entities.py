"""Value objects passed between the domain, services and API layers."""

from collections.abc import Mapping
from dataclasses import dataclass

from .enums import RiskFactor, RiskLevel


@dataclass(frozen=True)
class WeatherReading:
    """Weather at one place and hour. None means the provider gave no value.

    Rain and snow are sums over the hour before the reading time.
    """

    wind_mph: float | None  # sustained wind at 10 m
    wind_gust_mph: float | None  # shown to the driver, never scored
    rain_in_per_hr: float | None  # rain plus showers
    snow_in_per_hr: float | None  # snowfall depth, not water equivalent


@dataclass(frozen=True)
class RiskAssessment:
    """The risk at one checkpoint and why."""

    level: RiskLevel
    # None when the level is UNKNOWN because data was missing.
    deciding_factor: RiskFactor | None
    factor_levels: Mapping[RiskFactor, RiskLevel]
    missing_factors: tuple[RiskFactor, ...]


@dataclass(frozen=True)
class CheckpointRisk:
    """A checkpoint's position along the route and its risk level."""

    mile: float
    level: RiskLevel


@dataclass(frozen=True)
class RouteRiskSummary:
    """Risk totals for one route, used for ranking and display."""

    route_id: str
    label: str
    distance_miles: float
    duration_seconds: int
    miles_by_level: Mapping[RiskLevel, float]
    # Distance-weighted over miles with known weather; None if no mile has known weather.
    average_risk: float | None
    has_no_travel: bool

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level.get(RiskLevel.SEVERE, 0.0)

    @property
    def high_miles(self) -> float:
        return self.miles_by_level.get(RiskLevel.HIGH, 0.0)

    @property
    def unknown_miles(self) -> float:
        return self.miles_by_level.get(RiskLevel.UNKNOWN, 0.0)


@dataclass(frozen=True)
class Recommendation:
    """The ranking result: the chosen route, if any, and a plain-English reason."""

    recommended_route_id: str | None
    reason: str
    ranked_route_ids: tuple[str, ...]
    excluded_route_ids: tuple[str, ...]
