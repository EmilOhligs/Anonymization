import hashlib
import logging
import os
import re
import sys

import pytest

from placeholder_bridge.marking import Finding
from placeholder_bridge.marking.gliner import (
    LABELS,
    MAX_WORDS,
    MarkingError,
    find_with_gliner,
    load_gliner,
    verify_model_files,
)


class FakeGliner:
    """Answers like ``GLiNER2.extract_entities`` with fixed scores for known values."""

    def __init__(self, scores: dict[tuple[str, str], float]) -> None:
        self.scores = scores
        self.calls: list[tuple[str, list[str], float]] = []

    def extract_entities(
        self,
        text: str,
        labels: list[str],
        threshold: float,
        include_confidence: bool,
        include_spans: bool,
    ) -> dict:
        assert include_confidence and include_spans
        self.calls.append((text, labels, threshold))
        entities: dict[str, list[dict]] = {label: [] for label in labels}
        for (value, label), score in self.scores.items():
            if score >= threshold:
                entities.setdefault(label, []).extend(
                    {"text": value, "confidence": score, "start": m.start(), "end": m.end()}
                    for m in re.finditer(re.escape(value), text)
                )
        return {"entities": entities}


class BrokenGliner:
    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        raise RuntimeError(f"tokenizer failed on: {text}")


class LoggingGliner:
    """Logs like gliner2 does (with document text) at ``level``, then answers with ``entities``."""

    def __init__(self, level: int, name: str = "gliner2.processor", entities: dict | None = None):
        self.level, self.name, self.entities = level, name, entities or {}

    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        logging.getLogger(self.name).log(
            self.level, "text word %r produced no subwords", "Musterfrau"
        )
        found = {label: [] for label in labels} | self.entities
        return {"entities": found}


def _gliner2_logger_state() -> tuple:
    logger = logging.getLogger("gliner2")
    return list(logger.handlers), logger.propagate, logger.level


def _find(text: str, scores: dict[tuple[str, str], float]) -> list[Finding]:
    return find_with_gliner(text, FakeGliner(scores), low=0.3, high=0.8)


def test_labels_are_the_model_labels_in_order() -> None:
    assert list(LABELS) == ["person name", "street_address", "postal_code", "city", "organization"]


def test_find_with_gliner_maps_organization_to_org() -> None:
    text = "Brief an die Muster GmbH"

    assert _find(text, {("Muster GmbH", "organization"): 0.9}) == [
        Finding("org", 13, 24, "Muster GmbH")
    ]


def test_find_with_gliner_maps_person_and_street_to_kinds_with_positions() -> None:
    text = "Erika Musterfrau, Hauptstraße 1, Wien"

    assert _find(
        text,
        {("Erika Musterfrau", "person name"): 0.9, ("Hauptstraße 1", "street_address"): 0.9},
    ) == [
        Finding("name", 0, 16, "Erika Musterfrau"),
        Finding("street", 18, 31, "Hauptstraße 1"),
    ]


def test_find_with_gliner_joins_postal_code_and_following_city() -> None:
    text = "Erika Musterfrau, 1010 Wien"

    assert _find(text, {("1010", "postal_code"): 0.9, ("Wien", "city"): 0.9}) == [
        Finding("postal_city", 18, 27, "1010 Wien")
    ]


def test_find_with_gliner_joined_postal_city_takes_the_lower_confidence() -> None:
    text = "1010 Wien und 1020 Graz"

    found = _find(
        text,
        {
            ("1010", "postal_code"): 0.9,
            ("Wien", "city"): 0.5,
            ("1020", "postal_code"): 0.9,
            ("Graz", "city"): 0.9,
        },
    )

    assert [(f.value, f.certain) for f in found] == [("1010 Wien", False), ("1020 Graz", True)]


def test_find_with_gliner_drops_postal_code_without_following_city() -> None:
    assert (
        _find("Code 1010 hier, Wien", {("1010", "postal_code"): 0.9, ("Wien", "city"): 0.9}) == []
    )


def test_find_with_gliner_drops_city_without_preceding_postal_code() -> None:
    assert _find("Ich wohne in Wien", {("Wien", "city"): 0.9}) == []


def test_find_with_gliner_asks_for_all_labels_with_the_low_threshold() -> None:
    model = FakeGliner({})

    find_with_gliner("Text", model, low=0.3, high=0.8)

    assert model.calls == [("Text", LABELS, 0.3)]


