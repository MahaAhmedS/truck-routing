"""One error format for the whole API: {"error": {"code", "message", "fields"}}."""

import logging

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from trips.providers.errors import NoRouteFound, ProviderError, ProviderRateLimited
from trips.services.analyse_trip import IntervalTooFine

logger = logging.getLogger(__name__)


def exception_handler(error: Exception, context: dict) -> Response | None:
    if isinstance(error, IntervalTooFine):
        return _response(status.HTTP_422_UNPROCESSABLE_ENTITY, "interval_too_fine", str(error))
    if isinstance(error, NoRouteFound):
        return _response(status.HTTP_422_UNPROCESSABLE_ENTITY, "no_route", str(error))
    if isinstance(error, ProviderError):
        logger.error("Provider failure: %s", error)
        if isinstance(error, ProviderRateLimited):
            advice = "Try again in a minute." if error.retry_after else "Try again later."
            response = _response(
                status.HTTP_503_SERVICE_UNAVAILABLE, "provider_busy", f"{error} {advice}"
            )
            if error.retry_after:
                response["Retry-After"] = str(error.retry_after)
            return response
        message = "The route or weather service isn't responding. Try again shortly."
        return _response(status.HTTP_502_BAD_GATEWAY, "provider_unavailable", message)

    response = drf_exception_handler(error, context)
    if response is None:
        return None
    if isinstance(error, exceptions.ValidationError):
        fields = _flatten(error.detail)
        message = next(iter(fields.values()), "Check the form and try again.")
        response.data = _body("invalid", message, fields)
    elif isinstance(error, exceptions.Throttled):
        response.data = _body("throttled", "Too many requests. Wait a moment and try again.")
    elif response.status_code == status.HTTP_404_NOT_FOUND:
        response.data = _body("not_found", "This trip doesn't exist or has expired.")
    else:
        response.data = _body("error", "The request could not be processed.")
    return response


def _flatten(detail, prefix: str = "") -> dict[str, str]:
    """Turn nested serializer errors into {"origin.label": "first message"}."""
    if isinstance(detail, dict):
        fields: dict[str, str] = {}
        for name, value in detail.items():
            fields |= _flatten(value, f"{prefix}.{name}" if prefix else name)
        return fields
    if isinstance(detail, list):
        return _flatten(detail[0], prefix) if detail else {}
    return {prefix: str(detail)}


def _body(code: str, message: str, fields: dict[str, str] | None = None) -> dict:
    return {"error": {"code": code, "message": message, "fields": fields or {}}}


def _response(status_code: int, code: str, message: str) -> Response:
    return Response(_body(code, message), status=status_code)
