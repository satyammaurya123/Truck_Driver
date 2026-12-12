"""Open-Meteo Weather Forecast API adapter.

Docs: https://open-meteo.com/en/docs
Units, response shape and the inclusive end_hour were confirmed with real calls
(tests/fixtures/open_meteo). The free API is for non-commercial use, and its data is
CC BY 4.0, so the map must credit Open-Meteo. Commercial use needs a paid plan and a key.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from apps.trips.domain.entities import (
    ONE_HOUR,
    GeoPoint,
    HourlyWeather,
    PointForecast,
    WeatherReading,
)
from apps.trips.providers.interfaces import ForecastRequest, WeatherProvider
from core.errors import ProviderBadResponseError
from core.http_client import HttpClient

PROVIDER_NAME = "Open-Meteo"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WIND = "wind_speed_10m"  # value at the hour
GUSTS = "wind_gusts_10m"  # strongest gust of the hour before
RAIN = "rain"  # sum of the hour before
SHOWERS = "showers"  # sum of the hour before; rain from convective clouds
SNOWFALL = "snowfall"  # sum of the hour before; snow depth, not water equivalent
HOURLY_VARIABLES = (WIND, GUSTS, RAIN, SHOWERS, SNOWFALL)

# The units this adapter asks for, spelled as Open-Meteo returns them. A reply in
# other units would be scored wrongly, so it is rejected.
EXPECTED_UNITS = {
    "time": "unixtime",
    WIND: "mp/h",
    GUSTS: "mp/h",
    RAIN: "inch",
    SHOWERS: "inch",
    SNOWFALL: "inch",
}

# Open-Meteo documents no limit. 50 points keep the URL near 1 KB.
MAX_POINTS_PER_REQUEST = 50
# 4 decimals is about 11 m; Open-Meteo's weather grid cells are kilometers wide.
COORDINATE_DECIMALS = 4
HOUR_FORMAT = "%Y-%m-%dT%H:%M"


class OpenMeteoWeatherProvider(WeatherProvider):
    """Hourly wind, rain and snow from Open-Meteo, in mph and inches, with UTC times."""

    def __init__(self, http_client: HttpClient) -> None:
        self._http = http_client

    def hourly_forecasts(self, request: ForecastRequest) -> list[PointForecast]:
        forecasts: list[PointForecast] = []
        for first in range(0, len(request.points), MAX_POINTS_PER_REQUEST):
            batch = request.points[first : first + MAX_POINTS_PER_REQUEST]
            forecasts.extend(self._fetch_batch(batch, request))
        return forecasts

    def _fetch_batch(
        self, points: Sequence[GeoPoint], request: ForecastRequest
    ) -> list[PointForecast]:
        params = [
            ("latitude", ",".join(_format_coordinate(point.lat) for point in points)),
            ("longitude", ",".join(_format_coordinate(point.lng) for point in points)),
            ("hourly", ",".join(HOURLY_VARIABLES)),
            ("wind_speed_unit", "mph"),
            ("precipitation_unit", "inch"),
            ("timeformat", "unixtime"),
            ("timezone", "GMT"),  # start_hour and end_hour are read in this zone
            # Both ends are included. Each reading covers the hour before it, so the
            # first reading needed is the one at or after the start.
            ("start_hour", _covering_hour(request.start_utc).strftime(HOUR_FORMAT)),
            ("end_hour", _covering_hour(request.end_utc).strftime(HOUR_FORMAT)),
        ]
        payload = self._http.get_json(FORECAST_URL, params, provider=PROVIDER_NAME)
        try:
            # One point gives one object; several give a list in request order.
            items = payload if isinstance(payload, list) else [payload]
            if len(items) != len(points):
                raise ValueError("location count differs from the request")
            return [
                _parse_forecast(point, item, index)
                for index, (point, item) in enumerate(zip(points, items, strict=True))
            ]
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderBadResponseError(PROVIDER_NAME) from error


def _format_coordinate(degrees: float) -> str:
    return f"{degrees:.{COORDINATE_DECIMALS}f}"


def _covering_hour(moment: datetime) -> datetime:
    """The UTC hour mark at or after a moment: 13:00 for 12:20, and 13:00 for 13:00."""
    moment_utc = moment.astimezone(UTC)
    hour_mark = moment_utc.replace(minute=0, second=0, microsecond=0)
    return hour_mark if hour_mark == moment_utc else hour_mark + ONE_HOUR


def _parse_forecast(point: GeoPoint, item: dict[str, Any], index: int) -> PointForecast:
    # In a list reply Open-Meteo numbers locations from 0 and leaves the id out of
    # the first one, so a missing id means 0.
    if item.get("location_id", 0) != index:
        raise ValueError("locations are out of order")
    units = item["hourly_units"]
    if {name: units.get(name) for name in EXPECTED_UNITS} != EXPECTED_UNITS:
        raise ValueError("unexpected units")

    hourly = item["hourly"]
    columns = zip(hourly["time"], *(hourly[name] for name in HOURLY_VARIABLES), strict=True)
    hours = tuple(
        HourlyWeather(
            time_utc=datetime.fromtimestamp(time, UTC),
            reading=WeatherReading(
                wind_mph=_number(wind),
                wind_gust_mph=_number(gusts),
                rain_in_per_hr=_sum_or_none(_number(rain), _number(showers)),
                snow_in_per_hr=_number(snowfall),
            ),
        )
        for time, wind, gusts, rain, showers, snowfall in columns
    )
    if any(later.time_utc <= earlier.time_utc for earlier, later in pairwise(hours)):
        raise ValueError("hours are not in time order")
    # The requested point is kept: Open-Meteo answers with its grid cell's center.
    return PointForecast(point=point, hours=hours)


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _sum_or_none(rain: float | None, showers: float | None) -> float | None:
    # A missing part makes the total unknown; using the known part alone could
    # understate the rain.
    if rain is None or showers is None:
        return None
    return rain + showers
