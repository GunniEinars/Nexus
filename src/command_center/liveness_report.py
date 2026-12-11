"""The "right now" liveness report (FINISH_PLAN G6 / CP15; app contract ``LivenessInfo``).

:func:`report` turns the facts the supervisor already holds -- the running runs, an injected process-activity
sampler, the principal's limit state and the host's sleep/network facts -- into exactly the shape the desktop app
declares in ``apps/desktop/src/api/bridge.ts``::

    {"runs": [{"kind", "id", "state", "reason", "since_utc", "resume_utc"}, ...]}

It is pure: it reads no file, process, clock or network. The supervisor feeds ``now_epoch`` and ``busy`` in; this
module only classifies and writes plain-English reasons. Standard library only.

The classification builds on :mod:`liveness` (its :func:`liveness.classify` is the time-window backbone) and layers
the injected process activity and host facts on top:

* ``ended`` -- the run reports ``ended``. Checked first, so a finished run is never parked or stalled.
* ``parked_limit`` -- a **principal** run while the principal limit dict is present. Reason is the limit's plain
  words plus the resume time. A worker is not parked by the principal's limit.
* ``waiting_lane`` -- the run reports ``waiting_lane``. Checked after parking (a parked principal is not also shown
  as queued) and never reported as stalled.
* ``working`` -- recent output (under 5 minutes), anything the process-activity sampler can be skipped for.
* ``quiet`` -- no output for 5 minutes but the process is busy: "running a long step". A busy run is never stalled,
  however long its silence (a long test run is progress, not a hang).
* ``stalled`` -- no output for 15 minutes **and** not busy: "no output and no CPU activity for N minutes".

Host facts:

* A **sleep gap** (``host["sleep_gap_s"]``) is time the PC spent asleep. That time is subtracted from a run's
  silence before the 5/15-minute thresholds are applied, so waking up after a gap never presents as a stall, and the
  reason says "the PC was asleep for N minutes". A genuine awake silence after the gap is still judged normally.
* A **network loss** (``host["network_ok"] is False``) adds "the network is unreachable" to every live run's reason.
  It never changes a state by itself; it is context, not a stall signal.

Local decisions (the assignment left them open):

* Ordering: ``stalled`` runs come first (the ones that need attention). Everything else keeps the caller's order
  (a stable partition), so the panel is deterministic and follows the supervisor's task order.
* The 5-15 minute band with **no** output and **not** busy is ``quiet`` with "no output for N minutes": it is not
  "working" (nothing arrived) and not yet ``stalled`` (the 15-minute bar is the stall signal).
* ``busy`` is consulted only when a run is silent for at least 5 minutes; a recent or ended/parked/queued run never
  pays for a two-sample CPU measurement. A missing/short ``pid``, a non-callable ``busy`` or a sampler that raises
  is read as "not busy" rather than escalating the run.
* Timestamps are ISO-8601 UTC with a ``Z`` suffix; an unparseable value becomes ``None`` (never a guessed time).
* Malformed input (``runs`` not a list, a run that is not a dict, a missing ``now_epoch``) never raises.
"""
from __future__ import annotations

from datetime import datetime, timezone

import liveness

#: Silence after which a run is "quiet"; 5 minutes, matching :func:`liveness.classify`'s default.
QUIET_AFTER_S = 300.0
#: Silence after which a not-busy run is "stalled"; 15 minutes (CP15).
STALLED_AFTER_S = 900.0

_KINDS = ("worker", "principal")


def _number(value: object) -> float | None:
    """A real number as a float, excluding booleans (``bool`` is an ``int`` subclass in Python)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _parse_epoch(value: object) -> float | None:
    """An epoch number or an ISO-8601 string (naive read as UTC) as an epoch, or ``None`` when unusable."""
    number = _number(value)
    if number is not None:
        return number
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def _iso(epoch: float | None) -> str | None:
    """An epoch as an ISO-8601 UTC string with a ``Z`` suffix; ``None`` when it cannot be represented."""
    if epoch is None:
        return None
    try:
        moment = datetime.fromtimestamp(epoch, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _clock(epoch: float) -> str:
    """``HH:MM`` in UTC for a reason sentence."""
    try:
        return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%H:%M")
    except (OverflowError, OSError, ValueError):
        return "?"


def _human(seconds: float) -> str:
    """A duration in plain words: ``40 seconds``, ``6 minutes``, ``1 h 5 min``."""
    total = max(0, int(seconds))
    if total < 60:
        return f"{total} second" + ("" if total == 1 else "s")
    if total < 3600:
        minutes = total // 60
        return f"{minutes} minute" + ("" if minutes == 1 else "s")
    hours = total // 3600
    minutes = (total % 3600) // 60
    text = f"{hours} h"
    if minutes:
        text += f" {minutes} min"
    return text


def _with_host(reason: str, gap_s: float, network_ok: object) -> str:
    """Append the host's sleep/network facts to a live run's reason sentence."""
    notes: list[str] = []
    if gap_s > 0:
        notes.append(f"the PC was asleep for {_human(gap_s)}")
    if network_ok is False:
        notes.append("the network is unreachable")
    if notes:
        return reason + "; " + "; ".join(notes)
    return reason


def _is_busy(busy: object, pid: object) -> bool:
    """The injected sampler's answer for ``pid``; a missing pid or any sampler trouble reads as not busy."""
    if not callable(busy):
        return False
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        return bool(busy(pid))
    except Exception:  # noqa: BLE001 - a report must never crash on a sampler hiccup; not busy is the safe answer
        return False


