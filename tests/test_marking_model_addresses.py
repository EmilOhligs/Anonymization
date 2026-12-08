from placeholder_bridge.marking import Finding, find_all
from placeholder_bridge.marking.model_addresses import PROMPT, find_addresses_with_model
from placeholder_bridge.runtime.fake import FakeModel


def _model(text: str, answer: str) -> FakeModel:
    # Only the address prompt gets an answer; the name prompt gets none.
    return FakeModel({PROMPT + text: answer}, "")


def _found(text: str, answer: str) -> list[tuple[str, str, bool]]:
    return [(f.kind, f.value, f.certain) for f in find_all(text, model=_model(text, answer))]


def test_find_addresses_with_model_reports_listed_addresses_as_uncertain() -> None:
    text = "Zustellung an Haus Sonnenblick, Musterdorf bitte."
    value = "Haus Sonnenblick, Musterdorf"

    assert find_addresses_with_model(text, _model(text, f"- {value}\nHauptweg 9\n")) == [
        Finding("address", text.index(value), text.index(value) + len(value), value, False)
    ]


def test_find_addresses_with_model_sends_text_to_local_model() -> None:
    text = "Zustellung an Haus Sonnenblick"
    model = _model(text, "")

    find_addresses_with_model(text, model)

    assert model.prompts == [PROMPT + text]


def test_find_all_makes_uncertain_street_certain_when_model_agrees() -> None:
    text = "Das Büro liegt am Musterplatz 6, gleich neben dem Dom."

    assert _found(text, "Musterplatz 6") == [("street", "Musterplatz 6", True)]


def test_find_all_marks_rest_of_model_address_as_uncertain() -> None:
    text = "Lieferung an Hauptstr. 5, 1. Stock links, 3500 Krems"

    assert _found(text, "Hauptstr. 5, 1. Stock links, 3500 Krems") == [
        ("street", "Hauptstr. 5", True),
        ("address", "1. Stock links", False),
        ("postal_city", "3500 Krems", True),
    ]


def test_find_all_reports_model_address_without_rule_finding_as_uncertain() -> None:
    text = "Zustellung an Haus Sonnenblick, Musterdorf bitte."

    assert _found(text, "Haus Sonnenblick, Musterdorf") == [
        ("address", "Haus Sonnenblick, Musterdorf", False)
    ]


def test_find_all_keeps_certain_name_inside_model_address() -> None:
    text = "Herr Max Mustermann, Musterweg 12, 1010 Wien"

    assert _found(text, "Max Mustermann, Musterweg 12, 1010 Wien") == [
        ("name", "Max Mustermann", True),
        ("street", "Musterweg 12", True),
        ("postal_city", "1010 Wien", True),
    ]


def test_find_all_without_model_answer_keeps_rule_result() -> None:
    text = "Das Büro liegt am Musterplatz 6."

    assert _found(text, "") == [("street", "Musterplatz 6", False)]
