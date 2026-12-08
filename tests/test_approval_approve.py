import dataclasses
from datetime import UTC, datetime

import pytest

from placeholder_bridge.approval import Approval, approve

FIXED_TIME = datetime(2026, 10, 23, 9, 30, tzinfo=UTC)


def _clock() -> datetime:
    return FIXED_TIME


def test_approve_returns_approval_with_briefing_target_and_time() -> None:
    approval = approve("Ziel: Antwort an [EMAIL_1] entwerfen", "claude", _clock)

    assert isinstance(approval, Approval)
    assert approval.briefing == "Ziel: Antwort an [EMAIL_1] entwerfen"
    assert approval.target == "claude"
    assert approval.approved_at == FIXED_TIME


def test_approve_assigns_distinct_non_empty_ids() -> None:
    first = approve("Briefing A", "claude", _clock)
    second = approve("Briefing A", "claude", _clock)

    assert first.id
    assert first.id != second.id


@pytest.mark.parametrize("briefing", ["", "   \n\t "])
def test_approve_rejects_empty_briefing(briefing: str) -> None:
    with pytest.raises(ValueError):
        approve(briefing, "claude", _clock)


def test_approve_rejects_empty_target() -> None:
    with pytest.raises(ValueError):
        approve("Briefing", "", _clock)


def test_approval_is_immutable() -> None:
    approval = approve("Briefing", "claude", _clock)

    with pytest.raises(dataclasses.FrozenInstanceError):
        approval.briefing = "Anderer Text"  # type: ignore[misc]


def test_approval_cannot_be_constructed_directly() -> None:
    with pytest.raises(TypeError):
        Approval(id="x", briefing="Briefing", target="claude", approved_at=FIXED_TIME)  # type: ignore[call-arg]


def test_approval_cannot_be_copied_with_changed_briefing() -> None:
    approval = approve("Briefing", "claude", _clock)

    with pytest.raises(TypeError):
        dataclasses.replace(approval, briefing="Nicht freigegebener Text")
