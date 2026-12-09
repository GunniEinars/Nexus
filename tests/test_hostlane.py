"""D144 (owner mandate BACKUP2, "TEST GATES"): gates never run concurrently on this host. The host heavy lane is
exclusive and reclaims a dead holder; a gate refuses while any NEXUS heavy lane is held; a worker cannot take a
project heavy lane while the host lane is held; and each legitimate path still works (D26)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import hostlane
import orch

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_the_host_lane_is_exclusive_and_released_by_its_holder(tmp_path):
    ok, why = hostlane.acquire(tmp_path, "gate run A", "full gate")
    assert ok and why is None
    ok, why = hostlane.acquire(tmp_path, "gate run B", "full gate")
    assert not ok and "gate run A" in why                                  # refused, and says by whom
    assert hostlane.release(tmp_path, "gate run B") is False               # only the holder releases
    assert hostlane.release(tmp_path, "gate run A") is True
    assert hostlane.acquire(tmp_path, "gate run B", "full gate")[0]        # legitimate path afterwards
    hostlane.release(tmp_path, "gate run B")


def test_a_lane_left_by_a_dead_process_is_reclaimed(tmp_path):
    f = hostlane.lock_path(tmp_path)
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"holder": "crashed gate", "pid": dead_pid(), "pid_start": 1}), encoding="utf-8")
    assert hostlane.holder(tmp_path) is None and not f.exists()
    assert hostlane.acquire(tmp_path, "gate run", "x")[0]
    hostlane.release(tmp_path, "gate run")


def test_a_held_project_heavy_lane_blocks_a_gate(tmp_path):
    lock = tmp_path / "projects" / "alpha" / "locks" / "HEAVY.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(f"T1 now cargo build\npid={os.getpid()} pid_start={orch.proc_start(os.getpid())}\n",
                    encoding="utf-8")
    ok, why = hostlane.acquire(tmp_path, "gate run", "x")
    assert not ok and "alpha" in why
    lock.write_text(f"T1 now cargo build\npid={dead_pid()} pid_start=1\n", encoding="utf-8")   # its holder is gone
    assert hostlane.acquire(tmp_path, "gate run", "x")[0]
    hostlane.release(tmp_path, "gate run")


def test_a_worker_heavy_lane_waits_while_the_host_lane_is_held(make_env, tmp_path, monkeypatch):
    make_env()
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    lock = orch.lane_file("heavy")
    assert hostlane.acquire(root, "gate run", "x")[0]
    assert orch.heavy_acquire("T1", "cargo build", os.getpid(), lock) is False
    hostlane.release(root, "gate run")
    assert orch.heavy_acquire("T1", "cargo build", os.getpid(), lock) is True     # legitimate path
    lock.unlink()


def _gate(root, repo, *extra):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(root)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), "gate", "run", "--repo", str(repo), *extra],
                          capture_output=True, text=True, env=env, timeout=300)


def _tiny_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")  # as the real repository (D146 clean tree)
    for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit",
                                             "-q", "-m", "init"]):
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    return repo


def test_a_gate_waits_for_a_held_lane_gives_up_with_the_reason_and_runs_when_it_is_free(tmp_path):
    root, repo = tmp_path / "data", _tiny_repo(tmp_path)
    root.mkdir()
    assert hostlane.acquire(root, "promote abc123", "promotion tests")[0]
    r = _gate(root, repo, "--only", "pytest", "--max-cpu", "100", "--max-wait-min", "0.03", "--poll-s", "0.3")
    assert r.returncode == 3, r.stderr
    out = json.loads(r.stdout)
    assert out["verdict"] == "gave_up" and "host heavy lane" in out["reason"] and "promote abc123" in out["reason"]
    assert not list((root / "gates" / "waiting").glob("*.json"))          # no stale "waiting" left for the app
    hostlane.release(root, "promote abc123")
    r = _gate(root, repo, "--only", "pytest", "--max-cpu", "100")          # legitimate path: serial, then released
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.loads(r.stdout)
    assert out["verdict"] == "passed" and [s["step"] for s in out["steps"]] == ["pytest"]
    assert out["head"] == out["head_after"] and out["tree_before"] == out["tree_after"] == "clean"
    assert hostlane.holder(root) is None
    assert (Path(out["output"]) / "gate.json").is_file()


def test_a_gate_waiting_on_a_busy_cpu_times_out_and_reports_why(tmp_path):
    root, repo = tmp_path / "data", _tiny_repo(tmp_path)
    root.mkdir()
    r = _gate(root, repo, "--only", "pytest", "--max-cpu", "-1", "--max-wait-min", "0.05", "--poll-s", "0.5")
    assert r.returncode == 3, r.stderr
    out = json.loads(r.stdout)
    assert out["verdict"] == "gave_up" and "CPU" in out["reason"] and out["waited_min"] >= 0.05
    assert not out["steps"] and hostlane.holder(root) is None               # nothing ran, nothing held


def _env(root, **kw):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    return {**env, "DCC_DATA_ROOT": str(root), **kw}


def test_the_owner_run_anyway_lets_a_cpu_waiting_gate_run_and_is_audited(tmp_path):
    root, repo = tmp_path / "data", _tiny_repo(tmp_path)
    root.mkdir()
    p = subprocess.Popen([sys.executable, str(SRC / "dcc.py"), "gate", "run", "--repo", str(repo), "--only", "pytest",
                          "--max-cpu", "-1", "--max-wait-min", "5", "--poll-s", "0.5"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=_env(root))
    try:
        deadline = time.time() + 60
        while time.time() < deadline:                                      # the app sees it waiting, and why
            st = json.loads(subprocess.run([sys.executable, str(SRC / "dcc.py"), "gate", "status"], capture_output=True,
                                           text=True, env=_env(root), timeout=60).stdout)
            if st["waiting"]:
                break
            time.sleep(0.5)
        w = st["waiting"][0]
        assert w["kind"] == "cpu" and w["can_run_anyway"] is True and "CPU" in w["reason"]
        assert st["max_wait_min"] == 30                                    # the default limit
        r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "gate", "run-anyway", "--reason", "agent"],
                           capture_output=True, text=True, env=_env(root, ADCC_ROLE="principal"), timeout=60)
        assert r.returncode != 0 and not (root / "gates" / "run-anyway.json").exists()   # owner only
        r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "gate", "run-anyway", "--reason", "owner: known load"],
                           capture_output=True, text=True, env=_env(root), timeout=60)
        assert r.returncode == 0, r.stderr
        out_s, err = p.communicate(timeout=180)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 0, out_s + err                                  # legitimate path (D26)
    out = json.loads(out_s)
    assert out["verdict"] == "passed" and out["override"]["reason"] == "owner: known load"
    audit = [json.loads(l) for l in (root / "gates" / "override-audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(audit) == 1 and audit[0]["by"] == "owner" and audit[0]["waiting"] == [f"gate run {repo.name}"]
    assert not (root / "gates" / "run-anyway.json").exists()                # one override, not a standing waiver


def test_a_gate_step_summary_is_its_count_line():
    """D144: the gate record shows each step's counts, not a trailing hint (found in the first serial gates)."""
    import dcc
    vitest = (b" Test Files  86 passed (86)\n      Tests  1047 passed | 1 skipped (1048)\n   Duration  186s\n\n"
              b"Environment  jsdom was created 85 times\n  at least ~100s faster with isolate: false\n")
    assert dcc.step_summary(vitest) == "Tests  1047 passed | 1 skipped (1048)"
    assert dcc.step_summary(b"....\n1882 passed in 1167.98s (0:19:27)\n") == "1882 passed in 1167.98s (0:19:27)"
    assert dcc.step_summary(b"x\ntest result: ok. 15 passed; 0 failed\n") == "test result: ok. 15 passed; 0 failed"
    assert dcc.step_summary(b"tsc printed nothing useful\n") == "tsc printed nothing useful"   # fallback: last line
    assert dcc.step_summary(b"") == ""


