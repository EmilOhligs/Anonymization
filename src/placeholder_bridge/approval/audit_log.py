"""Local audit log of approvals as JSON Lines, without briefing content."""

import json
from pathlib import Path

from placeholder_bridge.approval.approve import Approval


class AuditLog:
    """Append-only log of approvals in a file inside ``directory``.

    Each line holds id, target, time and briefing length, never the briefing itself.
    """

    def __init__(self, directory: Path, filename: str = "approvals.jsonl") -> None:
        root = directory.resolve()
        path = (root / filename).resolve()
        if not path.is_relative_to(root):
            raise ValueError("audit log file must stay inside the log directory")
        self._path = path

    def record(self, approval: Approval) -> Path:
        """Append one entry for ``approval`` and return the log file path."""
        entry = {
            "id": approval.id,
            "target": approval.target,
            "approved_at": approval.approved_at.isoformat(),
            "length": len(approval.briefing),
        }
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return self._path
