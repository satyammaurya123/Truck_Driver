"""Which hourly readings give the weather at a moment on the road."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.trips.domain.entities import GeoPoint, HourlyWeather, PointForecast, WeatherReading

CENTRAL_STANDARD_TIME = timezone(timedelta(hours=-6))
INDIA_STANDARD_TIME = timezone(timedelta(hours=5, minutes=30))


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 13, hour, minute, tzinfo=UTC)


def forecast(*hours: int) -> PointForecast:
    """A forecast whose every value equals its hour, so a result shows where it came from."""
    return PointForecast(
        point=GeoPoint(41.8781, -87.6298),
        hours=tuple(
            HourlyWeather(
                time_utc=at(hour),
                reading=WeatherReading(
                    wind_mph=float(hour),
                    wind_gust_mph=float(hour),
                    rain_in_per_hr=float(hour),
                    snow_in_per_hr=float(hour),
                ),
            )
            for hour in hours
        ),
    )


def source_hours(forecast: PointForecast, moment: datetime) -> tuple[float, float] | None:
    """The hours the wind and the rain were read from, or None if there is no reading."""
    reading = forecast.reading_at(moment)
    if reading is None:
        return None
    assert reading.wind_mph is not None
    assert reading.rain_in_per_hr is not None
    return reading.wind_mph, reading.rain_in_per_hr


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (at(12, 20), (12.0, 13.0)),  # wind from the nearest hour, rain from 12:00-13:00
        (at(12, 40), (13.0, 13.0)),  # 13:00 is nearest
        (at(12, 30), (13.0, 13.0)),  # halfway goes to the later hour
        (at(13), (13.0, 13.0)),  # on the hour: the reading at that time
        (at(11, 30), (12.0, 12.0)),  # before the first reading, inside the hour it covers
        (at(11, 20), None),  # the wind needs 11:00, which is not in the forecast
        (at(11), None),  # the rain needs 11:00
        (at(14, 1), None),  # the rain needs 15:00
        (datetime(2026, 12, 13, 6, 20, tzinfo=CENTRAL_STANDARD_TIME), (12.0, 13.0)),  # 12:20 UTC
        (datetime(2026, 12, 13, 17, 50, tzinfo=INDIA_STANDARD_TIME), (12.0, 13.0)),  # 12:20 UTC
    ],
)
def test_reading_at_takes_wind_from_the_nearest_hour_and_rain_from_the_covering_hour(
    moment: datetime, expected: tuple[float, float] | None
) -> None:
    assert source_hours(forecast(12, 13, 14), moment) == expected


def test_gusts_and_snow_come_from_the_covering_hour_like_rain() -> None:
    reading = forecast(12, 13, 14).reading_at(at(12, 20))

    assert reading is not None
    assert reading.wind_gust_mph == 13.0
    assert reading.snow_in_per_hr == 13.0


def test_missing_hour_gives_none_instead_of_another_hour() -> None:
    gappy = forecast(12, 14)  # the 13:00 reading is missing

    assert source_hours(gappy, at(12, 30)) is None  # rain and wind need 13:00
    assert source_hours(gappy, at(13, 20)) is None  # wind needs 13:00
    assert source_hours(gappy, at(13, 40)) == (14.0, 14.0)


def test_empty_forecast_gives_none() -> None:
    assert forecast().reading_at(at(12)) is None


def test_moment_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        forecast(12, 13).reading_at(datetime(2026, 12, 13, 12, 20))
