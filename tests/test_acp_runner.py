"""``acp_runner.run_acp_worker`` tests against ``tests/stubs/stub_acp_agent.py``.

No real agent, provider, network or paid session is used: every launch is the stub interpreter through the injected
launcher, and the runner closes each transport it opened. The suite covers the legitimate turn (including a normal
tool event, D26), cancellation and its bounded grace, session load and the non-advertised fallback, malformed input
and responses, the oversize guard, the overall timeout, permission denial by default, and the adapter manifest.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import acp_runner
import contracts

ROOT = Path(__file__).resolve().parent
STUB = ROOT / "stubs" / "stub_acp_agent.py"
REPO = ROOT.parent
MANIFEST = REPO / "config" / "adapters" / "kilo.json"


def _launcher(argv, cwd):
    return subprocess.Popen([sys.executable, str(STUB), *argv], cwd=cwd,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def _run(scenario: str, *, argv=("acp",), cancel=None, timeout_s=10.0, resume_session=None):
    events: list[dict] = []

    def on_event(event: dict) -> None:
        events.append(event)

    result = acp_runner.run_acp_worker(_launcher, list(argv), str(REPO), f"STUB-ACP: {scenario}",
                                       on_event, cancel, timeout_s, resume_session=resume_session)
    return result, events


def _message_text(events: list[dict]) -> str:
    return "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")


def test_legitimate_turn_end_to_end_delivers_ordered_events():
    result, events = _run("ok")

    assert result["error"] is None
    assert result["stop_reason"] == "end_turn"
    assert result["cancelled"] is False
    assert result["resumed"] is False
    assert result["session_id"].startswith("stub-session-")
    assert [event["kind"] for event in events] == [
        "message.final",       # hello-1
        "message.final",       # hello-2
        "reasoning.observed",  # plan (counts only)
        "tool.started",        # tool_call (the legitimate tool path, D26)
        "tool.progress",       # tool_call_update in_progress
        "tool.completed",      # tool_call_update completed
        "reasoning.observed",  # agent_thought_chunk
    ]
    assert [event.get("content") for event in events[:2]] == ["hello-1", "hello-2"]
    assert events[3]["payload"] == {"tool": "read_file", "call_id": "call-1", "status": "pending"}
    assert events[4]["payload"] == {"tool": "read_file", "call_id": "call-1", "status": "in_progress"}
    assert events[5]["payload"] == {"tool": "read_file", "call_id": "call-1", "status": "completed"}
    assert all(contracts.validate(event) == [] for event in events)


def test_permission_request_is_denied_by_default():
    result, events = _run("permission")

    assert result["error"] is None
    assert result["stop_reason"] == "end_turn"
    # deny_all selects the agent's reject option rather than allowing the tool
    assert "permission-outcome:selected:reject-once" in _message_text(events)


def test_cancel_sends_session_cancel_and_reports_cancelled():
    cancel = threading.Event()

    def on_event(event: dict) -> None:
        events.append(event)
        cancel.set()

    events: list[dict] = []
    result = acp_runner.run_acp_worker(_launcher, ["acp"], str(REPO), "STUB-ACP: cancel",
                                       on_event, cancel, 10.0)
    assert result["stop_reason"] == "cancelled"
    assert result["cancelled"] is True
    assert result["error"] is None
    assert events  # at least one streamed chunk arrived before the cancel


def test_cancel_wait_is_bounded_when_the_agent_ignores_it(monkeypatch):
    monkeypatch.setattr(acp_runner, "_CANCEL_GRACE_S", 0.3)
    cancel = threading.Event()

    def on_event(event: dict) -> None:
        events.append(event)
        cancel.set()

    events: list[dict] = []
    started = time.monotonic()
    result = acp_runner.run_acp_worker(_launcher, ["acp"], str(REPO), "STUB-ACP: stubborn",
                                       on_event, cancel, 20.0)
    elapsed = time.monotonic() - started

    assert elapsed < 3.0                     # far below the 20 s overall timeout
    assert result["cancelled"] is True
    assert result["stop_reason"] is None
    assert result["error"] and "cancel" in result["error"]


def test_load_session_is_used_when_advertised():
    result, events = _run("loads", resume_session="stub-session-42")

    assert result["error"] is None
    assert result["resumed"] is True
    assert result["session_id"] == "stub-session-42"
    assert result["stop_reason"] == "end_turn"
    text = _message_text(events)
    assert "loads:1" in text
    assert "loaded:yes" in text


def test_resume_falls_back_to_a_new_session_when_load_is_not_advertised():
    result, events = _run("loads", argv=("acp", "--no-load-session"),
                          resume_session="stub-session-42")

    assert result["error"] is None
    assert result["resumed"] is False
    assert result["session_id"].startswith("stub-session-")
    assert result["session_id"] != "stub-session-42"
    text = _message_text(events)
    assert "loads:0" in text     # nothing was sent
    assert "loaded:no" in text


def test_malformed_json_lines_do_not_crash_the_turn():
    result, events = _run("invalid")

    assert result["error"] is None
    assert result["stop_reason"] == "end_turn"
    text = _message_text(events)
    assert "before-invalid" in text and "after-invalid" in text


def test_malformed_prompt_response_is_reported_not_raised():
    result, _events = _run("ok", argv=("acp", "--malformed-prompt"))

    assert result["stop_reason"] is None
    assert result["error"] is not None
    assert "stopReason" in result["error"]


def test_oversize_message_is_refused_with_an_error():
    result, events = _run("oversize", timeout_s=10.0)

    assert result["error"] is not None
    assert "max_message_bytes" in result["error"] or "exceeded" in result["error"]
    assert result["stop_reason"] is None
    assert any(event["kind"] == "error.provider" and event["payload"]["category"] == "oversize_message"
               for event in events)


def test_overall_timeout_closes_the_transport_and_returns_an_error():
    started = time.monotonic()
    result, _events = _run("hang", timeout_s=0.4)
    elapsed = time.monotonic() - started

    assert elapsed < 5.0
    assert result["error"] is not None
    assert "timed out" in result["error"].lower()
    assert result["stop_reason"] is None
    assert result["cancelled"] is False


def test_launcher_failure_is_reported_not_raised():
    def failing_launcher(argv, cwd):
        raise OSError("cannot start the stub")

    result = acp_runner.run_acp_worker(failing_launcher, ["acp"], str(REPO), "STUB-ACP: ok",
                                       None, None, 5.0)
    assert result["error"] is not None and "OSError" in result["error"]
    assert result["stop_reason"] is None


def test_kilo_manifest_keeps_original_keys_and_adds_transports():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    assert set(manifest) == {"schema", "harness", "roles", "controls", "acp", "transports"}
    assert manifest["schema"] == "nexus.exec-capabilities/1"
    assert manifest["harness"]["id"] == "kilo"
    assert manifest["harness"]["tested_version"] == "7.8.40"
    assert manifest["roles"] == ["worker"]
    assert manifest["controls"]["reasoning_effort"]["cli"] == "--variant"
    # the original ACP block is unchanged
    assert manifest["acp"]["command"] == ["kilo", "acp"]
    assert manifest["acp"]["protocol_version"] == 1
    assert manifest["acp"]["cancel"]["method"] == "session/cancel"
    assert manifest["acp"]["resume"]["method"] == "session/load"
    assert manifest["acp"]["reasoning_effort"]["config_id"] == "effort"
    # the additive transport metadata
    assert manifest["transports"]["acp"] == {"argv": ["acp"], "qualified": False}
    assert manifest["transports"]["headless"] == {"command": ["kilo", "acp"]}
