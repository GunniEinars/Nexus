"""Event contract v1: envelope construction, validation, registry, idempotency keys from RunContext."""
import pytest

import contracts as c


def ev(kind="task.transition", payload=None, **kw):
    return c.make_event(kind, project_id="p1", source="supervisor", actor_role="supervisor",
                        payload={"from_state": "READY", "to_state": "RUNNING", "by": "supervisor"} if payload is None else payload,
                        **kw)


def test_valid_event_has_full_envelope():
    e = ev(task_id="T1", attempt=1)
    assert c.validate(e) == []
    assert e["schema_version"] == 1 and e["observed_at_utc"].endswith("Z") and len(e["event_id"]) == 36
    assert e["provider"] is None and e["visibility"] == "project_local"


@pytest.mark.parametrize("kind,payload,msg", [
    ("no.such.kind", {}, "unregistered kind"),
    ("task.transition", {"from_state": "A"}, "payload missing"),
    ("usage.observed", {"cost_basis": "guess"}, "cost_basis invalid"),
    ("cancel.state", {"state": "killed"}, "cancel.state state invalid"),
    ("message.final", {"role": "assistant", "chars": 1, "blob": "x" * 9000}, "payload"),
])
def test_contract_violations_rejected(kind, payload, msg):
    with pytest.raises(ValueError, match=msg):
        ev(kind, payload)


def test_envelope_field_checks():
    e = ev()
    for bad in ({"source": "nowhere"}, {"provenance": "rumour"}, {"visibility": "public"}, {"attempt": 0},
                {"actor": {"role": "god"}}, {"project_id": ""}, {"schema_version": 2}, {"content": 5}):
        assert c.validate({**e, **bad}), bad
    assert c.validate({k: v for k, v in e.items() if k != "payload"}) == ["missing payload"]
    assert c.validate("x") == ["event is not an object"]


def test_legacy_kinds_accepted():
    assert c.validate(ev("legacy.worker_done", {})) == []


def test_run_context_idempotency_and_transcript_visibility():
    ctx = c.RunContext("p1", "T1", 2, "T1-2", "kilo", "deepseek/deepseek-flash", "worker", "T1-2.jsonl")
    ctx.session_id = "ses_x"
    a = ctx.event("message.final", 7, {"role": "assistant", "chars": 3}, content="hey")
    b = ctx.event("message.final", 7, {"role": "assistant", "chars": 3}, content="hey")
    assert a["idempotency_key"] == b["idempotency_key"] == "T1-2:7:0" and a["event_id"] != b["event_id"]
    assert a["visibility"] == "transcript" and a["provider"]["session_id"] == "ses_x"
    assert a["provenance"] == "provider_reported" and a["raw_ref"] == {"log": "T1-2.jsonl", "line": 7}
    assert ctx.event("tool.completed", 7, {"tool": "bash", "call_id": "c", "status": "completed"}, sub=1)["idempotency_key"] == "T1-2:7:1"
