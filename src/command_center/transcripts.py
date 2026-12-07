"""Per-harness session and transcript discovery (mission R13, task R13A; CONSOL §30).

Given a provider harness and session id, :func:`locate` returns the *location* of the provider's session store:
the JSONL transcript for Claude Code, the local SQLite store for Kilo, and an explicit support level plus reason
for every other harness.  The module is deliberately lower-level than :mod:`checkpoints`: it does not create a
record and it never appends or mutates provider data.

Privacy and I/O contract
------------------------
* It **never** opens, reads, parses or hashes transcript content.  Path construction, ``os.path.exists`` and
  ``os.stat`` are the only filesystem operations.  In particular, the Kilo database is never opened.
* It never starts a process, never uses the SQLite driver, and never touches ``<state>/logs/``.  The only import
  from :mod:`checkpoints` is its validation helpers; no checkpoint record is created.
* The returned ``locator`` is a path, not transcript text.  Callers that persist it must treat it as sensitive
  (docs/research/conversation-checkpoints.md §3.2).

Support levels
--------------
``supported``
    A single transcript file can be derived from the harness, session id and working directory alone (Claude
    Code).
``partial``
    A store can be named, but the exact transcript needs provider metadata that is not available without reading
    the store (Kilo keeps sessions as rows in SQLite; Codex rollouts are date- and timestamp-partitioned).
``unsupported``
    No documented, content-free discovery route exists (Antigravity, Pi, ACP).

Research: ``docs/research/conversation-checkpoints.md`` §2.2.2 (Claude JSONL layout and 200-character encoding),
§2.3.1 (Kilo SQLite store), §2.4 (capability matrix), §3.2 (locator shape).  Session ids are validated with the
same helpers as :mod:`checkpoints`, and the locator is passed through
:func:`checkpoints._validate_transcript_locator` before any filesystem call.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

import checkpoints as cp

#: Harnesses this module knows by name.  ``agy`` is an alias for Antigravity (the executable name).
HARNESSES = ("claude-code", "kilo", "codex", "antigravity", "pi", "acp")

SUPPORTED = "supported"
PARTIAL = "partial"
UNSUPPORTED = "unsupported"
SUPPORT_LEVELS = (SUPPORTED, PARTIAL, UNSUPPORTED)

KINDS = ("jsonl", "sqlite")

#: Accepted aliases, all mapped to the canonical manifest id.  Matching is case-insensitive.
_ALIASES = {
    "claude": "claude-code",
    "claude-code": "claude-code",
    "claude_code": "claude-code",
    "kilo": "kilo",
    "codex": "codex",
    "antigravity": "antigravity",
    "agy": "antigravity",
    "pi": "pi",
    "acp": "acp",
}

#: A plain session token: one path component, no separators, no spaces, no control characters and no ``:`` (which
#: Windows interprets as an alternate data stream).  It permits the underscored Kilo ``ses_…`` ids and the
#: UUID/dashed Claude and Codex ids.  The first character is alphanumeric so ``.``/``..`` and flag-like values
#: cannot pass.
_SESSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,199}$")

#: Claude Code truncates longer encoded project names and appends a hash of the full path.  The hash algorithm is
#: not documented in the pinned research note, so a longer path cannot be turned into an exact locator here.
_CLAUDE_PROJECT_LIMIT = 200

REASON_CLAUDE_FOUND = "claude-code transcript present"
REASON_CLAUDE_ABSENT = "claude-code transcript not present at the derived path"
REASON_CLAUDE_NOT_REGULAR = "the derived claude-code transcript path exists but is not a regular file"
REASON_CLAUDE_NO_CWD = "cwd is required to derive the claude-code project directory"
REASON_CLAUDE_LONG = (
    "the encoded claude-code project directory exceeds 200 characters; the documented hash suffix "
    "cannot be derived without the unavailable algorithm"
)
REASON_KILO_PRESENT = (
    "kilo sessions are rows in the local SQLite store; the store directory is present, the database is never "
    "opened, and the exact database file is resolved by `kilo db path`"
)
REASON_KILO_ABSENT = (
    "kilo sessions are rows in the local SQLite store; the store directory is not present, the database is never "
    "opened, and the exact database file is resolved by `kilo db path`"
)
REASON_CODEX = (
    "codex rollouts live under the Codex state directory (~/.codex or CODEX_HOME), date-partitioned as "
    "sessions/<YYYY>/<MM>/<DD>/rollout-<timestamp>-<session_id>.jsonl; the date and timestamp cannot be derived "
    "from the session id without reading the store, and --ephemeral runs keep no file at all"
)
REASON_ANTIGRAVITY = (
    "antigravity has no documented on-disk transcript layout: resume is by conversation id (--conversation, "
    "--continue) and its CLI data/config directory (~/.gemini/antigravity-cli) is not a documented transcript store"
)
REASON_PI = "pi transcript discovery is not implemented; the Pi adapter is deferred (D71)"
REASON_ACP = "ACP is a protocol surface without a transcript store; session/fork is unstable upstream"
REASON_UNKNOWN = "unknown harness; no transcript discovery route is implemented"


def _result(harness: str, session_id: str, support: str, locator: str | None, kind: str | None,
            reason: str) -> dict:
    return {
        "harness": harness,
        "session_id": session_id,
        "support": support,
        "locator": locator,
        "kind": kind,
        "reason": reason,
    }


def _text(value: object, name: str, limit: int) -> str:
    return cp._text(value, name, limit)  # raises CheckpointRefused(INVALID_INPUT) for non-text/empty/oversized


def _path_text(value: object, name: str) -> str:
    """A path-like value as validated text, without any filesystem access."""
    try:
        text = os.fspath(value)  # type: ignore[arg-type]
    except TypeError:
        raise cp.CheckpointRefused(cp.INVALID_INPUT, f"{name} must be a path") from None
    if isinstance(text, bytes):
        text = os.fsdecode(text)
    text = _text(text, name, cp.MAX_PATH)
    if cp._has_control_characters(text):
        raise cp.CheckpointRefused(cp.INVALID_INPUT, f"{name} contains a control character")
    return text


def _validate_session_id(value: object) -> str:
    """Reject anything that is not a single plain token, before it can be joined into a path."""
    text = _text(value, "session_id", cp.MAX_ID)
    if cp._has_control_characters(text) or not _SESSION_RE.fullmatch(text):
        raise cp.CheckpointRefused(cp.INVALID_INPUT, "session_id must be a plain token")
    if text.rstrip(" .") != text or text in (".", ".."):
        raise cp.CheckpointRefused(cp.INVALID_INPUT, "session_id must be a plain token")
    if cp._is_reserved_device_name(text):
        raise cp.CheckpointRefused(cp.INVALID_INPUT, "session_id names a Windows reserved device")
    return text


def _home(value: object | None) -> Path:
    if value is None:
        return Path.home()
    return Path(_path_text(value, "home"))


def _stat(path: str) -> os.stat_result | None:
    """``stat`` one path.  The file is never opened; an absent or unreadable path returns ``None``."""
    try:
        return os.stat(path)
    except OSError:
        return None


def _encode_claude_project(cwd: str) -> str:
    """Claude Code's project key: every non-alphanumeric character of the working directory becomes ``-``."""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def _claude(session_id: str, cwd: object | None, home: object | None) -> dict:
    if cwd is None:
        return _result("claude-code", session_id, PARTIAL, None, "jsonl", REASON_CLAUDE_NO_CWD)
    cwd_text = _path_text(cwd, "cwd")
    encoded = _encode_claude_project(cwd_text)
    if len(encoded) > _CLAUDE_PROJECT_LIMIT:
        return _result("claude-code", session_id, PARTIAL, None, "jsonl", REASON_CLAUDE_LONG)
    if cp._is_reserved_device_name(encoded):
        raise cp.CheckpointRefused(cp.INVALID_INPUT, "cwd encodes to a Windows reserved device name")
    locator = str(_home(home) / ".claude" / "projects" / encoded / f"{session_id}.jsonl")
    cp._validate_transcript_locator(locator)
    st = _stat(locator)
    if st is not None and stat.S_ISREG(st.st_mode):
        reason = REASON_CLAUDE_FOUND
    elif st is not None:
        reason = REASON_CLAUDE_NOT_REGULAR
    else:
        reason = REASON_CLAUDE_ABSENT
    return _result("claude-code", session_id, SUPPORTED, locator, "jsonl", reason)


