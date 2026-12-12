"""The trip planner from request to recommendation, with fake providers."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from apps.trips.domain.entities import GeoPoint, Route, WeatherReading
from apps.trips.domain.enums import RiskFactor, RiskLevel
from apps.trips.services.route_options import RouteOptionsFinder
from apps.trips.services.trip_planner import TripPlanner, TripRequest
from apps.trips.tests.builders import DEPARTURE_UTC, route_through
from apps.trips.tests.fakes import CALM, FakeGeocoding, FakeRouting, FakeWeather
from core.errors import InvalidInputError

ORIGIN = GeoPoint(40.0, -100.0)
DESTINATION = GeoPoint(40.0, -99.0)  # about 53 miles due east
EMPTY_TRUCK_WEIGHT_LB = 35_000
NOW = datetime(2026, 12, 12, 12, tzinfo=UTC)
# 06:00 in Chicago (CST, UTC-6) is DEPARTURE_UTC, 12:00 UTC.
REQUEST = TripRequest(
    origin=ORIGIN,
    destination=DESTINATION,
    departure_local=datetime(2026, 12, 13, 6),
    load_weight_lb=34_000,
    sample_interval_miles=25,
)
STRAIGHT = route_through([ORIGIN, GeoPoint(40.0, -99.5), DESTINATION], [1800, 1800])
BENDING_NORTH = route_through([ORIGIN, GeoPoint(40.3, -99.5), DESTINATION], [2100, 2100])


def windy_north_of(lat: float, wind_mph: float) -> Callable[[GeoPoint, datetime], WeatherReading]:
    """Weather that is calm except for strong wind north of a latitude."""

    def weather_at(point: GeoPoint, _hour: datetime) -> WeatherReading:
        return replace(CALM, wind_mph=wind_mph) if point.lat > lat else CALM

    return weather_at


def planner(
    weather: FakeWeather | None = None,
    routes: list[Route] | None = None,
    geocoding: FakeGeocoding | None = None,
) -> tuple[TripPlanner, FakeRouting, FakeWeather]:
    routing = FakeRouting(routes if routes is not None else [STRAIGHT, BENDING_NORTH])
    weather = weather or FakeWeather()
    trip_planner = TripPlanner(
        geocoding=geocoding or FakeGeocoding(),
        weather=weather,
        route_finder=RouteOptionsFinder(routing),
        empty_truck_weight_lb=EMPTY_TRUCK_WEIGHT_LB,
        clock=lambda: NOW,
    )
    return trip_planner, routing, weather


def test_plan_scores_checkpoints_and_recommends_the_calmer_route() -> None:
    trip_planner, _, _ = planner(FakeWeather(windy_north_of(40.1, wind_mph=40)))

    plan = trip_planner.plan(REQUEST)

    route_a, route_b = plan.routes
    assert [route.summary.label for route in plan.routes] == ["Route A", "Route B"]
    assert {c.risk.level for c in route_a.checkpoints} == {RiskLevel.LOW}
    windy = [c for c in route_b.checkpoints if c.risk.level is RiskLevel.HIGH]
    assert windy and all(c.risk.deciding_factor is RiskFactor.WIND for c in windy)
    assert plan.recommendation.recommended_route_id == "route-a"
    assert "fewest High miles" in plan.recommendation.reason
    assert plan.time_zone == "America/Chicago"


def test_load_rule_makes_a_windy_route_no_travel_and_excludes_it() -> None:
    # 50 mph is Severe on its own; with more than 30,000 lb of load it is No Travel.
    trip_planner, _, _ = planner(FakeWeather(windy_north_of(40.1, wind_mph=50)))

    plan = trip_planner.plan(REQUEST)

    assert plan.routes[1].summary.has_no_travel
    assert plan.recommendation.recommended_route_id == "route-a"
    assert plan.recommendation.excluded_route_ids == ("route-b",)


def test_routing_gets_utc_departure_and_the_whole_trucks_weight() -> None:
    trip_planner, routing, _ = planner()

    plan = trip_planner.plan(REQUEST)

    assert plan.departure_utc == DEPARTURE_UTC
    assert routing.requests[0].departure_utc == DEPARTURE_UTC
    assert routing.requests[0].gross_weight_lb == 34_000 + EMPTY_TRUCK_WEIGHT_LB


def test_weather_is_asked_once_for_each_point_over_the_trip_window() -> None:
    trip_planner, _, weather = planner()

    plan = trip_planner.plan(REQUEST)

    (request,) = weather.requests
    all_points = [c.checkpoint.point for route in plan.routes for c in route.checkpoints]
    assert len(request.points) == len(set(all_points)) < len(all_points)  # shared ends once
    assert request.start_utc == DEPARTURE_UTC
    last_arrival = max(route.route.arrival_utc for route in plan.routes)
    assert abs(request.end_utc - last_arrival) < timedelta(milliseconds=1)


def test_hours_past_the_end_of_the_forecast_are_unknown() -> None:
    # The forecast ends at 12:00 UTC; the trip starts then and lasts an hour.
    trip_planner, _, _ = planner(FakeWeather(last_hour=DEPARTURE_UTC), routes=[STRAIGHT])

    route = trip_planner.plan(REQUEST).routes[0]

    assert route.checkpoints[0].risk.level is RiskLevel.LOW
    assert route.checkpoints[-1].weather is None
    assert route.checkpoints[-1].risk.level is RiskLevel.UNKNOWN
    assert route.summary.unknown_miles > 0


@pytest.mark.parametrize(
    ("request_changes", "geocoding", "field", "message"),
    [
        ({"destination": GeoPoint(40.001, -100.0)}, None, "destination", "same place"),
        ({}, FakeGeocoding(time_zone=None), "origin", "time zone"),
        ({"departure_local": datetime(2026, 12, 12, 5, 44)}, None, "departure_local", "between"),
        ({"departure_local": datetime(2026, 12, 19, 6, 1)}, None, "departure_local", "between"),
    ],
)
def test_bad_requests_name_the_field(
    request_changes: dict[str, object],
    geocoding: FakeGeocoding | None,
    field: str,
    message: str,
) -> None:
    trip_planner, routing, _ = planner(geocoding=geocoding)

    with pytest.raises(InvalidInputError, match=message) as raised:
        trip_planner.plan(replace(REQUEST, **request_changes))

    assert raised.value.field == field
    assert routing.requests == []  # checked before any routing


def test_departure_message_states_the_allowed_range_in_local_time() -> None:
    trip_planner, _, _ = planner()

    with pytest.raises(InvalidInputError) as raised:
        trip_planner.plan(replace(REQUEST, departure_local=datetime(2026, 12, 25, 6)))

    assert raised.value.message == (
        "Departure must be between now and 7 days ahead: "
        "2026-12-12 06:00 to 2026-12-19 06:00 (America/Chicago)."
    )


def test_departure_a_few_minutes_ago_is_allowed() -> None:
    trip_planner, _, _ = planner()
    ten_minutes_ago = datetime(2026, 12, 12, 5, 50)  # NOW is 06:00 in Chicago

    plan = trip_planner.plan(replace(REQUEST, departure_local=ten_minutes_ago))

    assert plan.departure_utc == NOW - timedelta(minutes=10)


def test_time_skipped_by_daylight_saving_is_refused() -> None:
    planner_in_march = TripPlanner(
        geocoding=FakeGeocoding(),
        weather=FakeWeather(),
        route_finder=RouteOptionsFinder(FakeRouting([STRAIGHT])),
        empty_truck_weight_lb=EMPTY_TRUCK_WEIGHT_LB,
        clock=lambda: datetime(2026, 3, 7, tzinfo=UTC),
    )

    with pytest.raises(InvalidInputError, match="does not exist") as raised:
        planner_in_march.plan(replace(REQUEST, departure_local=datetime(2026, 3, 8, 2, 30)))

    assert raised.value.field == "departure_local"
