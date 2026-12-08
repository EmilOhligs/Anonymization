import json
from pathlib import Path

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
TESTSET = TESTS / "testsuite" / "pii_testset.json"
DOCUMENT_TYPES = {"kundenschreiben", "rechnung", "email", "bescheid"}


def fixture_files() -> list[Path]:
    return sorted(FIXTURES.glob("*.txt"))


def fixture_cases() -> dict[str, dict]:
    cases = json.loads(TESTSET.read_text(encoding="utf-8"))["cases"]
    return {case["fixture"]: case for case in cases if "fixture" in case}


def test_fixtures_contain_ten_documents() -> None:
    assert len(fixture_files()) == 10


def test_fixtures_cover_every_document_type() -> None:
    types = {path.stem.rsplit("_", 1)[0] for path in fixture_files()}

    assert types == DOCUMENT_TYPES


def test_every_fixture_has_exactly_one_testset_case() -> None:
    cases = json.loads(TESTSET.read_text(encoding="utf-8"))["cases"]
    referenced = [case["fixture"] for case in cases if "fixture" in case]

    assert sorted(referenced) == [path.name for path in fixture_files()]


def test_fixture_case_text_equals_file_content() -> None:
    cases = fixture_cases()

    for path in fixture_files():
        assert cases[path.name]["text"] == path.read_text(encoding="utf-8"), path.name


def test_every_fixture_has_known_findings() -> None:
    cases = fixture_cases()

    for path in fixture_files():
        assert cases[path.name]["expected"], path.name
