"""D96 (DEC9 §1): Codex dispatch through the real supervisor path with a stub `codex` (no network, no entitlement).

Legitimate path: an owner-authorized project and assignment dispatch a `harness: codex` task; the gate confirms the
ChatGPT route without inference; the run uses `codex exec --json --sandbox workspace-write --cd <worktree>` with the
account default model (no `-m`), the prompt on stdin (never argv), no OpenAI credential variables, and the workspace
done file is collected; events are ingested as provider `codex`. Refusals: an assignment not on the owner's list, an
API-key login, no login, a project without the codex route, each before any run starts."""
import json
import sys
from pathlib import Path

import pytest

import orch
from conftest import STUBS
from test_authority_commands import SQLITE

CODEX = [sys.executable, str(STUBS / "stub_codex.py")]


def env_for(make_env, tmp_path, allowed=("deepseek", "stub", "codex"), allow_tasks=("CX1", "CX2"), sub="e"):
    rec = tmp_path / f"codex-record-{sub}.json"
    e = make_env(runtime={"allowed_worker_providers": list(allowed), "codex_command": CODEX,
                          "worker_env_allow": ["STUB_CODEX_RECORD"], "codex_task_allowlist": list(allow_tasks)},
                 extra=SQLITE, sub=sub)
    return e, rec


def codex_task(e, tid, model="default"):
    return e.task(tid, "done", harness="codex", model=model)


def test_codex_task_dispatches_on_the_chatgpt_route_and_is_ingested(make_env, tmp_path, monkeypatch):
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-pass")
    monkeypatch.setenv("CODEX_API_KEY", "must-not-pass")
    e.add(codex_task(e, "CX1"))
    e.drive(lambda: e.state_of("CX1") == "WORKER_DONE", timeout=60)
    r = json.loads(rec.read_text(encoding="utf-8"))
    argv = r["argv"]
    assert argv[:4] == ["-c", "approval_policy=never", "exec", "--json"]
    assert argv[argv.index("--sandbox") + 1] == "workspace-write"           # default sandbox mode
    assert "-m" not in argv                                          # the account's default model, never a guess
    assert argv[-1] == "-" and "Synthetic task CX1" in r["prompt"]   # prompt on stdin, not argv
    assert not any("Synthetic task" in a for a in argv)
    assert "OPENAI_API_KEY" not in r["env"] and "CODEX_API_KEY" not in r["env"]
    t = e.tasks()["CX1"]
    assert t["codex_gate"]["route"] == "chatgpt"
    assert not (Path(t["worktree"]) / orch.AGY_DONE_NAME).exists()  # collected from the workspace
    evs = [x for x in orch.event_store().read_since(0, limit=5000) if x.get("task_id") == "CX1"]
    assert any(x.get("provider") == "codex" and x.get("source") == "codex" for x in evs)


@pytest.mark.parametrize("login,expect", [
    ("Logged in using an API key - sk-***", "api_key_route_not_authorized"),
    ("Not logged in", "not_logged_in"),
])
def test_codex_gate_refuses_other_routes_and_starts_nothing(make_env, tmp_path, monkeypatch, login, expect):
    e, rec = env_for(make_env, tmp_path)
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    monkeypatch.setenv("STUB_CODEX_LOGIN", login)
    e.add(codex_task(e, "CX2"))
    e.drive(lambda: e.state_of("CX2") == "DISPATCH_FAILED", timeout=30)
    hist = " ".join(str(h) for h in e.tasks()["CX2"].get("history", []))
    assert "codex:" in hist and (expect in hist or "route_" in hist), hist
    assert not rec.exists()


def test_codex_needs_the_owners_assignment_and_project_route(make_env, tmp_path, monkeypatch):
    e, rec = env_for(make_env, tmp_path, allow_tasks=())
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    e.add(codex_task(e, "CX3"))
    e.drive(lambda: e.state_of("CX3") == "DISPATCH_FAILED", timeout=30)
    assert any("not_authorized_for_task" in str(h) for h in e.tasks()["CX3"].get("history", []))
    e2, rec2 = env_for(make_env, tmp_path, allowed=("deepseek", "stub"), sub="b")
    e2.add(codex_task(e2, "CX1"))
    e2.drive(lambda: e2.state_of("CX1") == "DISPATCH_FAILED", timeout=30)
    assert any("'codex'" in str(h) for h in e2.tasks()["CX1"].get("history", []))
    assert not rec.exists() and not rec2.exists()


