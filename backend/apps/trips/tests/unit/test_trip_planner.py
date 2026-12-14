"""The trip planner from request to recommendation, with fake providers."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from apps.trips.domain.corridor import MAX_HEATMAP_CELLS, corridor_grid
from apps.trips.domain.entities import GeoPoint, Route, WeatherReading
from apps.trips.domain.enums import RiskFactor, RiskLevel
from apps.trips.domain.heatmap import HEATMAP_HOUR_COUNT
from apps.trips.services.route_options import RouteOptionsFinder
from apps.trips.services.trip_planner import TOO_LONG_FOR_HEATMAP, TripPlanner, TripRequest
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
    max_heatmap_cells: int = MAX_HEATMAP_CELLS,
) -> tuple[TripPlanner, FakeRouting, FakeWeather]:
    routing = FakeRouting(routes if routes is not None else [STRAIGHT, BENDING_NORTH])
    weather = weather or FakeWeather()
    trip_planner = TripPlanner(
        geocoding=geocoding or FakeGeocoding(),
        weather=weather,
        route_finder=RouteOptionsFinder(routing),
        empty_truck_weight_lb=EMPTY_TRUCK_WEIGHT_LB,
        clock=lambda: NOW,
        max_heatmap_cells=max_heatmap_cells,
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


def test_weather_is_asked_once_for_checkpoints_and_cells_over_the_slider_window() -> None:
    trip_planner, _, weather = planner()

    plan = trip_planner.plan(REQUEST)

    (request,) = weather.requests
    checkpoint_points = [c.checkpoint.point for r in plan.routes for c in r.checkpoints]
    assert plan.heatmap is not None
    cell_points = [cell.center for cell in plan.heatmap.cells]
    # Shared ends are asked once; the cells come after the checkpoints.
    assert request.points == (*dict.fromkeys(checkpoint_points), *cell_points)
    # The trip takes about an hour, so the slider's 48 hours set the end.
    assert request.start_utc == DEPARTURE_UTC
    assert request.end_utc == DEPARTURE_UTC + timedelta(hours=48)


def test_weather_window_reaches_the_last_arrival_when_the_trip_is_longer() -> None:
    three_days = route_through([ORIGIN, DESTINATION], [72 * 3600])
    trip_planner, _, weather = planner(routes=[three_days])

    trip_planner.plan(REQUEST)

    (request,) = weather.requests
    assert abs(request.end_utc - three_days.arrival_utc) < timedelta(milliseconds=1)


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


def test_heatmap_covers_the_corridor_for_49_hours_from_departure() -> None:
    trip_planner, _, _ = planner()

    plan = trip_planner.plan(REQUEST)

    heatmap = plan.heatmap
    assert heatmap is not None
    expected = corridor_grid([route.route.geometry for route in plan.routes])
    assert expected is not None
    assert heatmap.cell_size_deg == expected.cell_size_deg
    assert [cell.center for cell in heatmap.cells] == list(expected.centers)
    assert heatmap.start_utc == DEPARTURE_UTC
    assert all(cell.levels == (RiskLevel.LOW,) * HEATMAP_HOUR_COUNT for cell in heatmap.cells)


@pytest.mark.parametrize(
    ("load_weight_lb", "windy_level"),
    [
        (20_000, RiskLevel.SEVERE),  # 50 mph alone is Severe
        (34_000, RiskLevel.NO_TRAVEL),  # over 30,000 lb at 45-54 mph is No Travel
    ],
)
def test_heatmap_levels_follow_the_hourly_weather_and_the_load(
    load_weight_lb: int, windy_level: RiskLevel
) -> None:
    wind_from = DEPARTURE_UTC + timedelta(hours=3)

    def wind_after_three_hours(_point: GeoPoint, hour: datetime) -> WeatherReading:
        return replace(CALM, wind_mph=50) if hour >= wind_from else CALM

    trip_planner, _, _ = planner(FakeWeather(wind_after_three_hours), routes=[STRAIGHT])

    plan = trip_planner.plan(replace(REQUEST, load_weight_lb=load_weight_lb))

    assert plan.heatmap is not None
    levels = plan.heatmap.cells[0].levels
    assert levels[:3] == (RiskLevel.LOW,) * 3
    assert levels[3:] == (windy_level,) * (HEATMAP_HOUR_COUNT - 3)


def test_heatmap_hours_past_the_end_of_the_forecast_are_unknown() -> None:
    last_hour = DEPARTURE_UTC + timedelta(hours=10)
    trip_planner, _, _ = planner(FakeWeather(last_hour=last_hour), routes=[STRAIGHT])

    plan = trip_planner.plan(REQUEST)

    assert plan.heatmap is not None
    levels = plan.heatmap.cells[0].levels
    assert levels[:11] == (RiskLevel.LOW,) * 11  # hours 0 to 10
    assert set(levels[11:]) == {RiskLevel.UNKNOWN}


def test_no_heatmap_and_a_note_when_the_corridor_needs_too_many_cells() -> None:
    trip_planner, _, weather = planner(max_heatmap_cells=0)

    plan = trip_planner.plan(REQUEST)

    assert plan.heatmap is None
    assert TOO_LONG_FOR_HEATMAP in plan.notes
    (request,) = weather.requests
    checkpoint_points = {c.checkpoint.point for r in plan.routes for c in r.checkpoints}
    assert set(request.points) == checkpoint_points  # no cells asked
