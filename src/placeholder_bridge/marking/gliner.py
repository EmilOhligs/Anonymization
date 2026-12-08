"""Entity detection with a local GLiNER model; loaded only from checksum-verified files."""

import hashlib
import logging
import os
import re
import threading
from bisect import bisect_left
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from placeholder_bridge.marking.names import _SALUTATION, _TITLE
from placeholder_bridge.marking.patterns import Finding, resolve_overlaps

LABELS = ["person name", "street_address", "postal_code", "city", "organization"]
_KINDS = {"person name": "name", "street_address": "street", "organization": "org"}
# The model tends to wrap a name in salutation, title, role or trailing words; cut them off.
_ROLE = (
    r"(?:Direktor|Oberstudienr(?:at|ätin)|Kommandant|Bürgermeister|Pfarrer"
    r"|Kolleg(?:e|in)|Nachbar|Sachbearbeiter)(?:in)?"
)
_EXTRA = r"(?:(?-i:DI)|DDr\.|Dipl\.-Ing\.|MMag\.|Doktor|i\. ?A\.|z\. ?H\.)"
_PREFIX = re.compile(rf"(?:(?:{_SALUTATION}|{_TITLE}|{_EXTRA}|{_ROLE})(?:\s+|$))+", re.IGNORECASE)
_PARTICLES = {"von", "van", "zu", "de", "di", "da", "del", "la", "le", "ten", "ter"}
_END_PARTICLE = re.compile(rf"\s*\b(?:{'|'.join(_PARTICLES)})\s*$")
_ARTICLE_PARTS = {"der", "den", "dem", "des", "la", "du"}
_AFTER_ARTICLE = re.compile(
    r"\b(?:im|am|um|vom|zum|zur|beim|der|die|das|den|dem|des|ein|eine|einen|in|an|auf|aus|bei"
    r"|mit|nach|von|vor|zu)\s+$",
    re.IGNORECASE,
)
_ROLE_WORDS = {
    *("vermieter", "mieter", "nachbar", "nachbarn", "kollege", "kunde", "patient", "chef"),
    *("tochter", "sohn", "mama", "papa", "oma", "opa", "mutter", "vater", "vorarbeiter"),
    *("hausmeister", "nachbarin", "kollegin", "kundin", "patientin", "chefin", "vermieterin"),
    "mieterin",
}
_FIRMA = re.compile(r"Firma\s+")
_NOT_A_STREET = {"zimmer", "tür", "parkplatz", "stiege", "seite", "top", "raum", "haus"}
_ACRONYM = re.compile(r"[A-ZÄÖÜ]{2}|\d")
# 200 words give at most about 340 encoder tokens with the label prompt (measured, see 0010); a
# window counts words and single punctuation marks, so text without spaces is split too.
MAX_WORDS = 200
OVERLAP_WORDS = 50


class MarkingError(Exception):
    """Marking was aborted. The message never contains document content."""


_LOG_LOCK = threading.Lock()
_IN_CALL = threading.local()


def _check_gliner2_logging() -> None:
    """Raise unless every gliner2 record reaches our capture handler, and only it."""
    loggers = [
        c
        for name, c in logging.root.manager.loggerDict.items()
        if (name == "gliner2" or name.startswith("gliner2.")) and isinstance(c, logging.Logger)
    ]
    # Own handlers would get document text first; filters, levels or disabling hide failures.
    if logging.root.manager.disable >= logging.WARNING or any(
        c.disabled
        or c.handlers
        or c.filters
        or (c.name != "gliner2" and (not c.propagate or c.level > logging.WARNING))
        for c in loggers
    ):
        raise MarkingError("Logging is changed; GLiNER problems could not be detected.")


