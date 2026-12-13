"""Safe, actionable messages for linking an Owlet account."""

import aiohttp
from pyowletapi.exceptions import (
    OwletAuthenticationError,
    OwletConnectionError,
    OwletCredentialsError,
    OwletDevicesError,
)

# pyowletapi raises OwletAuthenticationError for almost anything that goes wrong
# while signing in, including Owlet answering 5xx ("Generic error contact dev,
# 503"), sign-in rate limiting and its Ayla backend misbehaving. Only these
# mean the stored login itself is no longer usable.
_REJECTED_LOGIN = frozenset(
    {
        "Refresh token not valid",
        "No refresh token supplied",
        "Username or password not supplied",
    }
)


def needs_reauth(exc: Exception) -> bool:
    """True only when Owlet itself turned the stored login down. A network
    failure, a timeout or an Owlet outage says nothing about the credentials,
    so the account must stay eligible for another attempt."""
    if isinstance(exc, OwletCredentialsError):
        return True
    return isinstance(exc, OwletAuthenticationError) and exc.args[:1] != () and exc.args[0] in _REJECTED_LOGIN


def link_error(exc: Exception) -> tuple[int, str]:
    # Never return upstream exception text: it may contain credentials or URLs.
    if isinstance(exc, OwletCredentialsError):
        return 400, "Owlet rejected the login. Check your email, password, and selected region."
    if isinstance(exc, TimeoutError):
        return 504, "The connection to Owlet timed out. Check this computer's network and try again."
    if isinstance(exc, (aiohttp.ClientConnectionError, OwletConnectionError)):
        return 503, (
            "This computer could not connect to Owlet's sign-in service. "
            "Check its internet connection, proxy, or firewall settings."
        )
    if isinstance(exc, OwletDevicesError):
        return 400, "Signed in, but no supported Owlet sock was found. Check the account and region."
    if isinstance(exc, OwletAuthenticationError):
        # pyowletapi has no separate exception type for this specific condition.
        if exc.args == ("Too many incorrect attempts",):
            return 429, "Owlet is limiting sign-in attempts. Wait before trying again."
        return 502, "Owlet's sign-in service could not complete authentication. Please try again later."
    return 502, "Could not finish linking the Owlet account. Please try again later."
