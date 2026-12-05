"""D35: SQLite scheduling authority (migration, transactional transitions, export) and the owner command inbox
(idempotency, validation, execution, recovery, concurrency). Stub workers only."""
from __future__ import annotations

import json
import subprocess
import sys

import orch
import store as st
from conftest import SRC

SQLITE = {"event_store": True, "project_id": "p-auth", "scheduler_authority": "sqlite"}


def store_of(e):
    return st.Store(e.state / "dcc.sqlite3", "p-auth")


def test_migration_from_tasks_json_with_backup_and_export(make_env):
    e = make_env(extra={"event_store": True, "project_id": "p-auth"})          # Phase A (json authority)
    e.add(e.task("M1", "done", state="HOLD"), e.task("M2", "done", depends=["M1"], state="HOLD"))
    before = json.loads((e.state / "tasks.json").read_text(encoding="utf-8"))
    cfg = json.loads(e.config_file.read_text(encoding="utf-8"))
    cfg["scheduler_authority"] = "sqlite"
    e.config_file.write_text(json.dumps(cfg), encoding="utf-8")
    orch.configure(e.config_file)
    with orch.StateLock():
        assert orch.sqlite_authority()
    s = store_of(e)
    try:
        assert s.authority() == "sqlite" and s.registry() == before
        assert list((e.state / "backups").glob("dcc-pre-authority-*.sqlite3"))
        assert e.events("registry_migrated")[0]["tasks"] == 2
    finally:
        s.close()


def test_transitions_and_events_are_one_transaction_and_json_is_only_an_export(make_env):
    e = make_env(extra=SQLITE)
    e.add(e.task("T1", "done"))
    e.drive(lambda: e.state_of("T1") == "WORKER_DONE")
    s = store_of(e)
    try:
        reg = s.registry()
        assert reg["T1"]["state"] == "WORKER_DONE"
        tr = [x["payload"]["to_state"] for x in s.read_since(0, limit=500) if x["kind"] == "task.transition"]
        assert tr == ["RUNNING", "WORKER_DONE"]
        export = json.loads((e.state / "tasks.json").read_text(encoding="utf-8"))
        assert export == reg
    finally:
        s.close()
    # a hand edit of the export is ignored: the authority wins on the next save
    bad = json.loads((e.state / "tasks.json").read_text(encoding="utf-8"))
    bad["T1"]["state"] = "MERGED"
    (e.state / "tasks.json").write_text(json.dumps(bad), encoding="utf-8")
    assert e.state_of("T1") == "WORKER_DONE"
    orch.tick(orch.config())
    assert json.loads((e.state / "tasks.json").read_text(encoding="utf-8"))["T1"]["state"] == "WORKER_DONE"


def cmd(e, kind, args=None, cid=None):
    a = ["command", kind, "--args", json.dumps(args or {})] + (["--id", cid] if cid else [])
    r = e.cli(*a)
    return r, (json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None)


def test_command_lifecycle_idempotency_validation(make_env):
    e = make_env(extra=SQLITE)
    e.add(e.task("C1", "done", state="HOLD"))
    r, out = cmd(e, "pause", cid="c-pause-1")
    assert r.returncode == 0 and out["state"] == "accepted" and out["duplicate"] is False
    r, out = cmd(e, "pause", cid="c-pause-1")                                   # same id, same payload
    assert out["duplicate"] is True
    r, _ = cmd(e, "resume", cid="c-pause-1")                                    # same id, other payload
    assert r.returncode != 0 and "different payload" in r.stderr
    assert cmd(e, "launch_rockets")[0].returncode != 0                          # unknown kind
    assert cmd(e, "set_priority", {"task": "C1", "priority": "high"})[0].returncode != 0
    cmd(e, "set_priority", {"task": "C1", "priority": 5}, cid="c-prio")
    cmd(e, "set_task_state", {"task": "NOPE", "state": "READY"}, cid="c-unknown")
    assert not (e.state / "PAUSE").exists()                                     # accepted is not executed
    orch.tick(orch.config())
    s = store_of(e)
    try:
        states = {c["command_id"]: c["state"] for c in s.commands()}
        assert states == {"c-pause-1": "succeeded", "c-prio": "succeeded", "c-unknown": "rejected"}
        assert s.get_command("c-unknown")["result"]["error"].startswith("unknown task")
        assert s.registry()["C1"]["priority"] == 5
        seen = [(x["payload"]["command_id"], x["payload"]["state"]) for x in s.read_since(0, limit=500)
                if x["kind"] == "command.state"]
        assert ("c-pause-1", "executing") in seen and ("c-pause-1", "succeeded") in seen
    finally:
        s.close()
    assert (e.state / "PAUSE").exists()
    for _ in range(2):
        orch.tick(orch.config())                                                # never executed twice
    assert len(e.events("command_succeeded")) == 2