@contextmanager
def _collect_gliner2_logs() -> Iterator[list[logging.LogRecord]]:
    """Collect gliner2 log records; they carry document text and must not reach root or stderr.

    Calls run one after another (the logger is global state); a nested call aborts.
    """
    if getattr(_IN_CALL, "active", False):
        raise MarkingError("Nested GLiNER call.")
    with _LOG_LOCK:
        _check_gliner2_logging()
        logger, records = logging.getLogger("gliner2"), []
        handler = logging.Handler()
        handler.emit = records.append  # type: ignore[method-assign]
        saved = logger.propagate, logger.level
        _IN_CALL.active = True
        try:
            logger.addHandler(handler)
            # setLevel, not assignment: it clears the child loggers' cached isEnabledFor results.
            logger.propagate = False
            logger.setLevel(logging.DEBUG)
            yield records
        finally:
            _IN_CALL.active = False
            logger.removeHandler(handler)
            logger.propagate = saved[0]
            logger.setLevel(saved[1])
        # Logging set up by another thread during the call may have hidden warnings.
        _check_gliner2_logging()


def _clean_name(chunk: str, start: int, end: int) -> tuple[int, int] | None:
    if m := _PREFIX.match(chunk, start, end):
        start = m.end()
    words = list(re.finditer(r"\S+", chunk[start:end]))
    if words and words[0].group()[0].isupper():  # all-lowercase chat names are not cut
        for i, w in enumerate(words[1:], 1):
            if w.group() in _ARTICLE_PARTS and words[i - 1].group() in _PARTICLES:
                if i + 1 < len(words) and words[i + 1].group()[0].isupper():
                    continue  # "von der Heide"
            if w.group()[0].islower() and w.group() not in _PARTICLES:
                end = start + w.start()
                break
    # Particles left at the end belong to the cut-off words.
    while m := _END_PARTICLE.search(chunk, start, end):
        end = m.start()
    end = start + len(chunk[start:end].rstrip())
    if start == end or chunk[start:end].lower() in _ROLE_WORDS:
        return None
    return start, end


def find_with_gliner(text: str, model: Any, low: float, high: float) -> list[Finding]:
    """Return findings from ``model``: score >= ``high`` is certain, down to ``low`` uncertain.

    Long text is cut into overlapping word windows; a finding at an inner window edge may
    be cut and is dropped, the neighbouring window sees it whole. Overlaps are resolved as in
    ``combined.find_all``: an uncertain finding overlapping a certain one is dropped.
    """
    words = list(re.finditer(r"\w+|[^\w\s]", text))
    found: set[Finding] = set()
    if not words:
        return []
    for i in range(0, max(len(words) - OVERLAP_WORDS, 1), MAX_WORDS - OVERLAP_WORDS):
        window = words[i : i + MAX_WORDS]
        offset, chunk = window[0].start(), text[window[0].start() : window[-1].end()]
        cut_left, cut_right = i > 0, i + MAX_WORDS < len(words)
        failed = False
        with _collect_gliner2_logs() as records:
            try:
                result = model.extract_entities(
                    chunk, LABELS, threshold=low, include_confidence=True, include_spans=True
                )["entities"]
            except Exception:
                failed = True  # raised below, outside the handler, so no context carries the text
        if failed:
            raise MarkingError("The GLiNER model failed.") from None
        if any(r.levelno >= logging.WARNING for r in records):
            raise MarkingError("The GLiNER model reported a problem.")
        # A finding at a cut window edge may be partial; the neighbouring window sees it whole.
        spans = {
            label: [
                e
                for e in result.get(label, [])
                if not ((cut_left and e["start"] == 0) or (cut_right and e["end"] == len(chunk)))
            ]
            for label in LABELS
        }
        hits = [
            (_KINDS[label], e["start"], e["end"], e["confidence"])
            for label in _KINDS
            for e in spans[label]
        ]
        # A postal code counts only directly followed by a city; both become one finding.
        for p in spans["postal_code"]:
            for c in spans["city"]:
                gap = chunk[p["end"] : c["start"]]
                if c["start"] >= p["end"] and not gap.strip() and "\n" not in gap:
                    hits.append(
                        ("postal_city", p["start"], c["end"], min(p["confidence"], c["confidence"]))
                    )
        for kind, start, end, score in hits:
            if (nl := chunk.find("\n", start, end)) >= 0:  # the model takes the next line along
                end = nl
            if kind == "name":
                if (span := _clean_name(chunk, start, end)) is None:
                    continue
                start, end = span
            elif kind == "org" and (m := _FIRMA.match(chunk, start, end)):
                start = m.end()
            elif kind == "street" and chunk[start:end].split(" ")[0].lower() in _NOT_A_STREET:
                continue  # room and page details are no address
            if start < end:
                value = chunk[start:end]
                # A general word like "Kindergarten" is no named org, but real ones exist: unsure.
                plain_org = kind == "org" and len(value.split()) == 1 and not _ACRONYM.search(value)
                found.add(
                    Finding(
                        kind,
                        offset + start,
                        offset + end,
                        value,
                        score >= high and not plain_org,
                    )
                )
    certain = resolve_overlaps([f for f in found if f.certain])
    uncertain = resolve_overlaps(
        [
            f
            for f in found
            if not f.certain and not any(f.start < c.end and c.start < f.end for c in certain)
        ]
    )
    findings = certain + uncertain
    return sorted(findings + _propagate_names(text, findings), key=lambda f: f.start)


