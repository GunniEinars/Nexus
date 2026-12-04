"""Validate and repair the launch environment (PATH) of an agent shell (DECISIONS D21).

The IDE sets ``claudeCode.environmentVariables`` with ``PATH = "...;${PATH}"`` and does not expand
``${PATH}``, so workers inherit a literal ``${PATH}`` entry. This module *detects* a broken launch PATH,
builds a repaired PATH from the user and machine ``Environment`` registry values, and resolves configured
executables to verified absolute files. It is a pure helper:

* no printing;
* never modifies ``os.environ``;
* never starts a process;
* never writes the registry or the file system (``winreg`` is opened with ``KEY_READ`` only).

Standard library only; Windows path semantics are intended, path operations use :mod:`os.path` so the module
imports on any platform. Registry access is lazy and optional (:func:`read_registry_paths` returns ``None``s
when ``winreg`` is unavailable).
"""
from __future__ import annotations

import os
import re
from typing import Callable, Mapping

#: Windows order for looking up an executable that has no extension.
DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"
#: Used when the environment does not name SystemRoot.
DEFAULT_SYSTEMROOT = r"C:\Windows"

_HKCU = "HKCU"
_HKLM = "HKLM"
_USER_KEY = r"Environment"
_MACHINE_KEY = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"

_PERCENT = re.compile(r"%([^%]+)%")
_DOLLAR = re.compile(r"\$\{[^}]*\}")


# --------------------------------------------------------------------------- environment helpers
def _env_get(env: Mapping[str, str], name: str) -> str | None:
    """Case-insensitive lookup in a plain mapping (Windows environment semantics)."""
    wanted = name.lower()
    for key, value in env.items():
        if str(key).lower() == wanted:
            return value
    return None


def expand_vars(value: str, env: Mapping[str, str]) -> str:
    """Expand ``%NAME%`` from *env*, case-insensitively.

    Unknown names are left exactly as written (so a caller can report them), ``%%`` is left as is
    (it is not an escape for a single percent sign), and ``${...}`` is never expanded here.
    """
    if not value:
        return value

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        found = _env_get(env, name)
        return match.group(0) if found is None else str(found)

    return _PERCENT.sub(replace, value)


def _unexpanded_tokens(value: str, env: Mapping[str, str]) -> list[tuple[int, str]]:
    """``${...}`` and unresolvable ``%NAME%`` tokens in *value*, ordered by position."""
    found: list[tuple[int, str]] = []
    for match in _DOLLAR.finditer(value):
        found.append((match.start(), match.group(0)))
    for match in _PERCENT.finditer(value):
        if _env_get(env, match.group(1)) is None:
            found.append((match.start(), match.group(0)))
    found.sort(key=lambda item: item[0])
    return found


def _system32(env: Mapping[str, str]) -> str:
    root = _env_get(env, "SystemRoot") or DEFAULT_SYSTEMROOT
    return root.rstrip("\\/") + r"\System32"


def _normal_entry(entry: str) -> str:
    """Comparison key: case-fold and ignore trailing separators."""
    return entry.strip().rstrip("\\/").lower()


def _path_entries(path: str | None, env: Mapping[str, str]) -> list[str]:
    """PATH entries that survive expansion and contain no unexpanded token, in order."""
    if not path:
        return []
    entries: list[str] = []
    for raw in path.split(";"):
        entry = raw.strip()
        if not entry:
            continue
        expanded = expand_vars(entry, env)
        if not expanded.strip() or _unexpanded_tokens(expanded, env):
            continue
        entries.append(expanded)
    return entries


def path_problems(path: str | None, env: Mapping[str, str]) -> list[str]:
    """Short stable problem codes for a launch PATH (``[]`` means usable).

    Codes: ``empty`` (no PATH at all), ``unexpanded:<token>`` (literal ``${...}`` or an unresolvable
    ``%NAME%``), ``missing_system32`` (no entry is ``<SystemRoot>\\System32``, case-insensitive and
    ignoring a trailing separator).
    """
    if path is None or not path.strip():
        return ["empty"]
    problems: list[str] = []
    seen: set[str] = set()
    for _pos, token in _unexpanded_tokens(path, env):
        if token in seen:
            continue
        seen.add(token)
        problems.append("unexpanded:" + token)
    expected = _normal_entry(_system32(env))
    if not any(_normal_entry(expand_vars(entry, env)) == expected for entry in path.split(";")):
        problems.append("missing_system32")
    return problems


# --------------------------------------------------------------------------- registry (read-only)
def _default_registry_reader() -> Callable[[str, str, str], str | None] | None:
    """Build a read-only reader, or ``None`` when ``winreg`` is unavailable (non-Windows)."""
    try:
        import winreg
    except ImportError:  # pragma: no cover - only on non-Windows
        return None

    def read(hive_name: str, subkey: str, value_name: str) -> str | None:
        hive = winreg.HKEY_CURRENT_USER if hive_name == _HKCU else winreg.HKEY_LOCAL_MACHINE
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
            value, _kind = winreg.QueryValueEx(key, value_name)
        return value if isinstance(value, str) else None

    return read


