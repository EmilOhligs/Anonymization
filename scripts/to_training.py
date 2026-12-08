"""Convert a test set JSON into JSONL training data for gliner2.

Usage: python scripts/to_training.py IN_JSON OUT_JSONL
Each case becomes {"input": text, "output": {"entities": {label: [{"text", "start", "end"}]}}}
with every label of the GLiNER marking (empty lists included). Refuses inputs from tests/testsuite,
because the held-out test set must never be trained on.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

from placeholder_bridge.marking.gliner import LABELS

KIND_TO_LABEL = {"name": "person name", "street": "street_address", "org": "organization"}
POSTAL_CITY = re.compile(r"((?:[A-Z]{1,2}-)?\d{4,5})\s+(\S.*)", re.DOTALL)

_spec = importlib.util.spec_from_file_location(
    "training_guard", Path(__file__).parent / "training_guard.py"
)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def case_to_example(case: dict) -> dict:
    """Return the training example for one case; errors name the case id, never the text."""
    text = case["text"]
    entities: dict[str, list[dict]] = {label: [] for label in LABELS}
    for item in case["expected"]:
        start, end = item["start"], item["end"]
        if not (type(start) is int and type(end) is int and 0 <= start < end <= len(text)):
            raise ValueError(f"{case['id']}: invalid position")
        if text[start:end] != item["value"]:
            raise ValueError(f"{case['id']}: position does not match the text")
        if item["kind"] == "postal_city":
            match = POSTAL_CITY.fullmatch(item["value"])
            if not match:
                raise ValueError(f"{case['id']}: postal_city cannot be split")
            code, city = match.group(1), match.group(2)
            city_start = end - len(city)
            entities["postal_code"].append({"text": code, "start": start, "end": start + len(code)})
            entities["city"].append({"text": city, "start": city_start, "end": end})
        elif item["kind"] in KIND_TO_LABEL:
            entities[KIND_TO_LABEL[item["kind"]]].append(
                {"text": item["value"], "start": start, "end": end}
            )
    for found in entities.values():
        found.sort(key=lambda e: e["start"])
    return {"input": text, "output": {"entities": entities}}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    source, out = Path(args[0]), Path(args[1])
    guard.refuse_below(source, guard.ROOT / "tests" / "testsuite")
    guard.refuse_output(out)
    cases = json.loads(source.read_text(encoding="utf-8"))["cases"]
    guard.refuse_test_texts(cases)
    lines = [json.dumps(case_to_example(c), ensure_ascii=False) for c in cases]
    out.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