def test_find_with_gliner_is_certain_from_high_and_uncertain_between_thresholds() -> None:
    text = "Erika und Hans und Max"

    found = _find(
        text,
        {("Erika", "person name"): 0.8, ("Hans", "person name"): 0.5, ("Max", "person name"): 0.2},
    )

    assert [(f.value, f.certain) for f in found] == [("Erika", True), ("Hans", False)]


def test_find_with_gliner_ignores_unknown_labels() -> None:
    assert _find("Am Montag", {("Montag", "date"): 0.9}) == []


def test_find_with_gliner_empty_text_does_not_call_the_model() -> None:
    model = FakeGliner({})

    assert find_with_gliner("", model, low=0.3, high=0.8) == []
    assert model.calls == []


def test_find_with_gliner_splits_long_text_and_maps_positions_back() -> None:
    text = " ".join(["Wort"] * (MAX_WORDS * 2)) + " Erika Musterfrau schreibt."
    model = FakeGliner({("Erika Musterfrau", "person name"): 0.9})

    found = find_with_gliner(text, model, low=0.3, high=0.8)

    assert len(model.calls) > 1
    assert all(len(chunk.split()) <= MAX_WORDS for chunk, _, _ in model.calls)
    start = text.index("Erika")
    assert found == [Finding("name", start, start + 16, "Erika Musterfrau")]


def test_find_with_gliner_reports_a_finding_in_the_overlap_once() -> None:
    words = ["Wort"] * (MAX_WORDS * 3)
    for i in range(0, len(words), 7):
        words[i] = "Erika"
    text = " ".join(words)

    found = _find(text, {("Erika", "person name"): 0.9})

    assert [f.start for f in found] == [m.start() for m in re.finditer("Erika", text)]


def test_find_with_gliner_prefers_a_certain_finding_over_an_overlapping_uncertain_one() -> None:
    text = "Erika Musterfrau schreibt"

    found = _find(text, {("Erika Musterfrau", "person name"): 0.5, ("Erika", "person name"): 0.9})

    assert found == [Finding("name", 0, 5, "Erika")]


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("Frau Musterfrau", "Musterfrau"),
        ("Herr Dr. Mustermann", "Mustermann"),
        ("Dr. Anna Muster", "Anna Muster"),
        ("Hr. Mustermann", "Mustermann"),
        ("Familie Muster", "Muster"),
    ],
)
def test_find_with_gliner_strips_salutation_and_title_from_names(raw: str, name: str) -> None:
    text = f"Brief an {raw} heute"
    start = text.index(name)

    assert _find(text, {(raw, "person name"): 0.9}) == [
        Finding("name", start, start + len(name), name)
    ]


def test_find_with_gliner_drops_a_name_that_is_only_a_salutation() -> None:
    assert _find("Brief an Frau heute", {("Frau", "person name"): 0.9}) == []


def test_find_with_gliner_model_error_carries_no_text() -> None:
    with pytest.raises(MarkingError) as caught:
        find_with_gliner("Erika Musterfrau", BrokenGliner(), low=0.3, high=0.8)

    assert "Musterfrau" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("name", ["gliner2", "gliner2.processor", "gliner2.inference.runtime"])
@pytest.mark.parametrize("level", [logging.WARNING, logging.ERROR])
def test_find_with_gliner_aborts_without_text_when_gliner2_warns(name: str, level: int) -> None:
    with pytest.raises(MarkingError) as caught:
        find_with_gliner("Erika Musterfrau", LoggingGliner(level, name), low=0.3, high=0.8)

    assert "Musterfrau" not in str(caught.value)
    assert "subwords" not in str(caught.value)
    assert caught.value.__context__ is None


