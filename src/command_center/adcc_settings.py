"""The single configuration interface of the AI Development Command Center.

One JSON file describes an installation (paths, binaries, repository, lanes, naming). Its location:

  1. the environment variable ``ADCC_CONFIG`` (absolute or relative to the current directory), else
  2. ``command_center.json`` in the current working directory.

The resolved absolute path is written back into ``os.environ["ADCC_CONFIG"]`` so every detached
runner the supervisor starts (whose working directory is a task worktree) reads the same file.

Relative paths inside the file resolve against the directory that contains the file. The state
directory defaults to ``state`` beside the config file. See ``config/command_center.example.json``
and docs/ARCHITECTURE.md for every key.

Two layers of configuration exist, exactly as in the original harness:

* **installation** (this file, read once per process): paths, binaries, repository, naming;
* **runtime knobs** (``<state_dir>/config.json``, re-read every supervisor tick): max_workers, tick,
  retry/backoff, auto_architect, ... Defaults for runtime knobs come from ``DEFAULT_RUNTIME`` updated
  by the ``runtime`` block of this file; ``<state_dir>/config.json`` overrides both. The headless
  architect runner writes ``architect_session`` into ``<state_dir>/config.json``.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ENV_VAR = "ADCC_CONFIG"
DEFAULT_FILE = "command_center.json"

#: Runtime knobs (re-read every tick). Values are those of the original harness unless noted.
DEFAULT_RUNTIME = {
    "max_workers": 3,
    "model": "<provider/model-id>",          # worker model id passed to `<worker> run -m`
    "tick_seconds": 30,
    "fast_fail_seconds": 120,                # exit sooner than this with an error -> bounded auto-retry
    "max_auto_retries": 3,
    # D105 (MORN §3-§5, §12): network-aware failures and the principal circuit breaker. A fast worker failure probes
    # its provider's host once (TCP; through HTTPS_PROXY when set); unreachable -> RETRY_WAIT "network" with backoff,
    # not counted as a retry, bounded by network_wait_max_seconds. No continuous connectivity checks.
    "network_probe_hosts": {"deepseek": "api.deepseek.com:443", "anthropic": "api.anthropic.com:443",
                            "codex": "chatgpt.com:443", "openrouter": "openrouter.ai:443"},
    "network_wait_max_seconds": 7200,
    "principal_breaker_repeats": 3,          # activations on an unchanged pending-event set before the breaker opens
    "retry_backoff_seconds": [120, 600, 1800],
    "auto_architect": False,                 # spawn a headless architect when events wait and the lease is free
    "architect_model": "<architect-model-id>",
    "architect_permission_mode": "auto",
    "architect_max_activations_per_day": 12,
    "architect_advisor": None,               # e.g. "fable": adds `--advisor <value>`; None = no advisor (D14)
    "architect_extra_args": [],
    "architect_stream_input": False,         # D27: --input-format stream-json (enables orch cancel-principal)
    "task_timeout_seconds": 0,               # D34: wall-clock limit per worker run (0 = none); init writes 14400
    "stall_seconds": 0,                      # D34: no log growth and < stall_cpu_seconds CPU for this long = stalled
    "stall_cpu_seconds": 2.0,
    "enforce_write_scopes": False,           # D25: serialize tasks whose write_scope overlaps (missing = everything)
    "auth_route": None,                      # D25: e.g. {"claude": {"auth": "subscription"}, "kilo": {"providers": ["deepseek"]}}              # extra argv for the architect, e.g. ["--strict-mcp-config"] (D13)
    "lease_stale_seconds": 5400,
    "worker_overrun_hours": 6,
    "housekeeping_every_ticks": 10,          # original: every 10th tick (first tick included)
    "janitor": {},                           # janitor thresholds (min_age_s, idle_window_s, idle_cpu_s)
    "worktree_retention_days": 2,            # D200 (owner): remove finished, merged, clean worktrees this old; 0 = off
    "retention_every_s": 3600,               # D200: at most one worktree retention pass per this many seconds
    "execution": {},
    # D62 (D14): providers a worker model may use without a new billing authorization. Owner-editable; adding a
    # billed provider here IS the owner's authorization. Local providers never bill.
    "allowed_worker_providers": ["deepseek", "ollama", "lmstudio", "llamacpp"],
    "local_max_workers": 1,                  # D61: concurrent workers on a local model (ollama/..., lmstudio/...)
    "local_min_free_ram_gb": 4,              # D61: do not start a local worker below this much free RAM
    "local_context": 32768,                  # D61: context Kilo is told (client-side; the server decides what it serves)
    "local_max_output": 4096,
    "local_endpoints": {},                   # D61: {"ollama": "http://127.0.0.1:11434"} overrides; loopback only
    "local_allow_load": False,               # D64: may NEXUS ask LM Studio to load a model on demand? (owner opt-in)
    "local_request_timeout_ms": 3600000,     # D65: per-request timeout for local runtimes (CPU prefill can be slow)
    "local_lean_agent": False,               # D68/D69: opt-in lean Kilo agent (short prompt, minimal tools)
    "goal_verifications": {},               # D53 G2b: OWNER allow-list {name: {argv: [...], timeout_s, max_output_kb}}
    "visual_max_mb": 2048,                   # D58: refuse new captures when <state>/visual/ PNGs exceed this
    "stall_alert_minutes": 10,               # D174: "work is waiting and nobody is acting" alert threshold
    "stall_realert_minutes": 240,            # D202: repeat the stuck notification this often while one episode lasts
    "worker_stall_minutes": 30,              # D189: a running worker silent and idle this long is reported stalled
    "principal_weekly_reserve": 0.9,         # D159/D166 (owner A4): park the principal at this share of the weekly Claude cap
    "goal_continuation": False,              # D53 G3: wake the principal for active goals with unmet criteria (opt-in)
    "goal_continue_cooldown_s": 900,         # minimum time between continuations of one goal
    "goal_max_continuations": 10,            # default per-goal limit (a goal's limits.max_continuations overrides)
    "goal_no_progress_limit": 3,             # continuations without measurable progress before the goal is blocked                         # D46: {"principal"|"worker": {"reasoning_effort": "<exact token>"}}; {} = no flag (harness default)
}

#: Installation defaults. Every hardcoded constant of the original orch.py lives here.
DEFAULT_INSTALL = {
    "root": ".",                             # workspace root: lock dir, build dirs and worktrees live under it
    "state_dir": "state",
    "repo": None,                            # git repository worktrees are created from (required for dispatch)
    "base_branch": "main",                   # default base for new task branches (original: an integration branch)
    "worktree_parent": None,                 # default: root
    "worktree_prefix": "wt-",
    "worktree_links": [],                    # relative dirs junctioned from main_checkout into each new worktree
    "main_checkout": None,                   # cwd of the headless architect (default: repo)
    "python": None,                          # interpreter for detached runners (default: the running one)
    "worker_command": ["kilo"],              # argv prefix of the worker CLI; '<prefix> run --format json ...'
    "architect_command": ["claude"],         # argv prefix of the architect CLI; '<prefix> -p --model ...'
    "session_process_names": None,           # default: basenames of worker/architect executables
    "extra_path": [],                        # prepended to PATH for workers
    "set_cargo_target_dir": True,
    "cargo_target_prefix": "cargo-target-ws",
    "build_dir_patterns": ["cargo-target-[^/]+/", "wt-[^/]+/.*?/target/"],  # janitor ownership, relative to root
    "lock_dir": "locks",
    "heavy_lock": None,                      # default: <root>/<lock_dir>/HEAVY.lock
    "native_lock": None,                     # default: <root>/<lock_dir>/NATIVE.lock
    "lane_queue_stale_seconds": 600,
    "state_lock_timeout_seconds": 60,
    "wait_event_poll_seconds": 20,
    "guard_loaded_marker": "~/.config/kilo/content-free-guard.loaded",
    "architect_prompt_file": None,           # default: <state_dir>/architect_prompt.md
    "preamble_file": None,                   # worker contract template; default: <state_dir>/prompts/_preamble.md
    "privacy_guard_script": None,            # default: <this project>/privacy/content_free.py
    "export_task_env": True,                 # addition: ADCC_TASK_ID/ADCC_STATE_DIR/ADCC_DONE_FILE in worker env
    "event_store": False,
    "scheduler_authority": "json",           # D35: "sqlite" = SQLite registry is authoritative, tasks.json an export                    # SQLite event store <state>/dcc.sqlite3 (D20, D22); dcc init enables it
    "project_id": None,                      # default: DCC_PROJECT_ID, else the state directory's parent name
    "native": {
        "instances_root": None,              # default: <root>/native-instances
        "isolation_env": {"APPDATA": "roaming", "LOCALAPPDATA": "local", "WEBVIEW2_USER_DATA_FOLDER": "wv2"},
        "browser_args": "",                  # prepended to --remote-debugging-port when --cdp is used
        "app_window_classes": ["Tauri Window"],
        "internal_window_classes": ["Tao Thread Event Target", "MSCTFIME UI", "IME"],
        "app_exe_name_patterns": [],         # lower-case substrings; empty = abandoned-window sweep disabled
        "webview_exe": "msedgewebview2.exe",
        "abandoned_min_age_s": 1800,
    },
    "runtime": {},
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Settings:
    """Resolved installation settings. All paths are absolute ``Path`` objects."""

    def __init__(self, data: dict, config_file: Path | None):
        self.raw = data
        self.config_file = config_file
        base = config_file.parent if config_file else Path.cwd()
        self.base = base

        def p(value, default: Path | None = None) -> Path | None:
            if value in (None, ""):
                return default
            v = Path(os.path.expandvars(os.path.expanduser(str(value))))
            return (v if v.is_absolute() else base / v).resolve()

        self.root = p(data["root"])
        self.state = p(data["state_dir"])
        self.repo = p(data.get("repo"))
        self.base_branch = data["base_branch"]
        self.worktree_parent = p(data.get("worktree_parent"), self.root)
        self.worktree_prefix = data["worktree_prefix"]
        self.worktree_links = list(data.get("worktree_links") or [])
        self.main_checkout = p(data.get("main_checkout"), self.repo or self.root)
        self.python = data.get("python") or sys.executable
        self.worker_command = [str(x) for x in data["worker_command"]]
        self.architect_command = [str(x) for x in data["architect_command"]]
        names = data.get("session_process_names")
        if not names:
            names = [Path(c[0]).name.lower() for c in (self.worker_command, self.architect_command) if c]
            names = [n if n.endswith(".exe") else n + ".exe" for n in names]
        self.session_process_names = {n.lower() for n in names}
        self.extra_path = [str(x) for x in data.get("extra_path") or []]
        self.set_cargo_target_dir = bool(data.get("set_cargo_target_dir", True))
        self.cargo_target_prefix = data["cargo_target_prefix"]
        self.build_dir_patterns = list(data["build_dir_patterns"])
        lock_dir = self.root / data["lock_dir"]
        self.heavy_lock = p(data.get("heavy_lock"), lock_dir / "HEAVY.lock")
        self.native_lock = p(data.get("native_lock"), lock_dir / "NATIVE.lock")
        self.lane_queue_stale_seconds = float(data["lane_queue_stale_seconds"])
        self.state_lock_timeout_seconds = float(data["state_lock_timeout_seconds"])
        self.wait_event_poll_seconds = float(data["wait_event_poll_seconds"])
        self.guard_loaded_marker = p(data.get("guard_loaded_marker"))
        self.architect_prompt_file = p(data.get("architect_prompt_file"), self.state / "architect_prompt.md")
        self.preamble_file = p(data.get("preamble_file"), self.state / "prompts" / "_preamble.md")
        project = Path(__file__).resolve().parents[2]
        self.privacy_guard_script = p(data.get("privacy_guard_script"), project / "privacy" / "content_free.py")
        self.export_task_env = bool(data.get("export_task_env", True))
        self.event_store = bool(data.get("event_store", False))
        self.scheduler_authority = str(data.get("scheduler_authority", "json"))
        self.project_id = data.get("project_id")
        nat = data["native"]
        self.native = dict(nat)
        self.native_instances_root = p(nat.get("instances_root"), self.root / "native-instances")
        self.runtime_defaults = _merge(DEFAULT_RUNTIME, data.get("runtime") or {})


def _refuse_placeholders(value, key: str) -> None:
    """Fail fast when a value copied from the example still holds a '<placeholder>'."""
    if isinstance(value, dict):
        for k, v in value.items():
            if not str(k).startswith("_"):
                _refuse_placeholders(v, f"{key}.{k}" if key else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _refuse_placeholders(v, f"{key}[{i}]")
    elif isinstance(value, str) and value.strip().startswith("<"):
        raise SystemExit(f"configuration key '{key}' still holds a placeholder: {value}")


def config_path() -> Path | None:
    value = os.environ.get(ENV_VAR)
    path = Path(value) if value else Path.cwd() / DEFAULT_FILE
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve() if path.is_file() else None


def load(path: str | os.PathLike | None = None) -> Settings:
    """Load the installation settings and pin ``ADCC_CONFIG`` for child processes."""
    if path is not None:
        cfg_file = Path(path).resolve()
        if not cfg_file.is_file():
            raise SystemExit(f"configuration file not found: {cfg_file}")
    else:
        cfg_file = config_path()
        if cfg_file is None:
            raise SystemExit(
                f"no configuration: set {ENV_VAR} or place {DEFAULT_FILE} in the current directory "
                "(template: config/command_center.example.json)")
    data = json.loads(cfg_file.read_text(encoding="utf-8"))
    data = {k: v for k, v in data.items() if not k.startswith("_")}
    _refuse_placeholders(data, "")
    merged = _merge(DEFAULT_INSTALL, data)
    os.environ[ENV_VAR] = str(cfg_file)
    return Settings(merged, cfg_file)
