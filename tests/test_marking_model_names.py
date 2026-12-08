from placeholder_bridge.marking import Finding, find_all
from placeholder_bridge.marking.model_names import find_names_with_model
from placeholder_bridge.runtime.fake import FakeModel


def _found(text: str, answer: str) -> list[tuple[str, bool]]:
    return [(f.value, f.certain) for f in find_names_with_model(text, FakeModel({}, answer))]


def test_find_names_with_model_reports_names_as_uncertain_with_position() -> None:
    text = "Kunde: Erika Musterfrau, Nr. 30418"

    assert find_names_with_model(text, FakeModel({}, "Erika Musterfrau\n")) == [
        Finding("name", 7, 23, "Erika Musterfrau", certain=False)
    ]


def test_find_names_with_model_drops_names_not_in_text() -> None:
    assert _found("Kunde: Erika Musterfrau", "Hans Huber\nErika Musterfrau") == [
        ("Erika Musterfrau", False)
    ]


def test_find_names_with_model_accepts_bullets_and_blank_lines() -> None:
    text = "Erika Musterfrau und Huber kommen."

    assert _found(text, "- Erika Musterfrau\n\n* Huber\n") == [
        ("Erika Musterfrau", False),
        ("Huber", False),
    ]


def test_find_names_with_model_matches_whole_words_only() -> None:
    assert _found("Die Musterfirma liefert.", "Muster") == []


def test_find_names_with_model_reports_every_occurrence() -> None:
    assert _found("Erika ruft an. Danke, Erika!", "Erika") == [("Erika", False), ("Erika", False)]


def test_find_names_with_model_handles_empty_answer() -> None:
    assert _found("Herr Klein hat angerufen.", "  \n") == []


def test_find_names_with_model_sends_text_to_local_model() -> None:
    text = "Kunde: Erika Musterfrau"
    model = FakeModel({}, "")

    find_names_with_model(text, model)

    assert len(model.prompts) == 1
    assert text in model.prompts[0]


def test_find_all_reports_name_only_model_finds_as_uncertain() -> None:
    # No rule context at all, so only the model points at the name.
    text = "Gestern rief Erika Musterfrau an."

    assert find_all(text, model=FakeModel({}, "Erika Musterfrau")) == [
        Finding("name", 13, 29, "Erika Musterfrau", certain=False)
    ]


def test_find_all_makes_uncertain_name_certain_when_model_agrees() -> None:
    text = "Frau Erika Musterfrau schreibt. Erika ruft an."

    found = find_all(text, model=FakeModel({}, "Erika Musterfrau\nErika"))

    assert [(f.value, f.certain) for f in found] == [("Erika Musterfrau", True), ("Erika", True)]


def test_find_all_drops_model_name_inside_certain_pattern_finding() -> None:
    text = "Mail an erika.musterfrau@beispiel.invalid"

    found = find_all(text, model=FakeModel({}, "erika.musterfrau"))

    assert [(f.kind, f.certain) for f in found] == [("email", True)]
