"""Create a brand-new local Git project from scratch (R1CA, READY R1c).

The owner chooses a parent folder and a name; this module makes the folder, runs ``git init`` on the chosen default
branch, writes a starter ``.gitignore`` and a short ``README.md``, and records the first commit under the given
author and committer. Registering the project with NEXUS (and creating a GitHub repository) are separate, later
steps and are deliberately not attempted here.

Safety properties:

- Standard library only; the ``git`` CLI is invoked through :func:`subprocess.run` with list arguments, so no shell
  is involved.
- The user's global and system Git configuration is never modified. The first commit's identity comes from the
  ``GIT_AUTHOR_*``/``GIT_COMMITTER_*`` environment variables; no ``git config`` command is run.
- ``git init`` runs with an empty ``init.templateDir`` (and a commit with an empty ``core.hooksPath``) so no hooks
  from a user template can execute.
- A refusal creates nothing. If a step fails after the folder was made, only the folder this call created is
  removed; an empty folder or sibling that existed before the call is left as it was.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

_CREATE_NO_WINDOW = 0x08000000
_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}")
_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL",
     *(f"COM{i}" for i in range(1, 10)),
     *(f"LPT{i}" for i in range(1, 10))}
)

_COMMON = """# OS junk
.DS_Store
Thumbs.db
Desktop.ini

# Editor and IDE folders
.vscode/
.idea/
"""

#: Starter ``.gitignore`` contents by template name. No network access and no downloads; these are the commonly used
#: entries for each ecosystem, and every one includes OS junk and editor folders.
TEMPLATES: dict[str, str] = {
    "python": """# Python bytecode and caches
__pycache__/
*.py[cod]
*.pyo

# Build, packaging and distribution output
build/
dist/
*.egg-info/
.eggs/

# Virtual environments
.venv/
venv/
env/

# Test, coverage and type-checking caches
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
.coverage.*
htmlcov/

""" + _COMMON,
    "node": """# Dependencies
node_modules/

# Build output
dist/
build/
out/
.next/
.nuxt/
coverage/

# Logs and package-manager caches
*.log
npm-debug.log*
yarn-debug.log*
yarn-error.log*
pnpm-debug.log*
.npm/
.pnpm-store/

# Environment files
.env
.env.*
!.env.example

""" + _COMMON,
    "android": """# Gradle
.gradle/
build/
captures/
.externalNativeBuild/
.cxx/

# Android Studio / IntelliJ module files
*.iml
local.properties

# Build artifacts
*.apk
*.aab
*.ap_
*.dex
*.class

# Signing material
*.jks
*.keystore
keystore.properties

""" + _COMMON,
    "rust": """# Cargo build output