def read_registry_paths(reader=None) -> tuple[str | None, str | None]:
    """Return ``(user Path, machine Path)`` from the registry, read-only.

    ``reader(hive_name, subkey, value_name)`` is injectable for tests. A missing value, an unreadable key
    or an unavailable ``winreg`` yields ``None``. This function never writes or creates a key.
    """
    if reader is None:
        reader = _default_registry_reader()
    if reader is None:
        return None, None

    def one(hive_name: str, subkey: str) -> str | None:
        try:
            value = reader(hive_name, subkey, "Path")
        except OSError:
            return None
        return value if isinstance(value, str) else None

    return one(_HKCU, _USER_KEY), one(_HKLM, _MACHINE_KEY)


# --------------------------------------------------------------------------- repair and resolution
def repaired_path(user_path: str | None, machine_path: str | None, env: Mapping[str, str]) -> str:
    """Machine entries first, then user entries, cleaned and de-duplicated, joined with ``;``.

    Entries are ``%NAME%``-expanded from *env*; empty entries and entries that still contain
    ``${...}`` or ``%...%`` after expansion are dropped. De-duplication is case-insensitive and ignores
    trailing separators, keeping the first occurrence (Windows order).
    """
    parts: list[str] = []
    seen: set[str] = set()
    for source in (machine_path, user_path):
        if not source:
            continue
        for raw in source.split(";"):
            entry = raw.strip()
            if not entry:
                continue
            expanded = expand_vars(entry, env)
            if not expanded.strip() or _unexpanded_tokens(expanded, env):
                continue
            key = _normal_entry(expanded)
            if key in seen:
                continue
            seen.add(key)
            parts.append(expanded)
    return ";".join(parts)


def _pathext(env: Mapping[str, str]) -> list[str]:
    value = _env_get(env, "PATHEXT") or DEFAULT_PATHEXT
    extensions: list[str] = []
    for raw in value.split(";"):
        ext = raw.strip()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = "." + ext
        if ext not in extensions:
            extensions.append(ext)
    return extensions


def resolve_executable(name: str, path: str, env: Mapping[str, str], is_file=os.path.isfile) -> str | None:
    """Resolve *name* to a verified absolute file, or ``None``.

    * an absolute *name* is returned only when it exists; without an extension, PATHEXT variants are tried;
    * a bare name is searched in *path* order, trying the name and ``name + ext`` for every PATHEXT entry;
    * a relative name with a directory component is rejected.
    """
    if not name:
        return None
    extensions = _pathext(env)

    if os.path.isabs(name):
        candidates = [name]
        if not os.path.splitext(name)[1]:
            candidates += [name + ext for ext in extensions]
        for candidate in candidates:
            if is_file(candidate):
                return os.path.abspath(candidate)
        return None

    if os.path.dirname(name):
        return None

    candidates = [name] + [name + ext for ext in extensions]
    for entry in _path_entries(path, env):
        for candidate in candidates:
            joined = os.path.join(entry, candidate)
            if is_file(joined):
                return os.path.abspath(joined)
    return None


# --------------------------------------------------------------------------- report
def check(env: Mapping[str, str], executables: Mapping[str, str], *, reader=None,
          is_file=os.path.isfile) -> dict:
    """Validate the launch PATH and resolve *executables*; returns a structured report.

    Resolution order per executable: absolute path, then the usable part of the current PATH, then the
    repaired PATH (only built when the current PATH is broken). No side effects: ``env``, ``os.environ``,
    the registry and the file system are only read.
    """
    path = _env_get(env, "PATH")
    problems = path_problems(path, env)
    path_ok = not problems

    repaired: str | None = None
    repaired_problems: list[str] = []
    if not path_ok:
        user_path, machine_path = read_registry_paths(reader)
        repaired = repaired_path(user_path, machine_path, env)
        repaired_problems = path_problems(repaired, env)

    usable_path = ";".join(_path_entries(path, env))

    report: dict[str, dict] = {}
    for key, configured in executables.items():
        resolved: str | None = None
        via: str | None = None
        if os.path.isabs(configured):
            resolved = resolve_executable(configured, usable_path, env, is_file)
            if resolved is not None:
                via = "absolute"
        else:
            resolved = resolve_executable(configured, usable_path, env, is_file)
            if resolved is not None:
                via = "path"
        if resolved is None and not os.path.isabs(configured) and repaired is not None:
            resolved = resolve_executable(configured, repaired, env, is_file)
            if resolved is not None:
                via = "repaired_path"
        report[key] = {"configured": configured, "resolved": resolved, "via": via}

    return {
        "path_ok": path_ok,
        "problems": problems,
        "repaired_path": repaired,
        "repaired_problems": repaired_problems,
        "executables": report,
    }
