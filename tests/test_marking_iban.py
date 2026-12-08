from placeholder_bridge.marking import Finding, find_patterns

# Standard documentation example IBANs (not real accounts), valid ISO 13616 checksum.
DE_IBAN = "DE89370400440532013000"
DE_IBAN_SPACED = "DE89 3704 0044 0532 0130 00"
AT_IBAN_SPACED = "AT61 1904 3002 3457 3201"


def _ibans(text: str) -> list[Finding]:
    return [f for f in find_patterns(text) if f.kind == "iban"]


def test_find_patterns_detects_compact_iban_with_position() -> None:
    text = f"Konto: {DE_IBAN} bitte."

    assert _ibans(text) == [Finding(kind="iban", start=7, end=29, value=DE_IBAN)]


def test_find_patterns_detects_iban_in_groups_of_four() -> None:
    text = f"IBAN {DE_IBAN_SPACED}, danke"

    findings = _ibans(text)

    assert [f.value for f in findings] == [DE_IBAN_SPACED]
    assert text[findings[0].start : findings[0].end] == DE_IBAN_SPACED


def test_find_patterns_detects_austrian_iban_at_sentence_end() -> None:
    text = f"Überweisung auf {AT_IBAN_SPACED}."

    assert [f.value for f in _ibans(text)] == [AT_IBAN_SPACED]


def test_find_patterns_ignores_iban_with_invalid_checksum() -> None:
    assert _ibans("Konto DE88370400440532013000 und DE88 3704 0044 0532 0130 00") == []


def test_find_patterns_ignores_short_letter_digit_codes() -> None:
    assert _ibans("Formular AB12 und Zimmer DE01 im Stock 3") == []


def test_find_patterns_reports_iban_and_email_in_order() -> None:
    text = f"{AT_IBAN_SPACED} oder max@test.invalid"

    assert [f.kind for f in find_patterns(text)] == ["iban", "email"]
