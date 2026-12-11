"""R14/CP15: the host watch between supervisor ticks (N62).

Clocks are synthetic numbers (no real sleep) and the network probe is injected (no network access in tests, AGENTS
rule 4). The normal path and every refusal or edge case the assignment names are covered (D26): first tick, normal
tick, a sleep gap reported once, network loss and return each reported once, the 60 s throttle, and a corrupt state
file. Extra edge cases cover missing folders, unusable fields, a backwards wall clock, a raising probe and the
absence of leftover temp files.
"""
from __future__ import annotations

import json

import pytest

import host_watch

WALL = 1_800_000_000.0
MONO = 5_000.0


def _checker(result, calls=None):
    """A ``check_network`` double; ``result`` may be a value or a callable, and each call is recorded."""
    def check():
        if calls is not None:
            calls.append(1)
        return result() if callable(result) else result
    return check


# ----------------------------------------------------------------------------------------------- legitimate path
def test_first_tick_starts_fresh_and_probes_the_network(tmp_path):
    state = tmp_path / "host-watch.json"
    calls = []
    result = host_watch.tick(state, WALL, MONO, _checker(True, calls))

    assert result == {"sleep_gap_s": None, "network_ok": True, "events": []}
    assert len(calls) == 1
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert saved["prev_wall"] == WALL
    assert saved["prev_mono"] == MONO
    assert saved["last_check_wall"] == WALL
    assert saved["network_ok"] is True


def test_normal_tick_reports_nothing_and_reuses_the_remembered_result(tmp_path):
    state = tmp_path / "host-watch.json"
    host_watch.tick(state, WALL, MONO, _checker(True))
    calls = []
    result = host_watch.tick(state, WALL + 10, MONO + 10, _checker(False, calls))

    assert result == {"sleep_gap_s": None, "network_ok": True, "events": []}
    assert calls == []  # inside the 60 s throttle: no new probe, remembered result reported


def test_missing_state_file_starts_fresh_and_creates_the_folder(tmp_path):
    state = tmp_path / "nested" / "host-watch.json"
    calls = []
    result = host_watch.tick(state, WALL, MONO, _checker(False, calls))

    assert result == {"sleep_gap_s": None, "network_ok": False, "events": []}
    assert len(calls) == 1
    assert state.is_file()


# ------------------------------------------------------------------------------------------------------ sleep gap
def test_sleep_gap_is_reported_once(tmp_path):
    state = tmp_path / "host-watch.json"
    host_watch.tick(state, WALL, MONO, _checker(True))

    slept = host_watch.tick(state, WALL + 600, MONO + 10, _checker(True))
    assert slept["sleep_gap_s"] == 590.0
    assert slept["events"] == [{"kind": "host_slept",
                                "detail": "the computer was asleep for 9 min"}]

    again = host_watch.tick(state, WALL + 610, MONO + 20, _checker(True))
    assert again["sleep_gap_s"] is None
    assert again["events"] == []


def test_small_clock_difference_is_not_a_sleep(tmp_path):
    state = tmp_path / "host-watch.json"
    host_watch.tick(state, WALL, MONO, _checker(True))
    result = host_watch.tick(state, WALL + 90, MONO, _checker(True))

    assert result["sleep_gap_s"] is None
    assert result["events"] == []


def test_sleep_gap_and_network_loss_can_share_one_tick(tmp_path):
    state = tmp_path / "host-watch.json"
    host_watch.tick(state, WALL, MONO, _checker(True))
    result = host_watch.tick(state, WALL + 600, MONO + 10, _checker(False))

    assert result["sleep_gap_s"] == 590.0
    assert [event["kind"] for event in result["events"]] == ["host_slept", "network_lost"]
    assert result["network_ok"] is False


