"""Low-integrity launcher for per-task previews (WS4; R1A/R1E; D81/D89).

A preview runs the task's application code, which is untrusted. The launcher bound into the API:
1. clones the task worktree's committed HEAD at Medium into a staging folder under the (labelled, Medium-only) data
   root; no agent can write there;
2. moves the clone into `%USERPROFILE%\\.nexus-agents\\_previews\\<id>\\repo` and labels the preview folder Low;
3. starts argv at Low integrity inside an owned Job Object, with a minimal environment (no credentials; per-preview
   home, AppData and TEMP; the manager's port variable) and the msys namespace guard held (N5);
4. returns a handle whose `terminate()` ends the whole job, including escapees (D80), and releases the guard.

The trusted worktree itself is never executed in or written to. Uncommitted changes are not previewed.
"""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path

ENV_KEEP = {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "SYSTEMDRIVE", "LANG", "TZ"}


class LowPreviewHandle:
    def __init__(self, proc, job, guard, folder: Path):
        self.pid = proc.pid
        self._proc, self._job, self._guard, self.folder = proc, job, guard, folder

    def poll(self):
        return self._proc.poll()

    def terminate(self) -> None:
        try:
            self._job.terminate()
        finally:
            try:
                self._proc.close()
            except Exception:  # noqa: BLE001
                pass
            self._job.close()
            if self._guard is not None:
                self._guard.close()
                self._guard = None


def _owner_msys_dlls() -> list[str]:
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


def prepare_clone(data_root: Path, cwd: Path, root: Path) -> Path:
    """Clone the committed HEAD of `cwd` at Medium into staging under the labelled data root, move it to
    `<root>/<id>/repo` and label `<root>/<id>` Low. Returns the folder `<root>/<id>` (with `home` and `tmp`)."""
    import lowil
    pid = secrets.token_hex(6)
    stage = Path(data_root) / "api" / "preview-staging" / pid
    stage.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", "--no-local", "--no-hardlinks", str(cwd), str(stage)], check=True,
                   capture_output=True, creationflags=0x08000000, timeout=300)
    folder = Path(root) / pid
    for sub in ("home", "tmp"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    for i in range(50):
        try:
            os.replace(stage, folder / "repo")
            break
        except PermissionError:
            if i == 49:
                raise
            time.sleep(0.1 * (1 + i // 10))
    lowil.set_label(folder, "LW", no_write_up=True)
    return folder


def low_env(folder: Path, extra: dict[str, str]) -> dict[str, str]:
    """Minimal environment for Low execution in `folder`: no credentials (names containing KEY, TOKEN, SECRET or
    PASSWORD are dropped), per-folder home, AppData and TEMP."""
    home = folder / "home"
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_KEEP}
    env.update({k: v for k, v in extra.items() if k.upper() not in ("USERPROFILE", "HOME", "APPDATA",
                                                                    "LOCALAPPDATA", "TEMP", "TMP")
                and not any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET", "PASSWORD"))})
    env.update(USERPROFILE=str(home), HOME=str(home), APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), TEMP=str(folder / "tmp"), TMP=str(folder / "tmp"))
    return env


def make_launcher(data_root: Path, previews_root: Path | None = None, msys_dlls: list[str] | None = None):
    """The launcher for `previews.PreviewManager` (argv, cwd = trusted task worktree, env) -> handle."""
    import lowil
    import ownedjob
    data_root = Path(data_root)
    previews_root = Path(previews_root) if previews_root else Path.home() / ".nexus-agents" / "_previews"

    def launch(argv: list[str], cwd: Path, env: dict[str, str]) -> LowPreviewHandle:
        folder = prepare_clone(data_root, cwd, previews_root)
        guard = lowil.MsysNamespaceGuard(_owner_msys_dlls() if msys_dlls is None else msys_dlls)
        job = ownedjob.OwnedJob()
        try:
            proc = job.spawn_low([lowil.resolve_exe(argv[0]), *argv[1:]], cwd=str(folder / "repo"),
                                 env=low_env(folder, env))
        except BaseException:
            job.close()
            guard.close()
            raise
        return LowPreviewHandle(proc, job, guard, folder)

    return launch


def remove_tree(path: Path) -> bool:
    """Remove a clone folder: git pack files are read-only (cleared first), and a just-finished process can hold a
    handle briefly (bounded retry). Returns whether the folder is gone."""
    import stat

    def clear_readonly(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except FileNotFoundError:
            pass
    for i in range(30):
        if not Path(path).exists():
            return True
        try:
            shutil.rmtree(path, onerror=clear_readonly)
        except OSError:
            pass
        if not Path(path).exists():
            return True
        time.sleep(0.1 * (1 + i // 10))
    return False


def cleanup(handle: LowPreviewHandle) -> None:
    """Remove a terminated preview's folder (best effort)."""
    remove_tree(handle.folder)
