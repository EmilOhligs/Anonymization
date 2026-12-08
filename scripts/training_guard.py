"""Guards that keep the held-out test sets out of training data. Messages never contain contents."""

import json
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _inside(path: Path, folder: Path) -> bool:
    """Return whether path is below folder, ignoring upper and lower case."""
    low = [Path(str(Path(p).resolve()).casefold()) for p in (path, folder)]
    return low[0].is_relative_to(low[1])


def refuse_below(path: Path, folder: Path) -> None:
    if _inside(path, folder):
        sys.exit(f"Refusing a path below {folder.name}/.")


def refuse_output(path: Path) -> None:
    """Allow output only below datasets/ or the temp dir; refuse hard-linked existing files."""
    if _inside(path, ROOT):
        if not _inside(path, ROOT / "datasets"):
            sys.exit("Refusing output inside the repository outside datasets/.")
    elif not _inside(path, Path(tempfile.gettempdir())):
        sys.exit("Refusing output outside the temp dir and datasets/.")
    if path.exists() and path.stat().st_nlink > 1:
        sys.exit("Refusing output to a hard-linked file.")


def test_set_texts() -> set[str]:
    """Collect the texts of all cases of the test sets."""
    return {
        case["text"]
        for path in (ROOT / "tests" / "testsuite").glob("*.json")
        for case in json.loads(path.read_text(encoding="utf-8"))["cases"]
    }


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _grams(words: list[str]) -> set[tuple[str, ...]]:
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def refuse_test_texts(cases: list[dict]) -> None:
    """Refuse exact copies and near copies (>= 30 % shared word 5-grams) of test set texts."""
    known = {_normalize(t) for t in test_set_texts()}
    known_grams = set().union(*(_grams(t.split()) for t in known))
    count = 0
    for case in cases:
        text = _normalize(case["text"])
        grams = _grams(text.split())
        count += text in known or bool(grams) and len(grams & known_grams) / len(grams) >= 0.3
    if count:
        sys.exit(f"Refusing training data: {count} case(s) are copies of test set texts.")
