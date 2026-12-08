"""Guard that keeps the connection to the local model on this machine."""

from urllib.parse import urlsplit

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def ensure_local_url(url: str) -> str:
    """Return ``url`` if it points to this machine, else raise ``ValueError``.

    The connection to the local model must never leave the laptop, so every
    model runtime has to check its address here. The message omits the URL
    because it may contain credentials.
    """
    parts = urlsplit(url)  # may raise ValueError itself
    if parts.scheme not in {"http", "https"} or parts.hostname not in _LOCAL_HOSTS:
        raise ValueError("model address must be http(s) on localhost")
    return url
