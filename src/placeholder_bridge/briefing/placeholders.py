"""Replacement of marked personal data by numbered placeholders."""

from collections.abc import Iterable

from placeholder_bridge.marking import Finding


def pseudonymize(text: str, findings: Iterable[Finding]) -> tuple[str, dict[str, str]]:
    """Replace each certain finding by a placeholder like ``[EMAIL_1]``.

    Uncertain findings stay in the text. The same kind and value always get
    the same placeholder. Numbering runs per kind in order of appearance.
    Returns the new text and a mapping from placeholder to original value.

    Raises ValueError if findings overlap or do not match the text. Error
    messages contain only kinds and positions, never content.
    """
    ordered = sorted((f for f in findings if f.certain), key=lambda f: (f.start, f.end))

    parts: list[str] = []
    mapping: dict[str, str] = {}
    placeholders: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    pos = 0

    for finding in ordered:
        if finding.start < pos:
            raise ValueError(
                f"overlapping finding of kind {finding.kind!r} at {finding.start}-{finding.end}"
            )
        if (
            finding.start < 0
            or finding.end > len(text)
            or text[finding.start : finding.end] != finding.value
        ):
            raise ValueError(
                f"finding of kind {finding.kind!r} at {finding.start}-{finding.end} "
                "does not match the text"
            )

        key = (finding.kind, finding.value)
        placeholder = placeholders.get(key)
        if placeholder is None:
            counters[finding.kind] = counters.get(finding.kind, 0) + 1
            placeholder = f"[{finding.kind.upper()}_{counters[finding.kind]}]"
            placeholders[key] = placeholder
            mapping[placeholder] = finding.value

        parts.append(text[pos : finding.start])
        parts.append(placeholder)
        pos = finding.end

    parts.append(text[pos:])
    return "".join(parts), mapping
