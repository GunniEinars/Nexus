"""ACP worker permission policy for NEXUS (R11A / D95 §2).

The ACP client (``acp.py``) answers ``session/request_permission`` through an injected
``permission_policy(request) -> option_id | None``. The default policy, :func:`acp.deny_all`, refuses everything.
A worker transport needs a narrow NEXUS policy instead: file reads and writes *inside the task workspace* and
commands whose working directory is inside it. Everything else is denied.

:func:`workspace_policy` builds such a policy. Its call signature is exactly the one ``acp.deny_all`` has, so it
can be passed as ``AcpClient(permission_policy=acp_policy.workspace_policy(workspace, audit), ...)``.

Request shape
-------------
The policy reads the ACP ``session/request_permission`` params: ``sessionId``, ``toolCall`` and ``options``.
``toolCall.kind`` is the ACP tool kind (``read``, ``edit``, ``execute``, ``fetch``, ...). Paths come from the
canonical location fields (``toolCall.locations[].path`` and diff entries in ``toolCall.content``) and from
well-known path keys in ``toolCall.rawInput`` (``path``, ``file_path``, ``filePath``, ``new_path``, ...). The
working directory of an ``execute`` request comes from ``rawInput.cwd`` / ``workdir`` / ``working_directory``
(and the same keys directly on ``toolCall``). Fields this policy does not recognise are not used to allow a
request: a file operation with no recognised path and a command with no recognised working directory are denied.

Rules (D95 §2)
-------------
* ``read`` and ``edit`` (and the ``write`` alias) are allowed only when **every** path in the request resolves,
  after ``os.path.realpath`` and case folding on Windows, inside the workspace. Relative paths resolve against
  the workspace.
* Denied: paths that resolve outside (including ``..`` escapes), absolute paths elsewhere, UNC paths,
  device paths (``\\\\.\\`` and ``\\\\?\\`` unless they resolve inside), alternate data streams, reserved
  Windows device names, and symlinks or junctions whose target leaves the workspace.
* ``execute`` is allowed only when its working directory resolves inside the workspace. A missing working
  directory is denied.
* Every other tool kind is denied, including ``fetch``/web/network kinds, ``delete``, ``move``, ``search`` and
  unknown kinds.
* For an allow the policy selects the agent's offered ``allow_once`` option; for a deny it selects the offered
  ``reject_once`` option. An ``allow_always``/``reject_always`` option is never selected: if the required
  once-only option is missing, the policy returns ``None`` (which ``acp.AcpClient`` turns into a rejection or
  ``cancelled``). A policy can therefore never invent approval.

Audit
-----
Every decision calls ``audit`` with one content-free record::

    {"kind": "acp.permission", "decision": "allow"|"deny", "tool_kind": <token>,
     "reason": <short token>, "paths": <count>}

No path text, command text or file content is placed in the record. ``tool_kind`` is sanitized to a short token
(``unknown`` when it is not one).
"""
from __future__ import annotations

import os
import re
from typing import Callable

__all__ = ["workspace_policy"]

#: ACP tool kinds that read or write files in the workspace. ``write`` is accepted as an alias for ``edit``.
_READ_KINDS = frozenset({"read"})
_WRITE_KINDS = frozenset({"edit", "write"})

#: ACP tool kinds that run a command. Only the command's working directory is checked.
_COMMAND_KINDS = frozenset({"execute"})

#: Tool kinds that are known but deliberately not allowed by this policy.
_KNOWN_DENIED_KINDS = frozenset({
    "delete", "move", "search", "think", "switch_mode", "other",
})

#: Tool kinds that imply network access; they are refused with a distinct reason token.
_NETWORK_KINDS = frozenset({
    "fetch", "web", "web_search", "websearch", "browser", "network", "http", "https", "url",
})

#: Raw-input keys that carry a file path. Keys are compared case- and separator-insensitively.
_PATH_KEYS = frozenset({
    "path", "paths", "file", "files", "filename", "filepath", "notebookpath", "targetfile",
    "oldpath", "oldfilepath", "newpath", "newfilepath", "source", "destination", "src", "dst",
})

#: Raw-input keys that carry a command working directory.
_CWD_KEYS = frozenset({"cwd", "workdir", "workingdirectory", "directory", "dir"})

