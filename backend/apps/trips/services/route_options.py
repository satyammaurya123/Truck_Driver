"""Finds up to three different truck routes, adding detours when HERE returns fewer."""

import logging
from dataclasses import dataclass, replace
from datetime import datetime

from apps.trips.domain.entities import GeoPoint, Route
from apps.trips.domain.geo import distance_miles, point_beside_midpoint, share_near
from apps.trips.domain.sampling import sample_route
from apps.trips.providers.interfaces import RoutingProvider, TruckRouteRequest
from core.errors import ProviderError, RouteNotFoundError

logger = logging.getLogger(__name__)

ROUTES_WANTED = 3
# A detour's via point sits to one side of the straight line's midpoint, this share
# of the straight-line distance away: about 180 miles for Chicago to Denver.
DETOUR_OFFSET_SHARE = 0.2
# A detour that takes more than 30% longer than the fastest route is not a real option.
MAX_DETOUR_TIME_RATIO = 1.3
# Overlap test: a point every 5 miles along the detour; a point within 3 miles of a
# route we have is on that route's road. 5-mile steps leave at most 2.5 miles to
# the nearest point of a route on the same road.
OVERLAP_STEP_MILES = 5.0
SAME_ROAD_MILES = 3.0
# A detour sharing more than 80% of its length with a route we have is a copy.
MAX_SHARED_SHARE = 0.8


@dataclass(frozen=True)
class RouteOptions:
    routes: tuple[Route, ...]  # HERE's main (fastest) route first
    notes: tuple[str, ...]  # why there are fewer than three, if so


class RouteOptionsFinder:
    """Asks HERE for the main route and two alternatives, then tries a detour to each side.

    HERE often returns fewer alternatives than asked for (Chicago to Denver gave 2).
    A detour forces the route through a point beside the straight line. It is kept
    only if it is not much slower and does not follow a route we already have.
    """

    def __init__(self, routing: RoutingProvider) -> None:
        self._routing = routing

    def find(
        self,
        origin: GeoPoint,
        destination: GeoPoint,
        departure_utc: datetime,
        gross_weight_lb: int,
    ) -> RouteOptions:
        request = TruckRouteRequest(
            origin=origin,
            destination=destination,
            departure_utc=departure_utc,
            gross_weight_lb=gross_weight_lb,
            alternatives=ROUTES_WANTED - 1,
        )
        routes = self._routing.truck_routes(request)[:ROUTES_WANTED]
        if not routes:
            raise RouteNotFoundError()

        overlap_points = [_overlap_points(route) for route in routes]
        for left in (True, False):
            if len(routes) == ROUTES_WANTED:
                break
            detour = self._detour(request, left=left)
            if detour is None or not _is_fast_enough(detour, routes):
                continue
            detour_points = _overlap_points(detour)
            if _follows_any(detour_points, overlap_points):
                continue
            routes.append(detour)
            overlap_points.append(detour_points)

        return RouteOptions(tuple(routes), _notes(len(routes)))

    def _detour(self, request: TruckRouteRequest, *, left: bool) -> Route | None:
        offset_miles = DETOUR_OFFSET_SHARE * distance_miles(request.origin, request.destination)
        via = point_beside_midpoint(request.origin, request.destination, offset_miles, left=left)
        try:
            routes = self._routing.truck_routes(replace(request, alternatives=0, via=(via,)))
        except ProviderError as error:
            # The main routes are already here; a failed detour only means fewer options.
            logger.warning("Detour route failed: %s", error.code)
            return None
        return routes[0] if routes else None


def _overlap_points(route: Route) -> list[GeoPoint]:
    return [checkpoint.point for checkpoint in sample_route(route, OVERLAP_STEP_MILES)]


def _is_fast_enough(detour: Route, routes: list[Route]) -> bool:
    fastest_seconds = min(route.duration_seconds for route in routes)
    return detour.duration_seconds <= MAX_DETOUR_TIME_RATIO * fastest_seconds


def _follows_any(points: list[GeoPoint], routes_points: list[list[GeoPoint]]) -> bool:
    return any(
        share_near(points, route_points, SAME_ROAD_MILES) > MAX_SHARED_SHARE
        for route_points in routes_points
    )


def _notes(route_count: int) -> tuple[str, ...]:
    if route_count == ROUTES_WANTED:
        return ()
    found = (
        "Only 1 route was found" if route_count == 1 else f"Only {route_count} routes were found"
    )
    return (
        f"{found}. Detours to either side were more than "
        f"{round((MAX_DETOUR_TIME_RATIO - 1) * 100)}% slower, followed the same roads, "
        "or could not be planned.",
    )
