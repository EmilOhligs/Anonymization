"""Monthly cost limit for calls to large models."""

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

from placeholder_bridge.approval import Approval
from placeholder_bridge.gateway.errors import GatewayRefused


class CostBudget:
    """Tracks the estimated costs of the current month in memory."""

    def __init__(
        self,
        monthly_limit: Decimal,
        estimate: Callable[[Approval], Decimal],
        clock: Callable[[], datetime],
    ) -> None:
        self._limit = monthly_limit
        self._estimate = estimate
        self._clock = clock
        self._month: tuple[int, int] | None = None
        self._spent = Decimal(0)

    def _roll_month(self) -> None:
        """Reset the sum when the month has changed."""
        now = self._clock()
        month = (now.year, now.month)
        if month != self._month:
            self._month = month
            self._spent = Decimal(0)

    def reserve(self, approval: Approval) -> Decimal:
        """Return the estimated cost or raise if it would exceed the limit.

        Does not change the sum; call ``add`` after a successful call.
        """
        self._roll_month()
        cost = self._estimate(approval)
        if self._spent + cost > self._limit:
            raise GatewayRefused(
                f"approval {approval.id} would exceed the monthly budget "
                f"(spent {self._spent}, limit {self._limit})"
            )
        return cost

    def add(self, cost: Decimal) -> None:
        """Add ``cost`` to the sum of the current month."""
        self._roll_month()
        self._spent += cost