#: Raw-input keys that carry prose, file content or command text rather than a path. They are never scanned for
#: path-shaped strings, so an absolute-looking string in an edited file does not turn into a false denial.
_TEXT_KEYS = frozenset({
    "content", "text", "newtext", "oldtext", "newstring", "oldstring", "patch", "diff", "output",
    "stdout", "stderr", "command", "description", "title", "query", "prompt", "message", "code",
    "note", "notes", "summary", "reason", "explanation",
})

#: Windows device names refused wherever they appear as a path component.
_RESERVED_NAME = re.compile(
    r"^(?:con|prn|aux|nul|conin\$|conout\$|clock\$|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3])"
    r"(?:\..*)?$",
    re.IGNORECASE,
)

#: Provider-supplied tool kinds are copied into the audit only as a short token.
_KIND_TOKEN = re.compile(r"^[a-z0-9_.-]{1,32}$")

_MAX_KIND_CHARS = 32

_INVALID = object()

Audit = Callable[[dict], None]
Policy = Callable[[dict], object]


def workspace_policy(workspace: str, audit: Audit, *, session_cwd_default: bool = False) -> Policy:
    """Return a permission policy confined to ``workspace`` that reports every decision to ``audit``.

    ``workspace`` must be a non-empty path string; it is resolved once. The returned callable accepts the ACP
    ``session/request_permission`` params and returns an offered option id (``allow_once`` for an allow,
    ``reject_once`` for a deny) or ``None`` when that option was not offered.
    """
    root = _prepare_workspace(workspace)

    def policy(request: dict) -> object:
        decision, reason, tool_kind, path_count = _decide(request, root)
        if session_cwd_default and decision == "deny" and reason == "missing_cwd":
            # D111: a command without a working directory runs in the ACP session's cwd, and NEXUS created the
            # session with cwd = the workspace (session/new). An explicit cwd elsewhere is still denied.
            decision, reason = "allow", "cwd_session_workspace"
        options = request.get("options") if isinstance(request, dict) else None
        selected: str | None = None
        if decision == "allow":
            selected = _select_option(options, "allow_once")
            if selected is None:
                # A request that would otherwise be allowed is still denied when the agent did not offer its
                # own allow-once option: no other option can grant it, and an always option is never selected.
                decision, reason = "deny", "no_allow_option"
        if decision == "deny":
            selected = _select_option(options, "reject_once")
        audit({
            "kind": "acp.permission",
            "decision": decision,
            "tool_kind": tool_kind,
            "reason": reason,
            "paths": path_count,
        })
        return selected

    return policy


# ----------------------------------------------------------------------------------------------------- decision


def _decide(request: object, root: str) -> tuple[str, str, str, int]:
    """Return ``(decision, reason, tool_kind, path_count)`` for one permission request."""
    if not isinstance(request, dict):
        return "deny", "invalid_request", "unknown", 0
    tool_call = request.get("toolCall")
    if not isinstance(tool_call, dict):
        return "deny", "invalid_request", "unknown", 0
    raw_kind = tool_call.get("kind")
    kind = _kind_token(raw_kind)
    if not os.path.isdir(root):
        return "deny", "workspace_missing", kind, 0
    if kind in _READ_KINDS or kind in _WRITE_KINDS:
        paths = _request_paths(tool_call)
        if not paths:
            return "deny", "missing_path", kind, 0
        for value in paths:
            reason = _classify_path(root, value)
            if reason is not None:
                return "deny", reason, kind, len(paths)
        return "allow", "inside_workspace", kind, len(paths)
    if kind in _COMMAND_KINDS:
        return _decide_command(root, tool_call, kind)
    if kind in _NETWORK_KINDS:
        return "deny", "network_kind", kind, 0
    if kind in _KNOWN_DENIED_KINDS:
        return "deny", "kind_not_allowed", kind, 0
    if not isinstance(raw_kind, str) or not raw_kind.strip():
        return "deny", "unknown_kind", "unknown", 0
    if kind == "unknown":
        return "deny", "unknown_kind", "unknown", 0
    return "deny", "unknown_kind", kind, 0


