import importlib.util
import json
import os
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "training_guard.py"
SHORT_TEST_TEXT = "Gruß, M. Mustermann"  # invented text from pii_testset.json


@pytest.fixture
def tg():
    spec = importlib.util.spec_from_file_location("training_guard", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "relative", ["Tests/x.json", "TESTS/x.json", "scripts/x.json", "docs/x.json"]
)
def test_refuse_output_rejects_paths_in_the_repo_outside_datasets(tg, relative) -> None:
    with pytest.raises(SystemExit) as info:
        tg.refuse_output(ROOT / relative)
    assert info.value.code != 0


@pytest.mark.parametrize("relative", ["datasets/x.json", "Datasets/x.json"])
def test_refuse_output_allows_paths_below_datasets(tg, relative) -> None:
    assert tg.refuse_output(ROOT / relative) is None


def test_refuse_output_allows_paths_outside_the_repo(tg, tmp_path) -> None:
    assert tg.refuse_output(tmp_path / "x.json") is None


@pytest.mark.parametrize("name", ["a/x.json", "A/X.json"])
def test_refuse_below_rejects_paths_below_the_folder_ignoring_case(tg, tmp_path, name) -> None:
    (tmp_path / "a").mkdir()
    with pytest.raises(SystemExit) as info:
        tg.refuse_below(tmp_path / name, tmp_path / "a")
    assert info.value.code != 0


def test_refuse_below_allows_paths_beside_the_folder(tg, tmp_path) -> None:
    assert tg.refuse_below(tmp_path / "b" / "x.json", tmp_path / "a") is None


def test_test_set_texts_collects_texts_of_the_test_sets(tg) -> None:
    texts = tg.test_set_texts()
    assert len(texts) > 0
    assert SHORT_TEST_TEXT in texts


def test_refuse_test_texts_rejects_a_case_with_a_test_set_text(tg) -> None:
    with pytest.raises(SystemExit) as info:
        tg.refuse_test_texts([{"text": "Erfunden."}, {"text": SHORT_TEST_TEXT}])
    assert info.value.code != 0


def test_refuse_test_texts_message_names_only_the_count(tg) -> None:
    with pytest.raises(SystemExit) as info:
        tg.refuse_test_texts([{"text": SHORT_TEST_TEXT}])
    assert "Mustermann" not in str(info.value.code)
    assert "1" in str(info.value.code)


def test_refuse_test_texts_allows_unknown_texts(tg) -> None:
    assert tg.refuse_test_texts([{"text": "Ein ganz neuer erfundener Satz."}]) is None


TESTSET = ROOT / "tests" / "testsuite" / "pii_testset.json"
OWN_LONG_TEXT = (
    "Die Gemeindeverwaltung bittet alle Bewohner, die Mülltonnen künftig am Vorabend der Abholung "
    "bereitzustellen und den Innenhof frei zu halten. Bei Rückfragen steht das Büro montags "
    "bis freitags zur Verfügung, dringende Schäden werden unverzüglich vom Notdienst behoben."
)


def long_test_text() -> str:
    """Return the longest text of the test set (at least 30 words); never shown on failure."""
    texts = [c["text"] for c in json.loads(TESTSET.read_text(encoding="utf-8"))["cases"]]
    longest = max(texts, key=lambda t: len(t.split()))
    assert len(longest.split()) >= 30
    return longest


@pytest.mark.parametrize(
    "variant",
    [
        lambda t: t + "\n",
        lambda t: " " + t,
        lambda t: t.replace(" ", "  ", 1),
        lambda t: t.replace(" ", " ", 1),
        lambda t: t.upper(),
    ],
    ids=["trailing-newline", "leading-space", "double-space", "no-break-space", "upper-case"],
)
def test_refuse_test_texts_rejects_normalized_copies(tg, variant) -> None:
    with pytest.raises(SystemExit):
        tg.refuse_test_texts([{"text": variant(SHORT_TEST_TEXT)}])


def test_refuse_test_texts_rejects_a_near_copy_with_two_words_replaced(tg) -> None:
    words = long_test_text().split()
    words[5], words[20] = "Zebra", "Quark"
    with pytest.raises(SystemExit):
        tg.refuse_test_texts([{"text": " ".join(words)}])


def test_refuse_test_texts_allows_an_own_text_of_similar_length(tg) -> None:
    assert len(OWN_LONG_TEXT.split()) >= 30
    assert tg.refuse_test_texts([{"text": OWN_LONG_TEXT}]) is None


def test_refuse_test_texts_compares_texts_under_five_words_only_exactly(tg) -> None:
    prefix = " ".join(long_test_text().split()[:4])
    assert tg.refuse_test_texts([{"text": prefix}]) is None


def test_refuse_output_rejects_the_documents_folder_in_the_home(tg) -> None:
    with pytest.raises(SystemExit):
        tg.refuse_output(Path.home() / "Documents" / "x.json")


def test_refuse_output_rejects_a_folder_outside_the_temp_dir(tg, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    with pytest.raises(SystemExit):
        tg.refuse_output(tmp_path / "other" / "x.json")


def test_refuse_output_allows_a_path_below_the_temp_dir(tg, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    assert tg.refuse_output(tmp_path / "x.json") is None


def test_refuse_output_rejects_an_existing_file_with_a_hard_link(tg, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    os.link(tmp_path / "a.json", tmp_path / "b.json")
    with pytest.raises(SystemExit):
        tg.refuse_output(tmp_path / "b.json")


def test_refuse_output_allows_an_existing_file_without_a_hard_link(
    tg, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    assert tg.refuse_output(tmp_path / "a.json") is None
