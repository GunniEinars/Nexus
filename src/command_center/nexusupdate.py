"""CP4 (owner mandates READY, SCHED, PRIORITY; READY_PLAN R6): "Update NEXUS" and "Roll back" from the app, no ids.

One owner action runs the deployment procedure the principal has been running by hand:

    check -> gate -> snapshot -> promote -> build_app -> install_app -> restart

* **Nothing changes before `promote`.** A failed check, gate or snapshot leaves the promoted runtime, the launcher,
  the installed app and the services exactly as they were; the status says so in plain words.
* **The gate is evidence, not a ritual:** every commit reaches `main` only after a full green gate (D28, the standing
  rule), so a recorded passing gate of exactly that commit on a clean tree is reused. Without one, the gate runs here
  when the source folder sits on that commit with a clean tree; otherwise the update stops at `gate` (nothing
  changed) rather than test something other than what it installs.
* **Promotion still runs its own suite** (`runtime promote`), as it always has.
* **Progress** goes to `<data root>/update/status.json`, which `GET /v1/update` serves to the app. One update at a
  time (`update/lock`, exclusive create; a lock left by a dead process is reclaimed).
* **Rollback** promotes the runtime that was current before (it passed its own promotion tests when it was promoted;
  the files are verified against its manifest), selects the matching installed app if there is one, and restarts.

The steps are injected (`Steps`) so the order, the stop-on-failure rule and the status file are tested without
building anything; `dcc.py` supplies the real steps."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

UPDATE_STEPS = [("check", "Check the approved version"), ("gate", "Run the tests"),
                ("snapshot", "Prepare the new version"), ("promote", "Switch to the new version"),
                ("build_app", "Build the app"), ("install_app", "Install the app and its shortcuts"),
                ("restart", "Restart NEXUS services"), ("verify_app", "Check that the installed app starts")]
ROLLBACK_STEPS = [("check", "Check the previous version"), ("promote", "Switch back"),
                  ("install_app", "Select the previous app"), ("restart", "Restart NEXUS services"),
                  ("verify_app", "Check that the installed app starts")]
#: a gate counts as evidence only when every step ran (a partial `--only` gate does not)
FULL_GATE = {"pytest", "tsc", "vitest", "cargo"}
#: steps after which the running NEXUS has changed (a failure from here on is not "nothing changed")
# promote switches versions in one atomic write at its very end (current.json), so a failed or interrupted promotion
# has changed nothing (found 2026-12-10: a refused promotion was reported as "failed after the switch")
CHANGING = {"build_app", "install_app", "restart", "verify_app"}


class StepFailed(Exception):
    """A step's failure, in plain words for the owner."""


class Skipped(Exception):
    """A step that does not apply this time (the reason is shown as its detail)."""


@dataclass
class Steps:
    """The real work. Each returns a short plain-language detail (or None) and raises StepFailed/Skipped."""
    check: Callable[[dict], str | None]
    gate: Callable[[dict], str | None]
    snapshot: Callable[[dict], str | None]
    promote: Callable[[dict], str | None]
    build_app: Callable[[dict], str | None]
    install_app: Callable[[dict], str | None]
    restart: Callable[[dict], str | None]
    #: D157: launch the installed app as the shortcut does; on an update, a failure rolls back app and runtime
    verify_app: Callable[[dict], str | None] = lambda ctx: None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def status_path(root: Path) -> Path:
    return root / "update" / "status.json"


def _write(root: Path, st: dict) -> None:
    p = status_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".status-{os.getpid()}.tmp")
    tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    # The app and the API poll status.json during an update; on Windows a reader's open handle makes the rename
    # fail with WinError 5 for a moment (seen in the 15 Dec gate under load). Retry briefly, as write_json_atomic does.
    for i in range(100):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if i == 99:
                raise
            time.sleep(0.05)


def read_status(root: Path) -> dict:
    p = status_path(root)
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "idle", "action": None, "started_utc": None, "ended_utc": None, "steps": [],
                "message": None}
    if st.get("state") == "running" and not _lock_alive(root):
        # the updater died mid-way (killed, reboot): say so instead of showing "running" forever
        st["state"] = "failed"
        st["message"] = ("The update stopped unexpectedly. " +
                         ("Nothing was changed." if not _changed(st) else
                          "It stopped after switching versions; use Roll back if NEXUS misbehaves."))
    return st


def _changed(st: dict) -> bool:
    return any(s["name"] in CHANGING and s["state"] in ("done", "running", "failed") for s in st.get("steps", []))


