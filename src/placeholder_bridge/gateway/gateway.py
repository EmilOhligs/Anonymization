"""The only path from an approved briefing to a large model."""

from collections.abc import Iterable
from typing import Protocol

from placeholder_bridge.approval import Approval
from placeholder_bridge.gateway.budget import CostBudget
from placeholder_bridge.gateway.errors import GatewayError, GatewayRefused


class ModelClient(Protocol):
    """Client for a large model; receives only approved briefings."""

    def send(self, approval: Approval) -> str: ...


class Gateway:
    """Forwards approvals to the model client and refuses everything else."""

    def __init__(
        self,
        client: ModelClient,
        allowlist: Iterable[str],
        *,
        budget: CostBudget | None = None,
    ) -> None:
        self._client = client
        self._allowlist = frozenset(allowlist)
        self._budget = budget

    def send(self, approval: Approval) -> str:
        """Send ``approval`` to the client and return its answer."""
        if not isinstance(approval, Approval):
            raise TypeError("gateway only accepts an Approval from approve()")
        if approval.target not in self._allowlist:
            raise GatewayRefused(f"target of approval {approval.id} is not in the allowlist")
        cost = self._budget.reserve(approval) if self._budget is not None else None
        try:
            answer = self._client.send(approval)
        except Exception as error:  # boundary: any client error may echo the briefing
            # "from None" drops the original exception, whose message may contain content.
            raise GatewayError(
                f"client failed for approval {approval.id} ({type(error).__name__})"
            ) from None
        if self._budget is not None and cost is not None:
            self._budget.add(cost)
        return answer
