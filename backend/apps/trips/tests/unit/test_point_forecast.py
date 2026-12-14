"""Which hourly reading covers a moment on the road."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.trips.domain.entities import GeoPoint, HourlyWeather, PointForecast, WeatherReading

CENTRAL_STANDARD_TIME = timezone(timedelta(hours=-6))


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 13, hour, minute, tzinfo=UTC)


def forecast(*hours: int) -> PointForecast:
    """A forecast whose wind equals the reading's hour, so a result names its hour."""
    return PointForecast(
        point=GeoPoint(41.8781, -87.6298),
        hours=tuple(
            HourlyWeather(
                time_utc=at(hour),
                reading=WeatherReading(
                    wind_mph=float(hour),
                    wind_gust_mph=None,
                    rain_in_per_hr=0.0,
                    snow_in_per_hr=0.0,
                ),
            )
            for hour in hours
        ),
    )


def reading_hour(forecast: PointForecast, moment: datetime) -> float | None:
    reading = forecast.reading_at(moment)
    return None if reading is None else reading.wind_mph


@pytest.mark.parametrize(
    ("moment", "expected_hour"),
    [
        (at(12, 20), 13.0),  # the 13:00 reading covers 12:00 to 13:00
        (at(13), 13.0),  # on the hour: the reading at that time
        (at(11, 30), 12.0),  # before the first reading, inside the hour it covers
        (at(11), None),  # needs the 11:00 reading, which is not in the forecast
        (at(14, 1), None),  # after the last reading
        (datetime(2026, 12, 13, 6, 20, tzinfo=CENTRAL_STANDARD_TIME), 13.0),  # 12:20 UTC
    ],
)
def test_reading_at_picks_the_hour_that_covers_the_moment(
    moment: datetime, expected_hour: float | None
) -> None:
    assert reading_hour(forecast(12, 13, 14), moment) == expected_hour


def test_missing_hour_gives_none_instead_of_a_later_reading() -> None:
    gappy = forecast(12, 14)  # the 13:00 reading is missing

    assert reading_hour(gappy, at(12, 30)) is None
    assert reading_hour(gappy, at(13, 30)) == 14.0


def test_empty_forecast_gives_none() -> None:
    assert forecast().reading_at(at(12)) is None
