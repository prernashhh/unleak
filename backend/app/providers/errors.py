"""Provider failure categories. Exception details are never client-facing."""


class ProviderError(Exception):
    """Unexpected provider failure."""


class ProviderTimeout(ProviderError):
    """The completion exceeded its deadline."""


class ProviderUnavailable(ProviderError):
    """No permitted configuration or provider available."""


class ProviderRateLimited(ProviderError):
    """The provider declined the request due to a rate limit."""


class InvalidProviderResponse(ProviderError):
    """The provider returned an invalid completion."""
