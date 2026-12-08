"""NEXUS keeper: health monitoring and bounded automatic recovery of NEXUS services (owner mandate MXCOMNI §2; D99).

The keeper restarts a service only when it ended **unexpectedly**:

* a project supervisor that was started (``supervisor-launch.json`` exists), is not running, and has no ``STOP``
  file. Every intentional stop leaves ``STOP``: ``dcc supervisor stop``, the owner ``stop`` command and
  ``emergency_stop`` (commands.py). Pause and drain keep the supervisor running, so they never trigger a restart.
  Archived projects are never restarted;
* the local API, only while the owner wants it kept (``<data root>/api/keep``, written by ``dcc api start`` and
  removed by ``dcc api stop``).

Recovery is bounded: at most ``MAX_RESTARTS`` per service within ``WINDOW`` seconds, with backoff between attempts.
When the budget is spent the service is an unrecoverable start failure: reported ``blocked`` (status and log) and left
alone until it is healthy again, which in practice means the owner started it. Every decision is appended to ``<data root>/keeper/keeper.log`` (one JSON line, no content).

The keeper runs from the dedicated NEXUS Python (never a Store package that an update can terminate). It is enabled
by ``dcc keeper enable`` (``<data root>/keeper/enabled``); supervisors start it when it is enabled and not running,
and the keeper restarts supervisors, so either recovers the other. ``dcc keeper disable`` stops it for good.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

MAX_RESTARTS = 3
WINDOW = 1800.0                 # seconds
BACKOFF = (0.0, 30.0, 120.0)    # wait before restart attempt n (n = restarts already made in the window)
INTERVAL = 15.0                 # seconds between health checks


@dataclass
class Budget:
    """Restart history of one service (epoch seconds)."""
    attempts: list[float] = field(default_factory=list)
    down_since: float | None = None
    blocked: bool = False      # budget spent: an unrecoverable start failure until the service is healthy again
    reported: bool = False

    def recent(self, now: float) -> list[float]:
        return [t for t in self.attempts if now - t < WINDOW]


def supervisor_needs_restart(info: dict, started_before: bool, archived: bool) -> str | None:
    """Why a supervisor should be restarted, or None. `info` is dcc.supervisor_info()."""
    if archived or not started_before:
        return None
    if info.get("running"):
        return None
    if info.get("stop_requested"):
        return None              # an intentional stop (owner, emergency stop, dcc supervisor stop)
    return "supervisor not running without a stop request"


def api_needs_restart(keep: bool, alive: bool) -> str | None:
    if not keep or alive:
        return None
    return "api not running while the owner keeps it"


def decide(reason: str | None, budget: Budget, now: float) -> str:
    """'ok' | 'wait' | 'restart' | 'blocked' for one service."""
    if reason is None:
        budget.down_since, budget.blocked, budget.reported = None, False, False
        return "ok"
    if budget.blocked:
        return "blocked"
    if budget.down_since is None:
        budget.down_since = now
    recent = budget.recent(now)
    if len(recent) >= MAX_RESTARTS:
        budget.blocked = True
        return "blocked"
    gap = BACKOFF[min(len(recent), len(BACKOFF) - 1)]
    last = max(recent) if recent else budget.down_since
    if now - last < gap:
        return "wait"
    return "restart"


class Keeper:
    """One health-check pass over every service. The environment (paths, process checks, starts) is injected so the
    decision logic is tested without real processes."""

    def __init__(self, root: Path, env):
        self.root = Path(root)
        self.env = env
        self.budgets: dict[str, Budget] = {}
        self.log_path = self.root / "keeper" / "keeper.log"

    def log(self, **rec) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def _service(self, name: str, reason: str | None, start, now: float) -> str:
        b = self.budgets.setdefault(name, Budget())
        verdict = decide(reason, b, now)
        if verdict == "restart":
            b.attempts.append(now)
            try:
                start()
                self.log(service=name, action="restarted", reason=reason, attempt=len(b.recent(now)))
            except Exception as exc:  # noqa: BLE001 - a failed start is recorded and retried within the budget
                self.log(service=name, action="restart_failed", reason=reason, error=type(exc).__name__,
                         detail=str(exc)[:300])
        elif verdict == "blocked" and not b.reported:
            self.log(service=name, action="blocked", reason=reason, restarts=len(b.recent(now)))
            b.reported = True  # logged once; the owner's manual start (service healthy) clears it
        return verdict

    def tick(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        out = {}
        for p in self.env.projects():
            info = self.env.supervisor_info(p["id"])
            reason = supervisor_needs_restart(info, self.env.started_before(p["id"]), bool(p.get("archived")))
            verdict = self._service(f"supervisor:{p['id']}", reason,
                                    lambda pid=p["id"]: self.env.start_supervisor(pid), now)
            if verdict == "ok" and not info.get("running"):  # D140: say why it is down, never "ok"
                verdict = ("archived" if p.get("archived") else "stopped (by owner)" if info.get("stop_requested")
                           else "never started")
            out[f"supervisor:{p['id']}"] = verdict
        reason = api_needs_restart(self.env.api_keep(), self.env.api_alive())
        out["api"] = self._service("api", reason, self.env.start_api, now)
        return out
