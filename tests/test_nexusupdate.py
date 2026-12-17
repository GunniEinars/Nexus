"""CP4 (READY R6): Update NEXUS and Roll back. The order of the steps, "nothing changes before promote", one update
at a time, an honest status after a crash, and gate evidence that only a full, clean, passing gate of exactly the
commit can provide. The real steps (build, promote, restart) are injected; these tests never build or promote."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import nexusupdate as nu

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
C = "a" * 40


def steps(calls, fail=None, skip=None, crash=None):
    def mk(name):
        def f(ctx):
            calls.append(name)
            if name == fail:
                raise nu.StepFailed(f"{name} broke")
            if name == skip:
                raise nu.Skipped(f"{name} not needed")
            if name == crash:
                raise RuntimeError("boom")
            return f"{name} ok"
        return f
    return nu.Steps(**{n: mk(n) for n, _ in nu.UPDATE_STEPS})


def test_an_update_runs_every_step_in_order_and_reports_success(tmp_path):
    calls = []
    st = nu.run(tmp_path, "update", steps(calls))
    assert calls == [n for n, _ in nu.UPDATE_STEPS]
    assert st["state"] == "succeeded" and "updated" in st["message"]
    assert all(s["state"] == "done" for s in st["steps"])
    assert nu.read_status(tmp_path)["state"] == "succeeded"                  # what GET /v1/update serves
    assert not (tmp_path / "update" / "lock").exists()                       # released


def test_a_failure_before_promote_changes_nothing_and_stops(tmp_path):
    calls = []
    st = nu.run(tmp_path, "update", steps(calls, fail="gate"))
    assert calls == ["check", "gate"]                                        # promote never ran
    assert st["state"] == "failed" and "Nothing was changed" in st["message"]
    by = {s["name"]: s for s in st["steps"]}
    assert by["gate"]["state"] == "failed" and by["gate"]["detail"] == "gate broke"
    assert by["promote"]["state"] == "skipped"


def test_a_failure_after_the_switch_points_to_rollback(tmp_path):
    st = nu.run(tmp_path, "update", steps([], fail="restart"))
    assert st["state"] == "failed" and "Roll back" in st["message"] and "Nothing was changed" not in st["message"]


def test_a_skipped_step_is_shown_and_the_update_continues(tmp_path):
    calls = []
    st = nu.run(tmp_path, "update", steps(calls, skip="build_app"))
    assert st["state"] == "succeeded" and "install_app" in calls
    assert {s["name"]: s["state"] for s in st["steps"]}["build_app"] == "skipped"


def test_an_unexpected_crash_is_a_failed_step_not_a_silent_exit(tmp_path):
    st = nu.run(tmp_path, "update", steps([], crash="snapshot"))
    by = {s["name"]: s for s in st["steps"]}
    assert st["state"] == "failed" and "RuntimeError" in by["snapshot"]["detail"]
    assert "Nothing was changed" in st["message"]


def test_rollback_runs_its_own_steps(tmp_path):
    calls = []
    st = nu.run(tmp_path, "rollback", steps(calls))
    assert calls == [n for n, _ in nu.ROLLBACK_STEPS] and "rolled back" in st["message"]


def test_one_update_at_a_time(tmp_path):
    (tmp_path / "update").mkdir()
    (tmp_path / "update" / "lock").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")  # a live holder
    calls = []
    st = nu.run(tmp_path, "update", steps(calls))
    assert calls == [] and st.get("refused")
    assert (tmp_path / "update" / "lock").exists()                           # someone else's lock is left alone


def _dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_a_lock_left_by_a_dead_updater_is_reclaimed(tmp_path):
    (tmp_path / "update").mkdir()
    (tmp_path / "update" / "lock").write_text(json.dumps({"pid": _dead_pid()}), encoding="utf-8")
    assert nu.run(tmp_path, "update", steps([]))["state"] == "succeeded"


def test_an_updater_that_died_mid_way_is_not_shown_as_running(tmp_path):
    (tmp_path / "update").mkdir()
    st = {"state": "running", "action": "update", "steps": [
        {"name": "check", "label": "x", "state": "done", "detail": None},
        {"name": "gate", "label": "y", "state": "running", "detail": None}]}
    (tmp_path / "update" / "status.json").write_text(json.dumps(st), encoding="utf-8")
    (tmp_path / "update" / "lock").write_text(json.dumps({"pid": _dead_pid()}), encoding="utf-8")
    got = nu.read_status(tmp_path)
    assert got["state"] == "failed" and "Nothing was changed" in got["message"]
    st["steps"][1] = {"name": "build_app", "label": "z", "state": "running", "detail": None}
    (tmp_path / "update" / "status.json").write_text(json.dumps(st), encoding="utf-8")
    assert "Roll back" in nu.read_status(tmp_path)["message"]


def _gate(root, commit, **over):
    rec = {"verdict": "passed", "head": commit, "tree_before": "clean", "tree_after": "clean", "ended": "2026-12-09T19:26:00+00:00",
           "suite_mode": "promotion", "steps": [{"step": s, "exit_code": 0} for s in ("pytest", "tsc", "vitest", "cargo")]}
    rec.update(over)
    d = root / "gates" / f"20261209T191129+0000-{commit[:12]}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "gate.json").write_text(json.dumps(rec), encoding="utf-8")
    return d


def test_only_a_full_clean_passing_gate_of_exactly_that_commit_is_evidence(tmp_path):
    _gate(tmp_path, C)
    assert nu.gate_evidence(tmp_path, C)["head"] == C                        # the legitimate path (D26)
    assert nu.gate_evidence(tmp_path, "b" * 40) is None
    for bad in ({"verdict": "failed"}, {"tree_before": "dirty"}, {"tree_after": "dirty"}, {"head": "a" * 39 + "b"},
                {"steps": [{"step": "pytest", "exit_code": 0}]},
                {"steps": [{"step": s, "exit_code": 0} for s in ("pytest", "tsc", "vitest")] + [{"step": "cargo", "skipped": "x"}]},
                # D203: pytest not run as the promotion runs it (older gate code), or green only after a rerun
                {"suite_mode": None},
                {"steps": [{"step": "pytest", "exit_code": 0, "exit_code_first_run": 1}]
                 + [{"step": s, "exit_code": 0} for s in ("tsc", "vitest", "cargo")]}):
        root = tmp_path / str(len(list(tmp_path.iterdir())))
        _gate(root, C, **bad)
        assert nu.gate_evidence(root, C) is None, bad


def test_rollback_goes_to_the_last_successful_other_runtime():
    recs = [{"runtime": "r1"}, {"runtime": "r2"}, {"runtime": "r3", "promoted": False}, {"runtime": "r4"}]
    assert nu.previous_runtime(recs, "r4")["runtime"] == "r2"
    assert nu.previous_runtime([{"runtime": "r4"}], "r4") is None


def test_version_labels_never_show_ids():
    label = nu.version_label("2026-12-09T18:24:43+00:00", "G26 test: reproduce the owner's shell " + "x" * 80)
    assert label.startswith("9 Dec ") and "reproduce the owner" in label and label.endswith("...")
    assert "\n" not in nu.version_label(None, "a\nb") and nu.version_label(None, None) == "unnamed version"


def test_dry_run_lists_the_steps_without_doing_anything(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(tmp_path)
    for op, plan in (("update", nu.UPDATE_STEPS), ("rollback", nu.ROLLBACK_STEPS)):
        r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "runtime", op, "--dry-run"], capture_output=True,
                           text=True, env=env, timeout=60)
        assert r.returncode == 0, r.stderr
        assert json.loads(r.stdout)["steps"] == [n for n, _ in plan]
    assert not (tmp_path / "update").exists()


def test_a_worker_cannot_start_an_update(tmp_path):
    env = {**os.environ, "DCC_DATA_ROOT": str(tmp_path), "ADCC_ROLE": "worker", "ADCC_TASK_ID": "T1"}
    r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "runtime", "update"], capture_output=True, text=True,
                       env=env, timeout=60)
    assert r.returncode != 0 and not (tmp_path / "update" / "status.json").exists()


# D157 (owner rule APPSMOKE): an update is done only when the installed app opens and works; otherwise it rolls back
# app and runtime by itself and says so in plain words.
def _dcc():
    sys.path.insert(0, str(SRC))
    import dcc
    return dcc


def test_a_failed_app_start_check_rolls_the_update_back_by_itself(tmp_path, monkeypatch):
    dcc = _dcc()
    import appinstall
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    calls = []
    monkeypatch.setattr(appinstall, "smoke", lambda root, **k: (False, "the app closed by itself after 1 s"))
    monkeypatch.setattr(appinstall, "current", lambda root: {"version": "b" * 12, "previous": "a" * 12})
    monkeypatch.setattr(appinstall, "select", lambda root, v: calls.append(("select", v)))
    monkeypatch.setattr(appinstall, "ensure_shortcuts", lambda root, dirs=None: calls.append(("shortcuts",)))
    monkeypatch.setattr(dcc, "runtime_promote", lambda rid, skip: calls.append(("promote", rid, bool(skip))))
    monkeypatch.setattr(dcc, "_restart_services", lambda ctx: calls.append(("restart",)))
    steps = dcc.update_steps("update")
    with pytest.raises(nu.StepFailed) as e:
        steps.verify_app({"from_runtime": "r1old"})
    assert ("select", "a" * 12) in calls and ("promote", "r1old", True) in calls and ("restart",) in calls
    assert "did not start correctly" in str(e.value) and "Rolled back automatically" in str(e.value)


def test_a_passing_app_start_check_completes_the_update(tmp_path, monkeypatch):
    dcc = _dcc()
    import appinstall
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(appinstall, "smoke", lambda root, **k: (True, "opened ... closed cleanly"))
    monkeypatch.setattr(dcc, "runtime_promote", lambda *a: pytest.fail("no rollback on success"))
    assert dcc.update_steps("update").verify_app({"from_runtime": "r1old"}) == "opened ... closed cleanly"


def test_the_start_check_failure_is_the_owners_message(tmp_path):
    calls = []
    st = nu.run(tmp_path, "update", steps(calls, fail="verify_app"))
    assert st["state"] == "failed" and st["message"] == "verify_app broke"
    assert calls[-1] == "verify_app"


# App audit #7: Update NEXUS offers an update only when commits since the running version change the runtime or app.
def test_a_docs_only_commit_is_not_offered_as_an_update(tmp_path):
    from conftest import git
    repo = tmp_path / "src-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "docs").mkdir()
    git("init", "-q", "-b", "main", str(repo))
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "-A", cwd=repo)
    git("-c", "user.name=o", "-c", "user.email=o@x.invalid", "commit", "-q", "-m", "code", cwd=repo)
    cur = git("rev-parse", "HEAD", cwd=repo).strip()
    root = tmp_path / "data"
    (root / "runtime").mkdir(parents=True)
    (root / "runtime" / "current.json").write_text(json.dumps({"runtime": cur[:12]}), encoding="utf-8")
    (root / "config.json").write_text(json.dumps({"nexus_source": str(repo)}), encoding="utf-8")
    (repo / "docs" / "n.md").write_text("notes\n", encoding="utf-8")
    git("add", "-A", cwd=repo)
    git("-c", "user.name=o", "-c", "user.email=o@x.invalid", "commit", "-q", "-m", "docs only", cwd=repo)
    assert nu.info(root)["available"] is None                     # nothing to update
    (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    git("add", "-A", cwd=repo)
    git("-c", "user.name=o", "-c", "user.email=o@x.invalid", "commit", "-q", "-m", "real change", cwd=repo)
    assert "real change" in nu.info(root)["available"]["label"]   # the legitimate path (D26)


def test_a_refused_promotion_changed_nothing(tmp_path):
    """promote switches versions in one atomic write at its end; a refusal (e.g. the host lane busy) is not 'after the
    switch' (found 2026-12-10)."""
    st = nu.run(tmp_path, "update", steps([], fail="promote"))
    assert st["state"] == "failed" and "Nothing was changed" in st["message"] and "Roll back" not in st["message"]


def test_the_status_write_survives_a_reader_holding_the_file(tmp_path, monkeypatch):
    """15 Dec gate: the app polls status.json during an update; on Windows a reader's handle makes the rename fail
    for a moment (WinError 5). The write retries instead of failing the update step."""
    real, calls = os.replace, []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) <= 3:
            raise PermissionError(5, "Access is denied")
        return real(src, dst)
    monkeypatch.setattr(nu.os, "replace", flaky)
    monkeypatch.setattr(nu.time, "sleep", lambda s: None)
    nu._write(tmp_path, {"state": "running", "steps": []})
    assert len(calls) == 4 and json.loads(nu.status_path(tmp_path).read_text(encoding="utf-8"))["state"] == "running"
