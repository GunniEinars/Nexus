"""CP1 (owner mandates READY, READY2): the "ready for daily use" scenarios as automated acceptance tests, driven
through the same local API and launcher (`dcc`) commands the desktop app uses, with stub providers.

A scenario that works today is a required test. A scenario that cannot pass yet is a STRICT expected failure
(`xfail(strict=True)`): it fails now for the stated reason, and the gate turns red the moment it starts passing, so it
is promoted to a required test in the same change that makes it work. READY_PLAN §1 lists R1-R15."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import credit
import orch
from conftest import git
from test_api import get, post, served  # noqa: F401 - fixture

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
NOT_YET = "not built yet (READY_PLAN critical path); promote to a required test when it passes"


def dcc(root: Path, *args, **env_extra) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env.update(DCC_DATA_ROOT=str(root), **env_extra)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), *args], capture_output=True, text=True, env=env,
                          timeout=180)


def new_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git("init", "-q", "-b", "main", str(path))
    (path / "README.md").write_text("owner project\n", encoding="utf-8")
    git("add", "README.md", cwd=path)
    git("-c", "user.name=owner", "-c", "user.email=o@example.invalid", "commit", "-q", "-m", "init", cwd=path)
    return path


# R1 -------------------------------------------------------------------------------------------------------------

def test_r1_register_a_local_repository_with_workers_at_low(tmp_path):
    root, repo = tmp_path / "data", new_repo(tmp_path / "owner-repo")
    r = dcc(root, "project", "init", "--id", "ownerp", "--repo", str(repo), "--worker-model", "deepseek/deepseek-flash",
            "--architect-model", "opus", "--worker-command", "w.exe", "--architect-command", "a.exe")
    assert r.returncode == 0, r.stderr
    cfg = json.loads((root / "projects" / "ownerp" / "command_center.json").read_text(encoding="utf-8"))
    assert cfg["runtime"]["security_profile"] == "restricted-workers"            # Low by default (D150)


@pytest.mark.xfail(strict=True, reason=NOT_YET + " (H1.3: clone from a URL)")
def test_r1_register_by_cloning_a_url(tmp_path):
    root, origin = tmp_path / "data", new_repo(tmp_path / "remote-origin")
    r = dcc(root, "project", "init", "--id", "cloned", "--clone-url", origin.as_uri(), "--worker-model",
            "deepseek/deepseek-flash", "--architect-model", "opus", "--worker-command", "w.exe",
            "--architect-command", "a.exe")
    assert r.returncode == 0 and (root / "projects" / "cloned" / "command_center.json").is_file(), r.stderr


@pytest.mark.xfail(strict=True, reason=NOT_YET + " (H1.3: integration branch, build/test commands, Git state)")
def test_r1_configuration_and_git_state_in_the_app(served):  # noqa: F811
    srv, s, state = served
    snap = get(srv, "/v1/projects/proj/snapshot")[1]
    assert snap["git"]["integration_branch"] == "nexus/integration"
    assert {"branch", "dirty", "remote", "ahead", "behind"} <= set(snap["git"])
    assert "build_command" in snap and "test_command" in snap


# R2, R3 -----------------------------------------------------------------------------------------------------------

def owner_action(root: Path, action: str, args: dict, project: str = "proj") -> dict:
    """The app's owner action, exactly as the desktop launcher sends it: JSON on the launcher's standard input."""
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(root)
    r = subprocess.run([sys.executable, str(SRC / "dcc.py"), "owner-action"], capture_output=True, text=True, env=env,
                       timeout=180, input=json.dumps({"action": action, "project_id": project, "args": args}))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def integration_project(state: Path, *, owner_edit: bool = False) -> Path:
    """The served project with NEXUS's work on `nexus/integration` and (optionally) the owner's own commit on main
    touching the same file, plus a bare remote as main's upstream."""
    repo = Path(json.loads((state.parent / "command_center.json").read_text(encoding="utf-8"))["repo"])
    gid = ["-c", "user.name=owner", "-c", "user.email=o@example.invalid"]
    remote = repo.parent / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(remote))
    git("remote", "add", "origin", str(remote), cwd=repo)
    git("push", "-q", "-u", "origin", "main", cwd=repo)
    git("checkout", "-q", "-b", "nexus/integration", cwd=repo)
    (repo / "README.md").write_text("improved by NEXUS\n", encoding="utf-8")
    git(*gid, "commit", "-q", "-am", "NEXUS work", cwd=repo)
    git("checkout", "-q", "main", cwd=repo)
    if owner_edit:
        (repo / "README.md").write_text("the owner's own edit\n", encoding="utf-8")
        git(*gid, "commit", "-q", "-am", "owner work", cwd=repo)
    for name in ("command_center.json", "project.json"):
        f = state.parent / name
        d = json.loads(f.read_text(encoding="utf-8"))
        d["base_branch"] = "nexus/integration"
        f.write_text(json.dumps(d), encoding="utf-8")
    return repo


