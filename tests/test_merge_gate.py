"""D115 (SD43): the merge gate runs supervisor-owned, outlives the requester, is bound to the candidate (base head and
a clean integration checkout before and after) and reports exactly once through a principal-triggering event."""
from __future__ import annotations

import os
import sys

import pytest

import orch
from conftest import git


def gate_env(make_env, code=0, sleep=0.0):
    script = f"import time,sys; time.sleep({sleep}); print('1 passed' if {code} == 0 else '1 failed'); sys.exit({code})"
    return make_env(runtime={"merge_gate": {"argv": [sys.executable, "-c", script], "timeout_s": 60}})


def finished(e, timeout=40.0):
    e.drive(lambda: bool(e.events("gate_finished")), timeout=timeout)
    evs = e.events("gate_finished")
    assert len(evs) == 1, evs
    return evs[0]


def wait_for_the_run_record(tmp_path, monkeypatch, record):
    """N16 (D167): `orch.merge_gates` starts the detached gate runner and only then writes the gate's ``running``
    record; the runner reads that record once, before it runs the suite. On a loaded host the runner could reach its
    read first; it would then finish with no `head_before`, and `_gate_verdict` would call a passing suite
    "invalidated" ("the base head moved during the run" — the H3 gate, 2026-12-10, and the same failure reproduced
    with the record write delayed by 0.8 s). The test needs the record to exist before the runner reads it, so it
    waits for that condition instead of a fixed time: every Python the supervisor starts inherits this environment,
    and imports `sitecustomize` before the runner imports its work; that small module polls, with a thirty-second
    deadline, until the supervisor's record is there with its head. Production code is not touched."""
    sync = tmp_path / "gate-sync"
    sync.mkdir()
    (sync / "sitecustomize.py").write_text(
        "import json, os, time\n"
        "from pathlib import Path\n"
        "_rec = Path(os.environ.get('N16_GATE_RECORD', ''))\n"
        "_end = time.time() + 30\n"
        "while _rec and time.time() < _end:\n"
        "    try:\n"
        "        if json.loads(_rec.read_text(encoding='utf-8')).get('head_before'):\n"
        "            break\n"
        "    except (OSError, ValueError):\n"
        "        pass\n"
        "    time.sleep(0.02)\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(
        p for p in (os.environ.get("PYTHONPATH"), str(sync)) if p))
    monkeypatch.setenv("N16_GATE_RECORD", str(record))


def test_a_passing_gate_is_bound_to_the_head_and_wakes_the_principal(make_env, tmp_path, monkeypatch):
    e = gate_env(make_env, sleep=0.5)
    head = git("rev-parse", "main", cwd=e.repo).strip()
    r = e.cli("gate", "--task", "T1", "--note", "merge of t1")          # the requester exits at once
    assert r.returncode == 0 and "requested" in r.stdout
    wait_for_the_run_record(tmp_path, monkeypatch, e.state / "verify" / f"GATE-{head[:12]}.json")
    ev = finished(e)
    assert ev["verdict"] == "passed" and ev["task"] == "T1" and ev["exit_code"] == 0
    assert ev["head_before"] == ev["head_after"] == head and ev["tree_before"] == ev["tree_after"] == "clean"
    assert ev["summary"] == "1 passed" and ev["note"] == "merge of t1"
    assert "gate_finished" in orch.TRIGGER_KINDS and e.events("gate_started")
    for _ in range(3):                                                   # exactly once
        orch.tick(orch.config())
    assert len(e.events("gate_finished")) == 1
    e.wait_runners_gone()


def test_a_failing_suite_fails_the_gate(make_env):
    e = gate_env(make_env, code=1)
    orch.request_gate("T2")
    ev = finished(e)
    assert ev["verdict"] == "failed" and ev["exit_code"] == 1 and ev["summary"] == "1 failed"
    e.wait_runners_gone()


