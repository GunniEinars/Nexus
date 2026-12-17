"""D207 (17 Dec): Trae's auto-update deleted the Kilo binary every project's worker_command named, and nothing told
the owner. The keeper now raises a plain alert when a project's worker program is missing or has changed. Real files."""
import json

import alerts
import workerbin


def _project(root, pid, exe):
    d = root / "projects" / pid
    d.mkdir(parents=True)
    (d / "command_center.json").write_text(json.dumps({"worker_command": [str(exe), "--x"]}), encoding="utf-8")
    return {"id": pid}


def _pin(exe):
    (exe.parent / "nexus-kilo.json").write_text(json.dumps({"sha256": {exe.name: workerbin.sha256(exe)}}),
                                               encoding="utf-8")


def _alert(root, pid):
    return [a for a in alerts.active(root) if a["id"] == workerbin.alert_id(pid)]


def test_a_pinned_worker_program_that_is_intact_raises_nothing(tmp_path):
    exe = tmp_path / "tools" / "kilo" / "7.9.0" / "kilo.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"binary")
    _pin(exe)
    root = tmp_path / "data"
    p = _project(root, "proj", exe)
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "ok"}       # D26: the legitimate path
    assert not _alert(root, "proj")


def test_a_missing_worker_program_alerts_and_the_alert_clears_when_it_is_back(tmp_path):
    exe = tmp_path / "ext" / "kilocode-7.8.40" / "bin" / "kilo.exe"                  # the 16 Dec shape
    root = tmp_path / "data"
    p = _project(root, "proj", exe)
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "missing"}
    [a] = _alert(root, "proj")
    assert a["severity"] == "action" and "worker program is missing" in a["message"]
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"binary")
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "ok"}
    assert not _alert(root, "proj")


def test_a_changed_pinned_program_alerts(tmp_path):
    exe = tmp_path / "tools" / "kilo" / "7.9.0" / "kilo.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"binary")
    _pin(exe)
    root = tmp_path / "data"
    p = _project(root, "proj", exe)
    workerbin.keeper_pass(root, [p], root / "keeper")
    exe.write_bytes(b"something else")                                              # replaced under NEXUS
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "changed"}
    [a] = _alert(root, "proj")
    assert "has changed" in a["message"]


def test_an_unpinned_program_is_compared_with_the_hash_first_seen(tmp_path):
    exe = tmp_path / "somewhere" / "worker.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"v1")
    root = tmp_path / "data"
    p = _project(root, "proj", exe)
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "ok"}
    exe.write_bytes(b"v2, an auto-update")
    assert workerbin.keeper_pass(root, [p], root / "keeper") == {"proj": "changed"}