def test_r2_owner_reviews_the_diff_merges_locally_and_pushes_main(served):  # noqa: F811
    """R2 (merge part, D171): the diff is shown, the owner's merge lands on local main, Push sends main to its own
    upstream only (the app asks for confirmation before both: MergePanel tests)."""
    srv, s, state = served
    root = state.parent.parent.parent
    repo = integration_project(state)
    ms = get(srv, "/v1/projects/proj/merge-status")[1]
    assert ms["can_merge"] is True and ms["ahead"] == 1
    diff = get(srv, "/v1/projects/proj/integration-diff")[1]
    assert [f["path"] for f in diff["files"]] == ["README.md"] and "+improved by NEXUS" in diff["files"][0]["patch"]
    r = owner_action(root, "merge_integration", {})
    assert r["ok"] is True, r
    assert (repo / "README.md").read_text(encoding="utf-8") == "improved by NEXUS\n"
    r = owner_action(root, "push_main", {})
    assert r["ok"] is True and r["details"]["remote"] == "origin", r
    remote_main = subprocess.run(["git", "-C", str(repo.parent / "remote.git"), "rev-parse", "main"],
                                 capture_output=True, text=True).stdout.strip()
    assert remote_main == subprocess.run(["git", "-C", str(repo), "rev-parse", "main"], capture_output=True,
                                         text=True).stdout.strip()
    audit = (root / "owner-actions.jsonl").read_text(encoding="utf-8")
    assert '"merge_integration"' in audit and '"push_main"' in audit


@pytest.mark.xfail(strict=True, reason=NOT_YET + " (H1.4: reject with a note, rework)")
def test_r3_a_rejection_with_a_note_reaches_the_principal(served):  # noqa: F811
    srv, s, state = served
    code, body = post(srv, "/v1/projects/proj/commands",
                      {"command_id": "desktop-reject-0001", "kind": "owner_reject",
                       "args": {"task": "T1", "note": "keep the old export name"}})
    assert code == 202, body


# R4 (works today) -------------------------------------------------------------------------------------------------

