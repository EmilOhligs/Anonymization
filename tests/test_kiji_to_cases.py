import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "kiji_to_cases.py"

TEXT = "Herr Lukas Brandl wohnt in der Neubaugasse 12, 1070 Wien, arbeitet bei Steiner Bau GmbH."


def load_script():
    spec = importlib.util.spec_from_file_location("kiji_to_cases", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def kc():
    return load_script()


def entry(text: str, value: str, label: str, nth: int = 0) -> dict:
    start = -1
    for _ in range(nth + 1):
        start = text.index(value, start + 1)
    return {"value": value, "label": label, "start": start, "end": start + len(value)}


def record(text: str, *entries: dict) -> dict:
    return {"text": text, "privacy_mask": list(entries), "language": "German", "country": "Austria"}


def values(case: dict) -> list[tuple[str, str]]:
    return [(e["kind"], e["value"]) for e in case["expected"]]


def test_record_to_case_merges_adjacent_firstname_and_surname_into_one_name(kc) -> None:
    case = kc.record_to_case(
        record(TEXT, entry(TEXT, "Lukas", "FIRSTNAME"), entry(TEXT, "Brandl", "SURNAME")), 7
    )
    assert case["id"] == "kiji_7"
    assert case["text"] == TEXT
    assert values(case) == [("name", "Lukas Brandl")]


def test_record_to_case_keeps_lone_firstname_as_name(kc) -> None:
    case = kc.record_to_case(record(TEXT, entry(TEXT, "Lukas", "FIRSTNAME")), 0)
    assert values(case) == [("name", "Lukas")]


def test_record_to_case_keeps_lone_surname_as_name(kc) -> None:
    case = kc.record_to_case(record(TEXT, entry(TEXT, "Brandl", "SURNAME")), 0)
    assert values(case) == [("name", "Brandl")]


def test_record_to_case_does_not_merge_firstname_and_surname_separated_by_text(kc) -> None:
    text = "Lukas und Brandl kommen."
    case = kc.record_to_case(
        record(text, entry(text, "Lukas", "FIRSTNAME"), entry(text, "Brandl", "SURNAME")), 0
    )
    assert values(case) == [("name", "Lukas"), ("name", "Brandl")]


def test_record_to_case_merges_street_and_building_number_into_one_street(kc) -> None:
    case = kc.record_to_case(
        record(TEXT, entry(TEXT, "Neubaugasse", "STREET"), entry(TEXT, "12", "BUILDINGNUM")), 0
    )
    assert values(case) == [("street", "Neubaugasse 12")]


def test_record_to_case_keeps_lone_street(kc) -> None:
    case = kc.record_to_case(record(TEXT, entry(TEXT, "Neubaugasse", "STREET")), 0)
    assert values(case) == [("street", "Neubaugasse")]


def test_record_to_case_drops_lone_building_number(kc) -> None:
    case = kc.record_to_case(record(TEXT, entry(TEXT, "12", "BUILDINGNUM")), 0)
    assert case["expected"] == []


def test_record_to_case_merges_zip_and_city_into_postal_city(kc) -> None:
    case = kc.record_to_case(
        record(TEXT, entry(TEXT, "1070", "ZIP"), entry(TEXT, "Wien", "CITY")), 0
    )
    assert values(case) == [("postal_city", "1070 Wien")]


def test_record_to_case_maps_company_name_to_org(kc) -> None:
    case = kc.record_to_case(record(TEXT, entry(TEXT, "Steiner Bau GmbH", "COMPANYNAME")), 0)
    assert values(case) == [("org", "Steiner Bau GmbH")]


@pytest.mark.parametrize(
    ("label", "value", "kind"),
    [
        ("EMAIL", "lukas.brandl@example.org", "email"),
        ("PHONENUMBER", "+43 660 1234567", "phone"),
        ("IBAN", "AT61 1904 3002 3457 3201", "iban"),
    ],
)
def test_record_to_case_maps_simple_labels_to_kinds(kc, label, value, kind) -> None:
    text = f"Kontakt: {value} bitte."
    case = kc.record_to_case(record(text, entry(text, value, label)), 0)
    assert values(case) == [(kind, value)]


def test_record_to_case_ignores_other_labels(kc) -> None:
    text = "Geboren am 01.02.1980 in Tirol."
    case = kc.record_to_case(
        record(
            text,
            entry(text, "01.02.1980", "DATEOFBIRTH"),
            entry(text, "Tirol", "STATE"),
        ),
        0,
    )
    assert case["expected"] == []


def test_record_to_case_sorts_expected_by_start_and_positions_match_values(kc) -> None:
    case = kc.record_to_case(
        record(
            TEXT,
            entry(TEXT, "Steiner Bau GmbH", "COMPANYNAME"),
            entry(TEXT, "1070", "ZIP"),
            entry(TEXT, "Wien", "CITY"),
            entry(TEXT, "Neubaugasse", "STREET"),
            entry(TEXT, "12", "BUILDINGNUM"),
            entry(TEXT, "Lukas", "FIRSTNAME"),
            entry(TEXT, "Brandl", "SURNAME"),
        ),
        0,
    )
    assert [e["kind"] for e in case["expected"]] == ["name", "street", "postal_city", "org"]
    starts = [e["start"] for e in case["expected"]]
    assert starts == sorted(starts)
    assert all(case["text"][e["start"] : e["end"]] == e["value"] for e in case["expected"])


def test_record_to_case_returns_none_when_text_does_not_match_value(kc) -> None:
    wrong = {"value": "Lukas", "label": "FIRSTNAME", "start": 0, "end": 5}
    assert kc.record_to_case(record(TEXT, wrong), 0) is None


def test_record_to_case_returns_none_when_start_is_missing(kc) -> None:
    broken = {"value": "Lukas", "label": "FIRSTNAME", "end": 10}
    assert kc.record_to_case(record(TEXT, broken), 0) is None


def test_count_kinds_counts_entries_per_kind(kc) -> None:
    cases = [
        {"expected": [{"kind": "name"}, {"kind": "org"}]},
        {"expected": [{"kind": "name"}]},
        {"expected": []},
    ]
    assert kc.count_kinds(cases) == {"name": 2, "org": 1}


def test_main_refuses_output_below_tests_directory(kc) -> None:
    out = ROOT / "tests" / "testsuite" / "kiji_cases.json"
    with pytest.raises(SystemExit) as exc:
        kc.main(["data.parquet", str(out)])
    assert exc.value.code != 0
    assert not out.exists()


def test_main_refuses_output_outside_datasets_inside_the_repo(kc) -> None:
    out = ROOT / "docs" / "k.json"
    with pytest.raises(SystemExit) as exc:
        kc.main(["data.parquet", str(out)])
    assert exc.value.code != 0
    assert not out.exists()


def test_record_to_case_returns_none_for_bool_positions(kc) -> None:
    entry_ = {"value": TEXT[1:5], "label": "FIRSTNAME", "start": True, "end": 5}
    assert kc.record_to_case(record(TEXT, entry_), 0) is None


@pytest.mark.parametrize(
    "start, end",
    [(3, 3), (-4, len(TEXT)), (len(TEXT) - 3, len(TEXT) + 2)],
    ids=["empty", "negative-start", "end-beyond-text"],
)
def test_record_to_case_returns_none_for_positions_out_of_range(kc, start, end) -> None:
    entry_ = {"value": TEXT[start:end], "label": "FIRSTNAME", "start": start, "end": end}
    assert kc.record_to_case(record(TEXT, entry_), 0) is None


def test_record_to_case_merges_several_firstnames_with_the_surname(kc) -> None:
    text = "Frau Anna Maria Huber ruft an."
    case = kc.record_to_case(
        record(
            text,
            entry(text, "Anna", "FIRSTNAME"),
            entry(text, "Maria", "FIRSTNAME"),
            entry(text, "Huber", "SURNAME"),
        ),
        0,
    )
    assert values(case) == [("name", "Anna Maria Huber")]


def test_record_to_case_merges_hyphenated_surnames(kc) -> None:
    text = "Frau Huber-Meier ruft an."
    case = kc.record_to_case(
        record(text, entry(text, "Huber", "SURNAME"), entry(text, "Meier", "SURNAME")), 0
    )
    assert values(case) == [("name", "Huber-Meier")]


def test_record_to_case_merges_hyphenated_firstnames(kc) -> None:
    text = "Frau Anna-Maria Huber ruft an."
    case = kc.record_to_case(
        record(
            text,
            entry(text, "Anna", "FIRSTNAME"),
            entry(text, "Maria", "FIRSTNAME"),
            entry(text, "Huber", "SURNAME"),
        ),
        0,
    )
    assert values(case) == [("name", "Anna-Maria Huber")]


def test_record_to_case_returns_none_when_zip_and_city_do_not_form_a_postal_city(kc) -> None:
    text = "Wohnort Abc Wien, sonst nichts."
    case = kc.record_to_case(
        record(text, entry(text, "Abc", "ZIP"), entry(text, "Wien", "CITY")), 0
    )
    assert case is None


def test_check_parquet_accepts_a_small_complete_file(kc) -> None:
    columns = {"text", "privacy_mask", "language", "extra"}
    assert kc.check_parquet(300_000, 400 * 1024 * 1024, columns) is None


def test_check_parquet_rejects_too_many_rows(kc) -> None:
    with pytest.raises(ValueError):
        kc.check_parquet(300_001, 1000, {"text", "privacy_mask", "language"})


def test_check_parquet_rejects_too_many_uncompressed_bytes(kc) -> None:
    with pytest.raises(ValueError):
        kc.check_parquet(10, 600 * 1024 * 1024, {"text", "privacy_mask", "language"})


def test_check_parquet_rejects_missing_columns(kc) -> None:
    with pytest.raises(ValueError):
        kc.check_parquet(10, 1000, {"text", "privacy_mask"})


def test_record_to_case_does_not_merge_surnames_across_line_breaks(kc) -> None:
    text = "Teilnehmer:\nHuber\nBrandl\n"
    case = kc.record_to_case(
        record(text, entry(text, "Huber", "SURNAME"), entry(text, "Brandl", "SURNAME")), 0
    )
    assert values(case) == [("name", "Huber"), ("name", "Brandl")]


def test_record_to_case_does_not_merge_firstname_and_surname_across_a_line_break(kc) -> None:
    text = "Lukas\nBrandl"
    case = kc.record_to_case(
        record(text, entry(text, "Lukas", "FIRSTNAME"), entry(text, "Brandl", "SURNAME")), 0
    )
    assert values(case) == [("name", "Lukas"), ("name", "Brandl")]


def test_record_to_case_does_not_attach_a_building_number_across_a_line_break(kc) -> None:
    text = "Neubaugasse\n12"
    case = kc.record_to_case(
        record(text, entry(text, "Neubaugasse", "STREET"), entry(text, "12", "BUILDINGNUM")), 0
    )
    assert values(case) == [("street", "Neubaugasse")]


def test_record_to_case_returns_none_when_zip_and_city_are_split_by_a_line_break(kc) -> None:
    text = "1070\nWien"
    case = kc.record_to_case(
        record(text, entry(text, "1070", "ZIP"), entry(text, "Wien", "CITY")), 0
    )
    assert case is None


def test_record_to_case_returns_none_for_a_zip_without_a_following_city(kc) -> None:
    assert kc.record_to_case(record(TEXT, entry(TEXT, "1070", "ZIP")), 0) is None


def test_record_to_case_returns_none_for_a_city_without_a_preceding_zip(kc) -> None:
    assert kc.record_to_case(record(TEXT, entry(TEXT, "Wien", "CITY")), 0) is None


def test_record_to_case_returns_none_for_overlapping_entries(kc) -> None:
    text = "Lukas Brandl kommt."
    first = {"value": text[0:10], "label": "FIRSTNAME", "start": 0, "end": 10}
    second = {"value": text[5:8], "label": "SURNAME", "start": 5, "end": 8}
    assert kc.record_to_case(record(text, first, second), 0) is None


@pytest.mark.parametrize("version", ["14.0.1", "18.1.0"])
def test_check_pyarrow_version_allows_fixed_versions(kc, version) -> None:
    assert kc.check_pyarrow_version(version) is None


def test_check_pyarrow_version_exits_for_a_vulnerable_version(kc) -> None:
    with pytest.raises(SystemExit):
        kc.check_pyarrow_version("14.0.0")
