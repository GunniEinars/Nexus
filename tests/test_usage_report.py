"""Usage and cost report over ``usage.observed`` events: sums, groups, window, task filter, labels, robustness and
the read-only guarantee. Temporary databases only; no provider is launched."""
import json
import sqlite3

import pytest

import contracts as c
import store as st
import usage_report as ur

KILO = "estimated (Kilo price table)"
CLAUDE = "estimated by Claude Code (subscription; not billed per token)"
NOT_MEASURED = "not measured"
MIXED = "estimated (mixed sources)"

T1 = "2026-12-08T22:00:00.000Z"
T1_B = "2026-12-08T22:15:00.000Z"
T2 = "2026-12-08T23:30:00.000Z"
T2_B = "2026-12-08T23:45:00.000Z"
T3 = "2026-12-09T00:30:00.000Z"


def usage(task_id, role, provider, model, observed_at, *, source, key, **payload):
    payload.setdefault("cost_basis", "provider_reported")
    return c.make_event(
        "usage.observed", project_id="p1", source=source, actor_role=role, payload=payload,
        task_id=task_id, provider=provider, model=model, observed_at_utc=observed_at,
        idempotency_key=key)


def kilo(task_id, observed_at, key, cost, **tokens):
    return usage(task_id, "worker", "kilo", "deepseek-chat", observed_at, source="kilo", key=key,
                 cost=cost, **tokens)


def claude(task_id, observed_at, key, cost, basis="provider_reported", **tokens):
    return usage(task_id, "principal", "claude", "claude-sonnet", observed_at, source="claude", key=key,
                 cost=cost, cost_basis=basis, **tokens)


def build_store(path):
    events = [
        kilo("A", T1, "a1", 0.001, input_tokens=100, output_tokens=50, reasoning_tokens=10,
             cache_read_tokens=5, cache_write_tokens=2),
        kilo("A", T2, "a2", 0.002, input_tokens=200, output_tokens=100, reasoning_tokens=20,
             cache_read_tokens=0, cache_write_tokens=0),
        claude("B", T1_B, "b1", 0.10, input_tokens=1000, output_tokens=200, reasoning_tokens=30),
        claude("B", T2_B, "b2", 0.05, basis="estimated_subscription", input_tokens=300, output_tokens=100),
        usage("C", "worker", "ollama", "llama3", T3, source="kilo", key="c1", cost_basis="unknown",
              input_tokens=10, output_tokens=5),
    ]
    s = st.Store(path, "p1")
    try:
        assert s.append(events)["inserted"] == len(events)
    finally:
        s.close()
    return events


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "dcc.sqlite3"
    build_store(path)
    return path


def test_totals_sums_steps_tokens_and_cost(db):
    totals = ur.summarize(db)["totals"]
    assert totals["steps"] == 5
    assert totals["input_tokens"] == 1610
    assert totals["output_tokens"] == 455
    assert totals["reasoning_tokens"] == 60
    assert totals["cache_read_tokens"] == 5
    assert totals["cache_write_tokens"] == 2
    assert totals["cost"] == pytest.approx(0.153)
    assert totals["tokens_label"] == "measured"
    assert totals["cost_label"] == MIXED


def test_groups_by_role_model_and_task(db):
    report = ur.summarize(db)

    worker = report["by_role"]["worker"]
    assert worker["steps"] == 3
    assert worker["input_tokens"] == 310
    assert worker["output_tokens"] == 155
    assert worker["cost"] == pytest.approx(0.003)
    assert worker["cost_label"] == KILO
    assert worker["tokens_label"] == "measured"

    principal = report["by_role"]["principal"]
    assert principal["steps"] == 2
    assert principal["input_tokens"] == 1300
    assert principal["cost"] == pytest.approx(0.15)
    assert principal["cost_label"] == CLAUDE

    kilo_group = report["by_model"]["kilo/deepseek-chat"]
    assert kilo_group["steps"] == 2 and kilo_group["cost_label"] == KILO
    assert report["by_model"]["claude/claude-sonnet"]["cost_label"] == CLAUDE
    local = report["by_model"]["ollama/llama3"]
    assert local["steps"] == 1 and local["cost"] is None
    assert local["cost_label"] == NOT_MEASURED

    assert report["by_task"]["A"]["cost_label"] == KILO
    assert report["by_task"]["A"]["input_tokens"] == 300
    assert report["by_task"]["B"]["cost_label"] == CLAUDE
    assert report["by_task"]["B"]["cost"] == pytest.approx(0.15)
    assert report["by_task"]["C"]["cost"] is None
    assert report["by_task"]["C"]["cost_label"] == NOT_MEASURED
    assert report["by_model"]["ollama/llama3"]["tokens_label"] == "measured"


