import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from placeholder_bridge.approval import AuditLog, approve

FIXED_TIME = datetime(2026, 10, 23, 9, 30, tzinfo=UTC)
BRIEFING = "Grüße 👋 an [EMAIL_1], Vertrag Musterfirma kündigen"


def _clock() -> datetime:
    return FIXED_TIME


def _lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_audit_log_records_id_target_time_and_length(tmp_path: Path) -> None:
    approval = approve(BRIEFING, "claude", _clock)

    path = AuditLog(tmp_path).record(approval)

    assert path == tmp_path / "approvals.jsonl"
    assert _lines(path) == [
        {
            "id": approval.id,
            "target": "claude",
            "approved_at": "2026-10-23T09:30:00+00:00",
            "length": len(BRIEFING),
        }
    ]


def test_audit_log_never_writes_briefing_content(tmp_path: Path) -> None:
    path = AuditLog(tmp_path).record(approve(BRIEFING, "claude", _clock))

    content = path.read_text(encoding="utf-8")
    assert "Musterfirma" not in content
    assert "EMAIL_1" not in content
    assert "Grüße" not in content


def test_audit_log_appends_entries_in_order(tmp_path: Path) -> None:
    log = AuditLog(tmp_path)
    first = approve("Briefing A", "claude", _clock)
    second = approve("Briefing B", "claude", _clock)

    log.record(first)
    path = log.record(second)

    assert [entry["id"] for entry in _lines(path)] == [first.id, second.id]


@pytest.mark.parametrize("filename", ["../outside.jsonl", "sub/../../outside.jsonl"])
def test_audit_log_rejects_filename_leaving_directory(tmp_path: Path, filename: str) -> None:
    log_dir = tmp_path / "log"
    log_dir.mkdir()

    with pytest.raises(ValueError):
        AuditLog(log_dir, filename)


def test_audit_log_rejects_absolute_filename_outside_directory(tmp_path: Path) -> None:
    log_dir = tmp_path / "log"
    log_dir.mkdir()

    with pytest.raises(ValueError):
        AuditLog(log_dir, str(tmp_path / "outside.jsonl"))


def test_audit_log_rejects_symlink_pointing_outside_directory(tmp_path: Path) -> None:
    log_dir = tmp_path / "log"
    log_dir.mkdir()
    (log_dir / "approvals.jsonl").symlink_to(tmp_path / "outside.jsonl")

    with pytest.raises(ValueError):
        AuditLog(log_dir)