def test_find_with_gliner_keeps_gliner2_warnings_from_root_handlers_and_stderr(
    caplog, capfd
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(MarkingError):
        find_with_gliner("Erika Musterfrau", LoggingGliner(logging.WARNING), low=0.3, high=0.8)

    assert "Musterfrau" not in caplog.text
    assert "Musterfrau" not in capfd.readouterr().err


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_find_with_gliner_ignores_gliner2_messages_below_warning(level: int, caplog, capfd) -> None:
    caplog.set_level(logging.DEBUG)
    person = {"text": "Erika", "confidence": 0.9, "start": 0, "end": 5}
    model = LoggingGliner(level, entities={"person name": [person]})

    found = find_with_gliner("Erika Musterfrau", model, low=0.3, high=0.8)

    assert found == [Finding("name", 0, 5, "Erika")]
    assert "Musterfrau" not in caplog.text
    assert "Musterfrau" not in capfd.readouterr().err


def test_find_with_gliner_restores_the_gliner2_logger_after_a_normal_call() -> None:
    before = _gliner2_logger_state()

    find_with_gliner("Erika", LoggingGliner(logging.INFO), low=0.3, high=0.8)

    assert _gliner2_logger_state() == before


def test_find_with_gliner_restores_the_gliner2_logger_after_an_abort() -> None:
    before = _gliner2_logger_state()

    with pytest.raises(MarkingError):
        find_with_gliner("Erika", LoggingGliner(logging.WARNING), low=0.3, high=0.8)

    assert _gliner2_logger_state() == before


@pytest.fixture
def clean_logging():
    """Restore root level, global disable and the gliner2.processor level cache."""
    root, child = logging.getLogger(), logging.getLogger("gliner2.processor")
    level = root.level
    yield child
    logging.disable(logging.NOTSET)
    root.setLevel(level)
    child.setLevel(logging.NOTSET)
    child.disabled, child.propagate = False, True
    child.handlers.clear()
    child.filters.clear()


def test_find_with_gliner_aborts_when_a_warm_level_cache_hides_gliner2_warnings(
    clean_logging,
) -> None:
    logging.getLogger().setLevel(logging.ERROR)
    clean_logging.warning("warm")

    with pytest.raises(MarkingError):
        find_with_gliner("Erika", LoggingGliner(logging.WARNING), low=0.3, high=0.8)


def test_find_with_gliner_leaves_debug_disabled_on_gliner2_when_it_was_disabled(
    clean_logging,
) -> None:
    logging.getLogger().setLevel(logging.WARNING)
    debug_before = logging.getLogger("gliner2").getEffectiveLevel() <= logging.DEBUG

    find_with_gliner("Erika", LoggingGliner(logging.DEBUG), low=0.3, high=0.8)

    assert clean_logging.isEnabledFor(logging.DEBUG) == debug_before


def test_find_with_gliner_aborts_without_text_when_warnings_are_globally_disabled(
    clean_logging,
) -> None:
    logging.disable(logging.WARNING)

    with pytest.raises(MarkingError) as caught:
        find_with_gliner("Erika Musterfrau", FakeGliner({}), low=0.3, high=0.8)

    assert "Musterfrau" not in str(caught.value)


def _write(folder, files: dict[str, bytes]) -> dict[str, str]:
    for name, content in files.items():
        (folder / name).write_bytes(content)
    return {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}


def test_verify_model_files_accepts_matching_checksums(tmp_path) -> None:
    checksums = _write(tmp_path, {"model.safetensors": b"weights", "config.json": b"{}"})

    verify_model_files(tmp_path, checksums)


def test_verify_model_files_rejects_a_changed_file(tmp_path) -> None:
    checksums = _write(tmp_path, {"model.safetensors": b"weights"})
    (tmp_path / "model.safetensors").write_bytes(b"tampered")

    with pytest.raises(MarkingError, match="model.safetensors"):
        verify_model_files(tmp_path, checksums)


def test_verify_model_files_rejects_a_missing_file(tmp_path) -> None:
    with pytest.raises(MarkingError, match="config.json"):
        verify_model_files(tmp_path, {"config.json": "0" * 64})


def test_verify_model_files_rejects_a_path_outside_the_folder(tmp_path) -> None:
    (tmp_path / "outside").write_bytes(b"x")
    folder = tmp_path / "model"
    folder.mkdir()

    with pytest.raises(MarkingError):
        verify_model_files(folder, {"../outside": hashlib.sha256(b"x").hexdigest()})


def test_verify_model_files_rejects_empty_checksums(tmp_path) -> None:
    with pytest.raises(MarkingError):
        verify_model_files(tmp_path, {})


def test_load_gliner_checks_files_before_loading(tmp_path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "gliner2", None)

    with pytest.raises(MarkingError, match="config.json"):
        load_gliner(tmp_path, {"config.json": "0" * 64})


def test_load_gliner_without_the_ner_extra_fails_and_stays_offline(tmp_path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "gliner2", None)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.delenv("HF_HUB_DISABLE_TELEMETRY", raising=False)
    checksums = _write(tmp_path, {"config.json": b"{}"})

    with pytest.raises(MarkingError, match="ner"):
        load_gliner(tmp_path, checksums)

    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"


class EdgeGliner:
    """Sees only "Erika" when a window cuts the name, the full name otherwise."""

    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        if text.endswith("Erika"):
            start, end, score = len(text) - 5, len(text), 0.9
        else:
            start = text.find("Erika Musterfrau")
            end, score = start + 16, 0.5
        person = {"text": text[start:end], "confidence": score, "start": start, "end": end}
        return {"entities": {label: [person] if label == "person name" else [] for label in labels}}


def test_find_with_gliner_keeps_a_name_cut_by_a_window_edge_whole() -> None:
    text = " ".join(["Wort"] * (MAX_WORDS - 1)) + " Erika Musterfrau"

    found = find_with_gliner(text, EdgeGliner(), low=0.3, high=0.8)

    start = text.index("Erika")
    assert found == [Finding("name", start, start + 16, "Erika Musterfrau", certain=False)]


def test_find_with_gliner_splits_text_without_spaces() -> None:
    model = FakeGliner({})

    find_with_gliner("a," * 3000, model, low=0.3, high=0.8)

    assert all(len(chunk) <= 4 * MAX_WORDS for chunk, _, _ in model.calls)


def test_verify_model_files_rejects_an_unlisted_file(tmp_path) -> None:
    checksums = _write(tmp_path, {"model.safetensors": b"weights"})
    (tmp_path / "pytorch_model.bin").write_bytes(b"pickle")

    with pytest.raises(MarkingError, match="pytorch_model.bin"):
        verify_model_files(tmp_path, checksums)


def test_load_gliner_loads_the_resolved_folder_from_local_files_only(tmp_path, monkeypatch) -> None:
    calls = []

    class GLiNER2:
        @staticmethod
        def from_pretrained(path, **kwargs):
            calls.append((path, kwargs))
            return "model"

    monkeypatch.setitem(sys.modules, "gliner2", type(sys)("gliner2"))
    monkeypatch.setattr(sys.modules["gliner2"], "GLiNER2", GLiNER2, raising=False)
    real = tmp_path / "real"
    real.mkdir()
    checksums = _write(real, {"config.json": b"{}"})
    (tmp_path / "link").symlink_to(real)

    assert load_gliner(tmp_path / "link", checksums) == "model"
    assert calls == [(str(real.resolve()), {"local_files_only": True})]


class WaitingGliner:
    """Sets ``entered``, waits for ``proceed`` (bounded), optionally logs a warning with text."""

    def __init__(self, entered, proceed, warn: bool = False) -> None:
        self.entered, self.proceed, self.warn = entered, proceed, warn

    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        self.entered.set()
        self.proceed.wait(timeout=1)
        if self.warn:
            logging.getLogger("gliner2.processor").warning("word %r", "Musterfrau")
        return {"entities": {label: [] for label in labels}}


def test_find_with_gliner_keeps_warnings_from_root_when_two_threads_overlap(caplog) -> None:
    import threading

    caplog.set_level(logging.DEBUG)
    before = _gliner2_logger_state()
    a_in, b_in, a_done = threading.Event(), threading.Event(), threading.Event()
    errors: list[Exception] = []

    def run_a() -> None:
        find_with_gliner("Erika", WaitingGliner(a_in, b_in), low=0.3, high=0.8)
        a_done.set()

    def run_b() -> None:
        try:
            find_with_gliner("Erika", WaitingGliner(b_in, a_done, warn=True), low=0.3, high=0.8)
        except MarkingError as e:
            errors.append(e)

    a = threading.Thread(target=run_a)
    a.start()
    a_in.wait(timeout=1)
    b = threading.Thread(target=run_b)
    b.start()
    a.join(timeout=5)
    b.join(timeout=5)

    assert "Musterfrau" not in caplog.text
    assert len(errors) == 1
    assert _gliner2_logger_state() == before


def test_find_with_gliner_aborts_when_a_gliner2_child_logger_hides_warnings(clean_logging) -> None:
    clean_logging.setLevel(logging.ERROR)

    with pytest.raises(MarkingError):
        find_with_gliner("Erika", LoggingGliner(logging.WARNING), low=0.3, high=0.8)


def _no_propagation(child: logging.Logger) -> None:
    child.propagate = False


def _own_handler(child: logging.Logger) -> None:
    child.addHandler(logging.StreamHandler(sys.stderr))


def _drop_filter(child: logging.Logger) -> None:
    child.addFilter(lambda record: False)


def _disabled(child: logging.Logger) -> None:
    child.disabled = True


@pytest.mark.parametrize("change", [_no_propagation, _own_handler, _drop_filter, _disabled])
def test_find_with_gliner_aborts_without_text_when_a_gliner2_child_logger_is_changed(
    change, clean_logging, capfd
) -> None:
    change(clean_logging)

    with pytest.raises(MarkingError):
        find_with_gliner("Erika", LoggingGliner(logging.WARNING), low=0.3, high=0.8)

    assert "Musterfrau" not in capfd.readouterr().err


class DisablingGliner:
    """Disables a gliner2 child logger during the call, as a concurrent dictConfig would."""

    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        logging.getLogger("gliner2.processor").disabled = True
        return {"entities": {label: [] for label in labels}}


def test_find_with_gliner_aborts_when_logging_changes_during_the_call(clean_logging) -> None:
    with pytest.raises(MarkingError):
        find_with_gliner("Erika", DisablingGliner(), low=0.3, high=0.8)


class NestingGliner:
    """Calls ``find_with_gliner`` again from inside the model call."""

    def extract_entities(self, text: str, labels: list[str], **kwargs) -> dict:
        find_with_gliner("Erika", FakeGliner({}), low=0.3, high=0.8)
        return {"entities": {label: [] for label in labels}}


def test_find_with_gliner_aborts_a_nested_call_instead_of_blocking() -> None:
    import threading

    errors: list[Exception] = []

    def run() -> None:
        try:
            find_with_gliner("Erika", NestingGliner(), low=0.3, high=0.8)
        except MarkingError as e:
            errors.append(e)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert len(errors) == 1


def test_find_with_gliner_works_again_after_a_failed_log_setup(monkeypatch) -> None:
    logger = logging.getLogger("gliner2")

    def broken(level: int) -> None:
        raise RuntimeError("setup failed")

    monkeypatch.setattr(logger, "setLevel", broken)
    with pytest.raises(RuntimeError):
        find_with_gliner("Erika", FakeGliner({}), low=0.3, high=0.8)
    monkeypatch.undo()

    assert find_with_gliner("Erika", FakeGliner({}), low=0.3, high=0.8) == []


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("Doktor Pichler", "Pichler"),
        ("Direktorin Baumgartner", "Baumgartner"),
        ("Oberstudienrat Matthias Kreuzer", "Matthias Kreuzer"),
        ("Kommandant Raab", "Raab"),
        ("DI Florian Strasser", "Florian Strasser"),
        ("i. A. P. Lindner", "P. Lindner"),
        ("herr kramer", "kramer"),
        ("Kollegin Dr. Hofer", "Hofer"),
    ],
)
def test_find_with_gliner_strips_roles_and_more_titles_from_names(raw: str, name: str) -> None:
    text = f"Gestern hat {raw} angerufen"
    start = text.index(name)

    assert _find(text, {(raw, "person name"): 0.9}) == [
        Finding("name", start, start + len(name), name)
    ]


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("Petersen den Schlüssel", "Petersen"),
        ("Lukas Tschiderer vom Tourismusverband", "Lukas Tschiderer"),
    ],
)
def test_find_with_gliner_cuts_trailing_words_from_names(raw: str, name: str) -> None:
    text = f"Gestern hat {raw} gebracht"
    start = text.index(name)

    assert _find(text, {(raw, "person name"): 0.9}) == [
        Finding("name", start, start + len(name), name)
    ]


