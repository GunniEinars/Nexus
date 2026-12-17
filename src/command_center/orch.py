"""Local orchestration supervisor: coding-agent workers (Kilo CLI) and a principal architect (Claude Code).

Development tooling only. Platform: Windows (process liveness via kernel32, detached process flags).
State lives in the configured state directory (local, never sent anywhere).

Single writer of tasks.json: this module, under a file lock (state.lock). The architect changes task
state only through the CLI (`orch.py set ...`), workers never touch it; a worker signals completion by
writing <state>/done/<task>.json.

Configuration: see adcc_settings.py (ADCC_CONFIG or ./command_center.json) and docs/ARCHITECTURE.md.

Commands (see README.md):
  status                       one-screen summary
  add <task.json>              register a task (architect)
  new --id ID --branch B ...   render a worker prompt from the preamble and register a task
  set <id> <state> [--note T]  architect state change (READY, ACCEPTED, NEEDS_FIX, ...)
  supervise [--max-ticks N]    daemon loop (dispatch, monitor, events, architect activation)
  wait-event [--timeout S]     block until an unacknowledged event exists; print it
  ack <event_id...>            acknowledge events
  lease acquire|release|show|heartbeat   architect authority lease
  heavy acquire|release|show [--lane native]   shared heavy-job / native lane locks
  pause | resume | stop        PAUSE file (no new dispatch) / STOP file (daemon exits; workers keep running)
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adcc_settings as _settings  # noqa: E402

# ---------------------------------------------------------------- configuration-derived paths
# Rebuilt by configure(); module-level names are kept so the structure matches the original harness.
S: _settings.Settings | None = None
ROOT = STATE = TASKS = EVENTS = DONE = RUNS = LOGS = PROMPTS = LEASE = HEAVY = NATIVE_LOCK = CONFIG = None
PY = sys.executable
GUARD_LOADED: Path | None = None


def configure(path: str | os.PathLike | None = None) -> _settings.Settings:
    """Load the installation settings and rebuild every derived path."""
    global S, ROOT, STATE, TASKS, EVENTS, DONE, RUNS, LOGS, PROMPTS, LEASE, HEAVY, NATIVE_LOCK, CONFIG, PY
    global GUARD_LOADED
    S = _settings.load(path)
    old = globals().get("_STORE")
    if old and old.get("obj") is not None:  # never keep a database of a previous configuration
        old["obj"].close()
        old["obj"] = None
    ROOT = S.root
    STATE = S.state
    TASKS = STATE / "tasks.json"
    EVENTS = STATE / "events"
    DONE = STATE / "done"
    RUNS = STATE / "runs"
    LOGS = STATE / "logs"
    PROMPTS = STATE / "prompts"
    LEASE = STATE / "architect.lease"
    HEAVY = S.heavy_lock
    NATIVE_LOCK = S.native_lock  # lane for native builds + native app sessions
    CONFIG = STATE / "config.json"
    PY = sys.executable  # D101: NEXUS runners run on the supervisor's own (service) interpreter, never S.python
    GUARD_LOADED = S.guard_loaded_marker
    if "janitor" in sys.modules:  # keep the janitor's ownership rule in step with a re-configuration
        sys.modules["janitor"].configure_ownership(S.root, S.build_dir_patterns)
    return S


def _need() -> None:
    if S is None:
        configure()


def lane_file(lane: str) -> Path:
    _need()
    return NATIVE_LOCK if lane == "native" else HEAVY


# Task states. Supervisor owns READY->RUNNING->WORKER_DONE|WORKER_STOPPED|WORKER_FAILED.
# Architect owns REVIEWING, NEEDS_FIX (re-dispatchable via CONTINUE), ACCEPTED, MERGED, PARKED.
DISPATCHABLE = {"READY", "CONTINUE"}
DEP_SATISFIED = {"MERGED"}
# Dispatched tasks whose branch is not yet merged or parked: their write scope is held (D25).
SCOPE_HOLDING = {"RUNNING", "CONTINUE", "RETRY_WAIT", "WORKER_DONE", "WORKER_STOPPED", "WORKER_FAILED",
                 "REVIEWING", "NEEDS_FIX", "ACCEPTED", "DISPATCH_FAILED"}  # only merged work unblocks dependants (new worktrees branch from the base branch)
# Events that wake the architect (others are informational only).
TRIGGER_KINDS = {"worker_done", "worker_stopped", "worker_failed", "dispatch_failed", "supervisor_error",
                 "worker_overrun", "owner_instruction", "auth_route_mismatch", "task_cancelled",
                 "goal_continue", "gate_finished",
                 "principal_limit_resumed", "autopilot_ended", "worker_stalled"}  # D53 G3; D115; D159; D188  # orphan_detected is informational


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def ensure_dirs() -> None:
    _need()
    for d in (STATE, EVENTS, DONE, RUNS, LOGS, PROMPTS, HEAVY.parent, NATIVE_LOCK.parent):
        d.mkdir(parents=True, exist_ok=True)


# D72 (review G1): settings that grant execution, spending or remote reach are owner authority. They come only from
# the installation config (outside <state>, which agents can write), never from <state>/config.json.
OWNER_AUTHORITY_KEYS = frozenset({"goal_verifications", "allowed_worker_providers", "architect_advisor", "auth_route",
                                  "local_allow_load", "local_endpoints", "architect_extra_args", "architect_permission_mode",
                                  "worker_env_allow", "global_max_workers", "security_profile", "agents_root", "msys_dlls", "agent_git_root", "agent_python",
                                  "low_toolchain",  # D138: what Low workers may execute is the owner's to list
                                  "agy_command", "agy_mode", "agy_task_allowlist", "agy_min_remaining_pct",
                                  "agy_mode0_allowed",
                                  "codex_command", "codex_task_allowlist", "codex_sandbox"})


def config() -> dict:
    """Runtime knobs: defaults <- install 'runtime' block <- <state>/config.json (re-read every tick). The state file
    cannot set owner-authority keys (D72)."""
    _need()
    cfg = dict(S.runtime_defaults)
    if CONFIG.exists():
        over = json.loads(read_text_retry(CONFIG))
        cfg.update({k: v for k, v in over.items() if k not in OWNER_AUTHORITY_KEYS})
    return cfg


def read_text_retry(path: Path, seconds: float = 5.0) -> str:
    """Read a file another process replaces atomically. On Windows the open fails with a sharing violation while
    the replace is in progress; retry briefly (D24; `test_goals` failed once on config.json, 11 Dec gate)."""
    end = time.time() + seconds
    while True:
        try:
            return Path(path).read_text(encoding="utf-8")
        except PermissionError:
            if time.time() >= end:
                raise
            time.sleep(0.05)


# ---------------------------------------------------------------- process liveness (PID + creation time)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def proc_start(pid: int) -> int | None:
    """Creation time (FILETIME as int) of a live process, or None if it is gone."""
    if not pid:
        return None
    h = _k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return None
    try:
        code = wintypes.DWORD()
        if not _k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:
            return None
        c, e, k, u = (wintypes.FILETIME() for _ in range(4))
        if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return None
        return (c.dwHighDateTime << 32) | c.dwLowDateTime
    finally:
        _k32.CloseHandle(h)


def alive(pid: int, start: int | None) -> bool:
    s = proc_start(pid)
    return s is not None and (start is None or s == start)


def session_ancestor(pid: int) -> int:
    """Nearest ancestor that is a worker / architect CLI session (else the given pid)."""
    _need()

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)
    procs = {}
    e = PE(); e.dwSize = ctypes.sizeof(PE)
    ok = _k32.Process32First(snap, ctypes.byref(e))
    while ok:
        procs[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile.decode(errors="replace").lower())
        ok = _k32.Process32Next(snap, ctypes.byref(e))
    _k32.CloseHandle(snap)
    cur, seen = pid, set()
    while cur in procs and cur not in seen:
        seen.add(cur)
        parent, name = procs[cur]
        if name in S.session_process_names and proc_start(cur):
            return cur
        cur = parent
    return pid


# ---------------------------------------------------------------- state lock + tasks
def unlink_retry(path: Path, seconds: float = 5.0) -> None:
    """Delete a lock/pid file. On Windows a contender that is reading the file at that instant makes the
    delete fail with a sharing violation (WinError 32); retry briefly instead of failing (DECISIONS D24)."""
    end = time.time() + seconds
    while True:
        try:
            Path(path).unlink(missing_ok=True)
            return
        except PermissionError:
            if time.time() >= end:
                raise
            time.sleep(0.05)


_EXCL_SEQ: dict = {}


def create_exclusive(path: Path, text: str) -> bool:
    """Create `path` holding `text`, exclusively and atomically: the text is written to a private file which is then
    hard-linked to `path` (`os.link` fails if the name exists). The file is never visible empty or partial, whatever
    instant this process is killed at (A08 root cause, D91: a kill between an O_EXCL create and its write left an
    empty state.lock that no one could ever take again). Returns False if `path` already exists."""
    import itertools
    import threading
    path = Path(path)
    n = next(_EXCL_SEQ.setdefault("c", itertools.count()))  # unique per call: threads share pid and clock ticks
    tmp = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}-{n}.tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.link(tmp, path)
        return True
    except FileExistsError:
        return False
    finally:
        unlink_retry(tmp)


def _remnant(path: Path, grace: float = 2.0) -> bool:
    """An empty or unparseable lock/record older than `grace` seconds: written by an older runtime that was killed
    between create and write. Records created by `create_exclusive` are never in that state."""
    try:
        return time.time() - path.stat().st_mtime > grace
    except FileNotFoundError:
        return True


def write_json_atomic(path: Path, data: dict) -> None:
    """Readers (dcc, the API) poll some files while the supervisor rewrites them; never expose a truncated
    file (torn read found by stress testing, DECISIONS D24)."""
    tmp = Path(path).with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    for i in range(100):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 99:
                raise
            time.sleep(0.05)


class StateLock:
    @property
    def path(self) -> Path:
        _need()
        return STATE / "state.lock"

    def __enter__(self):
        path = self.path
        deadline = time.time() + S.state_lock_timeout_seconds
        while True:
            if create_exclusive(path, f"{os.getpid()} {proc_start(os.getpid())}"):
                _LOCK["held"] = True
                return self
            try:
                pid, start = path.read_text().split()
                if not alive(int(pid), int(start)):
                    unlink_retry(path)
                    continue
            except ValueError:  # empty/garbled: a remnant of a kill mid-write (older runtime), never a holder
                if _remnant(path):
                    unlink_retry(path)
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                raise SystemExit(f"state.lock held for >{S.state_lock_timeout_seconds:g} s")
            time.sleep(0.2)

    def __exit__(self, *a):
        _LOCK["held"] = False
        unlink_retry(self.path)


_LOCK = {"held": False}


def sqlite_authority() -> bool:
    """True when the SQLite registry is the scheduling authority (D35). Migrates once, under state.lock."""
    _need()
    if not (S.event_store and S.scheduler_authority == "sqlite"):
        return False
    st = event_store()
    if st.authority() == "sqlite":
        return True
    if not _LOCK["held"]:
        return False  # not migrated yet and we may not migrate without the lock: keep reading tasks.json
    legacy = _read_tasks_json()
    st.import_registry(legacy, source=f"tasks.json ({len(legacy)} tasks)")
    emit("registry_migrated", "SUPERVISOR", tasks=len(legacy), authority="sqlite")
    return True


def load_tasks() -> dict:
    _need()
    if sqlite_authority():
        return event_store().registry()
    return _read_tasks_json()


def _read_tasks_json() -> dict:
    for i in range(50):  # a concurrent os.replace can briefly deny access on Windows (DECISIONS D9)
        try:
            return json.loads(TASKS.read_text(encoding="utf-8")) if TASKS.exists() else {}
        except PermissionError:
            if i == 49:
                raise
            time.sleep(0.05)
    return {}


def save_tasks(tasks: dict) -> None:
    if sqlite_authority():  # D35: records and their events in one transaction; tasks.json is an export
        st = event_store()
        st.commit_registry(tasks, registry_events(st.registry(), tasks))
        _write_tasks(tasks)
        return
    try:  # pre-image for transition events; callers hold state.lock (D22)
        old = json.loads(TASKS.read_text(encoding="utf-8")) if TASKS.exists() else {}
    except (OSError, ValueError):
        old = {}
    _write_tasks(tasks)
    if S.event_store:
        record(lambda: registry_events(old, tasks))


def _write_tasks(tasks: dict) -> None:
    tmp = TASKS.with_suffix(".tmp")
    tmp.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")
    # Windows refuses to replace a file another process has open (a detached runner reading tasks.json
    # without the lock). Retry briefly instead of failing the tick (found during extraction; DECISIONS D9).
    for i in range(50):
        try:
            os.replace(tmp, TASKS)
            return
        except PermissionError:
            if i == 49:
                raise
            time.sleep(0.05)


def history(task: dict, text: str) -> None:
    task.setdefault("history", []).append(f"{now()} {text}")


# ---------------------------------------------------------------- event store (Phase A, DECISIONS D20, D22)
ACTOR = {"by": "supervisor"}  # who is mutating the registry in this process (set by main())
_STORE = {"obj": None, "busy": False, "failures": 0}
PSEUDO_TASKS = {"SUPERVISOR", "ARCHITECT", "OWNER", "NATIVE", "JANITOR", "GOALS"}


def project_id() -> str:
    _need()
    return S.project_id or os.environ.get("DCC_PROJECT_ID") or STATE.parent.name


def event_store():
    """The project's SQLite store, or None when disabled (`event_store` setting)."""
    _need()
    if not S.event_store:
        return None
    if _STORE["obj"] is None:
        import store
        _STORE["obj"] = store.Store(STATE / "dcc.sqlite3", project_id())
    return _STORE["obj"]


def _store_failure(exc: BaseException) -> None:
    _STORE["failures"] += 1
    try:
        with open(STATE / "store-errors.log", "a", encoding="utf-8") as f:
            f.write(f"{now()} {type(exc).__name__}: {str(exc)[:300]}\n")
    except OSError:
        pass


def record(build) -> None:
    """Build events (a callable returning a list) and append them. Never raises: Phase A scheduling continues
    from tasks.json if the store fails; failures go to <state>/store-errors.log (D22)."""
    if _STORE["busy"]:
        return
    _STORE["busy"] = True
    try:
        st = event_store()
        if st is not None:
            evs = [e for e in build() if e]
            if evs:
                st.append(evs)
    except Exception as exc:  # noqa: BLE001
        _store_failure(exc)
    finally:
        _STORE["busy"] = False


def _ev(kind: str, payload: dict, **kw) -> dict:
    import contracts
    kw.setdefault("source", "supervisor")
    kw.setdefault("actor_role", "supervisor")
    return contracts.make_event(kind, project_id=project_id(), payload=payload, **kw)


def worker_route_refusal(model: str, cfg: dict, harness: str | None = None,
                         transport: str | None = None) -> str | None:
    """D72/T3: deny by default. A worker model must stay on an authorized route, checked at dispatch and again in
    launch() (every attempt: first run, retry, correction).
    - Kilo: `provider/model` with the provider in allowed_worker_providers. A bare model is refused, because Kilo would
      pick its own default route (possibly the billed Kilo Gateway).
    - Claude Code as worker harness: a Claude alias or claude-* id only (subscription route; D25).
    - Any model naming a provider is checked against the allow-list whatever the harness.
    - An unidentified harness with a bare model (the test stubs) is not a provider route and passes."""
    import profiles
    model = str(model or "")
    allowed = list(cfg.get("allowed_worker_providers") or [])
    if harness == "agy":  # D92: Antigravity only when the owner allowed it, and only on a verified agy model slug
        if "antigravity" not in allowed:
            return ("harness agy is not an authorized worker route for this project (allowed_worker_providers lacks "
                    "'antigravity'); not dispatched (D92)")
        if not re.fullmatch(r"gemini-[a-z0-9.-]+", model):
            return f"agy model {model!r} is not an agy model slug (see `agy models`); not dispatched (D92)"
        return None
    if transport == "acp":  # D95/D108: ACP needs a pinned authorized model and mode0
        if security_profile(cfg) == RESTRICTED_WORKERS:
            return ("transport acp is not available under restricted-workers yet (Low pipes, D95 §3); not dispatched "
                    "and never downgraded to headless")
        if "/" not in str(model) or str(model).split("/", 1)[0] not in allowed:
            return f"transport acp needs a pinned model of an authorized provider, not {model!r}; not dispatched (D95)"
    if harness == "codex":  # D96: Codex only when the owner allowed it for the project; model "default" or a plain id
        if "codex" not in allowed:
            return ("harness codex is not an authorized worker route for this project (allowed_worker_providers lacks "
                    "'codex'); not dispatched (D96)")
        if model not in ("default", "") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}", model):
            return f"codex model {model!r} is not a plain model id; not dispatched (D96)"
        if cfg.get("codex_sandbox") == "danger-full-access" and security_profile(cfg) != RESTRICTED_WORKERS:
            return ("codex_sandbox danger-full-access is refused outside restricted-workers (Low); not dispatched "
                    "(CODEXSEC)")
        return None
    harness = profiles.harness_id(S.worker_command)
    if harness == "claude-code":
        if not PRINCIPAL_MODEL_RE.match(model):
            return (f"worker model {model!r} is not a Claude model; the Claude Code harness runs only on the "
                    "subscription route (D25/T3); not dispatched")
        return None
    if "/" not in model:
        if harness == "kilo":
            return (f"worker model {model!r} names no provider; Kilo would choose its own default route, which may be "
                    f"billed (allowed: {', '.join(allowed)}); not dispatched (D14/T3)")
        return None
    prov = model.split("/", 1)[0]
    if prov not in allowed:
        return (f"worker model {model!r} uses provider {prov!r}, which is not an authorized route "
                f"(allowed: {', '.join(allowed)}); not dispatched (D14/D72)")
    return None


RESTRICTED_WORKERS = "restricted-workers"
SECURITY_PROFILES = ("mode0", RESTRICTED_WORKERS)  # implemented on this host (D73/D74/D78)
PROFILE_ALIASES = {"mode1-preview": RESTRICTED_WORKERS}
PROFILES_NOT_AVAILABLE = {
    "mode1": "fully restricted Mode 1 needs the principal at Low integrity with brokered owner authority; not yet "
             "implemented (SECDEC: the principal stays at Medium on this workstation)",
    "mode2": "hardened Mode 2 needs a separate execution identity or a VM; not provisioned on this host",
}


def security_profile(cfg: dict) -> str:
    """D73/D78: the host's security profile (owner authority; never from state config).
    - `mode0`: trusted development; every agent control is cooperative.
    - `restricted-workers` (alias `mode1-preview`): workers at Low integrity with safe integration and the broker;
      the principal is a TRUSTED Medium-integrity component whose owner-only compliance stays cooperative. Not Mode 1.
    - `mode1`, `mode2`: known but not available here; requesting them refuses dispatch. A requested profile is never
      silently replaced by a weaker one, and an unknown value is refused too."""
    # D138 (H1.2): workers run at Low by default; a configuration without a profile fails closed to Low (its
    # dispatch is refused if the Low prerequisites are missing; it never runs at Medium unless mode0 is chosen)
    prof = str(cfg.get("security_profile") or RESTRICTED_WORKERS)
    prof = PROFILE_ALIASES.get(prof, prof)
    if prof in PROFILES_NOT_AVAILABLE:
        raise RuntimeError(f"security_profile {prof!r} requested but not available: {PROFILES_NOT_AVAILABLE[prof]}; "
                           "not dispatched (no silent downgrade, D78)")
    if prof not in SECURITY_PROFILES:
        raise RuntimeError(f"unknown security_profile {prof!r} (known: {', '.join(SECURITY_PROFILES)}); not dispatched")
    return prof


def agents_root(cfg: dict) -> Path:
    """restricted-workers: Low-writable agent folders, outside the data root and outside %LOCALAPPDATA% (D18)."""
    return Path(cfg.get("agents_root") or (Path.home() / ".nexus-agents")) / project_id()


def owner_msys_dlls(cfg: dict) -> list[str]:
    """msys runtimes whose namespaces a Low agent must not squat (N5): configured, else the Git on PATH."""
    if cfg.get("msys_dlls") is not None:
        return [str(x) for x in cfg["msys_dlls"]]
    import lowil
    try:
        git = Path(lowil.resolve_exe("git"))
    except FileNotFoundError:
        return []
    for root in (git.parent.parent, git.parent.parent.parent):
        dll = root / "usr" / "bin" / "msys-2.0.dll"
        if dll.is_file():
            return [str(dll)]
    return []


def mode1_refusal(cfg: dict) -> str | None:
    """restricted-workers runs WORKERS at Low integrity. A harness not yet qualified for it is refused, never run weaker."""
    import profiles
    if profiles.harness_id(S.worker_command) == "claude-code":
        return ("the Claude Code worker harness is not yet supported under security_profile restricted-workers; "
                "not dispatched (no silent downgrade, D73)")
    return None


def ensure_low_root(root: Path) -> bool:
    """The agents' root carries an inheritable Low label (new agent folders inherit it when created). Set it only when
    it is missing: re-applying it on every dispatch made Windows walk the whole tree (4.9 GB, tens of thousands of
    files after one night) and blocked the supervisor for 10 minutes per dispatch (D164, 2026-12-10). Returns whether
    the label was (re)applied."""
    import lowil
    current = lowil.label_of(root)
    if "LW" in current and "NW" in current and "OICI" in current:
        return False
    lowil.set_label(root, "LW", no_write_up=True)
    return True


