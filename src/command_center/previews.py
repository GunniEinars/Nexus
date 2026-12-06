"""Per-task application previews on loopback (mission R1, WS4; DECISIONS D81).

A preview is an owner-declared application command that is started for one task, on a free loopback
port, and becomes usable when its HTTP readiness path answers. This module owns the lifecycle only:
configuration validation, port allocation, readiness, status, stop, teardown and reaping. It performs
**no process management of its own**. Every start goes through the injected ``launcher``; the NEXUS
principal binds that launcher to the owned-job / Low-integrity path (D81), and tests bind it to a stub.
Nothing here reads ``os.environ``: the manager passes exactly the ``base_env`` it was given plus the
preview's ``port_env``.

Safety boundaries:
- loopback only (``127.0.0.1``): a different host is refused, the default HTTP client refuses a URL
  that is not loopback, and redirects are never followed;
- ``argv`` is an argument list, never a shell string;
- records are bounded (oldest ended records are evicted first) and ``detail`` is bounded to 300 chars.

States: ``starting`` (internal, visible only to concurrent readers), ``ready``, ``timeout``,
``exited``, ``failed`` and ``stopped``. Only ``starting`` and ``ready`` are live; ending a preview
releases its port for allocation. ``reap()`` turns a live preview whose process ended on its own into
``exited``; call it before ``status()`` for a fresh view.
"""
from __future__ import annotations

import http.client
import math
import re
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

#: Loopback address every preview is bound to. The host is not configurable.
HOST = "127.0.0.1"

MAX_PREVIEWS = 16
MAX_ARGV = 64
MAX_ARG_CHARS = 1024
MAX_READY_PATH_CHARS = 512
DEFAULT_TIMEOUT_S = 30.0
MIN_TIMEOUT_S = 1.0
MAX_TIMEOUT_S = 300.0
MAX_DETAIL_CHARS = 300
MAX_RECORDS_DEFAULT = 200

DEFAULT_PORT_RANGE = (41000, 41999)

#: Readiness poll interval and per-attempt HTTP timeout (short so stop/status stay responsive).
READY_POLL_S = 0.1
HTTP_ATTEMPT_S = 0.5

_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
_PORT_ENV_RE = re.compile(r"[A-Z_][A-Z0-9_]{0,63}")
_SPEC_KEYS = frozenset({"argv", "port_env", "ready_path", "timeout_s"})
_LIVE_STATES = frozenset({"starting", "ready"})


class PreviewHandle(Protocol):
    """The handle an injected launcher returns (documented duck type)."""

    pid: int

    def poll(self) -> int | None:
        """Exit code when the process has ended, ``None`` while it is running."""

    def terminate(self) -> None:
        """Stop the process. The launcher owns the mechanism (D81); this module never kills by PID."""


class Launcher(Protocol):
    """Injected process starter: argument list, working directory and the exact environment to use."""

    def __call__(self, argv: list[str], cwd: Path, env: dict[str, str]) -> PreviewHandle:
        ...


@dataclass(frozen=True)
class PreviewSpec:
    """One validated owner-config preview declaration."""

    argv: tuple[str, ...]
    port_env: str
    ready_path: str
    timeout_s: float = DEFAULT_TIMEOUT_S


@dataclass
class _Entry:
    """Internal record; ``handle`` is never exposed through ``status``."""

    seq: int
    task_id: str
    name: str
    state: str
    port: int
    pid: int | None
    started_at: str
    ready_at: str | None = None
    ended_at: str | None = None
    detail: str = ""
    url: str | None = None
    handle: PreviewHandle | None = field(default=None, repr=False)


def _utc_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _bounded(text: object) -> str:
    return str(text)[:MAX_DETAIL_CHARS]


def _validate_argv(name: str, argv: object) -> tuple[str, ...]:
    if not isinstance(argv, list):
        raise ValueError(
            f"preview {name!r}: argv must be a list of strings (a shell command string is refused)")
    if not argv:
        raise ValueError(f"preview {name!r}: argv must not be empty")
    if len(argv) > MAX_ARGV:
        raise ValueError(f"preview {name!r}: argv has {len(argv)} items; the maximum is {MAX_ARGV}")
    for index, item in enumerate(argv):
        if not isinstance(item, str) or not item:
            raise ValueError(f"preview {name!r}: argv[{index}] must be a non-empty string")
        if len(item) > MAX_ARG_CHARS:
            raise ValueError(
                f"preview {name!r}: argv[{index}] is {len(item)} chars; the maximum is {MAX_ARG_CHARS}")
        if "\x00" in item:
            raise ValueError(f"preview {name!r}: argv[{index}] contains a NUL byte")
    return tuple(argv)


