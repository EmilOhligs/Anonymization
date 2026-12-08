"""Approval object and the only function that may create it."""

import hashlib
import hmac
import json
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

# Per-process key; seals are only valid within the running process.
_KEY = secrets.token_bytes(32)


def _compute_seal(id: str, briefing: str, target: str, approved_at: datetime) -> str:
    # JSON list encoding is unambiguous, unlike joining with a separator.
    payload = json.dumps([id, briefing, target, approved_at.isoformat()])
    return hmac.new(_KEY, payload.encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Approval:
    """Proof that a user approved a briefing for a target.

    Only `approve` should create instances. The seal protects against
    accidental circumvention (direct construction, `dataclasses.replace`),
    not against deliberate manipulation within the same process. The key
    is valid for the running process only.
    """

    id: str
    briefing: str
    target: str
    approved_at: datetime
    _seal: str = field(repr=False)

    def __post_init__(self) -> None:
        expected = _compute_seal(self.id, self.briefing, self.target, self.approved_at)
        if not hmac.compare_digest(expected, self._seal):
            raise TypeError("Approval must be created via approve()")


def approve(briefing: str, target: str, clock: Callable[[], datetime]) -> Approval:
    """Create an approval for a non-empty briefing and target."""
    if not briefing.strip():
        raise ValueError("briefing must not be empty")
    if not target.strip():
        raise ValueError("target must not be empty")
    approval_id = uuid.uuid4().hex
    approved_at = clock()
    seal = _compute_seal(approval_id, briefing, target, approved_at)
    return Approval(approval_id, briefing, target, approved_at, seal)
