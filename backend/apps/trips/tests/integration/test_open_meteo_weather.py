"""Open-Meteo weather adapter against a real recorded response."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from apps.trips.domain.entities import GeoPoint, PointForecast, WeatherReading
from apps.trips.providers.interfaces import ForecastRequest
from apps.trips.providers.open_meteo.weather import (
    MAX_POINTS_PER_REQUEST,
    OpenMeteoWeatherProvider,
)
from core.errors import ProviderBadResponseError, ProviderRequestError
from core.http_client import HttpClient

from .recorded import FakeServer, load_fixture

FIXTURE = "open_meteo/forecast_chicago_omaha_denver.json"
CHICAGO = GeoPoint(41.8781, -87.6298)
OMAHA = GeoPoint(41.2565, -95.9345)
DENVER = GeoPoint(39.7392, -104.9903)
# A request that sends the start_hour (12:00) and end_hour (04:00) the fixture was
# recorded with.
RECORDED_REQUEST = ForecastRequest(
    points=(CHICAGO, OMAHA, DENVER),
    start_utc=datetime(2026, 12, 13, 11, 40, tzinfo=UTC),
    end_utc=datetime(2026, 12, 14, 3, 10, tzinfo=UTC),
)


def recorded_body() -> Any:
    return load_fixture(FIXTURE)


def forecasts_for(body: Any, request: ForecastRequest = RECORDED_REQUEST) -> list[PointForecast]:
    return OpenMeteoWeatherProvider(FakeServer(body).http_client()).hourly_forecasts(request)


class EchoServer:
    """Answers with one recorded location per requested point, numbered like Open-Meteo."""

    def __init__(self) -> None:
        self.template = recorded_body()[0]  # the first location has no location_id
        self.point_counts: list[int] = []

    def http_client(self) -> HttpClient:
        def handle(request: httpx.Request) -> httpx.Response:
            count = len(request.url.params["latitude"].split(","))
            self.point_counts.append(count)
            rest = [{**self.template, "location_id": index} for index in range(1, count)]
            return httpx.Response(200, json=[self.template, *rest])

        return HttpClient(
            client=httpx.Client(transport=httpx.MockTransport(handle)), sleep=lambda _: None
        )


def test_recorded_reply_gives_one_forecast_per_point_in_order() -> None:
    forecasts = forecasts_for(recorded_body())

    # The requested points come back, not Open-Meteo's grid cell centers.
    assert [forecast.point for forecast in forecasts] == [CHICAGO, OMAHA, DENVER]
    for forecast in forecasts:
        assert len(forecast.hours) == 17
        assert forecast.hours[0].time_utc == datetime(2026, 12, 13, 12, tzinfo=UTC)
        assert forecast.hours[-1].time_utc == datetime(2026, 12, 14, 4, tzinfo=UTC)


def test_readings_are_in_mph_and_inches() -> None:
    chicago = forecasts_for(recorded_body())[0]

    assert chicago.hours[0].reading == WeatherReading(
        wind_mph=6.5, wind_gust_mph=15.7, rain_in_per_hr=0.0, snow_in_per_hr=0.0
    )


def test_every_moment_in_the_window_has_a_reading() -> None:
    chicago = forecasts_for(recorded_body())[0]
    first, next_to_last, last = chicago.hours[0], chicago.hours[-2], chicago.hours[-1]

    # 11:40: 12:00 is both the nearest hour and the hour that covers it.
    assert chicago.reading_at(RECORDED_REQUEST.start_utc) == first.reading
    # 03:10: wind from 03:00, the nearest hour; gusts, rain and snow from 04:00.
    assert chicago.reading_at(RECORDED_REQUEST.end_utc) == replace(
        last.reading, wind_mph=next_to_last.reading.wind_mph
    )


def test_request_asks_for_our_units_and_whole_hours_around_the_window() -> None:
    server = FakeServer(recorded_body())
    OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(RECORDED_REQUEST)
    params = server.last_params

    assert params["latitude"] == "41.8781,41.2565,39.7392"
    assert params["longitude"] == "-87.6298,-95.9345,-104.9903"
    assert params["hourly"] == "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"
    assert params["timeformat"] == "unixtime"
    assert params["timezone"] == "GMT"
    assert params["start_hour"] == "2026-12-13T12:00"  # the hour nearest 11:40, for wind
    assert params["end_hour"] == "2026-12-14T04:00"  # the hour that covers 03:10, for rain


def test_window_on_the_hour_or_in_another_zone_is_sent_in_utc() -> None:
    server = FakeServer(recorded_body()[0])
    request = ForecastRequest(
        points=(CHICAGO,),
        start_utc=datetime(2026, 12, 13, 6, tzinfo=timezone(timedelta(hours=-6))),
        end_utc=datetime(2026, 12, 13, 15, tzinfo=UTC),
    )
    OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(request)

    assert server.last_params["start_hour"] == "2026-12-13T12:00"
    assert server.last_params["end_hour"] == "2026-12-13T15:00"


def test_window_start_reaches_back_to_the_nearest_hour_for_wind() -> None:
    server = FakeServer(recorded_body()[0])
    request = ForecastRequest(
        points=(CHICAGO,),
        start_utc=datetime(2026, 12, 13, 12, 20, tzinfo=UTC),
        end_utc=datetime(2026, 12, 13, 14, 20, tzinfo=UTC),
    )
    OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(request)

    assert server.last_params["start_hour"] == "2026-12-13T12:00"  # wind at 12:20
    assert server.last_params["end_hour"] == "2026-12-13T15:00"  # rain at 14:20


def test_one_point_reply_is_a_single_object() -> None:
    request = ForecastRequest((CHICAGO,), RECORDED_REQUEST.start_utc, RECORDED_REQUEST.end_utc)
    forecasts = forecasts_for(recorded_body()[0], request)

    assert len(forecasts) == 1
    assert len(forecasts[0].hours) == 17


def test_many_points_are_split_into_batches_and_keep_their_order() -> None:
    server = EchoServer()
    points = tuple(GeoPoint(30 + index * 0.01, -90.0) for index in range(120))
    request = ForecastRequest(points, RECORDED_REQUEST.start_utc, RECORDED_REQUEST.end_utc)

    forecasts = OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(request)

    assert server.point_counts == [MAX_POINTS_PER_REQUEST, MAX_POINTS_PER_REQUEST, 20]
    assert [forecast.point for forecast in forecasts] == list(points)


def test_no_points_makes_no_request() -> None:
    server = FakeServer(recorded_body())
    request = ForecastRequest((), RECORDED_REQUEST.start_utc, RECORDED_REQUEST.end_utc)

    assert OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(request) == []
    assert server.requests == []


def test_missing_values_become_none() -> None:
    body = recorded_body()
    hourly = body[0]["hourly"]
    hourly["wind_speed_10m"][0] = None
    hourly["showers"][1] = None
    hourly["snowfall"][2] = None

    chicago = forecasts_for(body)[0]

    assert chicago.hours[0].reading.wind_mph is None
    assert chicago.hours[1].reading.rain_in_per_hr is None  # rain known, showers missing
    assert chicago.hours[2].reading.snow_in_per_hr is None
    assert chicago.hours[1].reading.wind_mph == 6.5


def test_rain_is_rain_plus_showers() -> None:
    body = recorded_body()
    body[0]["hourly"]["rain"][0] = 0.12
    body[0]["hourly"]["showers"][0] = 0.05

    assert forecasts_for(body)[0].hours[0].reading.rain_in_per_hr == pytest.approx(0.17)


def snowfall_in_cm(body: Any) -> None:
    body[0]["hourly_units"]["snowfall"] = "cm"


def one_location_missing(body: Any) -> None:
    body.pop()


def locations_out_of_order(body: Any) -> None:
    body[1], body[2] = body[2], body[1]


def column_shorter_than_time(body: Any) -> None:
    body[0]["hourly"]["rain"].pop()


def hourly_block_missing(body: Any) -> None:
    del body[1]["hourly"]


def hours_out_of_order(body: Any) -> None:
    body[0]["hourly"]["time"].reverse()


@pytest.mark.parametrize(
    "break_body",
    [
        snowfall_in_cm,
        one_location_missing,
        locations_out_of_order,
        column_shorter_than_time,
        hourly_block_missing,
        hours_out_of_order,
    ],
)
def test_malformed_reply_raises_bad_response(break_body: Callable[[Any], None]) -> None:
    body = recorded_body()
    break_body(body)

    with pytest.raises(ProviderBadResponseError):
        forecasts_for(body)


def test_rejected_request_is_not_retried() -> None:
    # The error shape and reason from the Open-Meteo docs.
    reason = (
        "Cannot initialize WeatherVariable from invalid String value tempeture_2m for key hourly"
    )
    server = FakeServer({"error": True, "reason": reason}, 400)

    with pytest.raises(ProviderRequestError):
        OpenMeteoWeatherProvider(server.http_client()).hourly_forecasts(RECORDED_REQUEST)
    assert len(server.requests) == 1


def test_request_needs_timezone_aware_times_in_order() -> None:
    naive = datetime(2026, 12, 13, 12)
    with pytest.raises(ValueError, match="timezone-aware"):
        ForecastRequest((CHICAGO,), naive, RECORDED_REQUEST.end_utc)
    with pytest.raises(ValueError, match="before"):
        ForecastRequest((CHICAGO,), RECORDED_REQUEST.end_utc, RECORDED_REQUEST.start_utc)
