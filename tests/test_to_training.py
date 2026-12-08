import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "to_training.py"

TEXT = "Frau Lena Hofbauer, Neubaugasse 3, A-1070 Wien, Bäckerei Steiner GmbH"


def load_script():
    spec = importlib.util.spec_from_file_location("to_training", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def tt():
    return load_script()


def ent(text: str, kind: str, value: str) -> dict:
    start = text.index(value)
    return {"kind": kind, "start": start, "end": start + len(value), "value": value}


def make_case(text: str = TEXT, *pairs: tuple[str, str], case_id: str = "c1") -> dict:
    return {"id": case_id, "text": text, "expected": [ent(text, k, v) for k, v in pairs]}


def entities(tt, case: dict) -> dict:
    return tt.case_to_example(case)["output"]["entities"]


def test_case_to_example_keeps_input_text(tt) -> None:
    assert tt.case_to_example(make_case(TEXT))["input"] == TEXT


def test_case_to_example_maps_name_to_person_name(tt) -> None:
    out = entities(tt, make_case(TEXT, ("name", "Lena Hofbauer")))
    assert [e["text"] for e in out["person name"]] == ["Lena Hofbauer"]


def test_case_to_example_maps_street_to_street_address(tt) -> None:
    out = entities(tt, make_case(TEXT, ("street", "Neubaugasse 3")))
    assert [e["text"] for e in out["street_address"]] == ["Neubaugasse 3"]


def test_case_to_example_maps_org_to_organization(tt) -> None:
    out = entities(tt, make_case(TEXT, ("org", "Bäckerei Steiner GmbH")))
    assert [e["text"] for e in out["organization"]] == ["Bäckerei Steiner GmbH"]


def test_case_to_example_splits_postal_city_with_country_prefix(tt) -> None:
    out = entities(tt, make_case(TEXT, ("postal_city", "A-1070 Wien")))
    assert [e["text"] for e in out["postal_code"]] == ["A-1070"]
    assert [e["text"] for e in out["city"]] == ["Wien"]


def test_case_to_example_splits_postal_city_without_country_prefix(tt) -> None:
    text = "Wohnort 80331 München Mitte"
    out = entities(tt, make_case(text, ("postal_city", "80331 München Mitte")))
    assert [e["text"] for e in out["postal_code"]] == ["80331"]
    assert [e["text"] for e in out["city"]] == ["München Mitte"]


def test_case_to_example_split_positions_match_text(tt) -> None:
    out = entities(tt, make_case(TEXT, ("postal_city", "A-1070 Wien")))
    for e in out["postal_code"] + out["city"]:
        assert TEXT[e["start"] : e["end"]] == e["text"]


def test_case_to_example_lists_every_label_even_when_empty(tt) -> None:
    from placeholder_bridge.marking.gliner import LABELS

    out = entities(tt, make_case("Nichts Besonderes hier."))
    assert out == {label: [] for label in LABELS}


def test_case_to_example_ignores_other_kinds(tt) -> None:
    text = "Mail lena@example.org, Tel 0660 1234567, am 01.02.2020, AT61 1904 3002 3457 3201"
    pairs = [
        ("email", "lena@example.org"),
        ("phone", "0660 1234567"),
        ("date", "01.02.2020"),
        ("iban", "AT61 1904 3002 3457 3201"),
    ]
    out = entities(tt, make_case(text, *pairs))
    assert all(v == [] for v in out.values())


def test_case_to_example_sorts_entities_by_start(tt) -> None:
    text = "Anna Berger und Lena Hofbauer"
    case = make_case(text, ("name", "Lena Hofbauer"), ("name", "Anna Berger"))
    starts = [e["start"] for e in entities(tt, case)["person name"]]
    assert starts == sorted(starts) and len(starts) == 2


def test_case_to_example_rejects_unsplittable_postal_city(tt) -> None:
    text = "Ort: Wien"
    with pytest.raises(ValueError):
        tt.case_to_example(make_case(text, ("postal_city", "Wien")))


def test_case_to_example_rejects_position_not_matching_text(tt) -> None:
    case = make_case(TEXT, ("name", "Lena Hofbauer"))
    case["expected"][0]["start"] += 1
    case["expected"][0]["end"] += 1
    with pytest.raises(ValueError):
        tt.case_to_example(case)


def test_case_to_example_error_names_case_id_but_not_text(tt) -> None:
    case = make_case(TEXT, ("name", "Lena Hofbauer"), case_id="fall-42")
    case["expected"][0]["start"] += 1
    case["expected"][0]["end"] += 1
    with pytest.raises(ValueError) as info:
        tt.case_to_example(case)
    message = str(info.value)
    assert "fall-42" in message
    assert "Hofbauer" not in message and "Neubaugasse" not in message


def write_set(path: Path, cases: list[dict]) -> Path:
    path.write_text(json.dumps({"description": "x", "cases": cases}), encoding="utf-8")
    return path


def test_main_writes_one_json_line_per_case(tt, tmp_path) -> None:
    cases = [
        make_case(TEXT, ("name", "Lena Hofbauer"), case_id="a"),
        make_case("Leer.", case_id="b"),
    ]
    src = write_set(tmp_path / "in.json", cases)
    out = tmp_path / "out.jsonl"
    assert tt.main([str(src), str(out)]) == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines == [json.dumps(tt.case_to_example(c), ensure_ascii=False) for c in cases]


def test_main_keeps_umlauts_unescaped(tt, tmp_path) -> None:
    src = write_set(tmp_path / "in.json", [make_case(TEXT)])
    out = tmp_path / "out.jsonl"
    tt.main([str(src), str(out)])
    assert "Bäckerei" in out.read_text(encoding="utf-8")


def test_main_refuses_input_under_testsuite(tt, tmp_path) -> None:
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as info:
        tt.main([str(ROOT / "tests" / "testsuite" / "pii_devset.json"), str(out)])
    assert info.value.code != 0
    assert not out.exists()


def test_main_refuses_input_under_testsuite_in_other_spelling(tt, tmp_path) -> None:
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as info:
        tt.main([str(ROOT / "Tests" / "TestSuite" / "pii_devset.json"), str(out)])
    assert info.value.code != 0
    assert not out.exists()


def test_main_refuses_a_copy_of_a_test_set(tt, tmp_path) -> None:
    copy = tmp_path / "copy.json"
    copy.write_bytes((ROOT / "tests" / "testsuite" / "pii_testset.json").read_bytes())
    out = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as info:
        tt.main([str(copy), str(out)])
    assert info.value.code != 0
    assert not out.exists()


def test_main_refuses_output_outside_datasets_inside_the_repo(tt, tmp_path) -> None:
    src = write_set(tmp_path / "in.json", [make_case(TEXT)])
    out = ROOT / "docs" / "x.jsonl"
    try:
        with pytest.raises(SystemExit) as info:
            tt.main([str(src), str(out)])
        assert info.value.code != 0
        assert not out.exists()
    finally:
        out.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("start", "end"),
    [(-3, len(TEXT)), (True, 5), (0, len(TEXT) + 1), (5, 5), (7, 3), (0.0, 4)],
    ids=["negative-start", "bool-start", "end-too-large", "empty", "reversed", "float-start"],
)
def test_case_to_example_rejects_invalid_positions(tt, start, end) -> None:
    value = TEXT[start:end] if isinstance(start, int) else TEXT[:4]
    case = {
        "id": "c1",
        "text": TEXT,
        "expected": [{"kind": "name", "start": start, "end": end, "value": value}],
    }
    with pytest.raises(ValueError):
        tt.case_to_example(case)
