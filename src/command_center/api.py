"""DCC local API v1 — read-only, loopback-only, token-authenticated (DCC-06; DECISIONS D23).

Serves the authoritative runtime state of every registered project to the desktop UI: the registry
(`tasks.json`, authoritative in Phase A), the event store (history, replay, live subscription) and supervisor
liveness. It never writes project state (SQLite connections are `query_only`), never executes anything it
reads, and returns provider text only from the explicit content endpoint.

Security: binds 127.0.0.1 only; every request needs `Authorization: Bearer <token>` (random per server
instance, written with the URL to `<data root>/api/endpoint.json` in the user's profile); the Host header must
name the loopback address; an Origin header, when present, must be in the configured allow-list; no CORS
wildcard; GET only.

Limits (G10a/G10d): at most 8 concurrent SSE streams per server (429 beyond it) and at most 60
POST `/commands` per client host per minute (429 beyond it). A 409 never echoes exception text: it carries a
stable `error` plus an `error_id`, and the detail is logged server-side with that id.

Endpoints (JSON unless noted):
  GET /v1/health
  GET /v1/services                   keeper health and the service interpreter (D99)
  GET /v1/projects
  GET /v1/projects/{id}/snapshot
  GET /v1/projects/{id}/events?after=SEQ&limit=N&task=ID&run=RUN_ID
  GET /v1/projects/{id}/events/{seq}/content
  GET /v1/projects/{id}/stream?after=SEQ        text/event-stream: replay after SEQ, then live
  GET /v1/projects/{id}/commands[?limit=N] | /commands/{command_id}
  GET /v1/projects/{id}/conversation?after=SEQ  owner messages and principal activity (text inline, untrusted)
  GET /v1/projects/{id}/execution               execution options/overrides per role (D50)
  GET /v1/projects/{id}/goals                   goals, criteria and evidence (D53)
  GET /v1/projects/{id}/goals/tree              goals nested by parent_id (R1B): roots, criteria counts,
                                                dependencies, blocked reasons; <=500 goals, nesting <=6 levels
  GET /v1/host                                  this host's identity and last discovered profile (D59; read-only)
  GET /v1/projects/{id}/tasks/{task}/tree?path=&ref=branch|base   directory listing of the task branch (D70)
  GET /v1/projects/{id}/tasks/{task}/file?path=&ref=branch|base   one file, bounded, untrusted text (D70)
  GET /v1/projects/{id}/visual                  visual captures and feedback metadata, newest first (D58)
  GET /v1/projects/{id}/visual/{capture}/image?file=NAME   one stored PNG as a data URL (original or annotated)
  GET /v1/projects/{id}/tasks/{task}/previews   configured previews and this task's status records (R1E, D81)
  POST /v1/projects/{id}/tasks/{task}/previews/{name}      start a preview (R1E; launcher injected)
  DELETE /v1/projects/{id}/tasks/{task}/previews/{name}    stop a preview (R1E)
  POST /v1/projects/{id}/commands               {"command_id", "kind", "args"} -> 202 accepted (D36)

Commands are only *accepted* here (durable inbox, idempotent by command_id); the supervisor executes them and
records the outcome. A 202 never means "executed".
"""
from __future__ import annotations

import json
import sys
import logging
import math
import os
import re
import secrets
import select
import socket
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

API_VERSION = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
DEFAULT_ORIGINS = ("tauri://localhost", "http://tauri.localhost", "https://tauri.localhost")
HEARTBEAT_S = 15.0
POLL_S = 0.5

# G10a: local resource limits. Both structures are bounded in memory; a control is only useful if the
# legitimate path is still served below the limit (D26).
MAX_STREAMS = 8                 # concurrent SSE streams per server (override on ApiServer for tests)
MAX_COMMANDS_PER_MIN = 60       # accepted POST /commands per client host per fixed minute window
COMMAND_WINDOW_S = 60.0
STREAM_RETRY_AFTER_S = 5
MAX_RATE_KEYS = 1024            # cap on distinct rate-limit buckets (loopback uses one host)

# R1B: the goal tree is a bounded read model. At most 500 goals are returned (by the existing goals order) and
# nesting is expanded to at most 6 levels; the next level is attached as leaves and `truncated` is set.
GOAL_TREE_MAX = 500
GOAL_TREE_MAX_DEPTH = 6

# R1E (WS4, D81): task states after which a preview is never useful again. Mirrors the scheduler's terminal states;
# a previews request for such a task tears down anything still live before answering.
TERMINAL_TASK_STATES = frozenset({"MERGED", "CANCELLED", "PARKED", "REJECTED"})
TASK_PATH_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
PREVIEW_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")   # same shape as previews.parse_previews' names
ERROR_PREVIEW_LAUNCHER = "preview launcher not configured"

# G10d: stable 409 messages. Exception text is never echoed to the client; it is logged server-side
# with a per-occurrence id.
ERROR_COMMAND_NOT_ACCEPTED = "command could not be accepted"
ERROR_NO_EVENT_STORE = "project has no event store"

_LOG = logging.getLogger(__name__)

# The file this module was loaded from. A module attribute (not a literal in the method) so a test can point it at
# a fake runtime path without copying the module. A development checkout resolves under the source tree, not under
# <data root>/runtime/, and therefore reports no serving runtime (T7B).
_MODULE_PATH = Path(__file__)


def _settings_default(key: str):
    """The product default for a runtime setting the project has not overridden (D62)."""
    import adcc_settings
    return adcc_settings.DEFAULT_RUNTIME.get(key)


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _conflict_body(error: str, exc: BaseException) -> dict:
    """A stable 409 body (G10d): the client gets a fixed message and a random id, never the exception
    text. The detail (type + truncated message, no request headers and never the token) is logged
    server-side with the same id so an operator can correlate it."""
    error_id = secrets.token_hex(6)
    _LOG.error("api 409 error_id=%s detail=%s: %s", error_id, type(exc).__name__, str(exc)[:300])
    return {"error": error, "error_id": error_id}


def _criterion_label(kind: str, spec: dict) -> str:
    """One human-readable label for a criterion's spec (R1B tree view). Untrusted data, rendered as text only."""
    if kind == "task_merged":
        return f"task {spec.get('task', '')} merged"
    if kind == "artifact":
        return f"artifact {spec.get('path', '')}"
    if kind == "verify_command":
        return f"verification {spec.get('name', '')}"
    if kind == "owner_review":
        return str(spec.get("question") or "owner review")
    return kind


def _under(path: Path, root: Path) -> bool:
    """True when `path` is strictly inside `root`, comparing components case-insensitively on Windows."""
    try:
        parts = [os.path.normcase(part) for part in path.parts]
        root_parts = [os.path.normcase(part) for part in root.parts]
    except (AttributeError, TypeError):
        return False
    return len(parts) > len(root_parts) and parts[:len(root_parts)] == root_parts


