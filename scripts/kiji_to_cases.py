"""Convert a kiji PII parquet file into a test set JSON in our case format.

Usage: python scripts/kiji_to_cases.py PARQUET OUT_JSON [--language German]
One-off tool; pyarrow is no project dependency: install a pinned version >= 14.0.1
(CVE-2023-47248) in a separate environment outside the project (see 0014).
OUT_JSON must lie below datasets/ or below the temp directory ($TMPDIR).
Only counts are printed, never texts.
"""

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SINGLE = {
    "FIRSTNAME": "name",
    "SURNAME": "name",
    "STREET": "street",
    "COMPANYNAME": "org",
    "EMAIL": "email",
    "PHONENUMBER": "phone",
    "IBAN": "iban",
}
# label -> labels that may follow it directly and be merged into the same entry
NEXT = {
    "FIRSTNAME": {"FIRSTNAME", "SURNAME"},
    "SURNAME": {"SURNAME"},
    "STREET": {"BUILDINGNUM"},
    "ZIP": {"CITY"},
}
# kind of a merged entry, by its first label
MERGED = {"FIRSTNAME": "name", "SURNAME": "name", "STREET": "street", "ZIP": "postal_city"}
GAP = re.compile(r"[ \t]*-?[ \t]*")
POSTAL_CITY = re.compile(r"(?:[A-Z]{1,2}-)?\d{4,5}\s+\S.*")
REQUIRED_COLUMNS = {"text", "privacy_mask", "language"}
MAX_ROWS = 300_000
MAX_BYTES = 500 * 1024**2

_spec = importlib.util.spec_from_file_location("training_guard", HERE / "training_guard.py")
training_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(training_guard)


def record_to_case(record: dict, idx: int) -> dict | None:
    """Return a case for the record, or None if a position does not match its value."""
    text = record["text"]
    if not isinstance(text, str):
        return None
    items = []
    for item in record["privacy_mask"]:
        start, end, value = item.get("start"), item.get("end"), item.get("value")
        if type(start) is not int or type(end) is not int or not isinstance(value, str):
            return None
        if not 0 <= start < end <= len(text) or text[start:end] != value:
            return None
        items.append((start, end, item["label"]))
    items.sort()
    if any(b[0] < a[1] for a, b in zip(items, items[1:], strict=False)):
        return None
    expected: list[dict] = []
    i = 0
    while i < len(items):
        start, end, label = items[i]
        kind = SINGLE.get(label)
        cur = label
        while i + 1 < len(items):
            nstart, nend, nlabel = items[i + 1]
            if nlabel not in NEXT.get(cur, ()) or not GAP.fullmatch(text[end:nstart]):
                break
            end, cur, kind = nend, nlabel, MERGED[label]
            i += 1
        i += 1
        if label in ("ZIP", "CITY") and kind != "postal_city":
            return None  # a lone zip or city would be a false negative for the city
        if kind == "postal_city" and not POSTAL_CITY.fullmatch(text[start:end]):
            return None
        if kind:
            expected.append({"kind": kind, "start": start, "end": end, "value": text[start:end]})
    return {"id": f"kiji_{idx}", "text": text, "expected": expected}


def check_pyarrow_version(version: str) -> None:
    """Exit if pyarrow is older than 14.0.1 (CVE-2023-47248)."""
    if tuple(int(n) for n in re.findall(r"\d+", version)[:3]) < (14, 0, 1):
        raise SystemExit(f"pyarrow {version} is too old, need >= 14.0.1")


def check_parquet(num_rows: int, total_bytes: int, columns: set[str]) -> None:
    """Raise ValueError if the file is too large or lacks required columns."""
    if num_rows > MAX_ROWS:
        raise ValueError(f"too many rows: {num_rows}")
    if total_bytes > MAX_BYTES:
        raise ValueError(f"too many uncompressed bytes: {total_bytes}")
    if not REQUIRED_COLUMNS <= columns:
        raise ValueError(f"missing columns: {sorted(REQUIRED_COLUMNS - columns)}")


def count_kinds(cases: list[dict]) -> dict[str, int]:
    """Count expected entries per kind."""
    return dict(Counter(e["kind"] for case in cases for e in case["expected"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert kiji parquet to test set cases.")
    parser.add_argument("parquet")
    parser.add_argument("out_json")
    parser.add_argument("--language", default="German")
    args = parser.parse_args(argv)
    out = Path(args.out_json).resolve()
    training_guard.refuse_output(out)
    import pyarrow
    import pyarrow.parquet as pq

    check_pyarrow_version(pyarrow.__version__)

    pf = pq.ParquetFile(args.parquet)
    meta = pf.metadata
    check_parquet(
        meta.num_rows,
        sum(meta.row_group(i).total_byte_size for i in range(meta.num_row_groups)),
        set(pf.schema_arrow.names),
    )
    chosen = pq.read_table(
        args.parquet,
        columns=["text", "privacy_mask", "language"],
        filters=[("language", "==", args.language)],
    ).to_pylist()
    converted = [record_to_case(r, i) for i, r in enumerate(chosen)]
    cases = [c for c in converted if c is not None]
    description = f"kiji records, language {args.language}, converted to our case format"
    out.write_text(
        json.dumps({"description": description, "cases": cases}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    print(f"read: {meta.num_rows}")
    print(f"language {args.language}: {len(chosen)}")
    print(f"skipped: {len(chosen) - len(cases)}")
    print(f"kinds: {count_kinds(cases)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