def test_an_ad_hoc_test_session_waits_while_another_process_holds_the_lane(tmp_path):
    """D146: an ad-hoc pytest session exits (code 4) while another process holds the host lane; a run started by the
    lane holder (NEXUS_IN_HOST_LANE=1) proceeds, and so does an ad-hoc run once the lane is free (D26)."""
    root = tmp_path / "data"
    root.mkdir()
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        assert hostlane.acquire(root, "gate run other", "full gate", pid=holder.pid)[0]
        one = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
               str(Path(__file__).resolve()) + "::test_a_gate_step_summary_is_its_count_line"]
        env = {k: v for k, v in os.environ.items() if k != "NEXUS_IN_HOST_LANE"}
        r = subprocess.run(one, capture_output=True, text=True, timeout=180, env={**env, "DCC_DATA_ROOT": str(root)})
        assert r.returncode == 4 and "host heavy lane is held by gate run other" in r.stdout + r.stderr
        r = subprocess.run(one, capture_output=True, text=True, timeout=180,
                           env={**env, "DCC_DATA_ROOT": str(root), "NEXUS_IN_HOST_LANE": "1"})
        assert r.returncode == 0, r.stdout[-500:]
    finally:
        holder.kill()
        holder.wait()
    r = subprocess.run(one, capture_output=True, text=True, timeout=180, env={**env, "DCC_DATA_ROOT": str(root)})
    assert r.returncode == 0, r.stdout[-500:]                              # the holder is gone: reclaimed, runs


