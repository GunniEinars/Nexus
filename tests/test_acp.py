"""ACP client tests against ``tests/stubs/stub_acp_agent.py`` (no real agent, no network, no paid session).

Every legitimate path (D26) is exercised as well as the hostile ones: a complete turn, an allowed and a denied
permission, an in-band cancel, oversize/invalid/crash handling, a response timeout and refused client methods.
The launcher is injected; the only processes started are the stub interpreters the tests own and close.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import acp
import contracts

ROOT = Path(__file__).resolve().parent
STUB = ROOT / "stubs" / "stub_acp_agent.py"
REPO = ROOT.parent


def _launcher(argv, cwd):
    return subprocess.Popen([sys.executable, str(STUB), *argv], cwd=cwd,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


@pytest.fixture
def make_client():
    clients: list[acp.AcpClient] = []

    def factory(**kwargs) -> acp.AcpClient:
        argv = list(kwargs.pop("argv", ["acp"]))
        kwargs.setdefault("response_timeout", 5.0)
        kwargs.setdefault("close_grace", 2.0)
        client = acp.AcpClient(_launcher, argv, str(REPO), **kwargs)
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.close()


def _start(client: acp.AcpClient) -> str:
    result = client.initialize()
    assert result["protocolVersion"] == acp.PROTOCOL_VERSION
    return client.new_session(str(REPO))


def test_legitimate_turn_end_to_end(make_client):
    client = make_client()
    session = _start(client)

    events: list[dict] = []
    stop_reason = client.prompt(session, "STUB-ACP: ok", events.append)

    assert stop_reason == "end_turn"
    assert [event["kind"] for event in events] == [
        "message.final",       # hello-1
        "message.final",       # hello-2
        "reasoning.observed",  # plan (counts only)
        "tool.started",        # tool_call
        "tool.progress",       # tool_call_update in_progress
        "tool.completed",      # tool_call_update completed
        "reasoning.observed",  # agent_thought_chunk
    ]
    assert [event.get("content") for event in events[:2]] == ["hello-1", "hello-2"]
    assert events[3]["payload"] == {"tool": "read_file", "call_id": "call-1", "status": "pending"}
    assert events[5]["payload"] == {"tool": "read_file", "call_id": "call-1", "status": "completed"}
    assert all(contracts.validate(event) == [] for event in events)
    # The agent is still running after a normal turn; the fixture's close() ends it.
    assert client.pid is not None and client._handle.poll() is None


def test_permission_default_policy_denies(make_client):
    client = make_client()
    session = _start(client)

    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: permission", events.append) == "end_turn"
    text = "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")
    assert "permission-outcome:selected:reject-once" in text


def test_permission_allow_policy_selects_allow_option(make_client):
    seen: list[dict] = []

    def allow_once(request: dict) -> str:
        seen.append(request)
        return "allow-once"

    client = make_client(permission_policy=allow_once)
    session = _start(client)

    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: permission", events.append) == "end_turn"
    text = "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")
    assert "permission-outcome:selected:allow-once" in text
    assert seen and seen[0]["toolCall"]["toolCallId"] == "call-permission"
    assert [option["optionId"] for option in seen[0]["options"]] == ["allow-once", "reject-once"]


def test_permission_policy_cannot_select_an_unoffered_option(make_client):
    client = make_client(permission_policy=lambda request: "allow-always")
    session = _start(client)

    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: permission", events.append) == "end_turn"
    text = "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")
    # An id the agent never offered falls back to the reject option, never to approval.
    assert "permission-outcome:selected:reject-once" in text


def test_cancel_mid_turn_returns_cancelled_and_process_stays_clean(make_client):
    client = make_client(response_timeout=10.0)
    session = _start(client)

    events: list[dict] = []

    def on_event(event: dict) -> None:
        events.append(event)
        if len(events) == 1:
            client.cancel(session)

    assert client.prompt(session, "STUB-ACP: cancel", on_event) == "cancelled"
    assert events  # at least one streamed chunk arrived before the cancel
    assert client._handle.poll() is None  # the agent is still running after cancelling the turn
    client.close()
    assert client._handle.poll() is not None  # close() ended the process it started


def test_oversize_line_is_rejected_with_an_error_event(make_client):
    client = make_client()
    session = _start(client)

    events: list[dict] = []
    with pytest.raises(acp.AcpMessageTooLargeError):
        client.prompt(session, "STUB-ACP: oversize", events.append)

    assert client.oversize_lines >= 1
    assert any(event["kind"] == "error.provider" and event["payload"]["category"] == "oversize_message"
               for event in events)
    assert any(event["kind"] == "message.final" and event.get("content") == "before-oversize" for event in events)


def test_invalid_json_lines_are_skipped_and_counted(make_client):
    client = make_client()
    session = _start(client)

    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: invalid", events.append) == "end_turn"
    assert client.invalid_json_lines == 1
    contents = [event.get("content") for event in events if event["kind"] == "message.final"]
    assert "before-invalid" in contents and "after-invalid" in contents


def test_agent_crash_mid_turn_raises_cleanly(make_client):
    client = make_client()
    session = _start(client)

    with pytest.raises(acp.AcpClosedError):
        client.prompt(session, "STUB-ACP: crash", None)
    # It exited (os._exit(3)) and nothing hangs; wait() reaps the process the test owns.
    assert client._handle.wait(timeout=2) == 3


def test_response_timeout_raises_a_clear_error(make_client):
    # D109 (2026-12-07): a 0.3 s client-wide timeout also bounded `initialize`, which a contended gate run could not
    # meet (the stub agent's startup); the timeout under test is the prompt's, so only the prompt gets 0.3 s.
    client = make_client(response_timeout=30.0)
    session = _start(client)

    with pytest.raises(acp.AcpTimeoutError) as caught:
        client.prompt(session, "STUB-ACP: hang", None, timeout=0.3)
    assert "session/prompt" in str(caught.value)


def test_client_fs_and_terminal_requests_are_refused(make_client):
    client = make_client()
    session = _start(client)

    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: clientmethods", events.append) == "end_turn"
    text = "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")
    assert "client-errors:fs=-32601;terminal=-32601" in text


def test_close_is_idempotent(make_client):
    client = make_client()
    _start(client)
    client.close()
    client.close()
    assert client._handle.poll() is not None


def _message_text(events: list[dict]) -> str:
    return "".join(event.get("content") or "" for event in events if event["kind"] == "message.final")


def test_load_session_when_advertised_sends_session_load(make_client):
    client = make_client()
    result = client.initialize()
    assert result["agentCapabilities"]["loadSession"] is True

    assert client.load_session("stub-session-7", str(REPO)) == "stub-session-7"
    events: list[dict] = []
    assert client.prompt("stub-session-7", "STUB-ACP: loads", events.append) == "end_turn"
    text = _message_text(events)
    assert "loads:1" in text          # exactly one session/load reached the agent
    assert "loaded:yes" in text       # the prompt ran on the loaded session
    assert all(contracts.validate(event) == [] for event in events)


def test_load_session_refused_without_capability_and_nothing_is_sent(make_client):
    client = make_client(argv=["acp", "--no-load-session"])
    result = client.initialize()
    assert result["agentCapabilities"]["loadSession"] is False

    with pytest.raises(acp.AcpError) as caught:
        client.load_session("stub-session-1", str(REPO))
    assert "loadSession" in str(caught.value) or "session/load" in str(caught.value)

    session = client.new_session(str(REPO))
    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: loads", events.append) == "end_turn"
    text = _message_text(events)
    assert "loads:0" in text          # the refused call wrote nothing
    assert "loaded:no" in text


def test_load_session_validates_the_session_id_before_sending(make_client):
    client = make_client()
    client.initialize()
    for bad in ["", "stub session", "stub\nsession", "x" * 257, 123, None]:
        with pytest.raises(ValueError):
            client.load_session(bad, str(REPO))

    session = client.new_session(str(REPO))
    events: list[dict] = []
    assert client.prompt(session, "STUB-ACP: loads", events.append) == "end_turn"
    assert "loads:0" in _message_text(events)  # no malformed id was written


def test_load_session_requires_initialize(make_client):
    client = make_client()
    with pytest.raises(acp.AcpError):
        client.load_session("stub-session-1", str(REPO))
