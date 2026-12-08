import json
from pathlib import Path

import pytest

from placeholder_bridge.marking import find_patterns

TESTSET = Path(__file__).parent / "testsuite" / "pii_testset.json"
CASES = json.loads(TESTSET.read_text(encoding="utf-8"))["cases"]
PATTERN_KINDS = {"email", "iban", "phone", "date", "svnr"}
# Kinds that patterns cannot find; the test set holds them to measure other finders.
NON_PATTERN_KINDS = {"name", "street", "postal_city"}
SALUTATIONS = ("Herr", "Frau", "Dr.", "Mag.", "Ing.")


def test_testset_covers_every_kind() -> None:
    kinds = {finding["kind"] for case in CASES for finding in case["expected"]}

    assert kinds == PATTERN_KINDS | NON_PATTERN_KINDS


def test_testset_positions_match_values() -> None:
    for case in CASES:
        for finding in case["expected"]:
            assert case["text"][finding["start"] : finding["end"]] == finding["value"], case["id"]


def test_testset_names_exclude_salutations_and_titles() -> None:
    names = [f["value"] for case in CASES for f in case["expected"] if f["kind"] == "name"]

    assert names
    assert not [name for name in names if name.startswith(SALUTATIONS)]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_find_patterns_matches_testset_exactly(case: dict[str, object]) -> None:
    found = [
        {"kind": f.kind, "start": f.start, "end": f.end, "value": f.value}
        for f in find_patterns(str(case["text"]))
    ]
    expected = [f for f in case["expected"] if f["kind"] in PATTERN_KINDS]

    assert found == expected
