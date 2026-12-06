"""Deterministic ACP agent stub for ``tests/test_acp.py`` (standard library only, no model, no network).

Speaks Agent Client Protocol v1 as newline-delimited JSON-RPC 2.0 on stdin/stdout. It answers ``initialize``,
``session/new`` and ``session/prompt``; streams ``session/update`` notifications; can ask the client for a
permission and report the outcome; honours ``session/cancel``; and can emit an oversized line, an invalid JSON
line, a client fs/terminal request, or crash itself, all chosen by the prompt text.

The scenario is ``STUB-ACP: <scenario>`` in the prompt text (case-insensitive), or ``STUB_ACP_SCENARIO`` in the
environment. Scenarios:

  ok            two message chunks, a plan, a tool call with two updates, a thought chunk, then ``end_turn``
  permission    asks ``session/request_permission``, then reports the outcome in an assistant message chunk
  cancel        streams chunks until ``session/cancel`` arrives, then answers ``cancelled``
  stubborn      one chunk, then ignores ``session/cancel`` forever (bounds the runner's cancel grace)
  oversize      one chunk, then a single line larger than the client's default 1 MiB limit
  invalid       one chunk, one non-JSON line, one more chunk, then ``end_turn``
  crash         one chunk, then the agent process exits abruptly (exit code 3) mid-turn
  hang          never answers the prompt; answers ``cancelled`` if the client cancels
  clientmethods asks ``fs/read_text_file`` and ``terminal/create`` and reports each JSON-RPC error code
  loads         reports how many ``session/load`` requests have been received and whether this session was loaded

Test-only stub switches (passed after the script, alongside the harness argv):

  --no-load-session   advertise ``agentCapabilities.loadSession: false``
  --malformed-prompt  answer ``session/prompt`` with an empty result (no ``stopReason``)
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time

_STDOUT = sys.stdout.buffer
_STDIN = sys.stdin.buffer
_WRITE_LOCK = threading.Lock()
_NEXT_ID = 0
_WAITERS: dict[int, dict] = {}
_WAITERS_LOCK = threading.Lock()
_CANCEL: dict[str, threading.Event] = {}
_STOP = threading.Event()
_LOADS = 0
_LOADED: set[str] = set()
_ARGV = [str(arg) for arg in sys.argv[1:]]
_LOAD_SESSION_CAPABLE = "--no-load-session" not in _ARGV and \
    os.environ.get("STUB_ACP_LOAD_SESSION", "1") != "0"


def _write(message: dict) -> bool:
    data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    return _write_raw(data)


def _write_raw(data: bytes) -> bool:
    try:
        with _WRITE_LOCK:
            _STDOUT.write(data)
            _STDOUT.flush()
        return True
    except (OSError, ValueError):
        _STOP.set()
        return False


def _result(request_id, result: dict) -> None:
    _write({"jsonrpc": "2.0", "id": request_id, "result": result})


def _error(request_id, code: int, message: str) -> None:
    _write({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})


def _request(method: str, params: dict, timeout: float = 5.0) -> dict | None:
    """Send a client request and wait for its response (routed by the stdin loop)."""
    global _NEXT_ID
    with _WAITERS_LOCK:
        _NEXT_ID += 1
        request_id = _NEXT_ID
    holder = {"event": threading.Event(), "message": None}
    with _WAITERS_LOCK:
        _WAITERS[request_id] = holder
    if not _write({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}):
        with _WAITERS_LOCK:
            _WAITERS.pop(request_id, None)
        return None
    holder["event"].wait(timeout)
    with _WAITERS_LOCK:
        _WAITERS.pop(request_id, None)
    return holder["message"]


def _update(session_id: str, update: dict) -> None:
    _write({"jsonrpc": "2.0", "method": "session/update",
            "params": {"sessionId": session_id, "update": update}})


def _chunk(session_id: str, text: str) -> None:
    _update(session_id, {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}})


def _outcome(response: dict | None) -> dict:
    if not isinstance(response, dict):
        return {"outcome": "none"}
    result = response.get("result")
    if isinstance(result, dict) and isinstance(result.get("outcome"), dict):
        return result["outcome"]
    error = response.get("error")
    if isinstance(error, dict):
        return {"outcome": "error", "code": error.get("code")}
    return {"outcome": "none"}


def _error_code(response: dict | None) -> str:
    if isinstance(response, dict) and isinstance(response.get("error"), dict):
        return str(response["error"].get("code"))
    if isinstance(response, dict) and "result" in response:
        return "result"
    return "none"


def _scenario(prompt_text: str) -> str:
    match = re.search(r"STUB-ACP:\s*([A-Za-z_-]+)", prompt_text)
    if match:
        return match.group(1).lower()
    return os.environ.get("STUB_ACP_SCENARIO", "ok").lower()


def _prompt_text(params: dict) -> str:
    blocks = params.get("prompt")
    if not isinstance(blocks, list):
        return ""
    parts = []
    for block in blocks:
        if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
            parts.append(block["text"])
    return "\n".join(parts)


def _ask_permission(session_id: str) -> dict:
    options = [
        {"optionId": "allow-once", "name": "Allow once", "kind": "allow_once"},
        {"optionId": "reject-once", "name": "Reject", "kind": "reject_once"},
    ]
    response = _request("session/request_permission", {
        "sessionId": session_id,
        "toolCall": {"toolCallId": "call-permission"},
        "options": options,
    })
    return _outcome(response)


def _run_prompt(request_id, session_id: str, scenario: str, cancelled: threading.Event) -> None:
    if scenario == "ok":
        _chunk(session_id, "hello-1")
        _chunk(session_id, "hello-2")
        _update(session_id, {"sessionUpdate": "plan", "entries": [
            {"content": "Read the file", "priority": "high", "status": "pending"},
            {"content": "Apply the change", "priority": "medium", "status": "pending"},
        ]})
        _update(session_id, {"sessionUpdate": "tool_call", "toolCallId": "call-1",
                             "title": "Read the file", "name": "read_file", "kind": "read",
                             "status": "pending"})
        _update(session_id, {"sessionUpdate": "tool_call_update", "toolCallId": "call-1",
                             "status": "in_progress"})
        _update(session_id, {"sessionUpdate": "tool_call_update", "toolCallId": "call-1",
                             "status": "completed"})
        _update(session_id, {"sessionUpdate": "agent_thought_chunk",
                             "content": {"type": "text", "text": "thinking"}})
        _result(request_id, {"stopReason": "end_turn"})
    elif scenario == "permission":
        outcome = _ask_permission(session_id)
        option = outcome.get("optionId")
        if outcome.get("outcome") == "selected":
            _chunk(session_id, f"permission-outcome:selected:{option}")
        else:
            _chunk(session_id, f"permission-outcome:{outcome.get('outcome')}:")
        _result(request_id, {"stopReason": "end_turn"})
    elif scenario == "cancel":
        index = 0
        while index < 200 and not cancelled.is_set():
            _chunk(session_id, f"cancel-chunk-{index}")
            index += 1
            cancelled.wait(0.02)
        _result(request_id, {"stopReason": "cancelled" if cancelled.is_set() else "end_turn"})
    elif scenario == "stubborn":
        _chunk(session_id, "stubborn-1")
        while not _STOP.is_set():  # deliberately ignores session/cancel
            time.sleep(0.02)
    elif scenario == "oversize":
        _chunk(session_id, "before-oversize")
        huge = json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {
            "sessionId": session_id,
            "update": {"sessionUpdate": "agent_message_chunk",
                       "content": {"type": "text", "text": "x" * (1_048_576 + 64)}}}})
        _write_raw(huge.encode("utf-8") + b"\n")
        time.sleep(0.2)
        _result(request_id, {"stopReason": "end_turn"})
    elif scenario == "invalid":
        _chunk(session_id, "before-invalid")
        _write_raw(b"this is not a JSON-RPC message\n")
        _chunk(session_id, "after-invalid")
        _result(request_id, {"stopReason": "end_turn"})
    elif scenario == "crash":
        _chunk(session_id, "about-to-crash")
        time.sleep(0.05)
        os._exit(3)
    elif scenario == "hang":
        while not _STOP.is_set() and not cancelled.is_set():
            time.sleep(0.02)
        if cancelled.is_set():
            _result(request_id, {"stopReason": "cancelled"})
    elif scenario == "clientmethods":
        fs = _request("fs/read_text_file", {"sessionId": session_id, "path": "/tmp/x", "line": 1, "limit": 1})
        terminal = _request("terminal/create", {"sessionId": session_id, "command": "echo", "args": ["hi"]})
        _chunk(session_id, f"client-errors:fs={_error_code(fs)};terminal={_error_code(terminal)}")
        _result(request_id, {"stopReason": "end_turn"})
    elif scenario == "loads":
        _chunk(session_id, f"loads:{_LOADS}")
        _chunk(session_id, "loaded:yes" if session_id in _LOADED else "loaded:no")
        _result(request_id, {"stopReason": "end_turn"})
    else:
        _chunk(session_id, f"unknown-scenario:{scenario}")
        _result(request_id, {"stopReason": "end_turn"})


def _handle_prompt(message: dict) -> None:
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    session_id = params.get("sessionId")
    if not isinstance(session_id, str) or not session_id:
        _error(message.get("id"), -32602, "sessionId is required")
        return
    cancelled = _CANCEL.setdefault(session_id, threading.Event())
    scenario = _scenario(_prompt_text(params))
    threading.Thread(target=_run_prompt, args=(message.get("id"), session_id, scenario, cancelled),
                     name="stub-prompt", daemon=True).start()


def main() -> int:
    global _LOADS
    session_counter = 0
    for raw in _STDIN:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue  # invalid client input is ignored by the stub
        if not isinstance(message, dict):
            continue
        method = message.get("method")
        if method is None:
            if "id" in message:
                with _WAITERS_LOCK:
                    holder = _WAITERS.get(message["id"])
                if holder is not None:
                    holder["message"] = message
                    holder["event"].set()
            continue
        request_id = message.get("id")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if method == "initialize":
            _result(request_id, {
                "protocolVersion": 1,
                "agentCapabilities": {"loadSession": _LOAD_SESSION_CAPABLE,
                                      "promptCapabilities": {"image": False, "audio": False,
                                                             "embeddedContext": False}},
                "agentInfo": {"name": "stub-acp-agent", "version": "0.1.0"},
                "authMethods": [],
            })
        elif method == "session/new":
            session_counter += 1
            session_id = f"stub-session-{session_counter}"
            _CANCEL.setdefault(session_id, threading.Event())
            _result(request_id, {"sessionId": session_id})
        elif method == "session/load":
            session_id = params.get("sessionId")
            if not isinstance(session_id, str) or not session_id:
                _error(request_id, -32602, "sessionId is required")
            else:
                _LOADS += 1
                _LOADED.add(session_id)
                _CANCEL.setdefault(session_id, threading.Event())
                _result(request_id, {})
        elif method == "session/prompt":
            if "--malformed-prompt" in _ARGV:
                _result(request_id, {})
            else:
                _handle_prompt(message)
        elif method == "session/cancel":
            event = _CANCEL.get(params.get("sessionId"))
            if event is not None:
                event.set()
        elif request_id is not None:
            _error(request_id, -32601, f"method not found: {method}")
    _STOP.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
