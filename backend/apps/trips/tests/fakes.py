"""In-memory providers for service and API tests. They record what they were asked."""

from collections.abc import Callable
from datetime import datetime

from apps.trips.domain.entities import (
    GeoPoint,
    HourlyWeather,
    Place,
    PointForecast,
    Route,
    WeatherReading,
)
from apps.trips.domain.hours import ONE_HOUR, hour_at_or_after, nearest_hour
from apps.trips.providers.interfaces import (
    ForecastRequest,
    GeocodingProvider,
    RoutingProvider,
    TruckRouteRequest,
    WeatherProvider,
)

CALM = WeatherReading(wind_mph=5.0, wind_gust_mph=10.0, rain_in_per_hr=0.0, snow_in_per_hr=0.0)


class FakeRouting(RoutingProvider):
    """Returns fixed main routes; detour requests (with a via point) go to `detour`."""

    def __init__(
        self,
        routes: list[Route],
        detour: Callable[[GeoPoint], list[Route]] = lambda _via: [],
    ) -> None:
        self.routes = routes
        self.detour = detour
        self.requests: list[TruckRouteRequest] = []

    def truck_routes(self, request: TruckRouteRequest) -> list[Route]:
        self.requests.append(request)
        if request.via:
            return self.detour(request.via[0])
        return list(self.routes)


class FakeGeocoding(GeocodingProvider):
    def __init__(
        self, time_zone: str | None = "America/Chicago", places: list[Place] | None = None
    ) -> None:
        self.time_zone = time_zone
        self.places = places or []
        self.queries: list[tuple[str, int]] = []

    def suggest(self, query: str, limit: int) -> list[Place]:
        self.queries.append((query, limit))
        return self.places[:limit]

    def time_zone_at(self, point: GeoPoint) -> str | None:
        return self.time_zone


class FakeWeather(WeatherProvider):
    """Hourly readings from `weather_at(point, hour)` for every hour the request needs.

    Hours after `last_hour` are left out, like a forecast that ends.
    """

    def __init__(
        self,
        weather_at: Callable[[GeoPoint, datetime], WeatherReading] = lambda _point, _hour: CALM,
        last_hour: datetime | None = None,
    ) -> None:
        self.weather_at = weather_at
        self.last_hour = last_hour
        self.requests: list[ForecastRequest] = []

    def hourly_forecasts(self, request: ForecastRequest) -> list[PointForecast]:
        self.requests.append(request)
        hours: list[datetime] = []
        hour = nearest_hour(request.start_utc)
        while hour <= hour_at_or_after(request.end_utc):
            if self.last_hour is None or hour <= self.last_hour:
                hours.append(hour)
            hour += ONE_HOUR
        return [
            PointForecast(
                point=point,
                hours=tuple(HourlyWeather(hour, self.weather_at(point, hour)) for hour in hours),
            )
            for point in request.points
        ]
