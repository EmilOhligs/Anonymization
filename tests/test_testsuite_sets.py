import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SUITE = ROOT / "tests" / "testsuite"
SETS = {
    "devset": (SUITE / "pii_devset.json", SUITE / "devset", 140),
    "final": (SUITE / "pii_final.json", SUITE / "final", 55),
}
TITLE = re.compile(r"^(Herr|Frau|Dr\.|Mag\.|DI|Prof\.)(\s|$)")


def build(folder: Path) -> dict:
    spec = importlib.util.spec_from_file_location(
        "build_testset", ROOT / "scripts" / "build_testset.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(folder)


@pytest.fixture(params=sorted(SETS))
def testset(request):
    path, folder, minimum = SETS[request.param]
    return json.loads(path.read_text(encoding="utf-8")), folder, minimum


def test_set_file_is_up_to_date_with_sources(testset) -> None:
    data, folder, _ = testset
    built = build(folder)
    # compare ids only: a diff of the cases would print text of the sealed final set
    stale = [a["id"] for a, b in zip(data["cases"], built["cases"], strict=False) if a != b]
    assert len(data["cases"]) == len(built["cases"])
    assert data["description"] == built["description"]
    assert stale == []


def test_set_positions_match_values(testset) -> None:
    data, _, _ = testset
    bad = [
        c["id"]
        for c in data["cases"]
        for e in c["expected"]
        if c["text"][e["start"] : e["end"]] != e["value"]
    ]
    assert bad == []


def test_set_has_minimum_number_of_cases(testset) -> None:
    data, _, minimum = testset
    assert len(data["cases"]) >= minimum


def test_set_contains_every_core_kind(testset) -> None:
    data, _, _ = testset
    kinds = {e["kind"] for c in data["cases"] for e in c["expected"]}
    assert {"name", "street", "postal_city", "org"} <= kinds


def test_set_names_have_no_leading_salutation_or_title(testset) -> None:
    data, _, _ = testset
    bad = [
        c["id"]
        for c in data["cases"]
        for e in c["expected"]
        if e["kind"] == "name" and TITLE.match(e["value"])
    ]
    assert bad == []


def test_sets_share_no_ids_or_texts() -> None:
    sets = {
        name: json.loads(path.read_text(encoding="utf-8"))["cases"]
        for name, path in {
            "devset": SUITE / "pii_devset.json",
            "final": SUITE / "pii_final.json",
            "testset": SUITE / "pii_testset.json",
            "holdout": SUITE / "pii_holdout.json",
        }.items()
    }
    shared = [
        (a, b)
        for a in sets
        for b in sets
        if a < b
        and (
            {c["id"] for c in sets[a]} & {c["id"] for c in sets[b]}
            or {c["text"] for c in sets[a]} & {c["text"] for c in sets[b]}
        )
    ]
    assert shared == []
