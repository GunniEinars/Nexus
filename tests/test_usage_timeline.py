"""N67: Claude usage timeline from stream-json rate-limit events.

Every test uses temporary files with synthetic lines and explicit modification times; no real output file, log
folder, credential or transcript is read, and nothing is launched.
"""
import json
import os
from datetime import datetime, timezone

import usage_timeline as ut

BASE = 1_800_000_000  # a full UTC hour (divisible by 3600), used so hourly boundaries are exact


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def event(five=None, seven=None, **extra) -> dict:
    windows = {}
    if five is not None:
        windows["five_hour"] = {"utilization": five, "status": "allowed"}
    if seven is not None:
        windows["seven_day"] = {"utilization": seven, "status": "allowed"}
    value = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": windows}}
    value.update(extra)
    return value


def write(path, lines, mtime: float):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines)
    path.write_text(text + "\n", encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def point(when: str, five=None, seven=None) -> dict:
    return {"observed_utc": when, "five_hour": five, "seven_day": seven}


# ------------------------------------------------------------------ timeline


def test_timeline_returns_points_in_time_order_with_windows(tmp_path):
    older = write(tmp_path / "older.jsonl", [
        event(0.1),
        {"type": "assistant", "message": "never inspected"},
        "not json",
        event(0.2, 0.5),
    ], 1_000)
    newer = write(tmp_path / "newer.jsonl", [event(0.3, 0.7)], 2_000)

    points = ut.timeline([newer, older], iso(1))

    assert [p["five_hour"] for p in points] == [0.1, 0.2, 0.3]
    assert [p["seven_day"] for p in points] == [None, 0.5, 0.7]
    assert [p["observed_utc"] for p in points] == [iso(1_000), iso(1_000), iso(2_000)]
    assert all(set(p) == {"observed_utc", "five_hour", "seven_day"} for p in points)


def test_timeline_untimed_points_keep_file_order(tmp_path):
    path = write(tmp_path / "a.jsonl", [event(0.1), event(0.2), event(0.3)], BASE)

    points = ut.timeline([path], iso(BASE))

    assert [p["five_hour"] for p in points] == [0.1, 0.2, 0.3]
    assert {p["observed_utc"] for p in points} == {iso(BASE)}


def test_timeline_uses_the_lines_own_time_when_present(tmp_path):
    written = event(0.4, written_at=iso(1_000_000_000))
    stamped = event(0.5, timestamp=1_000_000_100)
    path = write(tmp_path / "a.jsonl", [written, stamped], 5_000)

    points = ut.timeline([path], iso(1))

    assert [p["observed_utc"] for p in points] == [iso(1_000_000_000), iso(1_000_000_100)]
    assert [p["five_hour"] for p in points] == [0.4, 0.5]


def test_timeline_sorts_by_observed_time(tmp_path):
    path = write(tmp_path / "a.jsonl", [
        event(0.9, written_at=iso(BASE + 7200)),
        event(0.1, written_at=iso(BASE)),
    ], BASE + 7200)

    assert [p["five_hour"] for p in ut.timeline([path], iso(1))] == [0.1, 0.9]


def test_timeline_falls_back_to_mtime_when_the_time_is_unusable(tmp_path):
    path = write(tmp_path / "a.jsonl", [event(0.2, written_at="not a time")], BASE)

    points = ut.timeline([path], iso(BASE))

    assert points[0]["observed_utc"] == iso(BASE)


def test_timeline_since_is_inclusive_and_unparseable_since_keeps_everything(tmp_path):
    files = [write(tmp_path / "1.jsonl", [event(0.1)], 1_000),
             write(tmp_path / "2.jsonl", [event(0.2)], 2_000),
             write(tmp_path / "3.jsonl", [event(0.3)], 3_000)]

    assert [p["five_hour"] for p in ut.timeline(files, iso(2_000))] == [0.2, 0.3]
    assert ut.timeline(files, iso(4_000)) == []
    assert [p["five_hour"] for p in ut.timeline(files, "not a time")] == [0.1, 0.2, 0.3]
    assert [p["five_hour"] for p in ut.timeline(files, None)] == [0.1, 0.2, 0.3]


def test_timeline_skips_missing_unreadable_and_malformed_inputs(tmp_path):
    missing = tmp_path / "missing.jsonl"
    directory = tmp_path / "dir.jsonl"
    directory.mkdir()
    malformed = write(tmp_path / "bad.jsonl",
                      ["not json", "[]", "null", json.dumps({"type": "result"})], 1_000)
    assert ut.timeline([missing, directory, malformed], iso(1)) == []

    bare = write(tmp_path / "bare.jsonl", [
        {"type": "rate_limit_event"},
        {"type": "rate_limit_event", "rate_limit_info": "nope"},
    ], 2_000)
    points = ut.timeline([bare], iso(1))
    assert len(points) == 2
    assert all(p["five_hour"] is None and p["seven_day"] is None for p in points)


def test_timeline_rejects_odd_window_values_but_keeps_numbers(tmp_path):
    odd = {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": True},
        "seven_day": {"utilization": "0.5"},
    }}}
    partial = {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
        "five_hour": {"utilization": 1},
        "seven_day": {"utilization": 0.25, "status": "allowed"},
    }}}
    path = write(tmp_path / "a.jsonl", [odd, partial], BASE)

    points = ut.timeline([path], iso(1))

    assert points[0]["five_hour"] is None and points[0]["seven_day"] is None
    assert points[1]["five_hour"] == 1.0 and isinstance(points[1]["five_hour"], float)
    assert points[1]["seven_day"] == 0.25


