"""The trips API over HTTP, with the planner and geocoder built on fakes."""

import gzip
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.trips.api import views
from apps.trips.domain.corridor import MAX_HEATMAP_CELLS
from apps.trips.domain.entities import GeoPoint, Place
from apps.trips.services.route_options import RouteOptionsFinder
from apps.trips.services.trip_planner import TOO_LONG_FOR_HEATMAP, TripPlanner
from apps.trips.tests.builders import route_through
from apps.trips.tests.fakes import FakeGeocoding, FakeRouting, FakeWeather
from core.errors import ProviderUnavailableError

PLAN_URL = "/api/trips/plan"
GEOCODE_URL = "/api/geocode"
HEALTH_URL = "/api/health"
ORIGIN = GeoPoint(40.0, -100.0)
DESTINATION = GeoPoint(40.0, -99.0)
ROUTE = route_through([ORIGIN, GeoPoint(40.0, -99.5), DESTINATION], [1800, 1800])
VALID_BODY: dict[str, Any] = {
    "origin": {"lat": 40.0, "lng": -100.0, "label": "Origin, NE"},
    "destination": {"lat": 40.0, "lng": -99.0, "label": "Destination, NE"},
    "departure_local": "2026-12-13T06:00",
    "load_weight_lb": 34000,
    "sample_interval_miles": 25,
}


def fake_planner(
    routing: FakeRouting | None = None, max_heatmap_cells: int = MAX_HEATMAP_CELLS
) -> TripPlanner:
    return TripPlanner(
        geocoding=FakeGeocoding(),
        weather=FakeWeather(),
        route_finder=RouteOptionsFinder(routing or FakeRouting([ROUTE])),
        empty_truck_weight_lb=35_000,
        clock=lambda: datetime(2026, 12, 12, 12, tzinfo=UTC),
        max_heatmap_cells=max_heatmap_cells,
    )


@pytest.fixture
def use_planner(monkeypatch: pytest.MonkeyPatch) -> Callable[[TripPlanner], None]:
    def use(planner: TripPlanner) -> None:
        monkeypatch.setattr(views, "build_trip_planner", lambda: planner)

    use(fake_planner())
    return use


def post_plan(body: dict[str, Any]) -> Any:
    return APIClient().post(PLAN_URL, body, format="json")


def error_of(response: Any) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


@pytest.mark.usefixtures("use_planner")
def test_plan_returns_routes_checkpoints_and_a_recommendation() -> None:
    response = post_plan(VALID_BODY)

    assert response.status_code == 200
    body = response.json()
    assert body["time_zone"] == "America/Chicago"
    assert body["departure_utc"] == "2026-12-13T12:00:00Z"
    assert body["recommended_route_id"] == "route-a"
    assert body["recommendation_reason"]
    (route,) = body["routes"]
    assert route["id"] == "route-a"
    assert route["label"] == "Route A"
    assert route["miles_by_level"]["low"] == route["distance_miles"]
    assert route["geometry"][0] == [-100.0, 40.0]  # [lng, lat]
    first = route["checkpoints"][0]
    assert first == {
        "mile": 0.0,
        "lat": 40.0,
        "lng": -100.0,
        "eta_utc": "2026-12-13T12:00:00Z",
        "risk_level": "low",
        "deciding_factor": "wind",
        "missing_factors": [],
        "weather": {
            "wind_mph": 5.0,
            "wind_gust_mph": 10.0,
            "rain_in_per_hr": 0.0,
            "snow_in_per_hr": 0.0,
        },
    }
    assert route["checkpoints"][-1]["mile"] == route["distance_miles"]


@pytest.mark.usefixtures("use_planner")
def test_plan_has_a_compact_heatmap() -> None:
    heatmap = post_plan(VALID_BODY).json()["heatmap"]

    assert heatmap["start_utc"] == "2026-12-13T12:00:00Z"  # hour 0 is the departure
    assert heatmap["hour_count"] == 49
    assert heatmap["cell_size_deg"] == 0.25
    assert heatmap["levels"] == ["low", "moderate", "high", "severe", "no_travel", "unknown"]
    assert heatmap["cells"]
    for cell in heatmap["cells"]:
        assert set(cell) == {"lat", "lng", "hours"}
        assert isinstance(cell["lat"], float) and isinstance(cell["lng"], float)
        assert cell["hours"] == [0] * 49  # calm weather: index 0, "low"


def test_heatmap_is_null_with_a_note_when_the_trip_is_too_long(
    use_planner: Callable[[TripPlanner], None],
) -> None:
    # Along 40.5 degrees north, so even 1.0-degree cells have one center on the route.
    route = route_through([GeoPoint(40.5, -100.0), GeoPoint(40.5, -99.0)], [3600])
    use_planner(fake_planner(FakeRouting([route]), max_heatmap_cells=0))

    body = post_plan(VALID_BODY).json()

    assert body["heatmap"] is None
    assert TOO_LONG_FOR_HEATMAP in body["notes"]


@pytest.mark.usefixtures("use_planner")
def test_sample_interval_defaults_to_25_miles() -> None:
    body = {key: value for key, value in VALID_BODY.items() if key != "sample_interval_miles"}

    miles = [c["mile"] for c in post_plan(body).json()["routes"][0]["checkpoints"]]

    assert miles[:3] == [0.0, 25.0, 50.0]


