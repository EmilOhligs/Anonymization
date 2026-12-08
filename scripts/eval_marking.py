"""Evaluate marking (patterns, names, addresses) on the PII test set: precision and recall.

Usage: python scripts/eval_marking.py [SET] [--model DIR ...] [--threshold T ...] [--errors]
Without --model only the rules are scored (exact). With models, rules, each model at each
threshold (default 0.5) and rules + model are scored exact and with overlap (paired one to one).
--errors lists missed and wrong findings with their text, only for sets in tests/testsuite.
(needs the package importable, e.g. via ``pip install -e .`` or ``PYTHONPATH=src``)
"""

import argparse
import functools
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from placeholder_bridge.marking import Finding, find_all
from placeholder_bridge.marking.gliner import (
    _clean_name,
    file_sha256,
    find_with_gliner,
    load_gliner,
)

DEFAULT_TESTSET = (
    Path(__file__).resolve().parent.parent / "tests" / "testsuite" / "pii_testset.json"
)
TESTSUITE_DIR = Path(__file__).resolve().parent.parent / "tests" / "testsuite"
# Holdout and final set are for comparing only; listing their errors would invite tuning.
SEALED = ("pii_holdout.json", "pii_final.json")
TOTAL = "total"


@dataclass
class KindScore:
    """Match counts for one kind. A match needs the same kind, start and end."""

    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    @property
    def expected(self) -> int:
        return self.true_positives + self.false_negatives

    @property
    def found(self) -> int:
        return self.true_positives + self.false_positives

    @property
    def precision(self) -> float | None:
        return self.true_positives / self.found if self.found else None

    @property
    def recall(self) -> float | None:
        return self.true_positives / self.expected if self.expected else None


def evaluate(
    cases: Iterable[dict],
    find: Callable[[str], list[Finding]] = find_all,
    overlap: bool = False,
) -> dict[str, KindScore]:
    """Compare ``find`` against the expected findings of each case, counted per kind.

    With ``overlap`` expected spans and findings of the same kind are paired one to one
    (greedy: first free overlapping finding per expected span, both in start order); unpaired
    findings are wrong, unpaired expected spans are missed.
    """
    scores: dict[str, KindScore] = {}
    for case in cases:
        if overlap:
            exp = sorted((f["kind"], f["start"], f["end"]) for f in case["expected"])
            free = sorted((f.kind, f.start, f.end) for f in find(case["text"]) if f.certain)
            for kind, start, end in exp:
                score = scores.setdefault(kind, KindScore())
                pair = next((g for g in free if g[0] == kind and g[1] < end and start < g[2]), None)
                if pair:
                    free.remove(pair)
                    score.true_positives += 1
                else:
                    score.false_negatives += 1
            for kind, _, _ in free:
                scores.setdefault(kind, KindScore()).false_positives += 1
            continue
        expected = {(f["kind"], f["start"], f["end"]) for f in case["expected"]}
        found = {(f.kind, f.start, f.end) for f in find(case["text"]) if f.certain}
        for kind, _, _ in expected & found:
            scores.setdefault(kind, KindScore()).true_positives += 1
        for kind, _, _ in found - expected:
            scores.setdefault(kind, KindScore()).false_positives += 1
        for kind, _, _ in expected - found:
            scores.setdefault(kind, KindScore()).false_negatives += 1
    return scores


def _percent(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.1f} %"


def format_table(scores: dict[str, KindScore]) -> str:
    """Render scores as a text table with one row per kind and a total row."""
    total = KindScore(
        true_positives=sum(s.true_positives for s in scores.values()),
        false_positives=sum(s.false_positives for s in scores.values()),
        false_negatives=sum(s.false_negatives for s in scores.values()),
    )
    rows = [(kind, scores[kind]) for kind in sorted(scores)] + [(TOTAL, total)]
    header = f"{'kind':<11} {'expected':>8} {'found':>8} {'correct':>8} "
    header += f"{'precision':>12} {'recall':>12}"
    lines = [header, "-" * len(header)]
    for kind, s in rows:
        lines.append(
            f"{kind:<11} {s.expected:>8} {s.found:>8} {s.true_positives:>8} "
            f"{_percent(s.precision):>12} {_percent(s.recall):>12}"
        )
    return "\n".join(lines)


