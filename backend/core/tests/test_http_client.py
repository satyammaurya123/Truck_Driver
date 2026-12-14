"""The shared HTTP client: retries, typed errors and logs without secrets. No network."""

import logging

import httpx
import pytest
from django.conf import settings

from core.errors import (
    ProviderBadResponseError,
    ProviderRateLimitedError,
    ProviderRequestError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from core.http_client import HttpClient, RetryPolicy

URL = "https://api.example.test/v1/thing"
SECRET = "secret-key-value"
PARAMS = [("q", "x"), ("apiKey", SECRET)]
PROVIDER = "Example"


class Recorder:
    """Serves queued responses in order and remembers requests and sleeps."""

    def __init__(self, *outcomes: httpx.Response | Exception) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def client(self) -> HttpClient:
        return HttpClient(
            client=httpx.Client(transport=httpx.MockTransport(self.handle)),
            retry_policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.5),
            sleep=self.sleeps.append,
        )


def test_success_returns_json_after_one_attempt() -> None:
    recorder = Recorder(httpx.Response(200, json={"ok": True}))
    assert recorder.client().get_json(URL, PARAMS, provider=PROVIDER) == {"ok": True}
    assert len(recorder.requests) == 1
    assert recorder.requests[0].url.params["q"] == "x"


def test_rate_limit_is_retried_and_honors_retry_after() -> None:
    recorder = Recorder(
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(200, json={"ok": True}),
    )
    assert recorder.client().get_json(URL, PARAMS, provider=PROVIDER) == {"ok": True}
    assert recorder.sleeps == [2.0]


def test_server_errors_back_off_then_raise_unavailable() -> None:
    recorder = Recorder(httpx.Response(503), httpx.Response(500), httpx.Response(502))
    with pytest.raises(ProviderUnavailableError):
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)
    assert len(recorder.requests) == 3
    assert recorder.sleeps == [0.5, 1.0]


def test_rate_limit_that_never_clears_raises_rate_limited() -> None:
    recorder = Recorder(*(httpx.Response(429) for _ in range(3)))
    with pytest.raises(ProviderRateLimitedError):
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)


def test_timeouts_are_retried_then_raise_timeout() -> None:
    recorder = Recorder(*(httpx.ReadTimeout("slow") for _ in range(3)))
    with pytest.raises(ProviderTimeoutError):
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)
    assert len(recorder.requests) == 3


def test_connection_error_then_success() -> None:
    recorder = Recorder(httpx.ConnectError("down"), httpx.Response(200, json=[1]))
    assert recorder.client().get_json(URL, PARAMS, provider=PROVIDER) == [1]


def test_client_error_is_not_retried() -> None:
    recorder = Recorder(httpx.Response(401))
    with pytest.raises(ProviderRequestError) as caught:
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)
    assert caught.value.status_code == 401
    assert len(recorder.requests) == 1


def test_invalid_json_raises_bad_response() -> None:
    recorder = Recorder(httpx.Response(200, text="<html>oops</html>"))
    with pytest.raises(ProviderBadResponseError):
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)


def test_retry_after_is_capped() -> None:
    assert RetryPolicy(max_delay_seconds=8).delay_before_retry(1, 120) == 8


def test_logs_never_contain_the_api_key(caplog: pytest.LogCaptureFixture) -> None:
    recorder = Recorder(httpx.Response(503), httpx.Response(200, json={}))
    with caplog.at_level(logging.DEBUG):
        recorder.client().get_json(URL, PARAMS, provider=PROVIDER)
    assert "provider_call" in caplog.text
    assert SECRET not in caplog.text


def test_settings_silence_httpx_url_logging() -> None:
    # httpx logs full URLs (with apiKey) at INFO; settings must keep it at WARNING.
    assert settings.LOGGING["loggers"]["httpx"]["level"] == "WARNING"
