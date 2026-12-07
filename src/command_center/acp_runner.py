"""Run one ACP worker turn over an injected launcher (R4B/U1).

:func:`run_acp_worker` composes the :class:`acp.AcpClient` transport into a single worker turn:

1. ``initialize`` (protocol 1 and capability exchange);
2. ``session/new`` — or ``session/load`` when the caller supplies ``resume_session`` **and** the agent advertised
   ``agentCapabilities.loadSession`` (otherwise a fresh session is created and ``resumed`` stays false);
3. ``session/prompt`` with normalized events delivered to ``on_event``;
4. bounded cancellation and an overall deadline, then transport close.

The launcher is injected and is the only thing that starts a process; this module never imports ``subprocess`` and
never signals or terminates a pid. Cancellation is the ACP ``session/cancel`` notification followed by a bounded
wait for the prompt result, and on a deadline the transport is closed through the client's own handle API. The
default permission policy stays ``acp.deny_all``: a permission request is answered with the agent's reject option
when one is offered, and otherwise with ``cancelled``.

The function never raises for agent misbehaviour. It returns::

    {"session_id": str | None, "stop_reason": str | None, "cancelled": bool,
     "error": str | None, "resumed": bool}

``error`` is a short ``TypeName: message`` string describing the first failure (timeout, oversize message, closed
agent, malformed response, launcher failure, run-log failure). ``cancelled`` is true once a ``session/cancel`` was
needed or the agent reported ``stopReason: cancelled``.

When ``log_path`` is given, every event the ACP client yields is appended to that file as one JSON line
``{"nexus_acp": <event>}`` and flushed before ``on_event`` runs, so the DCC ``acp`` normalizer can re-bind the events
to the run context (D95 §5). Existing callers that pass no ``log_path`` are unchanged.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

import acp

#: How long a cancelled prompt may keep the turn open while waiting for the agent's stop reason.
_CANCEL_GRACE_S = 5.0

#: Cancellation polling interval (the ``threading.Event`` does not signal a queue, so it is polled).
_CANCEL_POLL_S = 0.02

Launcher = Callable[[list[str], str], object]
EventSink = Callable[[dict], None]
Clock = Callable[[], float]


def run_acp_worker(launcher: Launcher, argv: list[str], cwd: str, prompt: str,
                   on_event: EventSink | None, cancel: threading.Event | None,
                   timeout_s: float | None, resume_session: str | None = None,
                   *, clock: Clock = time.monotonic, log_path: str | Path | None = None,
                   permission_policy=acp.deny_all) -> dict:
    """Run one ACP turn and return its outcome (never raises for agent misbehaviour).

    ``cancel`` is observed by a small daemon watcher that sends ``session/cancel`` and then waits at most
    ``_CANCEL_GRACE_S`` for the prompt result; if the agent does not answer, the transport is closed and the turn
    ends with ``cancelled=True`` and an error. ``timeout_s`` bounds the whole turn (``None`` = no overall bound);
    a timeout closes the transport and returns an error. The caller owns process lifetime through ``launcher``.

    ``log_path`` (optional) is the run log to append ACP events to, one ``{"nexus_acp": <event>}`` JSON line per
    event, flushed per line. An unopenable log is reported as a returned error before any agent is started, so a
    paid turn is never spent without the log the ingester needs. A write failure while the turn runs is reported in
    ``error`` only when the turn itself produced no earlier error.
    """
    result: dict = {"session_id": None, "stop_reason": None, "cancelled": False, "error": None, "resumed": False}
    if timeout_s is not None:
        try:
            timeout_s = float(timeout_s)
        except (TypeError, ValueError):
            result["error"] = f"ValueError: timeout_s is not a number: {timeout_s!r}"
            return result
        if timeout_s <= 0:
            result["error"] = f"ValueError: timeout_s must be positive: {timeout_s!r}"
            return result

    log = None
    log_state = {"error": None}
    if log_path is not None:
        try:
            log = open(log_path, "a", encoding="utf-8", newline="\n")
        except OSError as exc:
            result["error"] = f"{type(exc).__name__}: could not open the ACP run log: {exc}"
            return result

    def deliver(event: dict) -> None:
        """Append the event to the run log before handing it to the caller's sink (logging is best-effort)."""
        if log is not None and log_state["error"] is None:
            try:
                log.write(json.dumps({"nexus_acp": event}, ensure_ascii=False) + "\n")
                log.flush()
            except (OSError, TypeError, ValueError) as exc:
                log_state["error"] = f"{type(exc).__name__}: could not write the ACP run log: {exc}"
        if on_event is not None:
            on_event(event)

    sink = deliver if (on_event is not None or log is not None) else None

    deadline = None if timeout_s is None else clock() + timeout_s
    done = threading.Event()
    state = {"cancel_sent": False, "cancel_timed_out": False}
    client = None
    watcher = None
    try:
        client = acp.AcpClient(launcher, list(argv), cwd, permission_policy=permission_policy)
        client.initialize(timeout=_remaining(deadline, clock))
        if resume_session is not None and client.agent_capabilities.get("loadSession") is True:
            result["session_id"] = client.load_session(resume_session, cwd, timeout=_remaining(deadline, clock))
            result["resumed"] = True
        else:
            result["session_id"] = client.new_session(cwd, timeout=_remaining(deadline, clock))
        if cancel is not None:
            watcher = threading.Thread(target=_watch_cancel,
                                       args=(client, result["session_id"], cancel, done, state),
                                       name="acp-cancel-watcher", daemon=True)
            watcher.start()
        result["stop_reason"] = client.prompt(result["session_id"], prompt, sink,
                                              timeout=_remaining(deadline, clock))
        result["cancelled"] = bool(result["stop_reason"] == "cancelled" or state["cancel_sent"])
    except Exception as exc:  # agent misbehaviour and transport failures become a returned error
        result["cancelled"] = bool(state["cancel_sent"])
        if state["cancel_timed_out"]:
            result["error"] = (f"cancel requested but the agent did not report a stop reason within "
                               f"{_CANCEL_GRACE_S:g}s")
        else:
            result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        done.set()
        if watcher is not None:
            watcher.join(timeout=_CANCEL_GRACE_S + 0.5)
        if client is not None:
            client.close()
        if log is not None:
            try:
                log.close()
            except OSError:  # a close failure must not mask the turn outcome or raise from the runner
                pass
    if result["error"] is None and log_state["error"] is not None:
        result["error"] = log_state["error"]
    return result


def _remaining(deadline: float | None, clock: Clock) -> float | None:
    """Return the seconds left before ``deadline``; raise a timeout error once it has passed."""
    if deadline is None:
        return None
    remaining = deadline - clock()
    if remaining <= 0:
        raise acp.AcpTimeoutError("ACP worker turn timed out")
    return remaining


def _watch_cancel(client: "acp.AcpClient", session_id: str, cancel: threading.Event,
                  done: threading.Event, state: dict) -> None:
    """Send ``session/cancel`` once the caller's event is set, then bound the wait for the prompt result."""
    while not done.is_set():
        if cancel.wait(_CANCEL_POLL_S):
            break
    if done.is_set():
        return
    state["cancel_sent"] = True
    try:
        client.cancel(session_id)
    except Exception:  # the turn may already be closing; the deadline below still bounds the wait
        pass
    if not done.wait(_CANCEL_GRACE_S):
        state["cancel_timed_out"] = True
        client.close()
