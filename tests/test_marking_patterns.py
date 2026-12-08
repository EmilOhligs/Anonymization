import dataclasses

import pytest

from placeholder_bridge.marking import Finding, find_patterns


def test_find_patterns_returns_empty_list_for_empty_text() -> None:
    assert find_patterns("") == []


def test_find_patterns_detects_email_with_position() -> None:
    text = "Bitte an erika.musterfrau@beispiel.invalid antworten."

    findings = find_patterns(text)

    assert findings == [
        Finding(kind="email", start=9, end=42, value="erika.musterfrau@beispiel.invalid")
    ]
    assert text[findings[0].start : findings[0].end] == findings[0].value


def test_find_patterns_detects_multiple_emails_in_order() -> None:
    text = "a.b@test.invalid und c-d+info@sub.test.invalid"

    values = [f.value for f in find_patterns(text)]

    assert values == ["a.b@test.invalid", "c-d+info@sub.test.invalid"]


def test_find_patterns_ignores_text_without_at_domain() -> None:
    assert find_patterns("Treffen um 10 @ Büro, Betrag 100 EUR") == []


def test_finding_is_immutable() -> None:
    finding = Finding(kind="email", start=0, end=1, value="x")

    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.start = 5  # type: ignore[misc]
