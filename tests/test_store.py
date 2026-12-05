"""SQLite event store: idempotent append, atomicity, projections, content separation, replay, integrity,
migrations/backups, concurrency. Temporary databases only."""
import sqlite3
import subprocess
import sys
import textwrap

import pytest

import contracts as c
import store as st
from conftest import SRC


def ev(kind, payload, **kw):
    return c.make_event(kind, project_id="p1", source="supervisor", actor_role="supervisor", payload=payload, **kw)


def created(tid, state="READY"):
    return ev("task.created", {"state": state, "branch": tid.lower(), "worktree": f"wt-{tid}", "depends_on": []},
              task_id=tid, idempotency_key=f"created:{tid}")


def trans(tid, a, b, key=None):
    return ev("task.transition", {"from_state": a, "to_state": b, "by": "supervisor"}, task_id=tid,
              idempotency_key=key)


@pytest.fixture
def s(tmp_path):
    x = st.Store(tmp_path / "dcc.sqlite3", "p1")
    yield x
    x.close()


def test_append_assigns_monotonic_seq_and_projects_tasks(s):
    r = s.append([created("T1"), trans("T1", "READY", "RUNNING"), created("T2")])
    assert r["inserted"] == 3 and r["seqs"] == sorted(r["seqs"]) and s.head() == r["seqs"][-1]
    assert s.tasks()["T1"]["state"] == "RUNNING" and s.tasks()["T2"]["state"] == "READY"
    assert [e["kind"] for e in s.read_since(0)] == ["task.created", "task.transition", "task.created"]
    assert [e["seq"] for e in s.read_since(r["seqs"][0])] == r["seqs"][1:]   # replay from a cursor
    assert s.check()["ok"]


def test_duplicates_ignored_by_idempotency_key_and_event_id(s):
    a = created("T1")
    assert s.append([a])["inserted"] == 1
    again = created("T1")                       # new event_id, same idempotency key
    r = s.append([again, a])                    # and the very same event re-delivered
    assert r == {"inserted": 0, "duplicates": 2, "seqs": []}
    assert s.check()["counts"]["events"] == 1


def test_append_is_atomic(s):
    bad = created("T9")
    bad["kind"] = "not.registered"
    with pytest.raises(st.StoreError, match="invalid event"):
        s.append([created("T1"), bad])
    assert s.head() == 0 and s.tasks() == {}


def test_foreign_project_events_refused(s):
    e = c.make_event("task.created", project_id="other", source="cli", actor_role="owner", payload={"state": "READY"})
    with pytest.raises(st.StoreError, match="offered to store"):
        s.append([e])


def test_content_kept_apart_and_only_returned_on_request(s):
    ctx = c.RunContext("p1", "T1", 1, "T1-1", "kilo", "deepseek/deepseek-flash", "worker", "T1-1.jsonl")
    s.append([ctx.event("message.final", 3, {"role": "assistant", "chars": 5}, content="hello")])
    plain = s.read_since(0)[0]
    assert "content" not in plain and plain["visibility"] == "transcript" and plain["payload"]["chars"] == 5
    assert s.read_since(0, include_content=True)[0]["content"] == "hello"
    assert s.runs() == [] and plain["model"] == "deepseek/deepseek-flash"


def test_runs_projection_and_cursor_in_same_transaction(s):
    run = dict(run_id="T1-1", task_id="T1", attempt=1, provider="kilo", model="deepseek/deepseek-flash")
    s.append([c.make_event("run.started", project_id="p1", source="supervisor", actor_role="worker",
                           payload={"attempt": 1}, **run, idempotency_key="run.started:T1-1")],
             cursor={"log": "T1-1.jsonl", "run_id": "T1-1", "byte_offset": 120, "line_no": 3})
    s.append([c.make_event("run.ended", project_id="p1", source="supervisor", actor_role="worker",
                           payload={"exit_code": 0, "duration_s": 12}, **run)])
    r = s.runs()[0]
    assert r["model"] == "deepseek/deepseek-flash" and r["exit_code"] == 0 and r["ended_utc"]
    assert s.cursor("T1-1.jsonl")["byte_offset"] == 120


def test_drift_detects_disagreement_with_registry(s):
    s.append([created("T1"), trans("T1", "READY", "RUNNING")])
    assert s.drift({"T1": {"state": "RUNNING"}}) == []
    d = s.drift({"T1": {"state": "WORKER_DONE"}, "T2": {"state": "READY"}})
    assert "T1: projection RUNNING != registry WORKER_DONE" in d and "T2: missing in projection" in d


def test_newer_schema_and_wrong_project_refused(tmp_path):
    p = tmp_path / "x.sqlite3"
    st.Store(p, "p1").close()
    with pytest.raises(st.StoreError, match="belongs to project"):
        st.Store(p, "p2")
    db = sqlite3.connect(p)
    db.execute("INSERT INTO schema_migrations VALUES (99, 'future')")
    db.commit()
    db.close()
    with pytest.raises(st.StoreError, match="newer than this code"):
        st.Store(p, "p1")


def test_migration_of_nonempty_database_takes_backup(tmp_path, monkeypatch):
    p = tmp_path / "m.sqlite3"
    s = st.Store(p, "p1")
    s.append([created("T1")])
    s.close()
    cur, nxt = st.SCHEMA_VERSION, st.SCHEMA_VERSION + 1      # simulate the next migration, whatever is current
    monkeypatch.setattr(st, "SCHEMA_VERSION", nxt)
    monkeypatch.setitem(st.MIGRATIONS, nxt, "CREATE TABLE extra (x INTEGER)")
    s2 = st.Store(p, "p1")
    assert s2.version() == nxt and s2.tasks()["T1"]["state"] == "READY"
    backups = list((tmp_path / "backups").glob(f"dcc-v{cur}-*.sqlite3"))
    assert len(backups) == 1
    b = sqlite3.connect(backups[0])
    assert b.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    b.close()
    s2.close()


def test_concurrent_writers_serialize_without_loss(tmp_path):
    p = tmp_path / "w.sqlite3"
    st.Store(p, "p1").close()
    code = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {str(SRC)!r})
        import contracts as c, store as st
        s = st.Store({str(p)!r}, "p1")
        w = sys.argv[1]
        for i in range(60):
            s.append([c.make_event("resource.observed", project_id="p1", source="supervisor",
                                   actor_role="system", payload={{"resource": "w" + w}},
                                   idempotency_key=w + ":" + str(i))])
        s.close()
    """)
    procs = [subprocess.Popen([sys.executable, "-c", code, str(n)]) for n in range(3)]
    assert [pr.wait(timeout=120) for pr in procs] == [0, 0, 0]
    s = st.Store(p, "p1")
    seqs = [e["seq"] for e in s.read_since(0, limit=1000)]
    assert len(seqs) == 180 and seqs == sorted(seqs) and len(set(seqs)) == 180
    assert s.check()["ok"]
    s.close()