def test_interrupted_command_is_failed_not_reexecuted(make_env):
    e = make_env(extra=SQLITE)
    s = store_of(e)
    try:
        s.submit_command("c-int", "pause", {}, "cli")
        s.set_command_state("c-int", "executing")
    finally:
        s.close()
    orch.supervise(max_ticks=1)
    s = store_of(e)
    try:
        c = s.get_command("c-int")
        assert c["state"] == "failed" and "outcome unknown" in c["result"]["error"]
    finally:
        s.close()
    assert not (e.state / "PAUSE").exists()


def test_owner_message_command_is_a_durable_trigger(make_env):
    e = make_env(extra=SQLITE)
    cmd(e, "owner_message", {"text": "Please review the plan.", "mode": "message"}, cid="c-msg")
    orch.tick(orch.config())
    s = store_of(e)
    try:
        res = s.get_command("c-msg")["result"]
        mid = res["message_id"]
        row = s.db.execute("SELECT state, command_id FROM owner_messages WHERE message_id=?", (mid,)).fetchone()
        assert tuple(row) == ("queued", "c-msg")
    finally:
        s.close()
    trig = e.events("owner_instruction")
    assert trig and trig[0]["message_id"] == mid and trig[0]["kind"] in orch.TRIGGER_KINDS
    assert (e.state / "missions" / f"{mid}.md").read_text(encoding="utf-8") == "Please review the plan."


def test_concurrent_submissions_are_each_executed_once(make_env):
    e = make_env(extra=SQLITE)
    e.add(*[e.task(f"P{i}", "done", state="HOLD") for i in range(6)])
    code = ("import sys, json; sys.path.insert(0, %r); import store as st; s = st.Store(%r, 'p-auth');\n"
            "[s.submit_command(f'c-{sys.argv[1]}-{i}', 'set_priority', {'task': f'P{i}', 'priority': 10 + i}, 'cli')"
            " for i in range(6)]; s.close()") % (str(SRC), str(e.state / "dcc.sqlite3"))
    procs = [subprocess.Popen([sys.executable, "-c", code, str(n)]) for n in range(4)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0, 0]
    orch.tick(orch.config())
    s = store_of(e)
    try:
        cs = s.commands(limit=1000)
        assert len(cs) == 24 and all(c["state"] == "succeeded" for c in cs)
        ex = [x for x in s.read_since(0, limit=2000) if x["kind"] == "command.state" and x["payload"]["state"] == "succeeded"]
        assert len(ex) == 24
    finally:
        s.close()


def test_owner_message_reaches_principal_prompt_and_is_answered(make_env, monkeypatch):
    """D36 end to end with the stub principal: command -> durable message -> activation prompt carries the text ->
    delivered -> live-ingested principal events -> answered with the session id."""
    import time
    e = make_env(extra=SQLITE, runtime={"auto_architect": True, "architect_stream_input": True})
    (e.state / "architect_prompt.md").write_text("synthetic architect prompt\n", encoding="utf-8")
    cmd(e, "owner_message", {"text": "What is the status of T1?"}, cid="c-chat-1")
    e.drive(lambda: (e.state / "architect-activations.json").exists())
    end = time.time() + 30
    while time.time() < end and not e.events("architect_run_ended"):
        time.sleep(0.2)
    composed = list((e.state / "arch-logs").glob("*.prompt.md"))
    assert composed and "What is the status of T1?" in composed[0].read_text(encoding="utf-8")
    s = store_of(e)
    try:
        m = s.owner_messages()[0]
        assert m["state"] == "answered" and m["session_id"] == "stub-architect-session" and m["activation"]
        kinds = [x["kind"] for x in s.read_since(0, limit=1000)]
        assert kinds.count("message.delivery") == 2 and "session.started" in kinds and "tool.started" in kinds
        # D44 (found in R6): the principal run is closed by the supervisor-measured process exit
        runs = [r for r in s.runs() if r["role"] == "principal"]
        assert len(runs) == 1 and runs[0]["run_id"].startswith("arch-"), runs
        assert runs[0]["ended_utc"] and runs[0]["exit_code"] == 0, runs[0]
    finally:
        s.close()
    # D37: the stub principal never acknowledges events; the message must still be delivered exactly once
    for _ in range(5):
        orch.tick(orch.config())
        time.sleep(0.3)
    acts = json.loads((e.state / "architect-activations.json").read_text(encoding="utf-8"))
    assert len(acts) == 1, acts
    assert not [x for x in orch.pending_events() if x["kind"] == "owner_instruction"]


