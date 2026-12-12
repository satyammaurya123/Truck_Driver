"""HERE Routing API v8 adapter.

Docs: https://docs.here.com/routing/docs/routing-v8-truck-routing
Response shape confirmed against a recorded real response (tests/fixtures/here).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import flexpolyline

from apps.trips.domain.entities import GeoPoint, Route, RouteNotice, RouteSegment
from apps.trips.providers.interfaces import RoutingProvider, TruckRouteRequest
from core.errors import ProviderBadResponseError
from core.http_client import HttpClient

from .common import format_point

PROVIDER_NAME = "HERE routing"
ROUTES_URL = "https://router.hereapi.com/v8/routes"

KILOGRAMS_PER_POUND = 0.45359237
METERS_PER_MILE = 1609.344

# HERE splits a route into spans wherever a requested attribute changes. With only
# length and duration it returned one span for a 1,000-mile trip. Adding maxSpeed
# splits at speed-limit changes (28 to 85 spans in testing), so time is near-linear
# inside each span and ETAs can be interpolated by distance.
SPAN_ATTRIBUTES = "length,duration,maxSpeed"
CRITICAL_SEVERITY = "critical"


class HereRoutingProvider(RoutingProvider):
    """Truck routes from HERE, converted to domain Route objects in miles and UTC."""

    def __init__(self, http_client: HttpClient, api_key: str) -> None:
        self._http = http_client
        self._api_key = api_key

    def truck_routes(self, request: TruckRouteRequest) -> list[Route]:
        payload = self._http.get_json(ROUTES_URL, self._params(request), provider=PROVIDER_NAME)
        try:
            return [_parse_route(route) for route in payload["routes"]]
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise ProviderBadResponseError(PROVIDER_NAME) from error

    def _params(self, request: TruckRouteRequest) -> list[tuple[str, str]]:
        params = [
            ("transportMode", "truck"),
            ("origin", format_point(request.origin)),
            ("destination", format_point(request.destination)),
            ("departureTime", request.departure_utc.isoformat()),
            ("alternatives", str(request.alternatives)),
            ("return", "polyline,summary"),
            ("spans", SPAN_ATTRIBUTES),
            # HERE wants kilograms. The old truck[...] parameters are deprecated.
            ("vehicle[grossWeight]", str(round(request.gross_weight_lb * KILOGRAMS_PER_POUND))),
            ("apiKey", self._api_key),
        ]
        # passThrough: drive through the point without making a stop there.
        params += [("via", f"{format_point(point)}!passThrough=true") for point in request.via]
        return params


def _parse_route(route: dict[str, Any]) -> Route:
    sections: Sequence[dict[str, Any]] = route["sections"]
    geometry: list[GeoPoint] = []
    segments: list[RouteSegment] = []

    for section in sections:
        points = [GeoPoint(lat, lng) for lat, lng, *_ in flexpolyline.decode(section["polyline"])]
        first_index = len(geometry)
        # A section starts where the previous one ended; keep that shared point once.
        if geometry and points and points[0] == geometry[-1]:
            points = points[1:]
            first_index -= 1
        geometry.extend(points)
        segments.extend(_parse_segments(section, first_index))

    return Route(
        geometry=tuple(geometry),
        segments=tuple(segments),
        distance_miles=sum(s["summary"]["length"] for s in sections) / METERS_PER_MILE,
        duration_seconds=sum(s["summary"]["duration"] for s in sections),
        departure_utc=_parse_time(sections[0]["departure"]["time"]),
        arrival_utc=_parse_time(sections[-1]["arrival"]["time"]),
        notices=tuple(_parse_notice(n) for s in sections for n in s.get("notices", [])),
    )


def _parse_segments(section: dict[str, Any], first_index: int) -> list[RouteSegment]:
    # If HERE sends no spans, the whole section is one segment.
    spans = section.get("spans") or [
        {
            "offset": 0,
            "length": section["summary"]["length"],
            "duration": section["summary"]["duration"],
        }
    ]
    return [
        RouteSegment(
            start_point_index=first_index + span["offset"],
            distance_miles=span["length"] / METERS_PER_MILE,
            duration_seconds=span["duration"],
        )
        for span in spans
    ]


def _parse_time(value: str) -> datetime:
    # HERE gives local times with an offset, e.g. 2026-12-13T19:38:44-07:00.
    return datetime.fromisoformat(value).astimezone(UTC)


def _parse_notice(notice: dict[str, Any]) -> RouteNotice:
    return RouteNotice(
        code=notice["code"],
        title=notice.get("title", notice["code"]),
        is_critical=notice.get("severity") == CRITICAL_SEVERITY,
    )
