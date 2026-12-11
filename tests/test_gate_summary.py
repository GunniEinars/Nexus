"""N69 gate summary: the window, time order, every verdict, counts from the last pytest summary line, the targeted
mode marker, and malformed/missing inputs that must never raise (D26).

Every record and output below is written by the test itself; nothing reads a real state folder, a transcript or a
log.
"""
from __future__ import annotations

import json

import gate_summary as gs

SINCE = "2026-12-11T00:00:00Z"
HEAD_A = "a" * 40
HEAD_B = "b" * 40


def write_gate(root, gate, rec, out=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{gate}.json").write_text(json.dumps(rec), encoding="utf-8")
    if out is not None:
        (root / f"{gate}.out").write_text(out, encoding="utf-8")


def record(started, *, state="done", exit_code=0, duration_s=12.5, head=HEAD_A, ended_by=None, **extra):
    rec = {"state": state, "exit_code": exit_code, "started": started, "duration_s": duration_s,
           "head_before": head, "note": "merge of the candidate", "ended_by": ended_by}
    rec.update(extra)
    return rec


def test_window_order_verdicts_counts_and_mode(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-old", record("2026-12-10T23:59:59Z"), "1 passed in 0.10s")
    write_gate(root, "GATE-boundary", record(SINCE), "5 passed in 1.00s")
    write_gate(root, "GATE-passed", record("2026-12-11T01:00:00+00:00", duration_s=812.4),
               "[targeted-gate] plan: two files\n"
               "=================== 1956 passed, 59 skipped in 812.40s ===================")
    write_gate(root, "GATE-failed", record("2026-12-11T02:00:00Z", exit_code=1, ended_by=None, duration_s=3.0),
               "=== 2 failed, 10 passed in 3.00s ===")
    write_gate(root, "GATE-timeout", record("2026-12-11T03:00:00Z", exit_code=None,
                                            ended_by="timed out after 5400 s", duration_s=5400.0))
    write_gate(root, "GATE-moved", record("2026-12-11T04:00:00Z", head=HEAD_A, head_after=HEAD_B))
    write_gate(root, "GATE-running", record("2026-12-11T05:00:00Z", state="running", exit_code=None,
                                            duration_s=None))

    entries = gs.summarize(root, SINCE)

    assert [e["gate"] for e in entries] == [
        "GATE-boundary", "GATE-passed", "GATE-failed", "GATE-timeout", "GATE-moved", "GATE-running"]
    assert entries[0] == {
        "gate": "GATE-boundary", "started_utc": "2026-12-11T00:00:00Z", "duration_s": 12.5,
        "verdict": "passed", "head": HEAD_A,
        "counts": {"passed": 5, "failed": 0, "skipped": 0, "xfailed": 0}, "mode": "full"}
    assert entries[1]["verdict"] == "passed" and entries[1]["mode"] == "targeted"
    assert entries[1]["counts"] == {"passed": 1956, "failed": 0, "skipped": 59, "xfailed": 0}
    assert entries[1]["duration_s"] == 812.4
    assert entries[2]["verdict"] == "failed"
    assert entries[2]["counts"] == {"passed": 10, "failed": 2, "skipped": 0, "xfailed": 0}
    assert entries[3]["verdict"] == "invalidated" and entries[3]["counts"] is None and entries[3]["mode"] == "full"
    assert entries[4]["verdict"] == "invalidated"
    assert entries[5]["verdict"] == "running" and entries[5]["duration_s"] is None
    assert entries[5]["counts"] is None and entries[5]["mode"] == "full"


def test_counts_come_from_the_last_pytest_summary_line(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-x", record("2026-12-11T01:00:00Z"), "\n".join([
        "collected 20 items",
        "=================================== 1 failed, 2 passed in 1.00s ===================================",
        "some later traceback noise",
        "================== \x1b[31m3 failed\x1b[0m, 10 passed, 2 skipped, 1 xfailed in 4.20s ===================",
        "",
    ]))

    (entry,) = gs.summarize(root, SINCE)

    assert entry["counts"] == {"passed": 10, "failed": 3, "skipped": 2, "xfailed": 1}


