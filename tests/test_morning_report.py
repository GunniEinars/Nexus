"""Morning report generator (N06): every category and outcome, the exact ``MorningReport`` shape, usage through
``usage_report``, hours unattended from a read-only store, and malformed/missing inputs that must never raise.

No test reads a real state folder, message content, a transcript or a log; the store and registry are temporary.
"""
import json
import sqlite3

import pytest

import contracts as c
import morning_report as mr
import store as st

SINCE = "2026-12-10T22:00:00Z"
USAGE_AT = "2026-12-10T23:30:00.000Z"
LATEST_AT = "2026-12-11T00:30:00.000Z"


def write_tasks(state, tasks):
    state.mkdir(parents=True, exist_ok=True)
    (state / "tasks.json").write_text(json.dumps(tasks), encoding="utf-8")


def event(kind, observed_at, key, *, role="supervisor", provider=None, model=None, task_id=None, payload=None,
          source="supervisor"):
    return c.make_event(
        kind, project_id="p1", source=source, actor_role=role, payload=payload or {},
        task_id=task_id, provider=provider, model=model, observed_at_utc=observed_at, idempotency_key=key)


def build_store(path):
    s = st.Store(path, "p1")
    try:
        s.append([
            event("usage.observed", "2026-12-10T21:59:59.000Z", "u-old", role="worker",
                  provider="kilo", model="deepseek-chat", task_id="M02", source="kilo",
                  payload={"input_tokens": 999, "output_tokens": 999, "cost": 9.99,
                           "cost_basis": "provider_reported"}),
            event("usage.observed", USAGE_AT, "u-new", role="worker",
                  provider="kilo", model="deepseek-chat", task_id="M02", source="kilo",
                  payload={"input_tokens": 100, "output_tokens": 50, "cost": 0.01,
                           "cost_basis": "provider_reported"}),
            event("task.transition", LATEST_AT, "t-latest", task_id="M02",
                  payload={"from_state": "RUNNING", "to_state": "MERGED", "by": "supervisor"}),
        ])
    finally:
        s.close()


def full_tasks():
    return {
        "M02": {"state": "MERGED", "branch": "n06-morning-report", "history": [
            "2026-12-10T21:00:00+00:00 architect -> WORKER_DONE old attempt",
            "2026-12-10T22:30:00+00:00 architect -> MERGED merge abc123 tests 12 passed",
        ]},
        "A03": {"state": "ACCEPTED", "branch": "accepted_task", "history": [
            "2026-12-10T23:00:00+00:00 principal -> ACCEPTED looks good",
        ]},
        "R04": {"state": "REJECTED", "branch": "rejected-task", "history": [
            "2026-12-10T23:10:00+00:00 principal -> REJECTED the diff is incomplete",
        ]},
        "F05": {"state": "NEEDS_FIX", "branch": "fix/a", "history": [
            "2026-12-10T23:15:00+00:00 principal -> NEEDS_FIX tests fail: 2 failed",
        ]},
        "H06": {"state": "HOLD", "branch": "held", "history": [
            "2026-12-10T23:20:00+00:00 Claude refused for lack of credit; parked (no retry)",
        ]},
        "P07": {"state": "PARKED", "branch": "parked", "history": [
            "2026-12-10T23:25:00+00:00 architect -> PARKED waiting for the owner",
        ]},
        "D08": {"state": "DISPATCH_FAILED", "branch": "dispatch", "history": [
            "2026-12-10T23:26:00+00:00 dispatch failed: no route",
        ]},
        "B01": {"state": "MERGED", "branch": "before", "history": [
            "2026-12-10T20:00:00+00:00 architect -> MERGED merge old",
        ]},
        "E09": {"state": "ACCEPTED", "branch": "boundary", "history": [
            "2026-12-10T22:00:00+00:00 principal -> ACCEPTED exactly at the boundary",
        ]},
        "W10": {"state": "READY", "branch": "waiting", "history": [
            "2026-12-10T23:30:00+00:00 architect -> READY waiting",
        ]},
        "N11": {"state": "MERGED", "branch": "no-history", "history": []},
        "X12": {"state": "REJECTED"},
    }


def test_build_covers_every_category_and_the_exact_shape(tmp_path):
    write_tasks(tmp_path, full_tasks())
    build_store(tmp_path / "dcc.sqlite3")

    report = mr.build(tmp_path, SINCE)

    assert set(report) == {"since_utc", "done", "rejected", "parked", "usage", "hours_unattended"}
    assert report["since_utc"] == SINCE
    assert report["done"] == [
        {"task": "A03", "title": "Accepted task", "evidence": "merged"},
        {"task": "M02", "title": "N06 morning report", "evidence": "tests 12 passed"},
    ]
    assert report["rejected"] == [
        {"task": "F05", "reason": "tests fail: 2 failed"},
        {"task": "R04", "reason": "the diff is incomplete"},
    ]
    assert report["parked"] == [
        {"task": "D08", "reason": "dispatch failed: no route"},
        {"task": "H06", "reason": "Claude refused for lack of credit; parked (no retry)"},
        {"task": "P07", "reason": "waiting for the owner"},
    ]


