import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "build_testset.py"


def load_script():
    spec = importlib.util.spec_from_file_location("build_testset", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bt():
    return load_script()


def test_parse_marked_returns_plain_text_and_positions(bt) -> None:
    plain, expected = bt.parse_marked("Hallo ⟦name|Lena Hofbauer⟧ aus ⟦postal_city|1010 Wien⟧.")
    assert plain == "Hallo Lena Hofbauer aus 1010 Wien."
    assert expected == [
        {"kind": "name", "start": 6, "end": 19, "value": "Lena Hofbauer"},
        {"kind": "postal_city", "start": 24, "end": 33, "value": "1010 Wien"},
    ]


def test_parse_marked_positions_match_values(bt) -> None:
    plain, expected = bt.parse_marked("⟦org|Bäckerei Steiner GmbH⟧ und ⟦email|lena@example.org⟧")
    assert len(expected) == 2
    assert all(plain[e["start"] : e["end"]] == e["value"] for e in expected)


def test_parse_marked_without_marks_returns_empty_list(bt) -> None:
    assert bt.parse_marked("Nur Text.") == ("Nur Text.", [])


@pytest.mark.parametrize(
    "bad",
    [
        "⟦foo|x⟧",
        "⟦name|Lena",
        "Lena⟧",
        "⟦name|⟦org|x⟧⟧",
        "⟦name Lena⟧",
        "⟦name|⟧",
    ],
    ids=["unknown_kind", "open_only", "close_only", "nested", "no_pipe", "empty_value"],
)
def test_parse_marked_rejects_malformed_marks(bt, bad) -> None:
    with pytest.raises(ValueError):
        bt.parse_marked(bad)


def test_parse_source_returns_cases_in_file_order(bt) -> None:
    src = "### b_2\nEins ⟦name|Lena Hofbauer⟧\n\n### a_1\nZwei\n"
    cases = bt.parse_source(src)
    assert [c["id"] for c in cases] == ["b_2", "a_1"]
    assert cases[0]["text"] == "Eins Lena Hofbauer"
    assert cases[0]["expected"][0]["kind"] == "name"
    assert cases[1] == {"id": "a_1", "text": "Zwei", "expected": []}


def test_parse_source_strips_blank_edges_and_keeps_inner_newlines(bt) -> None:
    cases = bt.parse_source("\n\n### x\n\n\nZeile eins\n\nZeile drei\n\n\n### y\nz\n")
    assert cases[0]["text"] == "Zeile eins\n\nZeile drei"


@pytest.mark.parametrize(
    "src",
    [
        "Vorspann\n### a\nText",
        "### a\nText\n### a\nNoch",
        "### A-1\nText",
        "### a\n\n\n### b\nText",
    ],
    ids=["text_before_header", "duplicate_id", "invalid_id", "empty_document"],
)
def test_parse_source_rejects_invalid_sources(bt, src) -> None:
    with pytest.raises(ValueError):
        bt.parse_source(src)


def test_parse_source_error_names_the_document_id(bt) -> None:
    with pytest.raises(ValueError, match="doc_7"):
        bt.parse_source("### doc_7\n⟦foo|x⟧")


def test_build_collects_txt_files_alphabetically_with_description(bt, tmp_path) -> None:
    (tmp_path / "description.txt").write_text("  Beschreibung  \n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("### b1\nZwei\n", encoding="utf-8")
    (tmp_path / "a.txt").write_text(
        "### a1\nBäckerei ⟦org|Bäckerei Steiner GmbH⟧\n", encoding="utf-8"
    )
    (tmp_path / "notes.md").write_text("### ignored\nx\n", encoding="utf-8")
    result = bt.build(tmp_path)
    assert result["description"] == "Beschreibung"
    assert [c["id"] for c in result["cases"]] == ["a1", "b1"]


def test_build_rejects_duplicate_id_across_files(bt, tmp_path) -> None:
    (tmp_path / "description.txt").write_text("d", encoding="utf-8")
    (tmp_path / "a.txt").write_text("### same\nEins\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("### same\nZwei\n", encoding="utf-8")
    with pytest.raises(ValueError):
        bt.build(tmp_path)


def test_main_writes_built_json_and_returns_zero(bt, tmp_path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "description.txt").write_text("d", encoding="utf-8")
    (src / "a.txt").write_text("### a1\nHallo ⟦name|Lena Hofbauer⟧\n", encoding="utf-8")
    out = tmp_path / "out.json"
    assert bt.main([str(src), str(out)]) == 0
    expected = json.dumps(bt.build(src), ensure_ascii=False, indent=2) + "\n"
    assert out.read_text(encoding="utf-8") == expected
