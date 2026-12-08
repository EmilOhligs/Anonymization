"""Model runtime behind an exchangeable interface."""

from placeholder_bridge.runtime.local_url import ensure_local_url
from placeholder_bridge.runtime.model import LocalModel

__all__ = ["LocalModel", "ensure_local_url"]
