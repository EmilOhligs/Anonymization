import traceback
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from placeholder_bridge.approval import Approval, approve
from placeholder_bridge.gateway import CostBudget, Gateway, GatewayError

FIXED_TIME = datetime(2026, 10, 23, 9, 30, tzinfo=UTC)
BRIEFING = "Vertrag Musterfirma kündigen, Frist [DATE_1]"


def _clock() -> datetime:
    return FIXED_TIME


class FailingClient:
    """Fake client that fails like a real one might: echoing the request in its error."""

    def __init__(self) -> None:
        self.calls: list[Approval] = []

    def send(self, approval: Approval) -> str:
        self.calls.append(approval)
        raise ConnectionError(f"upstream failed for request: {approval.briefing}")


def _send_and_catch(gateway: Gateway, approval: Approval) -> GatewayError:
    with pytest.raises(GatewayError) as excinfo:
        gateway.send(approval)
    return excinfo.value


def test_gateway_wraps_client_error_without_briefing_content() -> None:
    approval = approve(BRIEFING, "claude", _clock)

    error = _send_and_catch(Gateway(FailingClient(), allowlist={"claude"}), approval)

    assert approval.id in str(error)
    assert "Musterfirma" not in str(error)


def test_gateway_error_traceback_does_not_leak_original_message() -> None:
    error = _send_and_catch(
        Gateway(FailingClient(), allowlist={"claude"}), approve(BRIEFING, "claude", _clock)
    )

    assert "Musterfirma" not in "".join(traceback.format_exception(error))


def test_gateway_calls_failing_client_only_once() -> None:
    client = FailingClient()

    _send_and_catch(Gateway(client, allowlist={"claude"}), approve(BRIEFING, "claude", _clock))

    assert len(client.calls) == 1


def test_gateway_does_not_charge_budget_for_failed_call() -> None:
    budget = CostBudget(monthly_limit=Decimal("10"), estimate=lambda _: Decimal("10"), clock=_clock)
    gateway = Gateway(FailingClient(), allowlist={"claude"}, budget=budget)
    _send_and_catch(gateway, approve(BRIEFING, "claude", _clock))

    # The full limit is still available after the failed call.
    budget.reserve(approve(BRIEFING, "claude", _clock))
