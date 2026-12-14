"""Value objects passed between the domain, services and API layers."""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from .enums import RiskFactor, RiskLevel

ONE_HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class GeoPoint:
    """A position on the map: latitude (north-south) and longitude (east-west), in degrees."""

    lat: float
    lng: float


@dataclass(frozen=True)
class Place:
    """A searchable place, such as a city or an address."""

    label: str
    point: GeoPoint
    time_zone: str | None  # IANA name such as "America/Chicago"


@dataclass(frozen=True)
class RouteSegment:
    """A stretch of a route with the routing provider's own length and travel time.

    Travel time is close to linear inside a segment, so ETAs are interpolated by
    distance within one.
    """

    start_point_index: int  # index into Route.geometry where this stretch starts
    distance_miles: float
    duration_seconds: int


@dataclass(frozen=True)
class RouteNotice:
    """A warning from the routing provider, such as a truck restriction on the route."""

    code: str
    title: str
    is_critical: bool


@dataclass(frozen=True)
class Route:
    """One drivable route option from the routing provider."""

    geometry: tuple[GeoPoint, ...]
    segments: tuple[RouteSegment, ...]
    distance_miles: float
    duration_seconds: int
    departure_utc: datetime
    arrival_utc: datetime
    notices: tuple[RouteNotice, ...]


@dataclass(frozen=True)
class WeatherReading:
    """Weather at one place and hour. None means the provider gave no value.

    Wind is the value at the reading time. Gusts, rain and snow cover the hour
    before the reading time.
    """

    wind_mph: float | None  # sustained wind at 10 m
    wind_gust_mph: float | None  # strongest gust of the hour; shown to the driver, never scored
    rain_in_per_hr: float | None  # rain plus showers
    snow_in_per_hr: float | None  # snowfall depth, not water equivalent


@dataclass(frozen=True)
class HourlyWeather:
    """One hour of weather at a point."""

    time_utc: datetime  # end of the hour that gusts, rain and snow cover
    reading: WeatherReading


@dataclass(frozen=True)
class PointForecast:
    """Hour-by-hour weather at one point, in time order."""

    point: GeoPoint
    hours: tuple[HourlyWeather, ...]

    def reading_at(self, moment_utc: datetime) -> WeatherReading | None:
        """The reading for the hour that contains moment_utc, or None if it is missing.

        A reading at 13:00 covers 12:00 to 13:00, so the first reading at or after
        the moment is the one that covers it.
        """
        index = bisect_left(self.hours, moment_utc, key=lambda hour: hour.time_utc)
        if index == len(self.hours):
            return None
        hour = self.hours[index]
        if hour.time_utc - moment_utc >= ONE_HOUR:
            return None  # the covering hour is missing from the forecast
        return hour.reading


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
