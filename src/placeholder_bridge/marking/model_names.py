"""Name detection with the local model; its answer is only a hint, never a replacement."""

import re

from placeholder_bridge.marking.patterns import Finding, resolve_overlaps
from placeholder_bridge.runtime import LocalModel

PROMPT = (
    "List every person name in the following text, exactly as written, "
    "one per line, and nothing else.\n\nText:\n"
)


def locate_listed(text: str, answer: str, kind: str) -> list[Finding]:
    """Return uncertain findings of ``kind`` for each line of a model ``answer`` found in ``text``.

    Lines may start with "- " or "* ". Positions come from searching ``text`` for
    whole-word, case-sensitive occurrences; lines that are not in ``text`` are dropped.
    """
    lines = (line.strip().removeprefix("- ").removeprefix("* ") for line in answer.splitlines())
    listed = {line.strip() for line in lines} - {""}
    if not listed:
        return []
    # One pass over the text; the longest entries come first so a full one beats its parts.
    regex = re.compile(
        rf"(?<!\w)(?:{'|'.join(map(re.escape, sorted(listed, key=len, reverse=True)))})(?!\w)"
    )
    return resolve_overlaps(
        [
            Finding(kind=kind, start=m.start(), end=m.end(), value=m[0], certain=False)
            for m in regex.finditer(text)
        ]
    )


def find_names_with_model(text: str, model: LocalModel) -> list[Finding]:
    """Return uncertain name findings for the names the model lists, sorted by position.

    The model only supplies the names; positions come from searching ``text``
    (see ``locate_listed``).
    """
    return locate_listed(text, model.generate(PROMPT + text), "name")