def test_worker_test_receipts_are_recorded_as_worker_claims(make_env):
    e = make_env(extra=SQLITE)
    e.add(e.task("TR", "done"))
    e.drive(lambda: e.state_of("TR") == "WORKER_DONE")
    s = store_of(e)
    try:
        tr = [x for x in s.read_since(0, limit=500) if x["kind"] == "test.result"]
        assert len(tr) == 1 and tr[0]["provenance"] == "provider_reported" and tr[0]["actor_role"] == "worker"
        assert tr[0]["payload"]["passed"] == 3 and tr[0]["payload"]["failed"] == 0 and tr[0]["run_id"] == "TR-1"
    finally:
        s.close()


def test_global_worker_cap_across_projects(make_env, monkeypatch, tmp_path):
    root = tmp_path / "dataroot"
    root.mkdir()
    (root / "config.json").write_text(json.dumps({"global_max_workers": 1}), encoding="utf-8")
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env(extra=SQLITE)
    e.add(e.task("G1", "done 2"), e.task("G2", "done 2"))
    e.drive(lambda: "RUNNING" in (e.state_of("G1"), e.state_of("G2")))
    orch.tick(orch.config())
    states = sorted([e.state_of("G1"), e.state_of("G2")])
    assert states == ["READY", "RUNNING"], states                       # one slot only
    assert e.events("global_cap_wait")
    e.drive(lambda: e.state_of("G1") == "WORKER_DONE" and e.state_of("G2") == "WORKER_DONE", timeout=60)
    assert not list((root / "slots").glob("*.json"))                    # slots released by the runners


def test_new_principal_session_command(make_env):
    e = make_env(extra=SQLITE)
    (e.state / "config.json").write_text(json.dumps({"architect_session": "old-session"}), encoding="utf-8")
    cmd(e, "new_principal_session", {"reason": "start fresh"}, cid="c-new-sess")
    orch.tick(orch.config())
    s = store_of(e)
    try:
        assert s.get_command("c-new-sess")["result"]["previous_session"] == "old-session"
    finally:
        s.close()
    assert "architect_session" not in json.loads((e.state / "config.json").read_text(encoding="utf-8"))


def test_command_issuer_is_validated_bound_to_the_id_and_audited(make_env):
    """D49 (F4): issuers are desktop / cli / device:<id>; one command id belongs to one issuer; audit events carry it."""
    import pytest
    e = make_env(extra=SQLITE)
    s = store_of(e)
    try:
        r = s.submit_command("cmd-dev-0001", "pause", {}, "device:phone-01")
        assert r["issued_by"] == "device:phone-01" and r["duplicate"] is False
        assert s.submit_command("cmd-dev-0001", "pause", {}, "device:phone-01")["duplicate"] is True  # same issuer: idempotent
        with pytest.raises(st.StoreError, match="different issuer"):
            s.submit_command("cmd-dev-0001", "pause", {}, "desktop")                                # cannot claim it
        with pytest.raises(st.StoreError, match="different issuer"):
            s.submit_command("cmd-dev-0001", "pause", {}, "device:phone-02")
        for bad in ("", "Desktop", "device:", "device:x", "device:UPPER", "phone", "device:a b c d", "desktop; drop"):
            with pytest.raises(st.StoreError, match="invalid issuer"):
                s.submit_command(f"cmd-bad-{abs(hash(bad)) % 10**6:06d}", "pause", {}, bad)
        assert s.submit_command("cmd-cli-0001", "resume", {}, "cli")["issued_by"] == "cli"         # positive paths
        assert s.submit_command("cmd-desk-001", "drain", {}, "desktop")["issued_by"] == "desktop"
    finally:
        s.close()
    e.drive(lambda: all(c["state"] in ("succeeded", "failed", "rejected") for c in store_of(e).commands()))
    s = store_of(e)
    try:
        evs = [x for x in s.read_since(0, limit=500) if x["kind"] == "command.state"]
        by_cmd = {(x["payload"]["command_id"], x["payload"]["state"]): x for x in evs}
        ex = by_cmd[("cmd-dev-0001", "executing")]
        assert ex["payload"]["issued_by"] == "device:phone-01" and ex["actor_id"] == "device:phone-01"
        assert by_cmd[("cmd-cli-0001", "succeeded")]["payload"]["issued_by"] == "cli"
    finally:
        s.close()


def test_plan_mode_is_a_valid_owner_message_and_reaches_the_prompt_as_plan_only(tmp_path):
    """G4 (D60): Plan mode asks for a plan without dispatch; the mode travels with the message to the principal."""
    import commands
    assert commands.validate("owner_message", {"text": "Plan the W4 previews", "mode": "plan"}) == []
    assert commands.validate("owner_message", {"text": "x", "mode": "execute-now"})
    base = tmp_path / "base.md"
    base.write_text("base prompt\n", encoding="utf-8")
    msg = tmp_path / "M-1.md"
    msg.write_text("Plan the W4 previews", encoding="utf-8")
    composed, ids = orch.compose_principal_prompt(
        base, [{"kind": "owner_instruction", "message_id": "M-1", "path": str(msg), "mode": "plan"}], tmp_path / "out.jsonl")
    text = composed.read_text(encoding="utf-8")
    assert ids == ["M-1"] and "### M-1 (plan)" in text and "Plan the W4 previews" in text
    assert "do not add, dispatch or modify tasks" in text


