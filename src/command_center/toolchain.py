"""Toolchain detection and worker availability (G4, R1c; FINISH_PLAN 2026-12-10).

`detect()` names the toolchains a repository needs from marker files only: it never reads file contents and never
starts anything. `probe()` searches an explicit list of folders (the PATH NEXUS workers get) for a tool's Windows
executable and asks an injected runner for its version. `info()` joins the two into the owner-facing
`ToolchainInfo` shape used by the setup wizard.

Read-only. Standard library only. The module never runs a process itself: the caller injects `runner`.
"""
from __future__ import annotations

import re
from pathlib import Path

#: Deterministic report order, independent of filesystem order and of how many markers a folder contains.
TOOL_ORDER = ("python", "node", "npm", "cargo", "gradle", "java", "go", "dotnet")

#: Folders that hold installed dependencies, SCM data or build output; a marker there does not describe the project.
SKIP_DIRS = frozenset({"node_modules", ".git", "target", "build", "dist"})

#: Executable suffixes a Windows tool may carry in a PATH folder.
WINDOWS_EXTS = (".exe", ".cmd", ".bat")

#: The note the owner sees when a needed tool is not on the Low PATH (G4/R1c wording, kept verbatim).
MISSING_NOTE = "not available to NEXUS workers; install it for your user or tell NEXUS where it is"

#: Exact marker file name (compared lower-case) -> tools the repository needs.
_MARKERS = {
    "pyproject.toml": ("python",),
    "setup.py": ("python",),
    "package.json": ("node", "npm"),
    "cargo.toml": ("cargo",),
    "build.gradle": ("gradle", "java"),
    "build.gradle.kts": ("gradle", "java"),
    "settings.gradle": ("gradle", "java"),
    "settings.gradle.kts": ("gradle", "java"),
    "gradlew": ("gradle", "java"),
    "go.mod": ("go",),
}

_VERSION_RE = re.compile(r"\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.\-]+)?")


def _tools_for_name(name: str) -> tuple[str, ...]:
    lower = name.lower()
    if lower in _MARKERS:
        return _MARKERS[lower]
    if lower.startswith("requirements") and lower.endswith(".txt"):
        return ("python",)
    if lower.endswith(".csproj") or lower.endswith(".sln"):
        return ("dotnet",)
    return ()


def _scan_folders(root: Path):
    """The repository root and its first-level subfolders, minus dependency, SCM and build-output folders."""
    yield root
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return
    for child in children:
        try:
            if child.is_dir() and child.name.lower() not in SKIP_DIRS:
                yield child
        except OSError:
            continue


def detect(repo: Path) -> list[str]:
    """Names of the toolchains this repository needs, in `TOOL_ORDER`, from marker file names only.

    The root and one level of subfolders are searched. A missing or unreadable repository reports no toolchains
    rather than raising, because the caller may be describing a folder the owner has not created yet.
    """
    root = Path(repo)
    found: set[str] = set()
    for folder in _scan_folders(root):
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                if not entry.is_file():
                    continue
            except OSError:
                continue
            found.update(_tools_for_name(entry.name))
    return [tool for tool in TOOL_ORDER if tool in found]


def _executable_names(tool: str) -> tuple[str, ...]:
    if tool.lower().endswith(WINDOWS_EXTS):
        return (tool,)
    return (tool,) + tuple(tool + ext for ext in WINDOWS_EXTS)


def _find_executable(tool: str, path_dirs: list[str]) -> Path | None:
    names = _executable_names(tool)
    for folder in path_dirs or []:
        try:
            base = Path(folder)
        except TypeError:
            continue
        for name in names:
            candidate = base / name
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def _first_version(text: str) -> str | None:
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("utf-8", "replace")
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    match = _VERSION_RE.search(text)
    return match.group(0) if match else None


def probe(tool: str, path_dirs: list[str], runner) -> dict:
    """Find `tool` in `path_dirs` and ask `runner([exe, "--version"])` for its version.

    `found` means the executable file exists; it does not claim the version check succeeded. A missing tool is not
    run. `runner` is injected so no process is started outside the caller's control (tests use a fake).
    """
    executable = _find_executable(tool, path_dirs)
    if executable is None:
        return {
            "tool": tool,
            "version": None,
            "found": False,
            "note": f"{tool} was not found in the folders NEXUS workers can run from.",
        }
    argv = [str(executable), "--version"]
    try:
        exit_code, text = runner(argv)
    except Exception as exc:  # the owner gets a plain reason instead of a traceback
        return {
            "tool": tool,
            "version": None,
            "found": True,
            "note": f"{tool} was found but could not be run ({type(exc).__name__}).",
        }
    version = _first_version(text)
    note = None
    if exit_code != 0:
        note = f"{tool} was found but its version check failed (exit code {exit_code})."
    elif version is None:
        note = f"{tool} was found but did not print a version."
    return {"tool": tool, "version": version, "found": True, "note": note}


def info(repo: Path, low_path_dirs: list[str], runner) -> dict:
    """The owner-facing `ToolchainInfo`: each needed tool with its version and Low-PATH availability.

    `available_at_low` is whether the executable was found in `low_path_dirs`. A missing needed tool always carries
    `MISSING_NOTE`, whatever the probe said, so the wizard can show one clear instruction.
    """
    tools = []
    for tool in detect(repo):
        result = probe(tool, low_path_dirs, runner)
        available = bool(result["found"])
        tools.append({
            "tool": tool,
            "version": result["version"],
            "available_at_low": available,
            "note": result["note"] if available else MISSING_NOTE,
        })
    return {"tools": tools}
