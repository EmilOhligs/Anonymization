"""Reinsertion of real values for placeholders in the large model's answer."""

import re

# Placeholders as created by ``briefing.pseudonymize``, plus variants a large
# model tends to write (other case, space or hyphen instead of underscore).
_PLACEHOLDER = re.compile(r"\[([A-Za-z]+)[ _-]([0-9]+)\]")


def restore(text: str, mapping: dict[str, str]) -> tuple[str, list[str]]:
    """Replace known placeholders in ``text`` by their real values.

    Variants like ``[Email_1]`` or ``[EMAIL 1]`` count as the placeholder
    ``[EMAIL_1]`` if that one is known; otherwise they stay unreported, since
    ``[Anlage 1]`` is ordinary text. Unknown placeholders in the exact form stay
    in the text and are returned once each, in order of first appearance.
    Replacement is a single pass, so inserted values are never replaced again.
    """
    unknown: dict[str, None] = {}

    def _replace(match: re.Match[str]) -> str:
        placeholder = f"[{match.group(1).upper()}_{match.group(2)}]"
        if placeholder in mapping:
            return mapping[placeholder]
        if match.group() == placeholder:
            unknown[placeholder] = None
        return match.group()

    return _PLACEHOLDER.sub(_replace, text), list(unknown)
