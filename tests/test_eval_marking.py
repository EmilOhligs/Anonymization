import importlib.util
import json
from pathlib import Path

import pytest

from placeholder_bridge.marking import Finding

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "eval_marking.py"
TESTSET = ROOT / "tests" / "testsuite" / "pii_testset.json"


def load_script():
    spec = importlib.util.spec_from_file_location("eval_marking", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def em():
    return load_script()


def fake_finder(results: dict[str, list[Finding]]):
    return lambda text: results.get(text, [])


CASES = [
    {
        "id": "a",
        "text": "eins",
        "expected": [
            {"kind": "email", "start": 0, "end": 4, "value": "eins"},
            {"kind": "iban", "start": 10, "end": 20, "value": "x"},
        ],
    },
    {
        "id": "b",
        "text": "zwei",
        "expected": [{"kind": "email", "start": 1, "end": 3, "value": "we"}],
    },
]


def test_evaluate_counts_hits_misses_and_extras_per_kind(em) -> None:
    finder = fake_finder(
        {
            "eins": [Finding("email", 0, 4, "eins"), Finding("phone", 5, 8, "123")],
            "zwei": [],
        }
    )

    scores = em.evaluate(CASES, finder)

    assert {
        kind: (s.true_positives, s.false_positives, s.false_negatives) for kind, s in scores.items()
    } == {
        "email": (1, 0, 1),
        "iban": (0, 0, 1),
        "phone": (0, 1, 0),
    }


def test_evaluate_requires_same_kind_and_span(em) -> None:
    finder = fake_finder({"zwei": [Finding("email", 1, 4, "wei")]})

    scores = em.evaluate([CASES[1]], finder)

    assert (scores["email"].true_positives, scores["email"].false_positives) == (0, 1)
    assert scores["email"].false_negatives == 1


def test_evaluate_ignores_uncertain_findings(em) -> None:
    finder = fake_finder({"zwei": [Finding("email", 1, 3, "we", certain=False)]})

    score = em.evaluate([CASES[1]], finder)["email"]

    assert (score.true_positives, score.false_positives, score.false_negatives) == (0, 0, 1)


def test_main_on_shipped_testset_finds_names(em, capsys) -> None:
    em.main([])

    rows = {line.split()[0]: line.split() for line in capsys.readouterr().out.splitlines()[2:]}
    assert int(rows["name"][2]) > 0


def test_score_precision_and_recall(em) -> None:
    score = em.KindScore(true_positives=3, false_positives=1, false_negatives=3)

    assert score.precision == pytest.approx(0.75)
    assert score.recall == pytest.approx(0.5)


def test_score_without_denominator_is_none(em) -> None:
    score = em.KindScore(true_positives=0, false_positives=0, false_negatives=0)

    assert score.precision is None
    assert score.recall is None


def test_format_table_has_sorted_rows_and_total(em) -> None:
    scores = {
        "phone": em.KindScore(true_positives=0, false_positives=1, false_negatives=0),
        "email": em.KindScore(true_positives=1, false_positives=1, false_negatives=0),
    }

    lines = em.format_table(scores).splitlines()

    assert lines[0].split() == [
        "kind",
        "expected",
        "found",
        "correct",
        "precision",
        "recall",
    ]
    rows = [line.split() for line in lines[2:]]
    assert rows == [
        ["email", "1", "2", "1", "50.0", "%", "100.0", "%"],
        ["phone", "0", "1", "0", "0.0", "%", "–"],
        ["total", "1", "3", "1", "33.3", "%", "100.0", "%"],
    ]


def test_format_table_contains_no_text_content(em) -> None:
    finder = fake_finder({"eins": [Finding("email", 0, 4, "eins")]})

    table = em.format_table(em.evaluate(CASES, finder))

    assert "eins" not in table
    assert "zwei" not in table


def test_main_on_shipped_testset_reports_every_kind(em, capsys) -> None:
    assert em.main([]) == 0

    out = capsys.readouterr().out
    kinds = {line.split()[0] for line in out.splitlines()[2:]}
    assert kinds == {
        "email",
        "iban",
        "phone",
        "date",
        "svnr",
        "name",
        "street",
        "postal_city",
        "total",
    }


def test_main_reads_given_testset(em, tmp_path, capsys) -> None:
    path = tmp_path / "set.json"
    text = "Mail an max@test.invalid"
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "x",
                        "text": text,
                        "expected": [
                            {"kind": "email", "start": 8, "end": 24, "value": "max@test.invalid"}
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    assert em.main([str(path)]) == 0

    rows = [line.split() for line in capsys.readouterr().out.splitlines()[2:]]
    assert rows == [
        ["email", "1", "1", "1", "100.0", "%", "100.0", "%"],
        ["total", "1", "1", "1", "100.0", "%", "100.0", "%"],
    ]


def test_evaluate_with_overlap_counts_overlapping_spans_of_the_same_kind(em) -> None:
    cases = [
        {
            "text": "t",
            "expected": [
                {"kind": "email", "start": 1, "end": 3},
                {"kind": "name", "start": 10, "end": 14},
            ],
        }
    ]
    finder = fake_finder(
        {
            "t": [
                Finding("email", 0, 2, "x"),
                Finding("email", 5, 6, "y"),
                Finding("street", 10, 14, "z"),
            ]
        }
    )

    scores = em.evaluate(cases, finder, overlap=True)

    assert {
        kind: (s.true_positives, s.false_positives, s.false_negatives) for kind, s in scores.items()
    } == {"email": (1, 1, 0), "name": (0, 0, 1), "street": (0, 1, 0)}


def test_evaluate_exact_is_the_default(em) -> None:
    finder = fake_finder({"zwei": [Finding("email", 0, 3, "zwe")]})

    score = em.evaluate([CASES[1]], finder)["email"]

    assert (score.true_positives, score.false_positives, score.false_negatives) == (0, 1, 1)


class ThresholdModel:
    """Answers like ``GLiNER2.extract_entities``: one person at 0.5, one organization at 0.9."""

    def extract_entities(self, text: str, labels: list[str], threshold: float, **kwargs) -> dict:
        hits = {"person name": (0, 5, 0.5), "organization": (6, 11, 0.9)}
        return {
            "entities": {
                label: [{"start": s, "end": e, "confidence": c}]
                for label, (s, e, c) in hits.items()
                if c >= threshold
            }
        }


def test_gliner_finder_treats_every_finding_from_the_threshold_as_certain(em) -> None:
    find = em.gliner_finder(ThresholdModel(), 0.4)

    assert find("Erika FIRMA") == [Finding("name", 0, 5, "Erika"), Finding("org", 6, 11, "FIRMA")]


def test_gliner_finder_drops_findings_below_the_threshold(em) -> None:
    find = em.gliner_finder(ThresholdModel(), 0.6)

    assert find("Erika FIRMA") == [Finding("org", 6, 11, "FIRMA")]


def test_load_model_verifies_all_files_of_the_folder(em, tmp_path, monkeypatch) -> None:
    import hashlib

    (tmp_path / "sub").mkdir()
    (tmp_path / "config.json").write_bytes(b"{}")
    (tmp_path / "sub" / "w.bin").write_bytes(b"w")
    seen = {}
    monkeypatch.setattr(em, "load_gliner", lambda folder, sums: seen.update(sums) or "model")

    assert em.load_model(tmp_path) == "model"
    assert seen == {
        "config.json": hashlib.sha256(b"{}").hexdigest(),
        "sub/w.bin": hashlib.sha256(b"w").hexdigest(),
    }


def test_main_with_models_reports_rules_and_each_model_and_threshold_exact_and_overlap(
    em, tmp_path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(em, "load_model", lambda folder: ThresholdModel())
    model_dir = tmp_path / "modell-a"

    args = [str(TESTSET), "--model", str(model_dir), "--threshold", "0.4", "--threshold", "0.6"]
    assert em.main(args) == 0

    headings = [line for line in capsys.readouterr().out.splitlines() if line.startswith("## ")]
    assert headings == [
        "## rules, exact",
        "## rules, overlap",
        "## modell-a, threshold 0.4, exact",
        "## modell-a, threshold 0.4, overlap",
        "## rules + modell-a, threshold 0.4, exact",
        "## rules + modell-a, threshold 0.4, overlap",
        "## modell-a, threshold 0.6, exact",
        "## modell-a, threshold 0.6, overlap",
        "## rules + modell-a, threshold 0.6, exact",
        "## rules + modell-a, threshold 0.6, overlap",
    ]


def test_main_with_models_output_contains_no_text_content(
    em, tmp_path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(em, "load_model", lambda folder: ThresholdModel())
    path = tmp_path / "set.json"
    case = {"id": "x", "text": "Erika FIRMA", "expected": [{"kind": "org", "start": 6, "end": 11}]}
    path.write_text(json.dumps({"cases": [case]}), encoding="utf-8")

    em.main([str(path), "--model", str(tmp_path / "m"), "--threshold", "0.4"])

    out = capsys.readouterr().out
    assert "Erika" not in out and "FIRMA" not in out


def test_main_rejects_a_threshold_without_a_model(em, capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        em.main(["--threshold", "0.4"])

    assert caught.value.code != 0


def _counts(scores) -> dict:
    return {k: (s.true_positives, s.false_positives, s.false_negatives) for k, s in scores.items()}


def test_evaluate_with_overlap_pairs_one_finding_with_at_most_one_expected_span(em) -> None:
    cases = [
        {
            "text": "t",
            "expected": [
                {"kind": "name", "start": 0, "end": 5},
                {"kind": "name", "start": 6, "end": 11},
            ],
        }
    ]
    finder = fake_finder({"t": [Finding("name", 0, 11, "x")]})

    scores = em.evaluate(cases, finder, overlap=True)

    assert _counts(scores) == {"name": (1, 0, 1)}


def test_evaluate_with_overlap_pairs_one_expected_span_with_at_most_one_finding(em) -> None:
    cases = [{"text": "t", "expected": [{"kind": "name", "start": 0, "end": 5}]}]
    finder = fake_finder({"t": [Finding("name", 0, 2, "x"), Finding("name", 3, 5, "y")]})

    scores = em.evaluate(cases, finder, overlap=True)

    assert _counts(scores) == {"name": (1, 1, 0)}


def test_combined_finder_lets_certain_rule_findings_win_over_overlapping_model_findings(
    em,
) -> None:
    rules = [Finding("email", 0, 5, "r"), Finding("iban", 10, 12, "r")]
    model = [Finding("name", 3, 8, "m1"), Finding("name", 20, 25, "m2")]

    find = em.combined_finder(lambda text: rules, lambda text: model)

    assert find("t") == rules + [model[1]]


def test_combined_finder_keeps_model_findings_overlapping_uncertain_rule_findings(em) -> None:
    rules = [Finding("name", 0, 5, "r", certain=False)]
    model = [Finding("name", 3, 8, "m")]

    find = em.combined_finder(lambda text: rules, lambda text: model)

    assert find("t") == rules + model


def test_list_errors_lists_missed_and_wrong_findings_in_case_then_start_order(em) -> None:
    cases = [
        {"id": "c1", "text": "Erika FIRMA", "expected": [{"kind": "name", "start": 0, "end": 5}]},
        {"id": "c2", "text": "Hallo Welt", "expected": [{"kind": "org", "start": 6, "end": 10}]},
    ]
    finder = fake_finder(
        {
            "Erika FIRMA": [
                Finding("name", 6, 11, "FIRMA"),
                Finding("name", 0, 1, "E", certain=False),
            ],
            "Hallo Welt": [Finding("org", 6, 10, "Welt")],
        }
    )

    assert em.list_errors(cases, finder) == [
        "c1 missed name 0-5 Erika",
        "c1 wrong name 6-11 FIRMA",
    ]


def _write_set(path) -> None:
    case = {"id": "x", "text": "Hallo Welt", "expected": [{"kind": "iban", "start": 0, "end": 5}]}
    path.write_text(json.dumps({"cases": [case]}), encoding="utf-8")


def test_main_rejects_errors_for_a_testset_outside_the_testsuite(em, tmp_path, monkeypatch) -> None:
    (tmp_path / "suite").mkdir()
    monkeypatch.setattr(em, "TESTSUITE_DIR", tmp_path / "suite")
    path = tmp_path / "set.json"
    _write_set(path)

    with pytest.raises(SystemExit) as caught:
        em.main([str(path), "--errors"])

    assert caught.value.code != 0


def test_main_with_errors_prints_error_lines_for_a_testset_inside_the_testsuite(
    em, tmp_path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(em, "TESTSUITE_DIR", tmp_path)
    path = tmp_path / "set.json"
    _write_set(path)

    assert em.main([str(path), "--errors"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert "## Errors: rules" in lines
    assert "x missed iban 0-5 Hallo" in lines


class CountingModel(ThresholdModel):
    def __init__(self) -> None:
        self.calls = 0

    def extract_entities(self, text: str, labels: list[str], threshold: float, **kwargs) -> dict:
        self.calls += 1
        return super().extract_entities(text, labels, threshold, **kwargs)


def test_gliner_finder_asks_the_model_once_per_text(em) -> None:
    model = CountingModel()
    find = em.gliner_finder(model, 0.4)

    first, second = find("Erika FIRMA"), find("Erika FIRMA")

    assert first == second
    assert model.calls == 1


@pytest.mark.parametrize("sealed", ["pii_final.json", "pii_holdout.json"])
def test_main_rejects_errors_for_sealed_sets(em, sealed) -> None:
    with pytest.raises(SystemExit) as caught:
        em.main([str(em.TESTSUITE_DIR / sealed), "--errors"])

    assert caught.value.code != 0


def test_combined_finder_lets_a_model_org_or_street_win_over_a_contained_rule_finding(em) -> None:
    rules = fake_finder(
        {"t": [Finding("name", 13, 18, "Kainz"), Finding("street", 30, 43, "Neubaugasse 3")]}
    )
    model = fake_finder(
        {"t": [Finding("org", 0, 18, "Ordination Dr. Kainz"), Finding("street", 30, 51, "x")]}
    )

    found = em.combined_finder(rules, model)("t")

    assert [(f.kind, f.start, f.end) for f in found] == [("org", 0, 18), ("street", 30, 51)]


def test_combined_finder_keeps_a_rule_finding_that_the_model_finding_only_overlaps(em) -> None:
    text = "Rechnung an Erika Muster von Huber AG heute"
    rules = fake_finder({text: [Finding("name", 12, 24, "Erika Muster")]})
    model = fake_finder({text: [Finding("org", 18, 37, "Muster von Huber AG")]})

    found = em.combined_finder(rules, model)(text)

    assert [(f.kind, f.start, f.end) for f in found] == [("name", 12, 24)]


def test_combined_finder_never_lets_a_model_finding_replace_a_rule_phone(em) -> None:
    rules = fake_finder({"t": [Finding("phone", 20, 32, "0664 1234567")]})
    model = fake_finder({"t": [Finding("street", 0, 32, "Hauptplatz 1, Tel 0664 1234567")]})

    found = em.combined_finder(rules, model)("t")

    assert [(f.kind, f.start, f.end) for f in found] == [("phone", 20, 32)]


def test_combined_finder_cleans_rule_names_and_keeps_their_certainty(em) -> None:
    text = "Gestern hat Herr Alois Kofler angerufen"
    rules = fake_finder({text: [Finding("name", 12, 29, "Herr Alois Kofler")]})
    model = fake_finder({text: [Finding("name", 17, 29, "Alois Kofler", certain=False)]})

    found = em.combined_finder(rules, model)(text)

    assert found == [Finding("name", 17, 29, "Alois Kofler")]


def test_combined_finder_keeps_a_rule_name_against_a_shorter_model_name(em) -> None:
    text = "Gestern hat Alois Kofler angerufen"
    rules = fake_finder({text: [Finding("name", 12, 24, "Alois Kofler")]})
    model = fake_finder({text: [Finding("name", 12, 17, "Alois")]})

    found = em.combined_finder(rules, model)(text)

    assert found == [Finding("name", 12, 24, "Alois Kofler")]


def test_combined_finder_keeps_a_certain_rule_name_that_cleaning_would_drop(em) -> None:
    text = "Brief an Herr Pfarrer heute"
    rules = fake_finder({text: [Finding("name", 9, 21, "Herr Pfarrer")]})

    found = em.combined_finder(rules, fake_finder({}))(text)

    assert found == [Finding("name", 9, 21, "Herr Pfarrer")]
