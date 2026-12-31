from collections.abc import Mapping
from typing import Any

import httpx

from .errors import (
    NoRouteFound,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
    RouteTooComplex,
)

DEFAULT_TIMEOUT = httpx.Timeout(35.0, connect=5.0)
# Limits are counted per minute. Forecasts that did arrive are kept, so retries make progress.
RETRY_SECONDS = 20


def get_json(
    client: httpx.Client, provider: str, url: str, params: Mapping[str, Any]
) -> dict[str, Any] | list[Any]:
    """GET JSON and translate every failure into a ProviderError.

    Exceptions are raised `from None` because httpx puts the full URL, including the API key,
    in its own messages.
    """
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException:
        raise ProviderUnavailable(f"{provider} took too long to respond.") from None
    except httpx.HTTPError as error:
        raise ProviderUnavailable(
            f"{provider} could not be reached ({type(error).__name__})."
        ) from None

    if not response.is_success:
        raise _error_for(provider, response)
    try:
        return response.json()
    except ValueError:
        raise ProviderUnavailable(f"{provider} returned an unreadable response.") from None


def _error_for(provider: str, response: httpx.Response) -> ProviderError:
    status = response.status_code
    # TomTom explains routing failures with a code in the body.
    if "NO_ROUTE_FOUND" in response.text or "MAP_MATCHING_FAILURE" in response.text:
        return NoRouteFound("No truck route was found between these places.")
    if "COMPUTE_TIME_LIMIT_EXCEEDED" in response.text:
        return RouteTooComplex(f"{provider} could not calculate this route in time.")
    if status in (401, 403):
        return ProviderAuthError(f"{provider} refused the request (HTTP {status}).")
    if status == 429:
        return _rate_limit_error(provider, response.text)
    if status >= 500:
        return ProviderUnavailable(f"{provider} is having problems (HTTP {status}).")
    return ProviderError(f"{provider} rejected the request (HTTP {status}).")


def _rate_limit_error(provider: str, body: str) -> ProviderRateLimited:
    """Open-Meteo names the limit that was hit: minutely, hourly or daily."""
    reason = body.lower()
    if "daily" in reason:
        return ProviderRateLimited(f"{provider} has reached its limit for today.")
    if "hourly" in reason:
        return ProviderRateLimited(f"{provider} has reached its limit for this hour.")
    return ProviderRateLimited(f"{provider} is busy right now.", retry_after=RETRY_SECONDS)
