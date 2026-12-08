import importlib.util
import json
from pathlib import Path

import pytest

from placeholder_bridge.marking import Finding

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "make_results.py"


@pytest.fixture
def mr():
    spec = importlib.util.spec_from_file_location("make_results", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CASES = [
    {
        "id": "a",
        "text": "Max Muster",
        "expected": [{"kind": "name", "start": 0, "end": 10, "value": "Max Muster"}],
    },
    {
        "id": "b",
        "text": "a@b.de 1.2.2020",
        "expected": [
            {"kind": "email", "start": 0, "end": 6, "value": "a@b.de"},
            {"kind": "date", "start": 7, "end": 15, "value": "1.2.2020"},
        ],
    },
]


def finder(text):
    # finds the name exactly, the e-mail with a wrong end and misses the date
    return {
        "Max Muster": [Finding("name", 0, 10, "Max Muster")],
        "a@b.de 1.2.2020": [Finding("email", 0, 5, "a@b.d")],
    }[text]


def test_score_counts_documents_annotations_and_exact_scores(mr):
    s = mr.score(CASES, finder, threshold=0.3)
    assert (s["documents"], s["annotations"]) == (2, 3)
    assert s["match"] == "exact" and s["threshold"] == 0.3
    assert s["precision"] == 0.5 and s["recall"] == 0.3333


def test_score_reports_overlap_scores_and_missed_items(mr):
    s = mr.score(CASES, finder, threshold=None)
    assert s["overlap_precision"] == pytest.approx(1.0)
    assert s["overlap_recall"] == 0.6667
    assert s["missed"] == 1


def test_score_rounds_to_four_decimals(mr):
    s = mr.score(CASES, finder, threshold=None)
    assert s["recall"] == 0.3333


def test_build_results_names_script_and_threshold_selection(mr):
    data = mr.build_results({"final": {"documents": 1}}, {"method": "m", "dataset": "d"})
    assert data["generated_by"] == "scripts/make_results.py"
    assert (ROOT / data["generated_by"]).is_file()
    assert data["threshold_selection"] == {"method": "m", "dataset": "d"}
    assert data["evaluations"] == {"final": {"documents": 1}}


def test_threshold_selection_names_the_development_set(mr):
    sel = mr.THRESHOLD_SELECTION
    assert sel["threshold"] == 0.3
    assert "devset" in sel["dataset"] and sel["split"] == "development"


def test_kiji_source_names_dataset_split_and_filter(mr):
    src = mr.KIJI_SOURCE
    assert src["source"] == "https://huggingface.co/datasets/DataikuNLP/kiji-pii-training-data"
    assert src["split"] == "test" and "German" in src["filter"]


def test_write_results_is_byte_identical_on_repeat(mr, tmp_path):
    data = mr.build_results({"b": {"x": 1}, "a": {"y": 2}}, {"method": "m"})
    first, second = tmp_path / "1.json", tmp_path / "2.json"
    mr.write_results(data, first)
    mr.write_results(data, second)
    assert first.read_bytes() == second.read_bytes()
    assert json.loads(first.read_text(encoding="utf-8")) == data


def rules_finder(text):
    # finds only the e-mail, exactly
    return {"Max Muster": [], "a@b.de 1.2.2020": [Finding("email", 0, 6, "a@b.de")]}[text]


def test_score_reports_exact_scores_per_kind(mr):
    by_kind = mr.score(CASES, finder, threshold=None)["by_kind"]
    assert by_kind["name"] == {"annotations": 1, "precision": 1.0, "recall": 1.0}
    assert by_kind["email"] == {"annotations": 1, "precision": 0.0, "recall": 0.0}
    assert by_kind["date"] == {"annotations": 1, "precision": None, "recall": 0.0}


def test_build_evaluations_scores_final_holdout_and_kiji(mr):
    sets = {"final": CASES, "holdout": CASES[:1], "kiji_de": CASES[1:]}
    ev = mr.build_evaluations(sets, finder, rules_finder, threshold=0.3)
    assert set(ev) == {"final", "final_rules_only", "holdout", "kiji_de"}
    assert ev["holdout"]["documents"] == 1 and ev["holdout"]["threshold"] == 0.3
    assert ev["final_rules_only"]["recall"] == 0.3333
    assert ev["final_rules_only"]["threshold"] is None
    assert ev["kiji_de"]["source"] == mr.KIJI_SOURCE["source"]


def test_development_scores_sit_under_threshold_selection(mr):
    sel = mr.threshold_selection_with_scores(CASES, finder, rules_finder)
    assert sel["dataset"] == mr.THRESHOLD_SELECTION["dataset"]
    assert sel["development_scores"]["rules_and_gliner"]["recall"] == 0.3333
    assert sel["development_scores"]["rules_only"]["recall"] == 0.3333
