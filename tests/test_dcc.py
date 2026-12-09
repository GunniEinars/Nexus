"""DCC activation (dcc.py): project registration, runtime snapshots/promotion, supervisor lifecycle.

Stub worker only (no Kilo, no Claude). Every supervisor a test starts is stopped through STOP and exits by
itself; nothing is terminated.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import pytest

import dcc
from conftest import ROOT, STUBS, git

GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]


@pytest.fixture
def droot(tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.delenv("ADCC_TASK_ID", raising=False)
    monkeypatch.delenv("ADCC_ROLE", raising=False)  # hermetic when run by a managed principal
    return tmp_path / "data"


def make_repo(path: Path, text="synthetic\n") -> Path:
    path.mkdir(parents=True)
    git("init", "-q", "-b", "main", str(path))
    (path / "README.md").write_text(text, encoding="utf-8")
    git("add", "README.md", cwd=path)
    git(*GIT_ID, "commit", "-q", "-m", "initial", cwd=path)
    return path


def init(pid: str, repo: Path, *extra: str) -> int:
    return dcc.main(["project", "init", "--id", pid, "--repo", str(repo), "--worker-model", "stub/model",
                     "--architect-model", "stub-architect", "--worker-command", "w.exe",
                     "--architect-command", "a.exe", *extra])


def test_project_init_idempotent_and_conflicts(droot, tmp_path, capsys):
    a = make_repo(tmp_path / "a")
    b = make_repo(tmp_path / "b")
    assert init("alpha", a) == 0
    pdir = droot / "projects" / "alpha"
    proj = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
    assert proj["repo"] == str(a.resolve()) and proj["base_branch"] == "main" and len(proj["root_commit"]) == 40
    cfg = json.loads((pdir / "command_center.json").read_text(encoding="utf-8"))
    assert cfg["worktree_parent"] == "worktrees" and cfg["runtime"]["auto_architect"] is False
    assert "{PROJECT_NAME}" not in (pdir / "state" / "prompts" / "_preamble.md").read_text(encoding="utf-8")
    assert "{ID}" in (pdir / "state" / "prompts" / "_preamble.md").read_text(encoding="utf-8")  # per-task field
    assert '"tests": [{"command"' in (pdir / "state" / "prompts" / "_preamble.md").read_text(encoding="utf-8")  # D41 receipts
    # owner edits survive a repeated activation
    cfg["runtime"]["max_workers"] = 9
    (pdir / "command_center.json").write_text(json.dumps(cfg), encoding="utf-8")
    assert init("alpha", a) == 0
    assert json.loads((pdir / "command_center.json").read_text(encoding="utf-8"))["runtime"]["max_workers"] == 9
    with pytest.raises(SystemExit, match="already registered as project 'alpha'"):
        init("beta", a)                      # same repository, other id
    with pytest.raises(SystemExit, match="already registered for"):
        init("alpha", b)                     # same id, other repository
    with pytest.raises(SystemExit, match="not a git repository"):
        init("gamma", tmp_path)
    with pytest.raises(SystemExit, match="project id"):
        init("Bad_Id", b)
    # never writes into the managed repository
    assert git("status", "--porcelain", cwd=a) == ""


def test_refuses_inside_managed_worker(droot, tmp_path, monkeypatch):
    a = make_repo(tmp_path / "a")
    monkeypatch.setenv("ADCC_TASK_ID", "T-9")
    with pytest.raises(SystemExit, match="inside managed task T-9"):
        init("alpha", a)
    with pytest.raises(SystemExit, match="inside managed task"):
        dcc.main(["runtime", "snapshot", "--source", str(ROOT)])


def _read_tasks(state: Path) -> dict:
    """Read tasks.json while a live supervisor may be replacing it: a Windows sharing violation is transient (D24),
    so retry like the product readers do (promotion c885f2198b4d failed on this unretried read, 2026-12-07)."""
    for _ in range(50):
        try:
            return json.loads((state / "tasks.json").read_text(encoding="utf-8"))
        except (PermissionError, ValueError):
            time.sleep(0.05)
    return json.loads((state / "tasks.json").read_text(encoding="utf-8"))


def make_source(tmp_path: Path) -> Path:
    """A committed copy of the current runtime sources (the working tree may hold uncommitted changes)."""
    src = tmp_path / "source"
    src.mkdir()
    for d in ("src", "templates", "config"):
        shutil.copytree(ROOT / d, src / d, ignore=shutil.ignore_patterns("__pycache__"))
    (src / "privacy").mkdir()
    for f in (ROOT / "privacy").glob("*.py"):
        shutil.copy2(f, src / "privacy" / f.name)
    shutil.copy2(ROOT / "pyproject.toml", src / "pyproject.toml")
    git("init", "-q", "-b", "main", str(src))
    git("add", "-A", cwd=src)
    git(*GIT_ID, "commit", "-q", "-m", "runtime source", cwd=src)
    return src


def test_snapshot_immutable_verified_and_promoted(droot, tmp_path, capsys):
    src = make_source(tmp_path)
    commit = git("rev-parse", "HEAD", cwd=src).strip()
    assert dcc.main(["runtime", "snapshot", "--source", str(src)]) == 0
    rid = commit[:12]
    rdir = droot / "runtime" / rid
    m = json.loads((rdir / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m["commit"] == commit and "src/command_center/orch.py" in m["files"]
    assert not any("protected_roots.json" in f for f in m["files"])  # only tracked files
    # uncommitted changes in the source never reach a snapshot
    (src / "src" / "command_center" / "orch.py").write_text("broken", encoding="utf-8")
    assert dcc.main(["runtime", "snapshot", "--source", str(src)]) == 0
    assert "already exists" in capsys.readouterr().out
    assert (rdir / "src" / "command_center" / "orch.py").read_text(encoding="utf-8") != "broken"
    with pytest.raises(SystemExit, match="no promoted runtime"):
        dcc.resolve_runtime(None, {})
    assert dcc.main(["runtime", "promote", rid[:6], "--skip-tests", "unit test"]) == 0  # unique prefix
    assert dcc.runtime_current() == rid
    # a modified snapshot is refused
    f = rdir / "templates" / "prompts" / "generic_preamble.md"
    f.write_text(f.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="does not match its manifest"):
        dcc.runtime_verify(rid)


@pytest.mark.needs_medium
def test_supervisor_lifecycle_from_snapshot(droot, tmp_path, capsys):
    src = make_source(tmp_path)
    dcc.main(["runtime", "snapshot", "--source", str(src)])
    rid = git("rev-parse", "HEAD", cwd=src).strip()[:12]
    dcc.main(["runtime", "promote", rid, "--skip-tests", "unit test"])
    repo = make_repo(tmp_path / "managed")
    assert init("proj", repo) == 0
    pdir = droot / "projects" / "proj"
    cfg = json.loads((pdir / "command_center.json").read_text(encoding="utf-8"))
    cfg["worker_command"] = [sys.executable, str(STUBS / "stub_worker.py")]
    cfg["architect_command"] = [sys.executable, str(STUBS / "stub_architect.py")]
    cfg["session_process_names"] = ["no-such-session-process.exe"]
    cfg["guard_loaded_marker"] = str(tmp_path / "guard.loaded")
    cfg["runtime"].update(tick_seconds=0.3, housekeeping_every_ticks=1000000,
                          allowed_worker_providers=["stub"])  # owner authorizes the stub route (T3 deny-by-default)
    (pdir / "command_center.json").write_text(json.dumps(cfg), encoding="utf-8")
    prompt = pdir / "state" / "prompts" / "T1.md"
    prompt.write_text("Synthetic task.\nSTUB-MODE: done\n", encoding="utf-8")
    task = {"id": "T1", "worktree": str(pdir / "worktrees" / "wt-t1"), "branch": "t1", "base": "main",
            "prompt_file": str(prompt), "depends_on": []}
    (tmp_path / "t1.json").write_text(json.dumps(task), encoding="utf-8")

    launch = dcc.supervisor_start("proj", None, wait=60)
    try:
        assert launch["runtime"] == rid
        info = dcc.supervisor_info("proj")
        assert info["running"] and info["pid"] == launch["pid"]
        with pytest.raises(SystemExit, match="refusing duplicate"):
            dcc.supervisor_start("proj", None, wait=10)
        assert dcc.main(["orch", "proj", "add", str(tmp_path / "t1.json")]) == 0
        state = pdir / "state"
        end = time.time() + 60
        while time.time() < end:
            t = _read_tasks(state)["T1"]
            if t["state"] == "WORKER_DONE":
                break
            time.sleep(0.3)
        assert t["state"] == "WORKER_DONE"
        # the worktree lives in the project's state area, not in the managed repository
        assert (pdir / "worktrees" / "wt-t1" / "stub-output.txt").is_file()
        assert git("status", "--porcelain", cwd=repo) == ""
    finally:
        assert dcc.supervisor_stop("proj", wait=60)
    assert not dcc.supervisor_info("proj")["running"]
    # repeated activation after a stop works (STOP from the previous stop is cleared)
    launch2 = dcc.supervisor_start("proj", None, wait=60)
    try:
        assert launch2["pid"] != launch["pid"]
    finally:
        assert dcc.supervisor_stop("proj", wait=60)
    deadline = time.time() + 30  # the runner of T1 exits by itself
    t = json.loads((pdir / "state" / "tasks.json").read_text(encoding="utf-8"))["T1"]
    sys.path.insert(0, str(ROOT / "src" / "command_center"))
    import orch
    while time.time() < deadline and orch.alive(t.get("runner_pid", 0), t.get("runner_start")):
        time.sleep(0.2)


def test_principal_role_refused_and_launcher_runs_promoted_runtime(droot, tmp_path, monkeypatch):
    import subprocess
    src = make_source(tmp_path)
    dcc.main(["runtime", "snapshot", "--source", str(src)])
    rid = git("rev-parse", "HEAD", cwd=src).strip()[:12]
    dcc.main(["runtime", "promote", rid, "--skip-tests", "unit test"])
    launcher = droot / "bin" / "dcc.py"
    assert launcher.is_file()
    r = subprocess.run([sys.executable, str(launcher), "runtime", "list"], capture_output=True, text=True,
                       env={**__import__("os").environ, "DCC_DATA_ROOT": str(droot)})
    assert r.returncode == 0 and f"{rid} *current" in r.stdout
    monkeypatch.setenv("ADCC_ROLE", "principal")
    for argv in (["runtime", "promote", rid, "--skip-tests", "x"], ["supervisor", "stop", "any"],
                 ["supervisor", "start", "any"]):
        with pytest.raises(SystemExit, match="managed principal session"):
            dcc.main(argv)


def test_supervisor_info_tolerates_files_being_rewritten(droot, tmp_path):
    """Regression (stress run): an empty supervisor.json read mid-rewrite raised JSONDecodeError (D24)."""
    repo = make_repo(tmp_path / "r")
    init("proj", repo)
    state = droot / "projects" / "proj" / "state"
    (state / "supervisor.json").write_text("", encoding="utf-8")
    (state / "supervisor-launch.json").write_text("{trunc", encoding="utf-8")
    info = dcc.supervisor_info("proj")
    assert info["running"] is False and "last_tick" not in info and "launch" not in info


def test_launch_env_repairs_literal_path_placeholder(droot, tmp_path, monkeypatch):
    """D25: the IDE handed processes PATH='...Git\bin;${PATH}'. The supervisor gets a repaired PATH."""
    import os
    import launchenv
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for exe in ("w.exe", "a.exe", "git.exe"):
        (bindir / exe).write_text("", encoding="utf-8")
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    monkeypatch.setattr(launchenv, "read_registry_paths",
                        lambda reader=None: (str(bindir), sysroot + r"\System32;" + sysroot))
    cfg = tmp_path / "cc.json"
    cfg.write_text(json.dumps({"worker_command": ["w.exe"], "architect_command": ["a.exe"]}), encoding="utf-8")
    broken = {"PATH": r"C:\nowhere\Git\bin;${PATH}", "SystemRoot": sysroot}
    env, rep = dcc.validated_launch_env(broken, cfg)
    assert rep["path_ok"] is False and rep["repaired"] is True and "${PATH}" not in env["PATH"]
    assert rep["executables"]["worker_command"].lower().endswith("w.exe")
    cfg.write_text(json.dumps({"worker_command": ["missing-worker.exe"]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="cannot resolve"):
        dcc.validated_launch_env(broken, cfg)


def test_snapshot_rename_retries_transient_access_denied(tmp_path, monkeypatch):
    """Regression (D30): os.replace of the extracted snapshot dir failed with WinError 5 under load."""
    import os
    real, calls = os.replace, {"n": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError(5, "Access is denied")
        return real(a, b)
    monkeypatch.setattr(os, "replace", flaky)
    (tmp_path / "src").mkdir()
    dcc.rename_dir_retry(tmp_path / "src", tmp_path / "dest")
    assert (tmp_path / "dest").is_dir() and calls["n"] == 3


def test_archive_keeps_files_and_authorized_roots_are_enforced(droot, tmp_path):
    a = make_repo(tmp_path / "inside" / "a")
    assert init("alpha", a) == 0
    pdir = droot / "projects" / "alpha"
    assert dcc.main(["project", "archive", "alpha"]) == 0
    assert dcc.all_projects() == [] and dcc.all_projects(include_archived=True)[0]["archived"] is True
    assert pdir.is_dir() and (pdir / "command_center.json").is_file() and (a / "README.md").is_file()  # nothing deleted
    assert dcc.main(["project", "restore", "alpha"]) == 0 and dcc.all_projects()[0]["id"] == "alpha"
    (droot / "config.json").write_text(json.dumps({"authorized_roots": [str(tmp_path / "inside")]}), encoding="utf-8")
    outside = make_repo(tmp_path / "outside" / "b")
    with pytest.raises(SystemExit, match="outside the authorized roots"):
        init("beta", outside)
    assert init("gamma", make_repo(tmp_path / "inside" / "c")) == 0


def test_project_validate_reports_every_check_and_writes_nothing(droot, tmp_path, capsys):
    """D42: the onboarding wizard's validation is a pure report — positive path, each failure named, no writes."""
    a = make_repo(tmp_path / "inside" / "My Repo")
    res = dcc.project_validate(str(a))
    assert res["ok"] is True and res["repo"] == str(a.resolve()) and res["base_branch"] == "main"
    assert res["suggested_id"] == "my-repo"
    assert [c["name"] for c in res["checks"]] == ["repository", "authorized root", "history", "working tree", "registry"]
    assert not (droot / "projects").exists()                                   # nothing registered
    (a / "new.txt").write_text("x", encoding="utf-8")
    wt = next(c for c in dcc.project_validate(str(a))["checks"] if c["name"] == "working tree")
    assert wt["ok"] and "1 uncommitted" in wt["detail"]
    assert git("status", "--porcelain", cwd=a).strip() == "?? new.txt"         # the repository is untouched
    # failures are reported by name, not raised
    assert dcc.project_validate(str(tmp_path / "missing"))["checks"][0]["ok"] is False
    assert dcc.project_validate(str(a), "Bad_Id")["checks"][-1] == {
        "name": "project id", "ok": False, "detail": "2-40 chars, lower-case letters, digits and '-', starting alphanumeric"}
    assert init("alpha", a) == 0
    reg = lambda r, i=None: next(c for c in dcc.project_validate(str(r), i)["checks"] if c["name"] == "registry")
    assert reg(a)["ok"] is False and "already registered as project 'alpha'" in reg(a)["detail"]
    assert reg(a, "alpha")["ok"] is True and "idempotent" in reg(a, "alpha")["detail"]
    b = make_repo(tmp_path / "inside" / "b")
    assert reg(b, "alpha")["ok"] is False                                       # id taken by another repository
    (droot / "config.json").write_text(json.dumps({"authorized_roots": [str(tmp_path / "inside")]}), encoding="utf-8")
    outside = make_repo(tmp_path / "outside" / "c")
    res = dcc.project_validate(str(outside))
    assert res["ok"] is False and next(c for c in res["checks"] if c["name"] == "authorized root")["ok"] is False
    capsys.readouterr()
    assert dcc.main(["project", "validate", "--repo", str(outside)]) == 3      # CLI exit code reflects the result
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert dcc.main(["project", "validate", "--repo", str(b), "--id", "beta"]) == 0