@pytest.mark.parametrize(
    "raw", ["Ursula von Hohenberg", "Jan van Dijk", "Maria de Souza", "Di Stefano"]
)
def test_find_with_gliner_keeps_name_particles(raw: str) -> None:
    text = f"Gestern hat {raw} angerufen"
    start = text.index(raw)

    assert _find(text, {(raw, "person name"): 0.9}) == [
        Finding("name", start, start + len(raw), raw)
    ]


@pytest.mark.parametrize("word", ["Vermieter", "Mieter", "Tochter", "Nachbarn", "Kollegin", "Mama"])
def test_find_with_gliner_drops_role_words_as_names(word: str) -> None:
    assert _find(f"Das sagt der {word} morgen", {(word, "person name"): 0.9}) == []


def test_find_with_gliner_marks_later_mentions_of_a_found_name() -> None:
    text = "Herr Anton Wiesinger kam heute. Wiesinger raucht nicht. Anton geht."

    found = _find(text, {("Anton Wiesinger", "person name"): 0.9})

    assert [(f.value, f.start, f.certain) for f in found] == [
        ("Anton Wiesinger", 5, True),
        ("Wiesinger", 32, True),
        ("Anton", 56, True),
    ]


def test_find_with_gliner_carries_the_certainty_of_the_source_to_later_mentions() -> None:
    text = "Anton Wiesinger kam. Wiesinger blieb."

    found = _find(text, {("Anton Wiesinger", "person name"): 0.5})

    assert [(f.value, f.certain) for f in found] == [
        ("Anton Wiesinger", False),
        ("Wiesinger", False),
    ]


