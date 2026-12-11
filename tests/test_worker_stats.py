"""Worker statistics (N70): run detection from the registry history, window clipping, concurrency and the shape.

Every registry here is synthetic; no test reads a real state folder, message content, transcript or log.
"""
import math

import pytest

import worker_stats as ws

SINCE = "2026-12-10T00:00:00Z"
UNTIL = "2026-12-10T01:00:00Z"


def line(stamp, text):
    return f"{stamp} {text}"


def dispatch(stamp, attempt=1):
    return line(stamp, f"dispatched attempt {attempt} runner pid 42")


def registry():
    """Two runs for T1, a run opened before the window, a still-running task and a run crossing both edges."""
    return {
        "T1": {"state": "MERGED", "attempts": 2, "history": [
            dispatch("2026-12-10T00:05:00Z", 1),
            line("2026-12-10T00:15:00Z", "WORKER_DONE done"),
            dispatch("2026-12-10T00:20:00Z", 2),
            line("2026-12-10T00:50:00Z", "WORKER_DONE done"),
        ]},
        "T2": {"state": "MERGED", "attempts": 1, "history": [
            dispatch("2026-12-09T23:50:00Z", 1),
            line("2026-12-10T00:10:00Z", "WORKER_DONE done"),
        ]},
        "T3": {"state": "RUNNING", "attempts": 1, "history": [
            dispatch("2026-12-10T00:40:00Z", 1),
        ]},
        "T4": {"state": "WORKER_FAILED", "attempts": 3, "history": [
            dispatch("2026-12-09T23:00:00Z", 1),
            line("2026-12-10T02:00:00Z", "WORKER_FAILED boom"),
        ]},
    }


def test_normal_path_overlaps_clipping_and_shape():
    result = ws.stats(registry(), SINCE, UNTIL, 2)

    assert result["runs"] == 5
    assert result["busy_s"] == 7800.0
    assert result["parallel_avg"] == pytest.approx(7800 / 3600)
    assert result["idle_slot_s"] == 0.0  # 2 * 3600 - 7800 is negative, floored at 0
    assert result["max_parallel"] == 3
    assert result["per_task"] == {
        "T1": {"runs": 2, "busy_s": 2400.0, "attempts": 2},
        "T2": {"runs": 1, "busy_s": 600.0, "attempts": 1},
        "T3": {"runs": 1, "busy_s": 1200.0, "attempts": 1},
        "T4": {"runs": 1, "busy_s": 3600.0, "attempts": 3},
    }
    assert result["longest"] == [
        ("T4", 3600.0), ("T1", 1800.0), ("T3", 1200.0), ("T1", 600.0), ("T2", 600.0),
    ]


def test_run_ending_after_until_is_clipped_at_until():
    tasks = {"T": {"attempts": 1, "history": [
        dispatch("2026-12-10T00:50:00Z"),
        line("2026-12-10T02:00:00Z", "WORKER_STOPPED stopped"),
    ]}}
    result = ws.stats(tasks, SINCE, UNTIL, 4)
    assert result["runs"] == 1
    assert result["busy_s"] == 600.0
    assert result["per_task"]["T"] == {"runs": 1, "busy_s": 600.0, "attempts": 1}


def test_runs_entirely_outside_the_window_are_ignored():
    tasks = {
        "BEFORE": {"attempts": 1, "history": [
            dispatch("2026-12-09T22:00:00Z"),
            line("2026-12-09T22:30:00Z", "WORKER_DONE done"),
        ]},
        "AFTER": {"attempts": 1, "history": [
            dispatch("2026-12-10T03:00:00Z"),
            line("2026-12-10T03:30:00Z", "WORKER_DONE done"),
        ]},
    }
    result = ws.stats(tasks, SINCE, UNTIL, 2)
    assert result["runs"] == 0
    assert result["busy_s"] == 0.0
    assert result["per_task"] == {}
    assert result["longest"] == []
    assert result["idle_slot_s"] == 7200.0


def test_empty_registry_with_valid_window_counts_all_slots_idle():
    result = ws.stats({}, SINCE, UNTIL, 3)
    assert result == {"runs": 0, "busy_s": 0.0, "parallel_avg": 0.0, "idle_slot_s": 10800.0,
                      "max_parallel": 0, "per_task": {}, "longest": []}


