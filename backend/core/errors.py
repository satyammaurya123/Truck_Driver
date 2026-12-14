"""Typed application errors.

Each error carries a stable code, a message safe to show the user, an optional field
name and an HTTP status. The API turns them into {"error": {"code", "message", "field"}}.
"""


class AppError(Exception):
    """Base class for errors the API reports to the client."""

    code = "internal_error"
    http_status = 500

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


class InvalidInputError(AppError):
    """The input is well-formed but cannot be used, such as a departure in the past."""

    code = "invalid_input"
    http_status = 400


class RouteNotFoundError(AppError):
    code = "route_not_found"
    http_status = 422

    def __init__(self) -> None:
        super().__init__("No truck route was found between these places.")


class ProviderError(AppError):
    """An external provider (routing, geocoding, weather) failed."""

    code = "provider_error"
    http_status = 502

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(message)
        self.provider = provider


class ProviderTimeoutError(ProviderError):
    code = "provider_timeout"
    http_status = 504

    def __init__(self, provider: str) -> None:
        super().__init__(provider, f"{provider} did not respond in time. Please try again.")


class ProviderRateLimitedError(ProviderError):
    code = "provider_rate_limited"
    http_status = 503

    def __init__(self, provider: str) -> None:
        super().__init__(provider, f"{provider} is busy right now. Please try again in a minute.")


class ProviderUnavailableError(ProviderError):
    code = "provider_unavailable"
    http_status = 502

    def __init__(self, provider: str) -> None:
        super().__init__(provider, f"{provider} is unavailable right now. Please try again.")


class ProviderRequestError(ProviderError):
    """The provider refused the request (bad key or bad parameters). Retrying will not help."""

    code = "provider_rejected_request"
    http_status = 502

    def __init__(self, provider: str, status_code: int) -> None:
        super().__init__(provider, f"{provider} rejected the request (HTTP {status_code}).")
        self.status_code = status_code


class ProviderBadResponseError(ProviderError):
    """The provider answered, but not in the shape we expect."""

    code = "provider_bad_response"
    http_status = 502

    def __init__(self, provider: str) -> None:
        super().__init__(provider, f"{provider} sent a response we could not read.")
