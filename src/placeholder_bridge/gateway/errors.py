"""Errors raised by the gateway."""


class GatewayRefused(Exception):
    """The gateway refused to send an approval; the client was not called."""


class GatewayError(Exception):
    """The model client failed; carries no briefing content and no original message."""
