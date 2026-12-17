"""Native application lifecycle for development/qualification runs.

Every native test instance is launched and closed through this tool:

  native.py launch --package ID --purpose "text" [--cdp PORT] [--wait-webview 180] -- <exe or dev command ...>
  native.py close  --package ID          gracefully close every registered instance of ID
  native.py list                         registry with liveness

Rules enforced here:
- launch requires the native lane lock (or, for backward compatibility, the heavy lock) held by the same package;
- every launch gets a fresh isolated root <native.instances_root>/<package>/native-<n>/ and ALL configured isolation
  environment variables (`native.isolation_env`, variable -> subdirectory);
- the instance is recorded (owner package, pid, data dir, purpose, start) in <state>/native/;
- a launch is verified: a WebView child process (`native.webview_exe`) and a window must appear within
  --wait-webview seconds, otherwise the launch is reported FAILED (blank window) and the instance is closed again;
- closing is graceful only (WM_CLOSE to the app window class). Nothing here terminates processes.
Installed applications (under AppData or Program Files) are never launched or closed by this tool.

Platform: Windows (user32 EnumWindows/PostMessageW). Framework defaults target Tauri/WebView2 apps; adjust
`native.app_window_classes` / `native.internal_window_classes` / `native.webview_exe` for other stacks.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orch  # noqa: E402
import janitor  # noqa: E402

_u32 = ctypes.WinDLL("user32", use_last_error=True)
WM_CLOSE = 0x0010
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
CLOSED_OK = ("closed", "already_exited")


def _cfg() -> dict:
    orch._need()
    return orch.S.native


def reg_dir() -> Path:
    orch._need()
    return orch.STATE / "native"


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def windows_of(pid: int) -> list[int]:
    found: list[int] = []

    def cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _u32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return found


def _created(pid: int):
    return orch.proc_start(pid)


def descendants(pid: int, pid_start=None) -> list[int]:
    """pid and all its descendants (dev command -> app -> WebView).

    G18 (D85): parent ids alone are not identity. Windows reuses pids, so an unrelated process can carry a parent id
    that names one of ours. A child is included only if it was created at or after its parent; the root must match
    its recorded start time when one is given. Otherwise only the root is returned and nothing unrelated is touched."""
    root_start = _created(pid)
    if root_start is None or (pid_start is not None and root_start != pid_start):
        return [pid]
    parents = janitor.snapshot()
    created = {pid: root_start}
    out, frontier = [pid], [pid]
    while frontier:
        nxt = []
        for c, pp in parents.items():
            if pp in frontier and c not in created:
                c_start = _created(c)
                if c_start is not None and c_start >= created[pp]:
                    created[c] = c_start
                    nxt.append(c)
        out += nxt
        frontier = nxt
    return out


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    _u32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def tree_windows(pid: int, pid_start=None) -> list[int]:
    return [h for p in descendants(pid, pid_start) for h in windows_of(p)]


def graceful_close(pid: int, wait_s: float = 20.0, pid_start=None) -> str:
    """Post WM_CLOSE to the app window (what a user closes); report whether the whole tree exited.

    Results: closed | already_exited | closed_with_lingering (app exited, a descendant did not) |
    blocked_by_dialog (a native dialog is open) | still_running | no_window_still_running.
    """
    if not orch.alive(pid, pid_start):
        return "already_exited"
    cfg = _cfg()
    internal = set(cfg.get("internal_window_classes") or [])
    app_classes = set(cfg.get("app_window_classes") or [])
    tree = [(p, orch.proc_start(p)) for p in descendants(pid, pid_start)[1:]]
    wins = tree_windows(pid, pid_start)
    if any(window_class(h) == "#32770" for h in wins):
        return "blocked_by_dialog"  # never act on a native dialog (file-dialog incident); report it
    # Close only what a user can close. An event-loop helper window may report visible; posting WM_CLOSE to it
    # destroys the event loop's message target and the app never exits (close-harness root cause, DECISIONS D6).
    app = [h for h in wins if window_class(h) in app_classes]
    targets = app or [h for h in wins if window_class(h) not in internal
                      and not window_class(h).startswith("Chrome_")]
    for h in targets:
        _u32.PostMessageW(h, WM_CLOSE, 0, 0)
    end = time.time() + wait_s
    while time.time() < end:
        if not orch.alive(pid, pid_start):
            grace = time.time() + 10
            while time.time() < grace and any(orch.alive(p, st) for p, st in tree):
                time.sleep(0.5)
            return "closed_with_lingering" if any(orch.alive(p, st) for p, st in tree) else "closed"
        time.sleep(0.5)
    return "still_running" if targets else "no_window_still_running"


def webview_children(pid: int) -> int:
    exe = str(_cfg().get("webview_exe") or "msedgewebview2.exe").lower()
    n = 0
    for child in descendants(pid)[1:]:
        info = janitor.info(child)
        if info and info["path"].lower().endswith(exe):
            n += 1
    return n


def records() -> list[tuple[Path, dict]]:
    reg = reg_dir()
    reg.mkdir(parents=True, exist_ok=True)
    return [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(reg.glob("*.json"))]


def launch(package: str, purpose: str, cdp: int | None, wait_webview: int, cmd: list[str]) -> int:
    owners = {orch.lane_file(l).read_text(encoding="utf-8", errors="replace").split(" ", 1)[0]
              for l in ("native", "heavy") if orch.lane_file(l).exists()}
    if package not in owners:
        print(f"REFUSED: {package} must hold the native lane lock (orch.py heavy acquire --lane native) "
              f"or the heavy lock (holders: {sorted(owners) or 'none'})")
        return 3
    exe = cmd[0].replace("\\", "/").lower()
    if "/appdata/" in exe or "/program files" in exe:
        print("REFUSED: production/installed applications are never launched by this tool")
        return 3
    cfg = _cfg()
    n = 1
    base = orch.S.native_instances_root / package.lower()
    while (base / f"native-{n}").exists():
        n += 1
    root = base / f"native-{n}"
    dirs = {k: root / v for k, v in (cfg.get("isolation_env") or {}).items()}
    env = dict(os.environ)
    root.mkdir(parents=True, exist_ok=True)
    for k, d in dirs.items():
        d.mkdir(parents=True, exist_ok=True)
        env[k] = str(d)
    if cdp:
        # The env var REPLACES the app's configured browser arguments, so it must carry the product's own
        # flags too (configure native.browser_args to match the app's configuration).
        extra = str(cfg.get("browser_args") or "").strip()
        env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (f"{extra} " if extra else "") + f"--remote-debugging-port={cdp}"
    proc = subprocess.Popen(cmd, env=env, cwd=str(root), stdin=subprocess.DEVNULL,
                            stdout=open(root / "app.log", "w"), stderr=subprocess.STDOUT,
                            creationflags=0x00000200)
    rec = {"package": package, "pid": proc.pid, "pid_start": orch.proc_start(proc.pid), "purpose": purpose,
           "data_dir": str(root), "cdp": cdp, "exe": cmd[0], "started": _now(), "status": "starting",
           "launcher_session": orch.session_ancestor(os.getpid())}
    path = reg_dir() / f"{package}-{proc.pid}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    end = time.time() + wait_webview
    while time.time() < end:
        if proc.poll() is not None:
            rec["status"] = f"exited_during_start (code {proc.returncode})"
            break
        if webview_children(proc.pid) > 0 and tree_windows(proc.pid):
            rec["status"] = "running"
            break
        time.sleep(1)
    else:
        rec["status"] = "failed_blank_no_webview"
        rec["close"] = graceful_close(proc.pid)
    path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(json.dumps({k: rec[k] for k in ("package", "pid", "status", "data_dir", "cdp")}))
    return 0 if rec["status"] == "running" else 4


def close(package: str) -> int:
    worst = 0
    for path, rec in records():
        if rec["package"] != package or rec.get("closed"):
            continue
        result = graceful_close(rec["pid"], pid_start=rec.get("pid_start"))
        if result in CLOSED_OK:
            rec["closed"] = _now()  # only a confirmed exit closes the record; a retry can try again
        rec["close"] = result
        path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
        print(f"{package} pid {rec['pid']}: {result}")
        if result not in CLOSED_OK:
            worst = 4
    return worst


def list_instances() -> None:
    for _path, rec in records():
        live = orch.alive(rec["pid"], rec.get("pid_start"))
        print(f"{rec['package']:<16} pid={rec['pid']:<6} {'ALIVE' if live else 'gone ':<5} {rec.get('status'):<24} "
              f"closed={rec.get('close', '-'):<14} {rec['purpose'][:50]}")


def main() -> None:
    orch.configure()
    ap = argparse.ArgumentParser(prog="native")
    sub = ap.add_subparsers(dest="cmd", required=True)
    la = sub.add_parser("launch")
    la.add_argument("--package", required=True)
    la.add_argument("--purpose", required=True)
    la.add_argument("--cdp", type=int)
    la.add_argument("--wait-webview", type=int, default=180)  # a dev command may compile first
    la.add_argument("rest", nargs=argparse.REMAINDER)
    cl = sub.add_parser("close")
    cl.add_argument("--package", required=True)
    sub.add_parser("list")
    ns = ap.parse_args()
    if ns.cmd == "launch":
        rest = ns.rest[1:] if ns.rest and ns.rest[0] == "--" else ns.rest
        if not rest:
            raise SystemExit("launch needs: -- <exe> [args]")
        sys.exit(launch(ns.package, ns.purpose, ns.cdp, ns.wait_webview, rest))
    elif ns.cmd == "close":
        sys.exit(close(ns.package))
    else:
        list_instances()


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    main()
