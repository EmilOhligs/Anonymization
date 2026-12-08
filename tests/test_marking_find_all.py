import json
from pathlib import Path

import pytest

from placeholder_bridge.marking import Finding, find_all, find_patterns

BAD_IBAN = "DE88370400440532013000"
TESTSET = Path(__file__).parent / "testsuite" / "pii_testset.json"
CASES = json.loads(TESTSET.read_text(encoding="utf-8"))["cases"]


def test_find_all_includes_names_and_drops_uncertain_repeat_inside_date() -> None:
    text = "Frau Mai hat am 3. Mai 2026 angerufen."

    assert find_all(text) == [Finding("name", 5, 8, "Mai"), Finding("date", 16, 27, "3. Mai 2026")]


def test_find_all_passes_known_names_to_name_finder() -> None:
    text = "Kunde: Erika Musterfrau, Kundennummer 30418"

    assert find_all(text, known_names=["Erika Musterfrau"]) == [
        Finding("name", 7, 23, "Erika Musterfrau")
    ]


def test_find_all_includes_addresses() -> None:
    text = "Max Mustermann\nMusterweg 12\n1010 Wien"

    assert [(f.kind, f.value, f.certain) for f in find_all(text)] == [
        ("name", "Max Mustermann", True),
        ("street", "Musterweg 12", True),
        ("postal_city", "1010 Wien", True),
    ]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_find_all_reports_no_certain_address_outside_testset(case: dict) -> None:
    kinds = {"street", "postal_city"}
    expected = {(f["kind"], f["start"], f["end"]) for f in case["expected"] if f["kind"] in kinds}
    found = {
        (f.kind, f.start, f.end) for f in find_all(case["text"]) if f.kind in kinds and f.certain
    }

    assert found <= expected


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_find_all_reports_no_certain_name_outside_testset(case: dict) -> None:
    expected = {(f["start"], f["end"]) for f in case["expected"] if f["kind"] == "name"}
    found = {(f.start, f.end) for f in find_all(case["text"]) if f.kind == "name" and f.certain}

    assert found <= expected


def test_find_all_reports_iban_with_invalid_checksum_as_uncertain() -> None:
    assert find_all(f"Konto {BAD_IBAN} bitte") == [Finding("iban", 6, 28, BAD_IBAN, certain=False)]


@pytest.mark.parametrize("number", ["1238 010180", "1000 010180"])
def test_find_all_reports_svnr_with_failed_check_as_uncertain(number: str) -> None:
    assert find_all(f"SV-Nr. {number}") == [Finding("svnr", 7, 18, number, certain=False)]


def test_find_all_keeps_certain_pattern_findings() -> None:
    text = "Konto AT61 1904 3002 3457 3201, Mail a@test.invalid, am 12.03.2026"

    assert find_all(text) == find_patterns(text)


def test_find_all_does_not_report_failed_date_or_phone_checks() -> None:
    assert find_all("am 31.02.2026, Zimmer 0123") == []


def test_find_all_drops_uncertain_finding_overlapping_certain_one() -> None:
    # The phone pattern matches inside this IBAN; a certain finding is never given up.
    text = "IBAN: DE88 3704 0044 0532 0130 00"

    assert [(f.kind, f.certain) for f in find_all(text)] == [("phone", True)]
