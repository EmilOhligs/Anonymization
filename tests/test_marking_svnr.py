import pytest

from placeholder_bridge.marking import Finding, find_patterns

# Invented numbers with a correct check digit (4th digit, weights 3 7 9 - 5 8 4 2 1 6, mod 11).
SVNR_SPACED = "1237 010180"
SVNR_COMPACT = "4563150385"


def _svnrs(text: str) -> list[Finding]:
    return [f for f in find_patterns(text) if f.kind == "svnr"]


def test_find_patterns_detects_spaced_svnr_with_position() -> None:
    text = f"SV-Nr. {SVNR_SPACED} laut Bescheid"

    assert _svnrs(text) == [Finding(kind="svnr", start=7, end=18, value=SVNR_SPACED)]


def test_find_patterns_detects_compact_svnr_at_sentence_end() -> None:
    assert [f.value for f in _svnrs(f"Versicherungsnummer {SVNR_COMPACT}.")] == [SVNR_COMPACT]


@pytest.mark.parametrize("number", ["1238 010180", "4564150385"])
def test_find_patterns_ignores_svnr_with_wrong_check_digit(number: str) -> None:
    assert _svnrs(f"SV-Nr. {number}") == []


def test_find_patterns_ignores_svnr_with_check_remainder_ten() -> None:
    # Weighted sum without check digit is 21, 21 % 11 == 10: such numbers are never issued.
    assert _svnrs("SV-Nr. 1000 010180") == []


def test_find_patterns_ignores_digits_inside_longer_numbers() -> None:
    assert _svnrs("Auftrag 12370101801 und 91237010180") == []
