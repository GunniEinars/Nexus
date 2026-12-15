"""AH1 (plan item 5, alert hygiene): alert severity, project scope, expiry and info-only dismissal. Alerts keep
their existing flat-file shape with the new fields added; old files without them still read as action/global."""
import json
import time
from pathlib import Path

import pytest

import alerts


def test_each_severity_is_stored_and_returned(tmp_path):
    for severity in ("info", "warning", "action", "stopped"):
        root = tmp_path / severity
        rec = alerts.raise_alert(root, "a1", f"message for {severity}", severity=severity)
        assert rec["severity"] == severity
        raw = json.loads((root / "alerts" / "a1.json").read_text(encoding="utf-8"))
        assert raw["severity"] == severity
        assert raw["project"] is None and raw["expires_at"] is None
        got = alerts.active(root)
        assert len(got) == 1 and got[0]["severity"] == severity
        assert got[0]["project"] is None and got[0]["expires_at"] is None


@pytest.mark.parametrize("bad", ["", "critical", "INFO", "error", None, 1])
def test_invalid_severity_is_refused(tmp_path, bad):
    root = tmp_path / "bad"
    with pytest.raises(ValueError):
        alerts.raise_alert(root, "a1", "m", severity=bad)
    assert not (root / "alerts" / "a1.json").exists()
    assert alerts.active(root) == []


def test_re_raising_keeps_since_increments_count_and_updates_fields(tmp_path):
    root = tmp_path / "r"
    first = alerts.raise_alert(root, "a1", "first", severity="info", expires_s=60)
    since = first["since"]
    second = alerts.raise_alert(root, "a1", "second", severity="warning", project="p1", expires_s=120)
    assert second["since"] == since
    assert second["count"] == 2
    assert second["message"] == "second"
    assert second["severity"] == "warning" and second["project"] == "p1"
    assert second["expires_at"] is not None
    third = alerts.raise_alert(root, "a1", "third", severity="action")
    assert third["since"] == since and third["count"] == 3
    assert third["severity"] == "action" and third["project"] is None and third["expires_at"] is None


def test_project_filter_returns_global_and_that_projects_alerts(tmp_path):
    root = tmp_path / "p"
    alerts.raise_alert(root, "global", "global alert", severity="action")
    alerts.raise_alert(root, "p1a", "p1 alert", severity="warning", project="p1")
    alerts.raise_alert(root, "p2a", "p2 alert", severity="action", project="p2")
    assert [a["id"] for a in alerts.active(root)] == ["global", "p1a", "p2a"]
    p1 = alerts.active(root, project="p1")
    assert [a["id"] for a in p1] == ["global", "p1a"]
    assert all(a["project"] in (None, "p1") for a in p1)
    p2 = alerts.active(root, project="p2")
    assert [a["id"] for a in p2] == ["global", "p2a"]
    assert [a["id"] for a in alerts.active(root, project="unknown")] == ["global"]


def test_expiry_hides_only_info_and_warning_and_never_deletes_the_file(tmp_path):
    root = tmp_path / "e"
    alerts.raise_alert(root, "i", "info", severity="info", expires_s=10)
    alerts.raise_alert(root, "w", "warning", severity="warning", expires_s=10)
    alerts.raise_alert(root, "a", "action", severity="action", expires_s=10)
    alerts.raise_alert(root, "s", "stopped", severity="stopped", expires_s=10)
    at_raise = time.time()
    assert [a["id"] for a in alerts.active(root, now=at_raise + 1)] == ["a", "i", "s", "w"]
    later = at_raise + 3600
    assert [a["id"] for a in alerts.active(root, now=later)] == ["a", "s"]
    for aid in ("i", "w", "a", "s"):
        assert (root / "alerts" / f"{aid}.json").is_file()
    shown = alerts.active(root, now=at_raise + 1)
    info = next(a for a in shown if a["id"] == "i")
    warning = next(a for a in shown if a["id"] == "w")
    assert info["expires_at"] is not None and warning["expires_at"] is not None
    assert "i" in {a["id"] for a in alerts.active(root, now=info["expires_at"])}
    assert "w" in {a["id"] for a in alerts.active(root, now=warning["expires_at"])}
    past = max(info["expires_at"], warning["expires_at"]) + 0.001
    assert [a["id"] for a in alerts.active(root, now=past)] == ["a", "s"]


def test_old_alert_files_without_new_fields_read_as_action_global_no_expiry(tmp_path):
    root = tmp_path / "old"
    d = root / "alerts"
    d.mkdir(parents=True)
    (d / "legacy.json").write_text(json.dumps(
        {"id": "legacy", "message": "old alert", "since": "2026-01-01T00:00:00Z", "count": 2}), encoding="utf-8")
    got = alerts.active(root)
    assert len(got) == 1
    assert got[0]["id"] == "legacy" and got[0]["message"] == "old alert" and got[0]["count"] == 2
    assert got[0]["severity"] == "action" and got[0]["project"] is None and got[0]["expires_at"] is None
    assert [a["id"] for a in alerts.active(root, project="p1")] == ["legacy"]
    assert alerts.dismiss(root, "legacy") is False
    assert (d / "legacy.json").is_file()


def test_dismiss_info_moves_the_file_to_dismissed(tmp_path):
    root = tmp_path / "d"
    alerts.raise_alert(root, "note", "fyi", severity="info")
    assert alerts.dismiss(root, "note") is True
    assert not (root / "alerts" / "note.json").exists()
    moved = root / "alerts" / "dismissed" / "note.json"
    assert moved.is_file()
    assert json.loads(moved.read_text(encoding="utf-8"))["message"] == "fyi"
    assert alerts.active(root) == []
    assert alerts.dismiss(root, "note") is False


def test_dismiss_action_is_refused_and_changes_nothing(tmp_path):
    for severity in ("warning", "action", "stopped"):
        root = tmp_path / severity
        alerts.raise_alert(root, "keep", "must stay", severity=severity)
        assert alerts.dismiss(root, "keep") is False
        assert (root / "alerts" / "keep.json").is_file()
        assert not (root / "alerts" / "dismissed").exists()
        assert [a["id"] for a in alerts.active(root)] == ["keep"]


def test_none_root_and_unknown_id_are_safe(tmp_path):
    assert alerts.raise_alert(None, "a1", "m") is None
    assert alerts.clear(None, "a1") is False
    assert alerts.dismiss(None, "a1") is False
    assert alerts.dismiss(tmp_path / "none", "missing") is False
    with pytest.raises(ValueError):
        alerts.dismiss(tmp_path, "Bad Id")
