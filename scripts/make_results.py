"""Write results.json: every number on the project page and in the docs comes from here.

Usage: python scripts/make_results.py --model DIR --kiji CASES_JSON [--out results.json]
Scores rules + GLiNER2 at the fixed threshold on the final set, the holdout set and kiji
(German part), the rules alone on the final set, and both on the development set, where
the threshold was tuned (under threshold_selection, not under evaluations).
Never edit results.json by hand.
(needs the package importable, e.g. via ``pip install -e .`` or ``PYTHONPATH=src``)
"""

import argparse
import importlib.util
import json
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from placeholder_bridge.marking import Finding, find_all

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GENERATED_BY = "scripts/make_results.py"

_spec = importlib.util.spec_from_file_location("eval_marking", HERE / "eval_marking.py")
eval_marking = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eval_marking)

THRESHOLD_SELECTION = {
    "threshold": 0.3,
    "method": "tuned by hand on the development set (2026-11); the criterion was not recorded",
    "dataset": "tests/testsuite/pii_devset.json",
    "split": "development",
}
KIJI_SOURCE = {
    "source": "https://huggingface.co/datasets/DataikuNLP/kiji-pii-training-data",
    "split": "test",
    "filter": "language == German, cases whose spans match the text (scripts/kiji_to_cases.py)",
}


def _total(scores: dict) -> Any:
    return eval_marking.KindScore(
        true_positives=sum(s.true_positives for s in scores.values()),
        false_positives=sum(s.false_positives for s in scores.values()),
        false_negatives=sum(s.false_negatives for s in scores.values()),
    )


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def score(
    cases: Iterable[dict], find: Callable[[str], list[Finding]], threshold: float | None
) -> dict:
    """Return counts and exact and overlap scores of ``find`` on ``cases``, totals over kinds."""
    cases = list(cases)
    per_kind = eval_marking.evaluate(cases, find)
    exact = _total(per_kind)
    overlap = _total(eval_marking.evaluate(cases, find, overlap=True))
    return {
        "documents": len(cases),
        "annotations": sum(len(c["expected"]) for c in cases),
        "match": "exact",
        "threshold": threshold,
        "precision": _round(exact.precision),
        "recall": _round(exact.recall),
        "overlap_precision": _round(overlap.precision),
        "overlap_recall": _round(overlap.recall),
        "missed": overlap.false_negatives,
        "by_kind": {
            kind: {
                "annotations": s.expected,
                "precision": _round(s.precision),
                "recall": _round(s.recall),
            }
            for kind, s in sorted(per_kind.items())
        },
    }


def build_evaluations(
    sets: dict[str, list[dict]],
    combined: Callable[[str], list[Finding]],
    rules: Callable[[str], list[Finding]],
    threshold: float,
) -> dict:
    """Score rules + model on final, holdout and kiji, and the rules alone on final."""
    return {
        "final": score(sets["final"], combined, threshold),
        "final_rules_only": score(sets["final"], rules, None),
        "holdout": score(sets["holdout"], combined, threshold),
        "kiji_de": {**score(sets["kiji_de"], combined, threshold), **KIJI_SOURCE},
    }


def threshold_selection_with_scores(
    dev_cases: list[dict],
    combined: Callable[[str], list[Finding]],
    rules: Callable[[str], list[Finding]],
) -> dict:
    """Return the threshold selection with the scores on the set it was tuned on."""
    t = THRESHOLD_SELECTION["threshold"]
    return {
        **THRESHOLD_SELECTION,
        "development_scores": {
            "rules_and_gliner": score(dev_cases, combined, t),
            "rules_only": score(dev_cases, rules, None),
        },
    }


def build_results(evaluations: dict, threshold_selection: dict) -> dict:
    return {
        "generated_by": GENERATED_BY,
        "threshold_selection": threshold_selection,
        "evaluations": evaluations,
    }


def write_results(data: dict, path: Path) -> None:
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def _cases(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--kiji", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "results.json")
    args = parser.parse_args(argv)
    t = THRESHOLD_SELECTION["threshold"]
    model = eval_marking.load_model(args.model)
    combined = eval_marking.combined_finder(find_all, eval_marking.gliner_finder(model, t))
    suite = ROOT / "tests" / "testsuite"
    sets = {
        "final": _cases(suite / "pii_final.json"),
        "holdout": _cases(suite / "pii_holdout.json"),
        "kiji_de": _cases(args.kiji),
    }
    evaluations = build_evaluations(sets, combined, find_all, t)
    selection = threshold_selection_with_scores(
        _cases(suite / "pii_devset.json"), combined, find_all
    )
    write_results(build_results(evaluations, selection), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