def test_time_window_is_inclusive(db):
    report = ur.summarize(db, since_utc="2026-12-08T23:00:00.000Z", until_utc="2026-12-08T23:59:00.000Z")
    assert report["totals"]["steps"] == 2
    assert report["totals"]["input_tokens"] == 500
    assert report["totals"]["output_tokens"] == 200
    assert report["totals"]["reasoning_tokens"] == 20
    assert report["totals"]["cost"] == pytest.approx(0.052)
    assert set(report["by_task"]) == {"A", "B"}

    since_only = ur.summarize(db, since_utc="2026-12-08T23:00:00.000Z")
    assert since_only["totals"]["steps"] == 3

    until_only = ur.summarize(db, until_utc="2026-12-08T22:30:00.000Z")
    assert until_only["totals"]["steps"] == 2
    assert set(until_only["by_task"]) == {"A", "B"}

    # A bound without milliseconds still matches the store's millisecond timestamps exactly (inclusive).
    exact = ur.summarize(db, since_utc="2026-12-08T23:30:00Z", until_utc="2026-12-08T23:30:00Z")
    assert exact["totals"]["steps"] == 1
    assert set(exact["by_task"]) == {"A"}


def test_task_filter_and_for_goal(db):
    only_a = ur.summarize(db, task_ids=["A"])
    assert only_a["totals"]["steps"] == 2
    assert only_a["totals"]["input_tokens"] == 300
    assert set(only_a["by_task"]) == {"A"}
    assert set(only_a["by_role"]) == {"worker"}

    goal = ur.for_goal(db, ["A", "B"])
    assert goal["totals"]["steps"] == 4
    assert goal["totals"]["input_tokens"] == 1600
    assert goal["totals"]["output_tokens"] == 450
    assert goal["totals"]["cost"] == pytest.approx(0.153)
    assert set(goal["by_task"]) == {"A", "B"}
    assert "C" not in goal["by_task"]

    assert ur.summarize(db, task_ids=[])["totals"]["steps"] == 0
    assert ur.for_goal(db, [])["by_role"] == {}


def test_missing_database_and_empty_store_never_raise(tmp_path):
    missing = tmp_path / "absent.sqlite3"
    report = ur.summarize(missing, task_ids=["A"])
    assert report["totals"]["steps"] == 0
    assert report["totals"]["cost"] is None
    assert report["totals"]["cost_label"] == NOT_MEASURED
    assert report["by_task"] == {}
    assert report["notes"]

    empty_path = tmp_path / "empty.sqlite3"
    st.Store(empty_path, "p1").close()
    empty = ur.summarize(empty_path)
    assert empty["totals"]["steps"] == 0
    assert empty["totals"]["input_tokens"] == 0
    assert empty["totals"]["cost"] is None
    assert empty["by_role"] == {} and empty["by_model"] == {} and empty["by_task"] == {}
    assert isinstance(empty["notes"], list)


def test_malformed_payload_is_skipped_with_a_note(db):
    raw = sqlite3.connect(str(db))
    try:
        target = raw.execute("SELECT event_id FROM events WHERE task_id='A' ORDER BY seq LIMIT 1").fetchone()[0]
        raw.execute("UPDATE events SET payload_json=? WHERE event_id=?", ("{not json", target))
        list_target = raw.execute("SELECT event_id FROM events WHERE task_id='C'").fetchone()[0]
        raw.execute("UPDATE events SET payload_json=? WHERE event_id=?", (json.dumps([1, 2]), list_target))
        raw.commit()
    finally:
        raw.close()

    report = ur.summarize(db)
    assert report["totals"]["steps"] == 3  # the three intact events survive
    assert report["totals"]["input_tokens"] == 1500
    assert any("malformed" in note for note in report["notes"])


def test_database_is_opened_read_only(db):
    conn = ur._connect_readonly(db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM events")
    finally:
        conn.close()


def test_claude_running_session_totals_are_counted_as_increases(tmp_path):
    """Claude Code reports the session's running total; summing it multiplied tonight's figure (2,864 instead of
    about 9.6). Each event counts its increase over the previous total of the same session, even across a window."""
    def ev(at, key, total):
        return c.make_event("usage.observed", project_id="p1", source="claude", actor_role="principal",
                            payload={"cost": total, "cost_basis": "unknown", "output_tokens": 10},
                            provider="claude", model="claude-opus", observed_at_utc=at, idempotency_key=key,
                            session_id="S1")
    path = tmp_path / "dcc.sqlite3"
    s = st.Store(path, "p1")
    try:
        s.append([ev("2026-12-10T00:00:00.000Z", "s1", 1.00), ev("2026-12-10T01:00:00.000Z", "s2", 1.25),
                  ev("2026-12-10T02:00:00.000Z", "s3", 1.75)])
    finally:
        s.close()
    assert ur.summarize(path)["by_role"]["principal"]["cost"] == pytest.approx(1.75)
    window = ur.summarize(path, since_utc="2026-12-10T00:30:00Z")
    assert window["by_role"]["principal"]["cost"] == pytest.approx(0.75)   # increases inside the window only
    assert window["by_role"]["principal"]["output_tokens"] == 20            # tokens are per step: summed
