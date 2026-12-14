from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from django.core.cache.backends.filebased import FileBasedCache
from django.core.cache.backends.locmem import LocMemCache

from apps.trips.domain.entities import GeoPoint, WeatherReading
from apps.trips.providers.cached_weather import (
    CACHE_TIMEOUT_SECONDS,
    FORECAST_WINDOW,
    CachedWeatherProvider,
    cache_key,
    cell_center,
    grid_cell,
)
from apps.trips.providers.interfaces import ForecastRequest
from apps.trips.tests.builders import DEPARTURE_UTC
from apps.trips.tests.fakes import FakeWeather

NOW = datetime(2026, 12, 13, 11, 40, tzinfo=UTC)
THIS_HOUR = datetime(2026, 12, 13, 11, tzinfo=UTC)
SLIDER_END = DEPARTURE_UTC + timedelta(hours=48)

CHICAGO = GeoPoint(41.87, -87.62)  # its 0.1-degree cell is centered on 41.9, -87.6
NEAR_CHICAGO = GeoPoint(41.89, -87.64)  # the same cell
OMAHA = GeoPoint(41.26, -95.94)  # cell 41.3, -95.9
CHICAGO_CELL = GeoPoint(41.9, -87.6)
OMAHA_CELL = GeoPoint(41.3, -95.9)


def wind_is_latitude(point: GeoPoint, _hour: datetime) -> WeatherReading:
    """Weather that shows where it was asked: the wind equals the latitude."""
    return WeatherReading(
        wind_mph=point.lat, wind_gust_mph=10.0, rain_in_per_hr=0.0, snow_in_per_hr=0.0
    )


def request(*points: GeoPoint, end_utc: datetime = SLIDER_END) -> ForecastRequest:
    return ForecastRequest(points, DEPARTURE_UTC, end_utc)


def new_cache() -> LocMemCache:
    # Memory caches with the same name share their entries, so each test gets its own.
    return LocMemCache(f"test-{uuid4().hex}", {})


def cached_provider(cache: Any = None) -> tuple[CachedWeatherProvider, FakeWeather]:
    weather = FakeWeather(wind_is_latitude)
    provider = CachedWeatherProvider(
        weather, cache if cache is not None else new_cache(), clock=lambda: NOW
    )
    return provider, weather


class RecordingCache(LocMemCache):
    """A memory cache that remembers the timeout of each write."""

    def __init__(self) -> None:
        super().__init__(f"test-{uuid4().hex}", {})
        self.timeouts: list[object] = []

    def set_many(self, data: Any, timeout: Any = None, version: Any = None) -> list[str]:
        self.timeouts.append(timeout)
        return super().set_many(data, timeout=timeout, version=version)


class BrokenCache:
    """A cache whose disk has failed."""

    def get_many(self, _keys: Any) -> dict[str, object]:
        raise OSError("disk failed")

    def set_many(self, _data: Any, timeout: Any = None) -> list[str]:
        raise OSError("disk failed")


def test_rounds_points_to_a_tenth_of_a_degree() -> None:
    assert grid_cell(CHICAGO) == (419, -876)
    assert cell_center((419, -876)) == CHICAGO_CELL
    assert cache_key((419, -876)) == "forecast:v1:419:-876"


def test_asks_for_cell_centers_over_the_whole_window() -> None:
    provider, weather = cached_provider()

    provider.hourly_forecasts(request(CHICAGO, OMAHA))

    assert weather.requests == [
        ForecastRequest((CHICAGO_CELL, OMAHA_CELL), THIS_HOUR, THIS_HOUR + FORECAST_WINDOW)
    ]


