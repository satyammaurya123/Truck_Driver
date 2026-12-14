"""What the services need from outside providers. Adapters implement these; tests pass fakes."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from apps.trips.domain.entities import GeoPoint, Place, PointForecast, Route


@dataclass(frozen=True)
class TruckRouteRequest:
    """Everything needed to ask for truck routes."""

    origin: GeoPoint
    destination: GeoPoint
    departure_utc: datetime
    gross_weight_lb: int  # load plus the empty truck; risk rules use the load alone
    alternatives: int = 0
    via: tuple[GeoPoint, ...] = ()  # points the route must pass, used to force detours

    def __post_init__(self) -> None:
        if self.departure_utc.tzinfo is None:
            raise ValueError("departure_utc must be timezone-aware.")


class RoutingProvider(ABC):
    """Returns drivable truck routes."""

    @abstractmethod
    def truck_routes(self, request: TruckRouteRequest) -> list[Route]:
        """The main route first, then alternatives. Empty if no route exists."""


class GeocodingProvider(ABC):
    """Finds places and time zones."""

    @abstractmethod
    def suggest(self, query: str, limit: int) -> list[Place]:
        """Places matching partly typed text, best match first."""

    @abstractmethod
    def time_zone_at(self, point: GeoPoint) -> str | None:
        """IANA time zone name at a point, or None if unknown."""


@dataclass(frozen=True)
class ForecastRequest:
    """Points that need weather, and the time span the truck may be at them."""

    points: tuple[GeoPoint, ...]
    start_utc: datetime
    end_utc: datetime

    def __post_init__(self) -> None:
        if self.start_utc.tzinfo is None or self.end_utc.tzinfo is None:
            raise ValueError("start_utc and end_utc must be timezone-aware.")
        if self.end_utc < self.start_utc:
            raise ValueError("end_utc must not be before start_utc.")


class WeatherProvider(ABC):
    """Returns hourly weather forecasts."""

    @abstractmethod
    def hourly_forecasts(self, request: ForecastRequest) -> list[PointForecast]:
        """One forecast per point, in request order, with every hour from start to end."""