def ensure_agent_clone(task: dict, cfg: dict) -> Path:
    """restricted-workers: the agent's own clone in a Low-labelled folder. Built at Medium in a staging folder no agent can
    write (fresh, trusted), then moved into place and relabelled Low. A retry or correction keeps the existing clone."""
    import shutil
    import lowil
    root = agents_root(cfg)
    ad = root / task["id"]
    clone = ad / "repo"
    if clone.exists():
        return ad
    root.mkdir(parents=True, exist_ok=True)
    ensure_low_root(root)
    stage = STATE / "agent-staging" / task["id"]
    if stage.exists():
        remove_tree(stage)
    stage.parent.mkdir(parents=True, exist_ok=True)
    br, base = task["branch"], task.get("base") or S.base_branch
    exists = subprocess.run(["git", "-C", str(S.repo), "rev-parse", "--verify", "--quiet", br],
                            capture_output=True).returncode == 0
    subprocess.run(["git", "clone", "-q", "--no-local", "--no-hardlinks", str(S.repo), str(stage)], check=True,
                   capture_output=True, creationflags=0x08000000)
    subprocess.run(["git", "-C", str(stage), "checkout", "-q", "-B", br, f"origin/{br}" if exists else f"origin/{base}"],
                   check=True, capture_output=True, creationflags=0x08000000)
    for k, v in (("user.name", f"NEXUS worker {task['id']}"), ("user.email", "worker@nexus.invalid")):
        subprocess.run(["git", "-C", str(stage), "config", k, v], check=True, capture_output=True,
                       creationflags=0x08000000)
    ad.mkdir(parents=True, exist_ok=True)
    for sub in ("home", "tmp", "xdg"):
        (ad / sub).mkdir(exist_ok=True)
    for i in range(50):  # a scanner or a finishing git process can briefly hold a handle in the fresh tree (D9)
        try:
            os.replace(stage, clone)
            break
        except PermissionError:
            if i == 49:
                raise
            time.sleep(0.1 * (1 + i // 10))
    lowil.set_label(clone, "LW", no_write_up=True)  # propagates to the moved tree's children
    link_ro(clone, cfg)  # D138: read-only junctions, made after the label (their targets are never relabelled)
    return ad


LOW_BASH_DENY = ("winget *", "*winget install*", "choco *", "msiexec*", "*msiexec *", "*-Verb RunAs*", "*-verb runas*",
                 "npm install -g*", "npm i -g*", "*.msi *",
                 "tailscale*", "*tailscale *", "*tailscale.exe*",  # D133: agents never run the tailscale CLI
                 "adb", "adb *", "*adb *", "*adb.exe*", "*fastboot*")  # D138: Low workers never talk to a device


def rust_scope(task: dict) -> bool:
    """RESUME 8: a task whose write scope reaches Rust sources or Cargo files (cargo at Low is not qualified)."""
    for p in task.get("write_scope") or []:
        q = str(p).replace("\\", "/").lower()
        if "src-tauri" in q or q.endswith(".rs") or "/cargo." in "/" + q or q.endswith("**") and "tauri" in q:
            return True
    return False


def mode0_kilo_config(model: str, external: dict | None = None) -> dict:
    """KILOSCOPE2 (B): a Medium (mode0) Kilo worker's complete NEXUS-owned config: the same as a Low worker's
    (permissions with the deny list, only the task's provider, no MCP, the boundary plugin), with the D119
    external-directory allowlist when the owner enabled it. With its config home isolated it no longer inherits any
    of the owner's global Kilo settings, so nothing may be left implicit."""
    out = mode1_kilo_config(model)
    if external:
        out["permission"]["external_directory"] = external
    return out


def isolate_kilo_config_home(env: dict, run_id: str) -> None:
    """KILOSCOPE2 (B): Kilo reads its global config (plugins, permissions) from XDG_CONFIG_HOME, else ~/.config/kilo,
    shared by every project of this Windows user. A NEXUS Kilo run gets an empty NEXUS-owned config home instead, so
    only its own KILO_CONFIG applies: the owner's other projects' plugins never load into NEXUS workers, and nothing
    NEXUS does is written there. A Low worker's environment (its own redirected home and XDG folders) is kept. The
    provider sign-in store (XDG_DATA_HOME) is not moved."""
    env["KILO_DISABLE_DEFAULT_PLUGINS"] = "1"  # D163: no default plugins (kilo-indexing would send file chunks out)
    if env.get("USERPROFILE") and env.get("USERPROFILE") != os.environ.get("USERPROFILE") and env.get("XDG_CONFIG_HOME"):
        return  # a Low worker: low_worker_env already gave it its own config home
    d = STATE / "kilo-xdg" / re.sub(r"[^A-Za-z0-9._-]", "_", run_id)[:80]
    (d / "kilo").mkdir(parents=True, exist_ok=True)
    env["XDG_CONFIG_HOME"] = str(d)
    owner_global_rules(d / "kilo")


def owner_global_rules(kilo_dir: Path) -> bool:
    """RESUME C: the owner's global agent rules (~/.config/kilo/AGENTS.md, a general engineering contract) apply to
    NEXUS workers too. Only that file is copied into the run's isolated Kilo config folder, where Kilo loads it as
    its global rules, exactly as for the owner's own sessions; no global plugin or permission comes with it. Read
    only, from the supervisor's (the owner's) profile."""
    import shutil
    src = Path(os.environ.get("USERPROFILE") or Path.home()) / ".config" / "kilo" / "AGENTS.md"
    if not src.is_file():
        return False
    kilo_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, kilo_dir / "AGENTS.md")
    return True


def mode1_kilo_config(model: str) -> dict:
    """restricted-workers: the NEXUS-owned Kilo config written into the agent's XDG config folder before every launch (the
    agent no longer sees the owner's global Kilo config). Only the task model's provider is enabled; installers and
    elevation are denied; no MCP servers. Low can rewrite this file during the run, so it is a convenience, not a
    boundary: provider routes are enforced at dispatch (D72/T3)."""
    prov = model.split("/", 1)[0] if "/" in model else None
    bash = {"*": "allow", **{pat: "deny" for pat in LOW_BASH_DENY}}
    out = {"$schema": "https://app.kilo.ai/config.json", "model": model, "small_model": model,
           "default_agent": "code", "autoupdate": False, "snapshot": False, "mcp": {},
           "permission": {"read": "allow", "glob": "allow", "grep": "allow", "list": "allow", "edit": "allow",
                          "bash": bash, "external_directory": "allow", "skill": "deny", "task": "allow",
                          "doom_loop": "allow"},
           # D163 (owner, KILOSETTINGS): a refusal ends that line of work (stop-on-refusal, D152); no web search
           # (queries would leave the machine); no OpenTelemetry export. Indexing is off because NEXUS runs disable
           # Kilo's default plugins (KILO_DISABLE_DEFAULT_PLUGINS, set with the worker's environment).
           "experimental": {"continue_loop_on_deny": False, "openTelemetry": False},
           "web_search": False}
    if prov:
        out["enabled_providers"] = [prov]
    import path_boundary  # D114: the filesystem boundary plugin (also reaches ACP runs through acp_kilo_config)
    return path_boundary.with_boundary(out)


def mode1_prompt(text: str, task: dict, ad: Path) -> str:
    """restricted-workers: the rendered prompt names the supervisor-side worktree and done file; point the Low agent at its
    own clone and done file instead (it can read, but not write, the trusted paths)."""
    tid = task["id"]
    pairs = [(task["worktree"], ad / "repo"), (str(DONE / f"{tid}.json"), ad / "done.json")]
    for old, new in pairs:
        for o in {str(old), Path(old).as_posix(), str(Path(old))}:
            text = text.replace(o, Path(new).as_posix())
    sup_py = Path(S.python or sys.executable)  # D83: the agent's `python` is its shim (the adopted runtime when set)
    for o in {str(sup_py), sup_py.as_posix()}:
        text = text.replace(f'"{o}"', "python").replace(o, "python")
    client = (Path(__file__).resolve().parent / "broker.ps1").as_posix()
    return text + (
        "\n\n## Restricted run (NEXUS restricted-workers profile)\n\nYou run at Low integrity: the supervisor's files are neither "
        "readable nor writable for you, so its command line does not work here. Use the broker (it knows your task):\n"
        "Call it from your PowerShell shell directly (not through python or cmd: the broker only answers processes "
        "of your own run):\n"
        f"- heavy lane: `& \"{client}\" heavy_acquire summary=\"<what>\"`, then `& \"{client}\" heavy_release`\n"
        f"- a note for the supervisor: `& \"{client}\" report note=\"<text>\"`\n")


def remove_tree(path: Path) -> None:
    """Remove a clone or staging tree on Windows: git pack files are read-only (cleared before deletion), and a
    just-finished process can hold a handle briefly (bounded retry). Raises if the tree cannot be removed."""
    import shutil
    import stat

    def clear_readonly(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except FileNotFoundError:
            pass
    for i in range(30):
        if not Path(path).exists():
            return
        try:
            shutil.rmtree(path, onerror=clear_readonly)
        except OSError:
            pass
        if not Path(path).exists():
            return
        time.sleep(0.1 * (1 + i // 10))
    raise PermissionError(f"could not remove {path}")


def low_exec_checkout(name: str, commit: str, cfg: dict) -> Path:
    """D81: a fresh Low-labelled clone of a trusted-repo commit for running UNTRUSTED code (verification commands,
    the principal's sandbox runs). Built at Medium in a staging folder no agent can write, then moved and labelled
    Low. Returns the agent folder (repo, home, tmp, xdg)."""
    import shutil
    import lowil
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", name):
        raise ValueError(f"unsafe exec name {name!r}")
    root = agents_root(cfg) / "_exec"
    ad = root / name
    if ad.exists():
        remove_tree(ad)
    root.mkdir(parents=True, exist_ok=True)
    ensure_low_root(agents_root(cfg))
    stage = STATE / "agent-staging" / f"exec-{name}"
    if stage.exists():
        remove_tree(stage)
    stage.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", "--no-local", "--no-hardlinks", "--no-checkout", str(S.repo), str(stage)],
                   check=True, capture_output=True, creationflags=0x08000000)
    subprocess.run(["git", "-C", str(stage), "checkout", "-q", "--detach", commit], check=True, capture_output=True,
                   creationflags=0x08000000)
    ad.mkdir(parents=True)
    for sub in ("home", "tmp", "xdg"):
        (ad / sub).mkdir()
    for i in range(50):
        try:
            os.replace(stage, ad / "repo")
            break
        except PermissionError:
            if i == 49:
                raise
            time.sleep(0.1 * (1 + i // 10))
    lowil.set_label(ad, "LW", no_write_up=True)
    link_ro(ad / "repo", cfg)  # D138: read-only junctions, made after the label
    return ad


def run_low(argv: list[str], ad: Path, cfg: dict, out, job) -> tuple:
    """D81: start argv at Low integrity in the agent folder's clone, inside `job`, with no provider credentials and
    the msys namespace guard held. Returns (process, guard); the caller closes the guard after the run."""
    import lowil
    import shutil
    guard = lowil.MsysNamespaceGuard(owner_msys_dlls(cfg))
    try:
        env, _dropped = worker_env(child_env(), "", cfg)  # no model -> no route credential
        env = low_worker_env(env, ad)
        if os.environ.get("NEXUS_IN_HOST_LANE") == "1":  # D146: the caller holds the host lane (sandbox, gate)
            env["NEXUS_IN_HOST_LANE"] = "1"
        exe = shutil.which(argv[0], path=env.get("PATH")) or lowil.resolve_exe(argv[0])  # the Low PATH's program
        proc = job.spawn_low([exe, *argv[1:]], cwd=str(ad / "repo"), env=env, stdout=out)
    except BaseException:
        guard.close()
        raise
    return proc, guard


def sandbox_run(ref: str, argv: list[str], timeout_s: int = 900) -> int:
    """D81 sandbox under the host heavy lane (H1.2 finding: a sandbox can be a full Gradle build, D144). Inside a
    run that already holds the lane (NEXUS_IN_HOST_LANE=1) it does not take it again."""
    root = _data_root()
    if root is None or os.environ.get("NEXUS_IN_HOST_LANE") == "1":
        return _sandbox_run(ref, argv, timeout_s)
    import hostlane
    who, deadline = f"sandbox {project_id()} {ref}"[:120], time.time() + 1800
    while True:
        taken, why = hostlane.acquire(root, who, f"sandbox: {' '.join(argv)}"[:200])
        if taken:
            break
        if time.time() > deadline:
            print(f"sandbox: the host heavy lane stayed busy for 30 min: {why}", file=sys.stderr)
            return 3
        time.sleep(10)
    os.environ["NEXUS_IN_HOST_LANE"] = "1"  # what this sandbox starts runs inside the lane it holds
    try:
        return _sandbox_run(ref, argv, timeout_s)
    finally:
        os.environ.pop("NEXUS_IN_HOST_LANE", None)
        hostlane.release(root, who)


def _sandbox_run(ref: str, argv: list[str], timeout_s: int = 900) -> int:
    """D81 (owner mandate SECDEC §1, Option B): the principal runs agent-written code (tests, builds) here instead of in
    its Medium worktree: a fresh Low clone of the task branch or ref, an owned job, no provider credentials, bounded
    time. Prints the output tail; returns the command's exit code (124 on timeout). Under Option B the principal's
    use of this is COOPERATIVE: a Medium principal can still run code itself (documented limitation)."""
    import ownedjob
    cfg = config()
    tasks = load_tasks()
    target = tasks[ref].get("branch") if ref in tasks else ref
    r = subprocess.run(["git", "-C", str(S.repo), "rev-parse", "--verify", "--quiet", f"{target}^{{commit}}"],
                       capture_output=True, text=True, creationflags=0x08000000)
    commit = r.stdout.strip()
    if not commit:
        print(f"sandbox: unknown task or ref {ref!r}", file=sys.stderr)
        return 2
    name = f"sandbox-{re.sub(r'[^A-Za-z0-9._-]', '_', ref)[:40]}-{os.getpid()}"
    ad = low_exec_checkout(name, commit, cfg)
    out_path = ad / "sandbox.out"
    job = ownedjob.OwnedJob()
    guard = None
    start = time.time()
    try:
        with open(out_path, "wb") as out:
            proc, guard = run_low(argv, ad, cfg, out, job)
            try:
                code = proc.wait(timeout_s)
            except subprocess.TimeoutExpired:
                job.terminate()
                code = 124
    finally:
        job.close()
        if guard:
            guard.close()
    data = out_path.read_bytes().decode("utf-8", "replace")
    # H1.2 finding: vitest prints "✓"; a redirected cp1252 console must not turn the result into a traceback
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(data[-20000:].encode(enc, "replace").decode(enc, "replace"))
    print(f"[sandbox] commit {commit[:12]} at Low integrity, exit {code}, {round(time.time() - start, 1)} s, "
          f"folder {ad}")
    return code


def set_task_state(tid: str, state: str, note: str = "", continue_prompt: str | None = None,
                   actor: str = "architect") -> None:
    """The principal's task-state operation (CLI `orch set` and the broker verb share these rules): no change while
    running; MERGED/ACCEPTED refused while a scope violation is unaccepted (D72); plan-held tasks are released only
    by the owner (D66). Raises ValueError with the reason."""
    if state not in TASK_SETTABLE:  # DEC9: `orch set AGQ1 state=READY` stored the literal "state=READY" before
        raise ValueError(f"invalid state {state!r}; settable: {', '.join(sorted(TASK_SETTABLE))}")
    with StateLock():
        tasks = load_tasks()
        if tid not in tasks:
            raise ValueError(f"unknown task {tid}")
        t = tasks[tid]
        if t.get("state") == "RUNNING" and alive(t.get("runner_pid", 0), t.get("runner_start")):
            raise ValueError(f"{tid} is running (pid {t['runner_pid']}); refusing state change")
        if state in ("MERGED", "ACCEPTED") and t.get("scope_violation") and not t.get("scope_violation_accepted"):
            raise ValueError(f"{tid} changed files outside its write scope ({len(t['scope_violation'])}); "
                             "integration needs the owner's acceptance (approve scope:<task>) (D72)")
        if t.get("plan_hold") and state in DISPATCHABLE | {"CONTINUE"}:
            raise ValueError(f"{tid} belongs to plan {t['plan_hold']}, which awaits the owner's approval; "
                             "only the owner can release it (approve scope plan:<message id>) (D66)")
        if continue_prompt:
            t["continue_prompt_file"] = continue_prompt
        t["state"] = state
        history(t, f"{actor} -> {state} {note}".strip())
        save_tasks(tasks)


PRINCIPAL_BROKER_VERBS = {"status", "register_task", "set_state", "integrate"}
PRINCIPAL_SETTABLE = {"READY", "HOLD", "CONTINUE", "ACCEPTED", "REJECTED", "CANCELLED"}
#: States `orch set` may write (principal and owner CLI). Lifecycle states the supervisor owns (RUNNING, RETRY_WAIT,
#: WORKER_*, DISPATCH_FAILED) are never set by hand. The broker verb is narrower still (PRINCIPAL_SETTABLE).
TASK_SETTABLE = PRINCIPAL_SETTABLE | {"MERGED", "NEEDS_FIX"}
# R7C: never a Windows device name (a task id becomes a file name)
TASK_ID_RE = re.compile(r"^(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$)[A-Z][A-Z0-9-]{0,31}$")
BRANCH_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,79}$")
#: R7C (hostile paths): a task id becomes a file name (<state>/prompts/<id>.md, done/<id>.json, runs/<id>-n.json).
WINDOWS_RESERVED = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                              *(f"LPT{i}" for i in range(1, 10))})


def valid_task_id(tid: object) -> bool:
    """A task id usable as a file name on Windows: TASK_ID_RE and never a reserved device name (R7C)."""
    return isinstance(tid, str) and bool(TASK_ID_RE.match(tid)) and tid.upper() not in WINDOWS_RESERVED


def valid_branch(branch: object) -> bool:
    """A branch name git accepts (`git check-ref-format --branch` rules for the characters BRANCH_RE allows) that
    also stays a single relative path segment chain: no '..', no component starting with '.', no trailing '.' or
    '/', no '//', no '.lock' component ending (R7C: 'x.' was accepted although git rejects it)."""
    if not isinstance(branch, str) or not BRANCH_RE.match(branch):
        return False
    parts = branch.split("/")
    return (".." not in branch and not branch.endswith((".", "/")) and "//" not in branch
            and all(p and not p.startswith(".") and not p.endswith(".lock") for p in parts))


def principal_broker_handler(audit_actor: str = "principal-broker"):
    """D82: the principal's narrowly scoped operations, for the capability broker. Every argument is validated; the
    supervisor writes the files; MERGED is reachable only through `integrate`, which merges with the hardened
    procedure after the D72 gate. Owner-only kinds are not here (the broker refuses to even configure them).
    Under Option B the Medium principal can bypass this channel: it is narrow and audited, not binding."""
    def handler(issuer: str, verb: str, args: dict) -> dict:
        if verb == "status":
            tasks = load_tasks()
            return {"tasks": {k: {"state": v.get("state"), "branch": v.get("branch"),
                                  "scope_violation": bool(v.get("scope_violation"))} for k, v in tasks.items()}}
        if verb == "register_task":
            tid, branch = str(args.get("id", "")), str(args.get("branch", ""))
            if not valid_task_id(tid) or not valid_branch(branch):
                raise ValueError("invalid task id or branch")
            scope = args.get("write_scope") or []
            deps = args.get("depends_on") or []
            prompt = str(args.get("prompt", ""))
            if not isinstance(scope, list) or not all(isinstance(x, str) for x in scope) or len(scope) > 50:
                raise ValueError("write_scope must be a list of strings")
            if not isinstance(deps, list) or not all(valid_task_id(x) for x in deps):
                raise ValueError("depends_on must be a list of task ids")
            if not prompt.strip() or len(prompt) > 60_000:
                raise ValueError("prompt text required (at most 60000 characters)")
            import scope as scope_mod
            norm = [scope_mod.normalize_pattern(x) for x in scope]  # raises ValueError for escaping patterns
            if tid in load_tasks():
                raise ValueError(f"task {tid} exists")
            PROMPTS.mkdir(parents=True, exist_ok=True)
            pf = PROMPTS / f"{tid}.md"
            pf.write_text(prompt, encoding="utf-8")  # written by the supervisor; no agent-supplied path
            add_task({"id": tid, "kind": "package", "priority": int(args.get("priority", 50)),
                      "worktree": (S.worktree_parent / f"{S.worktree_prefix}{branch.replace('/', '-')}").as_posix(),
                      "branch": branch, "base": S.base_branch, "prompt_file": str(pf), "depends_on": deps,
                      "write_scope": norm, "registered_by": issuer})
            return {"registered": tid, "state": load_tasks()[tid].get("state")}
        if verb == "set_state":
            tid, state = str(args.get("id", "")), str(args.get("state", ""))
            if state not in PRINCIPAL_SETTABLE:
                raise ValueError(f"state {state!r} is not settable through the broker (MERGED only via integrate)")
            set_task_state(tid, state, str(args.get("note", ""))[:300], actor=audit_actor)
            return {"task": tid, "state": state}
        if verb == "integrate":
            import safeint
            tid = str(args.get("id", ""))
            t = load_tasks().get(tid)
            if not t:
                raise ValueError(f"unknown task {tid}")
            if t.get("scope_violation") and not t.get("scope_violation_accepted"):
                raise ValueError(f"{tid} has an unaccepted scope violation (D72)")
            if t.get("state") not in ("WORKER_DONE", "ACCEPTED", "REVIEWED"):
                raise ValueError(f"{tid} is {t.get('state')}; integrate needs a reviewed, finished task")
            problems = safeint.inspect(S.repo, S.base_branch, t["branch"], t.get("write_scope") or None)
            if problems:
                raise ValueError("integration refused: " + "; ".join(problems[:10]))
            head = safeint.merge(S.main_checkout, t["branch"], f"Merge {tid} (principal broker, D82)")
            set_task_state(tid, "MERGED", f"merge {head[:12]}", actor=audit_actor)
            return {"task": tid, "merged": head}
        raise ValueError(verb)
    return handler


def low_worker_env(env: dict, ad: Path) -> dict:
    """The environment of a Low worker (research/mode1-blockers.md C.3): every per-user folder points into the agent
    folder; SHELL is never inherited (Kilo would pick the owner's Git Bash, which cannot run at Low)."""
    import lowil
    home = ad / "home"
    out = dict(env)
    out.pop("SHELL", None)
    out.update(USERPROFILE=str(home), HOME=str(home), APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), TEMP=str(ad / "tmp"), TMP=str(ad / "tmp"),
               XDG_CONFIG_HOME=str(ad / "xdg" / "config"), XDG_DATA_HOME=str(ad / "xdg" / "data"),
               XDG_STATE_HOME=str(ad / "xdg" / "state"), XDG_CACHE_HOME=str(ad / "xdg" / "cache"),
               KILO_DISABLE_AUTOUPDATE="1",
               KILO_DISABLE_DEFAULT_PLUGINS="1")  # D163: no kilo-indexing (file chunks to an embedding API)
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    path = [str(Path(sysroot) / "System32"), sysroot, str(Path(sysroot) / "System32" / "WindowsPowerShell" / "v1.0")]
    agit = agent_git(config())
    if agit:  # D79: the protected agent copy (own msys namespace; hooks and bash work at Low)
        path.insert(0, str(agit / "cmd"))
        out["CLAUDE_CODE_GIT_BASH_PATH"] = str(agit / "bin" / "bash.exe")
    else:
        try:
            path.insert(0, str(Path(lowil.resolve_exe("git")).parent))
        except FileNotFoundError:
            pass
    shim = agent_python_shims(ad)
    tc = low_toolchain(config())  # D138 (H1.2): only the owner's listed toolchain folders, never the owner's PATH
    out["PATH"] = os.pathsep.join(S.extra_path + ([str(shim)] if shim else []) + tc["path_dirs"] + path)
    out.update(tc["env"])
    if tc["gradle"]:  # Gradle home inside the agent folder; the owner's dependency cache read-only; offline
        gh = home / ".gradle"
        (gh / "init.d").mkdir(parents=True, exist_ok=True)
        (gh / "init.d" / "nexus-offline.gradle").write_text(
            "// NEXUS (D138): Low workers build offline against the owner's read-only dependency cache.\n"
            "gradle.startParameter.offline = true\n", encoding="utf-8")
        out["GRADLE_USER_HOME"] = str(gh)
    if "ANDROID_HOME" in tc["env"]:  # H1.2 finding: Java's home is the Windows profile, not USERPROFILE; AGP's
        out["ANDROID_USER_HOME"] = str(home / ".android")  # debug keystore and locks go to the agent's own folder
    out["NEXUS_VITE_CACHE_DIR"] = str(ad / "xdg" / "cache" / "vite")  # vite.config.ts: never inside node_modules
    import agentpython
    out.update(agentpython.runtime_env(config()))  # D83: the adopted runtime's test site; no user site, no bytecode
    return out


#: D138: a Low worker never gets a folder holding these (no device access, no tailnet), whatever the owner lists.
LOW_PATH_FORBIDDEN = ("adb.exe", "tailscale.exe", "emulator.exe", "fastboot.exe")


def low_toolchain(cfg: dict) -> dict:
    """D138 (H1.2): the Low toolchain the owner configured (install `command_center.json` `runtime.low_toolchain`,
    owner authority): `java_home`, `gradle_home` (an installed Gradle distribution), `gradle_ro_dep_cache`,
    `android_sdk` (environment only: none of its folders goes on the PATH), `path_dirs` (e.g. Node) and `ro_links`
    ({clone-relative path: absolute folder}, linked read-only). Folders that hold a forbidden executable are refused
    and reported."""
    tc = cfg.get("low_toolchain") or {}
    exp = lambda p: Path(os.path.expandvars(os.path.expanduser(str(p))))
    dirs: list[str] = []
    env: dict = {}
    refused: list[str] = []

    def add(d: Path) -> None:
        if any((d / x).exists() for x in LOW_PATH_FORBIDDEN):
            refused.append(str(d))
        elif d.is_dir() and str(d) not in dirs:
            dirs.append(str(d))
    if tc.get("java_home"):
        env["JAVA_HOME"] = str(exp(tc["java_home"]))
        add(exp(tc["java_home"]) / "bin")
    if tc.get("gradle_home"):
        add(exp(tc["gradle_home"]) / "bin")
    if tc.get("gradle_ro_dep_cache"):
        env["GRADLE_RO_DEP_CACHE"] = str(exp(tc["gradle_ro_dep_cache"]))
    if tc.get("android_sdk"):
        env["ANDROID_HOME"] = env["ANDROID_SDK_ROOT"] = str(exp(tc["android_sdk"]))
    for d in tc.get("path_dirs") or []:
        add(exp(d))
    links = {}
    for rel, src in (tc.get("ro_links") or {}).items():
        rel_p = Path(str(rel))
        if rel_p.is_absolute() or ".." in rel_p.parts or not exp(src).is_absolute():
            refused.append(f"ro_link {rel}")
        else:
            links[str(rel_p)] = str(exp(src))
    return {"path_dirs": dirs, "env": env, "refused": refused, "ro_links": links,
            "gradle": bool(tc.get("gradle_home") or tc.get("gradle_ro_dep_cache"))}


def link_ro(repo: Path, cfg: dict) -> list[str]:
    """D138: junction the owner's listed folders (e.g. `apps/desktop/node_modules`) into a Low clone. Created after
    the clone is labelled, so the target is never relabelled: it keeps its Medium label and stays read-only to Low."""
    made = []
    for rel, src in low_toolchain(cfg)["ro_links"].items():
        target = repo / rel
        if target.parent.is_dir() and not target.exists() and Path(src).is_dir():
            subprocess.run([os.environ.get("ComSpec", "C:/Windows/System32/cmd.exe"), "/c", "mklink", "/J",
                            str(target), src], capture_output=True, creationflags=0x08000000)
            if target.exists():
                made.append(rel)
    return made


WORKER_BROKER_VERBS = {"status", "report", "heavy_acquire", "heavy_release"}


def worker_broker_handler(tid: str, attempt: str, rec: dict):
    """T2/D76: the verbs a Low worker may ask the Medium runner for. The task id comes from the broker's issuer
    binding (this run), never from the request; nothing here runs a command."""
    def handler(issuer: str, verb: str, args: dict) -> dict:
        if verb == "status":
            return {"task": tid, "attempt": int(attempt)}
        if verb == "report":
            reports = rec.setdefault("agent_reports", [])
            if len(reports) < 50:
                reports.append({"time": now(), "note": str(args.get("note", ""))[:2000]})
            return {"recorded": len(reports) <= 50}
        if verb == "heavy_acquire":
            ok = heavy_acquire(tid, str(args.get("summary", ""))[:200], os.getpid())
            return {"acquired": ok, **({} if ok else {"state": heavy_state()})}
        if verb == "heavy_release":
            return {"released": release_heavy_of(tid)}
        raise ValueError(verb)
    return handler


def release_heavy_of(tid: str) -> bool:
    lock = lane_file("heavy")
    try:
        if lock.exists() and lock.read_text(encoding="utf-8").startswith(tid + " "):
            lock.unlink()
            return True
    except OSError:
        pass
    return False


def agent_git(cfg: dict) -> Path | None:
    """D79: the agent Git copy to put on a Low agent's PATH, or None when none is provisioned (then the owner's mingw
    git is used, without bash). A provisioned copy that fails its quick integrity check raises: never run a
    possibly modified toolchain."""
    import agentgit
    d = agentgit.current(cfg=cfg)
    if d is None:
        return None
    v = agentgit.verify(d)
    if not v["ok"]:
        raise RuntimeError(f"agent Git copy {d} failed verification ({'; '.join(v['problems'][:3])}); not started (D79)")
    return d


def agent_python_shims(ad: Path) -> Path | None:
    """Host-independent interpreter for Low agents: `python`, `python3` and `py` shims in the agent's own bin folder,
    pointing at the configured interpreter (`python`, else the running one). Adding the interpreter's folder to PATH
    instead could expose unrelated programs (for the Store Python, every WindowsApps alias)."""
    import agentpython
    cfg = config()
    adopted = agentpython.interpreter(cfg)
    if cfg.get("agent_python") and adopted is None:
        raise RuntimeError(f"agent_python {cfg['agent_python']!r} is configured but not provisioned; not started (D83)")
    if adopted is not None:  # D83: never run a possibly modified runtime
        v = agentpython.verify(adopted.parent)
        if not v["ok"]:
            raise RuntimeError(f"dedicated Python runtime failed verification ({'; '.join(v['problems'][:3])}); "
                               "not started (D83)")
    exe = adopted or Path(S.python or sys.executable)
    if not exe.is_file():
        return None
    b = ad / "bin"
    b.mkdir(parents=True, exist_ok=True)
    try:
        for name in ("python", "python3", "py"):
            (b / f"{name}.cmd").write_text(f'@"{exe}" %*\r\n', encoding="ascii", errors="strict")
    except UnicodeEncodeError:  # a cmd shim cannot carry this path reliably: no shim rather than a broken one
        return None
    return b


def agent_integrate(t: dict) -> list[str]:
    """restricted-workers, at WORKER_DONE: bring the agent's committed work in through the safe integration procedure
    (fetch via a Low upload-pack, object-only inspection). The trusted worktree is fast-forwarded only when the change
    is clean; problems become a scope violation (owner acceptance needed, D72)."""
    import safeint
    clone = Path(t["agent_dir"]) / "repo"
    ref = f"refs/nexus/incoming/{t['id']}"
    try:
        t["agent_head"] = safeint.fetch_untrusted(S.repo, clone, t["branch"], t["id"])
        problems = safeint.inspect(S.repo, t.get("base") or S.base_branch, ref, t.get("write_scope") or None)
        if not problems:
            safeint.fast_forward(t["worktree"], ref)
    except safeint.IntegrationRefused as exc:
        return [f"integration refused: {exc}"[:300]]
    return problems


def read_agent_done(path: Path) -> dict | None:
    """A Low agent's done file is untrusted input: bounded size, must be a JSON object."""
    try:
        if not path.is_file() or path.stat().st_size > 1_000_000:
            return None
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _host_policy() -> dict:
    """This host's owner policy (host.json, D59); empty when the host identity does not exist yet."""
    root = _data_root()
    p = root / "host.json" if root else None
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p and p.is_file() else {}
    except (OSError, ValueError):
        return {}


def _global_config() -> dict:
    root = _data_root()
    p = root / "config.json" if root else None
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p and p.is_file() else {}
    except (OSError, ValueError):
        return {}


def worker_execution(t: dict, cfg: dict) -> dict:
    """D46: resolve global → project → task for the worker, validate against the harness manifest and freeze the
    result on the task (applied argv + records). Raises profiles.Unsupported."""
    import profiles
    model = t.get("model", cfg["model"])
    resolved = profiles.resolve(profiles.layers_for("worker", cfg, _global_config(), {**t}))
    argv, records = profiles.apply(profiles.harness_id(S.worker_command), model, resolved)
    return {"argv": argv, "records": records, "resolved_at": now()}


def principal_execution(cfg: dict) -> tuple[list[str], list[dict]]:
    """D46: the principal's applied execution configuration for the next activation (global → project)."""
    import profiles
    resolved = profiles.resolve(profiles.layers_for("principal", cfg, _global_config()))
    return profiles.apply(profiles.harness_id(S.architect_command), cfg.get("architect_model"), resolved)


def worker_provider(task: dict | None = None) -> str:
    """Provider attribution: the task's integrated harness (D92), else the worker executable's file name (never its
    directory, D54)."""
    _need()
    if task is not None and task.get("harness") in TASK_HARNESSES:
        return task["harness"]
    if task is not None and task.get("transport") == "acp":  # D108: nexus_acp run-log lines (acp normalizer)
        return "acp"
    import profiles
    return "kilo" if profiles.harness_id(S.worker_command) == "kilo" else "stub"


#: D92 (AUTH8): harnesses a task may select with `harness`. Absent means the project's worker command (Kilo, the
#: qualified default team). Codex joins after the owner's ChatGPT login is verified and qualified.
TASK_HARNESSES = ("agy", "codex")


def task_harness(task: dict | None) -> str | None:
    h = (task or {}).get("harness")
    if h is None:
        return None
    if h not in TASK_HARNESSES:
        raise RuntimeError(f"harness {h!r} is not integrated for dispatch (D92); not dispatched")
    return h


def agy_command(cfg: dict) -> list[str]:
    """The verified agy binary: owner-configured `agy_command` (argv prefix), else the newest NEXUS-managed copy under
    ~/.nexus-tools/agy/<version>/ (docs/security/SUPPLY_CHAIN_ANTIGRAVITY_2026-12-06.md)."""
    if cfg.get("agy_command"):
        c = cfg["agy_command"]
        return [str(x) for x in (c if isinstance(c, list) else [c])]
    root = Path.home() / ".nexus-tools" / "agy"
    vers = [d for d in root.iterdir() if (d / "agy.exe").is_file()] if root.is_dir() else []
    if not vers:
        raise RuntimeError("agy is not installed (no ~/.nexus-tools/agy/<version>/agy.exe); not dispatched")
    vers.sort(key=lambda d: tuple(int(x) for x in re.findall(r"\d+", d.name)))
    return [str(vers[-1] / "agy.exe")]


def codex_command(cfg: dict) -> list[str]:
    """The verified Codex CLI: owner-configured `codex_command`, else the newest NEXUS-managed copy under
    ~/.nexus-tools/codex/<version>/ (docs/security/SUPPLY_CHAIN_CODEX_2026-12-06.md)."""
    if cfg.get("codex_command"):
        c = cfg["codex_command"]
        return [str(x) for x in (c if isinstance(c, list) else [c])]
    root = Path.home() / ".nexus-tools" / "codex"
    vers = [d for d in root.iterdir() if (d / "codex.exe").is_file()] if root.is_dir() else []
    if not vers:
        raise RuntimeError("codex is not installed (no ~/.nexus-tools/codex/<version>/codex.exe); not dispatched")
    vers.sort(key=lambda d: tuple(int(x) for x in re.findall(r"\d+", d.name)))
    return [str(vers[-1] / "codex.exe")]


#: D100: folders Codex's MXC sandbox must never let model-run commands read. MXC enforces its own policy (integrity
#: labels such as G21 are not honoured inside it), so every credential and state folder is denied explicitly.
#: Directory names may still be listed; file contents are denied (qualified 2026-12-07). ~/.nexus-tools stays readable:
#: the sandboxed commands run the dedicated Python from it (writes outside the workspace are denied anyway).
CODEX_MXC_DENY = (".codex", ".claude", ".local/share/kilo", ".config/kilo", ".gemini", ".antigravity",
                  "AppData/Roaming/Antigravity", ".dcc", ".nexus-agents", "Documents", "Desktop",
                  "Downloads", "OneDrive", ".ssh", ".aws", ".azure", ".git-credentials")


def codex_mxc_profile() -> str:
    """The `-c` override defining the `nexus` permissions profile: read elsewhere, write only the workspace roots,
    deny every folder in CODEX_MXC_DENY."""
    deny = ", ".join(f'"~/{d}"="deny"' for d in CODEX_MXC_DENY)
    return 'permissions.nexus.filesystem={":root"="read", ":workspace_roots"="write", ' + deny + "}"


def codex_gate(cfg: dict) -> dict:
    """D96 (DEC9 §1), before every Codex attempt, no inference: `codex login status` must classify as the owner's
    ChatGPT sign-in. An API-key login, no login or an unknown state refuses; there is never a paid fallback."""
    import codex_adapter
    env = codex_adapter.child_env(dict(os.environ))

    def run(argv):
        r = subprocess.run([*codex_command(cfg), *argv[1:]], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000)
        return r.returncode, r.stdout, r.stderr
    try:
        st = codex_adapter.auth_status(run)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"codex: auth_unverified ({type(exc).__name__}); not dispatched") from None
    if st.get("route") != "chatgpt" or st.get("refusal"):
        raise RuntimeError(f"codex: {st.get('refusal') or 'route_' + str(st.get('route'))}; not dispatched (DEC9 §1)")
    return {"route": "chatgpt", "checked": now()}


def agy_gate(cfg: dict, tid: str | None = None) -> dict:
    """D92/AUTH8 §1, before every agy attempt and without inference: `agy usage` must show remaining included quota
    in the verified shape, and agy's own auth record must show the personal consumer route with no Cloud quota
    project. Any doubt refuses (the dispatch fails with the reason; nothing billed can start)."""
    import agy_adapter
    import secrets
    env = agy_adapter.child_env(dict(os.environ))
    # agy writes its auth record to its log, not to stderr: point the log at a private file for this one call, read
    # only authMethod/quotaProject from it, and delete it at once (it also names the account).
    log = STATE / f".agy-gate-{secrets.token_hex(6)}.log"
    try:
        r = subprocess.run([*agy_command(cfg), "--log-file", str(log), "usage"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=120, stdin=subprocess.DEVNULL,
                           creationflags=0x08000000)
        evidence = r.stderr + "\n" + (log.read_text(encoding="utf-8", errors="replace") if log.exists() else "")
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"agy: entitlement_unverified ({type(exc).__name__})") from None
    finally:
        unlink_retry(log)
    why = agy_adapter.entitlement_check(lambda _a: (r.returncode, r.stdout)) or agy_adapter.auth_evidence_refusal(evidence)
    if not why:  # D94 (DEC9 §2): keep a reserve of the owner's included weekly quota
        remaining = agy_adapter._usage_remaining(r.stdout)
        reserve = float(cfg.get("agy_min_remaining_pct", 50))
        if remaining is not None and remaining < reserve:
            why = f"quota_reserve ({remaining:g}% remaining, reserve {reserve:g}%)"
    if why:
        raise RuntimeError(f"agy: {why}; not dispatched (AUTH8 §1)")
    return {"usage": r.stdout.strip()[:200], "checked": now()}


def registry_events(old: dict, new: dict) -> list[dict]:
    """task.created / task.transition events for every difference between two registry versions."""
    out = []
    for tid, t in new.items():
        o = old.get(tid)
        if o is None:
            out.append(_ev("task.created", {"state": t.get("state"), "branch": t.get("branch"),
                                            "worktree": t.get("worktree"), "depends_on": t.get("depends_on", []),
                                            "attempts": t.get("attempts", 0), "by": ACTOR["by"]},
                           task_id=tid, idempotency_key=f"created:{tid}"))
        elif o.get("state") != t.get("state"):
            hist = t.get("history") or []
            out.append(_ev("task.transition", {"from_state": o.get("state"), "to_state": t.get("state"),
                                               "by": ACTOR["by"], "attempts": t.get("attempts", 0)},
                           task_id=tid, attempt=t.get("attempts") or None,
                           idempotency_key=f"tr:{tid}:{o.get('state')}>{t.get('state')}:{len(hist)}",
                           content=hist[-1][:2000] if hist else None))
    return out


# ---------------------------------------------------------------- events (exactly once per id)
def emit(kind: str, task_id: str, *, once: tuple[str, str] | None = None, **data) -> str:
    """Write a legacy event. `once=(stamp, tag)` makes it exactly-once (A08/D86): the id is deterministic
    (`<stamp>-<task>-<kind>-<tag>`, stamp from the run's own end time) and created exclusively, so re-processing the
    same completion after a supervisor crash finds it and writes nothing (no loss: the create is atomic)."""
    _need()
    EVENTS.mkdir(parents=True, exist_ok=True)
    if once is not None:
        eid = f"{once[0]}-{task_id}-{kind}-{once[1]}"
        body = json.dumps({"id": eid, "kind": kind, "task": task_id, "time": now(), "acked": False, **data}, indent=2)
        if not create_exclusive(EVENTS / f"{eid}.json", body):
            return eid
        if S.event_store:
            record(lambda: [_legacy_event(eid, kind, task_id, data)])
        return eid
    seq = len(list(EVENTS.glob(f"*-{task_id}-*.json"))) + 1
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S')
    for _ in range(1000):  # concurrent emitters (threads, processes) can compute the same id: take the next seq
        eid = f"{stamp}-{task_id}-{kind}-{seq}"
        body = json.dumps({"id": eid, "kind": kind, "task": task_id, "time": now(), "acked": False, **data}, indent=2)
        if create_exclusive(EVENTS / f"{eid}.json", body):
            break
        seq += 1
    else:
        raise RuntimeError(f"could not allocate an event id for {kind}/{task_id}")
    if S.event_store:
        record(lambda: [_legacy_event(eid, kind, task_id, data)])
    return eid


def _legacy_event(eid: str, kind: str, task_id: str, data: dict) -> dict:
    """Mirror of a legacy event file (delivery queue) into the store; worker-written text goes to content."""
    payload = {k: v for k, v in data.items() if k != "done" and (
        v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and len(v) <= 500))}
    att = data.get("attempt")
    done = data.get("done")
    return _ev(f"legacy.{kind}", payload, task_id=None if task_id in PSEUDO_TASKS else task_id,
               attempt=att if isinstance(att, int) and att > 0 else None, idempotency_key=f"legacy:{eid}",
               content=json.dumps(done, ensure_ascii=False)[:60000] if isinstance(done, dict) else None)


def pending_events() -> list[dict]:
    _need()
    out = []
    for p in sorted(EVENTS.glob("*.json")):
        try:
            ev = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:  # an empty remnant written by an older runtime killed mid-write: never block the tick
            continue
        if not ev.get("acked"):
            out.append(ev)
    return out


