"""Address detection with the local model; its answer is only a hint, never a replacement."""

from placeholder_bridge.marking.model_names import locate_listed
from placeholder_bridge.marking.patterns import Finding
from placeholder_bridge.runtime import LocalModel

PROMPT = (
    "List every postal address or part of one in the following text, exactly as written, "
    "one per line, and nothing else.\n\nText:\n"
)


def find_addresses_with_model(text: str, model: LocalModel) -> list[Finding]:
    """Return uncertain address findings for the addresses the model lists, sorted by position."""
    return locate_listed(text, model.generate(PROMPT + text), "address")