def test_r4_pause_all_autonomy_holds_and_resume_restores(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env()
    assert dcc(root, "autonomy", "pause", "--reason", "scenario R4").returncode == 0     # the app's launcher command
    e.add(e.task("S4", "done"))
    for _ in range(4):
        orch.tick(orch.config())
    assert e.state_of("S4") == "READY"
    assert dcc(root, "autonomy", "resume").returncode == 0
    e.drive(lambda: e.state_of("S4") == "WORKER_DONE")
    e.wait_runners_gone()


# R5 (works today) -------------------------------------------------------------------------------------------------

def test_r5_out_of_credit_alert_and_one_action_resume(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env(runtime={"max_workers": 1})
    e.add(e.task("S5", "nocredit", model="deepseek/deepseek-flash"))
    e.drive(lambda: e.state_of("S5") == "HOLD")
    holds = json.loads(dcc(root, "provider", "holds").stdout)["holds"]
    assert holds and holds[0]["message"] == "DeepSeek credit exhausted: top up to continue"
    assert dcc(root, "provider", "resume", "deepseek", "--reason", "topped up").returncode == 0
    assert credit.hold(root, "deepseek") is None
    e.wait_runners_gone()


# R6 ---------------------------------------------------------------------------------------------------------------

def test_r6_update_nexus_from_the_app_without_ids(served, tmp_path):  # noqa: F811
    """CP4: the app's Update panel reads GET /v1/update (labels, never ids) and starts the launcher's
    `runtime update`; a failure before the switch changes nothing (the real run is CP8 evidence)."""
    import nexusupdate as nu
    srv, s, state = served
    info = get(srv, "/v1/update")[1]
    assert {"state", "steps", "current", "available", "rollback_to", "message"} <= set(info)
    r = dcc(tmp_path / "data", "runtime", "update", "--dry-run")
    assert r.returncode == 0 and json.loads(r.stdout)["steps"][:4] == ["check", "gate", "snapshot", "promote"]
    calls = []

    def step(name):
        def f(ctx):
            calls.append(name)
            if name == "gate":
                raise nu.StepFailed("The tests did not pass.")
        return f
    out = nu.run(tmp_path, "update", nu.Steps(**{n: step(n) for n, _ in nu.UPDATE_STEPS}))
    assert calls == ["check", "gate"] and "Nothing was changed" in out["message"]
    assert not any(c in json.dumps(out) for c in ("runtime/", "a" * 12))


# R13, R14, R15 ----------------------------------------------------------------------------------------------------

def test_r13_owner_work_on_main_is_detected_before_approval(served):  # noqa: F811
    """R13: the owner's own commit on main conflicting with NEXUS's work is shown in plain words and the merge is
    refused; main keeps the owner's version (never a silent overwrite)."""
    srv, s, state = served
    root = state.parent.parent.parent
    repo = integration_project(state, owner_edit=True)
    ms = get(srv, "/v1/projects/proj/merge-status")[1]
    assert ms["can_merge"] is False and ms["conflicts"] == ["README.md"] and ms["behind"] == 1
    assert "changed both on main and by NEXUS" in ms["problem"]
    r = owner_action(root, "merge_integration", {})
    assert r["ok"] is False and r["details"]["conflicts"] == ["README.md"]
    assert (repo / "README.md").read_text(encoding="utf-8") == "the owner's own edit\n"


@pytest.mark.xfail(strict=True, reason=NOT_YET + " (R14: sleep or network loss mid-run is shown and parked cleanly)")
def test_r14_sleep_or_network_loss_parks_with_the_reason_shown(make_env):
    make_env()
    assert hasattr(orch, "host_resume_check")


def test_r15_a_claude_usage_limit_parks_the_principal_and_it_resumes(make_env, tmp_path, monkeypatch):
    """D159: a limit is a normal state: parked with the reset time and an owner alert, pending work kept, resumed by
    itself after the reset (stub principal reporting a limit once)."""
    import alerts
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    monkeypatch.setenv("ADCC_STUB_ARCH_LIMIT_ONCE", str(tmp_path / "limited.flag"))
    e = make_env(runtime={"auto_architect": True, "principal_limit_jitter_s": 0})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    orch.emit("supervisor_error", "ARCHITECT", error="scenario R15")
    e.drive(lambda: (e.state / "PRINCIPAL_LIMIT").exists(), timeout=60)
    assert any(a["id"].startswith("claude-limit-") for a in alerts.active(root))
    e.drive(lambda: bool(e.events("principal_limit_resumed")), timeout=60)
    assert not (e.state / "PRINCIPAL_LIMIT").exists()
    e.wait_runners_gone()


# R12 (works today) ------------------------------------------------------------------------------------------------

def test_r12_owner_alerts_are_served_to_the_app_and_clear(served):  # noqa: F811
    import alerts
    srv, s, state = served
    root = state.parent.parent.parent
    alerts.raise_alert(root, "protected-list", "The protected-locations list cannot be read (scenario R12).")
    assert [a["id"] for a in get(srv, "/v1/alerts")[1]["alerts"]] == ["protected-list"]
    alerts.clear(root, "protected-list")
    assert get(srv, "/v1/alerts")[1]["alerts"] == []


# READY2 A (works today) -------------------------------------------------------------------------------------------

def test_ra_a_mission_from_the_app_is_answered_by_the_headless_principal(make_env):
    """No interactive Claude Code session: the owner's mission goes in as the app sends it (an `owner_message` command
    in mission mode), and NEXUS starts the headless principal (the stub here) itself, which answers it."""
    import time
    from test_authority_commands import SQLITE, cmd, store_of
    e = make_env(extra=SQLITE, runtime={"auto_architect": True, "architect_stream_input": True})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    r, out = cmd(e, "owner_message", {"text": "Mission: add a timestamped export.", "mode": "mission"}, cid="c-ra-1")
    assert r.returncode == 0 and out["state"] == "accepted", r.stderr
    e.drive(lambda: (e.state / "architect-activations.json").exists())
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    s = store_of(e)
    try:
        m = s.owner_messages()[0]
        assert m["state"] == "answered" and m["activation"], m
        assert [x["run_id"][:5] for x in s.runs() if x["role"] == "principal"] == ["arch-"]   # started by NEXUS
    finally:
        s.close()


# R11, R16 (VISION) ------------------------------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason=NOT_YET + " (R11/CP15: a stuck worker is detected, shown and cancelled)")
def test_r11_a_stuck_worker_is_detected_with_its_reason(make_env):
    """A RUNNING worker with no output and no CPU activity for 45 min must be reported as stalled with its reason
    (and a cancel recommendation), not counted as "acting". D174 alone treats any running worker as acting, so this
    stays an expected failure until the worker stall policy (N63 + process activity, N10) is wired (14 Dec: the old
    stub only checked that a function named stall_check existed, which D174 happened to add)."""
    import time as _t
    make_env()
    tasks = {"W1": {"state": "RUNNING", "depends_on": [], "write_scope": ["a.py"]}}
    res = orch.stall_check(tasks, orch.config(), now_epoch=_t.time() + 45 * 60)
    assert res and any(b.get("waits_for") == "worker stalled" for b in res["blockers"])


@pytest.mark.xfail(strict=True, reason=NOT_YET + " (R16/CP14: an overnight goal ends in a morning report)")
def test_r16_an_overnight_goal_ends_in_a_morning_report(served):  # noqa: F811
    srv, s, state = served
    code, body = get(srv, "/v1/projects/proj/morning-report")
    assert code == 200 and {"done", "rejected", "parked", "usage"} <= set(body)
