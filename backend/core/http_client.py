"""The one HTTP client every provider adapter uses."""

import json
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from .errors import (
    ProviderBadResponseError,
    ProviderError,
    ProviderRateLimitedError,
    ProviderRequestError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 10.0
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVER_ERROR_MIN = 500
HTTP_CLIENT_ERROR_MIN = 400
MILLISECONDS_PER_SECOND = 1000

# A list of pairs, not a dict, so a name can repeat (HERE takes several "via" values).
QueryParams = Sequence[tuple[str, str]]


@dataclass(frozen=True)
class RetryPolicy:
    """How often and how long to wait before retrying a failed call."""

    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 8.0

    def delay_before_retry(self, failed_attempt: int, retry_after_seconds: float | None) -> float:
        # Exponential backoff (0.5 s, 1 s, 2 s...), unless the provider says how long to wait.
        if retry_after_seconds is not None:
            return min(retry_after_seconds, self.max_delay_seconds)
        backoff_seconds = self.base_delay_seconds * 2.0 ** (failed_attempt - 1)
        return min(backoff_seconds, self.max_delay_seconds)


class HttpClient:
    """GETs JSON with a timeout, retries 429, 5xx and timeouts with backoff, and logs safely.

    Logs name the provider, host, path, status and timing. They never include query
    parameters, because those carry API keys.
    """

    def __init__(
        self,
        client: httpx.Client | None = None,
        retry_policy: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client or httpx.Client(timeout=DEFAULT_TIMEOUT_SECONDS)
        self._retry_policy = retry_policy or RetryPolicy()
        self._sleep = sleep

    def get_json(self, url: str, params: QueryParams, *, provider: str) -> Any:
        """Return the parsed JSON body, or raise a typed ProviderError."""
        last_error: ProviderError = ProviderUnavailableError(provider)
        for attempt in range(1, self._retry_policy.max_attempts + 1):
            started = time.monotonic()
            retry_after_seconds: float | None = None
            try:
                response = self._client.get(url, params=tuple(params))
            except httpx.TimeoutException:
                last_error = ProviderTimeoutError(provider)
                self._log(provider, url, attempt, "timeout", started)
            except httpx.TransportError:
                last_error = ProviderUnavailableError(provider)
                self._log(provider, url, attempt, "connection_error", started)
            else:
                self._log(provider, url, attempt, response.status_code, started)
                if response.status_code == HTTP_TOO_MANY_REQUESTS:
                    last_error = ProviderRateLimitedError(provider)
                    retry_after_seconds = _retry_after_seconds(response)
                elif response.status_code >= HTTP_SERVER_ERROR_MIN:
                    last_error = ProviderUnavailableError(provider)
                elif response.status_code >= HTTP_CLIENT_ERROR_MIN:
                    raise ProviderRequestError(provider, response.status_code)
                else:
                    return _parse_json(response, provider)

            if attempt < self._retry_policy.max_attempts:
                self._sleep(self._retry_policy.delay_before_retry(attempt, retry_after_seconds))
        raise last_error

    def _log(
        self, provider: str, url: str, attempt: int, outcome: int | str, started: float
    ) -> None:
        parts = urlsplit(url)
        duration_ms = round((time.monotonic() - started) * MILLISECONDS_PER_SECOND)
        logger.info(
            "provider_call provider=%s host=%s path=%s attempt=%d outcome=%s duration_ms=%d",
            provider,
            parts.hostname,
            parts.path,
            attempt,
            outcome,
            duration_ms,
        )


def _retry_after_seconds(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["Retry-After"])
    except KeyError, ValueError:
        return None


def _parse_json(response: httpx.Response, provider: str) -> Any:
    try:
        return response.json()
    except json.JSONDecodeError as error:
        raise ProviderBadResponseError(provider) from error
