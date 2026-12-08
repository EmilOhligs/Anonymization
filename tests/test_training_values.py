import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VALUES = json.loads((ROOT / "scripts" / "training_values.json").read_text(encoding="utf-8"))


def _test_set_values(kind: str) -> list[str]:
    found = []
    for path in sorted((ROOT / "tests" / "testsuite").glob("*.json")):
        for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
            found += [e["value"] for e in case["expected"] if e["kind"] == kind]
    return found


def _name_words() -> set[str]:
    return {w.strip(".,;:").casefold() for v in _test_set_values("name") for w in v.split()}


def _street_stems() -> set[str]:
    stems = {
        re.split(r"\d", v)[0].replace("Postfach", "").strip() for v in _test_set_values("street")
    }
    return {s.casefold() for s in stems if s}


def test_training_values_have_no_first_name_from_a_test_set() -> None:
    words = _name_words()
    # counted, not listed: a failing assert must not show test set values
    assert sum(n.casefold() in words for n in VALUES["first_names"]) == 0


def test_training_values_have_no_last_name_from_a_test_set() -> None:
    words = _name_words()
    assert sum(n.casefold() in words for n in VALUES["last_names"]) == 0


def test_training_values_have_no_street_from_a_test_set() -> None:
    stems = _street_stems()
    assert sum(s.casefold() in stems for s in VALUES["streets"]) == 0


def test_training_values_have_no_fixed_organisation_from_a_test_set() -> None:
    fixed = {p.casefold() for p in VALUES["org_patterns"] if "{" not in p}
    assert sum(v.casefold() in fixed for v in _test_set_values("org")) == 0