def _validate_ready_path(name: str, path: object) -> str:
    if not isinstance(path, str):
        raise ValueError(f"preview {name!r}: ready_path must be a string")
    if len(path) > MAX_READY_PATH_CHARS:
        raise ValueError(
            f"preview {name!r}: ready_path is {len(path)} chars; the maximum is {MAX_READY_PATH_CHARS}")
    if not path.startswith("/"):
        raise ValueError(f"preview {name!r}: ready_path must start with '/' (no scheme or host)")
    if "//" in path:
        raise ValueError(f"preview {name!r}: ready_path must not contain '//' (no scheme or host)")
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in path):
        raise ValueError(f"preview {name!r}: ready_path must not contain whitespace or control characters")
    return path


def parse_previews(cfg: object) -> dict[str, PreviewSpec]:
    """Validate the owner's ``previews`` object strictly and return ``name -> PreviewSpec``.

    Raises ``ValueError`` with the preview name and field on any deviation. Unknown fields are refused
    so a typo cannot silently disable a bound.
    """
    if not isinstance(cfg, dict):
        raise ValueError("previews must be an object mapping preview name to its spec")
    if len(cfg) > MAX_PREVIEWS:
        raise ValueError(f"at most {MAX_PREVIEWS} previews are allowed (got {len(cfg)})")

    out: dict[str, PreviewSpec] = {}
    for name, raw in cfg.items():
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
            raise ValueError(f"invalid preview name {name!r}: must match {_NAME_RE.pattern}")
        if not isinstance(raw, dict):
            raise ValueError(f"preview {name!r}: spec must be an object")
        unknown = [key for key in raw if key not in _SPEC_KEYS]
        if unknown:
            raise ValueError(f"preview {name!r}: unknown field(s) {', '.join(repr(k) for k in unknown)}")
        for required in ("argv", "port_env", "ready_path"):
            if required not in raw:
                raise ValueError(f"preview {name!r}: missing {required!r}")

        argv = _validate_argv(name, raw["argv"])

        port_env = raw["port_env"]
        if not isinstance(port_env, str) or not _PORT_ENV_RE.fullmatch(port_env):
            raise ValueError(
                f"preview {name!r}: port_env must match {_PORT_ENV_RE.pattern}, got {port_env!r}")

        ready_path = _validate_ready_path(name, raw["ready_path"])

        timeout = raw.get("timeout_s", DEFAULT_TIMEOUT_S)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError(f"preview {name!r}: timeout_s must be a number")
        timeout = float(timeout)
        if not math.isfinite(timeout) or not (MIN_TIMEOUT_S <= timeout <= MAX_TIMEOUT_S):
            raise ValueError(
                f"preview {name!r}: timeout_s must be between {MIN_TIMEOUT_S:g} and {MAX_TIMEOUT_S:g} "
                f"seconds, got {timeout!r}")

        out[name] = PreviewSpec(argv=argv, port_env=port_env, ready_path=ready_path, timeout_s=timeout)
    return out


def default_http_get(url: str, timeout: float = 1.0) -> int:
    """GET ``url`` and return its status code without following redirects.

    Only loopback ``http`` URLs are accepted; anything else raises ``ValueError``. The request uses
    ``http.client.HTTPConnection("127.0.0.1", port)`` and never reaches a remote host.
    """
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname != HOST or parts.username is not None or parts.password is not None:
        raise ValueError(f"readiness URL must be http on {HOST}, got {url!r}")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"readiness URL has an invalid port: {url!r}") from exc
    if port is None:
        raise ValueError(f"readiness URL has no port: {url!r}")
    target = parts.path or "/"
    if parts.query:
        target += "?" + parts.query
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        conn.request("GET", target)
        response = conn.getresponse()
        return int(response.status)       # 3xx is returned as-is; redirects are never followed
    finally:
        conn.close()