def test_counts_are_none_without_a_pytest_summary_line(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-no-summary", record("2026-12-11T01:00:00Z"), "error: could not collect tests\n")
    write_gate(root, "GATE-no-output", record("2026-12-11T02:00:00Z"))
    write_gate(root, "GATE-unreadable", record("2026-12-11T03:00:00Z"))
    (root / "GATE-unreadable.out").mkdir()

    entries = gs.summarize(root, SINCE)

    assert [e["counts"] for e in entries] == [None, None, None]


def test_verdict_precedence(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-cancelled-dirty", record("2026-12-11T01:00:00Z", exit_code=0,
                                                    ended_by="cancelled: owner pause", tree_after="dirty:abc"))
    write_gate(root, "GATE-dirty-before", record("2026-12-11T02:00:00Z", tree_before="dirty:abc"))
    write_gate(root, "GATE-dirty-after", record("2026-12-11T03:00:00Z", tree_after="dirty:abc"))
    write_gate(root, "GATE-no-exit-code", record("2026-12-11T04:00:00Z", exit_code=None))
    write_gate(root, "GATE-explicit", record("2026-12-11T05:00:00Z", state="invalidated"))
    write_gate(root, "GATE-clean", record("2026-12-11T06:00:00Z", head_after=HEAD_A, tree_before="clean",
                                          tree_after="clean"))

    verdicts = {e["gate"]: e["verdict"] for e in gs.summarize(root, SINCE)}

    assert verdicts["GATE-cancelled-dirty"] == "invalidated"   # ended_by is an invalidation signal
    assert verdicts["GATE-dirty-before"] == "invalidated"
    assert verdicts["GATE-dirty-after"] == "invalidated"
    assert verdicts["GATE-no-exit-code"] == "failed"          # a missing exit code is never a pass
    assert verdicts["GATE-explicit"] == "invalidated"
    assert verdicts["GATE-clean"] == "passed"


def test_started_is_normalised_to_utc_and_orders_across_offsets(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-later", record("2026-12-11T02:00:00Z"))
    write_gate(root, "GATE-earlier", record("2026-12-11T03:00:00+02:00"))   # 01:00Z
    write_gate(root, "GATE-utc-form", record("2026-12-11T01:30:00+00:00"))

    entries = gs.summarize(root, SINCE)

    assert [e["gate"] for e in entries] == ["GATE-earlier", "GATE-utc-form", "GATE-later"]
    assert entries[0]["started_utc"] == "2026-12-11T01:00:00Z"
    assert entries[1]["started_utc"] == "2026-12-11T01:30:00Z"


def test_malformed_records_are_skipped_one_by_one(tmp_path):
    root = tmp_path / "verify"
    write_gate(root, "GATE-good", record("2026-12-11T01:00:00Z"), "1 passed in 0.10s")
    (root / "GATE-bad-json.json").write_text("{not json", encoding="utf-8")
    (root / "GATE-list.json").write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    write_gate(root, "GATE-no-started", {"state": "done", "exit_code": 0})
    write_gate(root, "GATE-bad-started", record("not a time"))
    write_gate(root, "GATE-no-state", {"started": "2026-12-11T01:00:00Z", "exit_code": 0})
    (root / "README.txt").write_text("not a gate", encoding="utf-8")

    entries = gs.summarize(root, SINCE)

    assert [e["gate"] for e in entries] == ["GATE-good"]


def test_missing_folder_and_unparseable_since_never_raise(tmp_path):
    assert gs.summarize(tmp_path / "never-created", SINCE) == []
    assert gs.summarize(tmp_path, "yesterday") == []
    assert gs.summarize(None, SINCE) == []

    root = tmp_path / "verify"
    write_gate(root, "GATE-good", record("2026-12-11T01:00:00Z"))
    assert gs.summarize(root, "") == []
    assert len(gs.summarize(root, SINCE)) == 1


def test_totals_counts_verdicts_median_and_max_duration():
    entries = [
        {"verdict": "passed", "duration_s": 2.0},
        {"verdict": "failed", "duration_s": 4.0},
        {"verdict": "passed", "duration_s": 1.0},
        {"verdict": "invalidated", "duration_s": None},
        {"verdict": "running", "duration_s": None},
    ]

    assert gs.totals(entries) == {
        "passed": 2, "failed": 1, "invalidated": 1, "running": 1,
        "median_duration_s": 2.0, "max_duration_s": 4.0}


def test_totals_is_empty_and_never_raises():
    assert gs.totals([]) == {"passed": 0, "failed": 0, "invalidated": 0, "running": 0,
                             "median_duration_s": None, "max_duration_s": None}
    assert gs.totals(None) == {"passed": 0, "failed": 0, "invalidated": 0, "running": 0,
                               "median_duration_s": None, "max_duration_s": None}
    garbage = [None, 3, {"verdict": "unknown", "duration_s": "slow"}, {"verdict": "passed", "duration_s": "x"},
               {"verdict": "failed", "duration_s": True}, {"verdict": "passed", "duration_s": 6}]
    assert gs.totals(garbage) == {"passed": 2, "failed": 1, "invalidated": 0, "running": 0,
                                  "median_duration_s": 6, "max_duration_s": 6}