# -------------------------------------------------------------------------------------------------- the lock
def _lock(root: Path) -> Path:
    return root / "update" / "lock"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _lock_alive(root: Path) -> bool:
    try:
        pid = int(json.loads(_lock(root).read_text(encoding="utf-8"))["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return _pid_alive(pid)


def acquire(root: Path) -> bool:
    f = _lock(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _lock_alive(root):
                return False
            f.unlink(missing_ok=True)  # left by a dead updater
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as h:
            h.write(json.dumps({"pid": os.getpid(), "since": _now()}))
        return True
    return False


def release(root: Path) -> None:
    try:
        if int(json.loads(_lock(root).read_text(encoding="utf-8"))["pid"]) == os.getpid():
            _lock(root).unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError):
        pass


# -------------------------------------------------------------------------------------------------- the run
def run(root: Path, action: str, steps: Steps, ctx: dict | None = None) -> dict:
    """Run an update or a rollback. Returns the final status (also written to the status file)."""
    if action not in ("update", "rollback"):
        raise ValueError(action)
    plan = UPDATE_STEPS if action == "update" else ROLLBACK_STEPS
    if not acquire(root):
        return {**read_status(root), "refused": "An update is already running."}
    ctx = dict(ctx or {})
    st = {"state": "running", "action": action, "started_utc": _now(), "ended_utc": None,
          "steps": [{"name": n, "label": label, "state": "pending", "detail": None} for n, label in plan],
          "message": None}
    try:
        _write(root, st)
        for s in st["steps"]:
            s["state"] = "running"
            _write(root, st)
            try:
                s["detail"] = getattr(steps, s["name"])(ctx)
                s["state"] = "done"
            except Skipped as e:
                s["state"], s["detail"] = "skipped", str(e) or None
            except StepFailed as e:
                s["state"], s["detail"] = "failed", str(e)
                return _finish(root, st, False, s["name"])
            except Exception as e:  # noqa: BLE001 - any crash is a failed step, reported, never a half-silent exit
                s["state"], s["detail"] = "failed", f"Unexpected error: {type(e).__name__}: {str(e)[:200]}"
                return _finish(root, st, False, s["name"])
            _write(root, st)
        return _finish(root, st, True, None)
    finally:
        release(root)


def _finish(root: Path, st: dict, ok: bool, failed: str | None) -> dict:
    st["state"] = "succeeded" if ok else "failed"
    st["ended_utc"] = _now()
    for s in st["steps"]:
        if s["state"] == "pending":
            s["state"] = "skipped"
    if ok:
        st["message"] = ("NEXUS was updated and the installed app was checked: it opens and works. Reopen the app "
                         "to use the new version." if st["action"] == "update" else
                         "NEXUS was rolled back and the installed app was checked: it opens and works.")
    elif failed == "verify_app":  # D157: the step's own words say what happened and what was rolled back
        st["message"] = next(s["detail"] for s in st["steps"] if s["name"] == "verify_app")
    elif failed not in CHANGING:
        st["message"] = f"{_label(st, failed)} failed. Nothing was changed: NEXUS keeps running the current version."
    else:
        st["message"] = (f"{_label(st, failed)} failed after the switch to the new version. Use Roll back to return "
                         "to the previous version." if st["action"] == "update" else
                         f"{_label(st, failed)} failed during the rollback.")
    _write(root, st)
    return st


def _label(st: dict, name: str | None) -> str:
    return next((s["label"] for s in st["steps"] if s["name"] == name), "A step")


# -------------------------------------------------------------------------------------------------- versions
_SAFE = re.compile(r"[\x00-\x1f\x7f]")


def version_label(when_iso: str | None, subject: str | None) -> str:
    """'9 Dec 18:55 - <first words of the commit subject>' (local time). Never an id."""
    words = ""
    if subject:
        s = _SAFE.sub(" ", subject).strip()
        s = re.split(r"[:;(]", s, maxsplit=1)[-1].strip() if re.match(r"^[A-Z0-9_.-]{2,20}[:(]", s) else s
        words = s[:60].rstrip() + ("..." if len(s) > 60 else "")
    if when_iso:
        try:
            t = datetime.fromisoformat(when_iso.replace("Z", "+00:00")).astimezone()
            when = f"{t.day} {t.strftime('%b %H:%M')}"
        except ValueError:
            when = ""
    else:
        when = ""
    return " - ".join(x for x in (when, words) if x) or "unnamed version"


#: D203: the gate record's `suite_mode` when pytest ran as the promotion runs it (console-less pythonw, stdin NUL).
SUITE_MODE = "promotion"


def gate_evidence(root: Path, commit: str) -> dict | None:
    """A recorded full gate that passed on exactly `commit` with a clean tree (D146), newest first. D203: only a gate
    whose pytest ran in the promotion's mode and passed on its first run predicts the promotion (which never reruns)."""
    gd = root / "gates"
    if not gd.is_dir() or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return None
    for d in sorted(gd.glob(f"*-{commit[:12]}"), reverse=True):
        try:
            g = json.loads((d / "gate.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        steps = [s for s in g.get("steps", []) if isinstance(s, dict)]
        ran = {s.get("step") for s in steps if "skipped" not in s}
        rerun = any(s.get("step") == "pytest" and "exit_code_first_run" in s for s in steps)
        if (g.get("verdict") == "passed" and g.get("head") == commit and g.get("tree_before") == "clean"
                and g.get("tree_after") == "clean" and FULL_GATE <= ran
                and g.get("suite_mode") == SUITE_MODE and not rerun):
            return g
    return None


def previous_runtime(promotions: list[dict], current: str | None) -> dict | None:
    """The most recent successful promotion of a runtime other than the current one."""
    for rec in reversed(promotions):
        if rec.get("promoted", True) is not False and rec.get("runtime") and rec["runtime"] != current:
            return rec
    return None


def wait_until(pred: Callable[[], bool], timeout: float, poll: float = 0.5) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(poll)
    return pred()


# -------------------------------------------------------------------------------------------------- GET /v1/update
def _git_version(source: Path | None, ref: str) -> tuple[str, dict] | None:
    import subprocess
    if source is None or not (source / ".git").exists():
        return None
    r = subprocess.run(["git", "log", "-1", "--format=%H%x1f%cI%x1f%s", ref], cwd=str(source), capture_output=True,
                       text=True, creationflags=0x08000000 if os.name == "nt" else 0)
    if r.returncode != 0 or r.stdout.count("\x1f") != 2:
        return None
    commit, when, subject = r.stdout.strip().split("\x1f", 2)
    return commit, {"label": version_label(when, subject), "when": when}


#: paths whose changes alter what NEXUS runs (the runtime snapshot's paths, plus the desktop app)
RUNTIME_PATHS = ("src", "privacy", "templates", "config", "pyproject.toml", "apps/desktop")


def _changes_runtime(source: Path | None, old: str, new: str) -> bool:
    """App audit #7: offer an update only when commits since the running version change the runtime or the app;
    a docs-only commit is not an update. On any doubt (no source, git error) offer it."""
    import subprocess
    if source is None:
        return True
    r = subprocess.run(["git", "diff", "--quiet", old, new, "--", *RUNTIME_PATHS], cwd=str(source),
                       capture_output=True, creationflags=0x08000000 if os.name == "nt" else 0)
    return r.returncode != 0


def info(root: Path) -> dict:
    """What the app's Update panel shows (contract in READY_PLAN CP4 / task C4B). Read-only; labels, never ids."""
    st = read_status(root)
    rt = root / "runtime"
    try:
        cur = json.loads((rt / "current.json").read_text(encoding="utf-8"))["runtime"]
    except (OSError, ValueError, KeyError):
        cur = None
    source = None
    try:
        cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
        source = Path(cfg["nexus_source"]) if cfg.get("nexus_source") else None
    except (OSError, ValueError):
        pass
    if source is None and cur:
        try:
            source = Path(json.loads((rt / cur / "MANIFEST.json").read_text(encoding="utf-8"))["source"])
        except (OSError, ValueError, KeyError):
            source = None
    current = _git_version(source, cur)[1] if cur and _git_version(source, cur) else None
    main = _git_version(source, "main")
    newer = bool(main and cur and not main[0].startswith(cur))
    available = main[1] if newer and _changes_runtime(source, cur, main[0]) else None
    try:
        recs = [json.loads(x) for x in (rt / "promotions.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        recs = []
    prev = previous_runtime(recs, cur)
    rollback_to = None
    if prev:
        v = _git_version(source, prev["runtime"])
        rollback_to = v[1] if v else {"label": version_label(prev.get("time"), None), "when": prev.get("time")}
    return {**{k: st.get(k) for k in ("state", "action", "started_utc", "ended_utc", "message")},
            "steps": [{k: s.get(k) for k in ("name", "label", "state", "detail")} for s in st.get("steps", [])],
            "current": current, "available": available, "rollback_to": rollback_to}