def test_gives_each_point_its_cells_forecast_for_the_hours_asked() -> None:
    provider, _weather = cached_provider()

    chicago, omaha = provider.hourly_forecasts(request(CHICAGO, OMAHA))

    assert chicago.point == CHICAGO
    assert omaha.point == OMAHA
    # From the departure to 48 hours later, both included, as the provider itself sends.
    assert [hour.time_utc for hour in chicago.hours] == [
        DEPARTURE_UTC + timedelta(hours=n) for n in range(49)
    ]
    assert chicago.hours[0].reading.wind_mph == CHICAGO_CELL.lat
    assert omaha.hours[0].reading.wind_mph == OMAHA_CELL.lat


def test_a_later_plan_within_the_hour_is_answered_from_the_cache() -> None:
    provider, weather = cached_provider()
    first = provider.hourly_forecasts(request(CHICAGO, OMAHA))

    later = provider.hourly_forecasts(request(NEAR_CHICAGO, OMAHA))

    assert len(weather.requests) == 1
    assert [forecast.hours for forecast in later] == [forecast.hours for forecast in first]


def test_points_in_one_cell_are_asked_once() -> None:
    provider, weather = cached_provider()

    chicago, near_chicago = provider.hourly_forecasts(request(CHICAGO, NEAR_CHICAGO))

    assert weather.requests[0].points == (CHICAGO_CELL,)
    assert chicago.hours == near_chicago.hours


def test_only_missing_cells_are_asked() -> None:
    provider, weather = cached_provider()
    provider.hourly_forecasts(request(CHICAGO))

    provider.hourly_forecasts(request(CHICAGO, OMAHA))

    assert [asked.points for asked in weather.requests] == [(CHICAGO_CELL,), (OMAHA_CELL,)]


def test_a_cached_forecast_that_ends_too_soon_is_asked_again() -> None:
    provider, weather = cached_provider()
    provider.hourly_forecasts(request(CHICAGO))
    past_the_window = THIS_HOUR + FORECAST_WINDOW + timedelta(hours=5)

    [forecast] = provider.hourly_forecasts(request(CHICAGO, end_utc=past_the_window))

    assert len(weather.requests) == 2
    assert weather.requests[1].end_utc == past_the_window
    assert forecast.hours[-1].time_utc == past_the_window


def test_entries_expire_after_one_hour() -> None:
    cache = RecordingCache()
    provider, _weather = cached_provider(cache)

    provider.hourly_forecasts(request(CHICAGO))

    assert cache.timeouts == [CACHE_TIMEOUT_SECONDS]
    assert CACHE_TIMEOUT_SECONDS == 60 * 60


def test_an_entry_in_another_shape_counts_as_missing() -> None:
    cache = new_cache()
    cache.set(cache_key(grid_cell(CHICAGO)), "not a forecast")
    provider, weather = cached_provider(cache)

    [forecast] = provider.hourly_forecasts(request(CHICAGO))

    assert len(weather.requests) == 1
    assert len(forecast.hours) == 49


def test_a_broken_cache_never_breaks_the_plan(caplog: pytest.LogCaptureFixture) -> None:
    provider, weather = cached_provider(BrokenCache())

    [forecast] = provider.hourly_forecasts(request(CHICAGO))

    assert len(weather.requests) == 1
    assert forecast.hours[0].reading.wind_mph == CHICAGO_CELL.lat
    assert "weather_cache read_failed" in caplog.text
    assert "weather_cache write_failed" in caplog.text


def test_no_points_ask_nothing() -> None:
    provider, weather = cached_provider()

    assert provider.hourly_forecasts(request()) == []
    assert weather.requests == []


def test_works_with_djangos_file_cache(tmp_path: Path) -> None:
    first, _ = cached_provider(FileBasedCache(str(tmp_path), {}))
    expected = first.hourly_forecasts(request(CHICAGO, OMAHA))

    # Another process (a new provider and cache object) reads the same files.
    second, weather = cached_provider(FileBasedCache(str(tmp_path), {}))
    answered = second.hourly_forecasts(request(CHICAGO, OMAHA))

    assert weather.requests == []
    assert answered == expected
