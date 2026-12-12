"""Main route, alternatives and detours, without the network."""

import pytest

from apps.trips.domain.entities import GeoPoint, Route
from apps.trips.services.route_options import RouteOptionsFinder
from apps.trips.tests.builders import DEPARTURE_UTC, route_through
from apps.trips.tests.fakes import FakeRouting
from core.errors import ProviderUnavailableError, RouteNotFoundError

ORIGIN = GeoPoint(40.0, -100.0)
DESTINATION = GeoPoint(40.0, -98.0)  # about 106 miles due east
GROSS_WEIGHT_LB = 69_000
HOUR = 3600


def via(lat: float, *, seconds: int = HOUR) -> Route:
    """A route from ORIGIN to DESTINATION bending through latitude lat halfway."""
    return route_through([ORIGIN, GeoPoint(lat, -99.0), DESTINATION], [seconds, seconds])


MAIN = via(40.0)
NORTH = via(40.6)  # about 41 miles north of the main road at its middle
SOUTH = via(39.4)
NEAR_MAIN = via(40.01)  # within a mile of the main road all the way


def find(routing: FakeRouting) -> list[Route]:
    options = RouteOptionsFinder(routing).find(ORIGIN, DESTINATION, DEPARTURE_UTC, GROSS_WEIGHT_LB)
    return list(options.routes)


def test_three_routes_from_here_need_no_detour() -> None:
    routing = FakeRouting([MAIN, NORTH, SOUTH])

    options = RouteOptionsFinder(routing).find(ORIGIN, DESTINATION, DEPARTURE_UTC, GROSS_WEIGHT_LB)

    assert options.routes == (MAIN, NORTH, SOUTH)
    assert options.notes == ()
    assert len(routing.requests) == 1


def test_first_request_asks_for_two_alternatives_with_the_trip_details() -> None:
    routing = FakeRouting([MAIN, NORTH, SOUTH])
    find(routing)

    request = routing.requests[0]
    assert request.alternatives == 2
    assert request.via == ()
    assert request.departure_utc == DEPARTURE_UTC
    assert request.gross_weight_lb == GROSS_WEIGHT_LB


def test_detours_go_left_then_right_and_a_new_road_is_kept() -> None:
    # Travelling east, left is north. The north detour copies NORTH; the south one is new.
    routing = FakeRouting([MAIN, NORTH], detour=lambda point: [NORTH if point.lat > 40 else SOUTH])

    assert find(routing) == [MAIN, NORTH, SOUTH]
    left, right = routing.requests[1].via[0], routing.requests[2].via[0]
    assert left.lat > 40 > right.lat
    assert routing.requests[1].alternatives == 0


def test_detour_that_follows_a_route_we_have_is_dropped() -> None:
    routing = FakeRouting([MAIN], detour=lambda _point: [NEAR_MAIN])

    options = RouteOptionsFinder(routing).find(ORIGIN, DESTINATION, DEPARTURE_UTC, GROSS_WEIGHT_LB)

    assert options.routes == (MAIN,)
    assert options.notes == (
        "Only 1 route was found. Detours to either side were more than 30% slower, "
        "followed the same roads, or could not be planned.",
    )


def test_detour_much_slower_than_the_fastest_route_is_dropped() -> None:
    slow_south = via(39.4, seconds=2 * HOUR)  # twice as long as MAIN
    routing = FakeRouting([MAIN], detour=lambda point: [NORTH if point.lat > 40 else slow_south])

    assert find(routing) == [MAIN, NORTH]


def test_failed_detour_is_skipped() -> None:
    def detour(point: GeoPoint) -> list[Route]:
        if point.lat > 40:
            raise ProviderUnavailableError("HERE routing")
        return [SOUTH]

    assert find(FakeRouting([MAIN], detour=detour)) == [MAIN, SOUTH]


def test_no_route_at_all_is_an_error() -> None:
    with pytest.raises(RouteNotFoundError):
        find(FakeRouting([]))
