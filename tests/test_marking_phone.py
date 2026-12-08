import pytest

from placeholder_bridge.marking import Finding, find_patterns

# Invented numbers in plausible Austrian and German formats.


def _phones(text: str) -> list[Finding]:
    return [f for f in find_patterns(text) if f.kind == "phone"]


def test_find_patterns_detects_international_austrian_mobile_with_position() -> None:
    text = "Rückruf unter +43 664 1234567 bitte."

    assert _phones(text) == [Finding(kind="phone", start=14, end=29, value="+43 664 1234567")]


@pytest.mark.parametrize(
    "number",
    [
        "0043 1 234 56 78",
        "0664 1234567",
        "0664/1234567",
        "+49 30 12345678",
        "+49 (0)30 1234-5678",
    ],
)
def test_find_patterns_detects_phone_formats(number: str) -> None:
    text = f"Tel. {number}, danke"

    assert [f.value for f in _phones(text)] == [number]


def test_find_patterns_ignores_amounts() -> None:
    assert _phones("Betrag 1.234,56 EUR, Rest 0,50 EUR und 120000 EUR") == []


def test_find_patterns_ignores_dates() -> None:
    assert _phones("am 12.03.2026 und am 01.02.2025 sowie 2026-03-12") == []


def test_find_patterns_ignores_too_short_digit_runs() -> None:
    assert _phones("Zimmer 0123 und Code +43 1") == []


@pytest.mark.parametrize(
    "number", ["0732 / 77 15 03", "0176 / 55 40 913", "+41 44 261 70 55", "0041 71 722 14 33"]
)
def test_find_patterns_detects_spaced_slash_and_swiss_numbers(number: str) -> None:
    text = f"Tel. {number}, danke"

    assert [f.value for f in _phones(text)] == [number]


def test_find_patterns_does_not_join_a_number_with_a_following_fraction() -> None:
    assert [f.value for f in _phones("Tel. 0664 1234567 / Seite 2")] == ["0664 1234567"]


@pytest.mark.parametrize(
    "text",
    [
        "GZ 0123 / 2024 / 15",
        "Zl. 0815 / 4711 / 2025",
        "Rechnung 012345 / 2024",
        "am 01 / 02 / 2024",
    ],
)
def test_find_patterns_ignores_file_numbers_and_dates_with_slashes(text: str) -> None:
    assert _phones(text) == []


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("Tel/Fax 0732/771503 / 0732/771504", ["0732/771503", "0732/771504"]),
        ("Tel 0664 1234567 / 0699 7654321", ["0664 1234567", "0699 7654321"]),
        ("Durchwahl 0664/1234567/12 bitte", ["0664/1234567/12"]),
    ],
)
def test_find_patterns_keeps_numbers_separated_by_a_spaced_slash(
    text: str, numbers: list[str]
) -> None:
    assert [f.value for f in _phones(text)] == numbers


@pytest.mark.parametrize(
    "number",
    ["+43 664 / 1234567", "+41 44 / 123 45 67", "+43 (0) 732 / 77 15 03", "0043 1 / 5123456"],
)
def test_find_patterns_detects_international_numbers_with_a_spaced_slash(number: str) -> None:
    assert [f.value for f in _phones(f"Tel. {number}, danke")] == [number]
