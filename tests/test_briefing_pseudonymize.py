import pytest

from placeholder_bridge.briefing import pseudonymize
from placeholder_bridge.marking import Finding, find_patterns

IBAN = "AT61 1904 3002 3457 3201"


def test_pseudonymize_without_findings_returns_text_unchanged() -> None:
    assert pseudonymize("Grüß Gott", []) == ("Grüß Gott", {})


def test_pseudonymize_replaces_email_with_numbered_placeholder() -> None:
    text = "Mail an erika@test.invalid bitte"

    assert pseudonymize(text, find_patterns(text)) == (
        "Mail an [EMAIL_1] bitte",
        {"[EMAIL_1]": "erika@test.invalid"},
    )


def test_pseudonymize_reuses_placeholder_for_same_value() -> None:
    text = "a@test.invalid, nochmals a@test.invalid"

    new_text, mapping = pseudonymize(text, find_patterns(text))

    assert new_text == "[EMAIL_1], nochmals [EMAIL_1]"
    assert mapping == {"[EMAIL_1]": "a@test.invalid"}


def test_pseudonymize_numbers_each_kind_in_order_of_appearance() -> None:
    text = f"x@test.invalid zahlt auf {IBAN}, Kopie an y@test.invalid"

    new_text, mapping = pseudonymize(text, find_patterns(text))

    assert new_text == "[EMAIL_1] zahlt auf [IBAN_1], Kopie an [EMAIL_2]"
    assert mapping == {
        "[EMAIL_1]": "x@test.invalid",
        "[IBAN_1]": IBAN,
        "[EMAIL_2]": "y@test.invalid",
    }


def test_pseudonymize_accepts_findings_in_any_order() -> None:
    text = "x@test.invalid und y@test.invalid"
    findings = find_patterns(text)

    assert pseudonymize(text, list(reversed(findings))) == pseudonymize(text, findings)


def test_pseudonymize_keeps_unicode_around_placeholders() -> None:
    text = "Schöne Grüße 👋 an ä@test.invalid – Danke"
    finding = Finding(kind="email", start=18, end=32, value="ä@test.invalid")

    assert pseudonymize(text, [finding])[0] == "Schöne Grüße 👋 an [EMAIL_1] – Danke"


def test_pseudonymize_leaves_uncertain_findings_in_text() -> None:
    text = "Konto DE88370400440532013000, Mail a@test.invalid"
    uncertain = Finding("iban", 6, 28, "DE88370400440532013000", certain=False)

    assert pseudonymize(text, [uncertain, *find_patterns(text)]) == (
        "Konto DE88370400440532013000, Mail [EMAIL_1]",
        {"[EMAIL_1]": "a@test.invalid"},
    )


def test_pseudonymize_ignores_uncertain_finding_overlapping_certain_one() -> None:
    text = "Herr Mai am 3. Mai 2026"
    findings = [Finding("date", 12, 23, "3. Mai 2026"), Finding("name", 15, 18, "Mai", False)]

    assert pseudonymize(text, findings)[0] == "Herr Mai am [DATE_1]"


def test_pseudonymize_rejects_overlapping_findings() -> None:
    text = "0123456789"
    findings = [Finding("svnr", 0, 10, text), Finding("phone", 5, 10, text[5:])]

    with pytest.raises(ValueError):
        pseudonymize(text, findings)


def test_pseudonymize_rejects_finding_not_matching_text_without_leaking_value() -> None:
    finding = Finding(kind="email", start=0, end=5, value="geheim@test.invalid")

    with pytest.raises(ValueError) as excinfo:
        pseudonymize("Hallo Welt", [finding])

    assert "geheim" not in str(excinfo.value)
    assert "Hallo" not in str(excinfo.value)
