"""Generate training data by filling slots in templates with invented values.

Usage: python scripts/generate_training.py TEMPLATE_DIR VALUES_JSON OUT_JSON
       [--variants N (default 5)] [--seed S (default 0)]
Purpose (decision 0010, plan step 2): a language model writes templates with slots such as
``⟦name#1⟧``, ``⟦name#1.last⟧``, ``⟦street#2⟧``; this script fills them with invented values
and so knows every position exactly. Same kind and number is the same entity in a document.
Kinds: name (parts full, first, last, initial), street, postal_city, org.
Values from the test sets (names, streets, organisations) are never used.
TEMPLATE_DIR must not be below ``tests/``; OUT_JSON only below ``datasets/`` or the temp directory.
"""

import argparse
import importlib.util
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
SLOT = re.compile(r"⟦([^⟧]*)⟧")  # a finished mark ⟦kind|value⟧ fails SLOT_BODY
SLOT_BODY = re.compile(r"(\w+)#(\d+)(?:\.(\w+))?")
PARTS = {"name": {"full", "first", "last", "initial"}}
MAX_TRIES = 100


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_testset = _load("build_testset")
guard = _load("training_guard")


def _draw(kind: str, values: dict, rng: random.Random) -> dict[str, str]:
    """Draw one entity as a mapping part -> text."""
    if kind == "name":
        first, last = rng.choice(values["first_names"]), rng.choice(values["last_names"])
        full = f"{first} {last}"
        return {"full": full, "first": first, "last": last, "initial": f"{first[0]}. {last}"}
    if kind == "street":
        return {"full": f"{rng.choice(values['streets'])} {rng.randint(1, 199)}"}
    if kind == "postal_city":
        return {"full": rng.choice(values["postal_cities"])}
    city = rng.choice(values["postal_cities"]).split(" ", 1)[1]
    pattern = rng.choice(values["org_patterns"])
    last = rng.choice(values["last_names"])
    return {"full": pattern.replace("{last}", last).replace("{city}", city)}


def fill(
    template: str, values: dict, rng: random.Random, exclude: frozenset[str] = frozenset()
) -> str:
    """Replace slots by marks ``⟦kind|value⟧``."""
    entities: dict[tuple[str, str], dict[str, str]] = {}

    def replace(match: re.Match) -> str:
        body = SLOT_BODY.fullmatch(match.group(1))
        if not body or body[1] not in ("name", "street", "postal_city", "org"):
            raise ValueError("unknown slot kind or missing number")
        kind, number, part = body[1], body[2], body[3] or "full"
        if part not in PARTS.get(kind, {"full"}):
            raise ValueError(f"unknown part for {kind}")
        if (kind, number) not in entities:
            taken = {e["full"] for (k, _), e in entities.items() if k == kind}
            for _ in range(MAX_TRIES):
                entity = _draw(kind, values, rng)
                if entity["full"] not in taken and exclude.isdisjoint(entity.values()):
                    break
            else:
                raise ValueError(f"no usable value for {kind}")
            entities[(kind, number)] = entity
        return f"⟦{kind}|{entities[(kind, number)][part]}⟧"

    return SLOT.sub(replace, template)


def generate(
    folder: Path, values: dict, variants: int, seed: int, exclude: frozenset[str] = frozenset()
) -> dict:
    """Fill every template document ``variants`` times."""
    rng = random.Random(seed)
    cases: list[dict] = []
    seen: set[str] = set()
    for path in sorted(folder.glob("*.txt")):
        parts = re.split(r"^### (.*)$", path.read_text(encoding="utf-8"), flags=re.M)
        if parts[0].strip():
            raise ValueError(f"{path.name}: text before the first header")
        for doc_id, body in zip(parts[1::2], parts[2::2], strict=True):
            if doc_id.strip() in seen:
                raise ValueError(f"duplicate document id {doc_id.strip()}")
            seen.add(doc_id.strip())
            for k in range(variants):
                filled = fill(body, values, rng, exclude)
                source = f"### {doc_id.strip()}_v{k}\n{filled}"
                cases.extend(build_testset.parse_source(source))
    return {"description": "Generated training data, not a test set.", "cases": cases}


def test_set_values(paths: list[Path]) -> set[str]:
    """Collect name, street and org values (places are not identifying)."""
    found: set[str] = set()
    for path in paths:
        for case in json.loads(Path(path).read_text(encoding="utf-8"))["cases"]:
            found.update(e["value"] for e in case["expected"] if e["kind"] in KEPT_OUT)
    return found


KEPT_OUT = {"name", "street", "org"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("templates", type=Path)
    parser.add_argument("values", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--variants", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    guard.refuse_below(args.templates, ROOT / "tests")
    guard.refuse_output(args.out)
    exclude = frozenset(test_set_values(sorted((ROOT / "tests" / "testsuite").glob("*.json"))))
    values = json.loads(args.values.read_text(encoding="utf-8"))
    result = generate(args.templates, values, args.variants, args.seed, exclude)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(result['cases'])} cases, {len(exclude)} excluded values")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
