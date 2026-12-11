"""Sleep/hibernate and network-loss detection for the supervisor (CP15, R14; FINISH_PLAN 2026-12-10).

Two questions the supervisor needs answered between ticks, kept as pure decision logic so they can be tested
without a real sleep and without external network access (D26: the legitimate path and every refusal are tested):

* :func:`gap` compares the wall clock with the monotonic clock across one supervisor tick. When the wall clock has
  advanced much more than the monotonic clock, the computer was asleep or hibernating for the difference. It returns
  ``{"kind": "sleep", "seconds": ..., "reason": "the computer was asleep for 47 min"}`` or ``None``.
* :func:`reachable` is one TCP connect to ``host:port`` (no HTTP, no TLS handshake, no payload).
* :func:`network_state` probes a list of hosts in order and reports whether any of them answered.

Nothing here reads files, starts processes or changes settings. :func:`reachable` and :func:`network_state` open
sockets only when the supervisor calls them; :func:`gap` only does arithmetic on numbers the caller measured.

Decisions taken alone (the assignment left them open):

* The sleep estimate is ``(now_wall - prev_wall) - (now_mono - prev_mono)``, rounded to one decimal second. It is
  reported when the estimate is **at least** ``threshold_s`` (a threshold of 120 reports a 120 s sleep). A threshold
  that is not a real number makes :func:`gap` return ``None`` rather than raise.
* A wall clock that moved backwards, or a monotonic clock that moved backwards, is not a sleep: the inputs are
  unusable and :func:`gap` returns ``None``. A forward wall-clock correction cannot be told apart from sleep by these
  two clocks; it is reported as sleep, which is the honest reading of the inputs.
* The reason quotes whole minutes for 60-3599 s, whole seconds below a minute and hours plus minutes above an hour,
  matching :mod:`liveness` (``47 min``, ``45 s``, ``2 h 30 min``).
* ``hosts`` entries may be a bare host or ``host:port`` (the form supervisor configuration already uses, e.g.
  ``api.deepseek.com:443``); a missing port means 443. Bracketed IPv6 (``[::1]:443``) is understood, and a bare IPv6
  literal is treated as a host with the default port.
* :func:`network_state` ignores blank and non-string entries. It reports ``online: False`` with the plain reason
  ``"no probe hosts are configured"`` when no usable host remains: no probe is evidence of no network.
* Everything a refusal needs to say is in the returned ``reason``, in plain English for the owner.
"""
from __future__ import annotations

import math
import socket

#: Default sleep/hibernate threshold: the supervisor's normal tick spacing is far below this, so ordinary wall-clock
#: jitter never looks like sleep.
DEFAULT_GAP_THRESHOLD_S = 120.0
#: Default TCP port for :func:`reachable` and :func:`network_state` (HTTPS).
DEFAULT_PORT = 443

_MAX_PROBES_IN_REASON = 4


def _number(value: object) -> float | None:
    """A finite real number as a float, excluding booleans (``bool`` is an ``int`` subclass in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _duration(seconds: float) -> str:
    total = max(0, int(seconds))
    if total < 60:
        return f"{total} s"
    if total < 3600:
        return f"{total // 60} min"
    return f"{total // 3600} h {total % 3600 // 60} min"


def gap(prev_wall: float, prev_mono: float, now_wall: float, now_mono: float,
        threshold_s: float = DEFAULT_GAP_THRESHOLD_S) -> dict | None:
    """Detect sleep/hibernate between two supervisor ticks, or return ``None``.

    ``prev_wall``/``now_wall`` are wall-clock seconds (for example :func:`time.time`) and ``prev_mono``/``now_mono``
    are monotonic seconds (:func:`time.monotonic`) from the same two ticks. While the computer is awake both advance
    together; a sleep shows up as the wall clock advancing more than the monotonic clock. Non-numeric or backwards
    clocks are unusable and yield ``None`` (see the module docstring).
    """
    wall_prev, mono_prev = _number(prev_wall), _number(prev_mono)
    wall_now, mono_now = _number(now_wall), _number(now_mono)
    threshold = _number(threshold_s)
    if None in (wall_prev, mono_prev, wall_now, mono_now, threshold):
        return None
    wall_delta = wall_now - wall_prev
    mono_delta = mono_now - mono_prev
    if wall_delta < 0 or mono_delta < 0:
        return None  # a clock stepped backwards; the two readings cannot be compared
    slept = wall_delta - mono_delta
    if slept < threshold:
        return None
    return {"kind": "sleep", "seconds": round(slept, 1),
            "reason": f"the computer was asleep for {_duration(slept)}"}


def reachable(host: str, port: int = DEFAULT_PORT, timeout: float = 3.0) -> bool:
    """True when one TCP connect to ``host:port`` succeeds. No HTTP request, TLS handshake or payload is sent."""
    if not isinstance(host, str) or not host.strip():
        return False
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port <= 65535:
        return False
    try:
        with socket.create_connection((host.strip(), port), timeout=timeout):
            return True
    except (OSError, ValueError, OverflowError):
        return False


def _split_host(entry: str) -> tuple[str, int]:
    """``host``, ``host:port`` or ``[v6]:port`` to ``(host, port)``; the port defaults to :data:`DEFAULT_PORT`."""
    text = entry.strip()
    if text.startswith("[") and "]" in text:
        end = text.index("]")
        host = text[1:end]
        rest = text[end + 1:]
        if rest.startswith(":") and rest[1:].isdigit():
            return host, int(rest[1:])
        return host, DEFAULT_PORT
    if text.count(":") > 1:  # a bare IPv6 literal; a port must be given as [addr]:port
        return text, DEFAULT_PORT
    host, sep, port_text = text.rpartition(":")
    if sep and host and port_text.isdigit():
        return host, int(port_text)
    return text, DEFAULT_PORT


def network_state(hosts: list[str]) -> dict:
    """Probe ``hosts`` in order and report ``{"online": bool, "reason": str}``.

    Online means at least one host answered; the reason names it. Offline means none answered (or none was
    configured), with a plain-English reason for the owner.
    """
    probes: list[tuple[str, str, int]] = []
    if isinstance(hosts, (list, tuple)):
        for entry in hosts:
            if not isinstance(entry, str) or not entry.strip():
                continue
            host, port = _split_host(entry)
            if host:
                probes.append((entry.strip(), host, port))
    if not probes:
        return {"online": False, "reason": "no probe hosts are configured"}
    for label, host, port in probes:
        if reachable(host, port):
            return {"online": True, "reason": f"{label} is reachable"}
    if len(probes) == 1:
        return {"online": False, "reason": f"{probes[0][0]} is not reachable"}
    shown = ", ".join(label for label, _host, _port in probes[:_MAX_PROBES_IN_REASON])
    if len(probes) > _MAX_PROBES_IN_REASON:
        shown += f", ... ({len(probes)} in total)"
    return {"online": False, "reason": f"none of the {len(probes)} probe hosts answered ({shown})"}