def _entry(kind: str, run_id: str, state: str, reason: str, since: float | None,
           resume: float | None = None) -> dict:
    return {"kind": kind, "id": run_id, "state": state, "reason": reason,
            "since_utc": _iso(since), "resume_utc": _iso(resume)}


def _parked(run_id: str, since: float, limit: dict, gap_s: float, network_ok: object) -> dict:
    """A principal parked on the Claude limit: plain words plus the resume time."""
    base = limit.get("reason")
    if not isinstance(base, str) or not base.strip():
        base = "Claude usage limit reached"
    base = base.strip()
    lowered = base.lower()
    resume_epoch = _parse_epoch(limit.get("resume_utc"))
    if resume_epoch is not None:
        resume = resume_epoch
        if "resume" not in lowered and "reset" not in lowered:
            reason = f"{base}; resumes at {_clock(resume_epoch)} UTC"
        else:
            reason = base
    else:
        resume = None
        if "unknown" not in lowered and "resume" not in lowered:
            reason = f"{base}; reset time unknown"
        else:
            reason = base
    return _entry("principal", run_id, "parked_limit", _with_host(reason, gap_s, network_ok), since, resume)


def _classify_run(run: dict, now: float, busy: object, limit: object, gap_s: float,
                  network_ok: object) -> dict:
    kind_value = run.get("kind")
    kind = kind_value if kind_value in _KINDS else "worker"
    run_id = run.get("id") if isinstance(run.get("id"), str) else ""
    last = _number(run.get("last_event_epoch"))
    started = _number(run.get("started_epoch"))
    reference = last if last is not None else (started if started is not None else now)
    elapsed = max(0.0, now - reference)
    effective = max(0.0, elapsed - gap_s)

    if bool(run.get("ended")):
        return _entry(kind, run_id, "ended", "the run has ended", reference)

    if kind == "principal" and isinstance(limit, dict):
        return _parked(run_id, reference, limit, gap_s, network_ok)

    if bool(run.get("waiting_lane")):
        reason = _with_host("waiting for the host lane (another run holds it)", gap_s, network_ok)
        return _entry(kind, run_id, "waiting_lane", reason, reference)

    # The time-window backbone is liveness.classify; feed it the effective (awake) elapsed time so a sleep gap does
    # not count as silence, then apply process activity on top of its quiet/stalled band.
    base = liveness.classify(reference + effective,
                             {"process_alive": True, "last_event_epoch": last, "started_epoch": started},
                             quiet_after_s=QUIET_AFTER_S, stalled_after_s=STALLED_AFTER_S)
    since = base["since_epoch"] if _number(base.get("since_epoch")) is not None else reference

    if base["state"] == "working":
        state = "working"
        if last is not None:
            reason = f"active; last output {_human(effective)} ago"
        else:
            reason = f"active; no output in {_human(effective)} since start"
    elif base["state"] in ("quiet", "stalled"):
        if _is_busy(busy, run.get("pid")):
            state = "quiet"
            reason = (f"running a long step (no output for {_human(effective)} "
                      f"but the process is using CPU)")
        elif effective >= STALLED_AFTER_S:
            state = "stalled"
            reason = f"no output and no CPU activity for {_human(effective)}"
        else:
            state = "quiet"
            reason = f"no output for {_human(effective)}"
    else:  # defensive: classify only returns the states above with process_alive and no limit/lane
        state = base["state"]
        reason = str(base.get("reason") or "")

    return _entry(kind, run_id, state, _with_host(reason, gap_s, network_ok), since)


def report(now_epoch: float, runs: list[dict], busy: object, limit: dict | None, host: dict | None) -> dict:
    """The ``LivenessInfo`` report for the current instant (see the module docstring).

    ``runs`` are ``{"kind", "id", "pid", "last_event_epoch", "started_epoch", "ended", "waiting_lane"}`` dicts;
    ``busy(pid)`` is the injected process-activity sampler; ``limit`` is the principal limit dict
    (``{"resume_utc", "reason"}``) or ``None``; ``host`` is ``{"sleep_gap_s", "network_ok"}``. Stalled runs are
    listed first; the rest keep the caller's order.
    """
    now = _number(now_epoch)
    if now is None:
        now = 0.0
    facts = host if isinstance(host, dict) else {}
    gap = _number(facts.get("sleep_gap_s"))
    gap = gap if gap is not None and gap > 0 else 0.0
    network_ok = facts.get("network_ok")

    out: list[dict] = []
    if isinstance(runs, (list, tuple)):
        for run in runs:
            out.append(_classify_run(run if isinstance(run, dict) else {}, now, busy, limit, gap, network_ok))

    out.sort(key=lambda entry: 0 if entry["state"] == "stalled" else 1)  # stable: only stalled is moved up
    return {"runs": out}
