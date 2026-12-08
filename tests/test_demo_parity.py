import importlib.util
import json
import re
from pathlib import Path

import pytest

from placeholder_bridge.briefing import pseudonymize
from placeholder_bridge.marking import find_all

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "demo_parity.py"


@pytest.fixture(scope="module")
def dp():
    spec = importlib.util.spec_from_file_location("demo_parity", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_at_least_50_distinct_synthetic_cases(dp):
    texts = dp.synthetic_cases()
    assert len(texts) >= 50 and len(set(texts)) == len(texts)
    assert dp.synthetic_cases() == texts, "cases must be the same on every run"


def test_cases_cover_every_rule_kind(dp):
    kinds = {f.kind for t in dp.synthetic_cases() for f in find_all(t)}
    assert {"name", "email", "iban", "phone", "date", "svnr", "street", "postal_city"} <= kinds


def test_compare_counts_cases_that_differ(dp):
    a = [[{"kind": "name", "start": 0, "end": 3, "certain": True}], []]
    b = [[{"kind": "name", "start": 0, "end": 3, "certain": False}], []]
    assert dp.compare(a, a) == 0
    assert dp.compare(a, b) == 1


def test_browser_rules_match_python_rules_on_all_cases(dp):
    texts = dp.synthetic_cases()
    assert dp.compare(dp.python_findings(texts), dp.browser_findings(texts)) == 0


def test_browser_pseudonymize_matches_python(dp):
    texts = dp.synthetic_cases()
    expected = [pseudonymize(t, find_all(t)) for t in texts]
    assert dp.browser_pseudonymize(texts) == [[out, mapping] for out, mapping in expected]


def test_parity_report_has_cases_mismatches_and_generator(dp, tmp_path):
    out = tmp_path / "parity.json"
    dp.write_report(out, cases=60, mismatches=0)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data == {
        "cases": 60,
        "mismatches": 0,
        "generated_by": "scripts/demo_parity.py",
        "rules": "find_all without a model",
    }


def test_browser_rules_contain_no_network_calls():
    js = (ROOT / "docs" / "demo" / "rules.js").read_text(encoding="utf-8")
    assert not re.search(r"https?://|fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon", js)
