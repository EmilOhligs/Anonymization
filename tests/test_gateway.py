from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from placeholder_bridge.approval import Approval, approve
from placeholder_bridge.gateway import Gateway, GatewayRefused

FIXED_TIME = datetime(2026, 10, 23, 9, 30, tzinfo=UTC)


def _clock() -> datetime:
    return FIXED_TIME


class RecordingClient:
    """Fake model client that records every call and never touches the network."""

    def __init__(self, answer: str = "Antwort") -> None:
        self.answer = answer
        self.calls: list[object] = []

    def send(self, approval: Approval) -> str:
        self.calls.append(approval)
        return self.answer


@dataclass(frozen=True)
class LookalikeApproval:
    id: str
    briefing: str
    target: str
    approved_at: datetime


def test_gateway_sends_approval_to_client_and_returns_answer() -> None:
    client = RecordingClient(answer="Entwurf für [EMAIL_1]")
    approval = approve("Briefing", "claude", _clock)

    answer = Gateway(client, allowlist={"claude"}).send(approval)

    assert answer == "Entwurf für [EMAIL_1]"
    assert client.calls == [approval]


@pytest.mark.parametrize(
    "not_an_approval",
    [
        "Briefing als Text",
        None,
        {"briefing": "Briefing", "target": "claude"},
        LookalikeApproval("x", "Briefing", "claude", FIXED_TIME),
    ],
)
def test_gateway_refuses_anything_but_approval(not_an_approval: object) -> None:
    client = RecordingClient()
    gateway = Gateway(client, allowlist={"claude"})

    with pytest.raises(TypeError):
        gateway.send(not_an_approval)  # type: ignore[arg-type]

    assert client.calls == []


def test_gateway_refuses_target_not_in_allowlist() -> None:
    client = RecordingClient()
    approval = approve("Briefing", "unbekanntes-modell", _clock)

    with pytest.raises(GatewayRefused):
        Gateway(client, allowlist={"claude"}).send(approval)

    assert client.calls == []


def test_gateway_with_empty_allowlist_refuses_every_target() -> None:
    client = RecordingClient()

    with pytest.raises(GatewayRefused):
        Gateway(client, allowlist=[]).send(approve("Briefing", "claude", _clock))

    assert client.calls == []


def test_gateway_refusal_message_does_not_contain_briefing() -> None:
    approval = approve("Vertrag Musterfirma kündigen", "unbekannt", _clock)

    with pytest.raises(GatewayRefused) as excinfo:
        Gateway(RecordingClient(), allowlist={"claude"}).send(approval)

    assert "Musterfirma" not in str(excinfo.value)
