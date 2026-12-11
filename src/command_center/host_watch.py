"""Host watch between supervisor ticks: sleep gaps and network loss/recovery (R14, CP15; FINISH_PLAN 2026-12-10).

One call to :func:`tick` answers what changed on the computer since the previous supervisor tick. It keeps a tiny
JSON sample in ``state_file`` (written atomically through a temporary file and :func:`os.replace`), so the answer
survives a supervisor restart and is available without reading any log, transcript or message.

* **Sleep/hibernate** is delegated to :func:`host_events.gap`: the wall clock advancing much more than the monotonic
  clock is the sleep estimate. A gap is reported on the one tick that first sees it; the previous sample is then
  advanced, so the same sleep is never reported twice.
* **Network** is probed by the injected ``check_network()`` (which returns ``True``/``False``), at most once per
  :data:`NETWORK_CHECK_INTERVAL_S` seconds of wall time. The last check time and result are kept in the state file,
  so a throttled tick re-reports the remembered result rather than probing again. ``network_lost`` and
  ``network_back`` are emitted only when a fresh probe differs from the remembered result; the first ever result is
  a baseline, not a change.
* **A missing or corrupt state file starts fresh without raising.** Unreadable JSON, non-object JSON, missing keys
  and non-numeric samples are all treated as "no previous sample": no sleep gap is invented and the network is
  probed on that tick so the watch recovers immediately.

Decisions taken alone (the assignment left them open):

* The state file records the previous sample as ``prev_wall``/``prev_mono`` and the throttle as
  ``last_check_wall``. The throttle uses the wall clock, not the monotonic clock: a sleep is exactly the case where
  the two disagree, and after a wake we want the network re-probed promptly. A wall clock that stepped backwards
  restarts the interval without probing (the reference is lost), so a correction never causes more than one probe
  per :data:`NETWORK_CHECK_INTERVAL_S`.
* A ``check_network()`` that raises is read as "not reachable" (``False``) rather than crashing the supervisor tick:
  an exception cannot be evidence that the network works. The state is still written and the event/change rules
  apply as usual.
* Event ``detail`` strings are plain English for the owner:
  ``"the computer was asleep for 47 min"`` (from :func:`host_events.gap`), ``"the network connection was lost"``
  and ``"the network connection is back"``.
* ``network_ok`` is ``None`` only when no probe has ever succeeded or failed (for example a tick whose clocks are
  unusable); otherwise it is the remembered or fresh boolean.
"""
from __future__ import annotations

import json
import math
import os
import secrets
import time
from pathlib import Path

import host_events

#: A probe runs at most once per this many seconds of wall time (assignment: "at most every 60 s").
NETWORK_CHECK_INTERVAL_S = 60.0
#: A sleep estimate at or above :data:`host_events.DEFAULT_GAP_THRESHOLD_S` is reported (120 s).
SLEEP_THRESHOLD_S = host_events.DEFAULT_GAP_THRESHOLD_S
#: Schema tag written with the sample, so a future change can be recognised.
STATE_SCHEMA = "nexus.host-watch/1"

_LOST_DETAIL = "the network connection was lost"
_BACK_DETAIL = "the network connection is back"


def _number(value: object) -> float | None:
    """A finite real number as a float, excluding booleans (``bool`` is an ``int`` subclass in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _read_state(path: Path) -> dict:
    """The previous sample, or ``{}`` when the file is missing, unreadable, not JSON or not a JSON object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(path: Path, state: dict) -> None:
    """Write ``state`` atomically: a uniquely named temp file in the same folder, then :func:`os.replace`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        for attempt in range(40):  # a concurrent reader can briefly hold the file on Windows (D9)
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)
    finally:
        tmp.unlink(missing_ok=True)


def _network_due(last_check_wall: float | None, now_wall: float | None) -> tuple[bool, float | None]:
    """Whether to probe now, and the throttle reference to keep when the clock stepped backwards.

    ``(True, now_wall)`` means probe and remember ``now_wall``; ``(False, new_reference)`` means do not probe and
    keep ``new_reference`` as the throttle baseline (unchanged, or restarted after a backwards step).
    """
    if now_wall is None:
        return False, last_check_wall
    if last_check_wall is None:
        return True, now_wall
    if now_wall < last_check_wall:
        return False, now_wall  # a clock correction is not a reason to probe more often than the interval
    if now_wall - last_check_wall >= NETWORK_CHECK_INTERVAL_S:
        return True, now_wall  # the new probe time becomes the next baseline
    return False, last_check_wall


def tick(state_file: Path, now_wall: float, now_mono: float, check_network) -> dict:
    """Record one host sample and report what changed since the previous one.

    ``state_file`` is the JSON sample kept between ticks. ``now_wall``/``now_mono`` are the two clocks at this tick
    (for example :func:`time.time` and :func:`time.monotonic`). ``check_network`` is an injected callable with no
    arguments that returns ``True`` when the network is reachable and ``False`` when it is not.

    Returns ``{"sleep_gap_s": float | None, "network_ok": bool | None, "events": [...]}`` where each event is
    ``{"kind": "host_slept" | "network_lost" | "network_back", "detail": <plain English>}``.
    """
    state = _read_state(state_file)
    events: list[dict] = []

    wall = _number(now_wall)
    mono = _number(now_mono)
    prev_wall = _number(state.get("prev_wall"))
    prev_mono = _number(state.get("prev_mono"))

    sleep_gap_s: float | None = None
    if prev_wall is not None and prev_mono is not None:
        gap = host_events.gap(prev_wall, prev_mono, now_wall, now_mono, threshold_s=SLEEP_THRESHOLD_S)
        if gap is not None:
            sleep_gap_s = gap["seconds"]
            events.append({"kind": "host_slept", "detail": gap["reason"]})

    remembered = state.get("network_ok")
    if not isinstance(remembered, bool):
        remembered = None
    network_ok = remembered

    last_check_wall = _number(state.get("last_check_wall"))
    due, reference = _network_due(last_check_wall, wall)
    last_check_wall = reference
    if due:
        try:
            result = bool(check_network())
        except Exception:  # noqa: BLE001 - an exception cannot prove the network works; never crash the tick
            result = False
        network_ok = result
        if remembered is not None and result != remembered:
            events.append({"kind": "network_back" if result else "network_lost",
                           "detail": _BACK_DETAIL if result else _LOST_DETAIL})

    sample = {"schema": STATE_SCHEMA, "last_check_wall": last_check_wall, "network_ok": network_ok}
    if wall is not None:
        sample["prev_wall"] = wall
    if mono is not None:
        sample["prev_mono"] = mono
    _write_state(state_file, sample)

    return {"sleep_gap_s": sleep_gap_s, "network_ok": network_ok, "events": events}