def _port_is_free(port: int) -> bool:
    """Bind-probe on loopback. No SO_REUSEADDR, so an externally held port is detected."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((HOST, port))
    except OSError:
        return False
    finally:
        sock.close()
    return True


def _safe_terminate(handle: PreviewHandle | None) -> str | None:
    """Terminate through the injected handle, returning the error text on failure."""
    if handle is None:
        return None
    try:
        handle.terminate()
    except Exception as exc:  # noqa: BLE001 - reported in the record, never swallowed silently
        return _bounded(exc)
    return None


def _poll_handle(handle: PreviewHandle) -> int | None:
    return handle.poll()


class PreviewManager:
    """Lifecycle manager for per-task previews; all process work goes through ``launcher``."""

    def __init__(self, launcher: Launcher, *, host: str = HOST,
                 port_range: tuple[int, int] = DEFAULT_PORT_RANGE, clock=time.monotonic,
                 http_get=None, base_env: dict[str, str] | None = None,
                 max_records: int = MAX_RECORDS_DEFAULT):
        if not callable(launcher):
            raise TypeError("launcher must be callable")
        if host != HOST:
            raise ValueError(f"previews are loopback only: host must be {HOST!r}, got {host!r}")
        try:
            low, high = port_range
        except (TypeError, ValueError) as exc:
            raise ValueError("port_range must be a (low, high) pair") from exc
        if (isinstance(low, bool) or isinstance(high, bool) or not isinstance(low, int)
                or not isinstance(high, int) or not (1 <= low <= high <= 65535)):
            raise ValueError(f"port_range must be 1 <= low <= high <= 65535, got {port_range!r}")
        if not callable(clock):
            raise TypeError("clock must be callable")
        if http_get is not None and not callable(http_get):
            raise TypeError("http_get must be callable")
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise ValueError(f"max_records must be a positive integer, got {max_records!r}")
        if base_env is not None:
            if not isinstance(base_env, dict):
                raise TypeError("base_env must be a mapping of strings")
            for key, value in base_env.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    raise TypeError("base_env must be a mapping of strings")

        self._launcher = launcher
        self._clock = clock
        self._http_get = http_get or default_http_get
        self._base_env = dict(base_env or {})
        self._low, self._high = low, high
        self._max_records = max_records
        self._lock = threading.Lock()
        self._entries: list[_Entry] = []
        self._seq = 0

    # ------------------------------------------------------------------ public lifecycle
    def start(self, task_id: str, name: str, spec: PreviewSpec, cwd) -> dict:
        """Start one preview and wait for readiness. Returns its status record."""
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("task_id must be a non-empty string")
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
            raise ValueError(f"invalid preview name {name!r}: must match {_NAME_RE.pattern}")
        if not isinstance(spec, PreviewSpec):
            raise TypeError("spec must be a PreviewSpec from parse_previews()")
        cwd = Path(cwd)

        pid_error_handle: PreviewHandle | None = None
        with self._lock:
            if any(entry.task_id == task_id and entry.name == name and entry.state in _LIVE_STATES
                   for entry in self._entries):
                raise ValueError(f"preview {task_id!r}/{name!r} is already live")
            port = self._allocate_port_locked()
            self._seq += 1
            entry = _Entry(seq=self._seq, task_id=task_id, name=name, state="starting", port=port,
                           pid=None, started_at=_utc_now())
            self._entries.append(entry)
            self._evict_locked()

            env = dict(self._base_env)
            env[spec.port_env] = str(port)
            # The launcher is called under the lock so a concurrent stop sees the handle atomically.
            # The lock is released before the readiness wait, as required.
            try:
                handle = self._launcher(list(spec.argv), cwd, env)
            except Exception as exc:  # noqa: BLE001 - recorded as a failed start
                self._end_locked(entry, "failed", f"launcher failed: {exc}")
                return self._public(entry)

            entry.handle = handle
            try:
                entry.pid = int(handle.pid)
            except Exception:  # noqa: BLE001 - malformed launcher handle
                pid_error_handle = handle
                entry.handle = None
                self._end_locked(entry, "failed", "launcher returned a handle without an integer pid")
            else:
                entry.url = f"http://{HOST}:{port}/"

        if pid_error_handle is not None:
            error = _safe_terminate(pid_error_handle)
            if error:
                with self._lock:
                    entry.detail = _bounded(
                        f"launcher returned a handle without an integer pid; terminate failed: {error}")
            return self._public(entry)

        # Never hold the lock across the readiness wait.
        try:
            self._await_ready(entry, spec, handle)
        except Exception as exc:  # noqa: BLE001 - a misbehaving handle is a failed start
            detail = f"launcher handle failed: {exc}"
            with self._lock:
                failure_handle = handle if entry.state in _LIVE_STATES else None
                if failure_handle is not None:
                    self._end_locked(entry, "failed", detail)
            if failure_handle is not None:
                termination_error = _safe_terminate(handle)
                if termination_error:
                    with self._lock:
                        entry.detail = _bounded(detail + f"; terminate failed: {termination_error}")
        return self._public(entry)

    def status(self, task_id: str | None = None) -> list[dict]:
        """Current records (all tasks, or one task). Call ``reap()`` first for a fresh view."""
        with self._lock:
            return [self._public(entry) for entry in self._entries
                    if task_id is None or entry.task_id == task_id]

    def stop(self, task_id: str, name: str) -> dict:
        """Stop the live preview ``(task_id, name)``. Unknown or already-ended pairs raise ``KeyError``."""
        with self._lock:
            entry = self._find_live_locked(task_id, name)
            if entry is None:
                raise KeyError(f"no live preview {task_id!r}/{name!r}")
            handle = entry.handle
            self._end_locked(entry, "stopped", "stopped")
        error = _safe_terminate(handle)
        if error:
            with self._lock:
                entry.detail = _bounded(f"stopped; terminate failed: {error}")
        return self._public(entry)

    def teardown_task(self, task_id: str) -> int:
        """Stop every live preview of ``task_id``; returns how many were stopped."""
        with self._lock:
            entries = [entry for entry in self._entries
                       if entry.task_id == task_id and entry.state in _LIVE_STATES]
            handles = []
            for entry in entries:
                handles.append(entry.handle)
                self._end_locked(entry, "stopped", "stopped (task teardown)")
        for entry, handle in zip(entries, handles):
            error = _safe_terminate(handle)
            if error:
                with self._lock:
                    entry.detail = _bounded(f"stopped (task teardown); terminate failed: {error}")
        return len(entries)

    def reap(self) -> None:
        """Mark live previews whose process has ended as ``exited`` and release their ports."""
        with self._lock:
            candidates = [(entry, entry.handle) for entry in self._entries
                          if entry.state in _LIVE_STATES and entry.handle is not None]
        for entry, handle in candidates:
            try:
                code = _poll_handle(handle)
            except Exception:  # noqa: BLE001 - a status probe must not break reaping others
                continue
            if code is None:
                continue
            with self._lock:
                if entry.state in _LIVE_STATES and entry.handle is handle:
                    self._end_locked(entry, "exited", f"process exited (code {code})")

    # ------------------------------------------------------------------ internals
    def _await_ready(self, entry: _Entry, spec: PreviewSpec, handle: PreviewHandle) -> None:
        deadline = self._clock() + spec.timeout_s
        ready_url = f"http://{HOST}:{entry.port}{spec.ready_path}"
        while True:
            with self._lock:
                if entry.state != "starting":
                    return                       # stopped or reaped by another caller
            code = _poll_handle(handle)
            if code is not None:
                with self._lock:
                    if entry.state == "starting":
                        self._end_locked(entry, "exited", f"process exited before ready (code {code})")
                return

            remaining = deadline - self._clock()
            if remaining <= 0:
                self._timeout_entry(entry, spec, handle)
                return

            attempt_timeout = min(HTTP_ATTEMPT_S, max(0.05, remaining))
            status = None
            try:
                status = self._http_get(ready_url, timeout=attempt_timeout)
            except Exception:  # noqa: BLE001 - not answering yet is the normal pre-ready state
                status = None
            if isinstance(status, int) and not isinstance(status, bool) and 200 <= status < 400:
                with self._lock:
                    if entry.state == "starting":
                        entry.state = "ready"
                        entry.ready_at = _utc_now()
                        entry.detail = "ready"
                return

            now = self._clock()
            if now >= deadline:
                self._timeout_entry(entry, spec, handle)
                return
            time.sleep(min(READY_POLL_S, max(0.0, deadline - now)))

    def _timeout_entry(self, entry: _Entry, spec: PreviewSpec, handle: PreviewHandle) -> None:
        detail = f"readiness timed out after {spec.timeout_s:g}s"
        with self._lock:
            if entry.state != "starting":
                return                        # stopped by another caller; it owns termination
            self._end_locked(entry, "timeout", detail)
        termination_error = _safe_terminate(handle)
        if termination_error:
            with self._lock:
                entry.detail = _bounded(f"{detail}; terminate failed: {termination_error}")

    def _allocate_port_locked(self) -> int:
        held = {entry.port for entry in self._entries if entry.state in _LIVE_STATES}
        for port in range(self._low, self._high + 1):
            if port in held:
                continue
            if _port_is_free(port):
                return port
        raise RuntimeError(f"no free loopback port in range {self._low}-{self._high}")

    def _find_live_locked(self, task_id: str, name: str) -> _Entry | None:
        return next((entry for entry in self._entries
                     if entry.task_id == task_id and entry.name == name and entry.state in _LIVE_STATES), None)

    def _end_locked(self, entry: _Entry, state: str, detail: object) -> None:
        entry.state = state
        entry.ended_at = _utc_now()
        entry.detail = _bounded(detail)
        entry.url = None
        entry.handle = None

    def _evict_locked(self) -> None:
        while len(self._entries) > self._max_records:
            index = next((i for i, entry in enumerate(self._entries) if entry.state not in _LIVE_STATES), None)
            if index is None:
                return                        # only live previews remain; they are never evicted
            del self._entries[index]

    def _public(self, entry: _Entry) -> dict:
        live = entry.state in _LIVE_STATES
        return {
            "task_id": entry.task_id,
            "name": entry.name,
            "state": entry.state,
            "port": entry.port,
            "url": entry.url if live else None,
            "pid": entry.pid,
            "started_at": entry.started_at,
            "ready_at": entry.ready_at,
            "ended_at": entry.ended_at,
            "detail": entry.detail,
        }
