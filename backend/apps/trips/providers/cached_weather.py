"""A weather cache in front of any weather provider (Open-Meteo in production).

The free Open-Meteo API allows 600 calls a minute and 10,000 a day, and each location
counts as one call. A plan with checkpoints every 10 miles asks for about 425 locations.

The owner's rules (13 Dec 2026):
- Key: latitude and longitude rounded to 0.1 degree (about 7 miles). Nearby points, and
  the stretches the routes share, use one entry.
- Value: the point's whole hourly forecast for a fixed window, so every ETA and every
  slider hour of later plans reads from it.
- Expiry: 1 hour.
- Store: Django's file-based cache (settings.CACHES["weather"]).
- Only points missing from the cache are asked of the provider.

Docs read: https://open-meteo.com/en/docs and https://open-meteo.com/en/pricing. The docs
do not say how far ahead start_hour and end_hour reach. One real call (13 Dec 2026)
returned all 241 hours of a 10-day window, with no missing values.
"""

import logging
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from django.core.cache.backends.base import BaseCache

from apps.trips.domain.entities import GeoPoint, HourlyWeather, PointForecast, WeatherReading
from apps.trips.domain.hours import hour_at_or_after, nearest_hour
from apps.trips.providers.interfaces import ForecastRequest, WeatherProvider

logger = logging.getLogger(__name__)

# Points are rounded to 1/10 of a degree, about 7 miles: 41.87 becomes 41.9.
GRID_STEPS_PER_DEGREE = 10
# Departure may be up to 7 days ahead, and the heatmap needs 48 hours after it. 10 days
# also covers a trip of up to about 3 days. Up to 2 weeks is still 1 call per location.
FORECAST_WINDOW = timedelta(days=10)
# The GFS model behind US forecasts is updated every hour.
CACHE_TIMEOUT_SECONDS = 60 * 60
# Change the version when the stored value's shape changes, so old entries are ignored.
KEY_PREFIX = "forecast:v1"

# A cell of the 0.1-degree grid: latitude and longitude in tenths of a degree.
type GridCell = tuple[int, int]
# One hour as stored: Unix seconds, wind, gusts, rain, snow. Plain values, not domain
# classes, so renaming a class never breaks a stored entry.
type StoredHour = tuple[int, float | None, float | None, float | None, float | None]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CachedWeatherProvider(WeatherProvider):
    """Answers from the cache where it can, and asks the provider for the rest.

    Weather is asked at the center of each point's 0.1-degree cell, so an entry belongs
    to its key, whoever asked first. A point gets its cell's forecast under its own
    coordinates. A broken cache never breaks a plan: the weather is then asked again.
    """

    def __init__(
        self,
        provider: WeatherProvider,
        cache: BaseCache,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._provider = provider
        self._cache = cache
        self._clock = clock

    def hourly_forecasts(self, request: ForecastRequest) -> list[PointForecast]:
        first_hour = nearest_hour(request.start_utc)
        last_hour = hour_at_or_after(request.end_utc)
        cell_of = {point: grid_cell(point) for point in request.points}
        cells = list(dict.fromkeys(cell_of.values()))

        hours_by_cell = self._cached(cells, first_hour, last_hour)
        missing = [cell for cell in cells if cell not in hours_by_cell]
        if missing:
            hours_by_cell.update(self._fetch(missing, request))
        logger.info(
            "weather_cache points=%d cells=%d cached=%d fetched=%d",
            len(request.points),
            len(cells),
            len(cells) - len(missing),
            len(missing),
        )
        return [
            PointForecast(point, _between(hours_by_cell[cell_of[point]], first_hour, last_hour))
            for point in request.points
        ]

    def _cached(
        self, cells: Sequence[GridCell], first_hour: datetime, last_hour: datetime
    ) -> dict[GridCell, tuple[HourlyWeather, ...]]:
        """Stored forecasts that cover the hours asked. Anything else counts as missing."""
        try:
            stored = self._cache.get_many([cache_key(cell) for cell in cells])
        except Exception:
            logger.warning("weather_cache read_failed", exc_info=True)
            return {}
        found: dict[GridCell, tuple[HourlyWeather, ...]] = {}
        for cell in cells:
            hours = _decode(stored.get(cache_key(cell)))
            if hours and hours[0].time_utc <= first_hour and hours[-1].time_utc >= last_hour:
                found[cell] = hours
        return found

    def _fetch(
        self, cells: Sequence[GridCell], request: ForecastRequest
    ) -> dict[GridCell, tuple[HourlyWeather, ...]]:
        """Asks the provider for the whole window, stores it, and returns it."""
        this_hour = self._clock().astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        window = ForecastRequest(
            points=tuple(cell_center(cell) for cell in cells),
            # A request outside the usual window (a very long trip) widens it.
            start_utc=min(request.start_utc, this_hour),
            end_utc=max(request.end_utc, this_hour + FORECAST_WINDOW),
        )
        forecasts = self._provider.hourly_forecasts(window)
        fetched = {cell: forecast.hours for cell, forecast in zip(cells, forecasts, strict=True)}
        try:
            self._cache.set_many(
                {cache_key(cell): _encode(hours) for cell, hours in fetched.items()},
                timeout=CACHE_TIMEOUT_SECONDS,
            )
        except Exception:
            logger.warning("weather_cache write_failed", exc_info=True)
        return fetched


def grid_cell(point: GeoPoint) -> GridCell:
    """The 0.1-degree cell nearest the point."""
    return (round(point.lat * GRID_STEPS_PER_DEGREE), round(point.lng * GRID_STEPS_PER_DEGREE))


def cell_center(cell: GridCell) -> GeoPoint:
    lat_steps, lng_steps = cell
    return GeoPoint(lat_steps / GRID_STEPS_PER_DEGREE, lng_steps / GRID_STEPS_PER_DEGREE)


def cache_key(cell: GridCell) -> str:
    lat_steps, lng_steps = cell
    return f"{KEY_PREFIX}:{lat_steps}:{lng_steps}"


def _between(
    hours: tuple[HourlyWeather, ...], first_hour: datetime, last_hour: datetime
) -> tuple[HourlyWeather, ...]:
    """The hours from first_hour to last_hour, both included, as the provider would send."""
    start = bisect_left(hours, first_hour, key=lambda hour: hour.time_utc)
    end = bisect_right(hours, last_hour, key=lambda hour: hour.time_utc)
    return hours[start:end]


def _encode(hours: Iterable[HourlyWeather]) -> tuple[StoredHour, ...]:
    return tuple(
        (
            int(hour.time_utc.timestamp()),
            hour.reading.wind_mph,
            hour.reading.wind_gust_mph,
            hour.reading.rain_in_per_hr,
            hour.reading.snow_in_per_hr,
        )
        for hour in hours
    )


def _decode(stored: Any) -> tuple[HourlyWeather, ...] | None:
    """The stored hours, or None when the entry is missing or not in the expected shape."""
    if stored is None:
        return None
    try:
        return tuple(
            HourlyWeather(
                time_utc=datetime.fromtimestamp(seconds, UTC),
                reading=WeatherReading(
                    wind_mph=wind, wind_gust_mph=gusts, rain_in_per_hr=rain, snow_in_per_hr=snow
                ),
            )
            for seconds, wind, gusts, rain, snow in stored
        )
    except TypeError, ValueError, OverflowError:
        return None
