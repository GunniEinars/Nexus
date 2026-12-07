"""D108 (MORN §21): ACP worker dispatch through the real supervisor path with the deterministic ACP stub agent (no
model, no network). The model is pinned by a NEXUS-owned KILO_CONFIG; permission requests reach the NEXUS workspace
policy and are audited; events are ingested as provider `acp`; owner cancellation ends the turn; restricted-workers
and unpinned models are refused before anything starts."""
import json
import sys

import orch
from conftest import STUBS
from test_authority_commands import SQLITE

AGENT = [sys.executable, str(STUBS / "stub_acp_agent.py")]
MODEL = "deepseek/deepseek-flash"


def _env(make_env, sub="a", **rt):
    runtime = {"allowed_worker_providers": ["stub", "deepseek"], **rt}
    return make_env(runtime=runtime, extra={**SQLITE, "worker_command": AGENT}, sub=sub)


def _rec(e, tid):
    return json.loads(open(e.tasks()[tid]["run_record"], encoding="utf-8").read())


def test_acp_turn_runs_pinned_in_the_owned_job_and_is_ingested_as_acp(make_env):
    e = _env(make_env)
    e.add(e.task("A1", "none\nSTUB-ACP: ok", transport="acp", model=MODEL))
    e.drive(lambda: e.state_of("A1") not in ("READY", "RUNNING"), timeout=90)
    rec = _rec(e, "A1")
    assert rec["transport"] == "acp" and rec["job_owned"] and rec["exit_code"] == 0
    assert rec["acp_stop_reason"] == "end_turn" and rec["acp_session_id"] and not rec["acp_error"]
    assert e.tasks()["A1"].get("session_id") == rec["acp_session_id"]
    kcfg = json.loads((orch.RUNS / "A1-1.kilo-acp.json").read_text(encoding="utf-8"))
    assert kcfg["model"] == MODEL and kcfg["enabled_providers"] == ["deepseek"]
    assert kcfg["permission"]["edit"] == "ask" and kcfg["permission"]["bash"] == "ask" and kcfg["mcp"] == {}
    log = (orch.LOGS / "A1-1.jsonl").read_text(encoding="utf-8").splitlines()
    assert log and all("nexus_acp" in json.loads(l) for l in log)
    evs = [x for x in orch.event_store().read_since(0, limit=5000) if x.get("task_id") == "A1"]
    assert any(x.get("provider") == "acp" and x["kind"].startswith(("message", "session", "tool")) for x in evs)
    e.wait_runners_gone()


def test_permission_requests_reach_the_workspace_policy_and_are_audited(make_env):
    e = _env(make_env, sub="p")
    e.add(e.task("A2", "none\nSTUB-ACP: permission", transport="acp", model=MODEL))
    e.drive(lambda: e.state_of("A2") not in ("READY", "RUNNING"), timeout=90)
    audit = _rec(e, "A2")["acp_permission_audit"]
    assert audit and all(set(a) == {"kind", "decision", "tool_kind", "reason", "paths"} for a in audit)
    assert all(a["kind"] == "acp.permission" for a in audit)          # content-free records, no paths or commands
    e.wait_runners_gone()


def test_owner_cancellation_ends_an_acp_turn(make_env):
    e = _env(make_env, sub="c")
    e.add(e.task("A3", "none\nSTUB-ACP: hang", transport="acp", model=MODEL))
    e.drive(lambda: e.state_of("A3") == "RUNNING" and orch.RUNS.joinpath("A3-1.json").exists()
            and isinstance(orch.read_done_file(orch.RUNS / "A3-1.json"), dict)
            and "worker_pid" in orch.read_done_file(orch.RUNS / "A3-1.json"), timeout=60)
    tasks = orch.load_tasks()
    orch.request_task_cancel(tasks, "A3", "test")
    orch.save_tasks(tasks)
    e.drive(lambda: e.state_of("A3") == "CANCELLED", timeout=90)
    e.wait_runners_gone()


def test_acp_is_refused_under_restricted_workers_and_without_a_pinned_model():
    cfg = {"allowed_worker_providers": ["deepseek"], "security_profile": "mode0"}
    assert orch.worker_route_refusal("deepseek-flash", cfg, None, "acp")           # no provider: not pinned
    assert orch.worker_route_refusal("openrouter/x", cfg, None, "acp")             # provider not authorized
    assert orch.worker_route_refusal(MODEL, cfg, None, "acp") is None              # legitimate path
    restricted = {**cfg, "security_profile": orch.RESTRICTED_WORKERS}
    why = orch.worker_route_refusal(MODEL, restricted, None, "acp")
    assert why and "never downgraded to headless" in why
