"""Turns every API error into one JSON shape: {"error": {"code", "message", "field"}}.

The front end then reads errors one way, whatever went wrong.
"""

import logging
from typing import Any

from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler as drf_exception_handler

from core.errors import AppError

logger = logging.getLogger(__name__)

HTTP_BAD_REQUEST = 400
HTTP_INTERNAL_SERVER_ERROR = 500
INVALID_INPUT_CODE = "invalid_input"


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    if isinstance(exc, AppError):
        if exc.http_status >= HTTP_INTERNAL_SERVER_ERROR:
            logger.warning("API error %s: %s", exc.code, exc.message)
        return _error_response(exc.http_status, exc.code, exc.message, exc.field)

    if isinstance(exc, exceptions.ValidationError):
        field, message = _first_error(exc.detail)
        return _error_response(HTTP_BAD_REQUEST, INVALID_INPUT_CODE, message, field)

    # DRF's own handler covers its exceptions (bad JSON, wrong method) and Django's 404.
    # It keeps headers such as Allow; only the body is replaced.
    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error", exc_info=exc)
        return _error_response(
            HTTP_INTERNAL_SERVER_ERROR,
            "internal_error",
            "Something went wrong on our side. Please try again.",
            None,
        )
    detail = response.data.get("detail", "") if isinstance(response.data, dict) else ""
    response.data = _error_body(getattr(detail, "code", "error"), str(detail), None)
    return response


def _first_error(detail: Any, path: tuple[str, ...] = ()) -> tuple[str | None, str]:
    """The first message in DRF's nested errors, and its dotted field, such as origin.lat."""
    if isinstance(detail, dict) and detail:
        key, value = next(iter(detail.items()))
        if key != api_settings.NON_FIELD_ERRORS_KEY:
            path = (*path, str(key))
        return _first_error(value, path)
    if isinstance(detail, list) and detail:
        return _first_error(detail[0], path)
    return (".".join(path) or None), str(detail)


def _error_response(status: int, code: str, message: str, field: str | None) -> Response:
    return Response(_error_body(code, message, field), status=status)


def _error_body(code: str, message: str, field: str | None) -> dict[str, dict[str, str | None]]:
    return {"error": {"code": code, "message": message, "field": field}}
