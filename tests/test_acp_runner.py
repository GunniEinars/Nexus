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


def _run(scenario: str, *, argv=("acp",), cancel=None, timeout_s=10.0, resume_session=None, log_path=None):
    events: list[dict] = []

    def on_event(event: dict) -> None:
        events.append(event)

    result = acp_runner.run_acp_worker(_launcher, list(argv), str(REPO), f"STUB-ACP: {scenario}",
                                       on_event, cancel, timeout_s, resume_session=resume_session,
                                       log_path=log_path)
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


# ------------------------------------------------------------------------------- ACP run log (D95 §5, R11B)


def test_run_log_writes_one_nexus_acp_line_per_delivered_event(tmp_path):
    log = tmp_path / "run.jsonl"
    result, events = _run("ok", log_path=log)

    assert result["error"] is None
    raw = log.read_text(encoding="utf-8")
    lines = [json.loads(line) for line in raw.splitlines()]
    assert len(lines) == len(events) == 7
    assert all(list(line) == ["nexus_acp"] for line in lines)  # the only key is nexus_acp
    assert [line["nexus_acp"] for line in lines] == events
    assert all(contracts.validate(line["nexus_acp"]) == [] for line in lines)
    assert raw.endswith("\n")  # one JSON line per event


def test_run_log_is_flushed_before_the_caller_sink_sees_the_event(tmp_path):
    log = tmp_path / "run.jsonl"
    pending: list[int] = []

    def on_event(event: dict) -> None:
        # The runner flushes the line before invoking the sink, so it is already on disk here.
        pending.append(len(log.read_text(encoding="utf-8").splitlines()))

    result = acp_runner.run_acp_worker(_launcher, ["acp"], str(REPO), "STUB-ACP: ok",
                                       on_event, None, 10.0, log_path=log)

    assert result["error"] is None
    assert pending == list(range(1, len(pending) + 1))
    assert len(pending) == 7


def test_unopenable_run_log_is_reported_before_any_agent_starts(tmp_path):
    launched: list[list[str]] = []

    def launcher(argv, cwd):
        launched.append(argv)
        raise AssertionError("the launcher must not be called when the run log cannot be opened")

    result = acp_runner.run_acp_worker(launcher, ["acp"], str(REPO), "STUB-ACP: ok", None, None, 5.0,
                                       log_path=tmp_path / "missing" / "run.jsonl")

    assert result["error"] is not None and "run log" in result["error"]
    assert result["stop_reason"] is None
    assert launched == []


#: Snapshot of the five manifest keys that existed before R4B added ``transports`` (byte-for-byte values).
ORIGINAL_TOP_LEVEL = {
    "schema": "nexus.exec-capabilities/1",
    "harness": {
        "id": "kilo",
        "tested_version": "7.8.40",
        "evidence": [
            "kilo run --help (7.8.40): --variant model variant (provider-specific reasoning effort)",
            "kilocode@4f54b94 packages/opencode/src/provider/transform.ts variants() (source read for 7.8.43; "
            "inferred for 7.8.40)",
            "docs/research/execution-profiles/capability-matrix.md \u00a72 Kilo + DeepSeek",
        ],
    },
    "roles": ["worker"],
    "controls": {
        "reasoning_effort": {
            "kind": "harness_variant",
            "cli": "--variant",
            "models": {
                "deepseek/deepseek-flash": {
                    "values": ["low", "medium", "high"],
                    "provider_effective": {"low": "low", "medium": "high", "high": "high"},
                    "warnings": {"medium": "DeepSeek maps medium to high"},
                    "default": {
                        "value": None,
                        "meaning": "flag omitted: DeepSeek default (thinking enabled, effort high)",
                    },
                }
            },
            "scope": "turn",
            "change_in_session": "next_attempt",
            "requires_restart": False,
            "invalid_value_behavior": "silently_ignored",
            "confirmation": {
                "effective_value": "none",
                "evidence": "Kilo step_finish reports reasoning tokens, never the effort",
            },
        }
    },
    "acp": {
        "command": ["kilo", "acp"],
        "protocol_version": 1,
        "qualified": "2026-12-05 (EVIDENCE: Kilo native cancellation over ACP)",
        "cancel": {
            "method": "session/cancel",
            "result": "stopReason=cancelled",
            "measured_latency_ms": [293, 425],
            "remote_stop_confirmed": False,
        },
        "resume": {"method": "session/load", "retains": ["model", "effort", "history"]},
        "reasoning_effort": {
            "config_id": "effort",
            "category": "thought_level",
            "values": ["low", "high", "max"],
            "session_default_observed": "low",
            "warning": "ACP sessions start at low; NEXUS must set the owner's effort explicitly (D48)",
        },
    },
}


def test_kilo_manifest_keeps_original_keys_and_adds_transports():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    assert set(manifest) == {"schema", "harness", "roles", "controls", "acp", "transports"}
    assert {key: manifest[key] for key in ORIGINAL_TOP_LEVEL} == ORIGINAL_TOP_LEVEL
    # the additive transport metadata: ACP is unchanged, headless is Kilo's real run invocation
    assert manifest["transports"]["acp"] == {"argv": ["acp"], "qualified": False}
    headless = manifest["transports"]["headless"]
    assert headless["argv"] == ["run", "--format", "json"]
    assert headless["per_run"] == ["--dir", "<worktree>", "-m", "<model>"]
    assert headless["source"] == "orch.py worker launch"
    assert headless["qualified"] == "2026-12-04 (EVIDENCE: Kilo 7.8.40 run/resume probes)"
