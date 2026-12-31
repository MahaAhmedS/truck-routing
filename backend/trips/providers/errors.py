class ProviderError(Exception):
    """A third-party service failed. Messages are safe to show: they never contain an API key."""


class ProviderNotConfigured(ProviderError):
    """A required credential is missing."""


class ProviderAuthError(ProviderError):
    """The provider rejected our credentials."""


class ProviderRateLimited(ProviderError):
    """The provider's request quota is used up for now.

    `retry_after` is in seconds, or None when waiting a moment will not help.
    """

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ProviderUnavailable(ProviderError):
    """The provider timed out, could not be reached, or returned an unusable response."""


class NoRouteFound(ProviderError):
    """There is no truck route between the two places."""


class RouteTooComplex(ProviderError):
    """The provider ran out of computing time for this request."""