def test_usage_is_windowed_and_hours_unattended_measures_to_the_newest_event(tmp_path):
    write_tasks(tmp_path, full_tasks())
    build_store(tmp_path / "dcc.sqlite3")

    report = mr.build(tmp_path, SINCE)

    usage = report["usage"]
    assert usage["totals"]["steps"] == 1
    assert usage["totals"]["input_tokens"] == 100
    assert usage["totals"]["output_tokens"] == 50
    assert usage["by_task"]["M02"]["steps"] == 1
    assert report["hours_unattended"] == 2.5


def test_explicit_transition_wins_over_the_current_state(tmp_path):
    write_tasks(tmp_path, {"T1": {"state": "NEEDS_FIX", "branch": "x", "history": [
        "2026-12-10T22:30:00Z architect -> REJECTED stale review",
        "2026-12-10T23:30:00Z architect -> MERGED merge done",
    ]}})

    report = mr.build(tmp_path, SINCE)

    assert [d["task"] for d in report["done"]] == ["T1"]
    assert report["rejected"] == []


def test_no_history_after_since_means_no_outcome(tmp_path):
    write_tasks(tmp_path, {"T1": {"state": "REJECTED", "branch": "x", "history": [
        "2026-12-10T21:59:59Z principal -> REJECTED old news",
    ]}})

    report = mr.build(tmp_path, SINCE)

    assert (report["done"], report["rejected"], report["parked"]) == ([], [], [])


def test_missing_tasks_json_gives_empty_lists_and_no_store_is_fine(tmp_path):
    report = mr.build(tmp_path, SINCE)

    assert report["since_utc"] == SINCE
    assert (report["done"], report["rejected"], report["parked"]) == ([], [], [])
    assert report["usage"]["totals"]["steps"] == 0
    assert report["usage"]["notes"]
    assert report["hours_unattended"] is None


def test_malformed_tasks_json_never_raises(tmp_path):
    (tmp_path / "tasks.json").write_text("{ not json", encoding="utf-8")

    report = mr.build(tmp_path, SINCE)

    assert (report["done"], report["rejected"], report["parked"]) == ([], [], [])


def test_tasks_json_that_is_not_an_object_never_raises(tmp_path):
    (tmp_path / "tasks.json").write_text(json.dumps([1, 2, 3]), encoding="utf-8")

    report = mr.build(tmp_path, SINCE)

    assert (report["done"], report["rejected"], report["parked"]) == ([], [], [])


def test_malformed_task_records_and_history_lines_are_skipped(tmp_path):
    write_tasks(tmp_path, {
        "T1": "not a task",
        "T2": {"state": "MERGED", "branch": "x", "history": "not a list"},
        "T3": {"state": "MERGED", "branch": "x", "history": [None, 42, "not-a-timestamp merged"]},
        "T4": {"state": "MERGED", "branch": "x", "history": [
            "2026-12-10T23:00:00Z architect -> MERGED no test result here",
        ]},
    })

    report = mr.build(tmp_path, SINCE)

    assert [d["task"] for d in report["done"]] == ["T4"]
    assert report["done"][0]["evidence"] == "merged"


def test_unparseable_since_gives_empty_lists_and_never_raises(tmp_path):
    write_tasks(tmp_path, full_tasks())

    report = mr.build(tmp_path, "not-a-time")

    assert report["since_utc"] == "not-a-time"
    assert (report["done"], report["rejected"], report["parked"]) == ([], [], [])
    assert report["hours_unattended"] is None


def test_corrupt_store_never_raises(tmp_path):
    write_tasks(tmp_path, full_tasks())
    (tmp_path / "dcc.sqlite3").write_bytes(b"this is not a database")

    report = mr.build(tmp_path, SINCE)

    assert report["usage"]["totals"]["steps"] == 0
    assert report["hours_unattended"] is None


def test_store_without_an_events_table_never_raises(tmp_path):
    conn = sqlite3.connect(tmp_path / "dcc.sqlite3")
    try:
        conn.execute("CREATE TABLE other (x INTEGER)")
        conn.commit()
    finally:
        conn.close()

    report = mr.build(tmp_path, SINCE)

    assert report["usage"]["totals"]["steps"] == 0
    assert report["hours_unattended"] is None


def test_store_is_opened_read_only(tmp_path):
    build_store(tmp_path / "dcc.sqlite3")

    conn = sqlite3.connect(mr._readonly_uri(tmp_path / "dcc.sqlite3"), uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM events")
    finally:
        conn.close()


@pytest.mark.parametrize("branch,expected", [
    ("n06-morning-report", "N06 morning report"),
    ("feat/merge_panel.v2", "Feat merge panel v2"),
    ("UPPER-case", "UPPER case"),
    ("", ""),
    (None, ""),
])
def test_humanise_branch(branch, expected):
    assert mr._humanise(branch) == expected


@pytest.mark.parametrize("note,expected", [
    ("merge abc123 tests 12 passed", "tests 12 passed"),
    ("pytest -q: 26 passed", "pytest -q: 26 passed"),
    ("12 passed, 0 failed", "12 passed, 0 failed"),
    ("tests are green", "tests are green"),
    ("looks good to me", "merged"),
])
def test_test_evidence(note, expected):
    assert mr._test_evidence(note) == expected
