"""Per-project SQLite event store (DCC-01; design: docs/architecture/DCC-01_STATE_AND_EVENTS.md, DECISIONS D20, D22).

Append-only event log with a store-assigned monotonic ``seq``, idempotent append, content kept apart from
metadata, projections for tasks and runs, ingest cursors, migrations with pre-migration backups, and integrity
checks. Standard library only. All writes use ``BEGIN IMMEDIATE`` so concurrent writers (supervisor, CLI,
runners) serialize on SQLite's write lock; no transaction is held across provider I/O.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import contracts

SCHEMA_VERSION = 6  # D107: v5 adds conversation checkpoints; D121: v6 widens checkpoint operation kinds (R19A)
COMMAND_STATES = ("accepted", "executing", "succeeded", "failed", "rejected")
#: D53 goals. Levels are ordered (a child sits strictly below its parent). Completion is set by the supervisor's
#: evidence gate only; owners may pause, resume, cancel and reopen.
GOAL_LEVELS = ("project", "mission", "worker", "task")
GOAL_STATES = ("active", "paused", "blocked", "complete", "cancelled")
GOAL_TRANSITIONS = {"active": ("paused", "blocked", "complete", "cancelled"),
                    "paused": ("active", "cancelled"),
                    "blocked": ("active", "cancelled"),
                    "complete": ("active",),          # reopened when evidence goes stale or the owner rejects it
                    "cancelled": ()}
CRITERION_KINDS = ("task_merged", "verify_command", "artifact", "owner_review")
CRITERION_STATES = ("pending", "satisfied", "failed", "stale")

MIGRATIONS: dict[int, str] = {  # v5 is appended below from checkpoints.py
    1: """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  idempotency_key TEXT UNIQUE,
  schema_version INTEGER NOT NULL,
  kind TEXT NOT NULL,
  observed_at_utc TEXT NOT NULL,
  recorded_at_utc TEXT NOT NULL,
  project_id TEXT NOT NULL,
  mission_id TEXT, task_id TEXT, attempt INTEGER, run_id TEXT,
  source TEXT NOT NULL, actor_role TEXT NOT NULL, actor_id TEXT,
  provider TEXT, model TEXT, session_id TEXT,
  correlation_id TEXT, causation_id TEXT,
  provenance TEXT NOT NULL, visibility TEXT NOT NULL,
  payload_json TEXT NOT NULL, raw_ref_json TEXT
);
CREATE INDEX events_task ON events(task_id, seq);
CREATE INDEX events_run ON events(run_id, seq);
CREATE INDEX events_kind ON events(kind, seq);
CREATE TABLE event_content (
  event_id TEXT PRIMARY KEY REFERENCES events(event_id) ON DELETE CASCADE,
  text TEXT NOT NULL
);
CREATE TABLE tasks (
  task_id TEXT PRIMARY KEY, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
  branch TEXT, worktree TEXT, depends_json TEXT NOT NULL DEFAULT '[]', last_seq INTEGER NOT NULL
);
CREATE TABLE runs (
  run_id TEXT PRIMARY KEY, task_id TEXT, attempt INTEGER, role TEXT, provider TEXT, model TEXT,
  session_id TEXT, started_utc TEXT, ended_utc TEXT, exit_code INTEGER, last_seq INTEGER NOT NULL
);
CREATE TABLE ingest_cursors (
  log TEXT PRIMARY KEY, run_id TEXT, byte_offset INTEGER NOT NULL, line_no INTEGER NOT NULL,
  updated_utc TEXT NOT NULL
);
CREATE TABLE owner_messages (
  message_id TEXT PRIMARY KEY, created_utc TEXT NOT NULL, path TEXT, state TEXT NOT NULL,
  delivered_seq INTEGER
);
""",
    # v2 (D35): tasks becomes the scheduling authority (full record), durable command inbox, message delivery.
    2: """
ALTER TABLE tasks ADD COLUMN record_json TEXT;
ALTER TABLE tasks ADD COLUMN priority INTEGER NOT NULL DEFAULT 50;
CREATE TABLE commands (
  command_id TEXT PRIMARY KEY, kind TEXT NOT NULL, args_json TEXT NOT NULL, issued_by TEXT NOT NULL,
  issued_at_utc TEXT NOT NULL, state TEXT NOT NULL, result_json TEXT, updated_at_utc TEXT NOT NULL
);
CREATE INDEX commands_state ON commands(state, issued_at_utc);
ALTER TABLE owner_messages ADD COLUMN command_id TEXT;
ALTER TABLE owner_messages ADD COLUMN activation TEXT;
ALTER TABLE owner_messages ADD COLUMN session_id TEXT;
ALTER TABLE owner_messages ADD COLUMN answered_seq INTEGER
""",
    # v3 (D39): re-derivation never rewrites history; a replaced provider-derived event is linked to its replacement.
    3: """