def gliner_finder(model: Any, threshold: float) -> Callable[[str], list[Finding]]:
    """Return a finder where every model finding from ``threshold`` on counts as certain."""
    # cached: each run asks for the same texts several times (exact, overlap, errors)
    return functools.cache(lambda text: find_with_gliner(text, model, threshold, threshold))


def _replaces(m: Finding, overlapping: list[Finding]) -> bool:
    """Tell whether a model finding replaces the rule findings it overlaps."""
    if not overlapping:
        return False
    # email, IBAN, phone and date stay (0010, point 8)
    enclosed = all(m.start <= r.start and r.end <= m.end for r in overlapping)
    return (
        m.kind in ("org", "street")
        and enclosed
        and all(r.kind in ("name", "street") for r in overlapping)
    )


def combined_finder(
    rules_find: Callable[[str], list[Finding]], model_find: Callable[[str], list[Finding]]
) -> Callable[[str], list[Finding]]:
    """Return a finder where rules win, unless an org/street model finding replaces them."""

    def find(text: str) -> list[Finding]:
        rules = []
        for r in rules_find(text):
            if r.kind != "name" or not r.certain:
                rules.append(r)
            # same cleaning as for model names (private on purpose); rule names carry titles
            # a certain rule name that cleaning would drop stays (Pfarrer is also a surname)
            elif bounds := _clean_name(text, r.start, r.end):
                rules.append(replace(r, start=bounds[0], end=bounds[1], value=text[slice(*bounds)]))
            else:
                rules.append(r)
        certain = [r for r in rules if r.certain]
        models, replaced = [], []
        for m in model_find(text):
            overlapping = [r for r in certain if m.start < r.end and r.start < m.end]
            if _replaces(m, overlapping):
                models.append(m)
                replaced += overlapping
            elif not overlapping:
                models.append(m)
        return [r for r in rules if r not in replaced] + models

    return find


def list_errors(cases: Iterable[dict], find: Callable[[str], list[Finding]]) -> list[str]:
    """List missed and wrong certain findings (exact match) as lines, with the text at the span."""
    lines = []
    for case in cases:
        expected = {(f["kind"], f["start"], f["end"]) for f in case["expected"]}
        found = {(f.kind, f.start, f.end) for f in find(case["text"]) if f.certain}
        errors = [(s, e, "missed", k) for k, s, e in expected - found]
        errors += [(s, e, "wrong", k) for k, s, e in found - expected]
        lines += [
            f"{case['id']} {label} {kind} {s}-{e} {case['text'][s:e]}"
            for s, e, label, kind in sorted(errors)
        ]
    return lines


def load_model(folder: Path) -> Any:
    """Load a GLiNER folder with checksums of its own files (this script only measures;
    checking against fixed values is the caller's job)."""
    checksums = {
        file.relative_to(folder).as_posix(): file_sha256(file)
        for file in sorted(folder.rglob("*"))
        if file.is_file()
    }
    return load_gliner(folder, checksums)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("testset", nargs="?", type=Path, default=DEFAULT_TESTSET)
    parser.add_argument("--model", action="append", default=[])
    parser.add_argument("--threshold", action="append", type=float)
    # --errors prints document text, so it is only allowed for the invented test sets
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args(argv)
    if args.threshold and not args.model:
        parser.error("--threshold needs --model")
    path = args.testset.resolve()
    if args.errors and (
        not path.is_relative_to(TESTSUITE_DIR) or path in {TESTSUITE_DIR / s for s in SEALED}
    ):
        parser.error("--errors only for an unsealed testset inside the testsuite")
    cases = json.loads(args.testset.read_text(encoding="utf-8"))["cases"]
    runs = [("rules", find_all)]
    for folder in args.model:
        model = load_model(Path(folder))
        for t in args.threshold or [0.5]:
            name = f"{Path(folder).name}, threshold {t}"
            model_find = gliner_finder(model, t)
            runs.append((name, model_find))
            runs.append((f"rules + {name}", combined_finder(find_all, model_find)))
    if not args.model:
        parts = [format_table(evaluate(cases))]
    else:
        parts = [
            f"## {name}, {label}\n{format_table(evaluate(cases, find, overlap))}"
            for name, find in runs
            for label, overlap in (("exact", False), ("overlap", True))
        ]
    if args.errors:
        parts += [
            "\n".join([f"## Errors: {name}", *list_errors(cases, find)]) for name, find in runs
        ]
    print("\n\n".join(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
