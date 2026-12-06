"""Agent Client Protocol (ACP) client for NEXUS (R1D).

The Agent Client Protocol is JSON-RPC 2.0 over a newline-delimited stdio transport
(https://agentclientprotocol.com/protocol/v1/transports): the client launches the agent as a subprocess,
writes one JSON message per line to its ``stdin``, and reads one JSON message per line from its ``stdout``.
This module implements the client side used by NEXUS. It is standard-library only and never starts a process
itself: the caller injects a *launcher* that starts the agent and returns a handle with binary ``stdin`` /
``stdout`` pipes, ``pid``, ``poll()`` and ``terminate()``. Tests inject a launcher for
``tests/stubs/stub_acp_agent.py``; no real agent CLI is launched here.

Methods implemented
-------------------
* ``initialize`` — protocol version 1 negotiation and capability exchange. Client capabilities advertise
  **no** file-system or terminal support (both are refused; see below).
* ``session/new`` — creates a session for ``cwd`` with no MCP servers and returns its ``sessionId``.
* ``session/load`` — resumes an existing session for ``cwd`` by id. It is sent only when the ``initialize`` result
  advertised ``agentCapabilities.loadSession: true``; otherwise the client raises without writing anything.
  The id must be a bounded token string, so a malformed id can never reach the agent.
* ``session/prompt`` — sends one text prompt and streams ``session/update`` notifications through ``on_event``
  until the agent responds with a ``stopReason``.
* ``session/cancel`` — notification sent by :meth:`AcpClient.cancel`; the in-flight turn then ends with
  ``cancel`` (the agent is required to answer the original ``session/prompt`` with ``cancelled``).
* Agent-initiated ``session/request_permission`` — answered by ``permission_policy(request) -> option_id | None``.
  The default policy denies: it selects a reject option when the agent offers one and otherwise answers
  ``cancelled``. A returned ``option_id`` is only honoured when the agent actually offered that option.
* Agent-initiated client methods — ``fs/read_text_file``, ``fs/write_text_file`` and every ``terminal/*``
  method are refused with JSON-RPC error ``-32601`` (method not found). Enabling them is out of scope; the
  capability flags sent in ``initialize`` say they are unsupported.

Normalized event mapping
------------------------
Every ``session/update`` is mapped to zero or more NEXUS contract events built with
:class:`contracts.RunContext` (the same ``kind`` / payload field names as ``normalize_kilo.py``):

=======================================  ============================  =========================================
ACP ``sessionUpdate``                    NEXUS ``kind``                Payload / content
=======================================  ============================  =========================================
``agent_message_chunk`` (text)           ``message.final``             ``role="assistant"``, ``chars``; text in
                                                                       ``content``
``user_message_chunk`` (text)            ``message.final``             ``role="user"``, ``chars``; text in content
``agent_thought_chunk`` (text)           ``reasoning.observed``        ``chars`` only; thinking text is not copied
``tool_call``                            ``tool.started``              ``tool``, ``call_id``, ``status``; title text in
                                                                       ``content``
``tool_call_update``                     ``tool.completed``            status ``completed``/``failed``: ``tool``,
                                                                       ``call_id``, ``status``
``tool_call_update``                     ``tool.progress``             any other status: ``tool``, ``call_id``,
                                                                       optional ``status``
``plan``                                 ``reasoning.observed``        ``chars`` (sum of entry text) and ``entries``
unknown / unmapped                       ``provider.unknown``          bounded ``provider_type`` and key-name list
=======================================  ============================  =========================================

Local decisions worth knowing:

* ``contracts.KINDS`` has no ``plan`` kind and ``contracts.py`` is outside this task's write scope. A plan is
  agent-produced planning/reasoning output, so it maps to ``reasoning.observed`` with a character count and an
  entry count; no plan text enters a payload or content. When a ``plan`` kind is added to the contract this
  mapping is the one to change.
* Tool names are remembered per ``toolCallId`` from ``tool_call`` so a later ``tool_call_update`` can name the
  tool without copying tool input or output. Tool-call content, ``rawInput`` and ``rawOutput`` are never copied.
* A ``tool_call`` title is agent-authored display text, so it goes to ``content`` (transcript visibility), not
  into a content-free payload.

Bounds and robustness
---------------------
* A stdout line longer than ``max_message_bytes`` is rejected: it is counted in ``oversize_lines``, an
  ``error.provider`` event with category ``oversize_message`` is delivered when an ``on_event`` sink is active,
  and the call fails cleanly with :class:`AcpMessageTooLargeError` (no unbounded buffering; the rest of the
  oversized line is discarded).
* Invalid JSON lines are skipped and counted in ``invalid_json_lines``; they never crash a turn.
* Responses are matched by JSON-RPC id; an unexpected id is ignored and counted in ``ignored_messages``.
* A response timeout raises :class:`AcpTimeoutError` naming the method and the timeout.
* The agent exiting mid-call ends the call with :class:`AcpClosedError` (the process exit code is included when
  known), so a crashed agent never hangs the caller.
* There is no shell and no environment inheritance: the injected launcher decides exactly how the process is
  started and what environment it receives.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
from typing import Callable

import contracts

#: The only ACP protocol version this client speaks (the current stable version is 1).
PROTOCOL_VERSION = 1

#: Client methods refused with this JSON-RPC error code (method not found).
METHOD_NOT_FOUND = -32601

#: All agent-initiated client methods that this client refuses.
_REFUSED_CLIENT_METHODS = frozenset({
    "fs/read_text_file",
    "fs/write_text_file",
    "terminal/create",
    "terminal/output",
    "terminal/wait_for_exit",
    "terminal/kill",
    "terminal/release",
})

#: Provider-supplied enum-like values must be tokens (same rule as ``normalize.py``).
_TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

#: A session id is opaque but bounded; it is validated before it is ever written to the agent.
_MAX_SESSION_ID_CHARS = 256
_SESSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:+/=-]{0,255}$")

#: Maximum characters of a provider string copied into a content-free payload.
_STR_CAP = 200

#: Maximum number of provider key names copied into an unknown event.
_MAX_KEYS = 50

_READ_CHUNK = 65536

PermissionPolicy = Callable[[dict], object]
Launcher = Callable[[list[str], str], object]
Clock = Callable[[], float]


class AcpError(RuntimeError):
    """Base class for ACP client failures."""


class AcpTimeoutError(AcpError):
    """The agent did not answer a request within the configured timeout."""


class AcpClosedError(AcpError):
    """The agent exited (or closed stdout) before answering."""


class AcpMessageTooLargeError(AcpError):
    """A stdout line exceeded ``max_message_bytes``."""


class AcpResponseError(AcpError):
    """The agent answered a request with a JSON-RPC error."""

    def __init__(self, method: str, error: dict):
        self.code = error.get("code")
        self.data = error.get("data")
        message = error.get("message")
        super().__init__(f"{method} failed: {self.code} {message if isinstance(message, str) else ''}".strip())


def deny_all(request: dict) -> None:
    """Default permission policy: deny every request (select a reject option, else cancel)."""
    return None


class AcpClient:
    """A synchronous ACP client over an injected agent process.

    ``launcher(argv, cwd)`` must start the agent and return a handle with binary ``stdin``/``stdout`` pipes,
    ``pid``, ``poll()`` and ``terminate()``. ``permission_policy(request)`` receives the
    ``session/request_permission`` params and returns an offered ``optionId`` to select, or ``None`` to deny.
    """

    def __init__(self, launcher: Launcher, argv: list[str], cwd: str, *,
                 permission_policy: PermissionPolicy = deny_all,
                 max_message_bytes: int = 1_048_576,
                 clock: Clock = time.monotonic,
                 response_timeout: float | None = 30.0,
                 close_grace: float = 2.0,
                 provider: str = "kilo",
                 project_id: str = "acp",
                 actor_role: str = "worker"):
        if max_message_bytes < 1:
            raise ValueError("max_message_bytes must be positive")
        if provider not in contracts.SOURCES:
            raise ValueError(f"provider {provider!r} is not a contracts source")
        self._launcher = launcher
        self._argv = list(argv)
        self.cwd = cwd
        self.permission_policy = permission_policy
        self.max_message_bytes = max_message_bytes
        self._clock = clock
        self.response_timeout = response_timeout
        self.close_grace = close_grace
        self._handle = launcher(self._argv, cwd)
        self.pid = getattr(self._handle, "pid", None)
        self._closed = False
        self._next_id = 0
        self._write_lock = threading.Lock()
        self._queue: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self._reader = threading.Thread(target=self._read_loop, name="acp-reader", daemon=True)
        self._reader.start()
        self._ctx = contracts.RunContext(project_id, None, None, f"acp-{self.pid}", provider, None,
                                         actor_role, "acp")
        self._line_no = 0
        self._sub = 0
        self._tools: dict[str, str] = {}
        #: Counts exposed for tests and operators.
        self.invalid_json_lines = 0
        self.oversize_lines = 0
        self.ignored_messages = 0
        self.ignored_notifications = 0
        self.my_runs = 0
        #: initialize() results.
        self.protocol_version: int | None = None
        self.agent_capabilities: dict = {}
        self.agent_info: dict = {}

    # --------------------------------------------------------------------------------------------- lifecycle

    def initialize(self, *, client_name: str = "nexus-acp-client", client_version: str = "0.1.0",
                   timeout: float | None = None) -> dict:
        """Negotiate ACP version 1 and exchange capabilities; returns the agent's result."""
        result = self._call("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "clientCapabilities": {
                "fs": {"readTextFile": False, "writeTextFile": False},
                "terminal": False,
            },
            "clientInfo": {"name": client_name, "version": client_version},
        }, timeout=timeout)
        version = result.get("protocolVersion") if isinstance(result, dict) else None
        if version != PROTOCOL_VERSION:
            raise AcpError(f"agent selected unsupported ACP protocol version {version!r}")
        self.protocol_version = version
        caps = result.get("agentCapabilities")
        self.agent_capabilities = caps if isinstance(caps, dict) else {}
        info = result.get("agentInfo")
        self.agent_info = info if isinstance(info, dict) else {}
        return result

    def new_session(self, cwd: str | None = None, *, timeout: float | None = None) -> str:
        """Create an ACP session for ``cwd`` (defaults to the client's cwd) and return its id."""
        if self.protocol_version is None:
            raise AcpError("initialize() must be called before new_session()")
        session_cwd = cwd if cwd is not None else self.cwd
        if not isinstance(session_cwd, str) or not session_cwd:
            raise ValueError("cwd must be a non-empty absolute path")
        result = self._call("session/new", {"cwd": session_cwd, "mcpServers": []}, timeout=timeout)
        session_id = result.get("sessionId") if isinstance(result, dict) else None
        if not isinstance(session_id, str) or not session_id:
            raise AcpError("session/new returned no sessionId")
        self._ctx.session_id = session_id
        return session_id

    def load_session(self, session_id: str, cwd: str | None = None, *,
                     timeout: float | None = None) -> str:
        """Resume ``session_id`` for ``cwd`` via ``session/load`` and return the id.

        The method is sent only when ``initialize`` advertised ``agentCapabilities.loadSession: true``; otherwise
        :class:`AcpError` is raised before anything is written. ``session_id`` is validated as a bounded token string
        before the call, so a malformed id is refused locally as a :class:`ValueError`.
        """
        if self.protocol_version is None:
            raise AcpError("initialize() must be called before load_session()")
        if self.agent_capabilities.get("loadSession") is not True:
            raise AcpError(
                "agent did not advertise agentCapabilities.loadSession; session/load was not sent")
        if not isinstance(session_id, str) or not _SESSION_ID.match(session_id):
            raise ValueError(
                f"session_id must be a bounded token string (1..{_MAX_SESSION_ID_CHARS} characters)")
        session_cwd = cwd if cwd is not None else self.cwd
        if not isinstance(session_cwd, str) or not session_cwd:
            raise ValueError("cwd must be a non-empty absolute path")
        self._call("session/load", {
            "sessionId": session_id,
            "cwd": session_cwd,
            "mcpServers": [],
        }, timeout=timeout)
        self._ctx.session_id = session_id
        return session_id

    def prompt(self, session_id: str, text: str, on_event: Callable[[dict], None] | None = None, *,
               timeout: float | None = None) -> str:
        """Send one text prompt and stream mapped events; returns the stop reason (``end_turn``, ...)."""
        if not isinstance(text, str):
            raise TypeError("prompt text must be a string")
        self.my_runs += 1
        result = self._call("session/prompt", {
            "sessionId": session_id,
            "prompt": [{"type": "text", "text": text}],
        }, timeout=timeout, on_update=on_event)
        stop_reason = result.get("stopReason") if isinstance(result, dict) else None
        if not isinstance(stop_reason, str) or not stop_reason:
            raise AcpError("session/prompt returned no stopReason")
        return stop_reason

    def cancel(self, session_id: str) -> None:
        """Send the ``session/cancel`` notification for ``session_id`` (no response is expected)."""
        self._write({"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": session_id}})

    def close(self) -> None:
        """Close stdin and end the agent process this client started. Idempotent; never raises."""
        if self._closed:
            return
        self._closed = True
        try:
            stdin = getattr(self._handle, "stdin", None)
            if stdin is not None:
                try:
                    stdin.close()
                except OSError:
                    pass
            if self._poll() is None:
                terminate = getattr(self._handle, "terminate", None)
                if callable(terminate):
                    try:
                        terminate()
                    except OSError:
                        pass
            deadline = self._clock() + self.close_grace
            while self._poll() is None and self._clock() < deadline:
                time.sleep(0.01)
        finally:
            self._reader.join(timeout=max(0.1, self.close_grace))

    def __enter__(self) -> "AcpClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------------------------------------ transport

    def _poll(self):
        poll = getattr(self._handle, "poll", None)
        return poll() if callable(poll) else None

    def _next_request_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _write(self, message: dict) -> None:
        if self._closed:
            raise AcpError("client is closed")
        data = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
        stdin = getattr(self._handle, "stdin", None)
        if stdin is None:
            raise AcpClosedError("agent stdin is not available")
        try:
            with self._write_lock:
                stdin.write(data)
                stdin.flush()
        except (OSError, ValueError) as exc:
            raise AcpClosedError(f"could not write to the agent: {exc}") from None

    def _read_loop(self) -> None:
        """Read stdout in bounded chunks; emit complete lines, oversize markers and one final EOF marker."""
        stdout = getattr(self._handle, "stdout", None)
        if stdout is None:  # pragma: no cover - a launcher contract violation
            self._queue.put(("eof", None))
            return
        buffer = bytearray()
        discarding = False
        try:
            fileno = stdout.fileno()
        except (AttributeError, OSError, ValueError):  # pragma: no cover - launcher contract violation
            self._queue.put(("eof", None))
            return
        while True:
            try:
                chunk = os.read(fileno, _READ_CHUNK)
            except (OSError, ValueError):
                chunk = b""
            if not chunk:
                if buffer and not discarding:
                    self._queue.put(("line", bytes(buffer)))
                self._queue.put(("eof", None))
                return
            start = 0
            while True:
                newline = chunk.find(b"\n", start)
                if newline < 0:
                    if not discarding:
                        buffer.extend(chunk[start:])
                        if len(buffer) > self.max_message_bytes:
                            buffer.clear()
                            discarding = True
                            self.oversize_lines += 1
                            self._queue.put(("oversize", self.max_message_bytes))
                    break
                part = chunk[start:newline]
                if discarding:
                    discarding = False  # the rest of the oversized line is dropped with it
                else:
                    buffer.extend(part)
                    if len(buffer) > self.max_message_bytes:
                        buffer.clear()
                        self.oversize_lines += 1
                        self._queue.put(("oversize", self.max_message_bytes))
                    else:
                        if buffer.endswith(b"\r"):
                            buffer.pop()
                        self._queue.put(("line", bytes(buffer)))
                        buffer.clear()
                start = newline + 1

    def _call(self, method: str, params: dict, *, timeout: float | None = None,
              on_update: Callable[[dict], None] | None = None) -> dict:
        request_id = self._next_request_id()
        self._write({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        wait = self.response_timeout if timeout is None else timeout
        deadline = self._clock() + wait if wait is not None else None
        while True:
            if deadline is None:
                item = self._queue.get()
            else:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise AcpTimeoutError(f"{method} timed out after {wait}s")
                try:
                    item = self._queue.get(timeout=remaining)
                except queue.Empty:
                    raise AcpTimeoutError(f"{method} timed out after {wait}s") from None
            kind, data = item
            if kind == "oversize":
                if on_update is not None:
                    on_update(self._event("error.provider", {"category": "oversize_message"}))
                raise AcpMessageTooLargeError(
                    f"{method}: agent message exceeded max_message_bytes={self.max_message_bytes}")
            if kind == "eof":
                code = self._poll()
                suffix = f" (exit code {code})" if code is not None else ""
                raise AcpClosedError(f"agent exited before answering {method}{suffix}")
            if kind != "line":
                continue  # pragma: no cover - only the markers above are queued
            message = self._parse_line(data)
            if message is None:
                continue
            if "method" in message:
                if "id" in message:
                    self._answer_server_request(message)
                else:
                    self._handle_notification(message, on_update)
                continue
            if message.get("id") == request_id and ("result" in message or "error" in message):
                if "error" in message:
                    error = message.get("error")
                    raise AcpResponseError(method, error if isinstance(error, dict) else {})
                result = message.get("result")
                return result if isinstance(result, dict) else {}
            self.ignored_messages += 1

    def _parse_line(self, data: bytes) -> dict | None:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            self.invalid_json_lines += 1
            return None
        try:
            message = json.loads(text)
        except (ValueError, TypeError):
            self.invalid_json_lines += 1
            return None
        if not isinstance(message, dict):
            self.invalid_json_lines += 1
            return None
        return message

    # ---------------------------------------------------------------------------------- agent -> client calls

    def _answer_server_request(self, message: dict) -> None:
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params")
        if method == "session/request_permission":
            outcome = self._permission_outcome(params if isinstance(params, dict) else {})
            self._write({"jsonrpc": "2.0", "id": request_id, "result": {"outcome": outcome}})
            return
        if method in _REFUSED_CLIENT_METHODS:
            self._write({"jsonrpc": "2.0", "id": request_id,
                         "error": {"code": METHOD_NOT_FOUND, "message": f"client method not enabled: {method}"}})
            return
        self._write({"jsonrpc": "2.0", "id": request_id,
                     "error": {"code": METHOD_NOT_FOUND, "message": "unsupported client method"}})

    def _permission_outcome(self, params: dict) -> dict:
        options = params.get("options")
        offered = [o for o in options if isinstance(o, dict) and isinstance(o.get("optionId"), str)] \
            if isinstance(options, list) else []
        try:
            selected = self.permission_policy(params)
        except Exception:  # a policy failure denies; it never crashes the turn
            selected = None
        if isinstance(selected, str) and any(o["optionId"] == selected for o in offered):
            return {"outcome": "selected", "optionId": selected}
        for option in offered:
            kind = option.get("kind")
            if isinstance(kind, str) and kind.startswith("reject"):
                return {"outcome": "selected", "optionId": option["optionId"]}
        return {"outcome": "cancelled"}

    def _handle_notification(self, message: dict, on_update: Callable[[dict], None] | None) -> None:
        if message.get("method") != "session/update":
            self.ignored_notifications += 1
            return
        params = message.get("params")
        update = params.get("update") if isinstance(params, dict) else None
        self._line_no += 1
        self._sub = 0
        if not isinstance(update, dict):
            self._deliver(self._event("provider.unknown", {"provider_type": "session_update",
                                                           "keys": []}), on_update)
            return
        for event in self._map_update(update):
            self._deliver(event, on_update)

    def _deliver(self, event: dict, on_update: Callable[[dict], None] | None) -> None:
        if on_update is not None:
            on_update(event)

    # ----------------------------------------------------------------------------------------- event mapping

    def _event(self, kind: str, payload: dict, content: str | None = None) -> dict:
        sub = self._sub
        self._sub += 1
        try:
            return self._ctx.event(kind, self._line_no, payload, sub=sub,
                                   content=content[: contracts.MAX_CONTENT_CHARS] if content is not None else None)
        except ValueError:
            return self._ctx.event("provider.unknown", self._line_no,
                                   {"provider_type": self._token(f"invalid:{kind}", "invalid")}, sub=sub)

    def _map_update(self, update: dict) -> list[dict]:
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            return self._message(update, "assistant")
        if kind == "user_message_chunk":
            return self._message(update, "user")
        if kind == "agent_thought_chunk":
            text = self._content_text(update.get("content"))
            return [self._event("reasoning.observed", {"chars": len(text)})]
        if kind == "tool_call":
            return [self._tool_call(update)]
        if kind == "tool_call_update":
            return [self._tool_update(update)]
        if kind == "plan":
            return [self._plan(update)]
        return [self._unknown_update(update, kind)]

    def _message(self, update: dict, role: str) -> list[dict]:
        text = self._content_text(update.get("content"))
        if not text:
            return [self._unknown_update(update, update.get("sessionUpdate"))]
        return [self._event("message.final", {"role": role, "chars": len(text)}, text)]

    def _content_text(self, content: object) -> str:
        if isinstance(content, dict) and content.get("type") == "text":
            text = content.get("text")
            return text if isinstance(text, str) else ""
        return ""

    def _tool_call(self, update: dict) -> dict:
        call_id = update.get("toolCallId")
        call_id = self._clip(call_id) if isinstance(call_id, str) else ""
        name = update.get("name")
        if isinstance(name, str) and name:
            tool = self._clip(name)
        else:
            provider_kind = update.get("kind")
            tool = self._clip(provider_kind) if isinstance(provider_kind, str) and provider_kind else "unknown"
        if call_id:
            self._tools[call_id] = tool
        payload = {"tool": tool, "call_id": call_id}
        status = self._status(update.get("status"))
        if status is not None:
            payload["status"] = status
        title = update.get("title")
        content = self._clip(title) if isinstance(title, str) and title else None
        return self._event("tool.started", payload, content)

    def _tool_update(self, update: dict) -> dict:
        call_id = update.get("toolCallId")
        call_id = self._clip(call_id) if isinstance(call_id, str) else ""
        tool = self._tools.get(call_id, "unknown")
        name = update.get("name")
        if isinstance(name, str) and name:
            tool = self._clip(name)
            self._tools[call_id] = tool
        status = self._status(update.get("status"))
        if status in ("completed", "failed"):
            payload = {"tool": tool, "call_id": call_id, "status": status}
            return self._event("tool.completed", payload)
        payload = {"tool": tool, "call_id": call_id}
        if status is not None:
            payload["status"] = status
        return self._event("tool.progress", payload)

    def _plan(self, update: dict) -> dict:
        entries = update.get("entries")
        chars = 0
        count = 0
        if isinstance(entries, list):
            count = len(entries)
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("content"), str):
                    chars += len(entry["content"])
        # contracts has no `plan` kind (see the module docstring): a plan is exposed planning output, so it
        # becomes reasoning.observed with counts only. Plan text never enters a payload or content.
        return self._event("reasoning.observed", {"chars": chars, "entries": count})

    def _unknown_update(self, update: dict, kind: object) -> dict:
        provider_type = self._token(kind if isinstance(kind, str) else "missing", "missing", cap=200)
        keys = sorted(self._clip(key) for key in update.keys() if isinstance(key, str))[:_MAX_KEYS]
        payload = {"provider_type": provider_type, "keys": keys}
        while payload["keys"] and self._payload_bytes(payload) > contracts.MAX_PAYLOAD_BYTES:
            payload["keys"].pop()
        return self._event("provider.unknown", payload)

    # ------------------------------------------------------------------------------------------------- helpers

    @staticmethod
    def _status(value: object) -> str | None:
        """Map an ACP tool status to a short token; unknown values are clipped, never copied raw."""
        if isinstance(value, str) and value:
            return AcpClient._token(value, "unknown")
        return None

    @staticmethod
    def _token(value: str, default: str, cap: int = 64) -> str:
        text = value[:cap] if isinstance(value, str) else ""
        return text if _TOKEN.match(text) else default

    @staticmethod
    def _clip(value: str, cap: int = _STR_CAP) -> str:
        return value[:cap]

    @staticmethod
    def _payload_bytes(payload: dict) -> int:
        try:
            return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError):  # pragma: no cover - payload is built from strings/numbers
            return contracts.MAX_PAYLOAD_BYTES + 1