def test_find_with_gliner_does_not_mark_mentions_inside_other_findings() -> None:
    text = "Anton Wiesinger arbeitet bei Wiesinger Bau GmbH."

    found = _find(
        text, {("Anton Wiesinger", "person name"): 0.9, ("Wiesinger Bau GmbH", "organization"): 0.9}
    )

    assert [(f.kind, f.value) for f in found] == [
        ("name", "Anton Wiesinger"),
        ("org", "Wiesinger Bau GmbH"),
    ]


def test_find_with_gliner_marks_only_whole_words_and_skips_initials() -> None:
    text = "P. Lindner schrieb. Lindnerstraße ist weit. Lindner kommt."

    found = _find(text, {("P. Lindner", "person name"): 0.9})

    assert [f.value for f in found] == ["P. Lindner", "Lindner"]


def test_find_with_gliner_cuts_findings_at_a_line_break() -> None:
    text = "An den\nMagistrat der Stadt Linz\nSozialservice\nHauptplatz 1"

    found = _find(text, {("Magistrat der Stadt Linz\nSozialservice", "organization"): 0.9})

    assert [f.value for f in found] == ["Magistrat der Stadt Linz"]


def test_find_with_gliner_makes_a_one_word_org_without_acronym_uncertain() -> None:
    text = "Der Kindergarten und die ÖGK melden sich."

    found = _find(text, {("Kindergarten", "organization"): 0.9, ("ÖGK", "organization"): 0.9})

    assert [(f.value, f.certain) for f in found] == [("Kindergarten", False), ("ÖGK", True)]