@pytest.mark.parametrize("since,until", [
    (SINCE, SINCE),
    ("2026-12-10T01:00:00Z", SINCE),
    ("not-a-time", UNTIL),
    (SINCE, None),
])
def test_empty_or_unusable_window_is_zeroed(since, until):
    result = ws.stats(registry(), since, until, 2)
    assert result == {"runs": 0, "busy_s": 0.0, "parallel_avg": 0.0, "idle_slot_s": 0.0,
                      "max_parallel": 0, "per_task": {}, "longest": []}


def test_half_open_intervals_that_touch_are_not_parallel():
    tasks = {
        "A": {"attempts": 1, "history": [
            dispatch("2026-12-10T00:10:00Z"), line("2026-12-10T00:20:00Z", "WORKER_DONE done")]},
        "B": {"attempts": 1, "history": [
            dispatch("2026-12-10T00:20:00Z"), line("2026-12-10T00:30:00Z", "WORKER_DONE done")]},
    }
    result = ws.stats(tasks, SINCE, UNTIL, 2)
    assert result["runs"] == 2
    assert result["busy_s"] == 1200.0
    assert result["max_parallel"] == 1


def test_zero_duration_run_is_not_counted():
    tasks = {"Z": {"attempts": 1, "history": [
        dispatch("2026-12-10T00:10:00Z"),
        line("2026-12-10T00:10:00Z", "WORKER_DONE immediately"),
    ]}}
    result = ws.stats(tasks, SINCE, UNTIL, 1)
    assert result["runs"] == 0
    assert result["per_task"] == {}


def test_still_running_and_boundary_dispatch_still_count():
    tasks = {
        "LIVE": {"attempts": 1, "history": [dispatch("2026-12-10T00:30:00Z")]},
        "AT_EDGE": {"attempts": 1, "history": [dispatch("2026-12-10T01:00:00Z")]},
    }
    result = ws.stats(tasks, SINCE, UNTIL, 2)
    assert result["runs"] == 1
    assert result["per_task"] == {"LIVE": {"runs": 1, "busy_s": 1800.0, "attempts": 1}}


def test_longest_is_capped_at_five_and_ordered():
    tasks = {}
    minutes = (10, 2, 8, 4, 6, 5)
    for index, duration in enumerate(minutes, start=1):
        tid = f"L{index}"
        start_min = 5 * index
        end_min = start_min + duration
        tasks[tid] = {"attempts": 1, "history": [
            dispatch(f"2026-12-10T00:{start_min:02d}:00Z"),
            line(f"2026-12-10T00:{end_min:02d}:00Z", "WORKER_DONE done"),
        ]}
    result = ws.stats(tasks, SINCE, UNTIL, 6)
    assert result["longest"] == [("L1", 600.0), ("L3", 480.0), ("L5", 360.0), ("L6", 300.0), ("L4", 240.0)]


def test_malformed_registry_is_tolerated():
    tasks = {
        "BAD_VALUE": "not a dict",
        "NO_HISTORY": {"attempts": 1},
        "HISTORY_NOT_LIST": {"attempts": 1, "history": "nope"},
        "MIXED": {"attempts": "3", "history": [
            123,  # not a string
            line("not-a-time", "dispatched attempt 1"),  # unparseable stamp: cannot start a run
            dispatch("2026-12-10T00:10:00Z"),
            line("2026-12-10T00:20:00Z", "WORKER_DONE done"),
        ]},
    }
    result = ws.stats(tasks, SINCE, UNTIL, 2)
    assert result["runs"] == 1
    assert result["per_task"] == {"MIXED": {"runs": 1, "busy_s": 600.0, "attempts": 0}}


def test_unparseable_following_line_does_not_end_a_run_and_last_dispatch_is_open():
    tasks = {"T": {"attempts": 1, "history": [
        dispatch("2026-12-10T00:10:00Z"),
        line("garbage", "WORKER_DONE done"),
    ]}}
    result = ws.stats(tasks, SINCE, UNTIL, 1)
    assert result["per_task"] == {"T": {"runs": 1, "busy_s": 3000.0, "attempts": 1}}


@pytest.mark.parametrize("slots", [-5, 0, "2"])
def test_slots_are_coerced_to_a_non_negative_int(slots):
    result = ws.stats({}, SINCE, UNTIL, slots)
    expected = max(0, int(slots)) if not isinstance(slots, str) or slots.isdigit() else 0
    assert result["idle_slot_s"] == expected * 3600.0
    assert not math.isnan(result["idle_slot_s"])
