"""HERE Geocoding and Search API v7 adapter.

Docs: https://docs.here.com/geocoding-and-search/docs/here-geocoding-and-search-api-v7-endpoints
Autosuggest is used for search because it handles partly typed text: in testing,
"Denv" gave Denver, while the geocode endpoint gave "Dent, MN".
"""

from typing import Any

from apps.trips.domain.entities import GeoPoint, Place
from apps.trips.providers.interfaces import GeocodingProvider
from core.errors import ProviderBadResponseError
from core.http_client import HttpClient

from .common import format_point

PROVIDER_NAME = "HERE geocoding"
AUTOSUGGEST_URL = "https://autosuggest.search.hereapi.com/v1/autosuggest"
REVGEOCODE_URL = "https://revgeocode.search.hereapi.com/v1/revgeocode"

COUNTRY_FILTER = "countryCode:USA"
# Autosuggest needs a focus point when filtering by country. The middle of the
# contiguous US avoids favoring any one region.
US_CENTER = GeoPoint(39.8283, -98.5795)


class HereGeocodingProvider(GeocodingProvider):
    """Address suggestions and time zones from HERE, limited to the USA."""

    def __init__(self, http_client: HttpClient, api_key: str) -> None:
        self._http = http_client
        self._api_key = api_key

    def suggest(self, query: str, limit: int) -> list[Place]:
        params = [
            ("q", query),
            ("at", format_point(US_CENTER)),
            ("in", COUNTRY_FILTER),
            ("limit", str(limit)),
            ("show", "tz"),
            ("apiKey", self._api_key),
        ]
        payload = self._http.get_json(AUTOSUGGEST_URL, params, provider=PROVIDER_NAME)
        try:
            # Query suggestions (such as "Denver restaurants") have no position, and a
            # route needs a point, so they are skipped.
            return [_parse_place(item) for item in payload["items"] if "position" in item][:limit]
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderBadResponseError(PROVIDER_NAME) from error

    def time_zone_at(self, point: GeoPoint) -> str | None:
        params = [
            ("at", format_point(point)),
            ("limit", "1"),
            ("show", "tz"),
            ("apiKey", self._api_key),
        ]
        payload = self._http.get_json(REVGEOCODE_URL, params, provider=PROVIDER_NAME)
        try:
            items = payload["items"]
            if not items or "timeZone" not in items[0]:
                return None
            name: str = items[0]["timeZone"]["name"]
            return name
        except (KeyError, TypeError) as error:
            raise ProviderBadResponseError(PROVIDER_NAME) from error


def _parse_place(item: dict[str, Any]) -> Place:
    time_zone = item.get("timeZone")
    return Place(
        label=item.get("address", {}).get("label") or item["title"],
        point=GeoPoint(item["position"]["lat"], item["position"]["lng"]),
        time_zone=time_zone["name"] if time_zone else None,
    )