# ------------------------------------------------------------------------------------------------- network changes
def test_network_loss_and_return_are_each_reported_once(tmp_path):
    state = tmp_path / "host-watch.json"
    calls = []
    current = {"wall": WALL}
    answers = {WALL: True, WALL + 61: False, WALL + 122: False, WALL + 183: True}

    def check():
        calls.append(current["wall"])
        return answers[current["wall"]]

    def at(wall):
        current["wall"] = wall
        return host_watch.tick(state, wall, MONO + (wall - WALL), check)

    assert at(WALL)["events"] == []                      # the first result is a baseline, not a change
    lost = at(WALL + 61)
    assert lost["network_ok"] is False
    assert lost["events"] == [{"kind": "network_lost", "detail": "the network connection was lost"}]
    assert at(WALL + 62)["events"] == []                 # throttled; nothing changed and no probe
    assert at(WALL + 122)["events"] == []                # probed again, still offline: not a new change
    back = at(WALL + 183)
    assert back["network_ok"] is True
    assert back["events"] == [{"kind": "network_back", "detail": "the network connection is back"}]
    assert at(WALL + 184)["events"] == []                # throttled after the recovery

    assert calls == [WALL, WALL + 61, WALL + 122, WALL + 183]


def test_network_is_checked_at_most_every_60_seconds(tmp_path):
    state = tmp_path / "host-watch.json"
    calls = []
    host_watch.tick(state, WALL, MONO, _checker(True, calls))
    host_watch.tick(state, WALL + 59, MONO + 59, _checker(False, calls))
    assert len(calls) == 1

    host_watch.tick(state, WALL + 60, MONO + 60, _checker(False, calls))
    assert len(calls) == 2


def test_backwards_wall_clock_restarts_the_interval_without_an_extra_probe(tmp_path):
    state = tmp_path / "host-watch.json"
    calls = []
    host_watch.tick(state, WALL, MONO, _checker(True, calls))

    assert host_watch.tick(state, WALL - 500, MONO - 500, _checker(False, calls))["network_ok"] is True
    assert len(calls) == 1  # the correction adjusts the reference instead of probing
    host_watch.tick(state, WALL - 440, MONO - 440, _checker(False, calls))
    assert len(calls) == 2  # 60 s after the restarted reference


def test_raising_probe_is_read_as_unreachable_and_does_not_crash(tmp_path):
    state = tmp_path / "host-watch.json"

    def boom():
        raise OSError("the probe could not run")

    result = host_watch.tick(state, WALL, MONO, boom)
    assert result == {"sleep_gap_s": None, "network_ok": False, "events": []}
    assert json.loads(state.read_text(encoding="utf-8"))["network_ok"] is False


# ----------------------------------------------------------------------------------------------- corrupt samples
@pytest.mark.parametrize("content", ["not json at all", "{", "[1, 2, 3]", '"text"', "null", ""])
def test_corrupt_state_file_starts_fresh(tmp_path, content):
    state = tmp_path / "host-watch.json"
    state.write_text(content, encoding="utf-8")
    calls = []
    result = host_watch.tick(state, WALL, MONO, _checker(True, calls))

    assert result == {"sleep_gap_s": None, "network_ok": True, "events": []}
    assert len(calls) == 1
    assert json.loads(state.read_text(encoding="utf-8"))["prev_wall"] == WALL


def test_state_file_with_unusable_fields_starts_fresh(tmp_path):
    state = tmp_path / "host-watch.json"
    state.write_text(json.dumps({"prev_wall": "yesterday", "prev_mono": None, "network_ok": "yes",
                                 "last_check_wall": True}), encoding="utf-8")
    calls = []
    result = host_watch.tick(state, WALL, MONO, _checker(True, calls))

    assert result == {"sleep_gap_s": None, "network_ok": True, "events": []}
    assert len(calls) == 1


def test_successful_tick_leaves_no_temporary_file_behind(tmp_path):
    state = tmp_path / "host-watch.json"
    host_watch.tick(state, WALL, MONO, _checker(True))
    assert [p.name for p in tmp_path.iterdir()] == ["host-watch.json"]
