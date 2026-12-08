import pytest

from placeholder_bridge.briefing import pseudonymize
from placeholder_bridge.marking import find_patterns
from placeholder_bridge.merge import restore


def test_restore_without_placeholders_returns_text_unchanged() -> None:
    assert restore("Grüß Gott", {}) == ("Grüß Gott", [])


def test_restore_inserts_known_values() -> None:
    mapping = {"[EMAIL_1]": "a@test.invalid", "[IBAN_1]": "AT61 1904 3002 3457 3201"}

    assert restore("[EMAIL_1] zahlt auf [IBAN_1], [EMAIL_1]", mapping) == (
        "a@test.invalid zahlt auf AT61 1904 3002 3457 3201, a@test.invalid",
        [],
    )


def test_restore_keeps_and_reports_unknown_placeholders_once() -> None:
    mapping = {"[EMAIL_1]": "a@test.invalid"}

    assert restore("[EMAIL_1], [PHONE_3] und [EMAIL_9], [PHONE_3]", mapping) == (
        "a@test.invalid, [PHONE_3] und [EMAIL_9], [PHONE_3]",
        ["[PHONE_3]", "[EMAIL_9]"],
    )


def test_restore_ignores_brackets_that_are_not_placeholders() -> None:
    text = "Siehe [Anlage 1] und [email_1] sowie [EMAIL_]"

    assert restore(text, {}) == (text, [])


@pytest.mark.parametrize("variant", ["[Email_1]", "[email_1]", "[EMAIL 1]", "[EMAIL-1]"])
def test_restore_inserts_values_for_variants_of_known_placeholders(variant: str) -> None:
    mapping = {"[EMAIL_1]": "a@test.invalid"}

    assert restore(f"Bitte an {variant} senden", mapping) == (
        "Bitte an a@test.invalid senden",
        [],
    )


def test_restore_keeps_variants_of_unknown_placeholders_without_reporting() -> None:
    text = "Siehe [Anlage 1], [Email_2] und [EMAIL-3]"

    assert restore(text, {"[EMAIL_1]": "a@test.invalid"}) == (text, [])


def test_restore_does_not_replace_inside_inserted_values() -> None:
    mapping = {"[EMAIL_1]": "[IBAN_1]", "[IBAN_1]": "AT61 1904 3002 3457 3201"}

    assert restore("[EMAIL_1]", mapping) == ("[IBAN_1]", [])


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Schöne Grüße 👋 an erika@test.invalid – Konto AT61 1904 3002 3457 3201.",
        "Ärger mit ö@test.invalid? Rückruf +43 664 1234567 am 3. Jänner 2026, ß@test.invalid",
    ],
)
def test_restore_reverses_pseudonymize(text: str) -> None:
    pseudo_text, mapping = pseudonymize(text, find_patterns(text))

    assert restore(pseudo_text, mapping) == (text, [])