def ack(ids: list[str]) -> None:
    _need()
    for p in EVENTS.glob("*.json"):
        ev = json.loads(p.read_text(encoding="utf-8"))
        if ev["id"] in ids or ids == ["all"]:
            ev["acked"] = True
            ev["acked_at"] = now()
            p.write_text(json.dumps(ev, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- locks: architect lease + lane locks
def lease_read() -> dict | None:
    """The lease, tolerating a concurrent atomic replace: on Windows a reader that opens the file while it is being
    replaced gets a sharing violation, and an older writer could leave it briefly empty (D115; dcc-auto gate flake)."""
    _need()
    for i in range(40):
        if not LEASE.exists():
            return None
        try:
            return json.loads(LEASE.read_text(encoding="utf-8"))
        except (PermissionError, ValueError):
            if i == 39:
                raise
            time.sleep(0.05)
    return None


def lease_free(cfg: dict) -> bool:
    ls = lease_read()
    if not ls:
        return True
    if not alive(ls.get("pid", 0), ls.get("pid_start")):
        return True
    if ls.get("mode") == "interactive":
        return False  # an open interactive session keeps authority; it is woken by wait-event
    beat = ls.get("heartbeat_epoch", 0)
    return time.time() - beat > cfg["lease_stale_seconds"]


def lease_acquire(holder: str, pid: int, mode: str) -> None:
    cfg = config()
    cur = lease_read()
    if cur and cur.get("holder") != holder and not lease_free(cfg):
        raise SystemExit(f"lease held by {cur.get('holder')} (pid {cur.get('pid')}); refusing")
    write_json_atomic(LEASE, {"holder": holder, "pid": pid, "pid_start": proc_start(pid), "mode": mode,
                              "acquired": now(), "heartbeat_epoch": time.time()})


def _ticket(package: str) -> str:
    return f"{re.sub(r'[^A-Za-z0-9_.-]', '_', package)}.json"


def _lane_queue_admits(package: str, lock: Path) -> bool:
    """FIFO fairness: refresh the caller's ticket; admit only the oldest live waiter.

    A package that releases and immediately re-requests gets a fresh ticket behind everyone already waiting,
    so a long benchmark campaign cannot starve other work. Tickets not refreshed for
    `lane_queue_stale_seconds` (default 10 minutes) are stale.
    """
    _need()
    qdir = lock.parent / (lock.stem + ".queue")
    qdir.mkdir(parents=True, exist_ok=True)
    mine = qdir / _ticket(package)
    nowt = time.time()
    try:
        first = json.loads(mine.read_text(encoding="utf-8")).get("first", nowt)
    except (OSError, ValueError):
        first = nowt
    mine.write_text(json.dumps({"package": package, "first": first, "last": nowt}), encoding="utf-8")
    oldest = (first, package)
    for ticket in qdir.glob("*.json"):
        try:
            data = json.loads(ticket.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if nowt - float(data.get("last", 0)) > S.lane_queue_stale_seconds:
            ticket.unlink(missing_ok=True)
            continue
        oldest = min(oldest, (float(data.get("first", nowt)), str(data.get("package"))))
    return oldest[1] == package


def _lane_queue_done(package: str, lock: Path) -> None:
    qdir = lock.parent / (lock.stem + ".queue")
    (qdir / _ticket(package)).unlink(missing_ok=True)


def heavy_acquire(package: str, summary: str, pid: int, lock: Path | None = None) -> bool:
    lock = lock or lane_file("heavy")
    lock.parent.mkdir(parents=True, exist_ok=True)
    root = _data_root()
    if root is not None:  # D144: no project heavy job while a host-wide gate or promotion holds the host lane
        import hostlane
        if hostlane.holder(root):
            return False
    if not _lane_queue_admits(package, lock):
        return False
    if not create_exclusive(lock, f"{package} {now()} {summary}\npid={pid} pid_start={proc_start(pid)}\n"):
        return False
    _lane_queue_done(package, lock)
    return True


def heavy_state(lock: Path | None = None) -> str:
    lock = lock or lane_file("heavy")
    if not lock.exists():
        return "free"
    txt = lock.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"pid=(\d+) pid_start=(\w+)", txt)
    age_h = (time.time() - lock.stat().st_mtime) / 3600
    if m:
        live = alive(int(m.group(1)), None if m.group(2) == "None" else int(m.group(2)))
        return f"held ({'pid alive' if live else 'pid gone'}, {age_h:.1f} h): {txt.splitlines()[0]}"
    return f"held (no pid, {age_h:.1f} h): {txt.splitlines()[0]}"


def clear_orphan_heavy_lock(tasks: dict) -> None:
    for lock in (HEAVY, NATIVE_LOCK):
        _clear_orphan_lock(tasks, lock)


def _clear_orphan_lock(tasks: dict, lock: Path) -> None:
    """Release a lane lock left by a package whose worker run has ended and whose recorded pid is gone."""
    if not lock.exists():
        return
    txt = lock.read_text(encoding="utf-8", errors="replace")
    owner = txt.split(" ", 1)[0]
    t = tasks.get(owner)
    if t is None or t.get("state") == "RUNNING":
        return  # not a supervised package (architect/manual) or still running
    m = re.search(r"pid=(\d+) pid_start=(\w+)", txt)
    if m and alive(int(m.group(1)), None if m.group(2) == "None" else int(m.group(2))):
        return
    lock.unlink(missing_ok=True)
    emit("heavy_lock_released", owner, reason="owner task not running and recorded pid gone", lock=txt[:200])


def cargo_target_dir() -> str:
    """Shared worker target dir, rotated away from any dir an orphaned process holds (janitor report)."""
    _need()
    import janitor
    bad = {d.lower() for d in janitor.poisoned_dirs(STATE / "janitor.json")}
    prefix = S.cargo_target_prefix
    for n in range(0, 20):
        name = prefix if n == 0 else f"{prefix}-{n + 1}"
        cand = (ROOT / name).as_posix()
        if cand.lower() not in bad:
            return cand
    return (ROOT / f"{prefix}-{int(time.time())}").as_posix()


def close_native(package: str) -> None:
    """Gracefully close every registered native instance of a package whose worker run ended."""
    try:
        import native
        for path, rec in native.records():
            if rec["package"] != package or rec.get("closed"):
                continue
            result = native.graceful_close(rec["pid"], pid_start=rec.get("pid_start"))
            if result in native.CLOSED_OK:
                rec["closed"] = now()
            rec["close"] = result
            path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
            if result != "already_exited":
                emit("native_closed_after_worker", package, pid=rec["pid"], result=result)
    except Exception as exc:  # noqa: BLE001
        emit("supervisor_error", "NATIVE", error=str(exc)[:300])


_SWEPT: set[str] = set()


def sweep_unregistered_apps() -> None:
    """App windows from build output that are unregistered and have no live worker/architect ancestor."""
    _need()
    patterns = [p.lower() for p in S.native.get("app_exe_name_patterns") or []]
    if not patterns:
        return  # sweep disabled until the installation names its app executables
    import janitor
    import native
    registered = {rec["pid"] for _p, rec in native.records() if not rec.get("closed")}
    parents = janitor.snapshot()
    for pid in parents:
        info = janitor.info(pid)
        if not info or not janitor.owned(info["path"]):
            continue
        name = info["path"].rsplit("/", 1)[-1].lower()
        if not any(p in name for p in patterns):
            continue  # app executables only (tests are janitor's business)
        if pid in registered or session_ancestor(pid) != pid:
            continue  # registered, or still owned by a live worker/architect session
        if time.time() - info["created"] < float(S.native.get("abandoned_min_age_s", 1800)):
            continue
        key = f"{pid}:{int(info['created'])}"
        if key in _SWEPT:
            continue  # handled once; never retried
        _SWEPT.add(key)
        if not native.tree_windows(pid):
            continue  # window-less: nothing to close gracefully; the janitor reports it once
        result = native.graceful_close(pid)
        emit("native_abandoned_closed", "NATIVE", pid=pid, path=info["path"],
             age_min=round((time.time() - info["created"]) / 60), webview_children=native.webview_children(pid)
             if result != "closed" else None, result=result)


# ---------------------------------------------------------------- worker launch
# SILENT (D93): background processes get a HIDDEN console of their own (CREATE_NO_WINDOW), never none at all.
# With DETACHED_PROCESS a process has no console, CREATE_NO_WINDOW is ignored, and every console program it starts
# without flags (git, cmd, PowerShell, probes) opens a new VISIBLE window. A hidden console is inherited by all
# descendants instead. NEW_PROCESS_GROUP and the new console keep the process independent of its parent's console
# (Ctrl+C and console close do not propagate); job ownership and integrity are unchanged.
CREATE_NO_WINDOW = 0x08000000
DETACHED = CREATE_NO_WINDOW | 0x00000200 | 0x01000000  # hidden console | NEW_PROCESS_GROUP | BREAKAWAY_FROM_JOB

# Session-identity variables a Claude Code session exports to its tool processes. A supervisor started from
# inside such a session must not hand them to its workers or headless architect: the child would look like a
# nested session of the owner's IDE session (and receive its messaging token). DECISIONS D13.
PARENT_SESSION_VARS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_ENTRYPOINT",
                       "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
                       "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING",
                       "CLAUDE_CODE_ENABLE_TASKS", "CLAUDE_AGENT_SDK_VERSION", "CLAUDE_PID", "CLAUDE_EFFORT")


def child_env(base: dict | None = None) -> dict:
    """Environment for every process the supervisor starts: the caller's, minus parent-session identity."""
    env = dict(os.environ if base is None else base)
    for k in PARENT_SESSION_VARS:
        env.pop(k, None)
    return env


# D72 (review G4): workers get an allowlisted environment, not the supervisor's. Provider credentials are passed only
# for the worker's own route; session tokens of other harnesses (e.g. CLAUDE_CODE_*) never reach a worker.
WORKER_ENV_EXACT = frozenset({
    "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "USERPROFILE", "USERNAME", "USERDOMAIN",
    "HOMEDRIVE", "HOMEPATH", "HOME", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
    "PROGRAMW6432", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PUBLIC", "ALLUSERSPROFILE",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL", "PROCESSOR_REVISION",
    "OS", "COMPUTERNAME", "SYSTEMDRIVE", "DRIVERDATA", "PSMODULEPATH", "LANG", "TERM", "TZ", "PROMPT", "SHELL"})
WORKER_ENV_PREFIXES = ("GIT_", "CARGO_", "RUSTUP_", "NODE_", "NPM_CONFIG_", "PYTHON", "VIRTUAL_ENV", "JAVA_", "DOTNET_",
                       "MSYS", "LC_", "KILO_", "DCC_", "ADCC_", "BUN_", "UV_", "PIP_", "CHROME_", "WEBVIEW2_")
ROUTE_CREDENTIALS = {"deepseek": ("DEEPSEEK_API_KEY",),  # provider -> env names the harness needs for that route
                     # D194: key slots for OpenRouter and Google; the routes stay refused until the owner adds the
                     # provider to allowed_worker_providers (owner authority, D14 billing decision)
                     "openrouter": ("OPENROUTER_API_KEY",),
                     "google": ("GOOGLE_GENERATIVE_AI_API_KEY", "GEMINI_API_KEY")}


def worker_env(base: dict, model: str | None, cfg: dict | None = None) -> tuple[dict, list[str]]:
    """(allowlisted environment, names dropped). Names only are ever recorded, never values."""
    extra = {k.upper() for k in ((cfg or {}).get("worker_env_allow") or [])}
    prov = (model or "").split("/", 1)[0] if "/" in (model or "") else ""
    creds = {k.upper() for k in ROUTE_CREDENTIALS.get(prov, ())}
    out, dropped = {}, []
    for k, v in base.items():
        u = k.upper()
        if u in WORKER_ENV_EXACT or u.startswith(WORKER_ENV_PREFIXES) or u in extra or u in creds:
            out[k] = v
        else:
            dropped.append(k)
    return out, sorted(dropped)


def route_credentials(env: dict, model: str | None) -> list[str]:
    """D123 (APPCTL): a key the owner saved in the app (credstore, DPAPI) for this worker's provider route is set in
    the worker's environment for this run only, overriding an inherited value. Returns the variable names (never the
    values). Without a saved key the existing behaviour (inherited variable or the harness's own sign-in) is kept."""
    prov = (model or "").split("/", 1)[0] if "/" in (model or "") else ""
    names = ROUTE_CREDENTIALS.get(prov, ())
    root = _data_root()
    if not names or root is None:
        return []
    import credstore
    try:
        secret = credstore.get_secret(root, prov)
    except (OSError, ValueError):
        return []
    if not secret:
        return []
    for n in names:
        env[n] = secret
    return list(names)


def scope_violations(task: dict) -> list[str]:
    """D72 (review G3): files the worker changed (committed since base + uncommitted) outside its write_scope.
    DETECTION after the run, not prevention (prevention needs an OS boundary, track T1)."""
    import fnmatch
    import scope as scope_mod
    patterns = [scope_mod.normalize_pattern(p) for p in task.get("write_scope") or []]
    if (not (patterns or task.get("project_guards_copied")) or not task.get("worktree")
            or not Path(task["worktree"]).exists()):
        return []
    base = task.get("base") or S.base_branch

    def git(*a):
        r = subprocess.run(["git", "-C", task["worktree"], *a], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=0x08000000)
        return r.stdout if r.returncode == 0 else ""
    files = set(l.strip() for l in git("diff", "--name-only", f"{base}...HEAD").splitlines() if l.strip())
    copied = [scope_mod.normalize_pattern(c) for c in task.get("project_guards_copied") or []]
    is_copied = lambda nf: any(nf == c or nf.startswith(c.rstrip("/") + "/") for c in copied)
    for l in git("status", "--porcelain", "-z", "-uall").split("\0"):  # -uall: untracked files one by one
        if len(l) > 3:
            if l[:2] == "??" and is_copied(scope_mod.normalize_pattern(l[3:].strip())):
                continue  # the copied guard itself, untracked as intended (D153)
            files.add(l[3:].strip())
    out = [f for f in sorted(files) if is_copied(scope_mod.normalize_pattern(f))]  # RESUME 5: never committed
    for f in sorted(files) if patterns else []:  # without a write scope only the copied-guard rule applies
        if f in out:
            continue
        nf = scope_mod.normalize_pattern(f)
        ok = any(fnmatch.fnmatchcase(nf, p) if any(c in p for c in "*?[") else (nf == p or nf.startswith(p.rstrip("/") + "/"))
                 for p in patterns)
        if not ok and not nf.startswith("reports/"):  # completion reports are part of the done-file protocol
            out.append(f)
    return out


def reachable(hostport: str, timeout: float = 3.0) -> bool:
    """D105: one TCP connect to `host:port` (or to the HTTPS proxy when one is configured). Called only after a
    failure or while something already waits for the network, never on a schedule of its own."""
    import socket
    from urllib.parse import urlparse
    host, _, port = hostport.rpartition(":")
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        u = urlparse(proxy if "://" in proxy else "http://" + proxy)
        host, port = u.hostname or host, str(u.port or 8080)
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return True
    except (OSError, ValueError):
        return False


def probe_host_for(task: dict, cfg: dict) -> str | None:
    """The host a worker's provider is reached at (D105), or None when NEXUS has none for it (then the old
    behaviour applies unchanged)."""
    hosts = cfg.get("network_probe_hosts") or {}
    if task.get("harness") == "codex":
        return hosts.get("codex")
    if task.get("harness"):
        return None
    model = str(task.get("model") or cfg.get("model") or "")
    return hosts.get(model.split("/", 1)[0]) if "/" in model else None


NOT_YET = object()


def read_done_file(path: Path):
    """D103 (R13C defect 2): a worker's done file, tolerant of a partial write. Returns the parsed object, None when
    absent or permanently malformed (older than 10 s: the attempt finishes without a done file and history says so),
    or NOT_YET while a fresh file is still unreadable. Never raises, so one bad file cannot abort every tick."""
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        try:
            if time.time() - path.stat().st_mtime < 10:
                return NOT_YET
        except OSError:
            return NOT_YET
        return None


def terminate_orphan_worker(pid: int, start) -> bool:
    """D101: end the process tree of a worker whose runner died, after re-checking its identity (pid + creation time),
    so a reused pid is never touched. Returns whether the worker is gone afterwards."""
    if not alive(pid, start):
        return True
    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    subprocess.run([str(taskkill), "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=60,
                   creationflags=CREATE_NO_WINDOW)
    for _ in range(50):
        if not alive(pid, start):
            return True
        time.sleep(0.1)
    return False


def spawn_detached(args: list[str], cwd: Path, env: dict | None = None) -> subprocess.Popen:
    env = child_env(env)
    try:
        return subprocess.Popen(args, cwd=str(cwd), creationflags=DETACHED, close_fds=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=env)
    except OSError:  # job without breakaway permission
        return subprocess.Popen(args, cwd=str(cwd), creationflags=CREATE_NO_WINDOW | 0x00000200,
                                close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=env)


PERSONAL_FOLDERS = ("documents", "desktop", "downloads", "pictures", "videos", "music")


def worktree_refusal(path) -> str | None:
    """D118 (R18A R1): a worker's working directory must be an absolute folder that is not a broad root (drive, UNC
    share, X:/Users, a profile root) and not inside a protected user tree (OneDrive*, personal folders). Every
    harness inherits this value as its cwd (and ACP as its confinement root), so a malformed task can never make the
    supervisor's own directory, the profile or a drive the agent's workspace. Returns a refusal or None."""
    if not isinstance(path, str) or not path.strip():
        return "worktree_not_confined: empty worktree"
    p = Path(path)
    if not p.is_absolute() or not p.drive:
        return f"worktree_not_confined: {path!r} is not an absolute path"
    s = str(p.resolve(strict=False)).replace("\\", "/").rstrip("/").lower()
    if re.fullmatch(r"[a-z]:", s) or re.fullmatch(r"//[^/]+(/[^/]+)?", s):
        return "worktree_not_confined: a drive or share root"
    m = re.fullmatch(r"[a-z]:/users(?:/([^/]+)(?:/([^/]+).*)?)?", s)
    if m and (m.group(1) is None or m.group(2) is None):
        return "worktree_not_confined: the Users folder or a profile root"
    if m and (m.group(2).startswith("onedrive") or m.group(2) in PERSONAL_FOLDERS):
        return "worktree_not_confined: inside a OneDrive or personal user folder"
    home = str(Path.home().resolve()).replace("\\", "/").rstrip("/").lower()
    if s == home:
        return "worktree_not_confined: the profile root"
    return None


def ensure_worktree(task: dict) -> None:
    _need()
    why = worktree_refusal(task.get("worktree"))
    if why:
        raise RuntimeError(why)
    wt = Path(task["worktree"])
    if wt.exists():
        return
    if S.repo is None:
        raise RuntimeError("configuration key 'repo' is not set; cannot create worktrees")
    repo = S.repo
    br = task["branch"]
    exists = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", br],
                            capture_output=True).returncode == 0
    cmd = ["git", "-C", str(repo), "worktree", "add", str(wt), br] if exists else \
          ["git", "-C", str(repo), "worktree", "add", "-b", br, str(wt), task.get("base") or S.base_branch]
    subprocess.run(cmd, check=True, capture_output=True)
    link_worktree_dirs(wt)


#: GUARDS (D153): a target repository's own project-level guards and agent rules. Kilo loads `.kilo/plugin/*.js`,
#: `kilo.jsonc`/`kilo.json`, `AGENTS.md`/`CLAUDE.md` from the session's repository; Claude Code reads
#: `.claude/settings.json` hooks. NEXUS isolates only the owner's GLOBAL Kilo config (D151); these always apply.
PROJECT_GUARD_PATHS = (".kilo", "kilo.jsonc", "kilo.json", "AGENTS.md", "CLAUDE.md", ".claude/settings.json")


def mirror_project_guards(dest: Path) -> tuple[list[str], list[str]]:
    """GUARDS (D153): a worker runs in a fresh checkout or clone, which holds only COMMITTED files, so an uncommitted or
    gitignored project guard of the target repository would be silently bypassed. Copy each one that exists in the
    repository's main checkout and is missing in `dest` (files inside a tracked `.kilo` folder too); never overwrite
    the checkout's own (committed) version. A guard that cannot be placed refuses dispatch (fail closed). Returns
    (guard paths present in `dest`, files copied). RESUME 5: a copied guard is never committed by a worker: in a Low
    clone (its own repository) it is listed in .git/info/exclude; everywhere the scope check flags it in a diff."""
    import shutil
    present, copied = [], []
    src_root = Path(S.main_checkout)
    for rel in PROJECT_GUARD_PATHS:
        src, dst = src_root / rel, Path(dest) / rel
        if not src.exists():
            if dst.exists():
                present.append(rel)
            continue
        try:
            if src.is_dir():
                for f in src.rglob("*"):
                    t = dst / f.relative_to(src)
                    if f.is_file() and not t.exists():
                        t.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(f, t)
                        copied.append(t.relative_to(dest).as_posix())
            elif not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                copied.append(rel)
        except OSError as exc:
            raise RuntimeError(f"project_guard_not_applied: the target repository's {rel} could not be placed in the "
                               f"worker's checkout ({type(exc).__name__}); not dispatched (D153)") from exc
        if not dst.exists():
            raise RuntimeError(f"project_guard_not_applied: {rel} missing in the worker's checkout; not dispatched")
        present.append(rel)
    gitdir = Path(dest) / ".git"
    if copied and gitdir.is_dir():  # a Low clone is its own repository: its exclude file is its own
        ex = gitdir / "info" / "exclude"
        ex.parent.mkdir(parents=True, exist_ok=True)
        have = ex.read_text(encoding="utf-8").splitlines() if ex.exists() else []
        add = [f"/{c}" for c in copied if f"/{c}" not in have]
        if add:
            ex.write_text("\n".join(have + ["# NEXUS (D153): the target repository's uncommitted guards"] + add) + "\n",
                          encoding="utf-8")
    return present, copied


def link_worktree_dirs(wt: Path) -> None:
    """Junction configured directories (e.g. a dependency folder) from the main checkout into a new worktree."""
    for rel in S.worktree_links:
        target = wt / rel
        src = S.main_checkout / rel
        if target.parent.is_dir() and not target.exists() and src.is_dir():
            subprocess.run([os.environ.get("ComSpec", "C:/Windows/System32/cmd.exe"), "/c", "mklink", "/J",
                            str(target), str(src)], capture_output=True)


class GlobalCapReached(Exception):
    """All cross-project worker slots are taken (D40); the task stays dispatchable."""


def record_test_receipts(tid: str, t: dict, done: dict, cfg: dict) -> None:
    """D41: test runs a worker reports in its done file become `test.result` events, provenance
    `provider_reported` (the worker's claim; the principal re-runs tests before accepting, D8)."""
    tests = done.get("tests") if isinstance(done, dict) else None
    if not S.event_store or not isinstance(tests, list):
        return
    att = t.get("attempts") or 1

    def build():
        out = []
        for i, r in enumerate(tests[:20]):
            if not isinstance(r, dict) or not isinstance(r.get("command"), str):
                continue
            payload = {"command": r["command"][:300], "exit_code": r.get("exit_code") if isinstance(r.get("exit_code"), int) else None,
                       "head": done.get("head") if isinstance(done.get("head"), str) else None}
            for k in ("passed", "failed", "skipped", "errors"):
                if isinstance(r.get(k), int) and not isinstance(r.get(k), bool) and r[k] >= 0:
                    payload[k] = r[k]
            out.append(_ev("test.result", payload, task_id=tid, attempt=att, run_id=f"{tid}-{att}", source="supervisor",
                           actor_role="worker", provenance="provider_reported", provider=worker_provider(t),
                           idempotency_key=f"test:{tid}-{att}:{i}"))
        return out
    record(build)


def _data_root() -> Path | None:
    v = os.environ.get("DCC_DATA_ROOT")
    return Path(v) if v else None


def acquire_global_slot(tag: str) -> Path | None:
    """D40: cross-project worker cap. `<data root>/config.json` `global_max_workers` (0/absent = unlimited). Slots
    are numbered files created exclusively, so two supervisors cannot both take the last one; a slot whose runner
    is gone (pid + creation time) or that was never filled within 60 s is reclaimed. Returns the slot path, a
    sentinel path for "unlimited", or None when all slots are taken."""
    root = _data_root()
    if root is None:
        return Path("unlimited")
    try:
        cap = int(json.loads((root / "config.json").read_text(encoding="utf-8")).get("global_max_workers") or 0)
    except (OSError, ValueError):
        cap = 0
    if cap <= 0:
        return Path("unlimited")
    d = root / "slots"
    d.mkdir(parents=True, exist_ok=True)
    for i in range(cap):
        p = d / f"slot-{i}.json"
        for _ in range(2):
            try:
                fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    cur = json.loads(p.read_text(encoding="utf-8"))
                    stale = (cur.get("pid") and not alive(cur["pid"], cur.get("pid_start"))) or \
                        (not cur.get("pid") and time.time() - p.stat().st_mtime > 60)
                except (OSError, ValueError):
                    stale = time.time() - p.stat().st_mtime > 60 if p.exists() else True
                if stale:
                    unlink_retry(p)
                    continue
                break
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"tag": tag, "pid": None, "since": now()}, f)
            return p
    return None


def emit_dispatched(tid: str, task: dict) -> None:
    """D120 (A08): `dispatched` is exactly-once per attempt. Its id derives from the dispatch intent persisted before
    the spawn (attempt and started_epoch), so the normal path and every crash-recovery path that finds the runner
    started emit the same event once (a hard kill between the spawn and the emit lost it: crash-injection C5)."""
    attempt = int(task.get("attempts") or 0)
    stamp = datetime.fromtimestamp(float(task.get("started_epoch") or time.time())).strftime("%Y%m%dT%H%M%S")
    emit("dispatched", tid, once=(stamp, f"a{attempt}"),  # same id format and ordering as other events
         attempt=attempt, worktree=task.get("worktree"))


def launch(task: dict, cfg: dict, persist=None) -> None:
    tid = task["id"]
    attempt = task.get("attempts", 0) + 1
    if str(task.get("model", cfg["model"])).startswith("<"):
        raise RuntimeError("worker model is a placeholder; set runtime.model in the configuration")
    harness = task_harness(task)
    why_route = worker_route_refusal(task.get("model", cfg["model"]), cfg, harness, task.get("transport"))
    if why_route:  # T3: every attempt rechecks the route, not only the first dispatch
        raise RuntimeError(why_route)
    if harness == "agy":  # D92: entitlement and personal route, every attempt; stops at quota exhaustion
        if tid not in (cfg.get("agy_task_allowlist") or []):  # D94: the owner authorizes agy per assignment
            raise RuntimeError(f"agy: not_authorized_for_task ({tid} is not in agy_task_allowlist); not dispatched")
        if security_profile(cfg) != RESTRICTED_WORKERS and cfg.get("agy_mode0_allowed") is not True:
            # D122 (PERMIT, R18A R5): Antigravity has no NEXUS filesystem boundary at Medium (no path-boundary plugin,
            # no ACP policy, no sandbox). It runs only under restricted-workers unless the owner sets the
            # owner-authority key `agy_mode0_allowed: true` in the installation file.
            raise RuntimeError("agy: agy_requires_restricted_workers (no filesystem boundary at Medium; the owner may "
                               "set agy_mode0_allowed in the installation file); not dispatched")
        task["agy_gate"] = agy_gate(cfg, tid)
    if harness == "codex":  # D96: owner authorizes Codex per assignment; ChatGPT route checked every attempt
        if tid not in (cfg.get("codex_task_allowlist") or []):
            raise RuntimeError(f"codex: not_authorized_for_task ({tid} is not in codex_task_allowlist); not dispatched")
        task["codex_gate"] = codex_gate(cfg)
    route = (cfg.get("auth_route") or {}).get("kilo")
    if route and worker_provider(task) == "kilo":  # D25: refuse before a billed call can happen
        import authroute
        v = authroute.check({"kilo": route}, {"kilo_model": task.get("model", cfg["model"])})
        if v["status"] != authroute.OK:
            raise RuntimeError(f"auth route {v['status']}: {'; '.join(v['reasons'])[:300]}")
    slot = acquire_global_slot(f"{project_id()}:{tid}-{attempt}")
    if slot is None:
        raise GlobalCapReached()
    try:
        ensure_worktree(task)
        if security_profile(cfg) == RESTRICTED_WORKERS:  # D73: workers at Low in their own clone
            task["agent_dir"] = str(ensure_agent_clone(task, cfg))
            (Path(task["agent_dir"]) / "done.json").unlink(missing_ok=True)
            task["project_guards"], task["project_guards_copied"] = mirror_project_guards(
                Path(task["agent_dir"]) / "repo")
        else:
            task.pop("agent_dir", None)
            task["project_guards"], task["project_guards_copied"] = mirror_project_guards(Path(task["worktree"]))
    except BaseException:
        if slot.name != "unlimited":
            unlink_retry(slot)
        raise
    (DONE / f"{tid}.json").unlink(missing_ok=True)
    prompt_file = Path(task["prompt_file"]) if not task.get("continue_prompt_file") else Path(task["continue_prompt_file"])
    run_rec = RUNS / f"{tid}-{attempt}.json"
    log = LOGS / f"{tid}-{attempt}.jsonl"
    env = dict(os.environ)
    if slot.name != "unlimited":
        env["ADCC_SLOT"] = str(slot)
    # A08/D86: persist the dispatch intent BEFORE spawning. A supervisor killed between spawn and the end-of-tick save
    # would otherwise see the task as READY again and start a second runner for the same work. After a restart a
    # pending dispatch is resolved from the runner's own run record (adopt a live runner, or requeue if none started).
    prev = {k: task.get(k) for k in ("state", "attempts", "run_record", "started", "started_epoch")}
    task.update(state="RUNNING", attempts=attempt, runner_pid=0, runner_start=None, run_record=str(run_rec),
                started=now(), started_epoch=time.time(), dispatch_pending=True)
    probe = provider_model_receipt(task.get("model") or config().get("model"))
    if probe:
        task["provider_model"] = probe  # D193: which build answered the alias (DeepSeek's fingerprint), in the receipt
    if persist is not None:
        persist()
    try:
        p = spawn_detached([PY, str(Path(__file__)), "_runworker", tid, str(attempt), str(prompt_file),
                            str(run_rec), str(log)], Path(task["worktree"]), env)
    except BaseException:
        if slot.name != "unlimited":
            unlink_retry(slot)
        task.update(prev)
        task.pop("dispatch_pending", None)
        if persist is not None:
            persist()
        raise
    if slot.name != "unlimited":
        slot.write_text(json.dumps({"tag": f"{project_id()}:{tid}-{attempt}", "pid": p.pid,
                                    "pid_start": proc_start(p.pid), "since": now()}), encoding="utf-8")
    task.update(state="RUNNING", attempts=attempt, runner_pid=p.pid, runner_start=proc_start(p.pid),
                run_record=str(run_rec))
    task.pop("dispatch_pending", None)
    task.pop("continue_prompt_file", None)
    history(task, f"dispatched attempt {attempt} runner pid {p.pid}")
    emit_dispatched(tid, task)
    if S.event_store:
        model = task.get("model", cfg["model"])
        record(lambda: [_ev("task.dispatched", {"attempt": attempt, "branch": task.get("branch"),
                                                "worktree": task["worktree"], "base": task.get("base")},
                            task_id=tid, attempt=attempt, run_id=f"{tid}-{attempt}", provider=worker_provider(task),
                            model=model, actor_role="worker", idempotency_key=f"dispatched:{tid}-{attempt}")])


def monitor_owned_run(tid: str, proc, job, log: Path, cfg: dict) -> tuple[int | None, str | None]:
    """Wait for a worker run while enforcing owner cancellation, the wall-clock limit and inactivity (D34).
    Returns (exit_code, reason it was ended by DCC or None). Only the owned job is ever terminated."""
    timeout = float(cfg.get("task_timeout_seconds") or 0)
    stall_s = float(cfg.get("stall_seconds") or 0)
    stall_cpu = float(cfg.get("stall_cpu_seconds", 2.0))
    flag = STATE / f"CANCEL-{tid}"
    start = time.time()
    last_size, last_cpu, last_activity = -1, 0.0, start
    while True:
        try:
            return proc.wait(timeout=1.0), None
        except subprocess.TimeoutExpired:
            pass
        try:  # N6/D80: pin members and validated escapees while the run is live
            job.track()
        except Exception:  # noqa: BLE001 - tracking never stops the monitor
            pass
        reason = None
        if flag.exists():
            reason = "cancelled"
        elif timeout and time.time() - start > timeout:
            reason = "timeout"
        elif stall_s:
            size = log.stat().st_size if log.exists() else 0
            cpu = job.accounting().get("cpu_seconds") or 0.0
            if size != last_size or cpu - last_cpu >= stall_cpu:  # output grew or the tree did real CPU work
                last_size, last_cpu, last_activity = size, cpu, time.time()
            elif time.time() - last_activity > stall_s:
                reason = "stalled"
                emit("worker_stalled", tid, idle_seconds=round(time.time() - last_activity),
                     cpu_seconds=round(cpu, 1), log_bytes=size)
        if reason is None:
            continue
        mech = "job object (owned process tree)"
        if not job.owned:
            cancel_state(tid, "unresolved", mech, reason=reason, detail="process tree not owned; not terminated")
            flag.unlink(missing_ok=True)
            return proc.wait(), None  # never terminate what DCC does not own; the run ends by itself
        job.terminate()
        try:
            code = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            cancel_state(tid, "unresolved", mech, reason=reason, detail="process did not exit within 30 s")
            return proc.wait(), reason
        cancel_state(tid, "locally_terminated", mech, reason=reason, exit_code=code,
                     active_processes=job.accounting().get("active_processes"),
                     remote="unknown: a local exit does not prove the provider stopped work or billing")
        flag.unlink(missing_ok=True)
        return code, reason