@pytest.mark.usefixtures("use_planner")
@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"load_weight_lb": 0}, "load_weight_lb"),
        ({"load_weight_lb": 60_001}, "load_weight_lb"),
        ({"sample_interval_miles": 30}, "sample_interval_miles"),
        ({"departure_local": "2026-12-13T06:00-06:00"}, "departure_local"),  # has a zone
        ({"departure_local": "tomorrow"}, "departure_local"),
        ({"origin": {"lat": 91, "lng": -100.0}}, "origin.lat"),
        ({"destination": None}, "destination"),
    ],
)
def test_invalid_input_names_the_field(changes: dict[str, Any], field: str) -> None:
    response = post_plan({**VALID_BODY, **changes})

    assert response.status_code == 400
    error = error_of(response)
    assert error["code"] == "invalid_input"
    assert error["field"] == field
    assert error["message"]


@pytest.mark.usefixtures("use_planner")
def test_planner_rules_use_the_same_error_shape() -> None:
    response = post_plan({**VALID_BODY, "departure_local": "2027-01-30T06:00"})

    assert response.status_code == 400
    assert error_of(response)["field"] == "departure_local"
    assert "between now and 7 days ahead" in error_of(response)["message"]


def test_provider_failure_becomes_a_clear_error(
    use_planner: Callable[[TripPlanner], None],
) -> None:
    class DownRouting(FakeRouting):
        def truck_routes(self, request: Any) -> list[Any]:
            raise ProviderUnavailableError("HERE routing")

    use_planner(fake_planner(DownRouting([])))

    response = post_plan(VALID_BODY)

    assert response.status_code == 502
    assert error_of(response) == {
        "code": "provider_unavailable",
        "message": "HERE routing is unavailable right now. Please try again.",
        "field": None,
    }


def test_unexpected_error_is_a_json_500(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> TripPlanner:
        raise RuntimeError("bug")

    monkeypatch.setattr(views, "build_trip_planner", broken)

    response = post_plan(VALID_BODY)

    assert response.status_code == 500
    assert error_of(response)["code"] == "internal_error"


def test_wrong_method_and_bad_json_use_the_error_shape() -> None:
    client = APIClient()

    wrong_method = client.get(PLAN_URL)
    bad_json = client.post(PLAN_URL, "{not json", content_type="application/json")

    assert wrong_method.status_code == 405
    assert error_of(wrong_method)["code"] == "method_not_allowed"
    assert bad_json.status_code == 400
    assert error_of(bad_json)["code"] == "parse_error"


def test_geocode_returns_places(monkeypatch: pytest.MonkeyPatch) -> None:
    denver = Place("Denver, CO, United States", GeoPoint(39.7392, -104.9903), "America/Denver")
    geocoding = FakeGeocoding(places=[denver])
    monkeypatch.setattr(views, "build_geocoder", lambda: geocoding)

    response = APIClient().get(GEOCODE_URL, {"q": "Denv"})

    assert response.status_code == 200
    assert response.json() == {
        "places": [
            {
                "label": "Denver, CO, United States",
                "lat": 39.7392,
                "lng": -104.9903,
                "time_zone": "America/Denver",
            }
        ]
    }
    assert geocoding.queries == [("Denv", 5)]


def test_geocode_sends_null_when_the_time_zone_is_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    somewhere = Place("Somewhere, US", GeoPoint(40.0, -100.0), None)
    monkeypatch.setattr(views, "build_geocoder", lambda: FakeGeocoding(places=[somewhere]))

    response = APIClient().get(GEOCODE_URL, {"q": "Some"})

    assert response.json()["places"][0]["time_zone"] is None


@pytest.mark.parametrize("params", [{}, {"q": "D"}, {"q": "   "}])
def test_geocode_needs_at_least_two_characters(
    monkeypatch: pytest.MonkeyPatch, params: dict[str, str]
) -> None:
    monkeypatch.setattr(views, "build_geocoder", FakeGeocoding)

    response = APIClient().get(GEOCODE_URL, params)

    assert response.status_code == 400
    assert error_of(response)["field"] == "q"


def test_health_answers_without_calling_any_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_provider() -> None:
        raise AssertionError("the health check must not build a provider")

    monkeypatch.setattr(views, "build_trip_planner", no_provider)
    monkeypatch.setattr(views, "build_geocoder", no_provider)

    response = APIClient().get(HEALTH_URL)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.usefixtures("use_planner")
def test_answers_are_gzipped_for_browsers_that_accept_it() -> None:
    response = APIClient().post(PLAN_URL, VALID_BODY, format="json", HTTP_ACCEPT_ENCODING="gzip")

    assert response.status_code == 200
    assert response["Content-Encoding"] == "gzip"
    # Caches must keep the plain and the gzipped answer apart.
    assert "Accept-Encoding" in response["Vary"]
    plan = json.loads(gzip.decompress(response.content))
    assert plan["recommended_route_id"] == "route-a"


@pytest.mark.usefixtures("use_planner")
def test_answers_stay_plain_for_clients_without_gzip() -> None:
    response = post_plan(VALID_BODY)

    assert not response.has_header("Content-Encoding")
    assert response.json()["recommended_route_id"] == "route-a"


def test_short_answers_are_not_gzipped() -> None:
    # Django leaves answers under 200 bytes alone: gzip would make them longer.
    response = APIClient().get(HEALTH_URL, HTTP_ACCEPT_ENCODING="gzip")

    assert not response.has_header("Content-Encoding")