def test_find_with_gliner_strips_firma_from_an_org() -> None:
    text = "Rechnung der Firma Huber & Söhne GmbH heute"

    found = _find(text, {("Firma Huber & Söhne GmbH", "organization"): 0.9})

    assert [f.value for f in found] == ["Huber & Söhne GmbH"]


@pytest.mark.parametrize("raw", ["Zimmer 3", "Tür 5", "Parkplatz 12", "Stiege 3", "Seite 2"])
def test_find_with_gliner_drops_rooms_and_pages_as_streets(raw: str) -> None:
    assert _find(f"Bitte in {raw} melden", {(raw, "street_address"): 0.9}) == []


@pytest.mark.parametrize(
    "raw", ["Hans-Peter von der Heide", "Maria van der Berg", "Tobias Rainer von der Gemeinde"]
)
def test_find_with_gliner_keeps_two_word_particles_before_a_capitalized_word(raw: str) -> None:
    text = f"Gestern hat {raw} angerufen"
    start = text.index(raw)

    assert _find(text, {(raw, "person name"): 0.9}) == [
        Finding("name", start, start + len(raw), raw)
    ]


def test_find_with_gliner_marks_a_name_part_after_an_article_as_uncertain() -> None:
    text = "Herr Lukas Sommer kommt. Im Sommer ist es warm. Frau Sommer bleibt."

    found = _find(text, {("Lukas Sommer", "person name"): 0.9})

    assert [(f.start, f.certain) for f in found] == [(5, True), (28, False), (53, True)]


def test_find_with_gliner_propagates_names_in_linear_time() -> None:
    import time

    from placeholder_bridge.marking.gliner import _propagate_names

    parts, findings = [], []
    for i in range(2000):
        name = f"Person{i} Familie{i}"
        start = sum(len(x) for x in parts)
        findings.append(Finding("name", start, start + len(name), name))
        parts.append(f"{name} kam. Familie{i} ging. ")
    text = "".join(parts)

    started = time.perf_counter()
    found = _propagate_names(text, findings)
    elapsed = time.perf_counter() - started

    assert len(found) == 2000
    assert elapsed < 1.0


def test_find_with_gliner_joins_postal_code_and_city_only_on_the_same_line() -> None:
    text = "Brief\n1010\nWien\nund 8010 Graz"

    found = _find(
        text,
        {
            ("1010", "postal_code"): 0.9,
            ("Wien", "city"): 0.9,
            ("8010", "postal_code"): 0.9,
            ("Graz", "city"): 0.9,
        },
    )

    assert [f.value for f in found] == ["8010 Graz"]