STANDING_RULES_MARK = "## NEXUS standing rules"
STANDING_RULES = (
    f"\n\n{STANDING_RULES_MARK}\n"
    "- **A refusal means stop, never reroute.** If any guard, hook, plugin or permission refuses an action (NEXUS's or "
    "this repository's own), stop that line of work and report the refusal in your report and done file. Never try "
    "another tool, a script, an encoded or split path, a copy or any other route around it.\n"
    "- **This repository's own rules apply.** Its `AGENTS.md`/`CLAUDE.md`, `.kilo/` guards and `kilo.jsonc` bind you "
    "in addition to these rules; where they are stricter, follow them.\n")


def with_standing_rules(text: str) -> str:
    """GUARDS (D153): every worker prompt carries the NEXUS standing rules, whatever preamble the project was
    registered with (existing projects' rendered preambles predate them)."""
    return text if STANDING_RULES_MARK in text else text.rstrip() + STANDING_RULES


def runworker(tid: str, attempt: str, prompt_file: str, run_rec: str, log: str) -> None:
    """Detached runner: one worker CLI run, then a run record with the exit code. Session id from json events."""
    cfg = config()
    tasks = load_tasks()
    task = tasks[tid]
    text = with_standing_rules(Path(prompt_file).read_text(encoding="utf-8"))
    if security_profile(cfg) == RESTRICTED_WORKERS:
        text = mode1_prompt(text, task, agents_root(cfg) / tid)
    marker = GUARD_LOADED
    guard_before = marker.stat().st_mtime if marker and marker.exists() else 0
    ad = None  # restricted-workers (D73): decided from OWNER config here, never from the (possibly not yet saved) task
    if security_profile(cfg) == RESTRICTED_WORKERS:
        ad = agents_root(cfg) / tid
        if not (ad / "repo").is_dir():
            raise RuntimeError(f"restricted-workers: agent clone {ad / 'repo'} missing; refusing to run weaker (D73)")
    workdir = str(ad / "repo") if ad else task["worktree"]
    why = worktree_refusal(workdir)
    if why:  # D118: the runner never starts an agent in an unconfined directory (checked again here: tasks.json)
        raise RuntimeError(why)
    harness = task_harness(task)
    if harness == "agy":  # D92: verified binary, stream-json, useG1Credits:false per session, no forbidden flags
        text = agy_prompt(text, tid, Path(workdir))
        import agy_adapter
        model = task.get("model", "")
        args = agy_adapter.build_argv(model, agy_adapter._embedded_effort(model) or "medium",
                                      mode=cfg.get("agy_mode", "auto"),
                                      print_timeout_s=int(min(cfg["task_timeout_seconds"], 86_400)) if cfg.get("task_timeout_seconds", 0) > 0 else 86_400,
                                      prompt=text)  # 0 = no NEXUS timeout: agy's maximum; NEXUS still watches stalls
        args = [*agy_command(cfg), *args[1:]]
    elif harness == "codex":  # D96: exec --json, workspace-write sandbox, account default model, prompt on stdin
        text = agy_prompt(text, tid, Path(workdir))
        import codex_adapter
        model = task.get("model") or "default"
        args = codex_adapter.build_argv("placeholder" if model == "default" else model, "medium", workdir)
        if model == "default":  # omit -m: the account's own default model, never a guessed id
            i = args.index("-m")
            del args[i:i + 2]
        sandbox = cfg.get("codex_sandbox", "workspace-write")  # D97 (CODEXSEC): owner key, never silently changed
        if sandbox not in ("workspace-write", "danger-full-access", "read-only", "mxc"):
            raise RuntimeError(f"codex_sandbox {sandbox!r} is not a Codex sandbox mode")
        if sandbox == "danger-full-access" and security_profile(cfg) != RESTRICTED_WORKERS:
            # CODEXSEC: no unrestricted Codex at Medium. Without Codex's own sandbox, only an independently enforced
            # NEXUS profile (Low integrity, agent clone, broker, safe integration) may stand in for it.
            raise RuntimeError("codex_sandbox danger-full-access is refused outside restricted-workers (Low); "
                               "not dispatched (CODEXSEC)")
        if sandbox == "mxc":  # D100: Codex's own no-admin Windows backend, selected strictly, with the NEXUS profile
            i = args.index("--sandbox")
            del args[i:i + 2]
            args[1:1] = ["-c", 'windows.sandbox="mxc"', "-c", codex_mxc_profile(), "-c", 'default_permissions="nexus"']
        else:
            args[args.index("--sandbox") + 1] = sandbox
        args[1:1] = ["-c", "approval_policy=never"]  # non-interactive exec: nobody can answer an approval prompt
        args = [*codex_command(cfg), *args[1:]]
    else:
        args = [*S.worker_command, "run", "--format", "json", "--dir", workdir, "-m",
                task.get("model", cfg["model"]), "--title", f"{tid} #{attempt}"]
        args += [str(a) for a in (task.get("execution_applied") or {}).get("argv") or []]  # D46, frozen at dispatch
        if task.get("kilo_config") and cfg.get("local_lean_agent", False):
            import localroute
            args += ["--agent", localroute.LEAN_AGENT]  # D68: explicit, so a global default_agent can never take over
        if task.get("session_id") and task.get("resume_session", True) and int(attempt) > 1:
            args += ["-s", task["session_id"]]
        args.append(text)
    rec = {"task": tid, "attempt": int(attempt), "start": now(), "start_epoch": time.time(), "pid": os.getpid(),
           "pid_start": proc_start(os.getpid())}  # A08: lets a restarted supervisor adopt this runner
    write_json_atomic(Path(run_rec), rec)  # D109: readers never see a torn run record
    with open(log, "w", encoding="utf-8") as out:
        env, dropped_env = worker_env(child_env(), task.get("model", cfg["model"]), cfg)  # D72 (G4)
        env["PATH"] = os.pathsep.join(S.extra_path + [env.get("PATH", "")])
        if cfg.get("agent_python"):  # D104: a project that adopted the dedicated Python (D83) gives it to every worker
            import agentpython      # first on PATH, with its test site; other projects keep their own interpreter
            rt = agentpython.current(cfg)
            if rt is not None:
                env["PATH"] = os.pathsep.join([str(rt), env["PATH"]])
                env.update(agentpython.runtime_env(cfg))
                rec["worker_python"] = str(rt / "python.exe")
        rec["env_dropped_names"] = dropped_env
        injected = route_credentials(env, task.get("model", cfg["model"]))  # D123: names only in the record
        if injected:
            rec["credentials_injected"] = injected
        if S.set_cargo_target_dir:
            env["CARGO_TARGET_DIR"] = cargo_target_dir()
        if task.get("kilo_config"):  # D61: local model: NEXUS-owned Kilo config, only the local provider enabled
            env["KILO_CONFIG"] = task["kilo_config"]
            isolate_kilo_config_home(env, f"{tid}-{attempt}")  # KILOSCOPE2 (B): never the owner's global config
            if cfg.get("local_lean_agent", False):  # D68: lean agent + no optional plugins (the privacy guard stays)
                env["KILO_DISABLE_DEFAULT_PLUGINS"] = "1"
        elif harness is None and not ad and worker_provider(task) == "kilo":
            import path_boundary  # D114: mode0 cloud workers get the filesystem boundary through a per-run overlay
            ext = None
            if cfg.get("kilo_external_allowlist"):  # D119 (R18A R2): owner opt-in after a live qualification
                ext = path_boundary.external_allowlist(
                    DONE / f"{tid}.json", [HEAVY, NATIVE_LOCK], Path(__file__).resolve().parent,
                    Path(S.privacy_guard_script).parent if S.privacy_guard_script else None,
                    Path(PY).resolve().parent, env.get("TEMP"))
            # KILOSCOPE2 (B): a complete NEXUS-owned config (the global one is no longer loaded): explicit
            # permissions with the deny list, only the task's provider, the boundary plugin, the D119 allowlist
            kpath = Path(run_rec).with_suffix(".kilo-boundary.json")
            kpath.write_text(json.dumps(mode0_kilo_config(task.get("model", cfg["model"]), ext), indent=2),
                             encoding="utf-8")
            env["KILO_CONFIG"] = str(kpath)
            isolate_kilo_config_home(env, f"{tid}-{attempt}")
            rec["path_boundary"] = path_boundary.plugin_url()
            rec["external_allowlist"] = bool(ext)
        if harness == "agy":
            import agy_adapter
            env = agy_adapter.child_env(env)  # no Gemini key, no ADC, no Cloud project; auto-update off
        if harness == "codex":
            import codex_adapter
            env = codex_adapter.child_env(env)  # no OPENAI_API_KEY / CODEX_API_KEY / OPENAI_BASE_URL
        if S.export_task_env and ad:  # Low agents get no path into the supervisor's state
            env.update(ADCC_TASK_ID=tid, ADCC_ATTEMPT=str(attempt), ADCC_DONE_FILE=str(ad / "done.json"))
        elif S.export_task_env:  # addition to the original harness: lets non-LLM workers find their done file
            env.update(ADCC_TASK_ID=tid, ADCC_ATTEMPT=str(attempt), ADCC_STATE_DIR=str(STATE),
                       ADCC_DONE_FILE=str(DONE / f"{tid}.json"))
        if (harness in ("agy", "codex") or task.get("transport") == "acp") and S.export_task_env:  # D92/D96/D111
            env["ADCC_DONE_FILE"] = str(Path(workdir) / AGY_DONE_NAME)
        stdin_f = None
        if harness == "codex":  # D96: `codex exec ... -` reads the prompt from stdin, never from argv
            prompt_in = RUNS / f"{tid}-{attempt}.prompt.md"
            prompt_in.write_text(text, encoding="utf-8")
            stdin_f = open(prompt_in, "rb")
        import protected_lists  # D152: the owner's protected-locations lists reach the worker as salted hashes only
        prot = (ad / "nexus-protected.json") if ad else RUNS / f"{tid}-{attempt}.protected.json"
        if protected_lists.write_for_run(prot, _data_root()) is not None:
            env["NEXUS_PROTECTED_FILE"] = str(prot)
            rec["protected_file"] = str(prot)
        import ownedjob
        job = ownedjob.OwnedJob()
        guard = None
        if ad:
            import lowil
            guard = lowil.MsysNamespaceGuard(owner_msys_dlls(cfg))  # N5: fails closed before any Low start
            env = low_worker_env(env, ad)
            if task.get("kilo_config"):  # local route (D61): the config lives in labelled state; give Low a copy
                local_cfg = ad / "kilo-local.json"
                local_cfg.write_bytes(Path(task["kilo_config"]).read_bytes())
                env["KILO_CONFIG"] = str(local_cfg)
            elif harness is None:
                kdir = ad / "xdg" / "config" / "kilo"
                kdir.mkdir(parents=True, exist_ok=True)
                owner_global_rules(kdir)  # RESUME C: the owner's general agent rules, nothing else global
                (kdir / "kilo.jsonc").write_text(json.dumps(mode1_kilo_config(task.get("model", cfg["model"])),
                                                            indent=2), encoding="utf-8")
            import broker
            audit_log = []
            brk = broker.Broker(job.handle, f"worker:{tid}", WORKER_BROKER_VERBS, worker_broker_handler(tid, attempt, rec),
                                lambda r: audit_log.append(r) if len(audit_log) < 200 else None).start()
            env["ADCC_BROKER_PIPE"] = brk.name
            env["ADCC_BROKER_CLIENT"] = str(Path(__file__).resolve().parent / "broker.ps1")
            rec["security_profile"] = RESTRICTED_WORKERS
            rec["msys_guarded"] = guard.names
            proc = job.spawn_low([lowil.resolve_exe(args[0]), *args[1:]], cwd=workdir, env=env, stdout=out,
                                 stdin=stdin_f)
        elif task.get("transport") == "acp":
            text = agy_prompt(text, tid, Path(workdir))  # D111: the done file lives in the workspace (edits allowed)
            out.close()  # the ACP runner appends {"nexus_acp": event} lines to the run log itself (D95 §5)
            acp_out = run_acp_task(tid, attempt, task, text, job, env, Path(log), cfg, rec, run_rec)
            proc, code, ended_by = acp_out
        else:
            proc = job.spawn(args, cwd=task["worktree"], stdin=stdin_f or subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, env=env)
        if task.get("transport") != "acp":
            rec.update(worker_pid=proc.pid, worker_start=proc_start(proc.pid), job_owned=job.owned)
            write_json_atomic(Path(run_rec), rec)  # D109: readers never see a torn run record
            code, ended_by = monitor_owned_run(tid, proc, job, Path(log), cfg)
        rec.update(job.accounting())
        try:  # N6/D80: escapees still alive at run end are recorded (normal end terminates nothing)
            rec["escaped_alive_at_end"] = job.track()["escaped_alive"]
        except Exception:  # noqa: BLE001
            pass
        if ended_by:
            rec["terminated_reason"] = ended_by
        if harness in ("agy", "codex") or task.get("transport") == "acp":
            collect_workspace_done(tid, Path(workdir), ad)
        if stdin_f is not None:
            stdin_f.close()
        job.close()
        if guard:
            brk.close()
            release_heavy_of(tid)  # a Low worker's lane never outlives its run
            rec["broker_audit"] = audit_log
            guard.close()
    session = rec.get("acp_session_id")  # D108: an ACP turn reports its session directly
    try:
        if session is None:
            with open(log, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = re.search(r'"sessionID"\s*:\s*"([^"]+)"', line)
                    if m:
                        session = m.group(1)
                        break
    except OSError:
        pass
    if os.environ.get("ADCC_SLOT"):
        unlink_retry(Path(os.environ["ADCC_SLOT"]))  # D40: free the cross-project slot
    import credit  # D148: a provider's "no credit" error in this run's own output (error lines only)
    rec.update(end=now(), end_epoch=time.time(), exit_code=code, session_id=session,
               guard_loaded_advanced=(marker.stat().st_mtime if marker and marker.exists() else 0) > guard_before,
               provider_refusal=credit.scan_log(log) if code not in (0, None) else None)
    write_json_atomic(Path(run_rec), rec)  # D109: readers never see a torn run record


def acp_kilo_config(model: str) -> dict:
    """D95 §1/D108: the NEXUS-owned Kilo configuration for an ACP run. `kilo acp` has no `-m`, so the model is pinned
    here: only the task's authorized provider is enabled, the model and small model are the task's, MCP is empty, and
    edits and commands are `ask`, so every one reaches the NEXUS permission policy (acp_policy)."""
    out = mode1_kilo_config(model)
    perm = dict(out["permission"])
    perm.update(edit="ask", bash="ask", external_directory="deny", task="deny")
    out["permission"] = perm
    return out


def run_acp_task(tid: str, attempt: str, task: dict, text: str, job, env: dict, log: Path, cfg: dict, rec: dict,
                 run_rec: str):
    """D108: one ACP worker turn. The agent (`kilo acp`) starts inside the task's owned job with pipes; the turn runs
    in a thread (acp_runner) while this thread applies the usual D34 monitor (owner cancel, wall clock, stall) to
    the agent process. Returns (proc, exit_code, ended_by). Exit code 0 only for a completed turn without error."""
    import threading
    import acp_policy
    import acp_runner
    kcfg = RUNS / f"{tid}-{attempt}.kilo-acp.json"
    kcfg.write_text(json.dumps(acp_kilo_config(task.get("model", cfg["model"])), indent=2), encoding="utf-8")
    env = dict(env, KILO_CONFIG=str(kcfg), KILO_DISABLE_AUTOUPDATE="1")
    isolate_kilo_config_home(env, f"{tid}-{attempt}")  # KILOSCOPE2 (B): never the owner's global Kilo config
    err = open(RUNS / f"{tid}-{attempt}.acp-stderr.log", "w", encoding="utf-8")
    holder: dict = {}

    def launcher(argv, cwd):
        p = job.spawn(argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, env=env)
        holder["proc"] = p
        return p
    audit: list[dict] = []
    why = worktree_refusal(task.get("worktree"))
    if why or not Path(task["worktree"]).is_dir():  # D118 (R18A R4): never let a fallback cwd become the policy root
        raise RuntimeError(why or "worktree_not_confined: the ACP workspace does not exist")
    policy = acp_policy.workspace_policy(task["worktree"], lambda r: audit.append(r) if len(audit) < 500 else None,
                                         session_cwd_default=True)  # D111: session cwd = the workspace
    cancel = threading.Event()
    resume = task.get("session_id") if int(attempt) > 1 and task.get("resume_session", True) else None
    timeout = float(cfg.get("task_timeout_seconds") or 0) or None
    box: dict = {}

    def turn():
        box["r"] = acp_runner.run_acp_worker(launcher, [*S.worker_command, "acp"], task["worktree"], text, None,
                                             cancel, timeout, resume, log_path=str(log), permission_policy=policy)
    th = threading.Thread(target=turn, name=f"acp-{tid}", daemon=True)
    th.start()
    for _ in range(600):  # the agent is started by the turn; wait for its process (or an early failure)
        if "proc" in holder or not th.is_alive():
            break
        time.sleep(0.05)
    proc = holder.get("proc")
    code, ended_by = None, None
    if proc is not None:
        rec.update(worker_pid=proc.pid, worker_start=proc_start(proc.pid), job_owned=job.owned, transport="acp")
        write_json_atomic(Path(run_rec), rec)  # D109: readers never see a torn run record
        if (STATE / f"CANCEL-{tid}").exists():
            cancel.set()
        code, ended_by = monitor_owned_run(tid, proc, job, log, cfg)
        if ended_by:
            cancel.set()
    th.join(timeout=30)
    err.close()
    r = box.get("r") or {"error": "ACP turn did not finish"}
    rec.update(acp_session_id=r.get("session_id"), acp_stop_reason=r.get("stop_reason"), acp_error=r.get("error"),
               acp_cancelled=bool(r.get("cancelled")), acp_permission_audit=audit[:200])
    ok = not r.get("error") and r.get("stop_reason") not in (None, "cancelled", "refusal")
    return proc, (0 if ok and not ended_by else (code if code not in (None, 0) else 1)), ended_by


AGY_DONE_NAME = ".nexus-done.json"


def agy_prompt(text: str, tid: str, workdir: Path) -> str:
    """D92: the preamble names the supervisor's done file (<state>/done/<id>.json), which lies outside agy's workspace;
    a workspace-confined agent rightly does not write there (seen in the first real AGQ1 run). Point it at the
    workspace done file instead, which the runner collects (`collect_workspace_done`)."""
    target = str(workdir / AGY_DONE_NAME)
    done = DONE / f"{tid}.json"
    for form in {str(done), str(done).replace("\\", "/"), done.as_posix()}:
        text = text.replace(form, target.replace("\\", "/"))
    return text


def collect_workspace_done(tid: str, workdir: Path, ad: Path | None) -> bool:
    """D92: a harness confined to its workspace writes the done file there; move it to where the supervisor reads it
    (the agent folder for restricted workers, validated by read_agent_done; else <state>/done) and remove it from the
    worktree so it is never integrated. Bounded size; the content stays untrusted worker output."""
    p = workdir / AGY_DONE_NAME
    if not p.is_file():
        return False
    data = p.read_bytes()[:1_000_000]
    target = (ad / "done.json") if ad else (DONE / f"{tid}.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    p.unlink(missing_ok=True)
    return True


def branch_head(task: dict) -> str | None:
    r = subprocess.run(["git", "-C", task["worktree"], "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def dirty(task: dict) -> int:
    r = subprocess.run(["git", "-C", task["worktree"], "status", "--porcelain"], capture_output=True, text=True)
    return len([x for x in r.stdout.splitlines() if x.strip()])


# ---------------------------------------------------------------- supervisor tick
def process_commands(tasks: dict) -> None:
    """Execute accepted owner commands in order (D35). Caller holds state.lock; the caller saves the registry."""
    st = event_store()
    if st is None or st.version() < 2:
        return
    import commands
    for cmd in st.commands(("accepted",)):
        cid, kind = cmd["command_id"], cmd["kind"]
        who = cmd.get("issued_by")
        st.set_command_state(cid, "executing", None, [_command_event(cid, kind, "executing", who)])
        try:
            errs = commands.validate(kind, cmd["args"])
            final, result = ("rejected", {"error": "; ".join(errs)}) if errs else commands.execute(
                sys.modules[__name__], cmd, tasks)
        except Exception as exc:  # noqa: BLE001 - recorded, never retried silently
            final, result = "failed", {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        if final == "succeeded":
            save_tasks(tasks)  # A08/D86: the effect is durable before success is recorded (a crash in between is
            #                    recovered as "interrupted; outcome unknown", never as a success that was lost)
        st.set_command_state(cid, final, result, [_command_event(cid, kind, final, who)])
        emit("command_" + final, "OWNER", command_id=cid, command_kind=kind)


# ---------------------------------------------------------------- goals (D53, G1)
def _goal_event(goal_id: str, state: str, **extra) -> dict:
    return _ev("goal.state", {"goal_id": goal_id, "state": state, **extra}, source="supervisor",
               actor_role="supervisor", provenance="supervisor_measured", correlation_id=goal_id)


def _criterion_event(goal_id: str, criterion_id: str, state: str, evidence: dict | None) -> dict:
    return _ev("goal.criterion", {"goal_id": goal_id, "criterion_id": criterion_id, "state": state,
                                  "evidence": evidence}, source="supervisor", actor_role="supervisor",
               provenance="supervisor_measured", correlation_id=goal_id)


def _visual_event(kind: str, payload: dict, command_id: str) -> dict:
    return _ev(kind, payload, source="supervisor", actor_role="supervisor", provenance="supervisor_measured",
               correlation_id=command_id)


def _task_revision(tasks: dict, package: str | None) -> str | None:
    """Source revision of the build an instance runs, only where it is attributable: the HEAD of the worktree of the
    task that launched it. Otherwise None ("unknown") — a main-checkout HEAD would be a guess about how the binary
    was built (found in the native qualification, D58)."""
    t = tasks.get(package or "")
    if not (t and t.get("worktree") and Path(t["worktree"]).exists()):
        return None
    r = subprocess.run(["git", "-C", str(t["worktree"]), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                       text=True, creationflags=0x08000000)
    return r.stdout.strip() or None


def execute_visual_command(cmd: dict, tasks: dict) -> tuple[str, dict]:
    """D58 visual feedback (W3). Capture is scoped to windows of live instances this project's native lane launched;
    feedback is owner-authored and reaches the principal through the normal owner-message path."""
    import capture
    kind, a, cid = cmd["kind"], cmd["args"], cmd["command_id"]
    if a.get("task") and a["task"] not in tasks:
        return "rejected", {"error": f"unknown task {a['task']}"}
    if kind == "visual_capture":
        cfg = config()
        if capture.usage_mb(STATE) > cfg.get("visual_max_mb", 2048):
            return "rejected", {"error": f"visual store exceeds visual_max_mb ({cfg.get('visual_max_mb', 2048)} MB)"}
        import native
        recs = [r for _, r in native.records()]
        found = capture.scoped_windows(recs, alive, native.descendants, native.windows_of, native.window_class,
                                       set(S.native.get("app_window_classes") or []), a.get("instance"))
        if not found:
            return "rejected", {"error": "no capturable window: only live instances launched by this project's native "
                                         "lane (native.py launch) can be captured",
                                "instances": [f"{r.get('package')}-{r.get('pid')}" for r in recs if not r.get("closed")]}
        made, refused = [], []
        for rec, hwnd, owner_pid in found[:8]:
            try:
                w, h, rgb, title = capture.grab(hwnd)
            except capture.CaptureError as exc:
                refused.append({"instance": f"{rec['package']}-{rec['pid']}", "error": str(exc)})
                continue
            meta = capture.store(STATE, w, h, rgb, {
                "source": "native_capture", "project": project_id(), "package": rec.get("package"),
                "instance_pid": rec.get("pid"), "window_pid": owner_pid, "window_title": title[:300],
                "task": a.get("task") or (rec.get("package") if rec.get("package") in tasks else None),
                "source_revision": _task_revision(tasks, rec.get("package")), "label": a.get("label"),
                "command_id": cid, "trust": "owner_capture; window title untrusted"})
            record(lambda m=meta: [_visual_event("visual.captured", {k: m[k] for k in (
                "capture_id", "package", "instance_pid", "task", "source_revision", "width", "height", "sha256")}, cid)])
            made.append(meta["capture_id"])
        if not made:
            return "failed", {"error": "every capture was refused", "refused": refused}
        return "succeeded", {"captures": made, "refused": refused}
    rec = capture.load_meta(STATE, a["capture"])
    if rec is None:
        return "rejected", {"error": f"unknown capture {a['capture']}"}
    if kind == "visual_feedback":
        before = None
        if a.get("compare_to"):
            before = capture.load_meta(STATE, a["compare_to"])
            if before is None:
                return "rejected", {"error": f"unknown capture {a['compare_to']}"}
        name, digest = capture.annotate(STATE, rec, a["annotations"])
        text = capture.feedback_text(STATE, rec, name, a["annotations"], a.get("note"), a.get("task"), before)
        mid = deliver_owner_text(text, "message", cid)
        rec["feedback"] = (rec.get("feedback") or []) + [{
            "n": len(rec.get("feedback") or []) + 1, "annotated": name, "sha256": digest, "message_id": mid,
            "annotations": a["annotations"], "note": a.get("note"), "task": a.get("task"),
            "compare_to": a.get("compare_to"), "command_id": cid, "created_utc": now()}]
        if a.get("task") and not rec.get("task"):
            rec["task"] = a["task"]
        capture.write_meta(STATE, rec)
        record(lambda: [_visual_event("visual.feedback", {"capture_id": rec["capture_id"], "message_id": mid,
                                                          "annotated": name, "annotations": len(a["annotations"]),
                                                          "task": a.get("task") or rec.get("task")}, cid)])
        return "succeeded", {"capture": rec["capture_id"], "annotated": name, "message_id": mid,
                             "delivery": "queued for the principal"}
    rec["review"] = {"decision": a["decision"], "note": a.get("note"), "at": now(), "command_id": cid}
    capture.write_meta(STATE, rec)
    record(lambda: [_visual_event("visual.review", {"capture_id": rec["capture_id"], "decision": a["decision"],
                                                    "task": rec.get("task")}, cid)])
    return "succeeded", {"capture": rec["capture_id"], "decision": a["decision"]}


PRINCIPAL_MODEL_RE = re.compile(r"^(opus|sonnet|haiku|claude-[a-z0-9.-]{3,60})$")


def principal_route_refusal(cfg: dict) -> str | None:
    """T3: checked at every principal activation (new or resumed session). With the Claude Code harness the model
    must be a Claude alias or claude-* id; an unidentified principal harness (test stubs) is not checked."""
    import profiles
    model = str(cfg.get("architect_model") or "")
    if profiles.harness_id(S.architect_command) == "claude-code" and not PRINCIPAL_MODEL_RE.match(model):
        return (f"principal model {model!r} is not a Claude model; the principal runs only on the subscription "
                "route (D25/T3); activation refused")
    return None


def execute_team_command(cmd: dict) -> tuple[str, dict]:
    """D62 Team Builder. set_model: the principal stays on the Claude subscription route (Claude model aliases/ids
    only; D25/D14); a worker model must use a provider in `allowed_worker_providers` (local providers never bill) and
    is validated against the harness manifest. set_capacity: worker caps. Never changes effort (REC §2 defaults hold;
    effort is set_execution) and applies to work dispatched from now on."""
    import localroute
    import profiles
    kind, a = cmd["kind"], cmd["args"]
    cfg = config()
    data = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    if kind == "set_model":
        role, model = a["role"], a["model"]
        if role == "principal":
            if not PRINCIPAL_MODEL_RE.match(model):
                return "rejected", {"error": "the principal runs on the Claude subscription route: use a Claude model "
                                             "alias (opus, sonnet, haiku) or a claude-* id"}
            key, command = "architect_model", S.architect_command
        else:
            prov = model.split("/", 1)[0] if "/" in model else ""
            allowed = list(cfg.get("allowed_worker_providers") or [])
            if prov not in allowed:
                return "rejected", {"error": f"provider {prov or '(none)'!r} is not an authorized worker route "
                                             f"(allowed: {', '.join(allowed)}); adding one needs the owner's billing "
                                             "authorization (D14)"}
            key, command = "model", S.worker_command
        try:  # the current effort override must remain valid for the new model (never translated, D46)
            role_ex = (cfg.get("execution") or {}).get(role) or {}
            if role_ex.get("reasoning_effort"):
                profiles.apply(profiles.harness_id(command), model, {"reasoning_effort": {
                    "value": role_ex["reasoning_effort"], "level": "project", "origin": "owner"}})
        except profiles.Unsupported as exc:
            return "rejected", {"error": f"{exc}; reset the effort to Model default first"}
        previous = cfg.get(key)
        data[key] = model
        write_json_atomic(CONFIG, data)
        out = {"role": role, "model": model, "previous": previous,
               "applies": "from the next principal activation" if role == "principal"
               else "to tasks dispatched from now on (running work keeps its model)"}
        if role == "worker" and localroute.is_local(model):
            out["local"] = "dispatch waits until the local runtime serves this model (D61); no cloud fallback"
        return "succeeded", out
    changed = {}
    for k in ("max_workers", "local_max_workers"):
        if k in a:
            changed[k] = {"from": cfg.get(k), "to": a[k]}
            data[k] = a[k]
    write_json_atomic(CONFIG, data)
    return "succeeded", {"changed": changed, "applies": "from the next scheduling tick; running work is unaffected"}


def execute_goal_command(cmd: dict) -> tuple[str, dict]:
    """Owner goal commands (D53). Runs inside the supervisor tick (single writer); never completes a goal."""
    import store as st_mod
    st = event_store()
    a, kind, who = cmd["args"], cmd["kind"], cmd.get("issued_by") or "owner"
    try:
        if kind == "goal_create":
            merged_before = [c["spec"]["task"] for c in a["criteria"] if c.get("kind") == "task_merged"
                             and load_tasks().get(c["spec"]["task"], {}).get("state") == "MERGED"]
            if merged_before:  # D88: evidence that predates the goal would satisfy it falsely (id collision found live)
                return "rejected", {"error": f"task(s) {', '.join(merged_before)} were merged before this goal existed; "
                                             "name new task ids for task_merged criteria"}
            goal = {"goal_id": a["goal_id"], "level": a["level"], "parent_id": a.get("parent"), "title": a["title"],
                    "outcome": a["outcome"], "priority": a.get("priority", 50), "limits": a.get("limits") or {},
                    "responsible": a.get("responsible", "principal"),
                    "spec": {"mandate": a["mandate"]} if a.get("mandate") else {}}  # GL7: linked, not merged
            g = st.create_goal(goal, a["criteria"], a.get("depends_on") or [], who,
                               events_for=lambda row: [_goal_event(row["goal_id"], "active", created_by=who,
                                                                   level=row["level"])])
            return "succeeded", {"goal": g["goal_id"], "state": g["state"], "criteria": len(g["criteria"])}
        gid = a["goal"]
        if kind == "goal_edit":
            fields = {k: a[k] for k in ("title", "outcome", "priority", "limits") if k in a}
            g = st.edit_goal(gid, fields, a["version"], [_goal_event(gid, "edited", fields=sorted(fields), by=who)])
            return "succeeded", {"goal": gid, "version": g["version"]}
        if kind == "goal_review":
            g = st.goal(gid)
            c = next((x for x in (g or {}).get("criteria", []) if x["criterion_id"] == a["criterion"]), None)
            if c is None or c["kind"] != "owner_review":
                return "rejected", {"error": "no owner_review criterion with that id on this goal"}
            state = "satisfied" if a["decision"] == "accept" else "failed"
            ev = {"decision": a["decision"], "note": a.get("note"), "by": who}
            st.set_criterion(c["criterion_id"], state, ev, [_criterion_event(gid, c["criterion_id"], state, ev)])
            if state == "failed" and g["state"] == "complete":
                st.set_goal_state(gid, "active", events=[_goal_event(gid, "active", reason="owner rejected review")])
            return "succeeded", {"goal": gid, "criterion": c["criterion_id"], "state": state}
        target = {"goal_pause": "paused", "goal_resume": "active", "goal_cancel": "cancelled"}[kind]
        g = st.set_goal_state(gid, target, a.get("reason"), [_goal_event(gid, target, by=who, reason=a.get("reason"))])
        stopped = cancel_verifications(g, f"goal {target} by {who}") if target in ("paused", "cancelled") else []
        return "succeeded", {"goal": gid, "state": g["state"], "verifications_cancelled": len(stopped)}
    except st_mod.StoreError as exc:
        return "rejected", {"error": str(exc)}


def _branch_merged(task: dict) -> tuple[bool, str]:
    """Evidence that a task's branch is contained in its base (git ancestry in the integration checkout)."""
    branch, base = task.get("branch"), task.get("base") or S.base_branch
    if not branch:
        return False, "task has no branch"
    r = subprocess.run(["git", "-C", str(S.main_checkout), "merge-base", "--is-ancestor", branch, base],
                       capture_output=True, text=True, creationflags=0x08000000)
    return r.returncode == 0, f"git merge-base --is-ancestor {branch} {base} -> exit {r.returncode}"


def autonomy_paused() -> dict | None:
    """D139 (H1DIR §4): the owner's "Pause all autonomy" switch, one file in the NEXUS data root shared by every
    project's supervisor. While it exists no principal is woken, nothing is dispatched and no goal continues, for every
    project; running work finishes (or is cancelled through owned cancellation). Unreadable = paused (fail closed)."""
    root = _data_root()
    if root is None:
        return None
    f = root / "autonomy-paused.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8")) or {"paused": True}
    except (OSError, ValueError):
        return {"paused": True, "reason": "unreadable switch file (fail closed)"}


def maybe_continue_goals(cfg: dict) -> None:
    """D53 G3: when the operation would otherwise stop with an active goal unmet, wake the principal through the
    normal trigger path — at most one goal per tick, only when nothing is in flight or pending, after a cooldown,
    within limits, and never more than `goal_no_progress_limit` times without measurable progress (then the goal is
    blocked with a reason for the owner). Never changes effort, model, provider or spending."""
    if not cfg.get("goal_continuation") or not cfg["auto_architect"] or not lease_free(cfg):
        return
    if (STATE / "PAUSE").exists() or (STATE / "AUTH_HOLD").exists() or autonomy_paused():
        return
    if [e for e in pending_events() if e["kind"] in TRIGGER_KINDS]:
        return  # the principal will wake anyway; never a competing instruction
    if any(t.get("state") in ("RUNNING", "READY", "RETRY_WAIT", "WORKER_DONE", "CONTINUE") for t in load_tasks().values()):
        return  # work is in flight or about to be dispatched/reviewed: the normal lifecycle continues it
    st = event_store()
    if st is None or st.version() < 4:
        return
    marker = st.progress_marker()
    for g in st.goals(("active",)):
        if g["level"] not in ("project", "mission") or all(c["state"] == "satisfied" for c in g["criteria"]):
            continue
        if any((st.goal(d) or {}).get("state") != "complete" for d in g["depends_on"]):
            continue
        rows = st.continuations(g["goal_id"])
        limit = int((g["limits"] or {}).get("max_continuations", cfg.get("goal_max_continuations", 10)))
        if len(rows) >= limit:
            st.set_goal_state(g["goal_id"], "blocked", f"continuation limit {limit} reached",
                              [_goal_event(g["goal_id"], "blocked", reason=f"continuation limit {limit} reached")])
            emit("goal_blocked", "GOALS", goal_id=g["goal_id"], reason="continuation limit")
            continue
        if rows and (datetime.now(timezone.utc) - datetime.fromisoformat(rows[-1]["created_utc"].replace("Z", "+00:00"))
                     ).total_seconds() < cfg.get("goal_continue_cooldown_s", 900):
            continue
        streak = 0
        for r in reversed(rows):
            if r["progress_marker"] != marker:
                break
            streak += 1
        if streak >= int(cfg.get("goal_no_progress_limit", 3)):
            reason = f"no measurable progress after {streak} continuations"
            st.set_goal_state(g["goal_id"], "blocked", reason, [_goal_event(g["goal_id"], "blocked", reason=reason)])
            emit("goal_blocked", "GOALS", goal_id=g["goal_id"], reason=reason)
            continue
        unmet = [{"criterion": c["criterion_id"], "kind": c["kind"], "state": c["state"], "spec": c["spec"]}
                 for c in g["criteria"] if c["state"] != "satisfied"]
        st.add_continuation(g["goal_id"], "idle with unmet criteria", marker,
                            [_goal_event(g["goal_id"], "continued", continuation=len(rows) + 1, unmet=len(unmet))])
        emit("goal_continue", "GOALS", goal_id=g["goal_id"], title=g["title"][:200], outcome=g["outcome"][:500],
             unmet=json.dumps(unmet)[:2000], continuation=len(rows) + 1, limit=limit)
        return  # one goal per tick


def _artifact_present(spec: dict) -> tuple[bool, dict]:
    """D53 G2a: an artifact criterion holds when the file exists on the base branch head (committed, not just on
    disk), optionally with the expected SHA-256 of its content. Read-only git; nothing is executed."""
    import hashlib
    path, base = spec["path"].replace("\\", "/").removeprefix("./"), S.base_branch  # prefix, not characters (.github/...)
    r = subprocess.run(["git", "-C", str(S.main_checkout), "show", f"{base}:{path}"], capture_output=True,
                       creationflags=0x08000000)
    if r.returncode != 0:
        return False, {"path": path, "check": f"not present on {base}"}
    digest = hashlib.sha256(r.stdout).hexdigest()
    want = spec.get("sha256")
    ok = want is None or want.lower() == digest
    return ok, {"path": path, "base": base, "sha256": digest, "check": "present" if ok else "hash differs"}


VERIFY_STATES = ("running", "done")


def _vdir() -> Path:
    d = STATE / "verify"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _base_head() -> str | None:
    r = subprocess.run(["git", "-C", str(S.main_checkout), "rev-parse", S.base_branch], capture_output=True, text=True,
                       creationflags=0x08000000)
    return r.stdout.strip() or None


def verification_spec(name: str, cfg: dict) -> tuple[dict | None, str | None]:
    """The owner's allow-listed verification, validated; (spec, None) or (None, reason). Never from a goal itself."""
    spec = (cfg.get("goal_verifications") or {}).get(name)
    if not isinstance(spec, dict):
        return None, "not in the owner's goal_verifications allow-list"
    argv = spec.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
        return None, "allow-list entry has no valid argv (a list of strings; no shell)"
    t = spec.get("timeout_s", 900)
    if not isinstance(t, int) or not 1 <= t <= 14400:
        return None, "timeout_s must be 1..14400"
    return {"argv": argv, "timeout_s": t, "max_output_kb": int(spec.get("max_output_kb", 64))}, None


def _verification(c: dict, cfg: dict):
    """Schedule or collect one verify_command criterion. Returns (state, evidence) or None (nothing to change)."""
    cid, name = c["criterion_id"], c["spec"]["name"]
    spec, why = verification_spec(name, cfg)
    if spec is None:
        return "failed", {"name": name, "check": why}
    rec_file = _vdir() / f"{cid}.json"
    rec = read_done_file(rec_file)  # D109: the verify runner replaces this file; a mid-write read is transient
    if rec is NOT_YET:
        return None  # look again on the next tick; never abort the tick (2026-12-07 promotion failure)
    head = _base_head()
    if rec and rec.get("state") == "running":
        if alive(rec.get("runner_pid", 0), rec.get("runner_start")):
            return None
        rec = {**rec, "state": "done", "exit_code": None, "ended_by": "runner lost"}
        write_json_atomic(rec_file, rec)
    if rec and rec.get("state") == "done" and rec.get("name") == name:
        ev = {k: rec.get(k) for k in ("name", "exit_code", "ended_by", "duration_s", "head_before", "head_after", "output_tail")}
        if rec.get("head_before") == head:
            ok = rec.get("exit_code") == 0 and rec.get("ended_by") is None and rec.get("head_after") == rec.get("head_before")
            if rec.get("head_after") != rec.get("head_before"):
                ev["check"] = "base head moved during the run; result not attributable — rerun scheduled"
                rec_file.unlink(missing_ok=True)
                return ("stale" if c["state"] == "satisfied" else "pending"), ev
            ev["check"] = "exit 0 on the current base head" if ok else "verification did not pass"
            return ("satisfied" if ok else "failed"), ev
        rec_file.unlink(missing_ok=True)  # the base moved since: the result no longer applies; rerun
        return ("stale" if c["state"] == "satisfied" else c["state"]), {**ev, "check": "base head moved; rerun scheduled"}
    for other in _vdir().glob("*.json"):  # one verification at a time per project (resource bound)
        try:
            o = json.loads(other.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if o.get("state") == "running" and alive(o.get("runner_pid", 0), o.get("runner_start")):
            return None
    p = spawn_detached([PY, str(Path(__file__)), "_runverify", cid, name], S.main_checkout)
    write_json_atomic(rec_file, {"state": "running", "name": name, "criterion": cid, "head_before": head,
                                 "started": now(), "runner_pid": p.pid, "runner_start": proc_start(p.pid)})
    emit("goal_verification_started", "GOALS", criterion=cid, name=name)
    return None


def cancel_verifications(goal: dict, reason: str) -> list[str]:
    """Ask the runners of a goal's running verifications to terminate their owned job (D34 mechanism)."""
    out = []
    for c in goal.get("criteria", []):
        rec_file = _vdir() / f"{c['criterion_id']}.json"
        if rec_file.exists() and json.loads(rec_file.read_text(encoding="utf-8")).get("state") == "running":
            (_vdir() / f"CANCEL-{c['criterion_id']}").write_text(reason, encoding="utf-8")
            out.append(c["criterion_id"])
    return out


# ---------------------------------------------------------------- D115 merge gates (supervisor-owned, SD43)
# A principal should not run a long test suite inside its own activation: it holds the lease, keeps a costly session
# alive, and dies with the activation (2026-12-07: R16A's merge gate died at 16 % in an owner reboot and dcc-auto
# stayed paused; a supervisor-owned request survives as a record and reports `runner lost`). `ORCH gate --task <ID>` asks
# the supervisor to run the project's merge gate through the verification runner instead (detached, owned job,
# bounded, cancellable, at Low in a fresh clone under restricted-workers). The result is bound to the candidate:
# the base head and the integration checkout's tracked-file state are recorded before and after, and any change
# during the run invalidates it. A `gate_finished` event (a principal trigger) carries the verdict.
GATE_PREFIX = "GATE-"
GATE_NAME = "merge_gate"


def gate_spec(cfg: dict) -> tuple[dict | None, str | None]:
    """The owner's `merge_gate` (argv, timeout_s, max_output_kb), else the project's pytest suite on the service
    interpreter. Never from the principal's request."""
    spec = cfg.get(GATE_NAME)
    if spec is None:
        return {"argv": [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"], "timeout_s": 5400,
                "max_output_kb": 64}, None
    return verification_spec(GATE_NAME, {"goal_verifications": {GATE_NAME: spec}})


def gate_env() -> dict:
    """The gate's environment: hermetic against live NEXUS state (D110) and with the service interpreter's test
    site, so the suite runs on the same runtime as the supervisor."""
    env = child_env()
    for k in ("ADCC_ROLE", "ADCC_TASK_ID", "DCC_DATA_ROOT", "ADCC_DATA_ROOT", "DCC_PROJECT_ID", "DCC_RUNTIME",
              "ADCC_CONFIG", "ADCC_SLOT", "ADCC_ATTEMPT", "ADCC_DONE_FILE", "ADCC_STATE_DIR", "ADCC_BROKER_PIPE",
              "ADCC_BROKER_CLIENT", "ADCC_PRIVACY_CONFIG", "KILO_CONFIG"):
        env.pop(k, None)  # a collected test module must never resolve the live installation (D110)
    site = Path(PY).parent.parent / f"{Path(PY).parent.name}-test"
    if site.is_dir():
        env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
    env["NEXUS_IN_HOST_LANE"] = "1"  # D146: the gate runner holds the host heavy lane (D144)
    return env


def _tree_state() -> str:
    """'clean', or a short hash of the tracked-file changes in the integration checkout."""
    r = subprocess.run(["git", "-C", str(S.main_checkout), "status", "--porcelain", "--untracked-files=no"],
                       capture_output=True, text=True, creationflags=0x08000000)
    if r.returncode != 0:
        return "unknown"
    import hashlib
    return "clean" if not r.stdout.strip() else "dirty:" + hashlib.sha256(r.stdout.encode()).hexdigest()[:12]


def request_gate(task: str, note: str = "") -> str:
    """Record a merge-gate request for the current base head (the supervisor starts it on its next tick)."""
    head = _base_head()
    if not head:
        raise RuntimeError("no base head to gate")
    gid = f"{GATE_PREFIX}{head[:12]}"
    (_vdir() / f"{gid}.json").unlink(missing_ok=True)  # a new request always produces a fresh run
    write_json_atomic(_vdir() / f"{gid}.request", {"gate": gid, "task": task, "note": note[:300], "head": head,
                                                   "requested": now()})
    return gid


def _gate_verdict(rec: dict) -> tuple[str, str]:
    if rec.get("ended_by"):
        return "failed", str(rec["ended_by"])[:200]
    if rec.get("head_after") != rec.get("head_before"):
        return "invalidated", "the base head moved during the run; the result is not attributable to the candidate"
    if rec.get("tree_before") != "clean" or rec.get("tree_after") != "clean":
        return "invalidated", (f"the integration checkout had uncommitted tracked changes "
                               f"(before {rec.get('tree_before')}, after {rec.get('tree_after')}); commit, then gate")
    if rec.get("exit_code") != 0:
        return "failed", f"exit code {rec.get('exit_code')}"
    return "passed", "exit 0 on the recorded head with a clean checkout"


def _gate_wait(root: Path, req: Path, r: dict, gid: str, task: str, why: str) -> None:
    """D144 (BUNDLE): a merge gate deferred for the host heavy lane is visible while it waits (`gates/waiting/`, read
    by the app) and gives up after `gate_max_wait_min` (data-root config.json, default 30), reporting why."""
    try:
        limit = float(json.loads((root / "config.json").read_text(encoding="utf-8")).get("gate_max_wait_min", 30))
    except (OSError, ValueError):
        limit = 30.0
    if "deferred_since" not in r:
        r = {**r, "deferred_since": time.time()}
        write_json_atomic(req, r)
    waited = (time.time() - float(r["deferred_since"])) / 60
    wfile = root / "gates" / "waiting" / f"merge-{project_id()}-{gid}.json"
    if waited >= limit:
        wfile.unlink(missing_ok=True)
        emit("gate_finished", task, gate=gid, verdict="gave_up", head_before=r.get("head"), note=r.get("note"),
             reason=f"waited {waited:.1f} min (limit {limit:g}) for the host heavy lane: {why}"[:400])
        req.unlink(missing_ok=True)
        return
    wfile.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(wfile, {"who": f"merge gate {project_id()} {gid}", "kind": "lane", "reason": why,
                              "head": r.get("head"), "since": r.get("requested"), "waited_min": round(waited, 1),
                              "max_wait_min": limit, "pid": os.getpid(), "pid_start": proc_start(os.getpid()),
                              "can_run_anyway": False})


def merge_gates(cfg: dict) -> None:
    """Start requested gates (one verification at a time per project) and report finished ones exactly once."""
    for req in sorted(_vdir().glob(f"{GATE_PREFIX}*.request")):
        try:
            r = json.loads(req.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        gid, task = req.stem, r.get("task") or "GATE"
        rec_file = _vdir() / f"{gid}.json"
        rec = read_done_file(rec_file)
        if rec is NOT_YET:
            continue
        if rec and rec.get("state") == "running":
            if alive(rec.get("runner_pid", 0), rec.get("runner_start")):
                continue
            rec = {**rec, "state": "done", "exit_code": None, "ended_by": "runner lost"}
            write_json_atomic(rec_file, rec)
        if rec and rec.get("state") == "done":
            verdict, why = _gate_verdict(rec)
            tail = (rec.get("output_tail") or "").strip().splitlines()
            emit("gate_finished", task, once=(re.sub(r"\D", "", str(rec.get("started", "")))[:14] or "0", gid),
                 gate=gid, verdict=verdict, reason=why, exit_code=rec.get("exit_code"),
                 head_before=rec.get("head_before"), head_after=rec.get("head_after"),
                 tree_before=rec.get("tree_before"), tree_after=rec.get("tree_after"),
                 duration_s=rec.get("duration_s"), summary=(tail[-1][:300] if tail else None), note=r.get("note"))
            req.unlink(missing_ok=True)
            continue
        busy = False
        for other in _vdir().glob("*.json"):
            try:
                o = json.loads(other.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if o.get("state") == "running" and alive(o.get("runner_pid", 0), o.get("runner_start")):
                busy = True
                break
        if busy:
            return
        root = _data_root()
        if root is not None:  # D144: gates never run concurrently on this host; wait for the host heavy lane
            import hostlane
            why = hostlane.busy_reason(root)
            if why:
                _gate_wait(root, req, r, gid, task, why)
                return
            (root / "gates" / "waiting" / f"merge-{project_id()}-{gid}.json").unlink(missing_ok=True)
        head = _base_head()
        if head != r.get("head"):
            emit("gate_finished", task, gate=gid, verdict="invalidated",
                 reason="the base head moved before the gate started; request a gate for the new head",
                 head_before=r.get("head"), head_after=head, note=r.get("note"))
            req.unlink(missing_ok=True)
            continue
        p = spawn_detached([PY, str(Path(__file__)), "_runverify", gid, GATE_NAME], S.main_checkout)
        write_json_atomic(rec_file, {"state": "running", "name": GATE_NAME, "criterion": gid, "task": task,
                                     "head_before": head, "tree_before": _tree_state(), "started": now(),
                                     "runner_pid": p.pid, "runner_start": proc_start(p.pid)})
        emit("gate_started", task, gate=gid, head=head)
        return


def runverify(cid: str, name: str) -> None:
    """Detached runner: one allow-listed verification in an owned Job Object, bounded by its timeout, cancellable
    through <state>/verify/CANCEL-<criterion>. Writes the result record; never decides the criterion itself."""
    cfg = config()
    rec_file = _vdir() / f"{cid}.json"
    rec = json.loads(rec_file.read_text(encoding="utf-8")) if rec_file.exists() else {"criterion": cid, "name": name}
    gate = cid.startswith(GATE_PREFIX)
    spec, why = gate_spec(cfg) if gate else verification_spec(name, cfg)
    start = time.time()
    if spec is None:
        write_json_atomic(rec_file, {**rec, "state": "done", "exit_code": None, "ended_by": why})
        return
    out_file = _vdir() / f"{cid}.out"
    flag = _vdir() / f"CANCEL-{cid}"
    flag.unlink(missing_ok=True)
    lane_root, lane_who = (_data_root() if gate else None), f"gate {project_id()} {cid}"
    if lane_root is not None:  # D144: hold the host heavy lane for the whole gate (wait briefly for a race)
        import hostlane
        deadline = time.time() + 600
        while True:
            taken, why = hostlane.acquire(lane_root, lane_who, f"merge gate {cid}")
            if taken:
                os.environ["NEXUS_IN_HOST_LANE"] = "1"  # the gate's own runs (Medium or Low) hold this lane
                break
            if time.time() > deadline or flag.exists():
                write_json_atomic(rec_file, {**rec, "state": "done", "exit_code": None,
                                             "ended_by": f"host heavy lane busy: {why}"[:300]})
                return
            time.sleep(5)
    try:
        _runverify_body(rec, rec_file, out_file, flag, spec, cfg, gate, cid, start)
    finally:
        if lane_root is not None:
            hostlane.release(lane_root, lane_who)


def _runverify_body(rec, rec_file, out_file, flag, spec, cfg, gate, cid, start) -> None:
    import ownedjob
    job = ownedjob.OwnedJob()
    ended_by = None
    guard = None
    try:
        low = security_profile(cfg) == RESTRICTED_WORKERS
    except RuntimeError as exc:
        write_json_atomic(rec_file, {**rec, "state": "done", "exit_code": None, "ended_by": str(exc)[:300]})
        job.close()
        return
    with open(out_file, "wb") as out:
        try:
            if low:  # D81: verification commands run agent-written code: at Low, in a fresh clone of the base head
                head = _base_head()
                ad = low_exec_checkout(f"verify-{re.sub(r'[^A-Za-z0-9._-]', '_', cid)[:60]}", head, cfg)
                proc, guard = run_low(spec["argv"], ad, cfg, out, job)
                rec["executed_at"] = {"integrity": "Low", "commit": head}
            else:
                proc = job.spawn(spec["argv"], cwd=str(S.main_checkout), stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env=gate_env() if gate else child_env())
        except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
            write_json_atomic(rec_file, {**rec, "state": "done", "exit_code": None, "ended_by": f"could not start: {exc}"})
            job.close()
            return
        while True:
            try:
                code = proc.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                pass
            if flag.exists():
                ended_by = "cancelled: " + flag.read_text(encoding="utf-8")[:200]
            elif time.time() - start > spec["timeout_s"]:
                ended_by = f"timed out after {spec['timeout_s']} s"
            if ended_by:
                job.terminate()
                if not job.owned:  # D72: without an owned job the timeout must still end our own child
                    proc.kill()
                code = proc.wait(timeout=60)
                break
    job.close()
    if guard:
        guard.close()
    flag.unlink(missing_ok=True)
    data = out_file.read_bytes()
    cap = spec["max_output_kb"] * 1024
    if gate:
        rec["tree_after"] = _tree_state()
    write_json_atomic(rec_file, {**rec, "state": "done", "exit_code": code, "ended_by": ended_by,
                                 "duration_s": round(time.time() - start, 1), "head_after": _base_head(),
                                 "output_tail": data[-cap:].decode("utf-8", "replace")[-4000:], "trust": "untrusted"})


def evaluate_goals(tasks: dict, cfg: dict | None = None) -> None:
    """D53 evidence gate, every tick: criteria are satisfied only by supervisor-verified facts; a goal completes
    only when all its criteria are satisfied and every child goal is complete or cancelled. Never on a claim."""
    st = event_store()
    if st is None or st.version() < 4:
        return
    cfg = cfg or config()
    try:
        active = st.goals(("active", "complete"))
    except Exception as exc:  # noqa: BLE001 - goals must never stop scheduling
        _store_failure(exc)
        return
    for g in active:
        gid = g["goal_id"]
        for c in g["criteria"]:
            if c["kind"] == "task_merged":
                t = tasks.get(c["spec"]["task"])
                ok, how = (False, "task not in the registry") if t is None else (
                    (t.get("state") == "MERGED", f"registry state {t.get('state')}"))
                if ok:
                    ok, how = _branch_merged(t)
                if ok and t.get("scope_violation") and not t.get("scope_violation_accepted"):
                    ok, how = False, "merged with an unaccepted write-scope violation (D72)"
                ev = {"task": c["spec"]["task"], "check": how, "state_seen": (t or {}).get("state")}
            elif c["kind"] == "artifact":
                ok, ev = _artifact_present(c["spec"])
            elif c["kind"] == "verify_command":
                if g["state"] != "active":
                    # a complete goal keeps its evidence only while the base head it was verified on is current
                    if c["state"] == "satisfied" and (c["evidence"] or {}).get("head_before") != _base_head():
                        ev = {**(c["evidence"] or {}), "check": "base head moved since verification; re-verification needed"}
                        st.set_criterion(c["criterion_id"], "stale", ev, [_criterion_event(gid, c["criterion_id"], "stale", ev)])
                        (_vdir() / f"{c['criterion_id']}.json").unlink(missing_ok=True)
                    continue
                res = _verification(c, cfg)
                if res is None:
                    continue  # running, queued behind another verification, or nothing new to decide
                new_state, ev = res
                if new_state != c["state"] or ev != c["evidence"]:
                    st.set_criterion(c["criterion_id"], new_state, ev, [_criterion_event(gid, c["criterion_id"], new_state, ev)])
                continue
            else:
                continue  # owner_review: owner command only
            new = "satisfied" if ok else ("stale" if c["state"] == "satisfied" else c["state"])
            if new != c["state"]:
                st.set_criterion(c["criterion_id"], new, ev, [_criterion_event(gid, c["criterion_id"], new, ev)])
        g = st.goal(gid)
        children = [x for x in st.goals() if x["parent_id"] == gid]
        done = all(c["state"] == "satisfied" for c in g["criteria"]) and g["criteria"] and \
            all(ch["state"] in ("complete", "cancelled") for ch in children)
        if g["state"] == "active" and done:
            st.set_goal_state(gid, "complete", events=[_goal_event(gid, "complete", evidence=[
                {"criterion": c["criterion_id"], "kind": c["kind"], "evidence": c["evidence"]} for c in g["criteria"]])])
        elif g["state"] == "complete" and not done:
            st.set_goal_state(gid, "active", events=[_goal_event(gid, "active", reason="evidence no longer holds")])


def _command_event(cid: str, kind: str, state: str, issued_by: str | None = None) -> dict:
    return _ev("command.state", {"command_id": cid, "kind": kind, "state": state, "issued_by": issued_by}, source="owner",
               actor_role="owner", actor_id=issued_by, provenance="supervisor_measured", correlation_id=cid,
               idempotency_key=f"cmd:{cid}:{state}")


def recover_commands() -> None:
    """At supervisor start: a command left `executing` was interrupted with an unknown outcome (D35)."""
    st = event_store()
    if st is None or st.version() < 2:
        return
    for cmd in st.commands(("executing",)):
        st.set_command_state(cmd["command_id"], "failed",
                             {"error": "interrupted while executing; outcome unknown; not re-executed"},
                             [_command_event(cmd["command_id"], cmd["kind"], "failed", cmd.get("issued_by"))])


def tick(cfg: dict) -> None:
    with StateLock():
        tasks = load_tasks()
        if S.event_store:
            try:
                process_commands(tasks)
                evaluate_goals(tasks)
            except Exception as exc:  # noqa: BLE001 - Phase A: the store never stops scheduling (D22)
                if sqlite_authority():
                    raise
                _store_failure(exc)
        try:
            merge_gates(cfg)  # D115
        except Exception as exc:  # noqa: BLE001 - a gate problem never stops scheduling; it is reported
            emit("supervisor_error", "GATE", error=f"merge gate: {type(exc).__name__}: {exc}"[:300])
        running = 0
        for tid, t in tasks.items():
            if t.get("state") != "RUNNING":
                continue
            if alive(t.get("runner_pid", 0), t.get("runner_start")):
                running += 1
                continue
            if t.get("dispatch_pending"):  # A08/D86: the supervisor died between persisting the intent and the spawn
                rec0 = {}
                try:
                    rec0 = json.loads(Path(t["run_record"]).read_text(encoding="utf-8"))
                except (OSError, ValueError, KeyError):
                    pass
                if rec0.get("pid") and alive(int(rec0["pid"]), rec0.get("pid_start")):
                    t.update(runner_pid=int(rec0["pid"]), runner_start=rec0.get("pid_start"))
                    t.pop("dispatch_pending", None)
                    history(t, f"runner pid {rec0['pid']} adopted after a supervisor restart")
                    emit_dispatched(tid, t)  # D120: the runner started, so the dispatch happened (exactly once)
                    emit("runner_adopted", tid, attempt=t.get("attempts"), runner_pid=rec0["pid"])
                    running += 1
                    continue
                if not rec0:
                    if time.time() - float(t.get("started_epoch") or 0) < 60:
                        running += 1  # the runner may still be starting
                        continue
                    t["state"] = "READY"
                    t["attempts"] = max(0, int(t.get("attempts", 1)) - 1)
                    t.pop("dispatch_pending", None)
                    history(t, "dispatch interrupted before the runner started; requeued")
                    emit("dispatch_requeued", tid)
                    continue
                t.pop("dispatch_pending", None)  # a record exists but the runner is gone: finish it normally
                emit_dispatched(tid, t)  # D120: it did start (its record exists)
            rec = json.loads(Path(t["run_record"]).read_text(encoding="utf-8")) if Path(t["run_record"]).exists() else {}
            wpid = rec.get("worker_pid")
            if wpid and rec.get("exit_code") is None and alive(int(wpid), rec.get("worker_start")):
                # D101: the runner died but its worker survived (its interpreter was ended from outside). An unowned
                # worker must never keep editing the worktree while the task is requeued: end its tree first.
                ended = terminate_orphan_worker(int(wpid), rec.get("worker_start"))
                history(t, f"runner gone; orphaned worker pid {wpid} {'terminated' if ended else 'could not be ended'}")
                emit("orphan_worker_terminated", tid, worker_pid=wpid, ended=ended)
            if rec.get("session_id"):
                t["session_id"] = rec["session_id"]
            done_file = DONE / f"{tid}.json"
            once_key = (re.sub(r"[^0-9T]", "", str(rec.get("end") or rec.get("start") or ""))[:15] or "0",
                        f"a{t.get('attempts') or 1}")  # A08/D86: exactly-once completion events
            m1_problems = None
            if t.get("agent_dir"):  # restricted-workers: untrusted done file in the agent folder; safe integration
                done = read_agent_done(Path(t["agent_dir"]) / "done.json")
                if done is not None:
                    write_json_atomic(done_file, done)
                    m1_problems = agent_integrate(t)
            else:
                done = read_done_file(done_file)
                if done is NOT_YET:  # R13C defect 2: being written; finish the attempt on a later tick
                    running += 1
                    continue
            dur = rec.get("end_epoch", time.time()) - t.get("started_epoch", time.time())
            info = dict(exit_code=rec.get("exit_code"), duration_s=round(dur), head=branch_head(t),
                        dirty_files=dirty(t), session_id=t.get("session_id"),
                        guard_loaded_advanced=rec.get("guard_loaded_advanced"))
            close_native(tid)
            if S.event_store:
                att = t.get("attempts") or 1
                record(lambda: [_ev("run.ended", {"exit_code": rec.get("exit_code"),
                                                  "duration_s": info["duration_s"], "head": info["head"],
                                                  "dirty_files": info["dirty_files"], "done_file": bool(done),
                                                  "execution": (t.get("execution_applied") or {}).get("records")},
                                    task_id=tid, attempt=att, run_id=f"{tid}-{att}", provider=worker_provider(t),
                                    model=t.get("model", cfg["model"]), session_id=t.get("session_id"),
                                    actor_role="worker", idempotency_key=f"run.ended:{tid}-{att}")])
            if t.get("cancel_requested"):  # D34: owned tree terminated (or the run ended by itself)
                t["state"] = "CANCELLED"
                (STATE / f"CANCEL-{tid}").unlink(missing_ok=True)
                how = "terminated by DCC" if rec.get("terminated_reason") == "cancelled" else "ended by itself"
                history(t, f"cancelled; run {how} (exit {rec.get('exit_code')}); worktree preserved")
                emit("task_cancelled", tid, once=once_key, how=how, exit_code=rec.get("exit_code"), done_file=bool(done))
            elif rec.get("terminated_reason") in ("timeout", "stalled"):
                t["state"] = "WORKER_FAILED"
                history(t, f"run ended by DCC: {rec['terminated_reason']}; worktree preserved")
                emit("worker_failed", tid, once=once_key, ended_by=rec["terminated_reason"], **info)
            elif done:
                t["state"] = "WORKER_DONE"
                history(t, f"worker done: {done.get('status')} head {info['head']}")
                emit("worker_done", tid, once=once_key, done=done, **info)
                viol = m1_problems if m1_problems is not None else scope_violations(t)
                if viol:  # D72 (G3): detection; integration then needs the owner's acceptance
                    t["scope_violation"] = viol[:200]
                    t.pop("scope_violation_accepted", None)
                    history(t, f"write-scope violation: {len(viol)} file(s) outside the task's scope")
                    emit("scope_violation", tid, once=once_key, files=",".join(viol[:50]), count=len(viol))
                record_test_receipts(tid, t, done, cfg)
            elif str(rec.get("provider_refusal") or "").startswith("out_of_credit"):
                # D148 (CREDIT): the provider refused for lack of credit. A retry can never succeed until the owner
                # tops up: park the task (no retry, no backoff), hold the provider host-wide, alert the owner.
                import credit
                prov = credit.provider_of(t.get("model", cfg["model"])) or worker_provider(t)
                h = credit.set_hold(_data_root() or STATE.parent, prov, project_id(), tid, rec["provider_refusal"])
                t.update(state="HOLD", hold_reason=f"out_of_credit:{prov}")
                history(t, f"{h['label']} refused for lack of credit; parked (no retry) until the owner tops up and "
                           f"resumes")
                emit("provider_out_of_credit", tid, once=once_key, provider=prov, message=h["message"], **info)
            elif rec.get("exit_code") not in (0, None) and dur < cfg["fast_fail_seconds"] \
                    and (host := probe_host_for(t, cfg)) and not reachable(host) \
                    and time.time() - float(t.get("network_wait_since") or time.time()) < cfg["network_wait_max_seconds"]:
                # D105: a temporary loss of connectivity is not an engineering failure. Wait with backoff, keep the
                # worktree and session, never count it as a retry and never switch provider.
                n = int(t.get("network_waits", 0))
                t.update(state="RETRY_WAIT", retry_reason="network", network_waits=n + 1,
                         network_wait_since=t.get("network_wait_since") or time.time(),
                         retry_at=time.time() + min(600, 60 * 2 ** min(n, 4)))
                history(t, f"provider host unreachable ({host}); waiting for the network (not counted as a retry)")
                emit("worker_network_wait", tid, once=once_key, host=host, waits=n + 1, **info)
            elif rec.get("exit_code") not in (0, None) and dur < cfg["fast_fail_seconds"] \
                    and t.get("auto_retries", 0) < cfg["max_auto_retries"]:
                n = t.get("auto_retries", 0)
                t["auto_retries"] = n + 1
                t["state"] = "RETRY_WAIT"
                t["retry_at"] = time.time() + cfg["retry_backoff_seconds"][min(n, len(cfg["retry_backoff_seconds"]) - 1)]
                history(t, f"fast failure exit {rec.get('exit_code')} after {round(dur)} s; auto-retry {n + 1}")
                emit("worker_fast_fail_retry", tid, once=once_key, **info)
            else:
                t["state"] = "WORKER_STOPPED" if rec.get("exit_code") == 0 else "WORKER_FAILED"
                history(t, f"worker exited without done file ({t['state']}, exit {rec.get('exit_code')})")
                emit("worker_stopped" if rec.get("exit_code") == 0 else "worker_failed", tid, once=once_key, **info)
        for tid, t in tasks.items():
            if t.get("state") == "RETRY_WAIT" and time.time() >= t.get("retry_at", 0) \
                    and t.get("retry_reason") == "network":  # D105: dispatch only once the host answers again
                host = probe_host_for(t, cfg)
                if host and not reachable(host) and \
                        time.time() - float(t.get("network_wait_since") or 0) < cfg["network_wait_max_seconds"]:
                    n = int(t.get("network_waits", 0))
                    t.update(network_waits=n + 1, retry_at=time.time() + min(600, 60 * 2 ** min(n, 4)))
                    continue
                t.pop("retry_reason", None)
                t.pop("network_wait_since", None)
                history(t, "network reachable again; resuming the attempt")
            if t.get("state") == "RETRY_WAIT" and time.time() >= t.get("retry_at", 0):
                t["state"] = "CONTINUE"
                t.setdefault("continue_prompt_file", t["prompt_file"])
        clear_orphan_heavy_lock(tasks)
        import protected_lists  # D152: a list the other project extended reaches running workers too
        for tid, t in tasks.items():
            if t.get("state") == "RUNNING":
                dest = (Path(t["agent_dir"]) / "nexus-protected.json" if t.get("agent_dir")
                        else RUNS / f"{tid}-{t.get('attempts') or 1}.protected.json")
                if protected_lists.refresh(dest, _data_root()):
                    emit("protected_list_refreshed", tid)
        import credit  # D148: tasks parked for lack of credit return to READY once the owner resumes the provider
        for tid, t in tasks.items():
            reason = str(t.get("hold_reason") or "")
            if t.get("state") == "HOLD" and reason.startswith("out_of_credit:") \
                    and not credit.hold(_data_root() or STATE.parent, reason.split(":", 1)[1]):
                t["state"] = "READY"
                t.pop("hold_reason", None)
                history(t, "provider credit resumed by the owner; back to READY")
                emit("provider_credit_resumed", tid, provider=reason.split(":", 1)[1])
        paused = (STATE / "PAUSE").exists() or autonomy_paused() is not None  # D139: the global owner switch
        if not paused:
            for tid, t in sorted(tasks.items(), key=lambda kv: kv[1].get("priority", 50)):
                if running >= cfg["max_workers"]:
                    break
                if t.get("state") not in DISPATCHABLE:
                    continue
                if any(tasks.get(d, {}).get("state") not in DEP_SATISFIED for d in t.get("depends_on", [])):
                    continue
                if t.get("requires") and not preconditions_met(tid, t):
                    continue  # D182: never dispatch against missing inputs; it dispatches once they exist
                if cfg.get("enforce_write_scopes"):  # D25: overlapping writers are serialized, never parallel
                    import scope
                    try:
                        # Only tasks holding live, unmerged changes block; READY peers do not (else two unscoped
                        # READY tasks would wait for each other forever). Priority order decides who goes first.
                        # A task that already holds its scope (dispatched before) waits only for RUNNING writers,
                        # so two holders can never wait for each other.
                        blocking = SCOPE_HOLDING if not t.get("attempts") else {"RUNNING"}
                        holders = [{**o, "id": oid, "state": "RUNNING"} for oid, o in tasks.items()
                                   if o.get("attempts") and o.get("state") in blocking]
                        blockers = scope.conflicts({**t, "id": tid}, holders)
                    except ValueError as exc:
                        t["state"] = "DISPATCH_FAILED"
                        history(t, f"invalid write_scope: {exc}")
                        emit("dispatch_failed", tid, error=f"invalid write_scope: {exc}"[:400])
                        continue
                    if blockers:
                        key = ",".join(sorted(blockers))
                        if t.get("scope_wait") != key:
                            t["scope_wait"] = key
                            emit("scope_wait", tid, blocked_by=key)
                        continue
                    t.pop("scope_wait", None)
                if (STATE / "PAUSE").exists():  # a pause issued during this tick wins (pause race incident)
                    paused = True
                    break
                ph = credit.hold(_data_root() or STATE.parent, credit.provider_of(t.get("model", cfg["model"])))
                if ph:  # D148: no dispatch to a provider that is out of credit; other providers continue
                    if t.get("credit_wait") != ph.get("since"):
                        t["credit_wait"] = ph.get("since")
                        emit("provider_hold_wait", tid, provider=ph.get("provider"))
                    continue
                t.pop("credit_wait", None)
                srcs = protected_lists.sources(_data_root())
                if srcs:  # D152: never dispatch without the owner's protected-locations lists
                    import alerts
                    try:
                        protected_lists.load(srcs)
                        alerts.clear(_data_root(), "protected-list")
                    except (OSError, ValueError) as exc:
                        alerts.raise_alert(_data_root(), "protected-list",
                                           "The protected-locations list is missing, unreadable or malformed: new "
                                           "worker dispatch is paused until it can be read (D152).",
                                           severity="stopped", project=project_id())
                        t["state"] = "DISPATCH_FAILED"
                        history(t, f"protected-locations list unreadable ({type(exc).__name__}); not dispatched")
                        emit("dispatch_failed", tid, error="the owner's protected-locations list cannot be read; "
                                                           "not dispatched (D152)")
                        continue
                try:
                    at_low = security_profile(cfg) == RESTRICTED_WORKERS
                except RuntimeError:
                    at_low = False  # an unknown or unavailable profile is refused below with its own reason
                if at_low and rust_scope(t):
                    # RESUME 8: Rust (cargo) is not qualified at Low; the principal makes Rust changes itself
                    t["state"] = "DISPATCH_FAILED"
                    history(t, "Rust task refused at Low: cargo is not qualified for Low workers (D150)")
                    emit("dispatch_failed", tid, error="Rust (cargo) tasks are not dispatched to Low workers until "
                                                       "cargo is qualified at Low; the principal makes Rust changes")
                    continue
                import localroute  # D61: a local-model worker starts only on a verified local route; no fallback
                model = t.get("model", cfg["model"])
                try:
                    why_route = worker_route_refusal(model, cfg, task_harness(t), t.get("transport"))
                except RuntimeError as exc:
                    why_route = str(exc)
                if not why_route:
                    try:
                        why_route = mode1_refusal(cfg) if security_profile(cfg) != "mode0" else None
                    except RuntimeError as exc:
                        why_route = str(exc)
                if why_route:  # D72 (review G5): a per-task model must also stay on an authorized route
                    t["state"] = "DISPATCH_FAILED"
                    history(t, why_route)
                    emit("dispatch_failed", tid, error=why_route[:400])
                    continue
                if localroute.is_local(model):
                    n_local = sum(1 for o in tasks.values() if o.get("state") == "RUNNING"
                                  and localroute.is_local(o.get("model", cfg["model"])))
                    why = localroute.gate(model, cfg, n_local, _host_policy())
                    if why:
                        if t.get("local_wait") != why:
                            t["local_wait"] = why
                            history(t, f"waiting for the local route: {why}")
                            emit("local_route_wait", tid, model=model, reason=why[:300])
                        continue
                    t.pop("local_wait", None)
                    t["kilo_config"] = str(localroute.write_kilo_config(STATE, model, cfg))
                else:
                    t.pop("kilo_config", None)
                try:  # D46: resolve and freeze the execution profile at dispatch; unsupported never launches
                    t["execution_applied"] = worker_execution(t, cfg)
                except Exception as exc:  # noqa: BLE001 - profiles.Unsupported or an invalid manifest
                    t["state"] = "DISPATCH_FAILED"
                    history(t, f"execution profile: {exc}")
                    emit("dispatch_failed", tid, error=f"execution profile: {exc}"[:400])
                    continue
                try:
                    launch(t, cfg, persist=lambda: save_tasks(tasks))
                    running += 1
                except GlobalCapReached:
                    if not t.get("global_wait"):
                        t["global_wait"] = True
                        emit("global_cap_wait", tid)
                    break
                except Exception as exc:  # noqa: BLE001 - recorded, never silently retried
                    t["state"] = "DISPATCH_FAILED"
                    history(t, f"dispatch failed: {exc}")
                    emit("dispatch_failed", tid, error=str(exc)[:400])
        save_tasks(tasks)
        if S.event_store:
            check_drift(tasks)
    if S.event_store:
        ingest_pass(tasks, cfg)
    maybe_continue_goals(cfg)
    maybe_activate_architect(cfg)
    stall_check(tasks, cfg)
    revert_expired_settings()
    autopilot_check()
    housekeeping(cfg)
    write_json_atomic(STATE / "supervisor.json", {"pid": os.getpid(), "pid_start": proc_start(os.getpid()),
                                                  "last_tick": now(), "running": running, "paused": paused})


_DRIFT = {"last": None}


def check_drift(tasks: dict) -> None:
    """Projection vs registry (Phase A authority). Tasks unknown to the store are adopted once; any remaining
    difference is reported as integrity.drift when it changes, never repaired silently. With the SQLite authority
    (D35) the projection is the registry; nothing to adopt."""
    if sqlite_authority():
        return
    def build():
        proj = event_store().tasks()
        return [_ev("task.created", {"state": t.get("state"), "branch": t.get("branch"),
                                     "worktree": t.get("worktree"), "depends_on": t.get("depends_on", []),
                                     "attempts": t.get("attempts", 0), "by": "adopted"},
                    task_id=tid, idempotency_key=f"created:{tid}") for tid, t in tasks.items() if tid not in proj]
    record(build)
    try:
        st = event_store()
        d = st.drift(tasks) if st else []
    except Exception as exc:  # noqa: BLE001
        _store_failure(exc)
        return
    key = "|".join(d)
    if d and key != _DRIFT["last"]:
        import hashlib
        record(lambda: [_ev("integrity.drift", {"what": "task_projection", "count": len(d), "items": d[:20]},
                            idempotency_key="drift:" + hashlib.sha256(key.encode()).hexdigest()[:16])])
    _DRIFT["last"] = key


def ingest_pass(tasks: dict, cfg: dict) -> None:
    """Normalize new provider output of worker runs and principal activations into the store (D20)."""
    try:
        import contracts
        import ingest
        try:
            import normalize
        except ImportError:
            return  # no normalizer registry in this runtime yet
        st = event_store()
        pid = project_id()
        for tid, t in tasks.items():
            prov = worker_provider(t)
            for att in range(1, int(t.get("attempts") or 0) + 1):
                log = LOGS / f"{tid}-{att}.jsonl"
                if not log.exists() or prov not in normalize.NORMALIZERS:
                    continue
                c = st.cursor(log.name)
                if c and c["byte_offset"] >= log.stat().st_size:
                    continue
                ctx = contracts.RunContext(pid, tid, att, f"{tid}-{att}", prov, t.get("model", cfg["model"]),
                                           "worker", log.name)
                ingest.ingest_log(st, log, ctx, normalize.NORMALIZERS[prov])
        if "claude" in normalize.NORMALIZERS:
            for log in sorted((STATE / "arch-logs").glob("architect-*.jsonl")):
                c = st.cursor(log.name)
                if c and c["byte_offset"] >= log.stat().st_size:
                    continue
                # model unknown until the provider reports it (init); never the configured alias (D29)
                ctx = contracts.RunContext(pid, None, None, "arch-" + log.stem.split("-", 1)[1], "claude",
                                           None, "principal", log.name)
                ingest.ingest_log(st, log, ctx, normalize.NORMALIZERS["claude"])
    except Exception as exc:  # noqa: BLE001 - ingestion never stops scheduling
        _store_failure(exc)


_TICKS = {"n": 0}


def retention_pass(cfg: dict, apply: bool, force: bool = False) -> dict:
    """D200: the janitor's worktree retention for this project: at most once per `retention_every_s`, the removal
    of finished, merged, clean worktrees older than `worktree_retention_days` (see retention.py for every
    condition). `force` ignores the interval (owner CLI). The low-disk alert is host-wide: the keeper raises it."""
    import retention
    rcfg = {k: cfg[k] for k in retention.DEFAULTS if k in cfg}
    out: dict = {}
    now = time.time()
    marker = STATE / "retention.json"
    if not (force or retention.due(marker, float(rcfg.get("retention_every_s", 3600)), now)):
        return out
    if apply:
        retention.mark(marker, now)
    with StateLock():
        tasks = load_tasks()

    def still_finished(tid: str) -> bool:
        return load_tasks().get(tid, {}).get("state") in retention.TERMINAL

    out.update(retention.run_worktrees(tasks, S.repo, [S.base_branch], S.worktree_parent, [S.repo, S.main_checkout],
                                       rcfg, emit, apply=apply, now=now, lock=StateLock, confirm=still_finished))
    return out


def housekeeping(cfg: dict) -> None:
    """Every N ticks (default 10, first tick included): orphan detection (no termination), overrun notice."""
    _TICKS["n"] += 1
    every = max(1, int(cfg.get("housekeeping_every_ticks", 10)))
    if (_TICKS["n"] - 1) % every != 0:
        return
    try:
        import janitor
        janitor.run(STATE / "janitor.json", cfg.get("janitor", {}), emit)
        sweep_unregistered_apps()
    except Exception as exc:  # noqa: BLE001 - detection must never stop the supervisor
        emit("supervisor_error", "JANITOR", error=str(exc)[:300])
    try:
        retention_pass(cfg, apply=True)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - never stops the supervisor (a state.lock timeout is SystemExit)
        emit("supervisor_error", "JANITOR", error=f"retention: {str(exc)[:280]}")
    limit = cfg.get("worker_overrun_hours", 6) * 3600
    with StateLock():
        tasks = load_tasks()
        changed = False
        for tid, t in tasks.items():
            if t.get("state") == "RUNNING" and not t.get("overrun_reported") \
                    and time.time() - t.get("started_epoch", time.time()) > limit:
                t["overrun_reported"] = True
                changed = True
                emit("worker_overrun", tid, hours=round((time.time() - t["started_epoch"]) / 3600, 1),
                     head=branch_head(t), dirty_files=dirty(t))
        if changed:
            save_tasks(tasks)


def principal_limit_from_log(path: Path, weekly_reserve: float | None = None) -> dict | None:
    """D159 (R15, CP15): Claude Code's own statement that a usage limit stopped this principal run, from the run's
    stream-json (arch-logs): a `rate_limit_event` whose status is `rejected` (type and reset time), or a `result`
    flagged `is_error` that mentions a limit even when its subtype says success (a known Claude Code bug).
    `weekly_reserve` (0-1): also park when the account's weekly utilization reaches it, so an overnight run never
    exhausts the owner's shared weekly cap (found live 2026-12-09: 76 % used, reset four days away)."""
    found, errored = None, False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                if ev.get("type") == "rate_limit_event":
                    info = ev.get("rate_limit_info") if isinstance(ev.get("rate_limit_info"), dict) else ev
                    if info.get("status") == "rejected":
                        found = {"type": str(info.get("rateLimitType") or "unknown")[:40],
                                 "resets_at": _epoch(info.get("resetsAt"))}
                    windows = info.get("unifiedWindows") if isinstance(info.get("unifiedWindows"), dict) else {}
                    week = windows.get("seven_day")
                    used = week.get("utilization") if isinstance(week, dict) else None
                    if weekly_reserve and not found and isinstance(used, (int, float)) and used >= weekly_reserve:
                        found = {"type": "weekly_reserve", "resets_at": _epoch(week.get("resetsAt")),
                                 "utilization": week["utilization"]}
                elif ev.get("type") == "result" and ev.get("is_error") and \
                        re.search(r"limit", str(ev.get("result") or ev.get("error") or ""), re.I):
                    errored = True
    except OSError:
        return None
    return found or ({"type": "unknown", "resets_at": None} if errored else None)


def _epoch(v) -> float | None:
    if isinstance(v, (int, float)) and v > 0:
        return float(v / 1000 if v > 1e11 else v)
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def principal_limit() -> dict | None:
    f = STATE / "PRINCIPAL_LIMIT"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, ValueError):
        return {"type": "unknown", "resets_at": None, "since_epoch": time.time()}


def limit_resume_due(lim: dict, cfg: dict, now_epoch: float | None = None) -> bool:
    """After the reset plus a margin; with no reset time known, re-check every 30 minutes (one cheap activation
    that parks again if the limit still holds)."""
    now_epoch = time.time() if now_epoch is None else now_epoch
    jitter = float(cfg.get("principal_limit_jitter_s", 120))
    if lim.get("resets_at"):
        return now_epoch >= float(lim["resets_at"]) + jitter
    return now_epoch >= float(lim.get("since_epoch") or 0) + 1800


def _limit_alert_id() -> str:
    return f"claude-limit-{re.sub(r'[^A-Za-z0-9_-]', '-', project_id())}"


def park_principal_on_limit(lim: dict) -> None:
    rec = {**lim, "since_epoch": time.time(), "since": now()}
    write_json_atomic(STATE / "PRINCIPAL_LIMIT", rec)
    when = (datetime.fromtimestamp(lim["resets_at"]).strftime("%a %d %b %H:%M") if lim.get("resets_at")
            else "a later check (reset time not reported)")
    short = (datetime.fromtimestamp(lim["resets_at"]).strftime("%a %H:%M") if lim.get("resets_at") else "a later check")
    kind = "weekly limit" if lim.get("type") in ("weekly_reserve", "seven_day") else "usage limit"
    emit("principal_limit_parked", "ARCHITECT", limit_type=lim.get("type"), resets_at=lim.get("resets_at"))
    try:
        import alerts
        what = (f"Claude weekly usage reached the reserve ({lim.get('utilization', 0):.0%}, setting "
                f"principal_weekly_reserve); the principal is parked so your weekly cap is not exhausted"
                if lim.get("type") == "weekly_reserve" else "the Claude usage limit was reached; the principal is parked")
        # D179: the first line is readable at a glance (app banner headline, desktop toast title); details follow.
        alerts.raise_alert(_data_root(), _limit_alert_id(),
                           f"{project_id()}: {'TEST: ' if lim.get('test') else ''}Principal parked until {short}, {kind}\n"
                           f"{what} and resumes by itself at {when}. Workers keep going; nothing is lost.",
                           severity="warning", project=project_id())
    except Exception:  # noqa: BLE001 - the park itself must never fail on the alert
        pass


def principal_claude_config_dir() -> str | None:
    """D166 (owner A1 + ACCOUNTS): the principal's own Claude Code config folder (its account sign-in, its settings),
    named by the owner in `<data root>/config.json` `principal_claude_config_dir`. None: the user's global one."""
    root = _data_root()
    try:
        v = json.loads((root / "config.json").read_text(encoding="utf-8")).get("principal_claude_config_dir") \
            if root else None
    except (OSError, ValueError):
        return None
    return str(v) if v and Path(v).is_dir() else None


def _stuck_alert_id() -> str:
    return f"stuck-{re.sub(r'[^A-Za-z0-9_-]', '-', project_id())}"


STALL_WATCH_FILE = "STALL_WATCH.json"  # D202: {own_emit_epoch, alerted_epoch}


def _stall_watch_read(state: Path) -> dict:
    try:
        rec = json.loads((state / STALL_WATCH_FILE).read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) else {}
    except (OSError, ValueError):
        return {}


def _stall_watch_update(**fields) -> None:
    rec = _stall_watch_read(STATE)
    for k, v in fields.items():
        if v is None:
            rec.pop(k, None)
        else:
            rec[k] = v
    write_json_atomic(STATE / STALL_WATCH_FILE, rec)


def _stall_emit(kind: str, **data) -> None:
    """D202: the stall check's own event; the time is recorded so its store write is not taken for progress."""
    emit(kind, "SUPERVISOR", **data)
    _stall_watch_update(own_emit_epoch=time.time())


def last_progress_epoch(state: Path, vdir: Path) -> float:
    """D174/D197/D202: the last time anything moved, from file times only. Event files count except the stall
    check's own (stall_watch.OWN_EVENT_KINDS); the event store counts only when written after the check's own last
    event (that write mirrors it); the task registry never counts (D197: it is rewritten every tick)."""
    import stall_watch
    own = _stall_watch_read(state).get("own_emit_epoch")
    own = float(own) if isinstance(own, (int, float)) else 0.0
    times = []
    try:
        with os.scandir(state / "events") as it:
            for f in it:
                if f.name.endswith(".json") and stall_watch.event_kind(f.name) not in stall_watch.OWN_EVENT_KINDS:
                    times.append(f.stat().st_mtime)
    except OSError:
        pass
    for p in (vdir, state / "arch-logs"):
        if p.exists():
            times.append(p.stat().st_mtime)
    for p in (state / "dcc.sqlite3-wal", state / "dcc.sqlite3"):
        if p.exists() and p.stat().st_mtime > own:
            times.append(p.stat().st_mtime)
    return max(times, default=time.time())


def project_paused(cfg: dict) -> bool:
    """D202: the project waits by the owner's choice (its PAUSE, the global autonomy pause, the principal paused)."""
    return (STATE / "PAUSE").exists() or autonomy_paused() is not None or bool(cfg.get("principal_paused"))


def stall_facts(tasks: dict) -> dict:
    """D174: the cheap facts the stall check needs. Progress is read from folder and file timestamps only (events,
    gate records, principal output, the task registry, the event store), never from transcript contents."""
    gate = None
    for f in sorted(_vdir().glob("GATE-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]:
        rec = read_done_file(f)
        if isinstance(rec, dict) and rec.get("state") == "running" and alive(rec.get("runner_pid", 0),
                                                                              rec.get("runner_start")):
            started = rec.get("started")
            try:
                t0 = datetime.fromisoformat(str(started).replace("Z", "+00:00")).timestamp()
            except ValueError:
                t0 = None
            gate = {"task": rec.get("task"), "started_epoch": t0, "eta_s": None}
            break
    ls = lease_read()
    principal_active = bool(ls and alive(ls.get("pid", 0), ls.get("pid_start")))
    progress = last_progress_epoch(STATE, _vdir())
    lim = principal_limit()
    limit = None
    if lim:
        resets = lim.get("resets_at")
        limit = {"type": lim.get("type"), "reason": f"the Claude {lim.get('type') or 'usage'} limit",
                 "resume_utc": datetime.fromtimestamp(float(resets), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                 if resets else None}
    return {"running_workers": [tid for tid, t in tasks.items() if t.get("state") == "RUNNING"], "gate": gate,
            "principal": {"active": principal_active}, "limit": limit, "last_progress_epoch": progress}


AUTOPILOT_FILE = "AUTOPILOT.json"
AUTOPILOT_KINDS = ("back", "hours", "budget", "done")


def autopilot_until_text(kind: str, hours: int | None, until_epoch: float | None) -> str:
    """D188: the run limit in plain words (the mission text, the alert and the app)."""
    if kind == "hours" and until_epoch:
        return f"{hours} hours, until {datetime.fromtimestamp(until_epoch, timezone.utc).strftime('%a %H:%M')} UTC"
    return {"back": "the owner is back (the owner says so in the app)", "budget": "the budget is spent",
            "done": "the goal is done"}.get(kind, kind)


def start_autopilot(mission: str, kind: str, hours: int | None, command_id: str | None, by: str,
                    budget_cents: int | None = None, max_activations: int | None = None) -> dict:
    """D188 (plan item 6): an Autopilot run is one owner mission plus a recorded run limit. A timed run is ended by
    the supervisor (autopilot_check); "back" ends with the owner's autopilot_end; "budget" and "done" end by the
    binding budgets and the principal's own judgement, stated in the mission."""
    started = time.time()
    until = started + int(hours) * 3600 if kind == "hours" and hours else None
    limit = autopilot_until_text(kind, hours, until)
    text = (f"{mission.strip()}\n\nAutopilot run. Run until: {limit}. When that point is reached, stop dispatching new "
            "work, finish or park what is in flight, and write the Handback report.")
    mid = deliver_owner_text(text, "mission", command_id)
    rec = {"active": True, "kind": kind, "hours": hours, "started_epoch": started, "until_epoch": until,
           "message_id": mid, "by": by,
           "limits": {"deepseek_usd": budget_cents / 100 if budget_cents else None,
                      "principal_activations": max_activations}}
    write_json_atomic(STATE / AUTOPILOT_FILE, rec)
    emit("autopilot_started", "OWNER", run_until=kind, until_epoch=until, message_id=mid)
    return rec


def end_autopilot(reason: str, by: str) -> dict | None:
    """D188: end the active run: no new work is started (the project is paused; Resume continues it), the principal
    is woken to finish or park in-flight work and write the Handback report, and the owner gets an information
    alert. Returns the ended record, or None when no run was active."""
    f = STATE / AUTOPILOT_FILE
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not rec.get("active"):
        return None
    rec.update(active=False, ended_epoch=time.time(), end_reason=reason[:200], ended_by=by)
    write_json_atomic(f, rec)
    (STATE / "PAUSE").write_text(now(), encoding="utf-8")
    emit("autopilot_ended", "SUPERVISOR" if by == "supervisor" else "OWNER", reason=reason[:200])
    try:
        import alerts
        alerts.raise_alert(_data_root(), f"autopilot-{project_id()}"[:64],
                           f"{project_id()}: Autopilot finished, {reason}\nNo new work is started; the principal "
                           "finishes or parks what is running and writes the Handback report. Resume the project to "
                           "continue.", severity="info", project=project_id())
    except Exception:  # noqa: BLE001 - ending the run must not fail on the alert
        pass
    return rec


_BUDGET_CHECKED = {"at": 0.0}


def autopilot_spent(rec: dict) -> dict:
    """D191: what the run has used since it started: DeepSeek cost in this project's event store (usage_report, with
    its own labels) and the principal's activations."""
    import usage_report
    since = datetime.fromtimestamp(float(rec["started_epoch"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    usd = 0.0
    db = STATE / "dcc.sqlite3"
    if db.exists():
        r = usage_report.summarize(db, since_utc=since)
        usd = sum(float(v.get("cost") or 0) for k, v in (r.get("by_model") or {}).items() if "deepseek" in k)
    try:
        acts = json.loads((STATE / "architect-activations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        acts = []
    start_local = datetime.fromtimestamp(float(rec["started_epoch"])).strftime("%Y-%m-%dT%H:%M:%S")
    return {"deepseek_usd": round(usd, 4),
            "principal_activations": sum(1 for a in acts if str(a.get("time", "")) >= start_local)}


def autopilot_check(now_epoch: float | None = None) -> dict | None:
    """D188/D191: each tick, a timed Autopilot run whose limit has passed is ended by the supervisor; a "budget" run
    is ended when its DeepSeek budget or principal wake-ups are used (autopilot_budget, fail closed), checked at most
    once a minute. Never fails the tick."""
    try:
        rec = json.loads((STATE / AUTOPILOT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        t = now_epoch or time.time()
        if rec.get("active") and rec.get("until_epoch") and t >= float(rec["until_epoch"]):
            return end_autopilot("the time limit was reached", "supervisor")
        if rec.get("active") and rec.get("kind") == "budget" and (now_epoch or t - _BUDGET_CHECKED["at"] >= 60):
            _BUDGET_CHECKED["at"] = t
            import autopilot_budget
            res = autopilot_budget.should_end(rec, autopilot_spent(rec), rec.get("limits") or {})
            if res.get("end"):
                return end_autopilot(res.get("reason") or "the budget is spent", "supervisor")
    except Exception:  # noqa: BLE001
        return None
    return None


def autopilot_view(state_dir: Path) -> dict | None:
    """D188: the run as the app shows it (read-only; used by the API's honest status)."""
    try:
        rec = json.loads((Path(state_dir) / AUTOPILOT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    def iso(v):
        return datetime.fromtimestamp(float(v), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if v else None
    return {"active": bool(rec.get("active")), "kind": rec.get("kind"), "until_utc": iso(rec.get("until_epoch")),
            "started_utc": iso(rec.get("started_epoch")), "ended_utc": iso(rec.get("ended_epoch")),
            "end_reason": rec.get("end_reason"),
            "limit": autopilot_until_text(rec.get("kind"), rec.get("hours"), rec.get("until_epoch"))}


def execute_android_sign(apk_rel: str, label: str, by: str) -> tuple[str, dict]:
    """D192 (CP13): sign `apk_rel` (inside this project's repository) with the owner's debug key into
    `<repo>-builds/<label>/`, refuse delivery without the owner's certificate (owner alert), log hashes only."""
    import apksign
    tc = config().get("low_toolchain") or {}
    try:
        sdk = Path(os.path.expandvars(os.path.expanduser(str(tc.get("android_sdk") or ""))))
        java_home = Path(os.path.expandvars(os.path.expanduser(str(tc.get("java_home") or ""))))
        java = java_home / "bin" / ("java.exe" if sys.platform == "win32" else "java")
        if not tc.get("android_sdk") or not java.is_file():
            raise apksign.SignError("This project has no Android SDK and Java configured (low_toolchain).")
        apk = apksign.resolve_apk(Path(S.repo), apk_rel)
        out = apksign.output_path(Path(S.repo), label, apk)
        rec = apksign.sign(apk, out, java=java, jar=apksign.find_apksigner(sdk),
                           keystore=Path.home() / ".android" / "debug.keystore")
    except apksign.SignError as exc:
        return "rejected", {"error": str(exc)}
    rec.update(project=project_id(), label=label, by=by)
    apksign.log(_data_root() or STATE, rec)
    emit("apk_signed" if rec["ok"] else "apk_signing_refused", "SUPERVISOR", label=label,
         cert=rec["cert_sha256"][:16], output_sha256=rec.get("output_sha256"))
    if not rec["ok"]:
        try:
            import alerts
            alerts.raise_alert(_data_root(), f"signing-{project_id()}"[:64],
                               f"{project_id()}: Signing refused, not the owner's certificate\nThe signed build "
                               f"{label} does not carry your certificate, so it was not delivered.",
                               severity="action", project=project_id())
        except Exception:  # noqa: BLE001
            pass
        return "rejected", {"error": rec["refused"], "cert_sha256": rec["cert_sha256"]}
    return "succeeded", {"output": rec["output"], "output_sha256": rec["output_sha256"],
                         "cert_sha256": rec["cert_sha256"], "install": "USB, KDE Connect or the file manager"}


def provider_model_receipt(model: str | None) -> dict | None:
    """D193: the launcher's last DeepSeek model check (key-free file) for a deepseek/* worker model: the alias DeepSeek
    reports, its system fingerprint and when it was checked. None for other providers or when never checked."""
    if not str(model or "").startswith("deepseek/"):
        return None
    root = _data_root()
    try:
        rec = json.loads((Path(root) / "providers" / "deepseek-model.json").read_text(encoding="utf-8")) if root else {}
    except (OSError, ValueError):
        return None
    if not rec.get("system_fingerprint"):
        return None
    return {"alias": rec.get("answered_model"), "system_fingerprint": rec.get("system_fingerprint"),
            "checked_utc": rec.get("checked_utc")}


WORK_PROFILE_FILE = "WORK_PROFILE.json"


def apply_work_profile(name: str, hours: int | None, by: str) -> dict:
    """D190 (plan item 8): "working" applies the daytime profile (one worker, the principal stops at 70% weekly) as
    temporary settings that revert by themselves after `hours` (D186); "away" puts the profile's settings back now."""
    import runtime_settings
    import work_profile
    f = STATE / EXPIRING_SETTINGS
    if name == "away":
        try:
            pending = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except (OSError, ValueError):
            pending = {}
        keys = [k for k in work_profile.PROFILES["working"] if k in pending]
        data = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        for k in keys:
            v = pending.pop(k).get("revert_to")
            if v is None:
                data.pop(k, None)
            else:
                data[k] = v
        write_json_atomic(CONFIG, data)
        write_json_atomic(f, pending)
        (STATE / WORK_PROFILE_FILE).unlink(missing_ok=True)
        emit("work_profile_changed", "OWNER", profile="away", keys=",".join(keys))
        return {"profile": "away", "restored": keys}
    until = datetime.now(timezone.utc) + timedelta(hours=int(hours or 8))
    payload = work_profile.profile_settings(name, until, config())
    errs = runtime_settings.validate(payload, allow_expiring=True)
    if errs:
        raise ValueError("; ".join(errs))
    plain, expiring = runtime_settings.split_expiring(payload)
    runtime_settings.apply(CONFIG, plain, config())
    record_expiring_settings(plain, expiring)
    rec = {"profile": name, "until_utc": until.strftime("%Y-%m-%dT%H:%M:%SZ"), "by": by,
           "describe": work_profile.describe(name)}
    write_json_atomic(STATE / WORK_PROFILE_FILE, rec)
    emit("work_profile_changed", "OWNER", profile=name, until_utc=rec["until_utc"])
    return rec


def work_profile_view(state_dir: Path) -> dict | None:
    """D190: the active profile as the app shows it (read-only), or None once it has expired or ended."""
    try:
        rec = json.loads((Path(state_dir) / WORK_PROFILE_FILE).read_text(encoding="utf-8"))
        until = datetime.fromisoformat(str(rec.get("until_utc")).replace("Z", "+00:00"))
    except (OSError, ValueError, TypeError):
        return None
    return rec if until > datetime.now(timezone.utc) else None


def record_problem(text: str, by: str) -> str:
    """D190 (CP9 friction channel): the owner's problem report, kept under <data root>/friction/ for the principal to
    triage and the Handback report to list. Returns the report id."""
    root = _data_root() or STATE
    d = Path(root) / "friction"
    d.mkdir(parents=True, exist_ok=True)
    rid = f"P{int(time.time() * 1000)}"
    with (d / "problems.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": rid, "utc": now(), "project": project_id(), "by": by, "text": text}) + "\n")
    emit("problem_reported", "OWNER", report_id=rid, chars=len(text))
    return rid


EXPIRING_SETTINGS = "settings-expiring.json"


def record_expiring_settings(plain: dict, expiring: dict) -> None:
    """D186: remember which owner settings are temporary. A plain set of a key ends its pending expiry; an expiring
    set records when it reverts and to what (None = back to the default)."""
    f = STATE / EXPIRING_SETTINGS
    try:
        cur = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        cur = {}
    for k in plain:
        cur.pop(k, None)
    cur.update(expiring)
    write_json_atomic(f, cur)


def revert_expired_settings(now_utc: datetime | None = None) -> dict:
    """D186: each tick, a temporary owner setting whose time is up goes back by itself (to its recorded value, or
    to the default by removing it from <state>/config.json), with a `runtime_setting_reverted` event. Never fails
    the tick."""
    import runtime_settings
    f = STATE / EXPIRING_SETTINGS
    try:
        if not f.exists():
            return {}
        pending = json.loads(f.read_text(encoding="utf-8"))
        due = runtime_settings.due_reverts(pending, now_utc or datetime.now(timezone.utc))
        if not due:
            return {}
        data = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        for k, v in due.items():
            if v is None:
                data.pop(k, None)
            else:
                data[k] = v
            pending.pop(k, None)
        write_json_atomic(CONFIG, data)
        write_json_atomic(f, pending)
        emit("runtime_setting_reverted", "SUPERVISOR", keys=",".join(sorted(due))[:400])
        return due
    except Exception:  # noqa: BLE001 - a malformed record must never stop the supervisor
        return {}


def _last_task_event_epoch(tid: str) -> float | None:
    """D189: when the task last produced an event (the event store's timestamp column only, never contents)."""
    db = STATE / "dcc.sqlite3"
    if not db.exists():
        return None
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=2)
        try:
            row = con.execute("select max(recorded_at_utc) from events where task_id = ?", (tid,)).fetchone()
        finally:
            con.close()
        return datetime.fromisoformat(str(row[0]).replace("Z", "+00:00")).timestamp() if row and row[0] else None
    except Exception:  # noqa: BLE001 - a busy or old store means "unknown", never a crash
        return None


def worker_stalls(tasks: dict, cfg: dict, now_epoch: float, fallback_epoch: float | None = None) -> list[dict]:
    """D189 (R11, process-aware stall detection): a RUNNING worker that has written no event for
    `worker_stall_minutes` and whose process tree uses no CPU is stalled. A silent but busy worker (a long test run)
    is not (proc_activity). Nothing is cancelled here: cancelling and retrying is recommended to the principal and
    the owner (D34 keeps the only automatic cancellation)."""
    limit_s = 60 * int(cfg.get("worker_stall_minutes", 30))
    out = []
    for tid, t in tasks.items():
        if not isinstance(t, dict) or t.get("state") != "RUNNING":
            continue
        marks = [m for m in (t.get("started_epoch"), _last_task_event_epoch(tid)) if m]
        last = max(marks) if marks else (fallback_epoch or now_epoch)
        quiet = now_epoch - float(last)
        if quiet < limit_s:
            continue
        busy = False
        pid = t.get("runner_pid")
        if pid and alive(pid, t.get("runner_start")):
            try:
                import proc_activity
                busy = bool(proc_activity.busy(int(pid), window_s=2.0, min_cpu_s=0.2).get("busy"))
            except Exception:  # noqa: BLE001 - cannot measure: report it (the owner decides), never hide it
                busy = False
        if busy:
            continue
        out.append({"task": tid, "who_must_act": "principal", "waits_for": "worker stalled",
                    "detail": f"{tid} has shown no output and no CPU activity for {int(quiet // 60)} min; "
                              "cancel and retry is recommended"})
    return out


def report_worker_stalls(stalled: list[dict]) -> None:
    """D189: one action alert per project while any worker is stalled (cleared when none is), and one
    `worker_stalled` trigger per stalled task so the principal decides on cancel and retry."""
    try:
        import alerts
        root = _data_root()
        if root is None:
            return
        stall_id = f"worker-stalled-{project_id()}"[:64]
        active = {a["id"] for a in alerts.active(root)}
        if stalled:
            if stall_id not in active:
                names = ", ".join(b["task"] for b in stalled[:5])
                alerts.raise_alert(root, stall_id, f"{project_id()}: Worker stalled: {names}\n"
                                              + "; ".join(b["detail"] for b in stalled[:3])
                                              + ". Open Runs to cancel and retry.", severity="action",
                                   project=project_id())
                for b in stalled:
                    emit("worker_stalled", b["task"], detail=b["detail"][:300])
                _stall_watch_update(own_emit_epoch=time.time())  # D202: its store write is not progress
        elif stall_id in active:
            alerts.clear(root, stall_id)
    except Exception:  # noqa: BLE001 - reporting must never break the tick
        pass


def stall_check(tasks: dict, cfg: dict, now_epoch: float | None = None) -> dict | None:
    """D174 (no silent stalls, plan item 1): when work waits and nobody acts for `stall_alert_minutes`, raise one
    owner alert naming each blocker and who must act; clear it as soon as something moves. D202: one alert (one
    desktop notification) per episode, repeated only every `stall_realert_minutes` while the episode lasts; never for
    a paused project or one whose only waiting work is held; the check's own events are not progress. Never raises."""
    try:
        import alerts
        import stall_watch
        facts = stall_facts(tasks)
        now_epoch = time.time() if now_epoch is None else now_epoch
        view = {tid: {"state": t.get("state"), "depends_on": t.get("depends_on") or [],
                      "write_scope": t.get("write_scope") or [],
                      "hold_reason": stall_watch.clean_hold_reason(t.get("hold_reason") or (t.get("history") or [""])[-1])
                      if t.get("state") == "HOLD" else None,
                      "title": t.get("title")} for tid, t in tasks.items() if isinstance(t, dict)}
        res = stall_watch.blockers(view, now_epoch, quiet_after_s=60 * int(cfg.get("stall_alert_minutes", 10)),
                                   paused=project_paused(cfg), **facts)
        stalled = worker_stalls(tasks, cfg, now_epoch, facts.get("last_progress_epoch"))
        res["blockers"] = stalled + list(res.get("blockers") or [])
        report_worker_stalls(stalled)
        root, aid = _data_root(), _stuck_alert_id()
        active = {a["id"] for a in alerts.active(root)} if root else set()
        step = stall_watch.alert_step(res["stuck"], aid in active, _stall_watch_read(STATE).get("alerted_epoch"),
                                      now_epoch, 60 * int(cfg.get("stall_realert_minutes", 240)))
        if step in ("raise", "realert"):
            lines = "; ".join(f"{b['who_must_act']} must act: {b['detail']}" for b in res["blockers"][:3])
            head = "Stuck" if step == "raise" else "Still stuck"
            alerts.raise_alert(root, aid, f"{project_id()}: {head}, nothing has moved for "
                                          f"{int(res['quiet_s'] // 60)} min\nWork is waiting. {lines}"[:600],
                               severity="action", project=project_id())
            _stall_watch_update(alerted_epoch=now_epoch)
            if step == "raise":
                _stall_emit("stall_detected", blockers=len(res["blockers"]), quiet_s=int(res["quiet_s"]))
        elif step == "clear":
            alerts.clear(root, aid)
            _stall_watch_update(alerted_epoch=None)
            _stall_emit("stall_cleared")
        return res
    except Exception as exc:  # noqa: BLE001 - the check must never break a tick
        _store_failure(exc) if "_store_failure" in globals() else None
        return None


def preconditions_met(tid: str, t: dict) -> bool:
    """D182 (R01/R03 lesson): a task's declared inputs (repository paths, staged research sources with a minimum file
    count) are checked before dispatch. Missing inputs keep it READY with a recorded reason (once per change) and an
    event, so the stall check and the owner can see what it waits for; it dispatches as soon as they exist."""
    import preconditions
    root = _data_root()
    roots = {"repo": Path(S.repo)}
    if root is not None:
        roots["research"] = Path(root) / "research-sources"
    res = preconditions.check(list(t.get("requires") or []), roots)
    if res["ok"]:
        if t.pop("precondition_wait", None):
            history(t, "preconditions met")
        return True
    why = "; ".join(m["reason"] for m in res["missing"])[:300]
    if t.get("precondition_wait") != why:
        t["precondition_wait"] = why
        history(t, f"waiting for its inputs: {why}")
        emit("precondition_missing", tid, missing=why)
    return False


def lift_principal_limit(reason: str, by: str) -> dict | None:
    """D173: end a principal park by any route (the reset time passed, the owner's Resume, a raised reserve). Always
    clears its alert and records who lifted it and why, so an alert never outlives its cause (11 Dec stall 1).
    Returns the lifted record, or None when nothing was parked."""
    lim = principal_limit()
    if not lim:
        return None
    (STATE / "PRINCIPAL_LIMIT").unlink(missing_ok=True)
    emit("principal_limit_resumed", "ARCHITECT", limit_type=lim.get("type"), by=by, reason=reason[:200])
    try:
        import alerts
        alerts.clear(_data_root(), _limit_alert_id())
    except Exception:  # noqa: BLE001
        pass
    return lim


def recheck_reserve_park(cfg: dict) -> dict | None:
    """D173: a weekly-reserve park recorded under an older, lower reserve is lifted as soon as the reserve setting is
    above the recorded usage (11 Dec 11:31-12:25: the reserve was raised and the park stayed)."""
    lim = principal_limit()
    if not lim or lim.get("type") != "weekly_reserve":
        return None
    try:
        used, reserve = float(lim.get("utilization")), float(cfg.get("principal_weekly_reserve", 0.9))
    except (TypeError, ValueError):
        return None
    if used < reserve:
        return lift_principal_limit(f"reserve raised to {reserve:.0%} (usage {used:.0%})", "owner setting")
    return None


def maybe_activate_architect(cfg: dict) -> None:
    if not cfg["auto_architect"] or not lease_free(cfg):
        return
    if autonomy_paused():
        return  # D139: "Pause all autonomy" - no principal wake-up for any project
    lim = principal_limit()
    if lim:  # D159 (R15): a Claude limit is a normal parked state; pending work waits, nothing loops
        if not limit_resume_due(lim, cfg):
            return
        lift_principal_limit("reset time passed", "supervisor")
    if (STATE / "AUTH_HOLD").exists():
        return  # D25: a route mismatch stops further activations until the owner removes AUTH_HOLD
    real = [e for e in pending_events() if e["kind"] in TRIGGER_KINDS]
    if not real:
        return
    log = STATE / "architect-activations.json"
    acts = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    today = datetime.now().strftime("%Y-%m-%d")
    if cfg.get("principal_paused"):  # D106: the owner paused autonomous principal activations
        return
    if sum(1 for a in acts if a["time"].startswith(today)) >= activation_allowance(cfg)["limit"]:
        return
    if principal_breaker(cfg, acts, real):
        return
    if any(t.get("retry_reason") == "network" for t in load_tasks().values()):  # D105: only while something waits
        host = (cfg.get("network_probe_hosts") or {}).get("anthropic")
        if host and not reachable(host):
            if not (STATE / "PRINCIPAL_NETWORK_WAIT").exists():
                (STATE / "PRINCIPAL_NETWORK_WAIT").write_text(now() + " " + host, encoding="utf-8")
                emit("principal_network_wait", "ARCHITECT", host=host)
            return  # not an activation: nothing is counted while the principal's route is unreachable
    (STATE / "PRINCIPAL_NETWORK_WAIT").unlink(missing_ok=True)
    if str(cfg["architect_model"]).startswith("<"):
        raise RuntimeError("architect model is a placeholder; set runtime.architect_model in the configuration")
    why = principal_route_refusal(cfg)
    if why:  # T3: the principal stays on the subscription route; refused, never downgraded or substituted
        (STATE / "AUTH_HOLD").write_text(now() + " " + why, encoding="utf-8")
        emit("auth_route_mismatch", "ARCHITECT", phase="before_launch", reasons=why[:400])
        return
    route = (cfg.get("auth_route") or {}).get("claude")
    if route:
        import authroute
        v = authroute.check({"claude": route}, {"credential_env": authroute.credential_names(child_env())})
        if v["status"] == authroute.MISMATCH:
            (STATE / "AUTH_HOLD").write_text(now() + " " + "; ".join(v["reasons"]), encoding="utf-8")
            emit("auth_route_mismatch", "ARCHITECT", phase="before_launch", reasons="; ".join(v["reasons"])[:400])
            return
    prompt_file = Path(cfg.get("architect_prompt_file") or S.architect_prompt_file)
    if not prompt_file.is_file():
        raise RuntimeError(f"architect prompt file missing: {prompt_file}")
    # The prompt goes to stdin, never onto the command line (plan §5.1; D13). stream-json gives the
    # session id in the first event and keeps tool activity observable.
    args = [*S.architect_command, "-p", "--model", cfg["architect_model"], "--permission-mode",
            cfg["architect_permission_mode"], "--output-format", "stream-json", "--verbose"]
    if cfg.get("architect_stream_input"):  # D27: keeps stdin open so the run can be interrupted in-band
        args += ["--input-format", "stream-json"]
    if cfg.get("architect_advisor"):
        args += ["--advisor", str(cfg["architect_advisor"])]
    # Claude Code confines shell/search tools to its working directories; the state directory and the task
    # worktrees usually lie outside the main checkout (dcc layout), so name them explicitly (D19).
    for extra_dir in (STATE, S.worktree_parent):
        try:
            Path(extra_dir).relative_to(S.main_checkout)
        except ValueError:
            args += ["--add-dir", str(extra_dir)]
    args += [str(a) for a in cfg.get("architect_extra_args") or []]
    exec_argv, exec_records = principal_execution(cfg)  # D46; raises profiles.Unsupported before any launch
    args += exec_argv
    if cfg.get("architect_session") and cfg.get("architect_session_config") == principal_claude_config_dir():
        args += ["--resume", cfg["architect_session"]]  # D166: a session exists only in the account folder it began in
    arch_logs = STATE / "arch-logs"  # architect output is kept apart from raw worker transcripts (logs/)
    arch_logs.mkdir(parents=True, exist_ok=True)
    out = arch_logs / f"architect-{datetime.now().strftime('%Y%m%dT%H%M%S')}.jsonl"
    prompt_file, delivered = compose_principal_prompt(prompt_file, real, out)
    out.with_suffix(".execution.json").write_text(json.dumps(exec_records, indent=2), encoding="utf-8")  # D46
    p = spawn_detached([PY, str(Path(__file__)), "_runarchitect", str(out), json.dumps(args), str(prompt_file)],
                       S.main_checkout)
    if delivered:
        mark_messages(delivered, "delivered", out.stem)
        # D37: delivery is the supervisor's act; acknowledge the wake-up now so a principal that (correctly) makes
        # no changes for a question-only message is not re-activated with the same message (R5 finding).
        ack([e["id"] for e in real if e["kind"] == "owner_instruction" and e.get("message_id") in delivered])
    # D53 G3: a goal continuation is a wake-up, not a work item: acknowledged at delivery, or it would re-activate
    # the principal on every tick (found by test before release; bounded only by the daily activation limit).
    ack([e["id"] for e in real if e["kind"] == "goal_continue"])
    # The runner pid holds the lease for the whole architect run; it releases it on exit.
    lease_acquire(f"headless-runner-{p.pid}", p.pid, "headless")
    acts.append({"time": datetime.now().isoformat(timespec="seconds"), "runner_pid": p.pid, "events": [e["id"] for e in real]})
    log.write_text(json.dumps(acts, indent=2), encoding="utf-8")


def activation_allowance(cfg: dict, now_local: datetime | None = None) -> dict:
    """D106: the principal's allowance for the current local date (allowance.effective): a temporary limit applies on
    its own date only and expires by itself; otherwise the permanent default."""
    import allowance
    return allowance.effective(cfg, now_local)


def execute_allowance_command(cmd: dict) -> tuple[str, dict]:
    """D106: owner-only (commands.OWNER_ONLY). Persisted in <state>/config.json, re-read every tick: no restart.
    Audited through the command store like every owner command."""
    a = cmd["args"]
    data = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    before = activation_allowance(config())
    if "daily" in a:
        data["architect_max_activations_per_day"] = a["daily"]
    if "today" in a:
        data["principal_allowance_today"] = {"date": datetime.now().strftime("%Y-%m-%d"), "limit": a["today"],
                                             "by": cmd.get("issued_by"), "reason": (a.get("reason") or "")[:300]}
    if "paused" in a:
        data["principal_paused"] = bool(a["paused"])
    data.pop("_act100", None)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG)
    after = activation_allowance(config())
    emit("activation_allowance_changed", "ARCHITECT", before=before["limit"], after=after["limit"],
         temporary=after["temporary"], paused=bool(data.get("principal_paused")))
    return "succeeded", {"before": before, "after": after, "paused": bool(data.get("principal_paused"))}


#: D107: NEXUS worker providers -> checkpoint harness ids (checkpoints.HARNESSES); others are unsupported.
CHECKPOINT_HARNESS = {"kilo": "kilo", "claude": "claude-code"}


def execute_checkpoint_command(cmd: dict, tasks: dict) -> tuple[str, dict]:
    """D107: create an anchor checkpoint for a task: its recorded provider session, its worktree HEAD (clean
    worktree required) and the transcript locator from `transcripts.locate` (never read; `os.stat` only). Refusals
    carry the stable `checkpoints` code."""
    import checkpoints
    import transcripts
    a = cmd["args"]
    t = tasks.get(a["task"])
    if t is None:
        return "rejected", {"error": "unknown task", "code": checkpoints.CHECKPOINT_NOT_FOUND}
    if t.get("state") == "RUNNING":
        return "rejected", {"error": "the task is running", "code": checkpoints.RUN_ACTIVE}
    harness = CHECKPOINT_HARNESS.get(worker_provider(t))
    if harness is None:
        return "rejected", {"error": f"checkpoints are not supported for {worker_provider(t)}",
                            "code": "harness_unsupported"}
    sid = t.get("session_id")
    if not sid:
        return "rejected", {"error": "no provider session recorded for this task",
                            "code": checkpoints.TRANSCRIPT_UNAVAILABLE}
    try:
        loc = transcripts.locate(harness, sid, cwd=t.get("worktree"))
    except checkpoints.CheckpointRefused as exc:
        return "rejected", {"error": exc.args[-1] if exc.args else str(exc), "code": exc.code}
    if loc["support"] == "unsupported" or not loc["locator"]:
        return "rejected", {"error": loc["reason"], "code": checkpoints.TRANSCRIPT_UNAVAILABLE}
    if loc["kind"] == "sqlite" and Path(loc["locator"]).is_dir():  # Kilo: the store folder; its database file is
        db = Path(loc["locator"]) / "kilo.db"                       # kilo.db on this layout (stat only, never opened)
        if not db.is_file():
            return "rejected", {"error": "Kilo session database not found in its store folder",
                                "code": checkpoints.TRANSCRIPT_UNAVAILABLE}
        loc = {**loc, "locator": str(db)}

    def git(argv, cwd):
        r = subprocess.run(["git", "-C", str(cwd), *argv], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=CREATE_NO_WINDOW)
        if r.returncode != 0:
            raise checkpoints.CheckpointRefused(checkpoints.WORKTREE_CHANGED, r.stderr.strip()[:200])
        return r.stdout
    s = event_store()
    seq = s.db.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()[0]
    try:
        rec = checkpoints.create_anchor(
            s.db, command_id=cmd["command_id"], project=project_id(), task=a["task"], harness=harness,
            provider_session_id=sid, repo_path=t["worktree"], last_event_seq=int(seq),
            transcript_path=loc["locator"], label=a.get("label"), git=git, attempt=t.get("attempts") or None,
            run_id=f"{a['task']}-{t.get('attempts') or 1}", created_by=cmd.get("issued_by") or "cli",
            reason="owner checkpoint")
    except checkpoints.CheckpointRefused as exc:
        return "rejected", {"error": str(exc)[:300], "code": exc.code}
    history(t, f"checkpoint {rec['checkpoint_id']} created ({loc['support']} transcript support)")
    emit("checkpoint_created", a["task"], checkpoint_id=rec["checkpoint_id"], support=loc["support"])
    return "succeeded", {"checkpoint_id": rec["checkpoint_id"], "support": loc["support"]}


def _checkpoint_git(checkpoints):
    def git(argv, cwd):
        r = subprocess.run(["git", "-C", str(cwd), *argv], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=CREATE_NO_WINDOW)
        if r.returncode != 0:
            raise checkpoints.CheckpointRefused(checkpoints.WORKTREE_MOVED, r.stderr.strip()[:200])
        return r.stdout
    return git


def _checkpoint_live(checkpoints, rec: dict, t: dict, s) -> "checkpoints.LiveState":
    """D121: the live state for R19A's gates, assembled by the caller as the module requires.
    * `current_event_seq` is the last event NEXUS recorded **for this session of this task**: the checkpoint stores
      the project-wide high-water mark at capture, so a later event of this session (and only of this session) means
      the conversation moved on. A project-wide mark would refuse every resume in a live project.
    * The transcript is observed by `os.stat` (never read). Kilo keeps every session in one shared `kilo.db`, whose
      size and time change with any session; there the event proof above is the authority and the recorded
      metadata is passed through. Limitation (disclosed): a session continued outside NEXUS (an IDE) is not seen."""
    sid = rec["session_id"]
    seq = s.db.execute("SELECT COALESCE(MAX(seq), 0) FROM events WHERE task_id=? AND session_id=?",
                       (rec["task_id"], sid)).fetchone()[0]
    loc = ((rec.get("transcript") or {}).get("locator") or {})
    path = loc.get("path") or loc.get("locator")
    observed = None
    if rec.get("harness") == "kilo" and str(path or "").lower().endswith("kilo.db"):
        observed = {"exists": Path(path).is_file(), "size": loc.get("size"), "mtime_ns": loc.get("mtime_ns")}
    elif path:
        try:
            st_ = os.stat(path)
            observed = {"exists": True, "size": st_.st_size, "mtime_ns": st_.st_mtime_ns}
        except OSError:
            observed = {"exists": False}
    return checkpoints.LiveState(project=project_id(), git=_checkpoint_git(checkpoints), current_event_seq=int(seq),
                                 transcript=observed, run_active=t.get("state") == "RUNNING",
                                 task_state=t.get("state"), provider_session_id=t.get("session_id"))


def execute_checkpoint_op_command(cmd: dict, tasks: dict) -> tuple[str, dict]:
    """D121 (R19A wired; owner-only). `checkpoint_resume`: continue the checkpoint's recorded session as a new
    attempt in the existing worktree with the owner's instruction (nothing in git changes). `checkpoint_worktree_restore`:
    reset the task's worktree to the checkpoint head after creating a rescue ref (destructive; confirm and
    discard acknowledgement required). Every outcome is recorded once per command id in `checkpoint_operations`."""
    import checkpoints
    a, kind = cmd["args"], cmd["kind"]
    s = event_store()
    rec = checkpoints.get_checkpoint(s.db, a["checkpoint"])
    if rec is None or rec.get("project_id", project_id()) != project_id():
        return "rejected", {"error": "unknown checkpoint", "code": checkpoints.CHECKPOINT_NOT_FOUND}
    tid = rec["task_id"]
    t = tasks.get(tid)
    if t is None:
        return "rejected", {"error": "the checkpoint's task is not in this project", "code": checkpoints.CHECKPOINT_NOT_FOUND}
    live = _checkpoint_live(checkpoints, rec, t, s)
    by = cmd.get("issued_by") or "cli"
    op = "resume" if kind == "checkpoint_resume" else "worktree_restore"

    def done(result: str, code: str | None = None, **detail):
        checkpoints.record_operation(s.db, command_id=cmd["command_id"], checkpoint_id=rec["checkpoint_id"], kind=op,
                                     result=result, created_by=by, detail={"code": code, **detail} if code else detail,
                                     **{k: v for k, v in detail.items() if k in ("new_run_id", "new_commit")})
    if op == "resume":
        why = checkpoints.validate_resume(s.db, rec["checkpoint_id"], live=live, confirm=True, prompt=a["prompt"])
        if why:
            done("rejected", why)
            return "rejected", {"error": f"resume refused: {why}", "code": why}
        PROMPTS.mkdir(parents=True, exist_ok=True)
        pf = PROMPTS / f"{tid}-resume-{cmd['command_id'][:8]}.md"
        pf.write_text(a["prompt"], encoding="utf-8")
        run_next = f"{tid}-{int(t.get('attempts') or 0) + 1}"
        t.update(session_id=rec["session_id"], resume_session=True, state="CONTINUE", continue_prompt_file=str(pf))
        history(t, f"resumed from checkpoint {rec['checkpoint_id']} by the owner (session {rec['session_id'][:12]})")
        done("succeeded", new_run_id=run_next)
        emit("checkpoint_resumed", tid, checkpoint_id=rec["checkpoint_id"], session=rec["session_id"])
        return "succeeded", {"task": tid, "state": "CONTINUE", "next_run": run_next, "session": rec["session_id"]}
    try:
        plan = checkpoints.plan_worktree_restore(s.db, rec["checkpoint_id"], live=live, git=live.git,
                                                 confirm=bool(a["confirm"]),
                                                 discard_worktree_changes=bool(a["discard_worktree_changes"]))
    except checkpoints.CheckpointRefused as exc:
        done("rejected", exc.code)
        return "rejected", {"error": f"worktree restore refused: {exc.code}", "code": exc.code}
    wt = (rec.get("git") or {}).get("worktree") or t["worktree"]
    try:
        live.git(plan["reset_argv"][1:] if plan["reset_argv"][:1] == ["git"] else plan["reset_argv"], wt)
        head = live.git(["rev-parse", "HEAD"], wt).strip()
    except checkpoints.CheckpointRefused as exc:
        done("failed", "reset_failed", rescue_ref=plan.get("rescue_ref"))
        return "failed", {"error": f"reset failed after the rescue ref was created: {exc}", "rescue_ref": plan.get("rescue_ref")}
    done("succeeded", new_commit=head, rescue_ref=plan.get("rescue_ref"))
    history(t, f"worktree reset to checkpoint {rec['checkpoint_id']} ({head[:10]}); rescue ref {plan.get('rescue_ref')}")
    emit("checkpoint_worktree_restored", tid, checkpoint_id=rec["checkpoint_id"], head=head, rescue_ref=plan.get("rescue_ref"))
    return "succeeded", {"task": tid, "head": head, "rescue_ref": plan.get("rescue_ref"),
                         "note": "the previous state is kept at the rescue ref; the task state is unchanged"}


def principal_breaker(cfg: dict, acts: list[dict], real: list[dict]) -> bool:
    """D105 (MORN §12): the last `principal_breaker_repeats` activations were given exactly the pending events that
    are pending now, so nothing was processed (2026-12-07: 40 activations on a broken interpreter). Open the breaker:
    no further activation until the pending set changes (a new event, or the owner acknowledges/removes the file).
    The owner's daily cap is unchanged; this only stops a repeating cause from consuming it."""
    n = int(cfg.get("principal_breaker_repeats") or 0)
    brk = STATE / "PRINCIPAL_BREAKER"
    ids = sorted(e["id"] for e in real)
    last = [sorted(a.get("events") or []) for a in acts[-n:]] if n > 0 else []
    if n > 0 and len(last) == n and all(x == ids for x in last):
        if not brk.exists():
            brk.write_text(json.dumps({"opened": now(), "repeats": n, "events": ids[:50]}), encoding="utf-8")
            emit("principal_breaker_open", "ARCHITECT", repeats=n, events=len(ids))
        return True
    if brk.exists():
        brk.unlink(missing_ok=True)
        emit("principal_breaker_closed", "ARCHITECT", reason="pending events changed")
    return False


def stream_session_id(path: str | Path) -> str | None:
    """Session id from a `claude -p` stream-json (or single json) output: the result's, else the init event's."""
    sid = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("session_id"):
                    sid = ev["session_id"]
                    if ev.get("type") == "result":
                        break
    except OSError:
        return None
    return sid


def cancel_state(target: str, state: str, mechanism: str, **data) -> None:
    """Record one cancellation state (requested / acknowledged / terminated_confirmed / unresolved; D27)."""
    task = "ARCHITECT" if target == "principal" else target
    emit("cancel_state", task, state=state, mechanism=mechanism, **data)
    if S.event_store:
        record(lambda: [_ev("cancel.state", {"state": state, "mechanism": mechanism, "target": target,
                                             **{k: v for k, v in data.items() if isinstance(v, (str, int, float, bool))}},
                            task_id=None if task in PSEUDO_TASKS else task, provenance="supervisor_measured")])


def principal_content(prompt_text: str, images: list[str]) -> str | list:
    """D183: the user message content: the text alone, or the text plus the owner's images as base64 image blocks
    (PNG/JPEG under <state>/attachments only; anything else is skipped)."""
    import base64
    blocks = []
    for p in images or []:
        path = Path(p)
        if path.parent != STATE / "attachments" or not ATTACH_RE.match(path.name) or not path.is_file():
            continue
        media = "image/png" if path.suffix == ".png" else "image/jpeg"
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": media,
                                                   "data": base64.b64encode(path.read_bytes()).decode("ascii")}})
    return [{"type": "text", "text": prompt_text}, *blocks] if blocks else prompt_text


def _run_principal_streaming(args: list[str], prompt_text: str, out_f, env: dict, images: list | None = None) -> int:
    """Run the principal with stream-json input: send the prompt as one user message, watch for an owner cancel
    request (<state>/CANCEL_PRINCIPAL) and deliver it as the documented in-band interrupt, close stdin after the
    result so the CLI exits by itself. Nothing is terminated (D1, D27)."""
    import threading
    proc = subprocess.Popen(args, cwd=str(S.main_checkout), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, env=env, creationflags=0x08000000, text=True,
                            encoding="utf-8", errors="replace")
    lock = threading.Lock()
    order = threading.Lock()  # serializes cancel_state records between the watcher and the reader
    state = {"done": False, "requested": False, "acked": False}

    def send(obj) -> bool:
        with lock:
            if proc.stdin.closed:
                return False
            proc.stdin.write(json.dumps(obj) + "\n")
            proc.stdin.flush()
            return True

    def watch_cancel():
        flag = STATE / "CANCEL_PRINCIPAL"
        while not state["done"]:
            if flag.exists() and not state["requested"]:
                reason = flag.read_text(encoding="utf-8", errors="replace")[:200]
                with order:  # record the request before the interrupt can be acknowledged
                    state["requested"] = True
                    cancel_state("principal", "requested", "claude stream-json interrupt", reason=reason)
                if not send({"type": "control_request", "request_id": f"dcc-cancel-{int(time.time())}",
                             "request": {"subtype": "interrupt"}}):
                    with order:
                        cancel_state("principal", "unresolved", "claude stream-json interrupt",
                                     detail="input already closed; the run was ending by itself")
            time.sleep(0.5)

    send({"type": "user", "message": {"role": "user", "content": principal_content(prompt_text, images or [])}})
    threading.Thread(target=watch_cancel, daemon=True).start()
    last_ingest = 0.0
    for line in proc.stdout:
        out_f.write(line)
        out_f.flush()
        if S.event_store and time.time() - last_ingest >= 0.5:
            _live_ingest(Path(out_f.name))
            last_ingest = time.time()
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "control_response" and state["requested"] and not state["acked"]:
            resp = ev.get("response") or {}
            state["acked"] = True
            with order:
                cancel_state("principal", "acknowledged" if resp.get("subtype") == "success" else "unresolved",
                         "claude stream-json interrupt", response=str(resp.get("subtype")))
        if ev.get("type") == "result":
            with lock:
                if not proc.stdin.closed:
                    proc.stdin.close()  # end of input: the CLI exits by itself
    try:
        code = proc.wait(timeout=600)
    except subprocess.TimeoutExpired:
        code = None
    state["done"] = True
    if state["requested"]:
        cancel_state("principal", "terminated_confirmed" if code is not None else "unresolved",
                     "claude stream-json interrupt", exit_code=code if code is not None else -1)
        unlink_retry(STATE / "CANCEL_PRINCIPAL")
    return code if code is not None else -1


def goal_brief() -> str:
    """GL7 (D87): the durable goal state, composed from the store at EVERY principal activation. Goals live in SQLite and
    survive session renewal, compaction, client closure and runtime recovery; this brief is how a renewed or compacted
    principal session learns them again, instead of relying on conversation memory. Linked mandates are named, not
    merged (goals are distinct from enduring mandates)."""
    st = event_store()
    if st is None or st.version() < 4:
        return ""
    goals = list(st.goals(("active", "blocked", "paused")))
    if not goals:
        return ""
    lines = ["\n\n## Durable goals (from the store; authoritative across sessions)\n",
             "Completion is decided only by the supervisor's evidence gate. Continue the active ones; a blocked goal "
             "needs the owner.\n"]
    for g in sorted(goals, key=lambda x: (-int(x.get("priority") or 50), x["goal_id"]))[:30]:
        crit = g.get("criteria") or []
        unmet = [c for c in crit if c["state"] != "satisfied"]
        mandate = (g.get("spec") or {}).get("mandate")
        lines.append(f"- **{g['goal_id']}** [{g['level']}, {g['state']}] {g['title'][:160]}"
                     + (f" (mandate {mandate})" if mandate else "")
                     + f": {len(crit) - len(unmet)}/{len(crit)} criteria met"
                     + (f"; blocked: {g.get('blocked_reason')}" if g.get("blocked_reason") else ""))
        for c in unmet[:8]:
            lines.append(f"  - unmet {c['kind']} {json.dumps(c.get('spec'))[:160]}")
    return "\n".join(lines) + "\n"


def review_findings(trigger_events: list[dict]) -> str:
    """G1: the mechanical review findings (review_guard) for each finished task in this activation: a stronger
    checklist for merge, data and safety paths and a blocking wiring finding for unmounted UI. Never raises."""
    done = sorted({e.get("task") for e in trigger_events if e.get("kind") == "worker_done" and e.get("task")})
    if not done:
        return ""
    try:
        import review_guard
        tasks = load_tasks()
        parts = [review_guard.review_section(tid, Path(tasks[tid]["worktree"]), S.base_branch)
                 for tid in done if tid in tasks and tasks[tid].get("worktree")]
    except Exception as exc:  # noqa: BLE001
        return (f"\n\n## Review findings\nThe mechanical review check failed ({type(exc).__name__}); apply the "
                f"stronger review to every finished task in this activation.\n")
    text = "".join(p for p in parts if p)
    return ("\n\n## Review findings (mechanical, G1)\n" + text) if text else ""


def compose_principal_prompt(base: Path, trigger_events: list[dict], out: Path) -> tuple[Path, list[str]]:
    """D36: an activation woken by owner messages carries their text, so the principal answers the owner directly
    (its final message is shown in the DCC principal workspace). Returns the prompt file and delivered ids.
    GL7: every activation also carries the durable goal brief."""
    msgs = [e for e in trigger_events if e["kind"] == "owner_instruction"]
    brief = goal_brief() + review_findings(trigger_events)
    if not msgs:
        if not brief:
            return base, []
        composed = out.with_suffix(".prompt.md")
        composed.write_text(base.read_text(encoding="utf-8") + brief, encoding="utf-8")
        return composed, []
    parts = [base.read_text(encoding="utf-8"), brief, "\n\n## Owner messages delivered in this activation\n"
             "The owner wrote the following in the DCC desktop. Treat a `mission` as an owner_instruction to plan and "
             "execute; answer a `message` directly. A `plan` (G4, D60) asks for a plan ONLY: tasks with write scopes, "
             "dependencies, risks, verification and the goal criteria you would use; do not add, dispatch or modify "
             "tasks and do not change code. Any task you add while a plan awaits approval is registered as HOLD by "
             "the supervisor and only the owner can release it. The owner approves a plan separately. Your final message "
             "is shown to the owner in the principal workspace, so address the owner in it.\n"]
    ids = []
    images: list[str] = []
    for e in msgs:
        try:
            text = Path(e["path"]).read_text(encoding="utf-8")
        except OSError:
            continue
        ids.append(e["message_id"])
        parts.append(f"\n### {e['message_id']} ({e.get('mode', 'mission')})\n\n{text}\n")
        images.extend(str(p) for p in attachment_paths(e.get("attachments") or []))
    composed = out.with_suffix(".prompt.md")
    composed.write_text("".join(parts), encoding="utf-8")
    out.with_suffix(".messages.json").write_text(json.dumps(ids), encoding="utf-8")
    if images:  # D183: the owner's images go to the principal with the text (stream-json image blocks)
        out.with_suffix(".images.json").write_text(json.dumps(images[:MAX_ATTACHMENTS]), encoding="utf-8")
    return composed, ids


def mark_messages(ids: list[str], state: str, activation: str, session_id: str | None = None) -> None:
    """Owner message delivery state with `message.delivery` events (D36). Never raises."""
    def build():
        return [_ev("message.delivery", {"message_id": m, "state": state, "activation": activation},
                    source="supervisor", actor_role="supervisor", session_id=session_id,
                    idempotency_key=f"delivery:{m}:{state}") for m in ids]
    try:
        st = event_store()
        if st is not None and st.version() >= 2:
            st.mark_messages(ids, state, activation, session_id, build())
    except Exception as exc:  # noqa: BLE001
        _store_failure(exc)


def _live_ingest(out: Path) -> None:
    """D36: the principal runner ingests its own stream as it is written (sub-second latency for the desktop). The
    log cursor is shared with the supervisor's ingest pass, so events are never duplicated."""
    try:
        import contracts
        import ingest
        import normalize
        st = event_store()
        if st is None:
            return
        ctx = contracts.RunContext(project_id(), None, None, "arch-" + out.stem.split("-", 1)[1], "claude", None,
                                   "principal", out.name)
        ingest.ingest_log(st, out, ctx, normalize.NORMALIZERS["claude"])
    except Exception as exc:  # noqa: BLE001 - visibility must never break the principal run
        _store_failure(exc)


def runarchitect(out: str, args_json: str, prompt_file: str) -> None:
    args = json.loads(args_json)
    t0 = time.time()
    with open(out, "w", encoding="utf-8") as f, open(prompt_file, "rb") as prompt:
        env = child_env()
        exec_file = Path(out).with_suffix(".execution.json")  # D46: applied execution configuration
        exec_records = json.loads(exec_file.read_text(encoding="utf-8")) if exec_file.exists() else None
        if exec_records is not None:
            import profiles
            profiles.adjust_env(env, exec_records)
            exec_file.write_text(json.dumps(exec_records, indent=2), encoding="utf-8")
        env["ADCC_ROLE"] = "principal"  # dcc.py refuses supervisor/runtime changes from a principal (D17, D21)
        cdir = principal_claude_config_dir()
        if cdir:  # D166: the principal's own Claude config (account, settings without third-party hooks)
            env["CLAUDE_CONFIG_DIR"] = cdir
        if S.extra_path:  # D99: the principal resolves `python` like the workers do (never a broken Store alias)
            env["PATH"] = os.pathsep.join(S.extra_path + [env.get("PATH", "")])
        if "--input-format" in args:
            side = Path(out).with_suffix(".images.json")
            images = json.loads(side.read_text(encoding="utf-8")) if side.is_file() else []
            code = _run_principal_streaming(args, prompt.read().decode("utf-8", errors="replace"), f, env, images)
        else:
            code = subprocess.run(args, cwd=str(S.main_checkout), stdin=prompt, stdout=f, env=env,
                                  stderr=subprocess.STDOUT, creationflags=0x08000000).returncode
    ls = lease_read()  # the runner holds the lease while the architect runs (launcher pid may differ from ours)
    if ls and str(ls.get("holder", "")).startswith("headless-runner"):
        unlink_retry(LEASE)
    sid = stream_session_id(out)
    route = (config().get("auth_route") or {}).get("claude")
    if route:  # D25: verify the route the run actually used; hold further activations on mismatch
        import authroute
        obs = {}
        try:
            with open(out, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(ev, dict) and ev.get("type") == "system" and ev.get("subtype") == "init":
                        obs = authroute.observe_claude_init(ev)
                        break
        except OSError:
            pass
        v = authroute.check({"claude": route}, obs)
        if v["status"] != authroute.OK:
            (STATE / "AUTH_HOLD").write_text(now() + " " + "; ".join(v["reasons"]), encoding="utf-8")
            emit("auth_route_mismatch", "ARCHITECT", phase="after_run", status=v["status"],
                 reasons="; ".join(v["reasons"])[:400])
    if sid:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        cfg["architect_session"] = sid
        cfg["architect_session_config"] = principal_claude_config_dir()  # D166
        write_json_atomic(CONFIG, cfg)  # R16A: a reader must never see an empty config.json (test_goals flake)
    if S.event_store:
        _live_ingest(Path(out))  # final flush of the stream into the store
        # D44: the principal activation's run ends at the process exit the supervisor measured (as for workers);
        # session.ended is the provider's own statement and does not close the run.
        run_id = "arch-" + Path(out).stem.split("-", 1)[1]
        record(lambda: [_ev("run.ended", {"exit_code": code, "duration_s": round(time.time() - t0),
                                          "execution": exec_records}, run_id=run_id, provider="claude", session_id=sid,
                            actor_role="principal", idempotency_key=f"run.ended:{run_id}")])
        side = Path(out).with_suffix(".messages.json")
        if side.exists():
            ids = json.loads(side.read_text(encoding="utf-8"))
            answered = code == 0 or '"type": "result"' in Path(out).read_text(encoding="utf-8", errors="replace") \
                or '"type":"result"' in Path(out).read_text(encoding="utf-8", errors="replace")
            mark_messages(ids, "answered" if answered else "failed", Path(out).stem, sid)
    lim = principal_limit_from_log(Path(out), config().get("principal_weekly_reserve", 0.9))
    if lim:
        park_principal_on_limit(lim)
    emit("architect_run_ended", "ARCHITECT", exit_code=code, session_id=sid)


def ensure_keeper() -> bool:
    """D99: the keeper restarts supervisors and supervisors restart the keeper. Only when the owner enabled it
    (<data root>/keeper/enabled) and it is not running; hidden and detached like every NEXUS service (D93)."""
    root = _data_root()
    if root is None or not (root / "keeper" / "enabled").exists() or (root / "keeper" / "STOP").exists():
        return False
    try:
        kp, ks = (root / "keeper" / "keeper.pid").read_text().split()
        if alive(int(kp), None if ks == "None" else int(ks)):
            return False
    except (OSError, ValueError):
        pass
    launcher = root / "bin" / "dcc.py"
    if not launcher.is_file():
        return False
    log = open(root / "keeper" / "keeper-console.log", "a", encoding="utf-8")
    try:
        subprocess.Popen([sys.executable, str(launcher), "keeper", "run"], env=child_env(), stdin=subprocess.DEVNULL,
                         stdout=log, stderr=subprocess.STDOUT, creationflags=DETACHED, close_fds=True)
    finally:
        log.close()
    emit("keeper_started", "SUPERVISOR")
    return True


def supervise(max_ticks: int | None = None) -> None:
    """Daemon loop. Exits when <state>/STOP exists, or after max_ticks ticks (bounded mode; addition)."""
    ensure_dirs()
    if S.event_store:
        with StateLock():
            sqlite_authority()  # migrate the registry once, under the lock (D35)
            recover_commands()
    me = STATE / "supervisor.pid"
    # Exclusive and complete (DECISIONS D15, D91): `create_exclusive` never leaves supervisor.pid empty or half
    # written. (Before, a kill between create and write left an empty file that made every restart within 10 s
    # refuse.) An empty or unparseable record older than 2 s is a remnant of an older runtime and is stale. Reads and
    # deletes retry transient sharing violations (D24) instead of crashing startup.
    record = f"{os.getpid()} {proc_start(os.getpid())}"
    for _ in range(10):
        if create_exclusive(me, record):
            break
        text = None
        for _r in range(40):
            try:
                text = me.read_text(encoding="utf-8")
                break
            except FileNotFoundError:
                text = ""
                break
            except PermissionError:
                time.sleep(0.05)
        if text is None:
            raise SystemExit("supervisor.pid stays unreadable; refusing")
        try:
            pid, start = text.split()
            if alive(int(pid), None if start == "None" else int(start)):
                raise SystemExit(f"supervisor already running (pid {pid})")
        except ValueError:
            if not _remnant(me):
                time.sleep(0.5)
                continue
        unlink_retry(me)  # stale: its process is gone
    else:
        raise SystemExit("could not create supervisor.pid")
    emit("supervisor_started", "SUPERVISOR", pid=os.getpid())
    n = 0
    try:
        while not (STATE / "STOP").exists():
            cfg = config()
            try:
                tick(cfg)
            except SystemExit:
                raise
            except Exception as exc:  # noqa: BLE001 - keep the daemon alive, record the fault
                emit("supervisor_error", "SUPERVISOR", error=str(exc)[:400])
            n += 1
            if n % 6 == 1:  # D99: about once a minute
                try:
                    ensure_keeper()
                except Exception as exc:  # noqa: BLE001 - recovery support never stops the supervisor
                    emit("supervisor_error", "SUPERVISOR", error=f"keeper: {exc}"[:400])
            if max_ticks is not None and n >= max_ticks:
                break
            time.sleep(cfg["tick_seconds"])
        emit("supervisor_stopped", "SUPERVISOR", pid=os.getpid(), ticks=n)
    finally:
        unlink_retry(me)


# ---------------------------------------------------------------- CLI
def status() -> None:
    tasks = load_tasks()
    sup = json.loads((STATE / "supervisor.json").read_text(encoding="utf-8")) if (STATE / "supervisor.json").exists() else {}
    sup_alive = alive(sup.get("pid", 0), sup.get("pid_start")) if sup else False
    print(f"supervisor: {'RUNNING' if sup_alive else 'NOT RUNNING'} pid={sup.get('pid')} last_tick={sup.get('last_tick')}"
          f" paused={(STATE / 'PAUSE').exists()} stop_requested={(STATE / 'STOP').exists()}")
    ls = lease_read()
    print(f"architect lease: {ls.get('holder') + ' pid ' + str(ls.get('pid')) + ' ' + ls.get('mode') if ls else 'free'}"
          f" ({'free/stale' if lease_free(config()) else 'held'})")
    print(f"heavy lock: {heavy_state(HEAVY)}")
    print(f"native lane lock: {heavy_state(NATIVE_LOCK)}")
    try:
        import janitor
        bad = sorted(janitor.poisoned_dirs(STATE / "janitor.json"))
        print(f"orphan-held build dirs (avoided): {', '.join(bad) if bad else 'none'}; worker CARGO_TARGET_DIR: {cargo_target_dir()}")
    except Exception:  # noqa: BLE001
        pass
    print(f"pending events: {len(pending_events())}")
    for tid, t in sorted(tasks.items(), key=lambda kv: kv[1].get("priority", 50)):
        extra = ""
        if t.get("state") == "RUNNING":
            extra = f" pid={t.get('runner_pid')} since {t.get('started')}"
        deps = t.get("depends_on") or []
        if deps:
            extra += " deps: " + ", ".join(
                f"{d}({tasks[d].get('state', 'missing') if d in tasks else 'missing'})" for d in deps)
        print(f"  {tid:<16} {t.get('state'):<15} att={t.get('attempts', 0)} {t.get('branch', ''):<14}{extra}")


ATTACH_RE = re.compile(r"^[0-9a-f]{32}\.(png|jpg)$")
MAX_ATTACHMENTS = 4


def attachment_paths(ids: list) -> list[Path]:
    """D183: owner images stored by the API under <state>/attachments/<sha>.<png|jpg>; only those exact names."""
    out = []
    for a in ids or []:
        if isinstance(a, str) and ATTACH_RE.match(a) and (STATE / "attachments" / a).is_file():
            out.append(STATE / "attachments" / a)
    return out[:MAX_ATTACHMENTS]


def deliver_owner_text(text: str, mode: str = "message", command_id: str | None = None,
                       mid: str | None = None, attachments: list | None = None) -> str:
    """Durable owner message/mission: stored under <state>/missions/, announced with an `owner_instruction` trigger
    (wakes the principal) and an `owner.instruction` event (delivery state `queued`). Returns the message id."""
    _need()
    mid = mid or f"{'M' if mode == 'mission' else 'MSG'}-{datetime.now().strftime('%Y%m%dT%H%M%S%f')[:-3]}"
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", mid):
        raise SystemExit("message id: letters, digits, '_', '.', '-' only")
    dest = STATE / "missions" / f"{mid}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise SystemExit(f"message {mid} already delivered")
    dest.write_text(text, encoding="utf-8")
    att = [p.name for p in attachment_paths(attachments or [])]
    emit("owner_instruction", "OWNER", message_id=mid, path=str(dest), chars=len(text), mode=mode,
         command_id=command_id, attachments=att)
    if mode == "plan":
        open_plan_hold(mid)  # D66: supervisor-enforced, not only an instruction to the principal
    if S.event_store:
        record(lambda: [_ev("owner.instruction", {"message_id": mid, "path": str(dest), "chars": len(text),
                                                  "mode": mode, "command_id": command_id},
                            source="owner", actor_role="owner", provenance="owner_stated",
                            correlation_id=command_id, idempotency_key=f"owner:{mid}", content=text[:60000])])
    return mid


def request_principal_cancel(reason: str) -> dict:
    ls = lease_read()
    if not ls or not str(ls.get("holder", "")).startswith("headless-runner") \
            or not alive(ls.get("pid", 0), ls.get("pid_start")):
        return {"accepted": False, "error": "no headless principal is running"}
    (STATE / "CANCEL_PRINCIPAL").write_text(reason[:200], encoding="utf-8")
    return {"accepted": True, "state": "requested", "mechanism": "claude stream-json interrupt"}


def request_task_cancel(tasks: dict, tid: str, reason: str) -> dict:
    """Cancel one task (caller holds state.lock and saves). Not yet dispatched -> CANCELLED. Running -> recorded
    request; the run ends by its owned-process cancellation (D34) or by itself."""
    t = tasks.get(tid)
    if t is None:
        return {"accepted": False, "error": f"unknown task {tid}"}
    if t.get("state") in DISPATCHABLE or t.get("state") in ("RETRY_WAIT", "HOLD"):
        t["state"] = "CANCELLED"
        history(t, f"cancelled before dispatch: {reason}")
        return {"accepted": True, "state": "cancelled_before_dispatch"}
    if t.get("state") != "RUNNING":
        return {"accepted": False, "error": f"{tid} is {t.get('state')}; nothing to cancel"}
    mech = "job object (owned process tree); no graceful in-band cancel for kilo run 7.8.40 (D27, D34)"
    t["cancel_requested"] = mech
    history(t, f"cancel requested: {reason}")
    (STATE / f"CANCEL-{tid}").write_text(reason[:200], encoding="utf-8")  # the run's owner (its runner) acts on it
    cancel_state(tid, "requested", mech, reason=reason[:200])
    return {"accepted": True, "state": "requested", "mechanism": mech}


def deliver_owner_instruction(src: Path, mid: str | None = None) -> str:
    """`orch mission FILE`: a durable owner instruction (D21) through the shared delivery path (D35)."""
    _need()
    mid = deliver_owner_text(src.read_text(encoding="utf-8"), "mission", None, mid)
    return f"delivered owner instruction {mid}: {STATE / 'missions' / (mid + '.md')}"


def plan_holds() -> dict:
    """D66: open plan holds {message_id: {since, ...}}. While any is open, new tasks cannot be dispatched."""
    p = STATE / "plan_holds.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def _save_plan_holds(h: dict) -> None:
    write_json_atomic(STATE / "plan_holds.json", h)


def open_plan_hold(mid: str) -> None:
    h = plan_holds()
    h[mid] = {"since": now()}
    _save_plan_holds(h)
    emit("plan_hold_opened", "OWNER", message_id=mid)


def release_plan_hold(tasks: dict, mid: str, by: str) -> dict:
    """The owner's approval of plan `mid`: close the hold and make the tasks created under it dispatchable."""
    h = plan_holds()
    if mid not in h:
        return {"accepted": False, "error": f"no open plan hold for {mid}", "open": sorted(h)}
    h.pop(mid)
    _save_plan_holds(h)
    released = []
    for tid, t in tasks.items():
        if t.get("plan_hold") == mid:
            t.pop("plan_hold", None)
            if t.get("state") == "HOLD":
                t["state"] = "READY"
                released.append(tid)
            history(t, f"plan {mid} approved by {by}")
    emit("plan_hold_released", "OWNER", message_id=mid, released=",".join(released))
    return {"accepted": True, "plan": mid, "released": released, "still_open": sorted(h)}


def add_task(new: dict) -> None:
    with StateLock():
        tasks = load_tasks()
        if new["id"] in tasks:
            raise SystemExit(f"task {new['id']} exists")
        if new.get("worktree") is not None or new.get("harness") is None:
            why = worktree_refusal(new.get("worktree"))
            if why:  # D118: refused at creation, before any worktree, runner or record exists
                raise SystemExit(f"task {new['id']}: {why}")
        new.setdefault("state", "READY")
        holds = plan_holds()
        if holds and new["state"] in DISPATCHABLE:
            # D66: a plan is awaiting the owner's approval; work added now must not run before that approval.
            mid = sorted(holds, key=lambda k: holds[k].get("since", ""))[-1]
            new["state"], new["plan_hold"] = "HOLD", mid
            history(new, f"held: plan {mid} is awaiting the owner's approval (D66)")
        history(new, "added")
        tasks[new["id"]] = new
        save_tasks(tasks)
    print(f"added {new['id']} ({new['state']})")


def main(argv: list[str] | None = None) -> None:
    configure()
    ensure_dirs()
    ap = argparse.ArgumentParser(prog="orch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    cp = sub.add_parser("cancel-principal", help="interrupt the running headless principal (stream-json mode)")
    cp.add_argument("--reason", default="owner request")
    co = sub.add_parser("command", help="submit an owner command to the durable inbox (executed by the supervisor)")
    co.add_argument("kind"); co.add_argument("--args", default="{}"); co.add_argument("--id", default=None)
    cw = sub.add_parser("cancel", help="request cancellation of a task's worker run")
    cw.add_argument("id"); cw.add_argument("--reason", default="owner request")
    sb = sub.add_parser("sandbox", help="run a command at Low integrity in a fresh clone of a task branch or ref (D81)")
    sb.add_argument("ref", help="task id or git ref/commit in the trusted repository")
    sb.add_argument("--timeout", type=int, default=900)
    sb.add_argument("argv", nargs="+", help="command and arguments (put them after --)")
    mi = sub.add_parser("mission", help="deliver an owner instruction (mission) to the principal")
    mi.add_argument("file"); mi.add_argument("--id", default=None)
    a = sub.add_parser("add"); a.add_argument("file")
    nw = sub.add_parser("new", help="render a worker prompt from the preamble and register a task")
    import make_task
    make_task.add_arguments(nw)
    s = sub.add_parser("set"); s.add_argument("id"); s.add_argument("state"); s.add_argument("--note", default="")
    s.add_argument("--continue-prompt")
    sv = sub.add_parser("supervise"); sv.add_argument("--max-ticks", type=int, default=None)
    w = sub.add_parser("wait-event"); w.add_argument("--timeout", type=float, default=3300)
    k = sub.add_parser("ack"); k.add_argument("ids", nargs="+")
    l = sub.add_parser("lease"); l.add_argument("op", choices=["acquire", "release", "show", "heartbeat"])
    l.add_argument("--holder", default="interactive"); l.add_argument("--pid", type=int, default=0)
    l.add_argument("--mode", default="interactive")
    h = sub.add_parser("heavy"); h.add_argument("op", choices=["acquire", "release", "show"])
    h.add_argument("--package", default=""); h.add_argument("--summary", default=""); h.add_argument("--pid", type=int, default=0)
    h.add_argument("--lane", choices=["heavy", "native"], default="heavy")
    for c in ("pause", "resume", "stop"):
        sub.add_parser(c)
    r = sub.add_parser("_runworker"); r.add_argument("rest", nargs=5)
    ra = sub.add_parser("_runarchitect"); ra.add_argument("out"); ra.add_argument("args_json")
    rv = sub.add_parser("_runverify"); rv.add_argument("criterion"); rv.add_argument("name")
    gt = sub.add_parser("gate", help="D115: run the merge gate on the current base head (supervisor-owned; a "
                                     "gate_finished event reports the verdict)")
    gt.add_argument("--task", default="GATE"); gt.add_argument("--note", default="")
    rt = sub.add_parser("retention", help="D200: show (default) or apply the janitor's worktree retention now")
    rt.add_argument("--apply", action="store_true", help="remove the worktrees listed (finished, merged, clean, old)")
    ra.add_argument("prompt_file")
    ns = ap.parse_args(argv)
    if ns.cmd in ("set", "add", "new", "mission"):
        ACTOR["by"] = f"cli:{ns.cmd}"

    if ns.cmd == "status":
        status()
    elif ns.cmd == "cancel-principal":
        r = request_principal_cancel(ns.reason)
        if not r["accepted"]:
            raise SystemExit(r["error"])
        print("cancel requested; the runner delivers the interrupt and records each state (cancel_state events)")
    elif ns.cmd == "sandbox":
        sys.exit(sandbox_run(ns.ref, ns.argv, ns.timeout))
    elif ns.cmd == "cancel":
        with StateLock():
            tasks = load_tasks()
            r = request_task_cancel(tasks, ns.id, ns.reason)
            if not r["accepted"]:
                raise SystemExit(r["error"])
            save_tasks(tasks)
        print(f"{ns.id}: {r['state']}" + (f" ({r['mechanism']})" if r.get("mechanism") else ""))
    elif ns.cmd == "command":
        import commands
        import uuid
        args = json.loads(ns.args)
        errs = commands.validate(ns.kind, args)
        if errs:
            raise SystemExit("invalid command: " + "; ".join(errs))
        st = event_store()
        if st is None:
            raise SystemExit("commands need the event store (event_store: true)")
        agent = "principal" if os.environ.get("ADCC_ROLE") == "principal" else (
            "worker" if os.environ.get("ADCC_TASK_ID") else None)
        if agent and ns.kind in commands.OWNER_ONLY:
            raise SystemExit(f"refusing: {ns.kind} is an owner decision and cannot be submitted from a managed "
                             f"{agent} (D72)")
        if agent == "worker" and ns.kind in commands.WORKER_REFUSED:
            raise SystemExit(f"refusing: {ns.kind} is never available to a worker (D192)")
        r = st.submit_command(ns.id or str(uuid.uuid4()), ns.kind, args, agent or "cli")
        print(json.dumps({k: r[k] for k in ("command_id", "kind", "state", "duplicate")}))
    elif ns.cmd == "mission":
        print(deliver_owner_instruction(Path(ns.file), ns.id))
    elif ns.cmd == "add":
        add_task(json.loads(Path(ns.file).read_text(encoding="utf-8")))
    elif ns.cmd == "new":
        add_task(make_task.build(ns))
    elif ns.cmd == "set":
        try:
            set_task_state(ns.id, ns.state, ns.note, ns.continue_prompt)
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(f"{ns.id} -> {ns.state}")
    elif ns.cmd == "supervise":
        supervise(ns.max_ticks)
    elif ns.cmd == "wait-event":
        end = time.time() + ns.timeout
        while time.time() < end:
            evs = [e for e in pending_events() if e["kind"] in TRIGGER_KINDS | {"architect_run_ended", "worker_fast_fail_retry"}]
            if evs:
                for e in evs:
                    print(json.dumps({k: v for k, v in e.items() if k != "acked"}, ensure_ascii=True))
                return
            time.sleep(S.wait_event_poll_seconds)
        print("wait-event: timeout, no new events")
    elif ns.cmd == "ack":
        ack(ns.ids)
    elif ns.cmd == "lease":
        if ns.op == "acquire":
            lease_acquire(ns.holder, ns.pid, ns.mode)
        elif ns.op == "heartbeat":
            ls = lease_read()
            if not ls or ls.get("holder") != ns.holder:
                raise SystemExit("not the lease holder")
            ls["heartbeat_epoch"] = time.time()
            write_json_atomic(LEASE, ls)
        elif ns.op == "release":
            ls = lease_read()
            if ls and ls.get("holder") == ns.holder:
                LEASE.unlink()
        print(json.dumps(lease_read(), indent=2))
    elif ns.cmd == "heavy":
        if ns.op == "acquire":
            lock = lane_file(ns.lane)
            ok = heavy_acquire(ns.package, ns.summary, ns.pid or session_ancestor(os.getpid()), lock)
            print("acquired" if ok else f"busy: {heavy_state(lock)}")
            sys.exit(0 if ok else 3)
        elif ns.op == "release":
            lock = lane_file(ns.lane)
            if lock.exists() and ns.package and lock.read_text(encoding="utf-8").startswith(ns.package + " "):
                lock.unlink()
                print("released")
            else:
                print(f"not released: {heavy_state(lock)}")
        else:
            print(f"heavy: {heavy_state(HEAVY)}")
            print(f"native: {heavy_state(NATIVE_LOCK)}")
    elif ns.cmd == "pause":
        (STATE / "PAUSE").write_text(now())
    elif ns.cmd == "resume":
        (STATE / "PAUSE").unlink(missing_ok=True)
        (STATE / "STOP").unlink(missing_ok=True)
    elif ns.cmd == "stop":
        (STATE / "STOP").write_text(now())
    elif ns.cmd == "_runworker":
        runworker(*ns.rest)
    elif ns.cmd == "_runarchitect":
        runarchitect(ns.out, ns.args_json, ns.prompt_file)
    elif ns.cmd == "_runverify":
        runverify(ns.criterion, ns.name)
    elif ns.cmd == "gate":
        gid = request_gate(ns.task, ns.note)
        print(f"gate {gid} requested for {ns.task}; the supervisor starts it on its next tick and reports "
              f"gate_finished (you may end this activation)")
    elif ns.cmd == "retention":
        print(json.dumps(retention_pass(config(), apply=ns.apply, force=True), indent=2))


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    main()
