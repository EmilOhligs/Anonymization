from datetime import UTC, datetime
from decimal import Decimal

import pytest

from placeholder_bridge.approval import Approval, approve
from placeholder_bridge.gateway import CostBudget, Gateway, GatewayRefused


class RecordingClient:
    """Fake model client that records every call and never touches the network."""

    def __init__(self) -> None:
        self.calls: list[Approval] = []

    def send(self, approval: Approval) -> str:
        self.calls.append(approval)
        return "Antwort"


class SettableClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _cost_by_briefing(approval: Approval) -> Decimal:
    # Test estimator: the briefing text is the cost in EUR.
    return Decimal(approval.briefing)


def _setup(limit: str) -> tuple[Gateway, RecordingClient, SettableClock]:
    clock = SettableClock(datetime(2026, 10, 23, 9, 30, tzinfo=UTC))
    client = RecordingClient()
    budget = CostBudget(monthly_limit=Decimal(limit), estimate=_cost_by_briefing, clock=clock)
    return Gateway(client, allowlist={"claude"}, budget=budget), client, clock


def _approval(cost: str, clock: SettableClock) -> Approval:
    return approve(cost, "claude", clock)


def test_budget_allows_calls_up_to_exactly_the_limit() -> None:
    gateway, client, clock = _setup("10")

    gateway.send(_approval("4", clock))
    gateway.send(_approval("6", clock))

    assert len(client.calls) == 2


def test_budget_refuses_call_that_would_exceed_limit_before_calling_client() -> None:
    gateway, client, clock = _setup("10")
    gateway.send(_approval("4", clock))

    with pytest.raises(GatewayRefused):
        gateway.send(_approval("6.01", clock))

    assert len(client.calls) == 1


def test_budget_with_zero_limit_refuses_any_cost() -> None:
    gateway, client, clock = _setup("0")

    with pytest.raises(GatewayRefused):
        gateway.send(_approval("0.01", clock))

    assert client.calls == []


def test_budget_does_not_count_refused_calls() -> None:
    gateway, client, clock = _setup("10")
    gateway.send(_approval("8", clock))
    with pytest.raises(GatewayRefused):
        gateway.send(_approval("8", clock))

    gateway.send(_approval("2", clock))

    assert len(client.calls) == 2


def test_budget_starts_fresh_in_new_month_across_year_end() -> None:
    gateway, client, clock = _setup("10")
    clock.now = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)
    gateway.send(_approval("10", clock))

    clock.now = datetime(2027, 1, 1, 0, 1, tzinfo=UTC)
    gateway.send(_approval("10", clock))

    assert len(client.calls) == 2