/target/
**/*.rs.bk

# Debug symbols and coverage profiles
*.pdb
*.profraw

""" + _COMMON,
    "dotnet": """# Build output
bin/
obj/
[Dd]ebug/
[Rr]elease/
x64/
x86/
publish/
artifacts/

# Visual Studio files
.vs/
*.user
*.suo
*.userosscache
*.sln.docstates

# NuGet packages
*.nupkg
*.snupkg
packages/

""" + _COMMON,
    "generic": """# Build output
build/
dist/
out/
bin/
obj/
target/

# Logs and temporary files
*.log
*.tmp
*.temp
*.bak

# Environment files
.env
.env.*

""" + _COMMON,
}


class ProjectRefused(ValueError):
    """The request was refused before anything was created; ``problems`` explains why in plain English."""

    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        super().__init__(" ".join(self.problems))


class ProjectCreationFailed(RuntimeError):
    """A step failed after the folder was made; the partial folder was removed when possible."""


class GitUnavailable(RuntimeError):
    """The ``git`` executable could not be started."""


def _git_env(author_name: str | None = None, author_email: str | None = None) -> dict:
    """Environment for a git call: no inherited repository selection or config overrides, no prompts."""
    env = dict(os.environ)
    for key in list(env):
        if key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"):
            env.pop(key, None)
        elif key.startswith("GIT_CONFIG_KEY_") or key.startswith("GIT_CONFIG_VALUE_"):
            env.pop(key, None)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    if author_name is not None:
        env["GIT_AUTHOR_NAME"] = author_name
        env["GIT_AUTHOR_EMAIL"] = author_email or ""
        env["GIT_COMMITTER_NAME"] = author_name
        env["GIT_COMMITTER_EMAIL"] = author_email or ""
    return env


def _git(cwd: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Run ``git`` with list arguments in ``cwd``; never through a shell."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env if env is not None else _git_env(),
            timeout=120,
            creationflags=_CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    except FileNotFoundError as exc:
        raise GitUnavailable("git was not found on the PATH") from exc


def _checked(cwd: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    result = _git(cwd, *args, env=env)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[:400]
        raise ProjectCreationFailed(f"git {args[0]} failed: {detail or result.returncode}")
    return result


def _commit(target: Path, message: str, env: dict) -> None:
    """Make the first commit. Hooks are disabled so an inherited hooks path cannot run code."""
    _checked(target, "-c", "core.hooksPath=", "-c", "commit.gpgsign=false", "commit", "--no-verify", "-q",
             "-m", message, env=env)


def _readme(name: str, description: str) -> str:
    text = f"# {name}\n"
    description = (description or "").strip()
    if description:
        text += f"\n{description}\n"
    return text


def _remove_tree(path: Path) -> None:
    """Remove a tree Git may have made read-only, with a bounded retry for a briefly held handle."""
    import stat

    def clear_readonly(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except FileNotFoundError:
            pass

    for _ in range(30):
        if not path.exists():
            return
        try:
            shutil.rmtree(path, onerror=clear_readonly)
        except OSError:
            pass
        if not path.exists():
            return
        time.sleep(0.1)


def _rollback(target: Path, existed_before: bool) -> bool:
    """Best-effort removal of what this call created. Returns whether the tree is clean again."""
    try:
        if not existed_before:
            _remove_tree(target)
            return not target.exists()
        for name in (".git", ".gitignore", "README.md"):
            path = target / name
            if path.is_dir() and not path.is_symlink():
                _remove_tree(path)
            elif path.exists() or path.is_symlink():
                path.unlink()
        return next(target.iterdir(), None) is None
    except (OSError, RuntimeError):
        return False


def validate(parent: Path, name: str) -> list[str]:
    """Return the plain-English problems that prevent creating ``parent/name``; an empty list means it is allowed."""
    problems: list[str] = []
    parent = Path(parent)

    name_ok = isinstance(name, str) and _NAME_RE.fullmatch(name) is not None
    if not name_ok:
        problems.append("The name must be 1 to 64 characters, start with a letter or digit, and use only letters, "
                        "digits, spaces, dots, underscores or hyphens.")
    if isinstance(name, str) and (name.endswith(" ") or name.endswith(".")):
        problems.append("The name must not end with a space or a dot.")
    if isinstance(name, str):
        stem = name.split(".")[0]
        if name.upper() in _RESERVED_NAMES or stem.upper() in _RESERVED_NAMES:
            problems.append(f"'{name}' is a reserved Windows name; choose a different name.")

    parent_ok = False
    if not parent.exists():
        problems.append(f"The parent folder '{parent}' does not exist.")
    elif not parent.is_dir():
        problems.append(f"The parent path '{parent}' is not a folder.")
    else:
        parent_ok = True

    if parent_ok and name_ok:
        target = parent / name
        if target.is_symlink():
            problems.append(f"'{target}' is a link; choose a name that does not already exist.")
        elif target.exists():
            if not target.is_dir():
                problems.append(f"'{target}' already exists and is not a folder.")
            else:
                try:
                    empty = next(target.iterdir(), None) is None
                except OSError:
                    empty = False
                if not empty:
                    problems.append(f"'{target}' already exists and is not empty.")

    if parent_ok:
        try:
            inside = _git(parent, "rev-parse", "--is-inside-work-tree")
        except GitUnavailable:
            problems.append("Git was not found on the PATH, so no project can be created.")
        else:
            if inside.returncode == 0 and inside.stdout.strip() == "true":
                problems.append(f"The parent folder '{parent}' is inside an existing Git work tree; create the "
                                f"project outside it.")

    return problems


def create(parent: Path, name: str, *, template: str = "generic", description: str = "",
           author_name: str, author_email: str, default_branch: str = "main") -> dict:
    """Create ``parent/name`` as a new Git project and return ``{"path", "branch", "commit", "files"}``.

    Raises :class:`ProjectRefused` with the problems when the request is invalid (nothing is created) and
    :class:`ProjectCreationFailed` when a git or filesystem step fails (only the folder this call created is removed).
    """
    parent = Path(parent)
    problems = validate(parent, name)
    if template not in TEMPLATES:
        problems.append(f"Unknown template '{template}'; choose one of: {', '.join(sorted(TEMPLATES))}.")
    if problems:
        raise ProjectRefused(problems)

    target = parent / name
    existed_before = target.exists()
    if not existed_before:
        try:
            target.mkdir()
        except OSError as exc:
            raise ProjectCreationFailed(f"Could not create the folder '{target}': {exc}") from exc

    try:
        env = _git_env(author_name, author_email)
        _checked(target, "-c", "init.templateDir=", "init", "-b", default_branch, env=env)
        (target / ".gitignore").write_text(TEMPLATES[template], encoding="utf-8", newline="\n")
        (target / "README.md").write_text(_readme(name, description), encoding="utf-8", newline="\n")
        _checked(target, "add", "--", ".gitignore", "README.md", env=env)
        _commit(target, f"Start {name}", env)
        commit = _checked(target, "rev-parse", "HEAD", env=env).stdout.strip()
        branch = _checked(target, "rev-parse", "--abbrev-ref", "HEAD", env=env).stdout.strip()
        files = sorted(line for line in _checked(target, "ls-files", env=env).stdout.splitlines() if line)
    except BaseException as exc:  # noqa: BLE001 - roll back on anything, then report
        clean = _rollback(target, existed_before)
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        suffix = "" if clean else " The partially created folder could not be fully removed."
        raise ProjectCreationFailed(f"Could not create the project '{name}': {exc}.{suffix}") from exc

    return {"path": str(target), "branch": branch, "commit": commit, "files": files}
