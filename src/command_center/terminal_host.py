"""Low-integrity task terminal host (WS5; D90).

The desktop starts this helper inside a pseudo console (ConPTY) for a "task sandbox" terminal session. The helper:
1. resolves the task's worktree through the local API (loopback, bearer token from the data root);
2. clones its committed HEAD into `%USERPROFILE%\\.nexus-agents\\_terminals\\<id>\\repo` and labels the folder Low
   (the same mechanism as previews, D89: `lowpreview.prepare_clone`);
3. starts PowerShell **at Low integrity**, inside an owned Job Object, attached to the same pseudo console, with a
   minimal environment without credentials and the msys namespace guard held (N5);
4. waits for it, then releases the job, the guard and the clone.

It never runs anything at Medium besides itself, and it never executes in or writes to the trusted worktree.
Ctrl+C belongs to the shell: the helper ignores it. When the console closes, the helper exits, and closing its job
ends the Low shell and everything that shell started.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import urllib.request
from pathlib import Path

TASK_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


def _api_get(data_root: Path, path: str) -> dict:
    ep = json.loads((data_root / "api" / "endpoint.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", ep["url"].rstrip("/")):
        raise RuntimeError("API endpoint is not loopback; refusing")
    req = urllib.request.Request(ep["url"].rstrip("/") + path, headers={"Authorization": "Bearer " + ep["token"]})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def task_worktree(data_root: Path, project_id: str, task_id: str) -> tuple[Path, str]:
    if not PROJECT_ID.match(project_id) or not TASK_ID.match(task_id) or task_id in (".", ".."):
        raise ValueError("invalid project or task id")
    snap = _api_get(data_root, f"/v1/projects/{project_id}/snapshot")
    tasks = snap.get("tasks") or []
    tasks = tasks if isinstance(tasks, list) else list(tasks.values())
    for t in tasks:
        if t.get("id") == task_id:
            wt = Path(str(t.get("worktree") or ""))
            if not wt.is_absolute() or not (wt / ".git").exists():
                raise RuntimeError(f"task {task_id} has no worktree")
            return wt, str(t.get("branch") or "")
    raise RuntimeError(f"task {task_id} not found in project {project_id}")


def shell_argv() -> list[str]:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return [os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"), "-NoLogo", "-NoProfile"]


def run(project_id: str, task_id: str, data_root: Path, root: Path | None = None,
        argv: list[str] | None = None, msys_dlls: list[str] | None = None, inherit_console: bool = True) -> int:
    import lowil
    import lowpreview
    import ownedjob
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is the Low shell's, not the helper's
    root = Path(root) if root else Path.home() / ".nexus-agents" / "_terminals"
    wt, branch = task_worktree(data_root, project_id, task_id)
    folder = lowpreview.prepare_clone(data_root, wt, root)
    head = subprocess.run(["git", "-C", str(folder / "repo"), "rev-parse", "--short", "HEAD"], capture_output=True,
                          text=True, creationflags=0x08000000).stdout.strip()
    print(f"NEXUS task sandbox | Low integrity | project {project_id} | task {task_id} | "
          f"clone of {branch or 'HEAD'} at {head} | changes here are not integrated", flush=True)
    guard = lowil.MsysNamespaceGuard(lowpreview._owner_msys_dlls() if msys_dlls is None else msys_dlls)
    job = ownedjob.OwnedJob()
    try:
        cmd = argv or shell_argv()
        proc = job.spawn_low([lowil.resolve_exe(cmd[0]), *cmd[1:]], cwd=str(folder / "repo"),
                             env=lowpreview.low_env(folder, {"TERM": "xterm-256color", "COLORTERM": "truecolor"}),
                             inherit_console=inherit_console)
        code = proc.wait()
        return int(code or 0)
    finally:
        try:
            job.terminate()  # anything the Low shell left behind (owned job only, D34)
        finally:
            job.close()
            guard.close()
            lowil.clear_label(folder)
            lowpreview.remove_tree(folder)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: terminal-host <project> <task>", file=sys.stderr)
        return 2
    data_root = Path(os.environ.get("DCC_DATA_ROOT") or Path.home() / ".dcc")
    try:
        return run(argv[0], argv[1], data_root)
    except Exception as exc:  # noqa: BLE001 - shown in the terminal, then the session ends
        print(f"NEXUS task sandbox could not start: {exc}", file=sys.stderr, flush=True)
        return 1
