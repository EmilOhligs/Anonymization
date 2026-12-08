import pytest

from placeholder_bridge.routing import Route, route
from placeholder_bridge.runtime.fake import FakeModel

TASK = "Fasse den Vertrag mit der Musterfirma zusammen und entwirf eine Kündigung"


@pytest.mark.parametrize("answer", ["BRIEFING", "briefing", "  Briefing.\n"])
def test_route_follows_briefing_classification(answer: str) -> None:
    assert route(TASK, FakeModel({}, default=answer)) is Route.BRIEFING


@pytest.mark.parametrize("answer", ["LOCAL", "local", " Local. "])
def test_route_follows_local_classification(answer: str) -> None:
    assert route(TASK, FakeModel({}, default=answer)) is Route.LOCAL


@pytest.mark.parametrize(
    "answer",
    ["", "Vielleicht", "BRIEFING, weil die Aufgabe schwer ist", "BRIEFINGS", "LOCAL oder BRIEFING"],
)
def test_route_falls_back_to_local_on_unexpected_answer(answer: str) -> None:
    assert route(TASK, FakeModel({}, default=answer)) is Route.LOCAL


def test_route_asks_model_with_the_task_in_the_prompt() -> None:
    model = FakeModel({}, default="LOCAL")

    route(TASK, model)

    assert len(model.prompts) == 1
    assert TASK in model.prompts[0]


@pytest.mark.parametrize("task", ["", "   \n"])
def test_route_keeps_empty_task_local_without_asking_model(task: str) -> None:
    model = FakeModel({}, default="BRIEFING")

    assert route(task, model) is Route.LOCAL
    assert model.prompts == []