def _resolve_worktree(project_dir: Path, raw: object) -> Path | None:
    """Resolve a task's `worktree` and refuse anything not strictly under `<project dir>/worktrees/` (R1E).

    The registry normally stores an absolute path. A relative one is interpreted against the project directory.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        path = Path(raw)
        if not path.is_absolute():
            path = project_dir / path
        resolved = path.resolve()
        worktrees = (project_dir / "worktrees").resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return resolved if _under(resolved, worktrees) else None



ATTACH_MAX_BODY = 7_500_000  # D183: base64 of a 5 MB image plus JSON

class Backend:
    """Read model over the DCC data root. All methods are read-only."""

    def __init__(self, data_root: Path):
        self.root = Path(data_root)

    def api_runtime(self, module_path: Path | None = None) -> dict:
        """T7B: which runtime this API module serves versus the promoted one.

        `serving` is the runtime id when the module's resolved path is `<root>/runtime/<id>/...`, else None (a
        development checkout or another root). `promoted` is `<root>/runtime/current.json`'s `runtime` value when it
        is a non-empty string, else None. `stale` is True only when both are known and differ. This method never
        raises: any error (missing/unreadable/corrupt `current.json`, odd paths) leaves the affected value None and
        `stale` False, so `/v1/health` stays 200.
        """
        serving = promoted = None
        try:
            path = Path(module_path) if module_path is not None else _MODULE_PATH
            try:
                resolved = path.resolve()
            except (OSError, RuntimeError):
                resolved = path
            try:
                runtime_root = (self.root / "runtime").resolve()
            except (OSError, RuntimeError):
                runtime_root = self.root / "runtime"
            # Compare resolved paths case-insensitively on Windows (component-wise normcase keeps the id's own case).
            rparts = [os.path.normcase(p) for p in runtime_root.parts]
            mparts = [os.path.normcase(p) for p in resolved.parts]
            if len(mparts) > len(rparts) and mparts[:len(rparts)] == rparts:
                serving = resolved.parts[len(rparts)]  # first component under <data root>/runtime/
        except Exception:  # noqa: BLE001 - a locator must never fail health
            serving = None
        try:
            current = json.loads((self.root / "runtime" / "current.json").read_text(encoding="utf-8"))
            value = current.get("runtime") if isinstance(current, dict) else None
            promoted = value if isinstance(value, str) and value else None
        except (OSError, ValueError):
            promoted = None
        return {"serving": serving, "promoted": promoted,
                "stale": serving is not None and promoted is not None and serving != promoted}

    def project_ids(self) -> list[str]:
        d = self.root / "projects"
        return sorted(p.parent.name for p in d.glob("*/project.json")) if d.is_dir() else []

    def _pdir(self, pid: str) -> Path:
        if not ID_RE.match(pid) or pid not in self.project_ids():
            raise KeyError(pid)
        return self.root / "projects" / pid

    def _db(self, pid: str) -> sqlite3.Connection | None:
        p = self._pdir(pid) / "state" / "dcc.sqlite3"
        if not p.is_file():
            return None
        db = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        return db

    def supervisor(self, pid: str) -> dict:
        import orch  # liveness check (pid + creation time); importing does not configure anything
        state = self._pdir(pid) / "state"
        # D139 (DEMO finding): the owner's global switch pauses every supervisor, so it is reported here too
        # (an unreadable switch file counts as paused, as the supervisor itself treats it).
        project_paused = (state / "PAUSE").exists()
        everything_paused = (self.root / "autonomy-paused.json").exists()
        info: dict = {"running": False, "pid": None, "last_tick": None, "paused": project_paused or everything_paused,
                      "paused_by": ("owner: all autonomy" if everything_paused else "project") if
                      (project_paused or everything_paused) else None,
                      "stop_requested": (state / "STOP").exists(), "runtime": None}
        try:
            spid, start = (state / "supervisor.pid").read_text().split()
            info["pid"] = int(spid)
            info["running"] = orch.alive(int(spid), None if start == "None" else int(start))
        except (OSError, ValueError):
            pass
        for name, key in (("supervisor.json", "last_tick"), ("supervisor-launch.json", "runtime")):
            try:
                info[key] = json.loads((state / name).read_text(encoding="utf-8")).get(key)
            except (OSError, ValueError):
                pass
        return info

    def projects(self) -> list[dict]:
        out = []
        for pid in self.project_ids():
            try:
                proj = json.loads((self.root / "projects" / pid / "project.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if proj.get("archived"):
                continue  # archived projects are out of the active registry (files untouched)
            db = self._db(pid)
            head = db.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0] if db else None
            if db:
                db.close()
            base, mismatch = self.base_branch(pid)
            out.append({"id": pid, "name": proj.get("name"), "repo": proj.get("repo"),
                        "base_branch": base, "base_branch_problem": mismatch, "supervisor": self.supervisor(pid),
                        "event_store": db is not None, "head_seq": head})
        return out

    def base_branch(self, pid: str) -> tuple[str, str | None]:
        """D161: the base branch the supervisor actually uses (its command_center.json) is the only source. The
        registry copy (project.json) must agree; a disagreement is returned as a plain-English problem and the
        views that depend on it refuse, never silently picking one (found by the app audit, 2026-12-09)."""
        d = self._pdir(pid)

        def read(name: str) -> str | None:
            try:
                v = json.loads((d / name).read_text(encoding="utf-8")).get("base_branch")
            except (OSError, ValueError):
                return None
            return v if isinstance(v, str) and v else None
        sup, reg = read("command_center.json"), read("project.json")
        if sup and reg and sup != reg:
            return sup, (f"The base branch is set differently in two places (the supervisor uses {sup}, the "
                         f"project registry says {reg}); fix the project's settings before reviewing.")
        return sup or reg or "main", None

    def _repo(self, pid: str) -> Path | None:
        try:
            r = json.loads((self._pdir(pid) / "command_center.json").read_text(encoding="utf-8")).get("repo")
        except (OSError, ValueError):
            return None
        return Path(r) if isinstance(r, str) and r else None

    def merge_status(self, pid: str) -> dict:
        """G3 (FINISH_PLAN contract MergeStatus): can the integration branch merge into main now? Read-only."""
        import integrate_flow
        base, problem = self.base_branch(pid)
        out = {"integration_branch": base, "main_branch": "main", "ahead": 0, "behind": 0, "conflicts": [],
               "main_checked_out": False, "main_dirty": False, "can_merge": False, "problem": problem}
        repo = self._repo(pid)
        if problem:
            return out
        if repo is None:
            out["problem"] = "This project has no repository on record."
            return out
        if base == "main":
            out["problem"] = ("NEXUS merges this project's work straight into main, so there is no separate "
                              "integration branch to merge.")
            return out
        try:
            st = integrate_flow.status(repo, base, "main")
        except integrate_flow.Refused as exc:
            out["problem"] = str(exc)
            return out
        out.update(ahead=st["ahead"], behind=st["behind"], conflicts=list(st["conflicts"]),
                   main_checked_out=st["main_checked_out"], main_dirty=st["main_checked_out"] and st["dirty"])
        if out["conflicts"]:
            out["problem"] = (f"{len(out['conflicts'])} file(s) were changed both on main and by NEXUS; ask the "
                              "principal to update the integration branch first.")
        elif out["main_dirty"]:
            out["problem"] = "main has uncommitted changes in your checkout; commit or stash them first."
        elif not out["ahead"]:
            out["problem"] = "Nothing to merge: main already has all of NEXUS's work."
        out["can_merge"] = out["problem"] is None
        return out

    def integration_diff(self, pid: str, max_files: int = 300, max_bytes: int = 2_000_000) -> dict | None:
        """G3 (contract IntegrationDiff): main...integration as unified patches per file, bounded. Read-only."""
        import subprocess
        base, problem = self.base_branch(pid)
        repo = self._repo(pid)
        if problem or repo is None or base == "main":
            return None

        def git(*a: str) -> str | None:
            r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, timeout=60)
            return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
        rng = f"main...{base}"
        names = git("diff", "--name-status", "-M", rng)
        if names is None:
            return None
        kinds = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed"}
        files, used, truncated = [], 0, False
        for line in names.splitlines():
            cols = line.split("\t")
            if len(cols) < 2:
                continue
            if len(files) >= max_files or used >= max_bytes:
                truncated = True
                break
            path = cols[-1]
            patch = git("diff", "-M", rng, "--", *cols[1:]) or ""
            if used + len(patch) > max_bytes:
                patch, truncated = "", True
            used += len(patch)
            files.append({"path": path, "status": kinds.get(cols[0][:1], "modified"), "patch": patch})
        return {"base": "main", "head": base, "files": files, "truncated": truncated}

    def git_state(self, pid: str) -> dict | None:
        """G4 (contract GitState): the project's repository state (gitstate), read-only."""
        import gitstate
        repo = self._repo(pid)
        if repo is None:
            return None
        base, _ = self.base_branch(pid)
        return gitstate.state(repo, base if base != "main" else "nexus/integration")

    def honest_status(self, pid: str) -> dict:
        """D175 (plan item 2): exactly one honest state for the project (working / parked / waiting / stuck / idle) with
        who is working and whether a new mission would start now, from the task registry, a live gate record, the
        principal's lease and park record, the pause switches and the supervisor's stall facts. Read-only."""
        import honest_status
        import orch
        import stall_watch
        d = self._pdir(pid)
        state = d / "state"
        try:
            tasks = json.loads((state / "tasks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            tasks = {}
        now_epoch = time.time()

        def epoch(iso):
            try:
                return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
            except ValueError:
                return None
        gate = None
        vdir = state / "verify"
        for f in sorted(vdir.glob("GATE-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:3] if vdir.is_dir() else []:
            try:
                rec = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if rec.get("state") == "running" and orch.alive(rec.get("runner_pid", 0), rec.get("runner_start")):
                gate = {"task": rec.get("task"), "started_epoch": epoch(rec.get("started")), "eta_s": None}
                break
        try:
            lease = json.loads((state / "architect.lease").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lease = None
        active = bool(lease and orch.alive(lease.get("pid", 0), lease.get("pid_start")))
        cfg: dict = {}
        for f, key in ((d / "command_center.json", "runtime"), (state / "config.json", None)):
            try:
                v = json.loads(f.read_text(encoding="utf-8"))
                cfg.update((v.get(key) or {}) if key else v)
            except (OSError, ValueError, AttributeError):
                pass
        try:
            account = json.loads((self.root / "config.json").read_text(encoding="utf-8")).get("principal_claude_config_dir")
        except (OSError, ValueError):
            account = None
        principal = {"active": active, "kind": "interactive" if (lease or {}).get("mode") == "interactive" else "headless",
                     "model": str(cfg.get("architect_model") or "opus"),
                     "account": Path(account).name if isinstance(account, str) and account else None,
                     "since_epoch": epoch((lease or {}).get("acquired"))}
        limit = None
        try:
            lim = json.loads((state / "PRINCIPAL_LIMIT").read_text(encoding="utf-8"))
            resets = lim.get("resets_at")
            limit = {"type": lim.get("type"), "reason": f"the Claude {lim.get('type') or 'usage'} limit",
                     "resume_utc": datetime.fromtimestamp(float(resets), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                     if resets else None}
        except (OSError, ValueError, TypeError):
            pass
        paused = None
        if (self.root / "autonomy-paused.json").exists():
            try:
                why = json.loads((self.root / "autonomy-paused.json").read_text(encoding="utf-8")).get("reason")
            except (OSError, ValueError):
                why = None
            paused = {"by": "owner", "reason": why or "all autonomy is paused"}
        elif (state / "PAUSE").exists():
            paused = {"by": "project", "reason": "this project is paused"}
        else:
            try:  # D178: the principal paused by its owner setting (set_activation_allowance paused)
                if json.loads((state / "config.json").read_text(encoding="utf-8")).get("principal_paused"):
                    paused = {"by": "principal", "reason": "its activations are paused"}
            except (OSError, ValueError):
                pass
        workers = [{"task": tid, "model": t.get("model") or cfg.get("model"), "provider": "kilo"}
                   for tid, t in tasks.items() if isinstance(t, dict) and t.get("state") == "RUNNING"]
        progress = orch.last_progress_epoch(state, vdir)  # D197/D202: not tasks.json, not the stall check's own events
        view = {tid: {"state": t.get("state"), "depends_on": t.get("depends_on") or [],
                      "write_scope": t.get("write_scope") or [],
                      "hold_reason": stall_watch.clean_hold_reason(t.get("hold_reason") or (t.get("history") or [""])[-1])
                      if t.get("state") == "HOLD" else None,
                      "title": t.get("title")} for tid, t in tasks.items() if isinstance(t, dict)}
        stall = stall_watch.blockers(view, now_epoch, running_workers=[w["task"] for w in workers], gate=gate,
                                     principal={"active": active}, limit=limit, last_progress_epoch=progress,
                                     quiet_after_s=60 * int(cfg.get("stall_alert_minutes", 10)),
                                     paused=bool(paused))  # D202: a paused project is parked, never "stuck"
        out = honest_status.status(now_epoch, principal=principal, workers=workers, gate=gate, limit=limit,
                                   paused=paused, stall=stall)
        out["blockers"] = stall.get("blockers", [])[:6]
        out["autopilot"] = orch.autopilot_view(state)  # D188: the active (or last) Autopilot run
        out["work_profile"] = orch.work_profile_view(state)  # D190: "While I'm working" when on
        return out

    def problem_reports(self, pid: str, since_utc: str) -> list[dict]:
        """D198: the owner's problem reports for this project since `since_utc` (CP9 friction channel, D190), newest
        first, at most 50. Read-only."""
        out = []
        f = self.root / "friction" / "problems.jsonl"
        try:
            lines = f.read_text(encoding="utf-8").splitlines() if f.is_file() else []
        except OSError:
            lines = []
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("project") == pid and str(r.get("utc", "")) >= since_utc[:19]:
                out.append({"id": r.get("id"), "utc": r.get("utc"), "text": str(r.get("text", ""))[:4000]})
        return list(reversed(out))[:50]

    def autopilot_preflight(self, pid: str, run_until: str | None, hours: str | None) -> dict:
        """D185 (plan item 6, Autopilot): the preflight checklist shown before an Autopilot run starts
        (autopilot_preflight.check), from the same sources as the honest status. Read-only. Provider keys are never
        loaded here (R22GO), so key presence is reported as not checked; the launcher's key-free DeepSeek balance
        file gives the budget line."""
        import autopilot_preflight
        import orch
        state = self._pdir(pid) / "state"  # KeyError for an unknown project
        cfg: dict = {}
        for f, key in ((self._pdir(pid) / "command_center.json", "runtime"), (state / "config.json", None)):
            try:
                v = json.loads(f.read_text(encoding="utf-8"))
                cfg.update((v.get(key) or {}) if key else v)
            except (OSError, ValueError, AttributeError):
                pass
        try:
            acts = json.loads((state / "architect-activations.json").read_text(encoding="utf-8"))
            today = datetime.now().strftime("%Y-%m-%d")
            used = sum(1 for a in acts if str(a.get("time", "")).startswith(today))
            left = max(0, int(orch.activation_allowance(cfg)["limit"]) - used)
        except (OSError, ValueError, TypeError, KeyError):
            left = None
        paused = ((self.root / "autonomy-paused.json").exists() or (state / "PAUSE").exists()
                  or bool(cfg.get("principal_paused")))
        try:
            resets = json.loads((state / "PRINCIPAL_LIMIT").read_text(encoding="utf-8")).get("resets_at")
            parked = (datetime.fromtimestamp(float(resets), timezone.utc).strftime("%a %d %b %H:%M UTC")
                      if resets else "a later check")
        except (OSError, ValueError, TypeError):
            parked = None
        facts: dict = {"principal": {"paused": paused, "limit_parked_until": parked,
                                     "activations_left_today": left},
                       "preconditions": {"ok": True, "missing": []}}
        try:
            bal = json.loads((self.root / "providers" / "deepseek-balance.json").read_text(encoding="utf-8"))
            usd = next((float(b.get("total") or b.get("total_balance")) for b in bal.get("balances") or []
                        if b.get("currency") == "USD"), None)
        except (OSError, ValueError, TypeError):
            usd = None
        if usd is not None:
            facts["budget"] = {"deepseek_usd_left": usd, "deepseek_usd_cap": None}
        if run_until:
            try:
                facts["run_until"] = {"kind": run_until, "hours": float(hours) if hours else None}
            except ValueError:
                facts["run_until"] = {"kind": run_until, "hours": None}
        return autopilot_preflight.check(facts)

    def claude_accounts(self) -> dict:
        """G5 (contract ClaudeAccountsInfo): the principal's account folders (D166), sign-in by file existence only,
        and the active account's 5-hour and weekly windows from the newest principal stream (Claude Code's own
        rate_limit_event). Read-only; never reads a credentials file."""
        import claude_accounts
        try:
            cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cfg = {}
        active = cfg.get("principal_claude_config_dir") if isinstance(cfg.get("principal_claude_config_dir"), str) else None
        accounts = claude_accounts.accounts(self.root, active)
        logs = sorted((p for pid in self.project_ids()
                       for p in (self.root / "projects" / pid / "state" / "arch-logs").glob("architect-*.jsonl")),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:1]
        reserve = 0.9
        for pid in self.project_ids():
            try:
                v = json.loads((self.root / "projects" / pid / "state" / "config.json").read_text(encoding="utf-8"))
                reserve = float(v.get("principal_weekly_reserve", reserve))
                break
            except (OSError, ValueError, TypeError):
                continue
        for a in accounts:
            if a.get("active") and active and logs:
                u = claude_accounts.usage_for(active, [(logs[0], active)])
                if u:
                    a.update(five_hour=u.get("five_hour"), seven_day=u.get("seven_day"),
                             observed_utc=u.get("observed_utc"))
        return {"accounts": accounts, "reserve": reserve}

    def toolchain(self, path: str | None) -> dict | None:
        """G4 (contract ToolchainInfo): what a repository needs and whether NEXUS's Low workers have it (the Low
        PATH folders the owner configured for the registered projects). Read-only; runs only `<tool> --version`."""
        import toolchain
        if not isinstance(path, str) or not re.fullmatch(r"[A-Za-z]:[\\/][^\x00-\x1f]{0,1000}", path) \
                or not Path(path).is_dir():
            return None
        dirs: list[str] = []
        for pid in self.project_ids():
            try:
                rt = json.loads((self._pdir(pid) / "command_center.json").read_text(encoding="utf-8")).get("runtime") or {}
            except (OSError, ValueError, KeyError):
                continue
            tc = rt.get("low_toolchain") or {}
            dirs += [os.path.expandvars(os.path.expanduser(str(d))) for d in tc.get("path_dirs") or []]
            for home in ("java_home", "gradle_home"):
                if tc.get(home):
                    dirs.append(str(Path(os.path.expandvars(os.path.expanduser(str(tc[home])))) / "bin"))
        import subprocess

        def runner(argv):
            r = subprocess.run(argv, capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return r.returncode, (r.stdout or "") + (r.stderr or "")
        return toolchain.info(Path(path), list(dict.fromkeys(dirs)), runner)

    def deepseek_balance(self, max_age_s: float = 300) -> dict:
        """G7 (contract DeepSeekBalance): the key-free answer the launcher writes (`dcc provider balance deepseek`,
        which alone uses the owner's stored key; R22GO: this process never loads keys). A missing or stale file is
        refreshed by running the launcher once (bounded)."""
        import subprocess
        import sys
        f = self.root / "providers" / "deepseek-balance.json"
        try:
            fresh = time.time() - f.stat().st_mtime < max_age_s
        except OSError:
            fresh = False
        if not fresh:
            env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
            env["DCC_DATA_ROOT"] = str(self.root)
            try:
                subprocess.run([sys.executable, str(Path(__file__).with_name("dcc.py")), "provider", "balance",
                                "deepseek"], capture_output=True, timeout=30, env=env, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"available": None, "balances": [], "checked_utc": None,
                    "error": "The balance could not be checked just now."}

    def liveness(self, pid: str, window_s: float = 1.0) -> dict:
        """G6 (contract LivenessInfo): what is working, quiet, stalled or parked right now, from the task registry,
        the newest event per task, the principal's lease and limit file, and one shared CPU sample of each run's
        process tree (proc_activity, CP15). Read-only."""
        import liveness_report
        import proc_activity
        state = self._pdir(pid) / "state"
        try:
            registry = json.loads((state / "tasks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            registry = {}

        def epoch(iso: str | None) -> float | None:
            try:
                return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() if iso else None
            except ValueError:
                return None
        db = self._db(pid)
        last: dict[str, float | None] = {}
        runs: list[dict] = []
        for tid, t in sorted(registry.items()):
            if not isinstance(t, dict) or t.get("state") != "RUNNING":
                continue
            rpid = None
            for h in reversed(t.get("history") or []):
                m = re.search(r"runner pid (\d+)", str(h))
                if m:
                    rpid = int(m.group(1))
                    break
            if db is not None:
                row = db.execute("SELECT MAX(observed_at_utc) FROM events WHERE task_id=?", (tid,)).fetchone()
                last[tid] = epoch(row[0]) if row else None
            runs.append({"kind": "worker", "id": tid, "pid": rpid, "last_event_epoch": last.get(tid),
                         "started_epoch": epoch(t.get("started")), "ended": False, "waiting_lane": False})
        try:
            lease = json.loads((state / "architect.lease").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lease = None
        if isinstance(lease, dict) and str(lease.get("holder", "")).startswith("headless-runner-"):
            ppid = lease.get("pid")
            pl = None
            if db is not None:
                row = db.execute("SELECT MAX(observed_at_utc) FROM events WHERE actor_role='principal'").fetchone()
                pl = epoch(row[0]) if row else None
            runs.append({"kind": "principal", "id": "principal", "pid": ppid if isinstance(ppid, int) else None,
                         "last_event_epoch": pl, "started_epoch": epoch(lease.get("acquired")), "ended": False,
                         "waiting_lane": False})
        if db is not None:
            db.close()
        trees = {r["pid"]: proc_activity.tree(r["pid"]) for r in runs if r.get("pid")}
        before = {p: proc_activity.cpu_seconds(ts) for p, ts in trees.items()}
        if trees:
            time.sleep(window_s)
        moved = {p: proc_activity.cpu_seconds(ts) - before[p] for p, ts in trees.items()}
        limit = None
        try:
            lim = json.loads((state / "PRINCIPAL_LIMIT").read_text(encoding="utf-8"))
            resets = lim.get("resets_at")
            limit = {"resume_utc": datetime.fromtimestamp(float(resets), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                     if resets else None, "reason": "the Claude usage limit was reached"}
        except (OSError, ValueError, TypeError):
            pass
        return liveness_report.report(time.time(), runs, lambda p: moved.get(p, 0.0) >= 0.05 * max(window_s, 0.1),
                                      limit, {"sleep_gap_s": None, "network_ok": None})

    def snapshot(self, pid: str) -> dict:
        state = self._pdir(pid) / "state"
        try:
            registry = json.loads((state / "tasks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            registry = {}
        tasks = []
        for tid, t in sorted(registry.items(), key=lambda kv: (kv[1].get("priority", 50), kv[0])):
            tasks.append({"id": tid, "state": t.get("state"), "attempts": t.get("attempts", 0),
                          "branch": t.get("branch"), "base": t.get("base"), "worktree": t.get("worktree"),
                          "depends_on": t.get("depends_on", []), "priority": t.get("priority", 50),
                          "model": t.get("model"), "session_id": t.get("session_id"),
                          "started": t.get("started"), "write_scope": t.get("write_scope")})
        snap = {"api_version": API_VERSION, "api_runtime": self.api_runtime(), "project_id": pid,
                "generated_at_utc": _utc(),
                "supervisor": self.supervisor(pid), "tasks": tasks, "tasks_source": "tasks.json (authoritative)",
                "runs": [], "head_seq": None, "drift": None, "lease": None,
                "auth_hold": (state / "AUTH_HOLD").read_text(encoding="utf-8")[:500] if (state / "AUTH_HOLD").exists() else None}
        try:
            snap["lease"] = json.loads((state / "architect.lease").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        runtime: dict = {}
        for f in (self._pdir(pid) / "command_center.json", state / "config.json"):  # install, then overrides
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                runtime.update(data.get("runtime", {}) if f.name == "command_center.json" else data)
            except (OSError, ValueError):
                pass
        snap["configured"] = {"worker_model": runtime.get("model"), "architect_model": runtime.get("architect_model"),
                              "max_workers": runtime.get("max_workers"), "auto_architect": runtime.get("auto_architect"),
                              "local_max_workers": runtime.get("local_max_workers", _settings_default("local_max_workers")),
                              "source": "configuration, not an observation"}
        db = self._db(pid)
        if db:
            try:
                snap["head_seq"] = db.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
                snap["runs"] = [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY started_utc")]
                proj = {r["task_id"]: r["state"] for r in db.execute("SELECT task_id, state FROM tasks")}
                snap["drift"] = [tid for tid, t in registry.items() if proj.get(tid) != t.get("state")]
            finally:
                db.close()
        return snap

    def execution(self, pid: str) -> dict:
        """D50: per role, the execution options the harness declares (manifest, exact tokens), the project's current
        override and its origin, and what the last real run applied. Never claims a confirmed effective value."""
        import profiles
        pdir = self._pdir(pid)
        try:
            install = json.loads((pdir / "command_center.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            install = {}
        runtime = dict(install.get("runtime") or {})
        try:
            runtime.update(json.loads((pdir / "state" / "config.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        try:
            global_cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            global_cfg = {}
        last = {}
        db = self._db(pid)
        if db:
            try:
                for r in db.execute("SELECT actor_role, payload_json FROM events WHERE kind='run.ended' ORDER BY seq DESC LIMIT 200"):
                    p = json.loads(r["payload_json"] or "{}")
                    if r["actor_role"] not in last and p.get("execution") is not None:
                        last[r["actor_role"]] = p["execution"]
            finally:
                db.close()
        roles = {}
        for role, cmd_key, model_key in (("principal", "architect_command", "architect_model"), ("worker", "worker_command", "model")):
            harness = profiles.harness_id(install.get(cmd_key) or [])
            model = runtime.get(model_key)
            manifest = profiles.load_manifest(harness) if harness else None
            spec = ((manifest or {}).get("controls") or {}).get("reasoning_effort") or {}
            mspec = (spec.get("models") or {}).get(model or "", {}) if "models" in spec else spec
            resolved = profiles.resolve(profiles.layers_for(role, runtime, global_cfg)).get("reasoning_effort")
            roles[role] = {"harness": harness, "harness_version_tested": ((manifest or {}).get("harness") or {}).get("tested_version"),
                           "model_configured": model,
                           "reasoning_effort": {
                               "options": mspec.get("values") or [],
                               "model_default": (mspec.get("default") or spec.get("default") or {}).get("meaning"),
                               "warnings": mspec.get("warnings") or {},
                               "current": resolved,  # None = Model default (no flag)
                               "scope": spec.get("scope"), "change_in_session": spec.get("change_in_session"),
                               "confirmation": (spec.get("confirmation") or {}).get("effective_value", "none")},
                           "last_applied": last.get(role)}
        return {"project_id": pid, "roles": roles,
                "note": "options come from the harness capability manifests; 'current: null' means Model default"}

    def goals(self, pid: str) -> dict:
        """D53: goals with criteria and evidence, read-only. A project whose store predates v4 has no goals yet."""
        db = self._db(pid)
        if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='goals'").fetchone():
            if db:
                db.close()
            return {"goals": [], "schema": "pre-v4"}
        try:
            out = []
            for g in db.execute("SELECT * FROM goals ORDER BY priority, created_utc"):
                d = dict(g)
                d["spec"], d["limits"] = json.loads(d.pop("spec_json")), json.loads(d.pop("limits_json"))
                crit = []
                for c in db.execute("SELECT * FROM goal_criteria WHERE goal_id=? ORDER BY criterion_id", (d["goal_id"],)):
                    cd = dict(c)
                    cd["spec"] = json.loads(cd.pop("spec_json"))
                    ev = cd.pop("evidence_json")
                    cd["evidence"] = json.loads(ev) if ev else None
                    crit.append(cd)
                d["criteria"] = crit
                d["depends_on"] = [r[0] for r in db.execute("SELECT depends_on FROM goal_dependencies WHERE goal_id=?",
                                                            (d["goal_id"],))]
                out.append(d)
            return {"goals": out, "schema": "v4"}
        finally:
            db.close()

    def goal_tree(self, pid: str) -> dict:
        """R1B: goals nested by `parent_id`, read-only and bounded (<=500 goals, nesting <=6 levels).

        Shape: `{tree: [node], count, truncated, schema}` where a node is
        `{goal_id, title, level, state, parent_id, criteria: {total, met, items: [{criterion_id, name, state}]},
        depends_on: [goal_id], blocked_reason, children: [node]}`.

        Roots are goals without a parent or whose parent is not among the returned goals. Corrupt parent cycles are
        broken deterministically (the smallest id in a cycle is rooted), so every goal appears exactly once. A deeper
        level than six is attached as leaves (`children: []`) with `truncated: true`; the 501st goal and beyond are
        omitted (the existing `priority, created_utc` order decides which 500 are returned).
        """
        db = self._db(pid)
        if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='goals'").fetchone():
            if db:
                db.close()
            return {"tree": [], "count": 0, "truncated": False, "schema": "pre-v4"}
        try:
            rows = db.execute("SELECT * FROM goals ORDER BY priority, created_utc, goal_id LIMIT ?",
                              (GOAL_TREE_MAX + 1,)).fetchall()
            truncated = len(rows) > GOAL_TREE_MAX
            rows = rows[:GOAL_TREE_MAX]
            by_id = {r["goal_id"]: r for r in rows}
            order = [r["goal_id"] for r in rows]

            items: dict[str, list[dict]] = {}
            for c in db.execute("SELECT * FROM goal_criteria ORDER BY criterion_id"):
                if c["goal_id"] not in by_id:
                    continue
                spec = json.loads(c["spec_json"] or "{}")
                items.setdefault(c["goal_id"], []).append(
                    {"criterion_id": c["criterion_id"], "name": _criterion_label(c["kind"], spec),
                     "state": c["state"]})
            deps: dict[str, list[str]] = {}
            for d in db.execute("SELECT goal_id, depends_on FROM goal_dependencies ORDER BY depends_on"):
                if d["goal_id"] in by_id:
                    deps.setdefault(d["goal_id"], []).append(d["depends_on"])

            # Effective parent: only a parent that is part of the bounded set and is not the goal itself.
            parent: dict[str, str | None] = {}
            for gid in order:
                p = by_id[gid]["parent_id"]
                parent[gid] = p if isinstance(p, str) and p in by_id and p != gid else None

            # Break each parent cycle by rooting its smallest id. Without this, a corrupt store would loop forever.
            broken: set[str] = set()
            for start in order:
                path: list[str] = []
                seen: dict[str, int] = {}
                cur: str | None = start
                while cur is not None and cur not in broken:
                    if cur in seen:
                        broken.add(min(path[seen[cur]:]))
                        break
                    seen[cur] = len(path)
                    path.append(cur)
                    cur = parent.get(cur)
            for gid in broken:
                parent[gid] = None

            children: dict[str, list[str]] = {gid: [] for gid in order}
            roots: list[str] = []
            for gid in order:
                p = parent.get(gid)
                if p is not None and p in children:
                    children[p].append(gid)
                else:
                    roots.append(gid)

            def node(gid: str, kids: list[dict]) -> dict:
                r = by_id[gid]
                crit = items.get(gid, [])
                return {"goal_id": gid, "title": r["title"], "level": r["level"], "state": r["state"],
                        "parent_id": parent.get(gid), "criteria": {
                            "total": len(crit), "met": sum(1 for c in crit if c["state"] == "satisfied"),
                            "items": crit},
                        "depends_on": deps.get(gid, []), "blocked_reason": r["blocked_reason"],
                        "children": kids}

            def build(gid: str, depth: int) -> dict:
                nonlocal truncated
                if depth >= GOAL_TREE_MAX_DEPTH:
                    kids = [node(c, []) for c in children[gid]]
                    if kids:
                        truncated = True
                    return node(gid, kids)
                return node(gid, [build(c, depth + 1) for c in children[gid]])

            tree = [build(gid, 1) for gid in roots]

            def total(node_: dict) -> int:
                return 1 + sum(total(child) for child in node_["children"])

            return {"tree": tree, "count": sum(total(n) for n in tree), "truncated": truncated, "schema": "v4"}
        finally:
            db.close()

    def events(self, pid: str, after: int, limit: int, task: str | None = None, run: str | None = None) -> list[dict]:
        db = self._db(pid)
        if db is None:
            return []
        try:
            q, args = "SELECT * FROM events WHERE seq > ?", [after]
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='event_supersessions'").fetchone():
                q += " AND event_id NOT IN (SELECT original_event_id FROM event_supersessions)"  # D39
            if task:
                q, args = q + " AND task_id = ?", args + [task]
            if run:
                q, args = q + " AND run_id = ?", args + [run]
            rows = db.execute(q + " ORDER BY seq LIMIT ?", args + [limit]).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d.pop("payload_json"))
                raw = d.pop("raw_ref_json")
                d["raw_ref"] = json.loads(raw) if raw else None
                d["has_content"] = d["visibility"] == "transcript"
                out.append(d)
            return out
        finally:
            db.close()

    def _store(self, pid: str):
        import store as st
        p = self._pdir(pid) / "state" / "dcc.sqlite3"
        if not p.is_file():
            raise LookupError("project has no event store")
        return st.Store(p, pid, migrate=False)

    def submit(self, pid: str, body: dict, issued_by: str = "desktop") -> tuple[int, dict]:
        """`issued_by` is set by the server side (the loopback API = desktop; the future remote gateway passes the
        authenticated device, D49); it is never read from the request body."""
        import commands
        cid, kind, args = body.get("command_id"), body.get("kind"), body.get("args", {})
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{8,80}", cid):
            return 400, {"error": "command_id: 8-80 chars [A-Za-z0-9_.:-]"}
        errs = commands.validate(kind, args) if isinstance(kind, str) else ["kind must be a string"]
        if errs:
            return 400, {"error": "; ".join(errs)}
        s = self._store(pid)
        try:
            r = s.submit_command(cid, kind, args, issued_by)
        except Exception as exc:  # noqa: BLE001
            return 409, _conflict_body(ERROR_COMMAND_NOT_ACCEPTED, exc)
        finally:
            s.close()
        sup = self.supervisor(pid)
        return 202, {"command_id": cid, "state": r["state"], "duplicate": r["duplicate"],
                     "supervisor_running": sup["running"],
                     "note": "accepted into the inbox; the supervisor executes it" if sup["running"]
                     else "accepted into the inbox; no supervisor is running, so it will wait"}

    def commands(self, pid: str, cid: str | None, limit: int) -> dict | list | None:
        db = self._db(pid)
        if db is None:
            return [] if cid is None else None
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='commands'").fetchone():
                return [] if cid is None else None
            rows = db.execute("SELECT * FROM commands WHERE command_id=?" if cid else
                              "SELECT * FROM commands ORDER BY issued_at_utc DESC, rowid DESC LIMIT ?",
                              (cid,) if cid else (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["args"] = json.loads(d.pop("args_json"))
                d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
                out.append(d)
            return (out[0] if out else None) if cid else out
        finally:
            db.close()

    def conversation(self, pid: str, after: int, limit: int, before: int | None = None) -> dict:
        """Owner messages and principal activity in order. Text is included inline (owner UI only) and marked
        untrusted; tool inputs are never included (the store does not hold them).
        DECIDE9 §4: `before` returns the LAST `limit` items with seq < before (in ascending order), so the app opens
        on the latest page (`before` = a very large number) and fetches earlier pages on demand; `earlier` says
        whether older items exist. `after` paging (incremental polling) is unchanged."""
        db = self._db(pid)
        if db is None:
            return {"items": [], "next_after": after, "messages": []}
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='event_supersessions'").fetchone():
            db.close()
            return {"items": [], "next_after": after, "messages": [], "note": "database schema older than v3"}
        try:
            where = ("e.event_id NOT IN (SELECT original_event_id FROM event_supersessions) "
                     "AND (e.actor_role IN ('principal', 'owner') OR e.kind IN ('legacy.architect_run_ended', "
                     "'message.delivery', 'command.state', 'legacy.cancel_state'))")
            sel = "SELECT e.*, c.text AS content FROM events e LEFT JOIN event_content c ON c.event_id = e.event_id "
            earlier = None
            if before is not None:
                rows = list(reversed(db.execute(sel + f"WHERE e.seq < ? AND {where} ORDER BY e.seq DESC LIMIT ?",
                                                (before, limit)).fetchall()))
                first = rows[0]["seq"] if rows else before
                earlier = db.execute(f"SELECT 1 FROM events e WHERE e.seq < ? AND {where} LIMIT 1",
                                     (first,)).fetchone() is not None
            else:
                rows = db.execute(sel + f"WHERE e.seq > ? AND {where} ORDER BY e.seq LIMIT ?", (after, limit)).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d.pop("payload_json"))
                d.pop("raw_ref_json", None)
                d["trust"] = "untrusted" if d.get("content") is not None else None
                items.append(d)
            msgs = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='owner_messages'").fetchone():
                msgs = [dict(r) for r in db.execute("SELECT * FROM owner_messages ORDER BY created_utc")]
            out = {"items": items, "next_after": items[-1]["seq"] if items else after, "messages": msgs}
            if before is not None:
                out["earlier"] = earlier
                out["first_seq"] = items[0]["seq"] if items else None
            return out
        finally:
            db.close()

    #: D107: what each NEXUS worker harness supports for checkpoints (transcripts.locate support levels).
    CHECKPOINT_SUPPORT = {"kilo": "partial", "claude-code": "supported", "codex": "unsupported",
                          "antigravity": "unsupported", "acp": "unsupported", "pi": "unsupported"}

    def checkpoints(self, pid: str, task: str | None) -> dict | None:
        pdir = self.root / "projects" / pid
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", pid) or not (pdir / "command_center.json").is_file():
            return None
        if task is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", task):
            return {"checkpoints": [], "support": self.CHECKPOINT_SUPPORT, "error": "bad task id"}
        db = self._db(pid)
        rows = []
        try:
            return self._checkpoint_rows(db, pid, task, rows)
        finally:
            if db is not None:
                db.close()

    def _checkpoint_rows(self, db, pid: str, task: str | None, rows: list) -> dict:
        if db is not None and db.execute("SELECT 1 FROM sqlite_master WHERE name='checkpoints'").fetchone():
            sql = ("SELECT checkpoint_id, task_id, harness, session_id, state, label, created_utc, git_json, "
                   "transcript_json FROM checkpoints WHERE project_id=?")
            args = [pid]
            if task:
                sql += " AND task_id=?"
                args.append(task)
            for r in db.execute(sql + " ORDER BY created_utc DESC, rowid DESC LIMIT 200", args).fetchall():
                d = dict(r)
                g = json.loads(d.pop("git_json") or "{}")
                tr = json.loads(d.pop("transcript_json") or "{}")
                d["git"] = {"head": g.get("head"), "branch": g.get("branch")}
                d["transcript"] = {"kind": tr.get("kind"),  # checkpoints._transcript_metadata: kind is top-level
                                   "support": self.CHECKPOINT_SUPPORT.get(d.get("harness"), "unsupported")}
                rows.append(d)
        return {"checkpoints": rows, "support": self.CHECKPOINT_SUPPORT}

    def activations(self, pid: str) -> dict | None:
        """D106: the project's principal activation report (read-only; files only, no orch reconfiguration)."""
        pdir = self.root / "projects" / pid
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", pid) or not (pdir / "command_center.json").is_file():
            return None
        import allowance
        return allowance.report(pdir / "state", allowance.project_config(pdir))

    def settings(self, pid: str) -> dict | None:
        """D117 (SETUI): the owner-adjustable runtime settings with their effective values (read-only)."""
        pdir = self.root / "projects" / pid
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", pid) or not (pdir / "command_center.json").is_file():
            return None
        import allowance
        import runtime_settings
        return runtime_settings.effective(allowance.project_config(pdir))

    def providers(self) -> dict:
        """D113 (BILLMODES): every provider's usage policy with its effective mode and validation (read-only; the
        policy file holds credential names only, never keys)."""
        import provider_policy
        data = provider_policy.load(self.root)
        out = []
        for pid, e in sorted((data.get("providers") or {}).items()):
            if isinstance(e, dict):
                out.append({"provider": pid, "mode": provider_policy.effective_mode(e), "configured_mode": e.get("mode"),
                            "mechanism": e.get("mechanism"), "budgets": e.get("budgets") or {},
                            "models": sorted((e.get("models") or {}).keys()), "problems": provider_policy.validate(e),
                            "changed_utc": e.get("changed_utc")})
        return {"providers": out, "legacy": "providers without an entry keep their existing behaviour",
                "modes": list(provider_policy.MODES), "mechanisms": list(provider_policy.MECHANISMS)}

    def services(self) -> dict:
        """D99/R13D: what the keeper last observed (status.json) and the service interpreter (service.json). Read-only:
        never starts, stops or restarts anything. Missing files are reported as unknown, never invented."""
        kd = self.root / "keeper"

        def read(p: Path):
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
        st = read(kd / "status.json") or {}
        alive = False
        try:
            import orch
            kp, ks = (kd / "keeper.pid").read_text().split()
            alive = orch.alive(int(kp), None if ks == "None" else int(ks))
        except (OSError, ValueError):
            pass
        svc = read(self.root / "service.json")
        return {"keeper": {"enabled": (kd / "enabled").exists(), "running": alive, "utc": st.get("utc"),
                           "services": st.get("services") or {}},
                "python": {"path": (svc or {}).get("python") or sys.executable,
                           "selected": "dedicated" if svc else "current"}}

    def host(self) -> dict:
        """D59: identity + the last `dcc host discover` profile (tools, runtimes, hardware). Never runs discovery."""
        import host
        ident = host.identity(self.root, create=False)
        p = self.root / "host-profile.json"
        prof = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
        return {"identity": {k: ident.get(k) for k in ("host_id", "name", "created_utc", "resources")} if ident else None,
                "profile": prof, "stale_hint": "run `dcc host discover` to refresh" if prof else "not discovered yet"}

    def visual(self, pid: str) -> dict:
        import capture
        return {"captures": capture.list_meta(self._pdir(pid) / "state"), "trust": "window titles untrusted"}

    def visual_image(self, pid: str, cap: str, name: str | None) -> dict | None:
        """One stored PNG of a capture (the original, or an annotated variant listed in its metadata)."""
        import base64
        import capture
        state = self._pdir(pid) / "state"
        rec = capture.load_meta(state, cap)
        if rec is None:
            return None
        allowed = {f"{cap}.png"} | {f["annotated"] for f in rec.get("feedback") or []}
        name = name or f"{cap}.png"
        if name not in allowed:
            return None
        p = state / "visual" / name
        if not p.exists() or p.stat().st_size > 24_000_000:
            return None
        return {"capture_id": cap, "file": name, "width": rec["width"], "height": rec["height"],
                "data_url": "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")}

    _PATH_RE = re.compile(r"[A-Za-z0-9 ._/+@()\[\]-]{0,400}")

    def _task_git(self, pid: str, tid: str, ref: str):
        """(git runner, resolved ref) for a task's branch or its base; refs come from the registry, never from the
        request (D41/D70)."""
        import subprocess
        t = self.task_record(pid, tid)
        if t is None or not t.get("branch"):
            return None, None
        proj = json.loads((self._pdir(pid) / "project.json").read_text(encoding="utf-8"))
        base, mismatch = self.base_branch(pid)
        if ref != "branch" and not t.get("base") and mismatch:
            return None, None  # D161: never show a possibly wrong base
        name = t["branch"] if ref == "branch" else (t.get("base") or base)
        if not re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", name) or name.startswith("-") or ".." in name:
            return None, None

        def git(*args: str, text: bool = True):
            r = subprocess.run(["git", "-C", proj["repo"], *args], capture_output=True, text=text,
                               **({"encoding": "utf-8", "errors": "replace"} if text else {}), timeout=30,
                               creationflags=0x08000000)
            return r.stdout if r.returncode == 0 else None
        return git, name

    def _safe_path(self, path: str | None) -> str | None:
        path = (path or "").replace("\\", "/").strip("/")
        if not self._PATH_RE.fullmatch(path) or ".." in path.split("/") or ":" in path:
            return None
        return path

    def task_tree(self, pid: str, tid: str, path: str | None, ref: str = "branch") -> dict | None:
        """Directory listing of a task's branch (ref=branch) or base (ref=base) at `path` (D70). Read-only."""
        rel = self._safe_path(path)
        if rel is None or ref not in ("branch", "base"):
            return {"error": "invalid path or ref"}
        git, name = self._task_git(pid, tid, ref)
        if git is None:
            return None
        out = git("ls-tree", "-l", "-z", name, "--", (rel + "/") if rel else ".")
        if out is None:
            return None
        entries = []
        for rec in out.split("\0"):
            if not rec.strip():
                continue
            meta, _, fname = rec.partition("\t")
            mode, typ, _obj, size = (meta.split() + ["", "", "", ""])[:4]
            entries.append({"name": fname.rsplit("/", 1)[-1], "path": fname, "type": "dir" if typ == "tree" else "file",
                            "size": int(size) if size.isdigit() else None})
        entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
        return {"task": tid, "ref": ref, "ref_name": name, "path": rel, "entries": entries[:2000],
                "truncated": len(entries) > 2000, "note": "committed content of the branch; uncommitted worktree "
                "changes are not shown"}

    def task_file(self, pid: str, tid: str, path: str | None, ref: str = "branch") -> dict | None:
        """One file of a task's branch or base, bounded and returned as UNTRUSTED text (D70)."""
        rel = self._safe_path(path)
        if not rel or ref not in ("branch", "base"):
            return {"error": "invalid path or ref"}
        git, name = self._task_git(pid, tid, ref)
        if git is None:
            return None
        size = git("cat-file", "-s", f"{name}:{rel}")
        if size is None:
            return None
        raw = git("show", f"{name}:{rel}", text=False) or b""
        limit = 262_144
        binary = b"\0" in raw[:8192]
        text = None if binary else raw[:limit].decode("utf-8", "replace")
        return {"task": tid, "ref": ref, "ref_name": name, "path": rel, "size": int(size.strip() or 0),
                "binary": binary, "text": text, "truncated": len(raw) > limit, "trust": "untrusted"}

    def task_record(self, pid: str, tid: str) -> dict | None:
        snap_tasks = {t["id"]: t for t in self.snapshot(pid)["tasks"]}
        return snap_tasks.get(tid)

    def preview_config(self, pid: str) -> tuple[dict, str | None]:
        """R1E: the owner's `previews` block from the project's install config (`<project dir>/command_center.json`).

        Never reads `<state>/config.json` (an agent can write that). Returns `(specs, error)`: an absent block is
        empty and not an error; an unreadable or invalid block is empty with a bounded error string for display.
        """
        import previews
        path = self._pdir(pid) / "command_center.json"
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}, None
        except OSError as exc:
            return {}, f"cannot read command_center.json ({type(exc).__name__})"
        try:
            cfg = json.loads(text)
        except ValueError:
            return {}, "command_center.json is not valid JSON"
        if not isinstance(cfg, dict):
            return {}, "command_center.json is not a JSON object"
        if "previews" not in cfg:
            return {}, None
        try:
            return previews.parse_previews(cfg["previews"]), None
        except ValueError as exc:
            return {}, str(exc)[:300]

    def task_diff(self, pid: str, tid: str) -> dict | None:
        """Read-only diff of a task branch against its base (D41). Refs come from the registry, never from the
        request; output is bounded and returned as untrusted text."""
        import subprocess
        t = self.task_record(pid, tid)
        if t is None or not t.get("branch"):
            return None
        proj = json.loads((self._pdir(pid) / "project.json").read_text(encoding="utf-8"))
        project_base, mismatch = self.base_branch(pid)
        if not t.get("base") and mismatch:
            return {"error": mismatch}  # D161: refuse rather than diff against a possibly wrong base
        repo, base, branch = proj["repo"], t.get("base") or project_base, t["branch"]
        for ref in (base, branch):
            if not re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", ref) or ref.startswith("-") or ".." in ref:
                return {"error": "unsafe ref"}

        def git(*args: str) -> str:
            r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=30, creationflags=0x08000000)
            return r.stdout if r.returncode == 0 else ""
        def numstat(*rng: str) -> list[dict]:
            out = []
            for line in git("diff", "--numstat", "--no-color", *rng, "--").splitlines():
                parts = line.split("\t")
                if len(parts) == 3:
                    out.append({"path": parts[2], "additions": None if parts[0] == "-" else int(parts[0]),
                                "deletions": None if parts[1] == "-" else int(parts[1])})
            return out

        def log(rng: str) -> list[dict]:
            return [dict(zip(("sha", "subject"), l.split(" ", 1))) for l in
                    git("log", "--no-color", "--format=%h %s", rng, "--").splitlines() if " " in l]

        rng = f"{base}...{branch}"
        files, patch, commits, integrated = numstat(rng), git("diff", "--no-color", "--no-ext-diff", rng, "--"), \
            log(f"{base}..{branch}"), None
        if not files and not commits:
            # Already integrated: show what the merge that brought the branch in changed (D55), clearly labelled.
            merges = git("rev-list", "--merges", "--ancestry-path", "--reverse", f"{branch}..{base}").split()
            merge = next((m for m in merges if re.fullmatch(r"[0-9a-f]{40}", m)), None)
            if merge:
                files = numstat(f"{merge}^1", merge)
                patch = git("diff", "--no-color", "--no-ext-diff", f"{merge}^1", merge, "--")
                commits = log(f"{merge}^1..{merge}^2")
                integrated = {"merge": merge[:12], "subject": git("log", "-1", "--format=%s", merge).strip()}
        limit = 400_000
        return {"task": tid, "base": base, "branch": branch, "files": files, "commits": commits[:200],
                "patch": patch[:limit], "truncated": len(patch) > limit, "trust": "untrusted", "integrated": integrated}

    def task_spec(self, pid: str, tid: str) -> dict | None:
        t = self.task_record(pid, tid)
        if t is None:
            return None
        state = self._pdir(pid) / "state"
        spec = state / "prompts" / f"{tid}.md"
        try:
            text = spec.read_text(encoding="utf-8")[:200_000] if spec.resolve().parent == (state / "prompts").resolve() else None
        except OSError:
            text = None
        return {"task": tid, "text": text, "trust": "untrusted"} if text is not None else None

    def content(self, pid: str, seq: int) -> dict | None:
        db = self._db(pid)
        if db is None:
            return None
        try:
            r = db.execute("SELECT e.seq, e.kind, c.text FROM events e JOIN event_content c "
                           "ON c.event_id = e.event_id WHERE e.seq = ?", (seq,)).fetchone()
            return {"seq": r["seq"], "kind": r["kind"], "text": r["text"], "trust": "untrusted"} if r else None
        finally:
            db.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "dcc-api/1"
    backend: Backend
    token: str
    origins: tuple[str, ...]

    def log_message(self, fmt, *args):  # no request logging to stderr (URLs may carry ids)
        pass

    def _send(self, code: int, body: dict | list, headers: dict[str, str] | None = None) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        origin = self.headers.get("Origin")
        if origin and origin in self.origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(data)

    def _guard(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        if host not in ("127.0.0.1", "localhost"):
            self._send(421, {"error": "host not allowed"})
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in self.origins:
            self._send(403, {"error": "origin not allowed"})
            return False
        auth = self.headers.get("Authorization") or ""
        if not secrets.compare_digest(auth.encode("utf-8", "replace"), f"Bearer {self.token}".encode()):  # D72: bytes
            self._send(401, {"error": "unauthorized"})
            return False
        return True

    def do_OPTIONS(self):  # CORS preflight for the allowed origins only
        origin = self.headers.get("Origin")
        if origin not in self.origins:
            self._send(403, {"error": "origin not allowed"})
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE")
        self.send_header("Vary", "Origin")
        self.end_headers()

    def _attachment_upload(self, pid: str, raw: bytes, n: int):
        """D183: an owner image for the principal (desktop only; token-guarded like every route). JSON
        {"media_type": "image/png"|"image/jpeg", "data_b64": "..."}; at most 5 MB decoded; the bytes must start with
        the PNG or JPEG signature. Stored as <state>/attachments/<sha256[:32]>.<png|jpg>; returns {"id"}."""
        import base64
        import hashlib
        try:
            state = self.backend._pdir(pid) / "state"
        except KeyError:
            return self._send(404, {"error": "unknown project"})
        if not 0 < n <= ATTACH_MAX_BODY:
            return self._send(413, {"error": "image too large (at most 5 MB)"})
        try:
            body = json.loads(raw.decode("utf-8"))
            media = body.get("media_type")
            data = base64.b64decode(str(body.get("data_b64") or ""), validate=True)
        except (ValueError, UnicodeDecodeError, AttributeError):
            return self._send(400, {"error": "invalid image upload"})
        ext = {"image/png": "png", "image/jpeg": "jpg"}.get(media)
        sig_ok = (ext == "png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or (ext == "jpg" and data.startswith(b"\xff\xd8\xff"))
        if not ext or not sig_ok or len(data) > 5 * 1024 * 1024 or not data:
            return self._send(400, {"error": "only PNG or JPEG images up to 5 MB"})
        name = f"{hashlib.sha256(data).hexdigest()[:32]}.{ext}"
        d = state / "attachments"
        d.mkdir(parents=True, exist_ok=True)
        if not (d / name).exists():
            tmp = d / (name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, d / name)
        return self._send(200, {"id": name})

    def do_POST(self):
        # Always consume a bounded body before any response, so an early rejection (401/403/415) reaches the client
        # as that status instead of a reset connection (found by an intermittent test failure, D36).
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        parts = [p for p in urlparse(self.path).path.split("/") if p]
        attach = len(parts) == 4 and parts[:2] == ["v1", "projects"] and parts[3] == "attachments"  # D183
        cap = ATTACH_MAX_BODY if attach else 65536
        raw = self.rfile.read(n) if 0 < n <= cap else b""
        if n > cap:
            self.close_connection = True
        if not self._guard():
            return
        if attach:
            return self._attachment_upload(parts[2], raw, n)
        if parts == ["v1", "remote", "confirm"]:
            return self._remote_confirm(raw, n)
        if (len(parts) == 7 and parts[:2] == ["v1", "projects"] and parts[3] == "tasks"
                and parts[5] == "previews"):
            return self._preview_write(parts, "start")
        ckpt = len(parts) == 4 and parts[:2] == ["v1", "projects"] and parts[3] == "checkpoints"  # D107
        if not (len(parts) == 4 and parts[:2] == ["v1", "projects"] and parts[3] == "commands") and not ckpt:
            return self._send(405, {"error": "only POST /v1/projects/{id}/commands, /v1/projects/{id}/checkpoints, "
                                             "/v1/projects/{id}/tasks/{task}/previews/{name} and "
                                             "/v1/remote/confirm are writable"})
        # G10a: per-client-address limit, applied only after authentication so a missing/invalid token
        # is still a 401 (unchanged). Keyed by the client host (not host:port): on loopback every
        # client is 127.0.0.1, and keying by the ephemeral port would create a new bucket per connection.
        retry_after = self.server.rate_limit_command(self.client_address[0])
        if retry_after is not None:
            return self._send(429, {"error": "too many commands"}, headers={"Retry-After": str(retry_after)})
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            return self._send(415, {"error": "Content-Type must be application/json"})
        if not 0 < n <= 65536:
            return self._send(413, {"error": "body must be 1..65536 bytes"})
        try:
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"error": "invalid JSON"})
        if ckpt:  # D107: the same owner-command path (rate limit, validation, inbox, audit), then a short wait
            import secrets
            body = {"command_id": f"ckpt-{secrets.token_hex(8)}", "kind": "checkpoint_create",
                    "args": {k: body[k] for k in ("task", "label") if k in body}}
        with self.server.lock:
            self.server.served["v1/projects/{id}/commands POST"] = self.server.served.get("v1/projects/{id}/commands POST", 0) + 1
        try:
            code, out = self.backend.submit(parts[2], body)
            if ckpt and code == 202:
                return self._checkpoint_result(parts[2], body["command_id"])
        except KeyError:
            return self._send(404, {"error": "unknown project"})
        except LookupError as exc:  # e.g. the project has no event store yet
            return self._send(409, _conflict_body(ERROR_NO_EVENT_STORE, exc))
        except Exception as exc:  # noqa: BLE001 - e.g. schema too old
            return self._send(409, _conflict_body(ERROR_COMMAND_NOT_ACCEPTED, exc))
        return self._send(code, out)

    def _remote_confirm(self, raw: bytes, n: int) -> None:
        """G6h: the owner confirms a pending mobile device from the desktop, after comparing the device-bound code
        the phone shows (G6f). Token-authenticated like every API call (the token is unreadable to Low agents, D75;
        a Medium process remains able to read it, N1). Only confirmation: enabling, pairing and revocation stay in
        the CLI."""
        retry_after = self.server.rate_limit_command(self.client_address[0])
        if retry_after is not None:
            return self._send(429, {"error": "too many commands"}, headers={"Retry-After": str(retry_after)})
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            return self._send(415, {"error": "Content-Type must be application/json"})
        if not 0 < n <= 4096:
            return self._send(413, {"error": "body must be 1..4096 bytes"})
        try:
            body = json.loads(raw.decode("utf-8"))
            device, code = str(body.get("device_id", "")), str(body.get("confirmation_code", ""))
        except (ValueError, UnicodeDecodeError, AttributeError):
            return self._send(400, {"error": "invalid JSON"})
        if not re.fullmatch(r"dev-[0-9a-f]{10}", device) or not re.fullmatch(r"[0-9]{6}", code):
            return self._send(400, {"error": "device_id and a 6-digit confirmation_code are required"})
        import gateway
        try:
            out = gateway.RemoteState(self.backend.root).confirm_device(device, code)
        except ValueError:
            return self._send(409, {"error": "no pending device with that id and code"})
        return self._send(200, {**out, "confirmed_by": "desktop"})

    def _preview_write(self, parts: list[str], action: str) -> None:
        """R1E: start/stop one task preview. Same token and per-client rate limit as the other writes.

        The manager lives on the server and only exists when `ApiServer.preview_launcher` is bound (D81). An
        unbound launcher answers 503 and never reaches a process; nothing here starts anything itself.
        """
        pid, tid, name = parts[2], parts[4], parts[6]
        if (not ID_RE.match(pid) or not TASK_PATH_RE.fullmatch(tid)
                or not PREVIEW_NAME_RE.fullmatch(name)):
            return self._send(400, {"error": "bad project, task or preview name"})
        retry_after = self.server.rate_limit_command(self.client_address[0])
        if retry_after is not None:
            return self._send(429, {"error": "too many commands"}, headers={"Retry-After": str(retry_after)})
        try:
            task = self.backend.task_record(pid, tid)
        except KeyError:
            return self._send(404, {"error": "unknown project"})
        if task is None:
            return self._send(404, {"error": "unknown task"})
        manager = self.server.preview_manager()
        terminal = task.get("state") in TERMINAL_TASK_STATES
        if manager is not None and terminal:
            manager.teardown_task(tid)          # stop anything still live before refusing
        if terminal:
            return self._send(409, {"error": "task is not live for previews"})
        if manager is None:
            return self._send(503, {"error": ERROR_PREVIEW_LAUNCHER})
        if action == "stop":
            try:
                record = manager.stop(tid, name)
            except KeyError:
                return self._send(404, {"error": "no live preview with that name"})
            return self._send(200, record)
        specs, cfg_error = self.backend.preview_config(pid)
        if cfg_error:
            return self._send(409, {"error": "invalid previews configuration"})
        if name not in specs:
            return self._send(404, {"error": "unknown preview"})
        cwd = _resolve_worktree(self.backend._pdir(pid), task.get("worktree"))
        if cwd is None:
            return self._send(409, {"error": "task worktree is not under the project's worktrees directory"})
        try:
            record = manager.start(tid, name, specs[name], cwd)
        except ValueError:
            return self._send(409, {"error": "preview is already live"})
        except RuntimeError:
            return self._send(503, {"error": "no free loopback port for a preview"})
        code = 200 if record["state"] == "ready" else 504 if record["state"] == "timeout" else 502
        return self._send(code, record)

    def do_PUT(self):
        self._send(405, {"error": "method not allowed"})

    do_PATCH = do_PUT

    def do_DELETE(self):
        parts = [p for p in urlparse(self.path).path.split("/") if p]
        if (len(parts) == 7 and parts[:2] == ["v1", "projects"] and parts[3] == "tasks"
                and parts[5] == "previews"):
            if not self._guard():
                return
            return self._preview_write(parts, "stop")
        return self._send(405, {"error": "method not allowed"})

    def _checkpoint_result(self, pid: str, cid: str):
        """D107: wait up to 15 s for the supervisor to execute checkpoint_create; the checkpoint id, the refusal code,
        or 202 with the command id when it is still queued (no supervisor running)."""
        import time as _t
        end = _t.time() + 15
        while _t.time() < end:
            rec = self.backend.commands(pid, cid, 1)
            if rec and rec.get("state") in ("succeeded", "rejected", "failed"):
                res = rec.get("result") or {}
                if rec["state"] == "succeeded":
                    return self._send(200, {"checkpoint_id": res.get("checkpoint_id"), "command_id": cid})
                return self._send(409, {"error": res.get("error") or rec["state"], "code": res.get("code"),
                                        "command_id": cid})
            _t.sleep(0.3)
        return self._send(202, {"command_id": cid, "state": "queued"})

    def do_GET(self):
        if not self._guard():
            return
        url = urlparse(self.path)
        parts0 = [p for p in url.path.split("/") if p]
        route = "/".join(parts0[:2] + (["{id}"] + parts0[3:4] if len(parts0) > 2 else []))
        with self.server.lock:
            self.server.served[route] = self.server.served.get(route, 0) + 1
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        parts = [p for p in url.path.split("/") if p]
        try:
            if parts == ["v1", "health"]:
                with self.server.lock:
                    served = dict(self.server.served)
                import host
                ident = host.identity(self.backend.root, create=False)
                return self._send(200, {"ok": True, "api_version": API_VERSION, "time_utc": _utc(),
                                        "requests_served": served,
                                        "runtime": self.backend.api_runtime(),
                                        "host": {"host_id": ident.get("host_id"), "name": ident.get("name")}})
            if parts == ["v1", "services"]:  # D99/R13D: keeper health and the service interpreter; read-only
                return self._send(200, self.backend.services())
            if parts == ["v1", "providers"]:  # D113: provider usage policies (read-only)
                return self._send(200, self.backend.providers())
            if parts == ["v1", "autonomy"]:  # D139: the "Pause all autonomy" switch (read-only; set by the owner)
                f = self.backend.root / "autonomy-paused.json"
                try:
                    st = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
                except (OSError, ValueError):
                    st = {"paused": True, "reason": "unreadable switch file (fail closed)"}
                return self._send(200, {"paused": bool(st), "since": (st or {}).get("since"),
                                        "reason": (st or {}).get("reason")})
            if parts == ["v1", "alerts"]:  # D152/D154: owner alerts (read-only; they clear themselves)
                import alerts
                return self._send(200, {"alerts": alerts.active(self.backend.root)})
            if parts == ["v1", "update"]:  # CP4: Update NEXUS progress and versions (read-only; started by the owner)
                import nexusupdate
                return self._send(200, nexusupdate.info(self.backend.root))
            if parts == ["v1", "owner-actions"]:  # D171 audit trail of the owner's own actions (read-only)
                recs = []
                try:
                    lines = (self.backend.root / "owner-actions.jsonl").read_text(encoding="utf-8").splitlines()
                except OSError:
                    lines = []
                for line in reversed(lines[-200:]):
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict):
                        recs.append({k: r.get(k) for k in ("time_utc", "action", "project", "ok", "message")})
                return self._send(200, {"actions": recs})
            if parts == ["v1", "claude-accounts"]:  # G5: account folders, sign-in state, the active account's windows
                return self._send(200, self.backend.claude_accounts())
            if parts == ["v1", "toolchain"]:  # G4: what a repository needs and what Low workers have (read-only)
                out = self.backend.toolchain(q.get("path"))
                return self._send(200, out) if out is not None else self._send(400, {"error": "not a local folder"})
            if parts == ["v1", "providers", "deepseek", "balance"]:  # G7: the key never reaches the app
                return self._send(200, self.backend.deepseek_balance())
            if parts == ["v1", "provider-holds"]:  # D148: providers out of credit (read-only; resumed by the owner)
                import credit
                return self._send(200, {"holds": [h for h in credit.holds(self.backend.root) if h]})
            if parts == ["v1", "gates"]:  # D144: gates waiting for the host heavy lane or a quiet CPU (read-only)
                import orch
                waiting = []
                for f in sorted((self.backend.root / "gates" / "waiting").glob("*.json")):
                    try:
                        w = json.loads(f.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    st = w.get("pid_start")
                    if w.get("pid") and not orch.alive(int(w["pid"]), None if st in (None, "None") else int(st)):
                        continue  # its gate process is gone
                    waiting.append({k: w.get(k) for k in ("who", "kind", "reason", "head", "since", "waited_min",
                                                          "max_wait_min", "can_run_anyway")})
                return self._send(200, {"waiting": waiting})
            if parts == ["v1", "projects"]:
                return self._send(200, {"projects": self.backend.projects()})
            if parts == ["v1", "host"]:
                return self._send(200, self.backend.host())
            if parts == ["v1", "remote", "pending"]:  # G6h: pending devices with their device-bound codes (G6f)
                import gateway
                return self._send(200, {"pending": gateway.RemoteState(self.backend.root).pending_devices()})
            if len(parts) >= 4 and parts[:2] == ["v1", "projects"]:
                pid, rest = parts[2], parts[3:]
                if len(rest) == 3 and rest[0] == "tasks" and rest[2] == "previews":
                    return self._previews_get(pid, rest[1])
                if len(rest) == 3 and rest[0] == "tasks" and rest[2] in ("tree", "file"):
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", rest[1]):
                        return self._send(400, {"error": "bad task id"})
                    fn = self.backend.task_tree if rest[2] == "tree" else self.backend.task_file
                    out = fn(pid, rest[1], q.get("path"), q.get("ref", "branch"))
                    if out and out.get("error"):
                        return self._send(400, out)
                    return self._send(200, out) if out else self._send(404, {"error": "no such task, ref or path"})
                if len(rest) == 3 and rest[0] == "tasks" and rest[2] in ("diff", "spec"):
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", rest[1]):
                        return self._send(400, {"error": "bad task id"})
                    out = (self.backend.task_diff if rest[2] == "diff" else self.backend.task_spec)(pid, rest[1])
                    return self._send(200, out) if out else self._send(404, {"error": "no such task or no data"})
                if rest == ["checkpoints"]:  # D107: anchor checkpoints of the project (metadata only)
                    out = self.backend.checkpoints(pid, q.get("task"))
                    return self._send(200, out) if out is not None else self._send(404, {"error": "no such project"})
                if rest == ["activations"]:  # D106: allowance, consumption, reset, history (read-only)
                    out = self.backend.activations(pid)
                    return self._send(200, out) if out is not None else self._send(404, {"error": "no such project"})
                if rest == ["settings"]:  # D117: owner-adjustable runtime settings and effective values
                    out = self.backend.settings(pid)
                    return self._send(200, out) if out is not None else self._send(404, {"error": "no such project"})
                if rest == ["usage-report"]:  # CP12: usage and cost per task/role/model, labelled (read-only numbers)
                    import usage_report
                    try:
                        db = self.backend._pdir(pid) / "state" / "dcc.sqlite3"
                    except KeyError:
                        return self._send(404, {"error": "no such project"})
                    tasks = [t for t in (q.get("tasks") or "").split(",") if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", t)]
                    return self._send(200, usage_report.summarize(db, since_utc=q.get("since"), until_utc=q.get("until"),
                                                                 task_ids=tasks or None))
                if rest in (["merge-status"], ["integration-diff"], ["git-state"], ["liveness"], ["status"]):  # read-only
                    try:
                        fn = {"merge-status": self.backend.merge_status, "integration-diff": self.backend.integration_diff,
                              "git-state": self.backend.git_state, "liveness": self.backend.liveness,
                              "status": self.backend.honest_status}[rest[0]]
                        out = fn(pid)
                    except KeyError:
                        return self._send(404, {"error": "no such project"})
                    return self._send(200, out) if out is not None else self._send(404, {"error": "no data"})
                if rest == ["autopilot", "preflight"]:  # D185: read-only checklist before an Autopilot run
                    try:
                        return self._send(200, self.backend.autopilot_preflight(pid, q.get("run_until"), q.get("hours")))
                    except KeyError:
                        return self._send(404, {"error": "no such project"})
                if rest == ["owner-decisions"]:  # contract OwnerQuestions: the principal's parked questions (read-only)
                    import owner_questions
                    try:
                        f = self.backend._pdir(pid) / "state" / "owner-decisions.md"
                    except KeyError:
                        return self._send(404, {"error": "no such project"})
                    try:
                        text = f.read_text(encoding="utf-8")
                    except OSError:
                        text = ""
                    return self._send(200, owner_questions.parse(text))
                if rest == ["morning-report"]:  # G8 (contract MorningReport): read-only; default window the last 12 h
                    import morning_report
                    try:
                        state = self.backend._pdir(pid) / "state"
                    except KeyError:
                        return self._send(404, {"error": "no such project"})
                    since = q.get("since") or datetime.fromtimestamp(time.time() - 12 * 3600, timezone.utc) \
                        .strftime("%Y-%m-%dT%H:%M:%SZ")
                    import orch
                    report = morning_report.build(state, since, autopilot=orch.autopilot_view(state))  # D198: the run
                    report["problems"] = self.backend.problem_reports(pid, since)  # D198: the owner's own reports
                    return self._send(200, report)
                if rest == ["snapshot"]:
                    return self._send(200, self.backend.snapshot(pid))
                if rest == ["execution"]:
                    return self._send(200, self.backend.execution(pid))
                if rest == ["goals"]:
                    return self._send(200, self.backend.goals(pid))
                if rest == ["goals", "tree"]:
                    return self._send(200, self.backend.goal_tree(pid))
                if rest == ["visual"]:
                    return self._send(200, self.backend.visual(pid))
                if len(rest) == 3 and rest[0] == "visual" and rest[2] == "image":
                    img = self.backend.visual_image(pid, rest[1], q.get("file"))
                    return self._send(200, img) if img else self._send(404, {"error": "no such capture image"})
                if rest == ["events"]:
                    after, limit = int(q.get("after", 0)), max(1, min(int(q.get("limit", 500)), 2000))
                    evs = self.backend.events(pid, after, limit, q.get("task"), q.get("run"))
                    return self._send(200, {"events": evs, "next_after": evs[-1]["seq"] if evs else after})
                if len(rest) == 3 and rest[0] == "events" and rest[2] == "content":
                    c = self.backend.content(pid, int(rest[1]))
                    return self._send(200, c) if c else self._send(404, {"error": "no content"})
                if rest == ["stream"]:
                    return self._stream(pid, int(q.get("after", 0)))
                if rest == ["commands"]:
                    return self._send(200, {"commands": self.backend.commands(pid, None, max(1, min(int(q.get("limit", 100)), 500)))})
                if len(rest) == 2 and rest[0] == "commands":
                    c = self.backend.commands(pid, rest[1], 1)
                    return self._send(200, c) if c else self._send(404, {"error": "unknown command"})
                if rest == ["conversation"]:
                    return self._send(200, self.backend.conversation(
                        pid, int(q.get("after", 0)), max(1, min(int(q.get("limit", 500)), 2000)),
                        int(q["before"]) if "before" in q else None))  # DECIDE9 §4: latest page first
            return self._send(404, {"error": "not found"})
        except KeyError:
            return self._send(404, {"error": "unknown project"})
        except ValueError:
            return self._send(400, {"error": "bad parameter"})

    def _previews_get(self, pid: str, tid: str) -> None:
        """R1E: configured names, this task's status records, and whether a launcher is bound (D81)."""
        if not ID_RE.match(pid) or not TASK_PATH_RE.fullmatch(tid):
            return self._send(400, {"error": "bad project or task id"})
        task = self.backend.task_record(pid, tid)
        if task is None:
            return self._send(404, {"error": "unknown task"})
        specs, cfg_error = self.backend.preview_config(pid)
        manager = self.server.preview_manager()
        if manager is not None and task.get("state") in TERMINAL_TASK_STATES:
            manager.teardown_task(tid)          # terminal tasks keep no live previews
        records: list[dict] = []
        if manager is not None:
            manager.reap()
            records = manager.status(tid)
        body: dict = {"configured": list(specs), "previews": records,
                      "launcher": "bound" if manager is not None else "unbound"}
        if cfg_error:
            body["error"] = cfg_error
        return self._send(200, body)

    def _client_gone(self) -> bool:
        """True once the peer has closed the connection. Without this an idle stream would only notice
        by writing (a heartbeat may be up to HEARTBEAT_S away), holding its slot after a disconnect."""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
        except (OSError, ValueError):
            return True
        if not readable:
            return False
        try:
            return self.connection.recv(1, socket.MSG_PEEK) == b""
        except (BlockingIOError, InterruptedError):
            return False
        except (OSError, ValueError):
            return True

    def _stream(self, pid: str, after: int) -> None:
        self.backend._pdir(pid)  # 404 for unknown projects before switching to a stream
        # G10a: take the slot under the lock before the 200/headers; refuse with 429 beyond the cap.
        with self.server.lock:
            if self.server.active_streams >= self.server.max_streams:
                acquired = False
            else:
                self.server.active_streams += 1
                acquired = True
        if not acquired:
            return self._send(429, {"error": "too many open streams"},
                              headers={"Retry-After": str(STREAM_RETRY_AFTER_S)})
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            origin = self.headers.get("Origin")
            if origin and origin in self.origins:
                self.send_header("Access-Control-Allow-Origin", origin)
            self.end_headers()
            last_beat = time.time()
            while not self.server.stopping.is_set():
                if self._client_gone():
                    return
                evs = self.backend.events(pid, after, 200)
                for e in evs:
                    self.wfile.write(f"id: {e['seq']}\nevent: dcc\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
                                     .encode("utf-8"))
                    after = e["seq"]
                if evs:
                    self.wfile.flush()
                    continue
                if time.time() - last_beat >= HEARTBEAT_S:
                    self.wfile.write(f": heartbeat {after}\n\n".encode())
                    self.wfile.flush()
                    last_beat = time.time()
                time.sleep(POLL_S)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        finally:
            with self.server.lock:
                self.server.active_streams -= 1


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, data_root: Path, port: int = 0, token: str | None = None,
                 origins: tuple[str, ...] = DEFAULT_ORIGINS, max_streams: int = MAX_STREAMS,
                 max_commands_per_min: int = MAX_COMMANDS_PER_MIN, command_window_s: float = COMMAND_WINDOW_S,
                 clock=time.monotonic):
        handler = type("BoundHandler", (Handler,), {"backend": Backend(data_root),
                                                    "token": token or secrets.token_urlsafe(32),
                                                    "origins": tuple(origins)})
        super().__init__(("127.0.0.1", port), handler)
        self.stopping = threading.Event()
        self.token = handler.token
        self.lock = threading.Lock()
        self.served: dict[str, int] = {}  # authenticated requests per route (evidence that a client consumed it)
        # G10a limits; configurable for tests. All state is bounded in memory.
        self.max_streams = max_streams
        self.active_streams = 0
        self.max_commands_per_min = max_commands_per_min
        self.command_window_s = command_window_s
        self.clock = clock
        self.command_windows: dict[str, list] = {}  # client host -> [window_start, count]
        # R1E (D81): previews run only through an injected launcher. `serve()` leaves it None, so a production
        # server reports "unbound" until the NEXUS principal binds the Low-integrity launcher. Tests inject one.
        self.preview_launcher = None
        self.preview_port_range = None          # tests may narrow the loopback range; None = previews default
        self._preview_manager = None
        self._preview_init_lock = threading.Lock()

    def preview_manager(self):
        """The per-process PreviewManager, created once a launcher is bound; None while unbound (no execution)."""
        import previews
        if self.preview_launcher is None:
            return None
        with self._preview_init_lock:
            if self._preview_manager is None:
                port_range = self.preview_port_range or previews.DEFAULT_PORT_RANGE
                self._preview_manager = previews.PreviewManager(
                    self.preview_launcher, port_range=tuple(port_range))
            return self._preview_manager

    def rate_limit_command(self, client: str) -> int | None:
        """G10a: one fixed window of `command_window_s` per client host. Returns the Retry-After
        seconds when over `max_commands_per_min`, otherwise None and the request is counted. The
        bucket map is capped at MAX_RATE_KEYS (the oldest window is evicted) so memory stays bounded."""
        now = self.clock()
        with self.lock:
            if client not in self.command_windows and len(self.command_windows) >= MAX_RATE_KEYS:
                oldest = min(self.command_windows, key=lambda k: self.command_windows[k][0])
                del self.command_windows[oldest]
            window = self.command_windows.get(client)
            if window is None or now - window[0] >= self.command_window_s:
                self.command_windows[client] = [now, 1]
                return None
            if window[1] >= self.max_commands_per_min:
                return max(1, int(math.ceil(self.command_window_s - (now - window[0]))))
            window[1] += 1
            return None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


def serve(data_root: Path, port: int = 0, origins: tuple[str, ...] = DEFAULT_ORIGINS,
          max_seconds: float | None = None) -> None:
    """Run the API until `<data root>/api/STOP` exists (or max_seconds). One instance per data root."""
    api_dir = Path(data_root) / "api"
    api_dir.mkdir(parents=True, exist_ok=True)
    pidf = api_dir / "api.pid"
    import orch
    try:
        fd = os.open(pidf, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            p, s = pidf.read_text().split()
            if orch.alive(int(p), None if s == "None" else int(s)):
                raise SystemExit(f"API already running (pid {p})")
        except ValueError:
            pass
        pidf.unlink(missing_ok=True)
        fd = os.open(pidf, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "w") as f:
        f.write(f"{os.getpid()} {orch.proc_start(os.getpid())}")
    (api_dir / "STOP").unlink(missing_ok=True)
    srv = ApiServer(data_root, port, origins=origins)
    if sys.platform == "win32":  # D89: previews of task code run only at Low integrity from a committed clone
        import lowpreview
        srv.preview_launcher = lowpreview.make_launcher(Path(data_root))
    ep = api_dir / "endpoint.json"
    ep.write_text(json.dumps({"url": srv.url, "token": srv.token, "pid": os.getpid(), "api_version": API_VERSION,
                              "started_utc": _utc()}), encoding="utf-8")
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    t.start()
    end = time.time() + max_seconds if max_seconds else None
    try:
        while not (api_dir / "STOP").exists() and (end is None or time.time() < end):
            time.sleep(0.3)
    finally:
        srv.stopping.set()
        srv.shutdown()
        srv.server_close()
        ep.unlink(missing_ok=True)
        pidf.unlink(missing_ok=True)