# D149 (owner mandate LOADGATE): gates make progress on a busy machine without hiding real failures --------------

def test_the_load_picks_fewer_workers_and_longer_budgets():
    import dcc
    assert dcc.load_profile(20)["tier"] == "normal" and dcc.load_profile(20)["vitest_workers"] == 6
    busy, heavy = dcc.load_profile(70), dcc.load_profile(95)
    assert busy["tier"] == "busy" and busy["vitest_workers"] == 3 and busy["test_timeout_ms"] == 30000
    assert heavy["tier"] == "heavy" and heavy["vitest_workers"] == 2 and heavy["hook_timeout_ms"] == 90000
    assert dcc.load_profile(None)["tier"] == "busy"                       # unknown load: the safe middle


def test_failing_tests_are_identified_for_the_isolated_rerun():
    import dcc
    out = ("..F.\n=== short test summary info ===\nFAILED tests/test_a.py::test_x - AssertionError: boom\n"
           "ERROR tests/test_b.py::test_y\nFAILED tests/test_a.py::test_x - again\n2 failed")
    assert dcc.pytest_failures(out) == ["tests/test_a.py::test_x", "tests/test_b.py::test_y"]
    assert dcc.pytest_failures("ERROR collecting tests/test_c.py\n1 error") == []   # unidentifiable: no rerun
    report = {"testResults": [{"name": "C:/r/src/a.test.ts", "status": "passed", "assertionResults": []},
                              {"name": "C:/r/src/b.test.ts", "status": "failed", "assertionResults": []}]}
    files = ["C:/r/src/a.test.ts", "C:/r/src/b.test.ts", "C:/r/src/c.test.tsx"]
    assert dcc.vitest_failures(report, files) == ["C:/r/src/b.test.ts", "C:/r/src/c.test.tsx"]   # c never reported
    assert dcc.vitest_failures(None, files) is None


def _repo_with(tmp_path, body: str) -> Path:
    repo = tmp_path / "r2"
    repo.mkdir()
    (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    (repo / "test_t.py").write_text(body, encoding="utf-8")
    for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit",
                                             "-q", "-m", "init"]):
        subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    return repo


