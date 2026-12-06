"""Conversation checkpoints, anchor mode (WS5; D90; design: docs/research/conversation-checkpoints.md).

A checkpoint is supervisor-owned metadata that binds a provider session (Claude Code JSONL or Kilo SQLite) to a
git commit/tree, a NEXUS event high-water mark and a *metadata* locator/fingerprint for the transcript.  This
module never reads transcript content: it only calls ``os.stat`` on the locator.  It never starts a process and
never imports :mod:`subprocess`; git is reached through an injected ``git(argv, cwd) -> str`` callable and harness
argv through an injected builder.

Snapshots (a byte-for-byte transcript copy) are off by default per D90 and every request for one is refused with
``snapshots_disabled``.

The module takes an :class:`sqlite3.Connection` supplied by the caller; it never opens the project store itself.
``SCHEMA_V5_DDL`` is the schema from the research note for the principal to apply in ``store.py``.  The note has no
durable place for the D35 ``command_id`` idempotency key, so this module also owns the small
``checkpoint_commands`` table (``IDEMPOTENCY_DDL``), created lazily on the first create.  It is included in the
wiring request for the v5 migration.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

# ----------------------------------------------------------------------------------------------- schema
#: The three tables and four indexes from docs/research/conversation-checkpoints.md §3.3 (v5, WS5).
SCHEMA_V5_DDL = """
CREATE TABLE checkpoints (
  checkpoint_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  scope TEXT NOT NULL CHECK (scope IN ('worker','principal')),
  task_id TEXT,
  run_id TEXT,
  attempt INTEGER,
  harness TEXT NOT NULL CHECK (harness IN ('claude-code','kilo')),
  harness_version TEXT NOT NULL,
  version_source TEXT NOT NULL,
  surface TEXT NOT NULL CHECK (surface IN ('headless-cli','acp')),
  session_id TEXT NOT NULL,
  transcript_json TEXT NOT NULL,
  snapshot_json TEXT,
  git_json TEXT NOT NULL,
  goal_id TEXT REFERENCES goals(goal_id),
  goal_version INTEGER,
  criterion_states_json TEXT,
  state TEXT NOT NULL CHECK (state IN ('valid','degraded','superseded','archived')),
  label TEXT,
  reason TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_utc TEXT NOT NULL,
  last_event_seq INTEGER NOT NULL,
  last_verified_utc TEXT,
  dedupe_key TEXT NOT NULL UNIQUE,
  locator_redacted_utc TEXT,
  version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX checkpoints_task ON checkpoints(task_id, created_utc);
CREATE INDEX checkpoints_session ON checkpoints(session_id, created_utc);
CREATE INDEX checkpoints_state ON checkpoints(state, created_utc);

CREATE TABLE checkpoint_criteria (
  checkpoint_id TEXT NOT NULL REFERENCES checkpoints(checkpoint_id),
  criterion_id TEXT NOT NULL REFERENCES goal_criteria(criterion_id),
  state_at_capture TEXT NOT NULL,
  PRIMARY KEY (checkpoint_id, criterion_id)
);

CREATE TABLE checkpoint_operations (
  operation_id TEXT PRIMARY KEY,
  command_id TEXT NOT NULL UNIQUE,
  checkpoint_id TEXT NOT NULL REFERENCES checkpoints(checkpoint_id),
  kind TEXT NOT NULL CHECK (kind IN ('restore','fork')),
  new_task_id TEXT,
  new_run_id TEXT,
  new_session_id TEXT,
  new_branch TEXT,
  new_commit TEXT,
  result TEXT NOT NULL CHECK (result IN ('succeeded','rejected','failed')),
  detail_json TEXT,
  created_by TEXT NOT NULL,
  created_utc TEXT NOT NULL
);
CREATE INDEX checkpoint_operations_checkpoint ON checkpoint_operations(checkpoint_id, created_utc);
"""

#: D35 command-id idempotency.  Not in the note's DDL (the note assumes the `commands` inbox); kept here so this
#: module is self-contained and durable when wired by the principal.
IDEMPOTENCY_DDL = """
CREATE TABLE IF NOT EXISTS checkpoint_commands (
  command_id TEXT PRIMARY KEY,
  payload_hash TEXT NOT NULL,
  checkpoint_id TEXT NOT NULL,
  created_utc TEXT NOT NULL
);
"""

# ----------------------------------------------------------------------------------------------- reason codes
#: Stable refusal reason codes.  These are the note's codes; where the note names an invariant without a symbol
#: (command-id conflict, non-valid state, required confirmation/prompt, malformed input) the module defines one
#: and this comment records it, so callers never compare free text.
WORKTREE_CHANGED = "worktree_changed"                    # create: HEAD moved during capture
DIRTY_WORKTREE = "dirty_worktree"                        # create: worktree not clean
WORKTREE_DIRTY = "worktree_dirty"                        # restore/fork: worktree not clean
TRANSCRIPT_UNAVAILABLE = "transcript_unavailable"        # locator absent/unreadable, or degraded checkpoint
CONVERSATION_AHEAD = "conversation_ahead"                # live session moved past the anchor
WORKTREE_MOVED = "worktree_moved"                        # head/tree/branch no longer match
RUN_ACTIVE = "run_active"                                # a run/lease is active; never attach or kill
SNAPSHOT_CORRUPT = "snapshot_corrupt"                    # snapshot hash mismatch
SNAPSHOTS_DISABLED = "snapshots_disabled"                # D90: snapshots are off
HARNESS_VERSION_CHANGED = "harness_version_changed"      # installed version differs from capture
SESSION_MISMATCH = "session_mismatch"                    # current session is not the checkpoint's
TASK_MERGED = "task_merged"                              # integrated work is not reopened
PRINCIPAL_FORK_UNSUPPORTED = "principal_fork_unsupported"  # no isolated principal workspace in v1
CROSS_WORKTREE_FORK_UNQUALIFIED = "cross_worktree_fork_unqualified"  # Kilo directory binding unqualified
FORK_ARTIFACT_CONFLICT = "fork_artifact_conflict"        # new task/branch/worktree already exists
COMMAND_ID_CONFLICT = "command_id_conflict"              # same command_id, different payload
CHECKPOINT_NOT_FOUND = "checkpoint_not_found"            # missing or belongs to another project
CHECKPOINT_NOT_VALID = "checkpoint_not_valid"            # superseded/archived/unknown state
CONFIRM_REQUIRED = "confirm_required"                    # consequential action needs confirm: true
PROMPT_REQUIRED = "prompt_required"                      # worker restore/fork needs the owner instruction
INVALID_INPUT = "invalid_input"                          # malformed/oversized field, control chars, device names

REFUSAL_CODES = frozenset({
    WORKTREE_CHANGED, DIRTY_WORKTREE, WORKTREE_DIRTY, TRANSCRIPT_UNAVAILABLE, CONVERSATION_AHEAD,
    WORKTREE_MOVED, RUN_ACTIVE, SNAPSHOT_CORRUPT, SNAPSHOTS_DISABLED, HARNESS_VERSION_CHANGED,
    SESSION_MISMATCH, TASK_MERGED, PRINCIPAL_FORK_UNSUPPORTED, CROSS_WORKTREE_FORK_UNQUALIFIED,
    FORK_ARTIFACT_CONFLICT, COMMAND_ID_CONFLICT, CHECKPOINT_NOT_FOUND, CHECKPOINT_NOT_VALID,
    CONFIRM_REQUIRED, PROMPT_REQUIRED, INVALID_INPUT,
})

HARNESSES = ("claude-code", "kilo")
SURFACES = ("headless-cli", "acp")
VERSION_SOURCES = ("adapter_manifest", "probe", "unknown")

MAX_LABEL = 200
MAX_REASON = 2000
MAX_ID = 200
MAX_PATH = 4096
MAX_CRITERIA = 200
MAX_PROMPT = 20000

TASK_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
BRANCH_RE = re.compile(r"^(?!-)(?!.*\.\.)[A-Za-z0-9._/-]{1,255}$")
#: Windows reserved device names.  They are never a transcript file, with or without an extension, so they are
#: refused before any filesystem call instead of being `stat`ed (which may talk to the device or a directory).
RESERVED_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{n}" for n in range(1, 10)}
    | {f"LPT{n}" for n in range(1, 10)}
)
#: D49 issuer.  A checkpoint row created by `principal` or `worker` is refused.
ISSUER_RE = re.compile(r"desktop|cli|device:[a-z0-9][a-z0-9-]{3,63}")

GitRunner = Callable[[Sequence[str], str], str]
ArgvBuilder = Callable[..., Sequence[str]]


class CheckpointError(RuntimeError):
    """Base error for checkpoint operations."""


class CheckpointRefused(CheckpointError):
    """A stable refusal reason.  ``code`` is one of :data:`REFUSAL_CODES`."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass(frozen=True)
class LiveState:
    """Live state the caller observed for a restore/fork gate.

    The module does not query the events/tasks/runs tables itself: the caller supplies the event high-water mark,
    the transcript metadata it `stat`ed, the task state and whether a run is active.  ``git`` is the injected
    callable used to re-read the source worktree.  ``target_worktree`` is only used by fork.
    """

    project: str
    git: GitRunner | None = None
    current_event_seq: int | None = None
    transcript: Mapping[str, Any] | None = None
    harness_version: str | None = None
    run_active: bool = False
    task_state: str | None = None
    architect_session: str | None = None
    provider_session_id: str | None = None
    snapshot_enabled: bool = False
    snapshot_ok: bool | None = None
    target_worktree: str | None = None


# ----------------------------------------------------------------------------------------------- helpers
def _utc(now: datetime | str | None = None) -> str:
    if now is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(now, datetime):
        dt = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    elif isinstance(now, str):
        text = now[:-1] + "+00:00" if now.endswith("Z") else now
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    else:
        raise CheckpointRefused(INVALID_INPUT, "now must be a datetime or ISO-8601 string")
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _stamp(now: datetime | str | None = None) -> str:
    return _utc(now)[:19].replace("-", "").replace(":", "") + "Z"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _text(value: Any, name: str, limit: int, *, optional: bool = False) -> str | None:
    if value is None:
        if optional:
            return None
        raise CheckpointRefused(INVALID_INPUT, f"{name} is required")
    if not isinstance(value, str):
        raise CheckpointRefused(INVALID_INPUT, f"{name} must be text")
    if not value.strip():
        if optional:
            return None
        raise CheckpointRefused(INVALID_INPUT, f"{name} is empty")
    if len(value) > limit:
        raise CheckpointRefused(INVALID_INPUT, f"{name} exceeds {limit} characters")
    return value


def _has_control_characters(value: str) -> bool:
    """True for C0/C1 control characters and DEL, including the NUL that `os.stat` rejects with `ValueError`."""
    return any(ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for ch in value)


def _final_path_component(path: str) -> str:
    """The last component under both separators, with the trailing dots/spaces Windows ignores removed."""
    trimmed = path.rstrip("/\\")
    if not trimmed:
        return ""
    return re.split(r"[\\/]", trimmed)[-1].rstrip(" .")


def _is_reserved_device_name(path: str) -> bool:
    """True when the final component is a Windows reserved device name, with or without an extension."""
    component = _final_path_component(path)
    if not component:
        return False
    stem = component.split(".", 1)[0].rstrip(" ")
    return stem.upper() in RESERVED_DEVICE_NAMES


def _validate_transcript_locator(path: str) -> None:
    """Refuse a locator that cannot be a regular transcript file *before* any filesystem call."""
    if _has_control_characters(path):
        raise CheckpointRefused(INVALID_INPUT, "transcript_path contains a control character")
    if _is_reserved_device_name(path):
        raise CheckpointRefused(INVALID_INPUT, "transcript_path names a Windows reserved device")


def _query(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    cur = conn.execute(sql, tuple(params))
    if cur.description is None:
        return []
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _parse_record(row: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(row)
    for column, name in (("transcript_json", "transcript"), ("snapshot_json", "snapshot"),
                         ("git_json", "git"), ("criterion_states_json", "criterion_states")):
        raw = out.pop(column, None)
        out[name] = json.loads(raw) if raw else None
    return out


def _ensure_idempotency_table(conn: sqlite3.Connection) -> None:
    conn.execute(IDEMPOTENCY_DDL)


def _git_text(git: GitRunner | None, argv: Sequence[str], cwd: str) -> str:
    if git is None:
        raise CheckpointRefused(INVALID_INPUT, "a git(argv, cwd) callable is required")
    try:
        out = git(list(argv), cwd)
    except CheckpointRefused:
        raise
    except Exception as exc:  # the injected runner owns its exception type
        raise CheckpointError(f"git {' '.join(argv)} failed: {exc}") from exc
    return out if isinstance(out, str) else str(out)


def _transcript_metadata(path: str) -> dict[str, Any]:
    """`stat` only.  Never opens, reads or parses the transcript.

    A directory, device or any other non-regular file is not a transcript and is refused with
    :data:`TRANSCRIPT_UNAVAILABLE`.
    """
    st = os.stat(path)                     # FileNotFoundError propagates to the caller
    if not stat.S_ISREG(st.st_mode):
        raise CheckpointRefused(TRANSCRIPT_UNAVAILABLE, "transcript locator is not a regular file")
    size = int(st.st_size)
    mtime_ns = int(st.st_mtime_ns)
    locator = {
        "path": path,
        "path_hint": os.path.basename(path)[:MAX_ID],
        "exists_at_capture": True,
        "size": size,
        "mtime_ns": mtime_ns,
        "fingerprint": _hash({"path": path, "size": size, "mtime_ns": mtime_ns}),
    }
    name = path.lower()
    if name.endswith(".jsonl"):
        kind = "claude-jsonl"
    elif name.endswith((".sqlite", ".sqlite3", ".db")):
        kind = "kilo-sqlite"
    else:
        kind = "unknown"
    return {"kind": kind, "locator": locator, "position": {}}


def _git_state(git: GitRunner | None, worktree: str) -> dict[str, Any]:
    head = _git_text(git, ["rev-parse", "HEAD"], worktree).strip()
    tree = _git_text(git, ["rev-parse", "HEAD^{tree}"], worktree).strip()
    branch = _git_text(git, ["rev-parse", "--abbrev-ref", "HEAD"], worktree).strip()
    status = _git_text(git, ["status", "--porcelain=v2", "--branch"], worktree)
    dirty = sum(1 for line in status.splitlines() if line.strip() and not line.startswith("#"))
    return {
        "root": worktree,
        "worktree": worktree,
        "branch": branch,
        "detached": branch == "HEAD",
        "head": head,
        "tree": tree,
        "dirty_count": dirty,
        "status_digest": _hash(status),
        "base_head": None,
    }


def _load(conn: sqlite3.Connection, checkpoint_id: str, project: str) -> tuple[dict[str, Any] | None, str | None]:
    rows = _query(conn, "SELECT * FROM checkpoints WHERE checkpoint_id=?", (checkpoint_id,))
    if not rows or rows[0].get("project_id") != project:
        return None, CHECKPOINT_NOT_FOUND
    return _parse_record(rows[0]), None


def _state_code(record: Mapping[str, Any]) -> str | None:
    state = record.get("state")
    if state == "valid":
        return None
    if state == "degraded":
        return TRANSCRIPT_UNAVAILABLE
    return CHECKPOINT_NOT_VALID


def _snapshot_gate(record: Mapping[str, Any], live: LiveState) -> str | None:
    if not record.get("snapshot"):
        return None
    if not live.snapshot_enabled:
        return SNAPSHOTS_DISABLED
    if live.snapshot_ok is not True:
        return SNAPSHOT_CORRUPT
    return None


def _has_verified_snapshot(record: Mapping[str, Any], live: LiveState) -> bool:
    return bool(record.get("snapshot")) and live.snapshot_enabled and live.snapshot_ok is True


def _conversation_gate(record: Mapping[str, Any], live: LiveState) -> str | None:
    seq = live.current_event_seq
    if seq is None or not isinstance(seq, int) or isinstance(seq, bool):
        return CONVERSATION_AHEAD          # cannot prove the session did not move
    if seq > int(record["last_event_seq"]):
        return CONVERSATION_AHEAD
    transcript = record.get("transcript") or {}
    locator = transcript.get("locator") or {}
    if not locator.get("exists_at_capture"):
        return TRANSCRIPT_UNAVAILABLE
    observed = live.transcript
    if observed is None:
        return TRANSCRIPT_UNAVAILABLE
    if not observed.get("exists", False):
        return TRANSCRIPT_UNAVAILABLE
    if observed.get("size") != locator.get("size") or observed.get("mtime_ns") != locator.get("mtime_ns"):
        return CONVERSATION_AHEAD
    return None


def _worktree_gate(record: Mapping[str, Any], live: LiveState) -> str | None:
    recorded = record.get("git") or {}
    worktree = recorded.get("worktree")
    if not worktree or live.git is None:
        return WORKTREE_MOVED
    try:
        current = _git_state(live.git, worktree)
    except Exception:
        return WORKTREE_MOVED
    if current["head"] != recorded.get("head") or current["tree"] != recorded.get("tree"):
        return WORKTREE_MOVED
    if bool(current["detached"]) != bool(recorded.get("detached")):
        return WORKTREE_MOVED
    if not current["detached"] and current["branch"] != recorded.get("branch"):
        return WORKTREE_MOVED
    if int(current["dirty_count"]) > 0:
        return WORKTREE_DIRTY
    return None


def _payload(command_id: str, **fields: Any) -> dict[str, Any]:
    return {"command_id": command_id, **fields}


# ----------------------------------------------------------------------------------------------- create/read
def create_anchor(
    conn: sqlite3.Connection,
    *,
    command_id: str,
    project: str,
    task: str | None,
    harness: str,
    provider_session_id: str,
    repo_path: str,
    last_event_seq: int,
    transcript_path: str | os.PathLike[str] | None = None,
    label: str | None = None,
    now: datetime | str | None = None,
    git: GitRunner | None = None,
    scope: str | None = None,
    run_id: str | None = None,
    attempt: int | None = None,
    harness_version: str = "unknown",
    version_source: str = "unknown",
    surface: str = "headless-cli",
    reason: str = "anchor checkpoint",
    created_by: str = "cli",
    goal_id: str | None = None,
    goal_version: int | None = None,
    criteria: Sequence[str] | None = None,
    snapshot: bool = False,
) -> dict[str, Any]:
    """Record an anchor checkpoint and return it.

    Raises :class:`CheckpointRefused` with a stable code for every refusal.  The same ``command_id`` with the same
    payload returns the existing record; a different payload for the same id is ``command_id_conflict``.  A new
    command id for the same ``(project, scope, session, head, transcript fingerprint)`` returns the existing record
    (the note's double-click dedupe).  Snapshot mode is always refused with ``snapshots_disabled``.
    """
    command_id = _text(command_id, "command_id", MAX_ID)
    project = _text(project, "project", MAX_ID)
    harness = _text(harness, "harness", 40)
    if harness not in HARNESSES:
        raise CheckpointRefused(INVALID_INPUT, f"harness must be one of {HARNESSES}")
    provider_session_id = _text(provider_session_id, "provider_session_id", MAX_ID)
    try:
        repo_text = os.fspath(repo_path)
    except TypeError:
        raise CheckpointRefused(INVALID_INPUT, "repo_path must be a path") from None
    repo_path = _text(repo_text, "repo_path", MAX_PATH)
    harness_version = _text(harness_version, "harness_version", MAX_ID)
    version_source = _text(version_source, "version_source", 40)
    if version_source not in VERSION_SOURCES:
        raise CheckpointRefused(INVALID_INPUT, f"version_source must be one of {VERSION_SOURCES}")
    surface = _text(surface, "surface", 40)
    if surface not in SURFACES:
        raise CheckpointRefused(INVALID_INPUT, f"surface must be one of {SURFACES}")
    reason = _text(reason, "reason", MAX_REASON)
    label = _text(label, "label", MAX_LABEL, optional=True)
    created_by = _text(created_by, "created_by", MAX_ID)
    if not ISSUER_RE.fullmatch(created_by):
        raise CheckpointRefused(INVALID_INPUT, "created_by must be desktop, cli or device:<id>")
    if scope is None:
        scope = "principal" if task is None else "worker"
    if scope not in ("worker", "principal"):
        raise CheckpointRefused(INVALID_INPUT, "scope must be worker or principal")
    if scope == "worker":
        task = _text(task, "task", 64)
        if not TASK_RE.fullmatch(task):
            raise CheckpointRefused(INVALID_INPUT, "invalid task id")
    elif task is not None:
        raise CheckpointRefused(INVALID_INPUT, "a principal checkpoint has no task")
    run_id = _text(run_id, "run_id", MAX_ID, optional=True)
    goal_id = _text(goal_id, "goal_id", MAX_ID, optional=True)
    if attempt is not None and (not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1):
        raise CheckpointRefused(INVALID_INPUT, "attempt must be a positive integer")
    if not isinstance(last_event_seq, int) or isinstance(last_event_seq, bool) or last_event_seq < 0:
        raise CheckpointRefused(INVALID_INPUT, "last_event_seq must be a non-negative integer")
    if goal_version is not None and (not isinstance(goal_version, int) or isinstance(goal_version, bool)):
        raise CheckpointRefused(INVALID_INPUT, "goal_version must be an integer")
    requested_goal_version = goal_version   # idempotency keys the request, not the resolved current version
    if goal_id is not None:
        has_goals = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='goals'").fetchone()
        if has_goals:
            goal_row = conn.execute("SELECT version FROM goals WHERE goal_id=?", (goal_id,)).fetchone()
            if goal_row is None:
                raise CheckpointRefused(INVALID_INPUT, "goal does not exist")
            if goal_version is None:
                goal_version = int(goal_row[0])
    if criteria is not None:
        if not goal_id:
            raise CheckpointRefused(INVALID_INPUT, "criteria require a goal")
        if not isinstance(criteria, (list, tuple)) or len(criteria) > MAX_CRITERIA:
            raise CheckpointRefused(INVALID_INPUT, "criteria must be a bounded list")
        criteria = [_text(item, "criterion", MAX_ID) for item in criteria]
    if snapshot:
        raise CheckpointRefused(SNAPSHOTS_DISABLED, "snapshots are off by default (D90)")
    if git is None:
        raise CheckpointRefused(INVALID_INPUT, "a git(argv, cwd) callable is required")
    if not os.path.isdir(repo_path):
        raise CheckpointRefused(INVALID_INPUT, "repo_path is not a directory")
    if transcript_path is None:
        raise CheckpointRefused(TRANSCRIPT_UNAVAILABLE, "no transcript locator supplied")
    try:
        transcript_text = os.fspath(transcript_path)
    except TypeError:
        raise CheckpointRefused(INVALID_INPUT, "transcript_path must be a path") from None
    transcript_path = _text(transcript_text, "transcript_path", MAX_PATH)
    _validate_transcript_locator(transcript_path)

    payload = _payload(
        command_id, project=project, task=task, scope=scope, harness=harness,
        provider_session_id=provider_session_id, repo_path=repo_path, last_event_seq=last_event_seq,
        transcript_path=transcript_path, label=label, harness_version=harness_version,
        version_source=version_source, surface=surface, reason=reason, created_by=created_by,
        run_id=run_id, attempt=attempt, goal_id=goal_id, goal_version=requested_goal_version,
        criteria=list(criteria) if criteria is not None else None, snapshot=bool(snapshot),
    )
    payload_hash = _hash(payload)

    _ensure_idempotency_table(conn)
    seen = _query(conn, "SELECT payload_hash, checkpoint_id FROM checkpoint_commands WHERE command_id=?",
                  (command_id,))
    if seen:
        if seen[0]["payload_hash"] != payload_hash:
            raise CheckpointRefused(COMMAND_ID_CONFLICT, "command_id reused with a different payload")
        existing = get_checkpoint(conn, seen[0]["checkpoint_id"])
        if existing is None:
            raise CheckpointRefused(COMMAND_ID_CONFLICT, "command mapping points at a missing checkpoint")
        return existing

    created_utc = _utc(now)
    try:
        metadata = _transcript_metadata(transcript_path)
    except FileNotFoundError:
        raise CheckpointRefused(TRANSCRIPT_UNAVAILABLE, "transcript locator is absent") from None
    except ValueError as exc:                 # defensive: an embedded NUL never reaches here (validated above)
        raise CheckpointRefused(INVALID_INPUT, f"transcript locator is malformed: {exc}") from None
    except OSError as exc:
        raise CheckpointRefused(TRANSCRIPT_UNAVAILABLE, f"transcript locator is unreadable: {exc}") from None

    head_before = _git_text(git, ["rev-parse", "HEAD"], repo_path).strip()
    state = _git_state(git, repo_path)
    metadata["position"] = {"last_event_seq": last_event_seq, "observed_utc": created_utc}
    head_after = _git_text(git, ["rev-parse", "HEAD"], repo_path).strip()
    if head_before != head_after:
        raise CheckpointRefused(WORKTREE_CHANGED, "HEAD moved during capture")
    if state["dirty_count"] > 0:
        raise CheckpointRefused(DIRTY_WORKTREE, "the worktree is not clean")

    dedupe_key = _hash({
        "project": project,
        "scope": scope,
        "session_id": provider_session_id,
        "head": state["head"],
        "transcript_fingerprint": metadata["locator"]["fingerprint"],
    })
    duplicate = _query(conn, "SELECT * FROM checkpoints WHERE dedupe_key=?", (dedupe_key,))
    if duplicate:
        record = _parse_record(duplicate[0])
        conn.execute(
            "INSERT INTO checkpoint_commands (command_id, payload_hash, checkpoint_id, created_utc) "
            "VALUES (?, ?, ?, ?)",
            (command_id, payload_hash, record["checkpoint_id"], created_utc),
        )
        return record

    checkpoint_id = f"CKPT-{_stamp(now)}-{secrets.token_hex(3)}"
    snapshot_json = None
    criterion_states = _json(list(criteria)) if criteria is not None else None
    conn.execute("SAVEPOINT create_anchor")
    try:
        conn.execute(
            "INSERT INTO checkpoints (checkpoint_id, project_id, scope, task_id, run_id, attempt, harness, "
            "harness_version, version_source, surface, session_id, transcript_json, snapshot_json, git_json, "
            "goal_id, goal_version, criterion_states_json, state, label, reason, created_by, created_utc, "
            "last_event_seq, last_verified_utc, dedupe_key, locator_redacted_utc, version) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'valid', ?, ?, ?, ?, ?, NULL, ?, NULL, 1)",
            (checkpoint_id, project, scope, task, run_id, attempt, harness, harness_version, version_source,
             surface, provider_session_id, _json(metadata), snapshot_json, _json(state), goal_id, goal_version,
             criterion_states, label, reason, created_by, created_utc, last_event_seq, dedupe_key),
        )
        conn.execute(
            "INSERT INTO checkpoint_commands (command_id, payload_hash, checkpoint_id, created_utc) "
            "VALUES (?, ?, ?, ?)",
            (command_id, payload_hash, checkpoint_id, created_utc),
        )
        conn.execute("RELEASE create_anchor")
    except BaseException:
        conn.execute("ROLLBACK TO create_anchor")
        conn.execute("RELEASE create_anchor")
        raise
    record = get_checkpoint(conn, checkpoint_id)
    assert record is not None
    return record


def list_checkpoints(conn: sqlite3.Connection, project: str, task: str | None = None) -> list[dict[str, Any]]:
    """List checkpoint metadata for a project, newest first; optionally only one task."""
    project = _text(project, "project", MAX_ID)
    sql = "SELECT * FROM checkpoints WHERE project_id=?"
    args: list[Any] = [project]
    if task is not None:
        task = _text(task, "task", 64)
        sql += " AND task_id=?"
        args.append(task)
    sql += " ORDER BY created_utc DESC, rowid DESC"
    return [_parse_record(row) for row in _query(conn, sql, args)]


def get_checkpoint(conn: sqlite3.Connection, checkpoint_id: str) -> dict[str, Any] | None:
    """Return one checkpoint's metadata, or ``None``."""
    checkpoint_id = _text(checkpoint_id, "checkpoint_id", MAX_ID)
    rows = _query(conn, "SELECT * FROM checkpoints WHERE checkpoint_id=?", (checkpoint_id,))
    return _parse_record(rows[0]) if rows else None


# ----------------------------------------------------------------------------------------------- validation
def validate_restore(conn: sqlite3.Connection, checkpoint_id: str, *, live: LiveState, confirm: bool = True,
                     prompt: str | None = None) -> str | None:
    """Return ``None`` when an anchor restore is exact, else a stable refusal code.

    The caller performs the checks in the note's order and does not touch git/processes until this returns None.
    A worker restore requires the owner's continuation ``prompt``; a principal restore does not.  A verified
    snapshot skips the conversation-exactness gate but still requires the source worktree to match.
    """
    record, code = _load(conn, checkpoint_id, live.project)
    if code:
        return code
    if not confirm:
        return CONFIRM_REQUIRED
    code = _state_code(record)
    if code:
        return code
    if record["scope"] == "worker":
        if not isinstance(prompt, str) or not prompt.strip():
            return PROMPT_REQUIRED
        if len(prompt) > MAX_PROMPT:
            return INVALID_INPUT
    code = _snapshot_gate(record, live)
    if code:
        return code
    if not _has_verified_snapshot(record, live):
        code = _conversation_gate(record, live)
        if code:
            return code
    code = _worktree_gate(record, live)
    if code:
        return code
    if live.task_state == "MERGED":
        return TASK_MERGED
    if live.run_active:
        return RUN_ACTIVE
    if live.harness_version is not None and live.harness_version != record["harness_version"]:
        return HARNESS_VERSION_CHANGED
    if live.provider_session_id is not None and live.provider_session_id != record["session_id"]:
        return SESSION_MISMATCH
    if record["scope"] == "principal" and live.architect_session is not None \
            and live.architect_session != record["session_id"]:
        return SESSION_MISMATCH
    return None


def validate_fork(conn: sqlite3.Connection, checkpoint_id: str, *, live: LiveState, confirm: bool = True,
                  prompt: str | None = None, new_task: str | None = None, new_branch: str | None = None,
                  task_exists: bool = False, branch_exists: bool = False) -> str | None:
    """Return ``None`` when a fork is safe, else a stable refusal code.

    Principal forks are refused in v1 (no isolated principal workspace) and a Kilo fork into a different worktree
    is unqualified (the session's stored directory may win over ``--dir``).  Artifact collisions are refusals, never
    deletes or resets.
    """
    record, code = _load(conn, checkpoint_id, live.project)
    if code:
        return code
    if record["scope"] != "worker":
        return PRINCIPAL_FORK_UNSUPPORTED
    if not confirm:
        return CONFIRM_REQUIRED
    if not isinstance(prompt, str) or not prompt.strip():
        return PROMPT_REQUIRED
    if len(prompt) > MAX_PROMPT:
        return INVALID_INPUT
    if new_task is not None and (not isinstance(new_task, str) or not TASK_RE.fullmatch(new_task)):
        return INVALID_INPUT
    if new_branch is not None and (not isinstance(new_branch, str) or not BRANCH_RE.fullmatch(new_branch)):
        return INVALID_INPUT
    if task_exists or branch_exists:
        return FORK_ARTIFACT_CONFLICT
    recorded_worktree = (record.get("git") or {}).get("worktree")
    if record["harness"] == "kilo" and (live.target_worktree is None or live.target_worktree != recorded_worktree):
        return CROSS_WORKTREE_FORK_UNQUALIFIED
    code = _state_code(record)
    if code:
        return code
    code = _snapshot_gate(record, live)
    if code:
        return code
    if not _has_verified_snapshot(record, live):
        code = _conversation_gate(record, live)
        if code:
            return code
    code = _worktree_gate(record, live)
    if code:
        return code
    if live.task_state == "MERGED":
        return TASK_MERGED
    if live.run_active:
        return RUN_ACTIVE
    if live.harness_version is not None and live.harness_version != record["harness_version"]:
        return HARNESS_VERSION_CHANGED
    return None


# ----------------------------------------------------------------------------------------------- plans
def _require(conn: sqlite3.Connection, checkpoint_id: str) -> dict[str, Any]:
    record = get_checkpoint(conn, checkpoint_id)
    if record is None:
        raise CheckpointRefused(CHECKPOINT_NOT_FOUND)
    return record


def _snapshot_path(record: Mapping[str, Any], supplied: str | None) -> str | None:
    if supplied is not None:
        return supplied
    snapshot = record.get("snapshot") or {}
    return snapshot.get("path") or (snapshot.get("locator") or {}).get("path")


def plan_restore(conn: sqlite3.Connection, checkpoint_id: str, *, builder: ArgvBuilder,
                 prompt: str | None = None, snapshot_path: str | None = None,
                 worktree: str | None = None) -> list[str]:
    """Return the harness argv for a restore through the injected builder.  Never runs anything."""
    record = _require(conn, checkpoint_id)
    cwd = worktree or (record.get("git") or {}).get("worktree")
    path = _snapshot_path(record, snapshot_path)
    argv = builder(harness=record["harness"], session_id=record["session_id"], cwd=cwd, prompt=prompt,
                   fork=path is not None, snapshot_path=path)
    return list(argv)


def plan_fork(conn: sqlite3.Connection, checkpoint_id: str, *, builder: ArgvBuilder, prompt: str,
              new_task: str | None = None, new_branch: str | None = None, target_worktree: str | None = None,
              snapshot_path: str | None = None) -> list[str]:
    """Return the harness argv for a fork through the injected builder.  Never runs anything."""
    record = _require(conn, checkpoint_id)
    cwd = target_worktree or (record.get("git") or {}).get("worktree")
    path = _snapshot_path(record, snapshot_path)
    argv = builder(harness=record["harness"], session_id=record["session_id"], cwd=cwd, prompt=prompt,
                   fork=True, snapshot_path=path)
    return list(argv)
