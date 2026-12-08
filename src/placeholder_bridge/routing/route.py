"""Decide per task whether to answer locally or propose a briefing."""

from enum import Enum

from placeholder_bridge.runtime import LocalModel


class Route(Enum):
    LOCAL = "LOCAL"
    BRIEFING = "BRIEFING"


_PROMPT = (
    "Classify the task. Answer with exactly one word: LOCAL if a small local model "
    "can answer it from the user's documents, BRIEFING if it needs a large model.\n\n"
    "Task:\n{task}"
)


def route(task: str, model: LocalModel) -> Route:
    """Classify ``task`` with the local model; anything unexpected stays LOCAL.

    LOCAL is the safe default because nothing leaves the laptop.
    """
    if not task.strip():
        return Route.LOCAL
    answer = model.generate(_PROMPT.format(task=task)).strip().rstrip(".").upper()
    return Route.BRIEFING if answer == Route.BRIEFING.value else Route.LOCAL