def _propagate_names(text: str, findings: list[Finding]) -> list[Finding]:
    """Mark further mentions of found names; the model often misses repeats of a name."""
    candidates: dict[str, bool] = {}
    for f in findings:
        if f.kind != "name":
            continue
        words = [f.value] if f.value.islower() else re.findall(r"\w+", f.value)
        for c in [f.value, *words]:
            if c == f.value or (
                len(c) >= 3 and c.lower() not in _PARTICLES and c.lower() not in _ROLE_WORDS
            ):
                candidates[c] = candidates.get(c, False) or f.certain
    if not candidates:
        return []
    taken = sorted((f.start, f.end) for f in findings)
    starts = [t[0] for t in taken]
    whole = {f.value for f in findings if f.kind == "name"}
    longest_first = "|".join(re.escape(c) for c in sorted(candidates, key=len, reverse=True))
    new: list[Finding] = []
    for m in re.finditer(rf"(?<![\w-])(?:{longest_first})(?![\w-])", text):
        i = bisect_left(starts, m.end()) - 1  # last finding starting before the match ends
        if i >= 0 and taken[i][1] > m.start():
            continue
        certain = candidates[m.group()]
        # A name part right after an article is probably a common word ("im Sommer").
        if m.group() not in whole and _AFTER_ARTICLE.search(
            text, max(0, m.start() - 12), m.start()
        ):
            certain = False
        new.append(Finding("name", m.start(), m.end(), m.group(), certain))
    return new


def file_sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of ``path``, read in blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def verify_model_files(folder: Path, checksums: dict[str, str]) -> None:
    """Raise ``MarkingError`` unless ``folder`` holds exactly the files in ``checksums``, intact."""
    if not checksums:
        raise MarkingError("No checksums given for the model files.")
    root = folder.resolve()
    for name, expected in checksums.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise MarkingError(f"Model file missing or outside the folder: {name}")
        if file_sha256(path) != expected:
            raise MarkingError(f"Checksum mismatch for model file: {name}")
    # The loader picks its files by name, so an unlisted file (e.g. a pickle) must not be there.
    unlisted = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    unlisted -= {(root / name).resolve().relative_to(root).as_posix() for name in checksums}
    if unlisted:
        raise MarkingError(f"Unlisted model files: {', '.join(sorted(unlisted))}")


def load_gliner(folder: Path, checksums: dict[str, str]) -> Any:
    """Load the GLiNER model from ``folder`` offline, after verifying its files."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    verify_model_files(folder, checksums)
    try:
        from gliner2 import GLiNER2
    except ImportError:
        raise MarkingError('GLiNER2 is not installed; install the extra "ner".') from None
    try:
        return GLiNER2.from_pretrained(str(folder.resolve()), local_files_only=True)
    except Exception:
        raise MarkingError("The GLiNER model could not be loaded.") from None
