"""Build a test set JSON from annotated source texts.

Usage: python scripts/build_testset.py SRC_DIR OUT_JSON
SRC_DIR holds description.txt and *.txt files with documents introduced by ``### <id>``.
Marks look like ``⟦kind|value⟧`` and are replaced by the plain value plus its position.
(standard library only, the package is not needed)
"""

import json
import re
import sys
from pathlib import Path

KINDS = {"name", "street", "postal_city", "org", "email", "phone", "date", "iban"}
ID_PATTERN = re.compile(r"[a-z0-9_]+")
HEADER = re.compile(r"^### (.*)$")


def parse_marked(text: str) -> tuple[str, list[dict]]:
    """Return the plain text and the marked spans (sorted by start)."""
    plain: list[str] = []
    expected: list[dict] = []
    length = 0
    pos = 0
    while True:
        open_at = text.find("⟦", pos)
        close_at = text.find("⟧", pos)
        if open_at == -1 and close_at == -1:
            plain.append(text[pos:])
            break
        if open_at == -1 or (close_at != -1 and close_at < open_at):
            raise ValueError("closing mark without opening mark")
        if close_at == -1 or text.find("⟦", open_at + 1, close_at) != -1:
            raise ValueError("opening mark without closing mark or nested mark")
        kind, sep, value = text[open_at + 1 : close_at].partition("|")
        if not sep or kind not in KINDS or not value:
            raise ValueError("mark needs a known kind, '|' and a non-empty value")
        plain.append(text[pos:open_at])
        length += open_at - pos
        expected.append({"kind": kind, "start": length, "end": length + len(value), "value": value})
        plain.append(value)
        length += len(value)
        pos = close_at + 1
    return "".join(plain), expected


def parse_source(source: str) -> list[dict]:
    """Split a source into cases with id, plain text and expected spans."""
    blocks: list[tuple[str, list[str]]] = []
    for line in source.splitlines():
        match = HEADER.match(line)
        if match:
            blocks.append((match.group(1).strip(), []))
        elif blocks:
            blocks[-1][1].append(line)
        elif line.strip():
            raise ValueError("text before the first header")
    cases: list[dict] = []
    seen: set[str] = set()
    for doc_id, lines in blocks:
        if not ID_PATTERN.fullmatch(doc_id):
            raise ValueError(f"invalid id: {doc_id!r}")
        if doc_id in seen:
            raise ValueError(f"duplicate id: {doc_id}")
        seen.add(doc_id)
        body = "\n".join(lines).strip("\n")
        if not body.strip():
            raise ValueError(f"empty document: {doc_id}")
        try:
            text, expected = parse_marked(body)
        except ValueError as err:
            raise ValueError(f"{doc_id}: {err}") from err
        cases.append({"id": doc_id, "text": text, "expected": expected})
    return cases


def build(folder: Path) -> dict:
    """Build the test set from all ``*.txt`` files in the folder."""
    description = (folder / "description.txt").read_text(encoding="utf-8").strip()
    cases: list[dict] = []
    seen: set[str] = set()
    for path in sorted(folder.glob("*.txt")):
        if path.name == "description.txt":
            continue
        for case in parse_source(path.read_text(encoding="utf-8")):
            if case["id"] in seen:
                raise ValueError(f"duplicate id: {case['id']}")
            seen.add(case["id"])
            cases.append(case)
    return {"description": description, "cases": cases}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    out = Path(args[1])
    out.write_text(
        json.dumps(build(Path(args[0])), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
