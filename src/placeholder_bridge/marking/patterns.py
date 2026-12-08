"""Pattern-based detection of personal data (email, IBAN, phone, date, Austrian SVNR)."""

import bisect
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Finding:
    """A detected span in a text. ``end`` is exclusive: ``text[start:end] == value``.

    Uncertain findings are shown to the user for review but not replaced
    (decision 0008).
    """

    kind: str
    start: int
    end: int
    value: str
    certain: bool = True


def _is_valid_iban(compact: str) -> bool:
    """Check length and the ISO 13616 mod-97 checksum of an IBAN without spaces."""
    if not 15 <= len(compact) <= 34 or not compact.isascii() or not compact.isalnum():
        return False
    rearranged = compact[4:] + compact[:4]
    # int(c, 36) maps digits to themselves and A..Z to 10..35.
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def _validate_iban(value: str) -> bool:
    return _is_valid_iban(value.replace(" ", ""))


def _validate_phone(value: str) -> bool:
    """Check for 8 to 15 digits, ignoring ``+`` and ``(0)``; no ``/`` file numbers or dates."""
    if "/" in value and re.fullmatch(r"(?:19|20)\d\d", value.rsplit("/", 1)[1].replace(" ", "")):
        return False
    return 8 <= sum(c.isdigit() for c in value.replace("(0)", "")) <= 15


_MONTHS = {
    "Januar": 1,
    "Jänner": 1,
    "Februar": 2,
    "Feber": 2,
    "März": 3,
    "April": 4,
    "Mai": 5,
    "Juni": 6,
    "Juli": 7,
    "August": 8,
    "September": 9,
    "Oktober": 10,
    "November": 11,
    "Dezember": 12,
}


def _validate_date(value: str) -> bool:
    """Check that a numeric or spelled-out date is a real calendar date."""
    day_text, month_text, year_text = value.replace(". ", ".").replace(" ", ".").split(".")
    month = int(month_text) if month_text.isdigit() else _MONTHS[month_text]
    try:
        date(int(year_text), month, int(day_text))
    except ValueError:
        return False
    return True


_SVNR_WEIGHTS = (3, 7, 9, 0, 5, 8, 4, 2, 1, 6)


def _validate_svnr(value: str) -> bool:
    """Check the Austrian social insurance number check digit (4th digit, mod 11)."""
    digits = [int(c) for c in value.replace(" ", "")]
    checksum = sum(d * w for d, w in zip(digits, _SVNR_WEIGHTS, strict=True)) % 11
    return checksum != 10 and checksum == digits[3]


# Each entry is (kind, compiled regex, optional validator for the matched text).
# Add further patterns here.
PATTERNS: tuple[tuple[str, re.Pattern[str], Callable[[str], bool] | None], ...] = (
    (
        "email",
        re.compile(
            # \w includes umlauts, so "büro@…" is marked whole, not as "ro@…".
            r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}",
        ),
        None,
    ),
    (
        "iban",
        # Groups of four separated by single spaces, or compact; no match inside words.
        re.compile(
            r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}"
            r"(?:(?: [A-Z0-9]{4}){2,7}(?: [A-Z0-9]{1,4})?|[A-Z0-9]{11,30})"
            r"(?![A-Za-z0-9])",
        ),
        _validate_iban,
    ),
    (
        "phone",
        # AT/DE/CH international or national prefix, then digits with single separators
        # (space, "/" or "-"); " / " only once, right after an area code and not
        # before another " / " (file numbers, lists of numbers). Each repetition needs a digit,
        # so no ambiguous backtracking.
        re.compile(
            r"(?<![A-Za-z0-9.,])(?:"
            r"(?:(?:\+|00)(?:41|43|49) ?(?:\(0\) ?)?[1-9]\d{0,4}|0[1-9]\d{0,4})"
            r" / \d(?:[ -]?\d)*(?! ?/ ?\d)"
            r"|(?:\+(?:41|43|49)|00(?:41|43|49)|0[1-9])(?: ?\(0\))?(?:[ /-]?\d)+)(?![A-Za-z0-9])",
        ),
        _validate_phone,
    ),
    (
        "date",
        # D.M.YYYY or "D. Month YYYY" (German/Austrian month names); not part of a longer token.
        re.compile(
            r"(?<![\w.])(?:\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\. (?:"
            + "|".join(_MONTHS)
            + r") \d{4})(?!\w)",
        ),
        _validate_date,
    ),
    (
        "svnr",
        # Austrian social insurance number: serial and check digit, then birth date DDMMYY.
        re.compile(r"(?<![\w.])\d{4} ?\d{6}(?!\w)"),
        _validate_svnr,
    ),
)


def resolve_overlaps(findings: list[Finding]) -> list[Finding]:
    """Drop overlapping findings and return the rest sorted by ``start``.

    The longer finding wins; at equal length the earlier start wins, and for an
    identical span the one that comes first in ``findings``. Touching spans
    (``a.end == b.start``) do not overlap.
    """
    kept: list[Finding] = []  # non-overlapping, sorted by start
    kept_starts: list[int] = []
    for finding in sorted(findings, key=lambda f: (f.start - f.end, f.start)):
        i = bisect.bisect_left(kept_starts, finding.start)
        if i > 0 and kept[i - 1].end > finding.start:
            continue
        if i < len(kept) and kept[i].start < finding.end:
            continue
        kept.insert(i, finding)
        kept_starts.insert(i, finding.start)
    return kept


# A failed check digit may be a typo in real data, so these are reported as uncertain.
_UNCERTAIN_ON_FAILED_CHECK = {"iban", "svnr"}


def find_failed_checks(text: str) -> list[Finding]:
    """Return uncertain findings for IBAN and SVNR matches whose check fails."""
    return [
        Finding(kind=kind, start=m.start(), end=m.end(), value=m.group(), certain=False)
        for kind, regex, validator in PATTERNS
        if kind in _UNCERTAIN_ON_FAILED_CHECK and validator is not None
        for m in regex.finditer(text)
        if not validator(m.group())
    ]


def find_patterns(text: str) -> list[Finding]:
    """Return all pattern matches in ``text``, sorted by position, without overlaps."""
    findings = [
        Finding(kind=kind, start=m.start(), end=m.end(), value=m.group())
        for kind, regex, validator in PATTERNS
        for m in regex.finditer(text)
        if validator is None or validator(m.group())
    ]
    return resolve_overlaps(findings)
