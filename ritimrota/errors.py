"""Errors that are safe to show to the user.

`code` and `params` let the interface show the message in the user's language;
the English message is for people calling the API directly.
"""


class RitimRotaError(Exception):
    status = 500

    def __init__(self, code: str, message: str, **params: str) -> None:
        super().__init__(message)
        self.code = code
        self.params = params


class ProviderError(RitimRotaError):
    """An external service did not respond."""

    status = 502


class NotFound(RitimRotaError):
    status = 404


class NoRoute(RitimRotaError):
    status = 422