def _decide_command(root: str, tool_call: dict, kind: str) -> tuple[str, str, str, int]:
    candidates = _cwd_candidates(tool_call)
    if not candidates:
        return "deny", "missing_cwd", kind, 0
    if any(not isinstance(value, str) or not value or "\x00" in value for value in candidates):
        return "deny", "invalid_cwd", kind, len(candidates)
    distinct = {os.path.normcase(_resolve_lexical(root, value)) for value in candidates}
    if len(distinct) > 1:
        return "deny", "ambiguous_cwd", kind, len(candidates)
    reason = _classify_path(root, candidates[0])
    if reason is not None:
        return "deny", reason, kind, len(candidates)
    return "allow", "cwd_inside_workspace", kind, len(candidates)


# ------------------------------------------------------------------------------------------------------- paths


def _prepare_workspace(workspace: object) -> str:
    if not isinstance(workspace, str) or not workspace or "\x00" in workspace:
        raise ValueError("workspace must be a non-empty path string")
    return os.path.normcase(os.path.realpath(os.path.abspath(workspace)))


def _classify_path(root: str, value: object) -> str | None:
    """Return a deny reason token for ``value``, or ``None`` when it resolves inside ``root``."""
    if not isinstance(value, str) or not value or "\x00" in value:
        return "invalid_path"
    underlying = _device_underlying(value)
    if underlying is not None:
        if not underlying or _is_unc(underlying):
            return "unc_path" if underlying and _is_unc(underlying) else "device_path"
        # Only a fully-qualified drive path can be a device path that resolves inside the workspace.
        drive, _tail = os.path.splitdrive(underlying)
        if os.name != "nt" or not (len(drive) == 2 and drive.endswith(":") and os.path.isabs(underlying)):
            return "device_path"
        reason = _classify_plain(root, underlying)
        if reason is None:
            return None
        # An outside target reached through a device prefix is still a device-path refusal.
        return "device_path" if reason in ("outside_workspace", "traversal", "symlink_escape") else reason
    return _classify_plain(root, value)


def _classify_plain(root: str, value: str) -> str | None:
    if os.name == "nt":
        if _has_alternate_data_stream(value):
            return "ads"
        if _has_reserved_component(value):
            return "reserved_name"
        drive, _tail = os.path.splitdrive(value)
        if drive and not os.path.isabs(value):
            return "drive_relative"
    if _is_unc(value):
        return "unc_path"
    lexical = _resolve_lexical(root, value)
    try:
        resolved = os.path.realpath(lexical)
    except (OSError, ValueError):  # pragma: no cover - realpath is total on this host
        return "invalid_path"
    if _is_within(root, resolved):
        return None
    if _is_within(root, lexical):
        return "symlink_escape"
    if _has_parent_component(value):
        return "traversal"
    return "outside_workspace"


def _resolve_lexical(root: str, value: str) -> str:
    if os.path.isabs(value):
        return os.path.normcase(os.path.abspath(value))
    return os.path.normcase(os.path.abspath(os.path.join(root, value)))


def _is_within(root: str, candidate: str) -> bool:
    folded_root = os.path.normcase(os.path.normpath(root))
    folded = os.path.normcase(os.path.normpath(candidate))
    if folded == folded_root:
        return True
    prefix = folded_root if folded_root.endswith(os.sep) else folded_root + os.sep
    return folded.startswith(prefix)


def _device_underlying(value: str) -> str | None:
    """Return the path behind a ``\\\\?\\`` / ``\\\\.\\`` prefix, or ``None`` when it is not one."""
    normalized = value.replace("/", "\\")
    if normalized.startswith("\\\\?\\"):
        rest = normalized[4:]
        if rest.upper().startswith("UNC\\"):
            return "\\\\" + rest[4:]
        return rest
    if normalized.startswith("\\\\.\\"):
        return normalized[4:]
    return None


def _is_unc(value: str) -> bool:
    return value.replace("/", "\\").startswith("\\\\")


def _has_alternate_data_stream(value: str) -> bool:
    _drive, tail = os.path.splitdrive(value)
    return ":" in tail


def _has_reserved_component(value: str) -> bool:
    for part in re.split(r"[\\/]+", value):
        if part in ("", ".", ".."):
            continue
        if _RESERVED_NAME.match(part.rstrip(" .")):
            return True
    return False


def _has_parent_component(value: str) -> bool:
    return ".." in [part for part in re.split(r"[\\/]+", value) if part]


# ------------------------------------------------------------------------------------------------------ input


