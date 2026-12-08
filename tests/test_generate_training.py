import importlib.util
import json
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "generate_training.py"

# Invented value lists for the tests.
VALUES = {
    "first_names": ["Lena", "Jonas"],
    "last_names": ["Hofbauer", "Brandl"],
    "streets": ["Neubaugasse", "Lindenweg"],
    "postal_cities": ["1070 Wien", "A-4020 Linz"],
    "org_patterns": ["Bäckerei {last} GmbH", "Gemeinde {city}"],
}


@pytest.fixture
def gt():
    spec = importlib.util.spec_from_file_location("generate_training", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _marks(text: str) -> list[tuple[str, str]]:
    import re

    return re.findall(r"⟦(\w+)\|([^⟧]*)⟧", text)


def test_fill_marks_a_full_name_from_the_value_lists(gt) -> None:
    filled = gt.fill("Frau ⟦name#1⟧ ruft an.", VALUES, random.Random(0))

    [(kind, value)] = _marks(filled)
    first, last = value.split(" ")
    assert kind == "name"
    assert first in VALUES["first_names"] and last in VALUES["last_names"]
    assert filled == f"Frau ⟦name|{value}⟧ ruft an."


def test_fill_uses_the_same_person_for_the_same_slot_number(gt) -> None:
    filled = gt.fill(
        "⟦name#1⟧ kam. Frau ⟦name#1.last⟧ und ⟦name#1.first⟧ sowie ⟦name#1.initial⟧.",
        VALUES,
        random.Random(3),
    )

    full, last, first, initial = (v for _, v in _marks(filled))
    assert full == f"{first} {last}"
    assert initial == f"{first[0]}. {last}"


def test_fill_gives_different_slot_numbers_different_people(gt) -> None:
    values = dict(VALUES, first_names=["Lena", "Jonas", "Mia"], last_names=["A", "B", "C"])

    for seed in range(20):
        filled = gt.fill("⟦name#1⟧ und ⟦name#2⟧", values, random.Random(seed))
        a, b = (v for _, v in _marks(filled))
        assert a != b


def test_fill_builds_street_postal_city_and_org(gt) -> None:
    filled = gt.fill("⟦org#1⟧, ⟦street#1⟧, ⟦postal_city#1⟧", VALUES, random.Random(1))

    (k1, org), (k2, street), (k3, postal) = _marks(filled)
    assert (k1, k2, k3) == ("org", "street", "postal_city")
    stem, number = street.rsplit(" ", 1)
    assert stem in VALUES["streets"] and 1 <= int(number) <= 199
    assert postal in VALUES["postal_cities"]
    assert org.startswith("Bäckerei ") or org.startswith("Gemeinde ")
    assert "{" not in org


def test_fill_is_deterministic_for_the_same_seed(gt) -> None:
    template = "⟦name#1⟧, ⟦street#1⟧, ⟦org#2⟧"

    assert gt.fill(template, VALUES, random.Random(7)) == gt.fill(
        template, VALUES, random.Random(7)
    )


def test_fill_never_produces_an_excluded_value(gt) -> None:
    exclude = frozenset({"Lena Hofbauer", "Jonas Hofbauer", "Lena Brandl"})

    for seed in range(30):
        [(_, value)] = _marks(gt.fill("⟦name#1⟧", VALUES, random.Random(seed), exclude))
        assert value == "Jonas Brandl"


def test_fill_gives_up_when_every_value_is_excluded(gt) -> None:
    exclude = frozenset(f"{f} {s}" for f in VALUES["first_names"] for s in VALUES["last_names"])

    with pytest.raises(ValueError):
        gt.fill("⟦name#1⟧", VALUES, random.Random(0), exclude)


@pytest.mark.parametrize("slot", ["⟦phone#1⟧", "⟦name#1.middle⟧", "⟦name⟧", "⟦street#1.last⟧"])
def test_fill_rejects_unknown_slots(gt, slot: str) -> None:
    with pytest.raises(ValueError):
        gt.fill(f"Text {slot} hier", VALUES, random.Random(0))


def _write_templates(folder: Path) -> None:
    folder.mkdir()
    (folder / "briefe.txt").write_text(
        "### brief_a\nSehr geehrte Frau ⟦name#1.last⟧,\nGruß ⟦name#2⟧\n\n"
        "### brief_b\n⟦org#1⟧\n⟦street#1⟧\n⟦postal_city#1⟧\n",
        encoding="utf-8",
    )


def test_generate_makes_variants_of_each_document_with_positions(gt, tmp_path) -> None:
    _write_templates(tmp_path / "tpl")

    cases = gt.generate(tmp_path / "tpl", VALUES, variants=3, seed=5)["cases"]

    assert [c["id"] for c in cases] == [
        "brief_a_v0",
        "brief_a_v1",
        "brief_a_v2",
        "brief_b_v0",
        "brief_b_v1",
        "brief_b_v2",
    ]
    for case in cases:
        assert case["expected"]
        for e in case["expected"]:
            assert case["text"][e["start"] : e["end"]] == e["value"]


def test_generate_is_deterministic_for_the_same_seed(gt, tmp_path) -> None:
    _write_templates(tmp_path / "tpl")

    first = gt.generate(tmp_path / "tpl", VALUES, variants=2, seed=1)
    second = gt.generate(tmp_path / "tpl", VALUES, variants=2, seed=1)

    assert first == second


def test_test_set_values_collects_names_streets_and_orgs(gt, tmp_path) -> None:
    path = tmp_path / "set.json"
    text = "Lena Hofbauer, Neubaugasse 3, 1070 Wien, Bäckerei Steiner GmbH, a@example.com"
    expected = [
        {"kind": "name", "start": 0, "end": 13, "value": "Lena Hofbauer"},
        {"kind": "street", "start": 15, "end": 28, "value": "Neubaugasse 3"},
        {"kind": "postal_city", "start": 30, "end": 39, "value": "1070 Wien"},
        {"kind": "org", "start": 41, "end": 62, "value": "Bäckerei Steiner GmbH"},
        {"kind": "email", "start": 64, "end": 77, "value": "a@example.com"},
    ]
    path.write_text(json.dumps({"cases": [{"id": "x", "text": text, "expected": expected}]}))

    assert gt.test_set_values([path]) == {
        "Lena Hofbauer",
        "Neubaugasse 3",
        "Bäckerei Steiner GmbH",
    }


def test_main_refuses_output_below_tests(gt, tmp_path) -> None:
    _write_templates(tmp_path / "tpl")
    values = tmp_path / "values.json"
    values.write_text(json.dumps(VALUES), encoding="utf-8")
    out = ROOT / "tests" / "generated.json"

    with pytest.raises(SystemExit) as caught:
        gt.main([str(tmp_path / "tpl"), str(values), str(out)])

    assert caught.value.code != 0
    assert not out.exists()


def test_main_writes_cases_without_values_from_the_test_sets(gt, tmp_path, monkeypatch) -> None:
    _write_templates(tmp_path / "tpl")
    values = tmp_path / "values.json"
    values.write_text(json.dumps(VALUES), encoding="utf-8")
    monkeypatch.setattr(gt, "test_set_values", lambda paths: {"Lena Hofbauer"})
    out = tmp_path / "out.json"

    assert gt.main([str(tmp_path / "tpl"), str(values), str(out), "--variants", "5"]) == 0

    cases = json.loads(out.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 10
    assert all(e["value"] != "Lena Hofbauer" for c in cases for e in c["expected"])


def _write_inputs(tmp_path: Path) -> tuple[Path, Path]:
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "a.txt").write_text("### d1\nFrau ⟦name#1⟧ ruft an.\n", encoding="utf-8")
    values = tmp_path / "values.json"
    values.write_text(json.dumps(VALUES), encoding="utf-8")
    return templates, values


@pytest.mark.parametrize("folder", ["tests/testsuite/devset", "Tests/testsuite/devset"])
def test_main_refuses_template_folder_under_tests(gt, tmp_path, folder) -> None:
    _, values = _write_inputs(tmp_path)
    out = tmp_path / "out.json"
    with pytest.raises(SystemExit) as info:
        gt.main([str(ROOT / folder), str(values), str(out)])
    assert info.value.code != 0
    assert not out.exists()


def test_main_refuses_output_outside_datasets_inside_the_repo(gt, tmp_path) -> None:
    templates, values = _write_inputs(tmp_path)
    out = ROOT / "docs" / "x.json"
    try:
        with pytest.raises(SystemExit) as info:
            gt.main([str(templates), str(values), str(out)])
        assert info.value.code != 0
        assert not out.exists()
    finally:
        out.unlink(missing_ok=True)


def test_fill_rejects_a_finished_mark_in_the_template(gt) -> None:
    with pytest.raises(ValueError):
        gt.fill("Frau ⟦name|Lena Hofbauer⟧ ruft an.", VALUES, random.Random(0))


def test_fill_never_inserts_an_excluded_last_name(gt) -> None:
    for seed in range(30):
        filled = gt.fill("⟦name#1.last⟧", VALUES, random.Random(seed), frozenset({"Hofbauer"}))
        assert _marks(filled) == [("name", "Brandl")]


def test_fill_never_inserts_an_excluded_initial_name(gt) -> None:
    for seed in range(30):
        filled = gt.fill("⟦name#1.initial⟧", VALUES, random.Random(seed), frozenset({"L. Brandl"}))
        assert _marks(filled)[0][1] != "L. Brandl"


def test_generate_rejects_text_before_the_first_header(gt, tmp_path) -> None:
    (tmp_path / "a.txt").write_text("Vorspann\n### d1\nHallo.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gt.generate(tmp_path, VALUES, 1, 0)


def test_generate_rejects_the_same_document_id_in_two_files(gt, tmp_path) -> None:
    (tmp_path / "a.txt").write_text("### d1\nHallo.\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("### d1\nTschüss.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gt.generate(tmp_path, VALUES, 1, 0)