def test_a_test_that_fails_once_passes_after_an_isolated_rerun_and_is_reported_load_related(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    marker = (tmp_path / "first-run-done").as_posix()
    repo = _repo_with(tmp_path, "import os\n\ndef test_steady():\n    assert True\n\n"
                                "def test_flaky():\n"
                                f"    if not os.path.exists({marker!r}):\n"
                                f"        open({marker!r}, 'w').close()\n"
                                "        assert False, 'starved'\n")
    r = _gate(root, repo, "--only", "pytest")
    assert r.returncode == 0, r.stdout[-800:]
    out = json.loads(r.stdout)
    step = out["steps"][0]
    assert out["verdict"] == "passed" and step["exit_code_first_run"] != 0 and step["exit_code"] == 0
    assert step["isolated_rerun"]["tests"] == ["test_t.py::test_flaky"] and step["isolated_rerun"]["exit_code"] == 0
    assert [x["test"] for x in out["load_related"]] == ["test_t.py::test_flaky"]
    assert out["load"]["profile"]["tier"] in ("normal", "busy", "heavy") and "cpu_percent_at_start" in out["load"]
    assert "load" in step and "settings" in step                           # the settings and load actually used


def test_a_test_that_fails_again_in_isolation_is_a_real_failure(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    repo = _repo_with(tmp_path, "def test_broken():\n    assert 1 == 2\n")
    r = _gate(root, repo, "--only", "pytest")
    assert r.returncode == 1
    out = json.loads(r.stdout)
    step = out["steps"][0]
    assert out["verdict"] == "failed" and step["verdict"].startswith("real failure (failed again in isolation)")
    assert step["isolated_rerun"]["exit_code"] != 0 and out["load_related"] == []


# G26 (owner mandate M1ACC 2): a sandbox run (a full Gradle build, say) takes the host heavy lane, so it never runs
# alongside a gate; `dcc orch <project> sandbox` gives the project CLI the data root it needs for that.

def _sandbox_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("NEXUS_IN_HOST_LANE", raising=False)
    monkeypatch.setattr(orch, "project_id", lambda: "p")


def test_a_sandbox_runs_inside_the_host_lane_and_releases_it(tmp_path, monkeypatch):
    _sandbox_setup(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(orch, "_sandbox_run", lambda ref, argv, t: seen.append(
        ((hostlane.holder(tmp_path) or {}).get("holder"), os.environ.get("NEXUS_IN_HOST_LANE"))) or 0)
    assert orch.sandbox_run("T1", ["gradle.bat"]) == 0
    assert seen == [("sandbox p T1", "1")]
    assert hostlane.holder(tmp_path) is None and "NEXUS_IN_HOST_LANE" not in os.environ


def test_a_sandbox_waits_while_a_gate_holds_the_host_lane(tmp_path, monkeypatch):
    _sandbox_setup(tmp_path, monkeypatch)
    assert hostlane.acquire(tmp_path, "gate run X", "full gate")[0]
    waits, ran = [], []

    def sleep(_s):
        waits.append(_s)
        hostlane.release(tmp_path, "gate run X")                           # the gate finishes

    monkeypatch.setattr(orch.time, "sleep", sleep)
    monkeypatch.setattr(orch, "_sandbox_run", lambda ref, argv, t: ran.append(len(waits)) or 0)
    assert orch.sandbox_run("T1", ["gradle.bat"]) == 0
    assert ran == [1]                                                      # ran only after the gate let go


def test_dcc_orch_gives_the_project_cli_the_data_root(tmp_path, monkeypatch):
    sys.path.insert(0, str(SRC))
    import dcc
    monkeypatch.delenv("DCC_DATA_ROOT", raising=False)             # the owner's shell: dcc falls back to ~/.dcc
    monkeypatch.setattr(dcc, "data_root", lambda: tmp_path)
    monkeypatch.setattr(dcc, "load_project", lambda pid: {})
    monkeypatch.setattr(dcc, "supervisor_info", lambda pid: {"launch": {"runtime_dir": str(tmp_path / "rt")}})
    seen = {}
    monkeypatch.setattr(dcc.subprocess, "run", lambda argv, env=None, **k: seen.update(env=env)
                        or subprocess.CompletedProcess(argv, 0))
    assert dcc.run_orch("p", ["sandbox", "T1", "--", "gradle.bat"]) == 0
    assert seen["env"]["DCC_DATA_ROOT"] == str(tmp_path)
