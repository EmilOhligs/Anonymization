import pytest

from placeholder_bridge.marking import Finding, find_patterns


def _dates(text: str) -> list[Finding]:
    return [f for f in find_patterns(text) if f.kind == "date"]


def test_find_patterns_detects_numeric_date_with_position() -> None:
    text = "Termin am 12.03.2026 fällig."

    assert _dates(text) == [Finding(kind="date", start=10, end=20, value="12.03.2026")]


@pytest.mark.parametrize(
    "date",
    [
        "1.3.2026",
        "3. Jänner 2026",
        "3. Januar 2026",
        "1. Feber 2026",
        "15. März 2026",
        "12. Dezember 2025",
        "29.02.2024",
    ],
)
def test_find_patterns_detects_date_formats(date: str) -> None:
    text = f"Geboren {date}, wohnhaft"

    assert [f.value for f in _dates(text)] == [date]


@pytest.mark.parametrize(
    "text",
    ["31.02.2026", "29.02.2025", "30. Februar 2026", "00.01.2026", "12.13.2026"],
)
def test_find_patterns_ignores_impossible_dates(text: str) -> None:
    assert _dates(f"am {text} eingelangt") == []


def test_find_patterns_ignores_dates_inside_longer_numbers() -> None:
    assert _dates("Nr. 112.03.20261 und 3. Märzen 2026") == []
