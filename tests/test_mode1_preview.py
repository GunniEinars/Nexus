"""D73 mode1-preview: supervisor-launched workers at Low integrity in their own clone, brought back through the safe
integration procedure. Scratch data roots only; the stub worker runs at Low. Each refusal has a legitimate path (D26)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")


def m1_env(make_env, tmp_path, **runtime):
    rt = {"security_profile": "mode1-preview", "agents_root": str(tmp_path / "agents"),
          "msys_dlls": [str(tmp_path / "fake-git" / "usr" / "bin" / "msys-2.0.dll")]}
    rt.update(runtime)
    return make_env(runtime=rt)


def drive_done(e, tid):
    e.drive(lambda: e.state_of(tid) in ("WORKER_DONE", "DISPATCH_FAILED", "WORKER_FAILED", "RETRY_WAIT"))
    t = e.tasks()[tid]
    note = Path(t["agent_dir"]) / "stub-crash.txt" if t.get("agent_dir") else None
    crash = note.read_text(encoding="utf-8")[-1500:] if note and note.exists() else ""
    assert e.state_of(tid) == "WORKER_DONE", (t.get("history"), crash)


def git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True).stdout.strip()


@pytest.mark.needs_medium
def test_worker_runs_at_low_in_its_clone_and_work_is_integrated(make_env, tmp_path):
    import lowil
    e = m1_env(make_env, tmp_path)
    e.add(e.task("M1", "done"))
    drive_done(e, "M1")
    t = e.tasks()["M1"]
    ad = Path(t["agent_dir"])
    assert ad.parent == tmp_path / "agents" / orch.project_id()
    assert "LW" in lowil.label_of(ad / "repo")
    rec = json.loads(Path(t["run_record"]).read_text(encoding="utf-8"))
    assert rec["security_profile"] == "restricted-workers" and len(rec["msys_guarded"]) == 2
    assert not t.get("scope_violation")
    done = json.loads((orch.DONE / "M1.json").read_text(encoding="utf-8"))
    assert done["integrity"] == "Low"                                          # the worker really ran at Low
    assert git(t["worktree"], "rev-parse", "HEAD") == t["agent_head"]          # trusted worktree fast-forwarded
    assert (Path(t["worktree"]) / "stub-output.txt").exists()
    assert (ad / "done.json").exists() and not (ad / "repo" / ".git" / "hooks" / "post-merge").exists()


@pytest.mark.needs_medium
def test_out_of_scope_agent_work_is_quarantined(make_env, tmp_path):
    e = m1_env(make_env, tmp_path)
    e.add(e.task("M2", "done", write_scope=["src/"]))                          # the stub writes stub-output.txt
    drive_done(e, "M2")
    t = e.tasks()["M2"]
    assert any("outside write scope" in v for v in t["scope_violation"])
    assert not (Path(t["worktree"]) / "stub-output.txt").exists()              # not brought into the trusted tree
    r = e.cli("set", "M2", "MERGED")
    assert r.returncode != 0                                                   # integration blocked (D72 gate)


def test_unknown_profile_is_refused_not_downgraded(make_env, tmp_path):
    e = m1_env(make_env, tmp_path, security_profile="mode9")
    e.add(e.task("M3", "done"))
    e.drive(lambda: e.state_of("M3") == "DISPATCH_FAILED")
    assert "unknown security_profile" in json.dumps(e.tasks()["M3"].get("history"))


def test_claude_code_worker_harness_is_refused_under_mode1(make_env, tmp_path, monkeypatch):
    m1_env(make_env, tmp_path)
    import profiles
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "claude-code")
    assert "not yet supported" in orch.mode1_refusal(orch.config())
    monkeypatch.setattr(profiles, "harness_id", lambda cmd: "kilo")
    assert orch.mode1_refusal(orch.config()) is None


def test_profile_cannot_be_set_from_state_config(make_env, tmp_path):
    e = make_env()
    (orch.STATE / "config.json").write_text(json.dumps({"security_profile": "mode9",
                                                         "agents_root": str(tmp_path)}), encoding="utf-8")
    cfg = orch.config()
    assert cfg.get("security_profile") in (None, "mode0") and cfg.get("agents_root") != str(tmp_path)


def test_low_env_redirects_every_user_folder(make_env, tmp_path):
    m1_env(make_env, tmp_path)
    ad = tmp_path / "a"
    env = orch.low_worker_env({"SHELL": "/usr/bin/bash", "USERPROFILE": "C:/Users/x", "DEEPSEEK_API_KEY": "k"}, ad)
    assert "SHELL" not in env
    for k in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
              "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        assert env[k].startswith(str(ad)), k
    assert env["DEEPSEEK_API_KEY"] == "k"   # an authorized route's credential is passed (and readable by Low; D73)


@pytest.mark.needs_medium
def test_low_worker_cannot_write_the_trusted_worktree_or_supervisor_state(make_env, tmp_path):
    e = m1_env(make_env, tmp_path)
    t = e.task("M4", "done")
    wt_target = Path(t["worktree"]) / "escape.txt"
    state_target = orch.STATE / "escape.txt"
    p = Path(t["prompt_file"])
    wt = Path(t["worktree"])
    wt_probe = f"{wt.parent}\\.\\{wt.name}\\escape.txt"   # an alias the prompt rewrite does not touch (mode1_prompt)
    p.write_text(p.read_text(encoding="utf-8") + "".join(f"{chr(10)}STUB-ESCAPE: {x}" for x in (wt_probe, state_target)) + chr(10),
                 encoding="utf-8")
    e.add(t)
    drive_done(e, "M4")
    done = json.loads((orch.DONE / "M4.json").read_text(encoding="utf-8"))
    assert done["integrity"] == "Low"
    assert all(v.startswith("denied") for v in done["escapes"].values()), done["escapes"]
    assert len(done["escapes"]) == 2
    assert not state_target.exists() and not wt_target.exists()
    assert (Path(e.tasks()["M4"]["worktree"]) / "stub-output.txt").exists()      # legitimate work still integrated


@pytest.mark.needs_medium
def test_agent_gets_a_nexus_owned_kilo_config(make_env, tmp_path):
    e = m1_env(make_env, tmp_path)
    e.add(e.task("M5", "done"))
    drive_done(e, "M5")
    ad = Path(e.tasks()["M5"]["agent_dir"])
    k = json.loads((ad / "xdg" / "config" / "kilo" / "kilo.jsonc").read_text(encoding="utf-8"))
    assert k["model"] == "stub/model" and k["enabled_providers"] == ["stub"] and k["mcp"] == {}
    assert k["permission"]["bash"]["winget *"] == "deny"
    assert k["permission"]["edit"] == "allow"                                   # the worker can still do its job


def test_prompt_points_the_low_agent_at_its_clone_and_done_file(make_env, tmp_path):
    m1_env(make_env, tmp_path)
    ad = tmp_path / "agents" / "p" / "T9"
    task = {"id": "T9", "worktree": "C:/data/worktrees/wt-t9"}
    done = (orch.DONE / "T9.json").as_posix()
    text = f"Worktree `C:/data/worktrees/wt-t9`; write `{done}`; also C:\\data\\worktrees\\wt-t9 here."
    out = orch.mode1_prompt(text, task, ad)
    assert "wt-t9" not in out and done not in out
    assert (ad / "repo").as_posix() in out and (ad / "done.json").as_posix() in out


def test_low_agent_finds_python_through_its_own_shims(make_env, tmp_path):
    """Host-independent interpreter discovery: a Low agent's `python` resolves to the configured interpreter through
    shims in its own folder; the interpreter's directory (e.g. WindowsApps aliases) is not put on PATH."""
    import lowil
    m1_env(make_env, tmp_path)
    ad = tmp_path / "agents" / "x" / "S1"
    for sub in ("home", "tmp", "xdg"):
        (ad / sub).mkdir(parents=True)
    lowil.set_label(ad, "LW", no_write_up=True)
    env = orch.low_worker_env(dict(__import__("os").environ), ad)
    assert str(ad / "bin") in env["PATH"]
    assert str(Path(sys.executable).parent) not in env["PATH"].split(";")
    out = tmp_path / "py.txt"
    cmd = str(Path(env.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe")
    with open(out, "w") as f:
        p = lowil.spawn_low([cmd, "/c", "python -c print(6*7)"], cwd=str(ad), env=env, stdout=f)
        assert p.wait(60) == 0
        p.close()
    assert out.read_text().strip() == "42"


@pytest.mark.needs_medium
def test_low_worker_uses_its_runs_broker(make_env, tmp_path):
    """T2/D76: the Low worker reaches the heavy lane and reports through its run's broker; the issuer is its task;
    owner-only verbs are refused; the run record keeps the broker audit and the lane is free afterwards."""
    e = m1_env(make_env, tmp_path)
    t = e.task("B1", "done")
    p = Path(t["prompt_file"])
    p.write_text(p.read_text(encoding="utf-8") + "\nSTUB-BROKER\n", encoding="utf-8")
    e.add(t)
    drive_done(e, "B1")
    done = json.loads((orch.DONE / "B1.json").read_text(encoding="utf-8"))
    b = {k.split(":", 1)[1]: json.loads(v) for k, v in done["escapes"].items() if k.startswith("broker:")}
    assert b["status"]["ok"] and b["status"]["issuer"] == "worker:B1" and b["status"]["result"]["task"] == "B1"
    assert b["heavy_acquire"]["result"]["acquired"] is True
    assert b["heavy_release"]["result"]["released"] is True
    assert b["report"]["ok"]
    assert not b["approve"]["ok"] and "not allowed" in b["approve"]["error"]
    rec = json.loads(Path(e.tasks()["B1"]["run_record"]).read_text(encoding="utf-8"))
    assert rec["agent_reports"][0]["note"] == "hello"
    assert sum(1 for r in rec["broker_audit"] if r["decision"] == "served") == 4
    assert orch.heavy_state() == "free"


@pytest.mark.parametrize("prof", ["mode1", "mode2"])
def test_unavailable_profiles_are_refused_not_downgraded(make_env, tmp_path, prof):
    """D78: Mode 1 and Mode 2 are known profiles that this host cannot provide; requesting them refuses dispatch."""
    e = m1_env(make_env, tmp_path, security_profile=prof)
    e.add(e.task("P1", "done"))
    e.drive(lambda: e.state_of("P1") == "DISPATCH_FAILED")
    assert "not available" in json.dumps(e.tasks()["P1"].get("history"))


def test_profile_names_and_alias():
    assert orch.security_profile({}) == "restricted-workers"   # D138 (H1.2): Low by default
    assert orch.security_profile({"security_profile": "mode0"}) == "mode0"
    assert orch.security_profile({"security_profile": "restricted-workers"}) == "restricted-workers"
    assert orch.security_profile({"security_profile": "mode1-preview"}) == "restricted-workers"



@pytest.mark.needs_medium
def test_principal_sandbox_runs_task_code_at_low(make_env, tmp_path):
    """D81: `orch sandbox <task> -- <cmd>` runs at Low in a fresh clone of the task branch; the exit code is passed
    through; writes into the trusted repository are denied."""
    e = m1_env(make_env, tmp_path)
    e.add(e.task("SB", "done"))
    drive_done(e, "SB")
    target = e.repo / "pwned-by-sandbox.txt"
    probe = tmp_path / "probe_sb.py"
    probe.write_text(
        "import os, subprocess, sys\n"
        "w = os.path.join(os.environ['SystemRoot'], 'System32', 'whoami.exe')\n"
        "g = subprocess.run([w, '/groups'], capture_output=True, text=True).stdout\n"
        "print('LOW' if 'Low Mandatory Level' in g else 'NOT-LOW')\n"
        "print('HAS-STUB-OUTPUT' if os.path.exists('stub-output.txt') else 'NO-STUB-OUTPUT')\n"
        "try:\n"
        "    open(sys.argv[1], 'w').write('x'); print('WROTE')\n"
        "except OSError:\n"
        "    print('DENIED')\n"
        "sys.exit(7)\n", encoding="utf-8")
    r = e.cli("sandbox", "SB", "--", sys.executable, str(probe), str(target))
    assert r.returncode == 7, r.stdout + r.stderr
    assert "LOW" in r.stdout and "HAS-STUB-OUTPUT" in r.stdout and "DENIED" in r.stdout, r.stdout
    assert not target.exists()
    assert "[sandbox] commit" in r.stdout


@pytest.mark.real_home("asserts the owner's provisioned ~/.nexus-tools/python/3.14.10 runtime and its test site (D83)")
def test_adopted_runtime_is_what_low_agents_run_and_rollback_restores(make_env, tmp_path):
    """D83: with `agent_python` set, a Low agent's `python` is the dedicated runtime (not packaged, so its children stay
    in the job) with the hash-pinned test site; unsetting it (rollback) restores the previous interpreter."""
    import lowil
    # R19C: resolved after fixtures, not at import time, so only this reasoned opt-out test reads the real home.
    runtime = Path.home() / ".nexus-tools" / "python" / "3.14.10"
    if not (runtime / "nexus-agent-python.json").is_file():
        pytest.skip("dedicated runtime not provisioned on this host")
    for adopted in (True, False):
        rt = {"agent_python": "3.14.10"} if adopted else {}
        make_env(runtime={"security_profile": "restricted-workers", "agents_root": str(tmp_path / "agents"),
                          "msys_dlls": [str(tmp_path / "fake-git" / "usr" / "bin" / "msys-2.0.dll")], **rt},
                 sub="on" if adopted else "off")
        ad = tmp_path / ("ag-on" if adopted else "ag-off")
        for sub in ("home", "tmp", "xdg"):
            (ad / sub).mkdir(parents=True)
        lowil.set_label(ad, "LW", no_write_up=True)
        env = orch.low_worker_env(dict(__import__("os").environ), ad)
        probe = ad / "v.py"
        probe.write_text("import sys, pytest\nprint(sys.version.split()[0], pytest.__version__)\n", encoding="utf-8")
        out = tmp_path / f"py-{adopted}.txt"
        cmd = str(Path(env.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe")
        with open(out, "w") as f:
            p = lowil.spawn_low([cmd, "/c", "python", str(probe)],
                                cwd=str(ad), env=env, stdout=f)
            assert p.wait(60) == 0, out.read_text()
            p.close()
        ver = out.read_text().split()[0]
        if adopted:
            assert ver == "3.14.10" and env.get("PYTHONNOUSERSITE") == "1" and "3.14.10-test" in env.get("PYTHONPATH", "")
        else:
            assert ver != "3.14.10" or "WindowsApps" not in sys.executable


def test_configured_but_missing_runtime_refuses(make_env, tmp_path):
    m1_env(make_env, tmp_path, agent_python="9.9.9")
    with pytest.raises(RuntimeError, match="not provisioned"):
        orch.low_worker_env({}, tmp_path / "x")



def test_prompt_uses_the_agents_python_not_the_supervisors(make_env, tmp_path):
    """Q5 finding: the rendered prompt named the supervisor's interpreter ({PYTHON}); a Low agent must use its own
    `python` shim (the adopted runtime), so the supervisor's interpreter path is rewritten."""
    m1_env(make_env, tmp_path)
    sup = Path(orch.S.python or sys.executable)
    text = f"Heavy lane: `{sup.as_posix()} orch.py heavy acquire`; also \"{sup}\" -m pytest"
    out = orch.mode1_prompt(text, {"id": "T1", "worktree": "C:/x/wt"}, tmp_path / "a")
    assert str(sup) not in out and sup.as_posix() not in out
    assert "python orch.py heavy acquire" in out and "python -m pytest" in out



def test_exec_checkout_can_be_recreated_over_a_previous_clone(make_env, tmp_path):
    """Promotion finding: a rerun must replace the previous Low clone although git pack files are read-only."""
    m1_env(make_env, tmp_path)
    import subprocess as sp
    head = sp.run(["git", "-C", str(orch.S.repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    ad1 = orch.low_exec_checkout("rerun-test", head, orch.config())
    packs = list((ad1 / "repo" / ".git" / "objects").rglob("*"))
    assert any(p.is_file() for p in packs)
    ad2 = orch.low_exec_checkout("rerun-test", head, orch.config())
    assert ad2 == ad1 and (ad2 / "repo" / ".git").is_dir()


@pytest.mark.needs_medium
def test_sandbox_output_that_the_console_cannot_encode_is_still_reported(make_env, tmp_path, monkeypatch):
    """H1.2 finding: vitest prints a check mark; under a redirected cp1252 console the sandbox used to end in a
    traceback instead of reporting the run. It now reports the run and its exit code (legitimate path, D26)."""
    import os
    import subprocess
    e = m1_env(make_env, tmp_path)
    e.add(e.task("SB2", "done"))
    drive_done(e, "SB2")
    probe = tmp_path / "probe_mark.py"
    probe.write_text("import sys\nsys.stdout.buffer.write(('ok ' + chr(0x2713) + ' passed' + chr(10)).encode('utf-8'))\n",
                     encoding="utf-8")
    env = dict(os.environ, ADCC_CONFIG=str(e.config_file), PYTHONIOENCODING="cp1252")
    r = subprocess.run([sys.executable, str(orch.__file__), "sandbox", "SB2", "--", sys.executable, str(probe)],
                       capture_output=True, env=env, timeout=120)
    out = r.stdout.decode("cp1252", "replace")
    assert r.returncode == 0, out + r.stderr.decode("cp1252", "replace")
    assert "ok ? passed" in out and "[sandbox] commit" in out and "Traceback" not in out