def test_uncommitted_changes_or_a_moved_head_invalidate_the_gate(make_env):
    e = gate_env(make_env)
    readme = next(p for p in e.repo.iterdir() if p.is_file() and not p.name.startswith("."))
    readme.write_text(readme.read_text(encoding="utf-8") + "\nuncommitted\n", encoding="utf-8")
    orch.request_gate("T3")
    ev = finished(e)
    assert ev["verdict"] == "invalidated" and "uncommitted" in ev["reason"]
    git("checkout", "--", readme.name, cwd=e.repo)
    e.wait_runners_gone()

    e2 = e
    for p in (e2.state / "verify").glob("*"):
        p.unlink()
    for p in (e2.state / "events").glob("*gate_finished*"):
        p.unlink()
    orch.request_gate("T4")
    (e2.repo / "moved.txt").write_text("x", encoding="utf-8")
    git("add", "moved.txt", cwd=e2.repo)
    git("commit", "-q", "-m", "moved", cwd=e2.repo)                       # the base moves before the gate starts
    ev = finished(e2)
    assert ev["verdict"] == "invalidated" and "moved" in ev["reason"]


def test_the_gate_environment_is_hermetic_and_never_from_the_request(make_env, monkeypatch):
    make_env()
    monkeypatch.setenv("DCC_DATA_ROOT", "C:/live/data")
    monkeypatch.setenv("ADCC_ROLE", "principal")
    env = orch.gate_env()
    assert "DCC_DATA_ROOT" not in env and "ADCC_ROLE" not in env
    spec, why = orch.gate_spec({})
    assert why is None and spec["argv"][:3] == [orch.PY, "-m", "pytest"]
    assert orch.gate_spec({"merge_gate": {"argv": "rm -rf /"}})[0] is None        # no shell strings


def test_a_gate_waits_for_the_host_heavy_lane_and_then_runs(make_env, tmp_path, monkeypatch):
    """D144: gates never run concurrently on this host; a held host lane defers the gate, a free one runs it."""
    import hostlane
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = gate_env(make_env)
    assert hostlane.acquire(root, "gate run canonical", "full gate")[0]
    orch.request_gate("T9")
    for _ in range(4):
        orch.tick(orch.config())
    assert not e.events("gate_started") and not e.events("gate_finished")  # deferred, not failed
    hostlane.release(root, "gate run canonical")
    ev = finished(e)                                                      # legitimate path (D26)
    assert ev["verdict"] == "passed"
    e.wait_runners_gone()
    assert hostlane.holder(root) is None                                 # the runner released the lane


def test_a_gate_waiting_for_the_lane_is_visible_and_gives_up_with_the_reason(make_env, tmp_path, monkeypatch):
    """D144 (BUNDLE): a deferred gate never stalls silently: it shows that it waits, then gives up and says why."""
    import json
    import time
    import hostlane
    root = tmp_path / "data"
    root.mkdir()
    (root / "config.json").write_text(json.dumps({"gate_max_wait_min": 0.02}), encoding="utf-8")
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = gate_env(make_env)
    assert hostlane.acquire(root, "gate run canonical", "full gate")[0]
    try:
        orch.request_gate("T8")
        orch.tick(orch.config())
        waiting = list((root / "gates" / "waiting").glob("merge-*.json"))
        assert len(waiting) == 1
        w = json.loads(waiting[0].read_text(encoding="utf-8"))
        assert w["kind"] == "lane" and "gate run canonical" in w["reason"] and w["can_run_anyway"] is False
        time.sleep(1.5)
        orch.tick(orch.config())
        ev = finished(e)
        assert ev["verdict"] == "gave_up" and "host heavy lane" in ev["reason"] and "gate run canonical" in ev["reason"]
        assert not list((root / "gates" / "waiting").glob("*.json"))
        assert not e.events("gate_started")
    finally:
        hostlane.release(root, "gate run canonical")


def test_a_head_that_moved_during_the_run_invalidates_a_passing_suite():
    """D146: the verdict branch for a head that moved while the suite ran (unreached by the end-to-end tests)."""
    ok = {"head_before": "a" * 40, "head_after": "a" * 40, "tree_before": "clean", "tree_after": "clean",
          "exit_code": 0}
    assert orch._gate_verdict(ok)[0] == "passed"                          # legitimate path (D26)
    verdict, why = orch._gate_verdict({**ok, "head_after": "b" * 40})
    assert verdict == "invalidated" and "moved during the run" in why
    assert orch._gate_verdict({**ok, "exit_code": 1})[0] == "failed"
    assert orch._gate_verdict({**ok, "tree_after": "dirty:abc"})[0] == "invalidated"
