"""HERE routing adapter against a real recorded response (Chicago to Denver, truck, 69,000 lb)."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import flexpolyline
import pytest

from apps.trips.domain.entities import GeoPoint, Route
from apps.trips.providers.here.routing import HereRoutingProvider
from apps.trips.providers.interfaces import TruckRouteRequest
from core.errors import ProviderBadResponseError, ProviderRequestError

from .recorded import FakeServer, load_fixture

CHICAGO = GeoPoint(41.8781, -87.6298)
DENVER = GeoPoint(39.7392, -104.9903)
DEPARTURE_UTC = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)  # 06:00 in Chicago
FIXTURE = "here/routes_chicago_denver.json"

# The same request used to record the fixture: 34,000 lb load + 35,000 lb truck.
RECORDED_REQUEST = TruckRouteRequest(
    origin=CHICAGO,
    destination=DENVER,
    departure_utc=DEPARTURE_UTC,
    gross_weight_lb=69_000,
    alternatives=2,
)


def plan(server: FakeServer, route_request: TruckRouteRequest = RECORDED_REQUEST) -> list[Route]:
    provider = HereRoutingProvider(server.http_client(), api_key="test-key")
    return provider.truck_routes(route_request)


def test_parses_every_route_in_miles_seconds_and_utc() -> None:
    routes = plan(FakeServer(load_fixture(FIXTURE)))

    assert len(routes) == 2  # HERE returned only one alternative for this trip
    main = routes[0]
    assert main.distance_miles == pytest.approx(1_616_898 / 1_609.344)  # about 1,004.7 miles
    assert main.duration_seconds == 52_724
    assert main.departure_utc == DEPARTURE_UTC
    # HERE gives 19:38:44-07:00 (Denver time); that is 02:38:44 UTC the next day.
    assert main.arrival_utc == datetime(2026, 12, 14, 2, 38, 44, tzinfo=UTC)
    assert main.notices == ()


def test_geometry_runs_from_origin_to_destination() -> None:
    main = plan(FakeServer(load_fixture(FIXTURE)))[0]
    assert len(main.geometry) == 7_609
    assert main.geometry[0] == GeoPoint(41.878101, -87.629768)
    assert main.geometry[-1] == GeoPoint(39.73846, -104.99024)


def test_segments_cover_the_whole_route_in_order() -> None:
    for route in plan(FakeServer(load_fixture(FIXTURE))):
        starts = [segment.start_point_index for segment in route.segments]
        assert starts[0] == 0
        assert starts == sorted(set(starts))
        assert starts[-1] < len(route.geometry)
        assert sum(s.distance_miles for s in route.segments) == pytest.approx(route.distance_miles)
        assert sum(s.duration_seconds for s in route.segments) == route.duration_seconds


def test_request_uses_truck_mode_kilograms_and_utc_departure() -> None:
    server = FakeServer(load_fixture(FIXTURE))
    plan(server)
    params = server.last_params

    assert params["transportMode"] == "truck"
    assert params["origin"] == "41.8781,-87.6298"
    assert params["destination"] == "39.7392,-104.9903"
    assert params["alternatives"] == "2"
    assert params["departureTime"] == "2026-12-13T12:00:00+00:00"
    assert params["return"] == "polyline,summary"
    assert params["spans"] == "length,duration,maxSpeed"
    assert params["vehicle[grossWeight]"] == "31298"  # 69,000 lb in kg
    assert params["apiKey"] == "test-key"
    assert "via" not in params


def test_via_points_are_sent_as_pass_through_waypoints() -> None:
    server = FakeServer(load_fixture(FIXTURE))
    detour = replace(RECORDED_REQUEST, via=(GeoPoint(40.8136, -96.7026), GeoPoint(40.0, -100.0)))
    plan(server, detour)
    assert server.last_params.get_list("via") == [
        "40.8136,-96.7026!passThrough=true",
        "40.0,-100.0!passThrough=true",
    ]


def test_sections_are_joined_without_repeating_the_shared_point() -> None:
    first = [(41.0, -87.0), (41.0, -88.0), (41.0, -89.0)]
    second = [(41.0, -89.0), (41.0, -90.0)]
    body = {
        "routes": [
            {
                "sections": [
                    _section(first, "06:00:00-06:00", "07:00:00-06:00", length_m=2_000),
                    _section(second, "07:00:00-06:00", "08:00:00-06:00", length_m=1_000),
                ]
            }
        ]
    }
    route = plan(FakeServer(body))[0]

    assert [(p.lat, p.lng) for p in route.geometry] == [*first, (41.0, -90.0)]
    # The second section's spans start at the shared point, index 2.
    assert [s.start_point_index for s in route.segments] == [0, 2]
    assert route.duration_seconds == 7_200
    assert route.arrival_utc == datetime(2026, 12, 13, 14, 0, tzinfo=UTC)


def test_critical_notices_are_kept() -> None:
    body = load_fixture(FIXTURE)
    body["routes"][0]["sections"][0]["notices"] = [
        {"title": "Violated vehicle restriction.", "code": "violatedVehicleRestriction",
         "severity": "critical"}
    ]  # fmt: skip
    notice = plan(FakeServer(body))[0].notices[0]
    assert notice.code == "violatedVehicleRestriction"
    assert notice.is_critical


def test_no_route_found_returns_empty_list() -> None:
    assert plan(FakeServer({"routes": []})) == []


def test_unexpected_shape_raises_bad_response() -> None:
    with pytest.raises(ProviderBadResponseError):
        plan(FakeServer({"routes": [{"sections": [{"summary": {}}]}]}))


def test_rejected_key_raises_request_error() -> None:
    with pytest.raises(ProviderRequestError):
        plan(FakeServer({"error": "Unauthorized"}, status_code=401))


def test_naive_departure_time_is_rejected() -> None:
    with pytest.raises(ValueError):
        replace(RECORDED_REQUEST, departure_utc=datetime(2026, 12, 13, 6, 0))


def _section(
    points: list[tuple[float, float]], depart: str, arrive: str, length_m: int
) -> dict[str, Any]:
    return {
        "departure": {"time": f"2026-12-13T{depart}"},
        "arrival": {"time": f"2026-12-13T{arrive}"},
        "summary": {"duration": 3_600, "length": length_m},
        "polyline": flexpolyline.encode(points),
        "spans": [{"offset": 0, "length": length_m, "duration": 3_600}],
    }