def _kilo(session_id: str, home: object | None) -> dict:
    store = _home(home) / ".local" / "share" / "kilo"
    locator = str(store)
    st = _stat(locator)
    present = st is not None and stat.S_ISDIR(st.st_mode)
    reason = REASON_KILO_PRESENT if present else REASON_KILO_ABSENT
    return _result("kilo", session_id, PARTIAL, locator, "sqlite", reason)


def locate(harness: str, session_id: str, *, cwd: object | None = None,
           home: object | None = None) -> dict:
    """Locate a harness session's transcript/store without reading transcript content.

    Parameters
    ----------
    harness:
        A canonical harness id (``claude-code``, ``kilo``, ``codex``, ``antigravity``, ``pi``, ``acp``) or a
        documented alias (``claude``, ``agy``).  Matching is case-insensitive.
    session_id:
        The provider session/thread/conversation id.  It must be a single plain token; invalid values raise
        :class:`checkpoints.CheckpointRefused` with code ``invalid_input``.
    cwd:
        The working directory used for Claude Code's project key.  Required for a full Claude locator; ignored
        by the other harnesses.
    home:
        The home directory that roots the provider stores.  Defaults to :func:`pathlib.Path.home`; tests pass a
        disposable directory.

    Returns
    -------
    dict
        ``{"harness", "session_id", "support", "locator", "kind", "reason"}``.  ``support`` is one of
        ``supported``, ``partial`` or ``unsupported``; ``kind`` is ``jsonl``, ``sqlite`` or ``None``.  A
        non-``None`` ``locator`` is the *expected* path; its presence is not implied.  For an absent Claude
        transcript the locator is still returned so the caller can report the expected location.
    """
    session_id = _validate_session_id(session_id)
    harness_text = _text(harness, "harness", 40)
    key = harness_text.strip().lower()
    canonical = _ALIASES.get(key)
    if canonical is None:
        return _result(key, session_id, UNSUPPORTED, None, None, REASON_UNKNOWN)

    if canonical == "claude-code":
        return _claude(session_id, cwd, home)
    if canonical == "kilo":
        return _kilo(session_id, home)
    if canonical == "codex":
        return _result("codex", session_id, PARTIAL, None, "jsonl", REASON_CODEX)
    if canonical == "antigravity":
        return _result("antigravity", session_id, UNSUPPORTED, None, None, REASON_ANTIGRAVITY)
    if canonical == "pi":
        return _result("pi", session_id, UNSUPPORTED, None, None, REASON_PI)
    return _result("acp", session_id, UNSUPPORTED, None, None, REASON_ACP)