def _request_paths(tool_call: dict) -> list[object]:
    """Collect every path value named by a ``read``/``edit`` tool call (deduplicated, order kept)."""
    values: list[object] = []
    locations = tool_call.get("locations")
    if locations is not None:
        if isinstance(locations, list):
            for location in locations:
                if isinstance(location, dict) and "path" in location:
                    values.append(location["path"])
                else:
                    values.append(_INVALID)
        else:
            values.append(_INVALID)
    content = tool_call.get("content")
    if isinstance(content, list):
        for entry in content:
            if isinstance(entry, dict) and entry.get("type") == "diff":
                values.append(entry.get("path", _INVALID))
    raw = tool_call.get("rawInput")
    if raw is not None:
        values.extend(_collect_keyed_values(raw, _PATH_KEYS))
        # Defence in depth: a path can hide under a provider-specific key. Clearly path-shaped values outside
        # the known text keys are checked too, so an allowed `locations` entry cannot mask an absolute outside
        # path stored elsewhere in rawInput.
        values.extend(_unlabelled_path_values(raw))
    return _dedupe(values)


def _cwd_candidates(tool_call: dict) -> list[object]:
    values: list[object] = []
    if "cwd" in tool_call:
        values.append(tool_call["cwd"])
    raw = tool_call.get("rawInput")
    if raw is not None:
        values.extend(_collect_keyed_values(raw, _CWD_KEYS))
    return _dedupe(values)


def _collect_keyed_values(value: object, keys: frozenset[str]) -> list[object]:
    """Recursively collect values stored under one of ``keys`` in ``rawInput``-shaped data."""
    found: list[object] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and _normalize_key(key) in keys:
                found.extend(_flatten(item, keys))
            else:
                found.extend(_collect_keyed_values(item, keys))
    elif isinstance(value, list):
        for item in value:
            found.extend(_collect_keyed_values(item, keys))
    return found


def _unlabelled_path_values(value: object) -> list[object]:
    """Collect clearly path-shaped strings under keys this policy does not know (known/text keys skipped)."""
    found: list[object] = []
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = _normalize_key(key) if isinstance(key, str) else ""
            if normalized in _PATH_KEYS or normalized in _CWD_KEYS or normalized in _TEXT_KEYS:
                continue
            found.extend(_unlabelled_path_values(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_unlabelled_path_values(item))
    elif isinstance(value, str) and _looks_like_path(value):
        found.append(value)
    return found


def _looks_like_path(value: str) -> bool:
    """True for absolute/rooted/UNC/device forms and strings with a parent component (not plain prose)."""
    if not value or "\x00" in value:
        return False
    if value.startswith(("/", "\\")) or value.replace("/", "\\").startswith("\\\\"):
        return True
    if re.match(r"^[A-Za-z]:", value):
        return True
    return ".." in [part for part in re.split(r"[\\/]+", value) if part]


def _flatten(value: object, keys: frozenset[str]) -> list[object]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        result: list[object] = []
        for item in value:
            result.extend(_flatten(item, keys))
        return result
    if isinstance(value, dict):
        return _collect_keyed_values(value, keys)
    return [_INVALID]


def _normalize_key(key: str) -> str:
    return key.replace("_", "").replace("-", "").lower()


def _dedupe(values: list[object]) -> list[object]:
    """Drop repeated path strings, keeping every non-string value (so ``paths`` is an honest count)."""
    seen: set[str] = set()
    result: list[object] = []
    for value in values:
        if isinstance(value, str):
            if value in seen:
                continue
            seen.add(value)
        result.append(value)
    return result


# ---------------------------------------------------------------------------------------------------- options


def _options(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [option for option in value
            if isinstance(option, dict) and isinstance(option.get("optionId"), str) and option["optionId"]]


def _select_option(value: object, wanted: str) -> str | None:
    """Select the first offered option whose kind is exactly ``wanted``; never an ``always`` option."""
    for option in _options(value):
        kind = option.get("kind")
        if isinstance(kind, str) and kind.strip().lower().replace("-", "_") == wanted:
            return option["optionId"]
    return None


# ------------------------------------------------------------------------------------------------------ audit


def _kind_token(value: object) -> str:
    if not isinstance(value, str):
        return "unknown"
    text = value.strip().lower()[:_MAX_KIND_CHARS]
    return text if _KIND_TOKEN.match(text) else "unknown"