def test_unrestricted_codex_is_refused_at_medium(make_env, tmp_path, monkeypatch):
    """CODEXSEC: danger-full-access (no Codex sandbox) is refused under mode0; it may only ever stand inside the
    independently enforced restricted-workers profile, and nothing starts."""
    e = make_env(runtime={"allowed_worker_providers": ["stub", "codex"], "codex_command": CODEX,
                          "worker_env_allow": ["STUB_CODEX_RECORD"], "codex_task_allowlist": ["CX1"],
                          "codex_sandbox": "danger-full-access"}, extra=SQLITE, sub="s")
    rec = tmp_path / "codex-record-s.json"
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    e.add(codex_task(e, "CX1"))
    e.drive(lambda: e.state_of("CX1") == "DISPATCH_FAILED", timeout=60)
    assert any("CODEXSEC" in str(h) for h in e.tasks()["CX1"].get("history", []))
    assert not rec.exists()                                              # Codex never ran



def test_mxc_mode_selects_codex_mxc_strictly_with_the_nexus_deny_profile(make_env, tmp_path, monkeypatch):
    """D100: codex_sandbox "mxc" passes windows.sandbox="mxc" (strict, no fallback), the `nexus` permissions profile
    denying every credential/state folder, default_permissions="nexus", and no --sandbox mode at all. Commands find
    the adopted dedicated Python first on PATH, with its test site (D83)."""
    rt = tmp_path / "rt-3.14.10"
    rt.mkdir()
    (rt / "nexus-agent-python.json").write_text("{}", encoding="utf-8")  # an adopted runtime (D83), test fixture
    e = make_env(runtime={"allowed_worker_providers": ["stub", "codex"], "codex_command": CODEX,
                          "worker_env_allow": ["STUB_CODEX_RECORD"], "codex_task_allowlist": ["CX1"],
                          "codex_sandbox": "mxc", "agent_python": str(rt)}, extra=SQLITE, sub="m")
    rec = tmp_path / "codex-record-m.json"
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    e.add(codex_task(e, "CX1"))
    e.drive(lambda: e.state_of("CX1") == "WORKER_DONE", timeout=60)
    argv = json.loads(rec.read_text(encoding="utf-8"))["argv"]
    assert "--sandbox" not in argv and "danger-full-access" not in " ".join(argv)
    assert 'windows.sandbox="mxc"' in argv and 'default_permissions="nexus"' in argv
    prof = next(a for a in argv if a.startswith("permissions.nexus.filesystem="))
    for d in ("~/.codex", "~/.claude", "~/.dcc", "~/.local/share/kilo", "~/Documents", "~/.ssh"):
        assert f'"{d}"="deny"' in prof
    assert '":workspace_roots"="write"' in prof and argv[:2] == ["-c", "approval_policy=never"]
    assert '"~/.nexus-tools"' not in prof                                 # the dedicated Python stays readable
    assert "PYTHONNOUSERSITE" in json.loads(rec.read_text(encoding="utf-8"))["env"]


def test_unknown_codex_sandbox_value_is_refused_before_codex_runs(make_env, tmp_path, monkeypatch):
    e = make_env(runtime={"allowed_worker_providers": ["stub", "codex"], "codex_command": CODEX,
                          "worker_env_allow": ["STUB_CODEX_RECORD"], "codex_task_allowlist": ["CX1"],
                          "codex_sandbox": "mxc-or-whatever"}, extra=SQLITE, sub="u")
    rec = tmp_path / "codex-record-u.json"
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    e.add(codex_task(e, "CX1"))
    e.drive(lambda: e.state_of("CX1") in ("DISPATCH_FAILED", "WORKER_FAILED"), timeout=60)
    assert not rec.exists()


@pytest.mark.parametrize("adopted", [True, False])
def test_workers_of_a_project_that_adopted_the_dedicated_python_find_it_first(make_env, tmp_path, monkeypatch, adopted):
    """D104 (MORN §9): with `agent_python` set, every worker (not only Codex under MXC) gets the adopted runtime first
    on PATH and its test site; a project without it keeps its own interpreter setup unchanged."""
    rt = tmp_path / f"rt-{adopted}"
    rt.mkdir()
    (rt / "nexus-agent-python.json").write_text("{}", encoding="utf-8")
    runtime = {"allowed_worker_providers": ["stub", "codex"], "codex_command": CODEX,
               "worker_env_allow": ["STUB_CODEX_RECORD"], "codex_task_allowlist": ["CX1"]}
    if adopted:
        runtime["agent_python"] = str(rt)
    e = make_env(runtime=runtime, extra=SQLITE, sub=f"p{adopted}")
    rec = tmp_path / f"codex-record-p{adopted}.json"
    monkeypatch.setenv("STUB_CODEX_RECORD", str(rec))
    e.add(codex_task(e, "CX1"))
    e.drive(lambda: e.state_of("CX1") == "WORKER_DONE", timeout=60)
    r = json.loads(rec.read_text(encoding="utf-8"))
    if adopted:
        assert Path(r["path0"]) == rt and "PYTHONNOUSERSITE" in r["env"]
    else:
        assert Path(r["path0"]) != rt