CREATE TABLE event_supersessions (
  original_event_id TEXT PRIMARY KEY REFERENCES events(event_id),
  replacement_seq INTEGER NOT NULL, reason TEXT NOT NULL, normalizer_version INTEGER NOT NULL, created_utc TEXT NOT NULL
);
CREATE INDEX supersessions_replacement ON event_supersessions(replacement_seq)
""",
    # v4 (D53): persistent goals over the existing lifecycle. Completion is evidence-gated by the supervisor.
    4: """
CREATE TABLE goals (
  goal_id TEXT PRIMARY KEY, parent_id TEXT REFERENCES goals(goal_id),
  level TEXT NOT NULL CHECK (level IN ('project','mission','worker','task')),
  title TEXT NOT NULL, outcome TEXT NOT NULL, state TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 50,
  responsible TEXT NOT NULL, spec_json TEXT NOT NULL, limits_json TEXT NOT NULL,
  created_by TEXT NOT NULL, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL, completed_utc TEXT,
  blocked_reason TEXT, version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX goals_state ON goals(state, priority);
CREATE TABLE goal_criteria (
  criterion_id TEXT PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goals(goal_id),
  kind TEXT NOT NULL, spec_json TEXT NOT NULL, state TEXT NOT NULL,
  evidence_json TEXT, evaluated_utc TEXT
);
CREATE INDEX goal_criteria_goal ON goal_criteria(goal_id);
CREATE TABLE goal_dependencies (
  goal_id TEXT NOT NULL REFERENCES goals(goal_id), depends_on TEXT NOT NULL REFERENCES goals(goal_id),
  PRIMARY KEY (goal_id, depends_on)
);
CREATE TABLE goal_continuations (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL REFERENCES goals(goal_id),
  created_utc TEXT NOT NULL, reason TEXT NOT NULL, progress_marker TEXT NOT NULL, outcome TEXT
)
""",
}

COLUMNS = ("event_id", "idempotency_key", "schema_version", "kind", "observed_at_utc", "recorded_at_utc",
           "project_id", "mission_id", "task_id", "attempt", "run_id", "source", "actor_role", "actor_id",
           "provider", "model", "session_id", "correlation_id", "causation_id", "provenance", "visibility",
           "payload_json", "raw_ref_json")


#: D49: who issued an owner command. `device:<id>` is reserved for the remote gateway (NEXUS Mobile), which sets
#: it server-side from the authenticated device; no client chooses its own issuer.
ISSUER_RE = re.compile(r"desktop|cli|principal|worker|device:[a-z0-9][a-z0-9-]{3,63}")  # D72: agent issuers

import checkpoints as _ckpt  # noqa: E402 - D107: the v5 DDL lives with the module that owns it
MIGRATIONS[5] = _ckpt.SCHEMA_V5_DDL + _ckpt.IDEMPOTENCY_DDL
MIGRATIONS[6] = _ckpt.SCHEMA_V6_DDL  # D121: resume / fork / worktree_restore


class StoreError(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Store:
    def __init__(self, path: Path, project_id: str, backup_dir: Path | None = None, migrate: bool = True):
        self.path = Path(path)
        self.project_id = project_id
        self.backup_dir = backup_dir or self.path.parent / "backups"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)  # explicit transactions
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=10000")
        self.db.execute("PRAGMA synchronous=NORMAL")
        if migrate:
            self.migrate()
        else:  # API / UI writers never migrate: the supervisor's runtime owns the schema
            v = self.version()
            if v != SCHEMA_VERSION:
                self.db.close()
                raise StoreError(f"database schema {v}, this code needs {SCHEMA_VERSION}; start the supervisor "
                                 "on the current runtime to migrate")
            self._check_project()

    # ---------------------------------------------------------------------------------------- schema
    def version(self) -> int:
        has = self.db.execute("SELECT 1 FROM sqlite_master WHERE name='schema_migrations'").fetchone()
        if not has:
            return 0
        row = self.db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0] or 0)

    def migrate(self) -> None:
        cur = self.version()
        if cur > SCHEMA_VERSION:
            raise StoreError(f"database schema {cur} is newer than this code ({SCHEMA_VERSION}); refusing to open")
        if cur == SCHEMA_VERSION:
            self._check_project()
            return
        if cur > 0:  # non-empty database: back it up before changing it
            self.backup(self.backup_dir / f"dcc-v{cur}-{datetime.now().strftime('%Y%m%dT%H%M%S')}.sqlite3")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.version() < 1:
                self.db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, "
                                "applied_at_utc TEXT NOT NULL)")
            for v in range(self.version() + 1, SCHEMA_VERSION + 1):
                for stmt in MIGRATIONS[v].split(";"):
                    if stmt.strip():
                        self.db.execute(stmt)
                self.db.execute("INSERT INTO schema_migrations VALUES (?, ?)", (v, _utc()))
            self.db.execute("INSERT OR IGNORE INTO meta VALUES ('project_id', ?)", (self.project_id,))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self._check_project()

    def _check_project(self) -> None:
        row = self.db.execute("SELECT value FROM meta WHERE key='project_id'").fetchone()
        if row and row[0] != self.project_id:
            raise StoreError(f"database belongs to project {row[0]!r}, not {self.project_id!r}")

    # ---------------------------------------------------------------------------------------- writes
    def append(self, events: list[dict], cursor: dict | None = None) -> dict:
        """Append events atomically (all or none). Duplicates by idempotency key or event id are skipped.
        ``cursor`` = {log, run_id, byte_offset, line_no} is stored in the same transaction (ingest)."""
        for ev in events:
            errs = contracts.validate(ev)
            if errs:
                raise StoreError(f"invalid event {ev.get('kind')!r}: {'; '.join(errs)}")
            if ev["project_id"] != self.project_id:
                raise StoreError(f"event for project {ev['project_id']!r} offered to store of {self.project_id!r}")
        inserted, dup, seqs = 0, 0, []
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for ev in events:
                seq = self._insert(ev)
                if seq is None:
                    dup += 1
                    continue
                inserted += 1
                seqs.append(seq)
                self._project(ev, seq)
            if cursor:
                self.db.execute(
                    "INSERT INTO ingest_cursors VALUES (:log, :run_id, :byte_offset, :line_no, :t) "
                    "ON CONFLICT(log) DO UPDATE SET run_id=excluded.run_id, byte_offset=excluded.byte_offset, "
                    "line_no=excluded.line_no, updated_utc=excluded.updated_utc", {**cursor, "t": _utc()})
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return {"inserted": inserted, "duplicates": dup, "seqs": seqs}

    def _insert(self, ev: dict) -> int | None:
        prov = ev.get("provider") or {}
        actor = ev.get("actor") or {}
        row = {
            "event_id": ev["event_id"], "idempotency_key": ev.get("idempotency_key"),
            "schema_version": ev["schema_version"], "kind": ev["kind"], "observed_at_utc": ev["observed_at_utc"],
            "recorded_at_utc": _utc(), "project_id": ev["project_id"], "mission_id": ev.get("mission_id"),
            "task_id": ev.get("task_id"), "attempt": ev.get("attempt"), "run_id": ev.get("run_id"),
            "source": ev["source"], "actor_role": actor.get("role"), "actor_id": actor.get("id"),
            "provider": prov.get("name"), "model": prov.get("model"), "session_id": prov.get("session_id"),
            "correlation_id": ev.get("correlation_id"), "causation_id": ev.get("causation_id"),
            "provenance": ev["provenance"], "visibility": ev["visibility"],
            "payload_json": json.dumps(ev["payload"], ensure_ascii=False, sort_keys=True),
            "raw_ref_json": json.dumps(ev["raw_ref"]) if ev.get("raw_ref") else None,
        }
        c = self.db.execute(
            f"INSERT INTO events ({', '.join(COLUMNS)}) VALUES ({', '.join(':' + k for k in COLUMNS)}) "
            "ON CONFLICT DO NOTHING", row)
        if c.rowcount != 1:
            return None
        seq = c.lastrowid
        if ev.get("content") is not None:
            self.db.execute("INSERT INTO event_content VALUES (?, ?)", (ev["event_id"], ev["content"]))
        return seq

    def _project(self, ev: dict, seq: int) -> None:
        kind, p, tid = ev["kind"], ev["payload"], ev.get("task_id")
        if kind == "task.created" and tid and self.authority() != "sqlite":
            self.db.execute(
                "INSERT INTO tasks (task_id, state, attempts, branch, worktree, depends_json, last_seq) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(task_id) DO UPDATE SET "
                "state=excluded.state, branch=excluded.branch, worktree=excluded.worktree, "
                "depends_json=excluded.depends_json, last_seq=excluded.last_seq",
                (tid, p["state"], int(p.get("attempts") or 0), p.get("branch"), p.get("worktree"),
                 json.dumps(p.get("depends_on") or []), seq))
        elif kind == "task.transition" and tid and self.authority() != "sqlite":
            c = self.db.execute("UPDATE tasks SET state=?, attempts=COALESCE(?, attempts), last_seq=? "
                                "WHERE task_id=?", (p["to_state"], p.get("attempts"), seq, tid))
            if c.rowcount == 0:  # transition of a task created before the store existed
                self.db.execute("INSERT INTO tasks (task_id, state, attempts, last_seq) VALUES (?, ?, ?, ?)",
                                (tid, p["to_state"], int(p.get("attempts") or 0), seq))
        run_id = ev.get("run_id")
        if run_id and kind in ("run.started", "run.ended", "session.started", "session.resumed", "task.dispatched"):
            prov = ev.get("provider") or {}
            self.db.execute(
                "INSERT INTO runs (run_id, task_id, attempt, role, provider, model, session_id, started_utc, "
                "last_seq) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(run_id) DO UPDATE SET "
                "provider=COALESCE(excluded.provider, provider), model=COALESCE(excluded.model, model), "
                "session_id=COALESCE(excluded.session_id, session_id), last_seq=excluded.last_seq",
                (run_id, tid, ev.get("attempt"), (ev.get("actor") or {}).get("role"), prov.get("name"),
                 prov.get("model"), prov.get("session_id"), ev["observed_at_utc"], seq))
            if kind == "run.ended":
                self.db.execute("UPDATE runs SET ended_utc=?, exit_code=? WHERE run_id=?",
                                (ev["observed_at_utc"], p.get("exit_code"), run_id))
        if kind == "owner.instruction":
            self.db.execute("INSERT OR IGNORE INTO owner_messages (message_id, created_utc, path, state, delivered_seq, "
                            "command_id) VALUES (?, ?, ?, 'queued', ?, ?)",
                            (p["message_id"], ev["observed_at_utc"], p.get("path"), seq, p.get("command_id")))

    # ---------------------------------------------------------------------------------------- authority (v2)
    def meta(self, key: str) -> str | None:
        r = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else None

    def authority(self) -> str:
        """'sqlite' once the registry has been migrated (D35); 'json' before."""
        return self.meta("scheduler_authority") or "json"

    def registry(self) -> dict[str, dict]:
        """The authoritative task registry (full records), keyed by task id."""
        out = {}
        for r in self.db.execute("SELECT task_id, record_json FROM tasks WHERE record_json IS NOT NULL"):
            out[r[0]] = json.loads(r[1])
        return out

    def _upsert_records(self, new: dict[str, dict], changed: list[str], seq: int) -> None:
        for tid in changed:
            rec = new[tid]
            self.db.execute(
                "INSERT INTO tasks (task_id, state, attempts, branch, worktree, depends_json, last_seq, record_json, "
                "priority) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(task_id) DO UPDATE SET state=excluded.state, "
                "attempts=excluded.attempts, branch=excluded.branch, worktree=excluded.worktree, "
                "depends_json=excluded.depends_json, last_seq=MAX(tasks.last_seq, excluded.last_seq), "
                "record_json=excluded.record_json, priority=excluded.priority",
                (tid, rec.get("state"), int(rec.get("attempts") or 0), rec.get("branch"), rec.get("worktree"),
                 json.dumps(rec.get("depends_on") or []), seq, json.dumps(rec, ensure_ascii=False),
                 int(rec.get("priority", 50))))

    def commit_registry(self, new: dict[str, dict], events: list[dict]) -> dict:
        """Atomically store changed task records and their events (D35). Records unchanged in content are skipped.
        Raises if the registry is not (yet) the authority."""
        if self.authority() != "sqlite":
            raise StoreError("registry authority is not sqlite")
        for ev in events:
            errs = contracts.validate(ev)
            if errs:
                raise StoreError(f"invalid event {ev.get('kind')!r}: {'; '.join(errs)}")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            current = {r[0]: r[1] for r in self.db.execute("SELECT task_id, record_json FROM tasks")}
            changed = [tid for tid, rec in new.items()
                       if current.get(tid) != json.dumps(rec, ensure_ascii=False)]
            seqs = []
            for ev in events:
                s = self._insert(ev)
                if s is not None:
                    seqs.append(s)
                    self._project(ev, s)
            self._upsert_records(new, changed, max(seqs) if seqs else self._head_in_tx())
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return {"changed": changed, "events": len(seqs)}

    def _head_in_tx(self) -> int:
        return int(self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()[0])

    def import_registry(self, registry: dict[str, dict], source: str) -> dict:
        """One-time migration (D35): backup, import every record, verify, then flip the authority."""
        if self.authority() == "sqlite":
            return {"imported": 0, "already": True}
        self.backup(self.backup_dir / f"dcc-pre-authority-{datetime.now().strftime('%Y%m%dT%H%M%S')}.sqlite3")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self._upsert_records(registry, list(registry), self._head_in_tx())
            back = {r[0]: json.loads(r[1]) for r in
                    self.db.execute("SELECT task_id, record_json FROM tasks WHERE record_json IS NOT NULL")}
            if back != registry:
                raise StoreError("registry import verification failed")
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('scheduler_authority', 'sqlite')")
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('authority_migrated_from', ?)", (source,))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return {"imported": len(registry), "already": False}

    # ---------------------------------------------------------------------------------------- commands (v2)
    def submit_command(self, command_id: str, kind: str, args: dict, issued_by: str) -> dict:
        """Durable, idempotent inbox insert. Re-submitting the same id returns the existing command; the same id with
        a different payload is a conflict (D35); the same id from a different issuer is a conflict too (D49): an
        issuer can never claim or replay another issuer's command."""
        if not isinstance(issued_by, str) or not ISSUER_RE.fullmatch(issued_by):
            raise StoreError(f"invalid issuer {issued_by!r}")
        payload = json.dumps(args, ensure_ascii=False, sort_keys=True)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()
            if row is not None:
                self.db.execute("COMMIT")
                if row["kind"] != kind or row["args_json"] != payload:
                    raise StoreError("command id reused with a different payload")
                if row["issued_by"] != issued_by:
                    raise StoreError("command id reused by a different issuer")
                return self._command_dict(row) | {"duplicate": True}
            now = _utc()
            self.db.execute("INSERT INTO commands VALUES (?, ?, ?, ?, ?, 'accepted', NULL, ?)",
                            (command_id, kind, payload, issued_by, now, now))
            self.db.execute("COMMIT")
        except StoreError:
            raise
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return self.get_command(command_id) | {"duplicate": False}

    def _command_dict(self, row) -> dict:
        d = dict(row)
        d["args"] = json.loads(d.pop("args_json"))
        d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
        return d

    def get_command(self, command_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM commands WHERE command_id=?", (command_id,)).fetchone()
        return self._command_dict(row) if row else None

    def commands(self, states: tuple[str, ...] | None = None, limit: int = 200) -> list[dict]:
        q, args = "SELECT * FROM commands", []
        if states:
            q += f" WHERE state IN ({','.join('?' * len(states))})"
            args = list(states)
        q += " ORDER BY issued_at_utc, rowid LIMIT ?"
        return [self._command_dict(r) for r in self.db.execute(q, args + [limit])]

    def set_command_state(self, command_id: str, state: str, result: dict | None = None,
                          events: list[dict] | None = None) -> None:
        if state not in COMMAND_STATES:
            raise StoreError(f"invalid command state {state!r}")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("UPDATE commands SET state=?, result_json=?, updated_at_utc=? WHERE command_id=?",
                            (state, json.dumps(result, ensure_ascii=False) if result is not None else None, _utc(),
                             command_id))
            for ev in events or []:
                s = self._insert(ev)
                if s is not None:
                    self._project(ev, s)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    # ---------------------------------------------------------------------------------------- goals (v4, D53)
    def _tx(self, fn, events):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            out = fn()
            for ev in events or []:
                s = self._insert(ev)
                if s is not None:
                    self._project(ev, s)
            self.db.execute("COMMIT")
            return out
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def create_goal(self, goal: dict, criteria: list, depends_on: list, created_by: str, events_for=None) -> dict:
        """Insert a goal with its criteria and dependencies in one transaction. `events_for(row)` builds the audit
        events (the supervisor's contract events) for the same transaction."""
        level, parent = goal["level"], goal.get("parent_id")
        if level not in GOAL_LEVELS:
            raise StoreError(f"invalid goal level {level!r}")
        if parent:
            prow = self.db.execute("SELECT level FROM goals WHERE goal_id=?", (parent,)).fetchone()
            if prow is None:
                raise StoreError(f"unknown parent goal {parent!r}")
            if GOAL_LEVELS.index(prow["level"]) >= GOAL_LEVELS.index(level):
                raise StoreError(f"a {level} goal cannot sit under a {prow[0]} goal")
        for c in criteria:
            if c.get("kind") not in CRITERION_KINDS:
                raise StoreError(f"invalid criterion kind {c.get('kind')!r}")
        for d in depends_on:
            if self.db.execute("SELECT 1 FROM goals WHERE goal_id=?", (d,)).fetchone() is None:
                raise StoreError(f"unknown dependency {d!r}")
        if self.db.execute("SELECT 1 FROM goals WHERE goal_id=?", (goal["goal_id"],)).fetchone():
            raise StoreError("goal id already exists")
        now = _utc()
        row = {"goal_id": goal["goal_id"], "parent_id": parent, "level": level, "title": goal["title"],
               "outcome": goal["outcome"], "state": "active", "priority": int(goal.get("priority", 50)),
               "responsible": goal.get("responsible", "principal"), "spec_json": json.dumps(goal.get("spec") or {}),
               "limits_json": json.dumps(goal.get("limits") or {}), "created_by": created_by,
               "created_utc": now, "updated_utc": now}

        def do():
            cols = ", ".join(row)
            marks = ", ".join("?" * len(row))
            self.db.execute(f"INSERT INTO goals ({cols}) VALUES ({marks})", tuple(row.values()))
            for i, c in enumerate(criteria):
                self.db.execute("INSERT INTO goal_criteria VALUES (?, ?, ?, ?, ?, NULL, NULL)",
                                (f"{goal['goal_id']}.c{i + 1}", goal["goal_id"], c["kind"], json.dumps(c.get("spec") or {}),
                                 "pending"))
            for d in depends_on:
                self.db.execute("INSERT INTO goal_dependencies VALUES (?, ?)", (goal["goal_id"], d))
        self._tx(do, events_for(row) if events_for else None)
        return self.goal(goal["goal_id"])

    def goal(self, goal_id: str):
        r = self.db.execute("SELECT * FROM goals WHERE goal_id=?", (goal_id,)).fetchone()
        if r is None:
            return None
        g = dict(r)
        g["spec"] = json.loads(g.pop("spec_json"))
        g["limits"] = json.loads(g.pop("limits_json"))
        crit = []
        for c in self.db.execute("SELECT * FROM goal_criteria WHERE goal_id=? ORDER BY criterion_id", (goal_id,)):
            d = dict(c)
            d["spec"] = json.loads(d.pop("spec_json"))
            ev = d.pop("evidence_json")
            d["evidence"] = json.loads(ev) if ev else None
            crit.append(d)
        g["criteria"] = crit
        g["depends_on"] = [x[0] for x in self.db.execute("SELECT depends_on FROM goal_dependencies WHERE goal_id=?", (goal_id,))]
        return g

    def goals(self, states=None) -> list:
        q, args = "SELECT goal_id FROM goals", ()
        if states:
            q += " WHERE state IN (" + ", ".join("?" * len(states)) + ")"
            args = tuple(states)
        return [self.goal(r[0]) for r in self.db.execute(q + " ORDER BY priority, created_utc", args).fetchall()]

    def set_goal_state(self, goal_id: str, state: str, reason=None, events=None, expected_version=None) -> dict:
        g = self.goal(goal_id)
        if g is None:
            raise StoreError(f"unknown goal {goal_id!r}")
        if state not in GOAL_TRANSITIONS.get(g["state"], ()):
            raise StoreError(f"goal {goal_id}: {g['state']} -> {state} is not allowed")
        if expected_version is not None and expected_version != g["version"]:
            raise StoreError(f"goal {goal_id} changed (version {g['version']}, expected {expected_version})")
        now = _utc()
        done = now if state == "complete" else (None if state == "active" else g["completed_utc"])
        self._tx(lambda: self.db.execute(
            "UPDATE goals SET state=?, blocked_reason=?, updated_utc=?, completed_utc=?, version=version+1 WHERE goal_id=?",
            (state, reason if state == "blocked" else None, now, done, goal_id)), events)
        return self.goal(goal_id)

    def edit_goal(self, goal_id: str, fields: dict, expected_version: int, events=None) -> dict:
        g = self.goal(goal_id)
        if g is None:
            raise StoreError(f"unknown goal {goal_id!r}")
        if expected_version != g["version"]:
            raise StoreError(f"goal {goal_id} changed (version {g['version']}, expected {expected_version})")
        bad = set(fields) - {"title", "outcome", "priority", "spec", "limits"}
        if bad:
            raise StoreError(f"not editable: {sorted(bad)}")
        sets, args = [], []
        for k, v in fields.items():
            col = {"spec": "spec_json", "limits": "limits_json"}.get(k, k)
            sets.append(col + "=?")
            args.append(json.dumps(v) if k in ("spec", "limits") else v)
        sql = "UPDATE goals SET " + ", ".join(sets) + ", updated_utc=?, version=version+1 WHERE goal_id=?"
        self._tx(lambda: self.db.execute(sql, (*args, _utc(), goal_id)), events)
        return self.goal(goal_id)

    def set_criterion(self, criterion_id: str, state: str, evidence, events=None) -> None:
        if state not in CRITERION_STATES:
            raise StoreError(f"invalid criterion state {state!r}")
        self._tx(lambda: self.db.execute(
            "UPDATE goal_criteria SET state=?, evidence_json=?, evaluated_utc=? WHERE criterion_id=?",
            (state, json.dumps(evidence) if evidence is not None else None, _utc(), criterion_id)), events)

    def continuations(self, goal_id: str) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM goal_continuations WHERE goal_id=? ORDER BY seq", (goal_id,))]

    def add_continuation(self, goal_id: str, reason: str, marker: str, events=None) -> None:
        self._tx(lambda: self.db.execute("INSERT INTO goal_continuations (goal_id, created_utc, reason, progress_marker) "
                                         "VALUES (?, ?, ?, ?)", (goal_id, _utc(), reason, marker)), events)

    def progress_marker(self) -> str:
        """The newest seq of an event that counts as engineering progress (task transitions, merges, goal
        evidence). Tool chatter is not progress."""
        r = self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM events WHERE kind IN "
                            "('task.transition', 'task.dispatched', 'goal.criterion', 'integration.merged', 'test.result')").fetchone()
        return str(r[0])

    # ---------------------------------------------------------------------------------------- reads
    def head(self) -> int:
        return int(self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()[0])

    def read_since(self, seq: int = 0, limit: int = 500, include_content: bool = False,
                   task_id: str | None = None, include_superseded: bool = False) -> list[dict]:
        """Events with seq > ``seq`` in order (replay / subscription catch-up). Superseded provider-derived events
        (D39) are hidden unless ``include_superseded``; they are never deleted."""
        q = "SELECT e.*" + (", c.text AS content" if include_content else "") + " FROM events e"
        if include_content:
            q += " LEFT JOIN event_content c ON c.event_id = e.event_id"
        q += " WHERE e.seq > ?" + (" AND e.task_id = ?" if task_id else "")
        if not include_superseded and self.version() >= 3:
            q += " AND e.event_id NOT IN (SELECT original_event_id FROM event_supersessions)"
        q += " ORDER BY e.seq LIMIT ?"
        args = (seq, task_id, limit) if task_id else (seq, limit)
        out = []
        for r in self.db.execute(q, args):
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json"))
            d["raw_ref"] = json.loads(d.pop("raw_ref_json")) if d.get("raw_ref_json") else None
            out.append(d)
        return out

    def cursor(self, log: str) -> dict | None:
        r = self.db.execute("SELECT * FROM ingest_cursors WHERE log=?", (log,)).fetchone()
        return dict(r) if r else None

    def observed_model(self, run_id: str) -> str | None:
        """The model the provider itself reported when the run's session started (never a configured alias)."""
        r = self.db.execute("SELECT model FROM events WHERE run_id=? AND kind='session.started' AND model IS NOT NULL "
                            "ORDER BY seq LIMIT 1", (run_id,)).fetchone()
        return r[0] if r else None

    def last_session(self, run_id: str) -> str | None:
        r = self.db.execute("SELECT session_id FROM events WHERE run_id=? AND session_id IS NOT NULL "
                            "ORDER BY seq DESC LIMIT 1", (run_id,)).fetchone()
        return r[0] if r else None

    def tasks(self) -> dict[str, dict]:
        return {r["task_id"]: dict(r) for r in self.db.execute("SELECT * FROM tasks")}

    def mark_messages(self, message_ids: list[str], state: str, activation: str | None = None,
                      session_id: str | None = None, events: list[dict] | None = None) -> None:
        """Owner message delivery state (queued -> delivered -> answered), with its events (D36)."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for mid in message_ids:
                self.db.execute("UPDATE owner_messages SET state=?, activation=COALESCE(?, activation), "
                                "session_id=COALESCE(?, session_id) WHERE message_id=?",
                                (state, activation, session_id, mid))
            for ev in events or []:
                s = self._insert(ev)
                if s is not None:
                    self._project(ev, s)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def owner_messages(self, limit: int = 500) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM owner_messages ORDER BY created_utc LIMIT ?", (limit,))]

    def reprocess_line(self, run_id: str, log: str, line_no: int, new_events: list[dict], version: int,
                       reason: str) -> dict:
        """D39: replace the derived events of one raw log line by a newer normalizer's output — append the new events
        and link every current original of that line to the first replacement. Unchanged output is a no-op."""
        cur = [dict(r) for r in self.db.execute(
            "SELECT e.event_id, e.seq, e.kind, e.payload_json FROM events e WHERE e.run_id=? "
            "AND json_extract(e.raw_ref_json, '$.log')=? AND json_extract(e.raw_ref_json, '$.line')=? "
            "AND e.event_id NOT IN (SELECT original_event_id FROM event_supersessions) ORDER BY e.seq",
            (run_id, log, line_no))]
        same = [(c["kind"], json.loads(c["payload_json"])) for c in cur] == [(e["kind"], e["payload"]) for e in new_events]
        if same or not new_events:
            return {"replaced": 0, "added": 0}
        self.db.execute("BEGIN IMMEDIATE")
        try:
            seqs = []
            for ev in new_events:
                s = self._insert(ev)
                if s is not None:
                    seqs.append(s)
                    self._project(ev, s)
            if seqs:
                for c in cur:
                    self.db.execute("INSERT OR IGNORE INTO event_supersessions VALUES (?, ?, ?, ?, ?)",
                                    (c["event_id"], seqs[0], reason, version, _utc()))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return {"replaced": len(cur) if seqs else 0, "added": len(seqs)}

    def runs(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM runs ORDER BY started_utc")]

    # ---------------------------------------------------------------------------------------- integrity
    def drift(self, registry: dict) -> list[str]:
        """Differences between the task projection and the authoritative registry (tasks.json, Phase A)."""
        proj = self.tasks()
        out = []
        for tid, t in registry.items():
            p = proj.get(tid)
            if p is None:
                out.append(f"{tid}: missing in projection")
            elif p["state"] != t.get("state"):
                out.append(f"{tid}: projection {p['state']} != registry {t.get('state')}")
        out += [f"{tid}: in projection, not in registry" for tid in proj if tid not in registry]
        return out

    def check(self) -> dict:
        ic = [r[0] for r in self.db.execute("PRAGMA integrity_check")]
        fk = [tuple(r) for r in self.db.execute("PRAGMA foreign_key_check")]
        counts = {t: self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("events", "event_content", "tasks", "runs", "ingest_cursors", "owner_messages", "commands")}
        return {"ok": ic == ["ok"] and not fk, "integrity": ic, "foreign_keys": fk, "schema": self.version(),
                "head_seq": self.head(), "counts": counts}

    def backup(self, dest: Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dest))
        try:
            self.db.backup(target)
        finally:
            target.close()
        return dest

    def close(self) -> None:
        self.db.close()


def wait_for_head(store: Store, seq: int, timeout: float) -> int:
    """Block (polling) until the store's head exceeds ``seq`` or the timeout passes; returns the head."""
    end = time.time() + timeout
    while True:
        h = store.head()
        if h > seq or time.time() >= end:
            return h
        time.sleep(0.2)
