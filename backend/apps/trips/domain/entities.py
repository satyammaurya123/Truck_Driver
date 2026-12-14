"""Value objects passed between the domain, services and API layers."""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from .enums import RiskFactor, RiskLevel
from .hours import hour_at_or_after, nearest_hour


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
class Checkpoint:
    """A place on a route where weather is checked, and when the truck gets there."""

    mile: float  # distance from the start of the route
    point: GeoPoint
    eta_utc: datetime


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
        """The weather a truck meets at moment_utc, or None if a needed hour is missing.

        Gusts, rain and snow come from the hour that contains the moment. A reading
        at 15:00 covers 14:00 to 15:00, so that is the reading at or after the moment.
        Wind is the value at one instant, so it comes from the nearest hour mark:
        14:00 for 14:20, and 15:00 for 14:40.
        """
        covering = self._hour_at(hour_at_or_after(moment_utc))
        nearest = self._hour_at(nearest_hour(moment_utc))
        if covering is None or nearest is None:
            return None
        return replace(covering.reading, wind_mph=nearest.reading.wind_mph)

    def _hour_at(self, time_utc: datetime) -> HourlyWeather | None:
        index = bisect_left(self.hours, time_utc, key=lambda hour: hour.time_utc)
        if index < len(self.hours) and self.hours[index].time_utc == time_utc:
            return self.hours[index]
        return None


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
