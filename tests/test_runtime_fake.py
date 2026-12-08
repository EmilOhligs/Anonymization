import pytest

from placeholder_bridge.runtime import LocalModel
from placeholder_bridge.runtime.fake import FakeModel


def test_fake_model_satisfies_local_model_protocol() -> None:
    assert isinstance(FakeModel({}), LocalModel)


def test_fake_model_returns_fixed_answer_for_prompt() -> None:
    model = FakeModel({"Wie spät?": "Zehn Uhr", "Grüß Gott": "Servus 👋"})

    assert model.generate("Grüß Gott") == "Servus 👋"
    assert model.generate("Wie spät?") == "Zehn Uhr"


def test_fake_model_returns_default_for_unknown_prompt() -> None:
    assert FakeModel({}, default="LOCAL").generate("irgendwas") == "LOCAL"


def test_fake_model_without_default_rejects_unknown_prompt_without_leaking_it() -> None:
    with pytest.raises(KeyError) as excinfo:
        FakeModel({}).generate("Vertrag Musterfirma")

    assert "Musterfirma" not in str(excinfo.value)


def test_fake_model_records_prompts_in_order() -> None:
    model = FakeModel({}, default="ok")

    model.generate("erste")
    model.generate("zweite")

    assert model.prompts == ["erste", "zweite"]
