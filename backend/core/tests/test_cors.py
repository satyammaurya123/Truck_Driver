"""CORS: the browser app on another origin may read API responses, other sites may not.

No request here reaches a provider: the geocode query is too short, so validation
answers first, and a preflight is answered by the CORS middleware itself.
"""

from typing import Any

import pytest
from django.test import Client
from pytest_django.fixtures import Settings

FRONT_END_ORIGIN = "http://localhost:5173"
OTHER_ORIGIN = "https://other-site.example"
INVALID_GEOCODE_URL = "/api/geocode?q=x"  # under 2 characters: a 400 from validation
PLAN_URL = "/api/trips/plan"


@pytest.fixture(autouse=True)
def allow_front_end(settings: Settings) -> None:
    settings.CORS_ALLOWED_ORIGINS = [FRONT_END_ORIGIN]


def preflight(origin: str) -> Any:
    """What the browser sends before a JSON POST from another origin."""
    return Client().options(
        PLAN_URL,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_the_front_end_can_read_responses_even_errors() -> None:
    response = Client().get(INVALID_GEOCODE_URL, headers={"Origin": FRONT_END_ORIGIN})

    # The browser must be able to read the error JSON to show its message.
    assert response.status_code == 400
    assert response["Access-Control-Allow-Origin"] == FRONT_END_ORIGIN


def test_other_origins_get_no_cors_header() -> None:
    response = Client().get(INVALID_GEOCODE_URL, headers={"Origin": OTHER_ORIGIN})

    assert "Access-Control-Allow-Origin" not in response


def test_preflight_allows_a_json_post_from_the_front_end() -> None:
    response = preflight(FRONT_END_ORIGIN)

    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == FRONT_END_ORIGIN
    assert response["Access-Control-Allow-Methods"] == "GET, POST, OPTIONS"
    assert response["Access-Control-Allow-Headers"] == "accept, content-type"


def test_preflight_from_another_origin_is_not_allowed() -> None:
    response = preflight(OTHER_ORIGIN)

    assert "Access-Control-Allow-Origin" not in response


def test_no_credentials_are_allowed() -> None:
    response = preflight(FRONT_END_ORIGIN)

    # The API uses no cookies, so the browser must not send them.
    assert "Access-Control-Allow-Credentials" not in response