def test_team_builder_models_stay_on_authorized_routes_and_capacity_is_bounded(make_env):
    """D62 (D14, D26): the legitimate changes succeed and take effect; a billed or cross-route model is refused."""
    import commands
    e = make_env(extra=SQLITE)
    assert commands.validate("set_capacity", {}) and commands.validate("set_capacity", {"max_workers": 40})
    assert commands.validate("set_model", {"role": "admin", "model": "x"})
    for cid, args in (("c-m-1", {"role": "worker", "model": "ollama/qwen3:4b"}),
                      ("c-m-2", {"role": "worker", "model": "deepseek/deepseek-flash"}),
                      ("c-m-3", {"role": "principal", "model": "sonnet"}),
                      ("c-m-4", {"role": "worker", "model": "openrouter/anthropic/claude-x"}),
                      ("c-m-5", {"role": "principal", "model": "deepseek/deepseek-flash"})):
        cmd(e, "set_model", args, cid=cid)
    cmd(e, "set_capacity", {"max_workers": 2, "local_max_workers": 0}, cid="c-cap-1")
    ids = ["c-m-1", "c-m-2", "c-m-3", "c-m-4", "c-m-5", "c-cap-1"]

    def all_done():
        s = store_of(e)
        try:
            return all((s.get_command(i) or {}).get("state") in ("succeeded", "rejected", "failed") for i in ids)
        finally:
            s.close()
    e.drive(all_done)
    s = store_of(e)
    try:
        r = {i: s.get_command(i) for i in ids}
    finally:
        s.close()
    assert [r[c]["state"] for c in ("c-m-1", "c-m-2", "c-m-3", "c-cap-1")] == ["succeeded"] * 4
    assert "no cloud fallback" in r["c-m-1"]["result"]["local"]
    assert r["c-m-4"]["state"] == "rejected" and "billing authorization" in r["c-m-4"]["result"]["error"]
    assert r["c-m-5"]["state"] == "rejected" and "subscription route" in r["c-m-5"]["result"]["error"]
    cfg = orch.config()
    assert cfg["model"] == "deepseek/deepseek-flash" and cfg["architect_model"] == "sonnet"
    assert cfg["max_workers"] == 2 and cfg["local_max_workers"] == 0


def test_plan_mode_is_enforced_by_the_supervisor_until_the_owner_approves(make_env):
    """D66 (LAI LA12): a plan opens a hold; tasks added meanwhile are HOLD and cannot be released by the principal;
    the owner's `approve plan:<id>` releases exactly them and they dispatch and run (legitimate path)."""
    e = make_env(extra=SQLITE)

    def settle_one(cid):
        e.drive(lambda: (store_of(e).get_command(cid) or {}).get("state") in ("succeeded", "rejected", "failed"))
        s = store_of(e)
        try:
            return s.get_command(cid)
        finally:
            s.close()

    e.add(e.task("PRE", "done"))                                       # existing work is unaffected
    cmd(e, "owner_message", {"text": "Plan W4 previews", "mode": "plan"}, cid="c-plan")
    mid = settle_one("c-plan")["result"]["message_id"]
    assert mid in orch.plan_holds()
    e.add(e.task("P1", "done"))
    t = e.tasks()["P1"]
    assert t["state"] == "HOLD" and t["plan_hold"] == mid
    r = e.cli("set", "P1", "READY")                                    # the principal cannot release it
    assert r.returncode != 0 and "awaits the owner's approval" in r.stdout + r.stderr
    for _ in range(3):
        orch.tick(orch.config())
    assert e.state_of("P1") == "HOLD"                                  # never dispatched before approval
    cmd(e, "approve", {"scope": "plan:MSG-unknown"}, cid="c-ap-bad")
    assert settle_one("c-ap-bad")["state"] == "rejected"
    cmd(e, "approve", {"scope": f"plan:{mid}"}, cid="c-ap")
    res = settle_one("c-ap")
    assert res["state"] == "succeeded" and res["result"]["released"] == ["P1"] and not orch.plan_holds()
    e.drive(lambda: e.state_of("P1") == "WORKER_DONE")                 # legitimate path: approved work runs
    assert e.state_of("PRE") in ("WORKER_DONE", "MERGED", "RUNNING", "READY")
