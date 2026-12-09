"""D139 (owner mandate H1DIR §4): "Pause all autonomy" is one owner switch in the data root, read by every supervisor.
Paused: no principal wake-up, no dispatch, no goal continuation; an unreadable switch counts as paused. Unpaused: the
legitimate path resumes (D26). The switch is audited, refused for agents, and readable through the API."""
import json
import os
import subprocess
import sys
from pathlib import Path

import orch
from test_allowance import SQLITE

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"


def switch(root: Path, on: bool, content: str | None = None):
    f = root / "autonomy-paused.json"
    if on:
        f.write_text(content if content is not None else json.dumps({"paused": True, "since": "t", "reason": "test"}),
                     encoding="utf-8")
    else:
        f.unlink(missing_ok=True)


def test_paused_means_no_dispatch_and_no_wakeup_and_resuming_restores_both(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env(extra=SQLITE, runtime={"auto_architect": True})
    spawned = []
    real_spawn = orch.spawn_detached
    monkeypatch.setattr(orch, "spawn_detached",
                        lambda args, *a, **k: (spawned.append(args[2] if len(args) > 2 else args), real_spawn(args, *a, **k))[1]
                        if "_runworker" in args else spawned.append("principal"))
    switch(root, True)
    e.add(e.task("P1", "done"))
    for _ in range(5):
        orch.tick(orch.config())
    assert e.state_of("P1") == "READY"                                    # nothing dispatched while paused
    orch.emit("worker_failed", "PX")
    orch.maybe_activate_architect(orch.config())
    assert "principal" not in spawned                                     # no principal wake-up while paused
    orch.ack(["all"])                                                     # (the test project has no principal prompt)
    switch(root, False, None)                                             # the legitimate path resumes
    e.drive(lambda: e.state_of("P1") not in ("READY",))
    assert e.state_of("P1") != "READY"
    e.wait_runners_gone()


def test_an_unreadable_switch_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    switch(tmp_path, True, "{not json")
    assert orch.autonomy_paused()["paused"] is True
    switch(tmp_path, False)
    assert orch.autonomy_paused() is None


def test_the_owner_switch_is_audited_and_refused_for_agents(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(tmp_path)
    run = lambda *a, **kw: subprocess.run([sys.executable, str(SRC / "dcc.py"), "autonomy", *a], capture_output=True,
                                          text=True, env={**env, **kw}, timeout=120)
    r = run("pause", "--reason", "freeze for the audit")
    assert r.returncode == 0 and json.loads(r.stdout)["paused"] is True
    r = run("resume", ADCC_ROLE="principal")                                # an agent cannot flip it
    assert r.returncode != 0
    assert (tmp_path / "autonomy-paused.json").exists()
    r = run("resume")
    assert r.returncode == 0 and json.loads(r.stdout)["paused"] is False
    audit = [json.loads(l) for l in (tmp_path / "autonomy-audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [a["op"] for a in audit] == ["pause", "resume"] and audit[0]["reason"] == "freeze for the audit"


def test_paused_means_no_principal_wake_up_on_pending_triggers_and_resume_wakes_it(make_env, tmp_path, monkeypatch):
    """D146 (MUTATE2, H1.0): with a real activation path (prompt present, stub architect), a pending trigger
    (worker_done) wakes no principal while all autonomy is paused; resuming wakes it (legitimate path, D26)."""
    import time
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    monkeypatch.setenv("CLAUDECODE", "1")                                # as the stub-architect test (D13)
    e = make_env(runtime={"auto_architect": True, "architect_advisor": "stub-advisor",
                          "architect_extra_args": ["--strict-mcp-config"]})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    acts = e.state / "architect-activations.json"
    orch.emit("worker_done", "PX")                                       # a pending principal trigger
    switch(root, True)
    for _ in range(4):
        orch.tick(orch.config())
        time.sleep(0.2)
    assert not acts.exists()                                             # paused: no wake-up despite the trigger
    switch(root, False)
    e.drive(lambda: acts.exists())                                        # resumed: the same trigger wakes it
    assert any("worker_done" in x for x in json.loads(acts.read_text(encoding="utf-8"))[0]["events"])
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    orch.ack(["all"])
