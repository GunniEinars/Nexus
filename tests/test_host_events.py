"""CP15/R14: sleep/hibernate and network-loss detection (N11).

Sleep is exercised with synthetic clock numbers (no real sleep), and reachability against a local listening socket
and a closed loopback port only -- no external network (AGENTS rule 4). Every refusal path has a test (D26).
"""
from __future__ import annotations

import socket

import pytest

import host_events

WALL = 1_800_000_000.0


def _gap(wall_delta: float, mono_delta: float, **over) -> dict | None:
    return host_events.gap(WALL, 100.0, WALL + wall_delta, 100.0 + mono_delta, **over)


# ---------------------------------------------------------------------------------------------- gap: legitimate path
def test_gap_detects_sleep_and_explains_it():
    result = host_events.gap(1_800_000_000.0, 100.0, 1_800_002_830.0, 110.0)
    assert result == {"kind": "sleep", "seconds": 2820.0,
                      "reason": "the computer was asleep for 47 min"}


def test_gap_awake_tick_is_not_a_gap():
    assert _gap(60.0, 60.0) is None


def test_gap_below_threshold_is_not_a_gap():
    assert _gap(90.0, 0.0) is None


def test_gap_at_threshold_is_detected():
    result = _gap(120.0, 0.0)
    assert result is not None
    assert result["kind"] == "sleep"
    assert result["seconds"] == 120.0
    assert result["reason"] == "the computer was asleep for 2 min"


def test_gap_custom_threshold():
    assert _gap(300.0, 0.0, threshold_s=200)["seconds"] == 300.0
    assert _gap(300.0, 0.0, threshold_s=400) is None


def test_gap_reason_hours_and_minutes():
    result = _gap(9000.0, 0.0)
    assert result["seconds"] == 9000.0
    assert result["reason"] == "the computer was asleep for 2 h 30 min"


def test_gap_reason_seconds_below_a_minute():
    result = _gap(45.0, 0.0, threshold_s=10)
    assert result["seconds"] == 45.0
    assert result["reason"] == "the computer was asleep for 45 s"


def test_gap_seconds_is_rounded_to_a_tenth():
    result = _gap(130.375, 0.25)
    assert result["seconds"] == 130.1


# ---------------------------------------------------------------------------------------------- gap: refusals
def test_gap_wall_clock_moved_backwards_is_not_a_gap():
    assert _gap(-300.0, 1.0) is None


def test_gap_monotonic_clock_moved_backwards_is_not_a_gap():
    assert _gap(300.0, -1.0) is None


@pytest.mark.parametrize("value", [None, "100", True, [1.0]])
def test_gap_non_numeric_clock_returns_none(value):
    assert host_events.gap(value, 100.0, WALL + 300.0, 100.0) is None
    assert host_events.gap(WALL, 100.0, value, 100.0) is None


@pytest.mark.parametrize("value", [None, "120", True, [120]])
def test_gap_invalid_threshold_returns_none(value):
    assert host_events.gap(WALL, 100.0, WALL + 300.0, 100.0, threshold_s=value) is None


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_gap_non_finite_clock_returns_none(value):
    assert host_events.gap(WALL, 100.0, value, 100.0) is None
    assert host_events.gap(WALL, 100.0, WALL + 300.0, value) is None


# ---------------------------------------------------------------------------------------- reachable: friendly cases
def _listening_socket() -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    return listener


def test_reachable_local_listening_socket():
    listener = _listening_socket()
    try:
        port = listener.getsockname()[1]
        assert host_events.reachable("127.0.0.1", port) is True
    finally:
        listener.close()


def test_reachable_closed_port_is_false():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    assert host_events.reachable("127.0.0.1", port) is False


# ---------------------------------------------------------------------------------------- reachable: refusals
@pytest.mark.parametrize("host", ["", "   ", None, 123, ["127.0.0.1"]])
def test_reachable_rejects_an_invalid_host(host):
    assert host_events.reachable(host, 443) is False


@pytest.mark.parametrize("port", [0, -1, 70000, "443", 443.5, True])
def test_reachable_rejects_an_invalid_port(port):
    assert host_events.reachable("127.0.0.1", port) is False


# ---------------------------------------------------------------------------------------------- network_state
def _fake(answer, calls=None):
    def fake(host, port=host_events.DEFAULT_PORT, timeout=3.0):
        if calls is not None:
            calls.append((host, port))
        return answer(host, port) if callable(answer) else answer
    return fake


def test_network_state_online_on_first_host(monkeypatch):
    monkeypatch.setattr(host_events, "reachable", _fake(True))
    assert host_events.network_state(["api.deepseek.com"]) == {
        "online": True, "reason": "api.deepseek.com is reachable"}


def test_network_state_online_stops_after_the_first_answer(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(True, calls))
    state = host_events.network_state(["a.example", "b.example"])
    assert state == {"online": True, "reason": "a.example is reachable"}
    assert calls == [("a.example", 443)]


def test_network_state_fails_over_to_a_later_host(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(lambda host, port: host == "b.example", calls))
    state = host_events.network_state(["a.example", "b.example"])
    assert state == {"online": True, "reason": "b.example is reachable"}
    assert calls == [("a.example", 443), ("b.example", 443)]


def test_network_state_offline_with_one_host(monkeypatch):
    monkeypatch.setattr(host_events, "reachable", _fake(False))
    assert host_events.network_state(["api.example"]) == {
        "online": False, "reason": "api.example is not reachable"}


def test_network_state_offline_lists_what_was_tried(monkeypatch):
    monkeypatch.setattr(host_events, "reachable", _fake(False))
    state = host_events.network_state(["a.example", "b.example"])
    assert state["online"] is False
    assert "none of the 2 probe hosts answered" in state["reason"]
    assert "a.example" in state["reason"] and "b.example" in state["reason"]


@pytest.mark.parametrize("hosts", [[], None, "api.example", 5, [None, "", "   ", 7]])
def test_network_state_without_usable_hosts(hosts):
    assert host_events.network_state(hosts) == {
        "online": False, "reason": "no probe hosts are configured"}


def test_network_state_parses_explicit_ports(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(False, calls))
    state = host_events.network_state(["api.deepseek.com:8443", "api.openai.com"])
    assert calls == [("api.deepseek.com", 8443), ("api.openai.com", 443)]
    assert state["online"] is False


def test_network_state_parses_bracketed_ipv6(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(False, calls))
    host_events.network_state(["[::1]:9443"])
    assert calls == [("::1", 9443)]


def test_network_state_treats_a_bare_ipv6_as_a_host(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(False, calls))
    host_events.network_state(["::1"])
    assert calls == [("::1", 443)]


def test_network_state_ignores_blank_entries_but_probes_the_rest(monkeypatch):
    calls = []
    monkeypatch.setattr(host_events, "reachable", _fake(False, calls))
    host_events.network_state([None, "", "   ", 7, "only.example"])
    assert calls == [("only.example", 443)]


def test_network_state_offline_reason_summarises_many_hosts(monkeypatch):
    monkeypatch.setattr(host_events, "reachable", _fake(False))
    state = host_events.network_state([f"h{i}.example" for i in range(6)])
    assert state["online"] is False
    assert "none of the 6 probe hosts answered" in state["reason"]
    assert "6 in total" in state["reason"]
