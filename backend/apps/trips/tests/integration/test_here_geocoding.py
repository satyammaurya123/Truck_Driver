"""HERE geocoding adapter against real recorded responses."""

import pytest

from apps.trips.domain.entities import GeoPoint, Place
from apps.trips.providers.here.geocoding import HereGeocodingProvider
from core.errors import ProviderBadResponseError

from .recorded import FakeServer, load_fixture


def provider(server: FakeServer) -> HereGeocodingProvider:
    return HereGeocodingProvider(server.http_client(), api_key="test-key")


def test_partly_typed_text_suggests_places_with_time_zones() -> None:
    # Recorded for q="Denv".
    places = provider(FakeServer(load_fixture("here/autosuggest_denv.json"))).suggest("Denv", 5)

    assert len(places) == 3
    assert places[0] == Place(
        label="Denver, CO, United States",
        point=GeoPoint(39.74001, -104.99202),
        time_zone="America/Denver",
    )


def test_suggest_request_is_limited_to_the_usa() -> None:
    server = FakeServer(load_fixture("here/autosuggest_denv.json"))
    provider(server).suggest("Denv", 5)
    params = server.last_params

    assert params["q"] == "Denv"
    assert params["in"] == "countryCode:USA"
    assert params["at"] == "39.8283,-98.5795"  # required by HERE with a country filter
    assert params["limit"] == "5"
    assert params["show"] == "tz"


def test_suggestions_without_a_position_are_skipped() -> None:
    body = {
        "items": [
            {"title": "Denver restaurants", "resultType": "categoryQuery"},
            {"title": "Denver", "position": {"lat": 39.7, "lng": -105.0}},
        ]
    }
    places = provider(FakeServer(body)).suggest("Denver", 5)
    assert [place.label for place in places] == ["Denver"]
    assert places[0].time_zone is None


def test_no_suggestions_returns_empty_list() -> None:
    assert provider(FakeServer({"items": []})).suggest("zzzz", 5) == []


def test_time_zone_at_a_point() -> None:
    server = FakeServer(load_fixture("here/revgeocode_chicago.json"))
    assert provider(server).time_zone_at(GeoPoint(41.8781, -87.6298)) == "America/Chicago"
    assert server.last_params["at"] == "41.8781,-87.6298"


def test_time_zone_unknown_when_nothing_found() -> None:
    assert provider(FakeServer({"items": []})).time_zone_at(GeoPoint(0, 0)) is None


def test_unexpected_shape_raises_bad_response() -> None:
    with pytest.raises(ProviderBadResponseError):
        provider(FakeServer({"unexpected": True})).suggest("Denv", 5)
