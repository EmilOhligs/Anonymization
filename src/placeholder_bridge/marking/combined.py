"""All finders together: certain findings first, uncertain ones only where they fit."""

import string
from collections.abc import Iterable
from dataclasses import replace

from placeholder_bridge.marking.addresses import find_addresses
from placeholder_bridge.marking.model_addresses import find_addresses_with_model
from placeholder_bridge.marking.model_names import find_names_with_model
from placeholder_bridge.marking.names import find_names
from placeholder_bridge.marking.patterns import (
    Finding,
    find_failed_checks,
    find_patterns,
    resolve_overlaps,
)
from placeholder_bridge.runtime import LocalModel


def _uncovered(text: str, span: Finding, covered: list[Finding]) -> list[Finding]:
    """Return the trimmed pieces of ``span`` that no finding in ``covered`` (sorted) overlaps."""
    gaps, pos = [], span.start
    for c in covered:
        if c.end > pos and c.start < span.end:
            gaps.append((pos, max(pos, c.start)))
            pos = c.end
    gaps.append((pos, span.end))
    pieces = []
    for start, end in gaps:
        trim = ",/" + string.whitespace
        value = text[start:end].strip(trim)
        if value:
            start += len(text[start:end]) - len(text[start:end].lstrip(trim))
            pieces.append(Finding("address", start, start + len(value), value, certain=False))
    return pieces


def find_all(
    text: str, known_names: Iterable[str] = (), model: LocalModel | None = None
) -> list[Finding]:
    """Return certain and uncertain findings, sorted by position, without overlaps.

    Pattern, name and address findings are combined. An uncertain finding that overlaps a
    certain one is dropped, so nothing that would be replaced is ever given up.
    With a ``model``, an uncertain rule-based name with exactly the span of a model
    finding becomes certain (two hints agree), and so does a rule-based street or postal
    code that lies inside a model address. The rest of a model address that no rule
    finding covers stays uncertain; other model findings stay uncertain too.
    """
    names = find_names(text, known_names)
    from_model = find_names_with_model(text, model) if model else []
    spans = {(m.start, m.end) for m in from_model}
    names = [replace(n, certain=True) if (n.start, n.end) in spans else n for n in names]
    model_addresses = find_addresses_with_model(text, model) if model else []
    names += [
        replace(a, certain=True)
        if any(m.start <= a.start and a.end <= m.end for m in model_addresses)
        else a
        for a in find_addresses(text)
    ]
    patterns, failed = find_patterns(text), find_failed_checks(text)
    covered = sorted(patterns + failed + names, key=lambda f: f.start)
    for m in model_addresses:
        from_model += _uncovered(text, m, covered)
    certain = resolve_overlaps(patterns + [n for n in names if n.certain])
    # Drop what overlaps a certain finding first, so a doomed long one cannot displace short ones.
    uncertain = resolve_overlaps(
        [
            u
            for u in failed + [n for n in names if not n.certain] + from_model
            if not any(u.start < c.end and c.start < u.end for c in certain)
        ]
    )
    return sorted(certain + uncertain, key=lambda f: f.start)