def test_timeline_decodes_invalid_utf8_without_raising(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_bytes(b"\xff\xfe not utf-8\n" + (json.dumps(event(0.3)) + "\n").encode("utf-8"))
    os.utime(path, (BASE, BASE))

    assert [p["five_hour"] for p in ut.timeline([path], iso(1))] == [0.3]


def test_timeline_with_no_files_is_empty():
    assert ut.timeline([], iso(BASE)) == []
    assert ut.timeline(None, iso(BASE)) == []


# -------------------------------------------------------------------- hourly


def test_hourly_takes_the_last_known_point_at_or_before_each_hour():
    points = [point(iso(BASE + 900), 0.2), point(iso(BASE + 2700), 0.3), point(iso(BASE + 4200), 0.4)]

    rows = ut.hourly(points, iso(BASE), iso(BASE + 7200))

    assert [r["hour_utc"] for r in rows] == [iso(BASE), iso(BASE + 3600), iso(BASE + 7200)]
    assert [r["five_hour"] for r in rows] == [None, 0.3, 0.4]
    assert rows[0]["observed_utc"] is None and rows[0]["seven_day"] is None
    assert rows[1]["observed_utc"] == iso(BASE + 2700)
    assert rows[2]["observed_utc"] == iso(BASE + 4200)


def test_hourly_counts_a_point_exactly_on_the_hour_and_carries_points_before_start():
    points = [point(iso(BASE - 3600), 0.1), point(iso(BASE), 0.5)]

    rows = ut.hourly(points, iso(BASE), iso(BASE))

    assert rows == [{"hour_utc": iso(BASE), "observed_utc": iso(BASE), "five_hour": 0.5, "seven_day": None}]
    assert ut.hourly([point(iso(BASE - 3600), 0.1)], iso(BASE), iso(BASE))[0]["five_hour"] == 0.1


def test_hourly_uses_only_full_hours_inside_the_bounds():
    partial_start = ut.hourly([], iso(BASE + 1800), iso(BASE + 5400))
    assert [r["hour_utc"] for r in partial_start] == [iso(BASE + 3600)]

    exact_end = ut.hourly([], iso(BASE), iso(BASE + 3600))
    assert [r["hour_utc"] for r in exact_end] == [iso(BASE), iso(BASE + 3600)]


def test_hourly_rejects_unusable_bounds_and_reversed_ranges():
    points = [point(iso(BASE), 0.5)]

    assert ut.hourly(points, "not a time", iso(BASE)) == []
    assert ut.hourly(points, iso(BASE), "not a time") == []
    assert ut.hourly(points, None, None) == []
    assert ut.hourly(points, iso(BASE + 3600), iso(BASE)) == []


def test_hourly_skips_malformed_points():
    points = [
        {"observed_utc": "not a time", "five_hour": 0.9},
        "nope",
        None,
        {"observed_utc": iso(BASE), "five_hour": 0.3, "seven_day": True},
    ]

    rows = ut.hourly(points, iso(BASE), iso(BASE))

    assert len(rows) == 1
    assert rows[0]["five_hour"] == 0.3
    assert rows[0]["seven_day"] is None


def test_hourly_end_to_end_over_timeline(tmp_path):
    path = write(tmp_path / "a.jsonl", [event(0.2), event(0.4, 0.8)], BASE)
    points = ut.timeline([path], iso(BASE))

    rows = ut.hourly(points, iso(BASE), iso(BASE + 3600))

    assert [r["five_hour"] for r in rows] == [0.4, 0.4]
    assert [r["seven_day"] for r in rows] == [0.8, 0.8]
