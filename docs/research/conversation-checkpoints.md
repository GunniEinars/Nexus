# Conversation checkpoints — harness facts and NEXUS design (R2WB)

Research and design note for mission R2 / WS5, task R2WB. **Docs only; no runtime code was changed by this
task.** Accessed **2026-12-06**.

Evidence labels used below:

- **verified here** — produced by a command in this research session. Only `--help` and `--version` of the
  installed CLIs were run; no provider session, login, server, agent or billed call was started.
- **documented** — official provider documentation or protocol specification, with the URL and access date.
- **local record** — a versioned project record from an earlier, owner-authorized session. It was read here but
  not re-run.
- **inferred** — a conclusion drawn from source reading or from combining the above. It is not a provider
  guarantee.
- **unverified** — not established by help, source or documentation reachable here.

The audit record and the owner's mandate are in `docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md`
(WS5 conversation checkpoints: NOT-STARTED) [8] and in the REC owner mandate (conversation checkpoints and
session recovery) [9].

---

## 1. Executive summary

1. **Both qualified harnesses persist sessions, resume the whole session, and fork the whole session.**
   - Claude Code 2.1.336: `--resume`, `--continue`, `--fork-session`, `--session-id`, and JSONL transcripts
     under `~/.claude/projects/<project>/<session-id>.jsonl` [20][22][33].
   - Kilo 7.8.40: `kilo run --session`, `--continue`, `--fork`, a local SQLite session store, `kilo export` /
     `kilo import`, and `session/load` over ACP [4][7][11][29][30][32][33].
2. **Neither installed headless CLI exposes "resume at turn N" or "fork at turn N".** Claude's `/rewind`
   (code and conversation) and `/branch` are interactive surfaces; Kilo's `/fork` "from message" and
   `/timeline` are interactive too. The ACP `session/fork` method is **UNSTABLE** upstream, is not part of the
   stable v1 method set used by NEXUS's ACP client, and is not implemented in `src/command_center/acp.py`
   [6][21][25][27][28][29].
3. **A NEXUS checkpoint therefore has two layers:**
   - **Anchor (default):** supervisor-owned metadata binding a provider session to a git commit, a NEXUS event
     high-water mark, and a transcript locator/fingerprint. Restore/fork are exact only when the session has
     not moved and the worktree still matches the recorded commit.
   - **Snapshot (owner opt-in):** a byte-for-byte copy of the provider transcript or session export, never
     parsed, stored under the project state directory. This is the only designed route to an exact *earlier
     conversation point*, using Claude's documented `--resume <transcript-path>` and, pending qualification,
     Kilo's `export`/`import` pair. It carries a privacy and retention cost and is off by default.
4. **Proposed NEXUS surface:** store schema v5 with `checkpoints`, `checkpoint_criteria` and
   `checkpoint_operations`; owner-only commands `checkpoint_create`, `checkpoint_restore`, `checkpoint_fork`;
   `checkpoint.*` contract events. `store.py` is protected, so only the schema proposal is given here [1][12].
5. **Hard limitations:** principal fork is not safe while the principal shares the integration checkout;
   Kilo may keep a forked session's original directory even when `--dir` names a new worktree (source-level
   inference; must be qualified); Claude's transcript format is explicitly internal and may change; and the
   provider transcript retention (Claude defaults to 30 days) is outside NEXUS's control.

---

## 2. Harness facts

### 2.1 Versions and commands observed in this session

| Runtime | Version | How established |
|---|---|---|
| Claude Code CLI | `2.1.336 (Claude Code)` | `claude --version` [33] |
| Kilo CLI | `7.8.40` | `kilo --version` [33] |
| Python (for this repository) | Microsoft Store Python 3.12.10 | local record [4] |
| Git | 2.52.0 | local record [4] |

Commands run (all exit 0 unless noted):

| Command | Purpose |
|---|---|
| `C:/Users/goe/.local/bin/claude.exe --version` | Pin the Claude version. **This is one invocation beyond the task's listed help commands.** |
| `C:/Users/goe/.local/bin/claude.exe --help` | Verify resume/fork/session flags |
| `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe --version` | Pin the Kilo version. Same extra-invocation note. |
| `.../kilo.exe --help` | Verify top-level session/fork/ACP commands |
| `.../kilo.exe run --help` | Verify `--session`, `--continue`, `--fork`, `--dir` |
| `.../kilo.exe session --help` | Verify the session subcommands |

No provider prompt, server, ACP session, login, install or provider network API call was made. The web sources
in §8 were read with the session's documentation reader.

### 2.2 Claude Code 2.1.336

#### 2.2.1 Session identity

- A Claude Code conversation has a **session ID**, represented as a UUID. The installed CLI accepts
  `--session-id <uuid>` ("must be a valid UUID") to choose one for a new conversation [22][33].
- In headless `-p` mode, the stream-json `system/init` and terminal `result` events carry `session_id`; the
  local normalizer and the principal runner both read it [4][15][17][23]. The local project record verified
  `session_id` in the init and result events [4], and the adapter record pins the qualified CLI version at
  2.1.336 [10].
- `-n/--name` sets a display name; names can be used as `--resume` handles [20][22].
- Sessions are tied to a project directory. The session picker shows the current worktree by default;
  sessions from other worktrees can be widened with `Ctrl+W`, and all projects with `Ctrl+A` [20].

#### 2.2.2 Transcript files and positions

- Transcripts are JSONL at `~/.claude/projects/<project>/<session-id>.jsonl`, where `<project>` is the working
  directory path with every non-alphanumeric character replaced by `-`. If the converted name exceeds 200
  characters, Claude Code truncates it to 200 and appends a hash of the full path [20][24].
- `CLAUDE_CONFIG_DIR` moves the config/transcript store; `CLAUDE_CODE_PROJECT_DIR_NAME` can name the project
  directory (requires `CLAUDE_CONFIG_DIR` and a 1–64 character name) [20].
- Each line is a JSON object: a message, tool use/result, a record of a request, or metadata. **The entry
  format is internal to Claude Code and changes between versions; scripts that parse these files directly can
  break on any release.** The documented script interfaces are `/export`, `claude -p --output-format json` or
  `stream-json`, the `transcript_path` field given to hooks/status line, and the Agent SDK [20][24].
- There is **no documented stable turn/offset cursor** in the transcript. The rewind menu lists prompts, but
  that is an interactive UI, not a resume handle [21].
- The terminal `result` event does carry `num_turns` (the local normalizer records it), so NEXUS can store a
  descriptive turn count for the point it observed [15][17]. It is not a provider resume cursor.
- Retention: transcripts age out under the retention sweep; the documented default is **30 days**, adjustable
  with `cleanupPeriodDays` [20][21]. `--no-session-persistence` suppresses transcript writes for one `-p` run
  [22][33].

#### 2.2.3 Resume

| Surface | Behaviour |
|---|---|
| `claude --resume <session-id>` | Resumes that session; the ID search checks the current project directory and its git worktrees, then every other project on the machine. The cross-project search resolves only when exactly one other project holds a transcript with messages for that ID [20]. |
| `claude --resume <name>` | Resumes a named session; an exact match resumes directly, an ambiguous name opens the picker [20]. |
| `claude --resume <transcript-path>` | Resumes the session stored in the `.jsonl` transcript at that absolute path [20]. This is the documented handle that makes an owner-approved transcript snapshot useful. |
| `claude --continue` / `-c` | Reopens the most recent session in the current directory; it deliberately leaves out sessions created with `claude -p` or the Agent SDK. `claude -p --continue` includes them [20][22]. |
| `claude -p --resume <id>` | NEXUS's headless path. Non-interactive resume starts in the permission mode a new `-p` run would use, except the documented plan-mode cases; the model is restored, apart from documented exceptions [20]. |

Local record: exact continuation with `--resume <id>` was verified on 2.1.336; the model recalled earlier
content without re-reading, and the same session id was retained [4]. D41/D48 also rely on `--resume` for the
principal session, and the architecture records how `architect_session` is stored and reused [2][3]. The
provider launch shapes and the D1 cancellation constraints are recorded in the cancellation note [5].

#### 2.2.4 Fork and branch

- `--fork-session` (help text): "When resuming, create a new session ID instead of reusing the original (use
  with `--resume` or `--continue`)" [22][33]. A separate-process `--fork-session` starts from the transcript as
  it exists at that moment; it does **not** accept a turn number.
- `/branch` (interactive) copies the conversation up to the point it is run and switches the process to the
  new transcript; the original is unchanged [20].
- The official docs distinguish the two: `/branch` in the same process carries "allow for this session"
  grants; a separate `--fork-session` process starts without them and re-approves [20].
- Resuming the same session in two terminals or two `claude -p` runs at once writes one transcript, and
  messages from one can be missing later. The documented remedy is `--fork-session` for the branch [20].

#### 2.2.5 Claude Code's own checkpoints

Claude Code already has a product feature called checkpoints, but it is not a headless API [21]:

- Every prompt that starts a turn creates a checkpoint.
- Claude Code keeps file snapshots for the 100 most recent checkpoints in a session; snapshots are deleted by
  the retention sweep (default about 30 days).
- `/rewind` (or `Esc Esc`) offers "Restore code and conversation", "Restore conversation", "Restore code",
  "Summarize from here" and "Summarize up to here".
- Limitations: Bash-only file changes are not tracked; most subagent edits are not restored; external changes
  can be lost; messages sent mid-turn are not checkpointed; symlinked/hard-linked paths are skipped; it is not
  a replacement for version control.
- The documented surface is the interactive rewind menu. No `--rewind` flag or stream-json control is listed
  in the CLI reference, and headless documentation says terminal-only built-in commands are not available in
  `-p` [21][22][23]. **NEXUS cannot rely on `/rewind` from its headless launch; this is documented + inferred,
  not a tested absence.**

What this means: Claude can restore its own conversation and its own file snapshots interactively, but NEXUS's
`-p` process cannot invoke that mechanism. NEXUS must build its own supervisor-owned record and use git for
worktree state.

### 2.3 Kilo 7.8.40

#### 2.3.1 Session identity and storage

- Kilo session IDs are `ses_…` strings. The local record verified them with `kilo export <session>` [4].
- `kilo run --format json` emits one JSON object per line; every event carries a top-level `sessionID`. The
  first such line is what NEXUS currently scrapes into the run record [4][15][18].
- Kilo's `projectID` is the repository's **root commit hash**, so every worktree of one repository shares one
  Kilo project [4]. A session ID alone therefore does not identify a worktree.
- Local sessions are stored in **SQLite**, not JSONL. The docs tell users to use `kilo db` or `sqlite3`, and
  `kilo db path` prints the selected database. The Windows default is under
  `%USERPROFILE%\.local\share\` (the exact file name is environment-dependent; use `kilo db path`, do not
  hard-code it). JSON is used by `kilo export` / `kilo import` [30]. Local sessions are distinct from
  account-backed cloud sessions; a shared session can be forked into an account copy with its own ID [31].
- The documented schema includes `session` (id, title, directory, time_updated), `message` (id, session_id,
  time_created) and `part` (id, message_id, JSON data) tables. Text content is in `part.data`; NEXUS does not
  need to read it for a checkpoint [30].
- Retention: the docs describe `kilo session delete <sessionID>` and database inspection, but no automatic
  age-based transcript retention comparable to Claude's `cleanupPeriodDays` was found in the reachable docs.
  Treat Kilo retention as **indeterminate**; never assume the DB still exists [29][30].

#### 2.3.2 Resume and fork

| Surface | Behaviour |
|---|---|
| `kilo run -s/--session <id>` | Continues the named session [29][33]; verified on 7.8.40 with the same session id and recalled prior work [4]. |
| `kilo run -c/--continue` | Continues the last session [29][33]. |
| `kilo run --fork` | "Fork the session before continuing (requires `--continue` or `--session`)" [29][33]. The v7.8.40 source calls `sdk.session.fork({sessionID})` and uses the returned new session ID; it is a whole-session fork [32]. |
| `kilo session list` | Lists sessions; `--search` filters titles, `--format json` prints IDs [29][30]. |
| `kilo session delete <id>` | Deletes a session; destructive, never a checkpoint/restore [29]. |
| `kilo export <id>` / `kilo import <file or URL>` | Export session data as JSON / import it. `--sanitize` redacts sensitive transcript and file data (and is therefore not suitable for preserving the conversation) [29][30]. |
| Interactive `/fork` | The TUI docs list `/fork` as "Fork from message"; `/timeline` jumps to a message. These are interactive and have no documented `kilo run` equivalent [29]. |

**No installed headless flag accepts a message/part/turn selector.** `--fork` forks the whole session; it does
not fork at a cursor [29][32].

#### 2.3.3 ACP

- `kilo acp` exists ("start ACP (Agent Client Protocol) server") [6][29][33].
- The local owner-authorized probe (2026-12-05) observed Kilo 7.8.40 declaring `loadSession` and session
  close/fork/list/resume capabilities, and pass 3 verified `session/load` in a new process replaying history
  (7 updates) with model/effort retained [7]. The versioned adapter record states `session/load` retains
  model, effort and history [11].
- Upstream ACP **stable v1** session setup defines `session/new`, `session/load`, `session/resume` and
  `session/close` (the latter two behind capabilities). `session/fork` is marked **UNSTABLE** in the draft/v1
  schema and is the subject of an RFD; cursor-based fork is also unstable. Clients must check advertised
  capabilities and must not call unadvertised methods [25][26][27][28].
- NEXUS's current ACP client implements `initialize`, `session/new`, `session/prompt` and `session/cancel`; it
  does **not** implement `session/load`, `session/resume` or `session/fork` [6]. The ACP qualification used a
  probe script, not the production client [7].
- Therefore: Kilo may have ACP fork support, but NEXUS does not use it and it is not stable in the protocol.
  ACP fork is a follow-up qualification, not a v1 dependency.

#### 2.3.4 Directory binding (critical for fork)

The v7.8.40 `kilo run` source resolves the working directory as `sess.directory ?? directory` and, for a
forked session, takes `forked.data?.directory ?? current.data.directory` [32]. In other words, a resumed or
forked session's stored directory can win over a new `--dir`. **Inferred:** forking a Kilo session into a new
worktree by passing `--dir` may still execute in the original worktree. This is not verified here and must be
tested before NEXUS offers cross-worktree Kilo forks. Until then, a Kilo checkpoint fork into a new worktree is
**not qualified**.

### 2.4 Cross-harness capability matrix

| Capability | Claude Code 2.1.336 | Kilo 7.8.40 | Consequence for NEXUS |
|---|---|---|---|
| Session ID | UUID; `session_id` in init/result; `--session-id` | `ses_…`; `sessionID` in every run event | Store it, but never use it as the only worktree key. |
| Persistent store | JSONL under `~/.claude/projects/<project>/`; 30-day default retention | Local SQLite; `kilo db path`; no documented age sweep | Locator is a reference, not a guarantee. |
| Stable position/turn cursor | None documented; format internal; `num_turns` is descriptive | SQLite message/part IDs; no headless resume cursor | Store a high-water mark and fingerprint, not a resumable offset. |
| Whole-session resume | `--resume <id, name or path>`; `-p --resume` | `run --session <id>`; `--continue` | Available. |
| Whole-session fork | `--resume/--continue --fork-session` | `run --session/--continue --fork` | Available in the CLI; NEXUS does not yet implement it. |
| Resume/fork at an earlier turn | `/rewind` and `/branch` are interactive; no headless cursor | `/fork` from message and `/timeline` are interactive; no `run` cursor | Impossible without a transcript/session snapshot or provider-native API. |
| Exact earlier point via a copy | `--resume <absolute .jsonl path>` documented | `export` then `import` documented, exactness unverified | Optional snapshot layer, owner opt-in. |
| Cross-worktree resume/fork | Documented as resumable from any directory; exact cwd/behaviour unverified | Source suggests the session's stored directory wins | Qualify before offering; do not assume. |
| Native rewind of code | `/rewind` restores file snapshots; git recommended for permanent history | Not documented as a headless feature | Use git commits as the worktree anchor. |
| Provider-side checkpoint retention | 100 recent checkpoints; snapshots ~30 days | Not documented | NEXUS metadata must survive provider copies. |

---

## 3. Design

### 3.1 Definitions and exactness levels

- **Anchor checkpoint (default).** A supervisor-owned record of `(session_id, transcript locator + fingerprint,
  NEXUS event high-water mark, git commit/tree, clean/dirty state, goal/criteria snapshot)`. It is always
  created. It is **exact** only if, at restore/fork time, no further provider activity is observed for that
  session and the worktree still matches the recorded commit.
- **Snapshot checkpoint (opt-in).** An anchor plus a byte-for-byte copy of the provider transcript (Claude
  `.jsonl`) or session export (Kilo JSON), stored under the project state directory and never parsed by NEXUS.
  It makes the captured point independently resumable if the provider accepts the copy.
- **Provider-native rewind (not available).** `/rewind`, `/branch`, `/fork from message` and ACP cursor fork
  are interactive or unstable and are not used by the headless path in v1.
- **A checkpoint is not a git operation.** NEXUS never resets, rebases, checks out or rewrites an existing
  worktree to restore a checkpoint. A restore either verifies that the worktree already matches, or refuses.
  A fork creates a new branch/worktree; it never moves the original.

### 3.2 Checkpoint record

The record is stored by the supervisor; no agent writes it. It is immutable except for verification/state
columns. Proposed logical fields:

| Field | Type | Meaning and validation |
|---|---|---|
| `checkpoint_id` | text | `CKPT-YYYYMMDDTHHMMSSZ-<6 hex>`; generated by the supervisor; immutable. |
| `project_id` | text | The project whose state directory holds the record. |
| `scope` | `worker` \| `principal` | Which session class. |
| `task_id` | text \| null | Required for `worker`; null for `principal`. Must exist in the project registry. |
| `run_id` | text \| null | The run that produced/observed the session (`arch-…` for a principal activation). Must belong to the task/scope. |
| `attempt` | integer \| null | Attempt of that run, when applicable. |
| `harness` | `claude-code` \| `kilo` | Derived from the configured executable file name, never a path (D54) [2]. |
| `harness_version` | text | E.g. `2.1.336` / `7.8.40`; plus `version_source` (`adapter_manifest`, `probe`, `unknown`). |
| `surface` | `headless-cli` \| `acp` | v1 is `headless-cli`; ACP is reserved. |
| `session_id` | text | The provider session id; must equal the run's recorded id / `architect_session`. |
| `transcript` | JSON | Locator, position and fingerprint; see below. Never transcript text. |
| `snapshot` | JSON \| null | Optional copied snapshot: kind, state-relative path, SHA-256, bytes, format version. |
| `git` | JSON | Repository root, worktree, branch, detached flag, head, tree, dirty count, status digest, base ref/head. |
| `goal_id` | text \| null | D53 goal link [2]. |
| `goal_version` | integer \| null | The goal version observed at capture; detects later edits. |
| `criterion_states` | JSON | Criterion ids and states at capture; a historical snapshot, not current evidence. |
| `state` | `valid` \| `degraded` \| `superseded` \| `archived` | `degraded` = the available conversation source (live transcript for an anchor, snapshot for a snapshot checkpoint) is missing or unreadable; `superseded` = a later checkpoint at the same session/commit; `archived` = project archived. |
| `label` | text \| null | Human label, ≤ 200 characters. |
| `reason` | text | Required, 1–2000 characters. |
| `created_by` | text | D49 issuer: `desktop`, `cli`, `device:<id>`; **never** `principal` or `worker` [2]. |
| `created_utc` | text | UTC ISO-8601 with milliseconds and `Z`. |
| `last_event_seq` | integer | Highest NEXUS event `seq` for `(project, session_id)` at capture. |
| `last_verified_utc` | text \| null | Last successful restore/fork gate check. |
| `dedupe_key` | text | SHA-256 of canonical `{project, scope, session_id, head, transcript_fingerprint}`; unique. |
| `locator_redacted_utc` | text \| null | Set when the absolute transcript locator is redacted by retention. |

`transcript` shape (no content):

```json
{
  "kind": "claude-jsonl" | "kilo-sqlite" | "unknown",
  "locator": {
    "path_hint": "state-or-config-relative identifier; absolute only inside the state DB",
    "exists_at_capture": true,
    "size": 123456,
    "mtime_ns": 0,
    "fingerprint": "sha256 of canonical metadata, not of transcript content"
  },
  "position": {
    "last_event_seq": 1234,
    "turns": 7,
    "last_provider_event_id": "opaque; optional",
    "message_count": 42,
    "last_message_id": "opaque; optional",
    "observed_utc": "2026-12-06T10:00:00.000Z"
  }
}
```

Rules:

- **Claude:** the locator is derived from `CLAUDE_CONFIG_DIR` / `~/.claude`, the encoded project directory and
  the session id [20][24]. NEXUS may `stat` it; it does **not** parse it. `turns` comes from the last result's
  `num_turns` when observed [15][17]. The fingerprint is a metadata fingerprint (size, mtime, path), not a
  content hash, so it can detect growth/rewrite without exposing transcript text.
- **Kilo:** the locator is obtained from `kilo db path` and the session id [30]. When the supervisor can open
  the SQLite database read-only and query only `session.time_updated`, `MAX(message.time_created)` and
  `MAX(message.id)` for that session, it records those opaque values. It never selects `part.data`. If the DB
  is locked or the schema differs, the position is `unavailable` and the record is `degraded`.
- `last_event_seq` is the strongest NEXUS-observed position: it can be checked without reading the provider
  store, and it is the same cursor already used by the ingest path [12][18].
- The record does **not** store transcript text, tool input/output, prompts or credentials. Absolute locators
  live only in the state database, never in an event payload, a report, a git commit or a model prompt.

### 3.3 Where it lives — proposed store schema v5

Checkpoints live in the per-project SQLite store `<state>/dcc.sqlite3`, alongside the event log, commands,
tasks and goals [12][15]. `store.py` is protected for this task, so this is a proposal for the principal; no
schema code was changed here.

```sql
-- v5 (WS5): supervisor-owned conversation checkpoints. Metadata by default; no transcript content.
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
```

Add contract event kinds [14]:

```text
checkpoint.created     ("checkpoint_id", "scope", "head")
checkpoint.restored    ("checkpoint_id", "state")
checkpoint.forked      ("checkpoint_id", "new_task_id", "new_session_id")
checkpoint.invalidated ("checkpoint_id", "reason")
```

Event payloads carry IDs, states, hashes and booleans only. They never carry a transcript path, transcript
content, tool output or a prompt.

Migration and rollout:

- `SCHEMA_VERSION` becomes 5; `Store.migrate()` backs up a non-empty v4 database before applying the migration,
  as it does today [12]. Existing API/CLI readers use `migrate=False` and refuse until the supervisor has
  migrated the store; after promotion, each project's supervisor must start once before clients can use the new
  tables (the same rollout constraint as D53 G1) [2][12].
- A v5 database is refused by older code. Rollback is restoring the pre-migration backup and the previous
  runtime; checkpoint rows are not referenced by older code.
- No checkpoint is written to git and no transcript is copied into the repository.

### 3.4 Retention

- **Metadata:** retained for the life of the project by default. Checkpoint rows are evidence and audit; they
  are not silently deleted.
- **Transcript locators:** absolute paths are sensitive. A future `checkpoint_locator_redaction_days` (default
  `0` = never redact) may replace the path with a metadata fingerprint after N days while keeping the
  checkpoint row and its hashes. Redaction makes restore/fork impossible; the record stays for audit.
- **Provider transcripts:** Claude's default retention is about 30 days and is configurable by the owner
  (`cleanupPeriodDays`); Kilo's is indeterminate. A checkpoint whose transcript/snapshot is gone becomes
  `degraded`; restore/fork refuse with `transcript_unavailable` and the audit row remains [20][21][30].
- **Snapshots (opt-in):** off by default (`checkpoint_snapshots` false). When enabled, keep them under
  `<state>/checkpoints/<checkpoint_id>/`, never in git, with a per-checkpoint and total quota. They contain the
  full conversation, so the owner must approve the privacy and storage policy. A snapshot hash is recorded;
  a missing or hash-mismatched snapshot is `degraded`.
- **Events:** append-only, never deleted by checkpoint retention [12].
- **Goal references:** a checkpoint referenced by a goal/criterion or an owner review is never pruned; mark
  `archived` only with the project.

### 3.5 Owner-only commands

All three commands are owner-only. They are added to `commands.OWNER_ONLY` [13]. `orch command` already
refuses an `OWNER_ONLY` kind when `ADCC_ROLE=principal` or `ADCC_TASK_ID` is set [15]; that refusal is the
agent-facing gate. Remote tiers put all three in the **restricted** set, refused remotely until passkey
step-up exists [16]. The local desktop/API token can still be read by a Medium principal (N1/D72), so this is
cooperative, not a security boundary [2].

Common invariants:

- `command_id` is the client idempotency key. Same id + same payload is a duplicate (no second execution);
  same id + different payload or issuer is a conflict (D35/D49) [2][12].
- `confirm: true` is required for restore and fork; a consequential action is not a single click.
- `created_by` is the D49 issuer; a checkpoint row with `principal` or `worker` is refused.
- New settings (snapshot opt-in, retention/redaction) follow `adcc_settings.py`, with a default equal to the
  current behaviour and an entry in the example config [19].
- No command ever terminates, signals or attaches to a process (D1). If a run is active, the command refuses.
- Restore/fork do not rewrite history. Fork creates new refs; restore only re-points NEXUS state.
- All validation happens before the store write; a refused command is `rejected` with a stable reason code and
  no side effect.

#### 3.5.1 `checkpoint_create`

```json
{
  "scope": "worker" | "principal",
  "task": "TASK-ID",            // required for worker; refused for principal
  "run": "RUN-ID",              // optional; default latest ended run for the scope/session
  "label": "before refactor",   // optional, <= 200
  "reason": "owner anchor",     // optional, <= 2000
  "goal": "GOAL-ID",            // optional D53 link
  "criteria": ["CRIT-1"],       // optional; requires goal; membership validated
  "snapshot": false             // optional; only if checkpoint_snapshots is enabled
}
```

Validation and acquisition:

1. **Scope/task/run.** A worker checkpoint requires an existing task; the task must not be `RUNNING`, and its
   latest run must have ended. A principal checkpoint requires the configured `architect_session` and an ended
   `arch-…` run; no principal run may be active/leased [15].
2. **Session identity.** The run's `session_id` must exist and match the task record or `architect_session`.
   For Kilo, a session id alone is insufficient: record the worktree path because the Kilo project id is shared
   by all worktrees [4].
3. **Git.** The worktree must exist and be clean (`git status --porcelain` empty). Capture `git rev-parse HEAD`,
   `^{tree}`, the branch (or detached state), commit time and a digest of `git status --porcelain=v2 --branch`.
   Capture `base_head` from the main checkout when available. Read HEAD before and after the metadata capture;
   if it changed, refuse `worktree_changed` and create nothing.
4. **Transcript locator/fingerprint.** `stat` the provider store; for Kilo, optionally query only metadata
   (session time/last message id) read-only. If the transcript store is absent, refuse `transcript_unavailable`
   for a normal anchor; a snapshot request also fails.
5. **Dedupe.** Compute `dedupe_key`; an existing row with the same key returns that `checkpoint_id` with
   `duplicate: true`, even from a new command id. This prevents double-click duplicates. If the existing row is
   an anchor and the new request asks for a snapshot of the same point, the supervisor may attach the verified
   snapshot to that row in the same transaction (a controlled enrichment) and return `snapshot_attached: true`;
   it must not create a second anchor for the same point.
6. **Goal/criteria.** If `goal` is given, it must exist in the project; `criteria` must belong to it. Capture
   the current criterion states and `goal.version`; this is a snapshot, not a state change.
7. **Write.** Insert `checkpoints` + `checkpoint_criteria` + `checkpoint.created` event + `command.state` in
   one store transaction. No model/provider session call, no git write, no file copy unless `snapshot` is requested (then a
   byte copy with hash, before the row is committed; a failed copy aborts the command).

Result: `{checkpoint_id, scope, session_id, head, state, duplicate}`.

#### 3.5.2 `checkpoint_restore`

```json
{ "checkpoint": "CKPT-…", "prompt": "continue from here…", "confirm": true }
```

`prompt` is required for a worker restore (it is the owner's continuation instruction); for a principal
restore it is optional and is not sent by this command (the next owner message drives the session).

Validation, in order:

1. Checkpoint exists, belongs to the project, `state` is `valid`, and the caller is owner. A `degraded`
   checkpoint is refused until it can be re-verified; it is never silently treated as exact.
2. **Snapshot gate.** If `snapshot_json` exists, verify the file exists and its SHA-256 matches; a mismatch is
   `snapshot_corrupt`. A verified snapshot is an independent conversation point; the live session is left
   untouched.
3. **Conversation exactness.** If there is **no** snapshot, query the store for the highest event `seq` for this
   `session_id`. If it is greater than `last_event_seq`, the session has moved: reject `conversation_ahead`.
   For Claude, compare the transcript `size`/`mtime_ns`; for Kilo, compare `session.time_updated`/last message
   id when available. Any difference is `conversation_ahead`. This includes out-of-band interactive use that
   NEXUS did not launch. If there **is** a verified snapshot, the live session may have moved; record
   `live_session_ahead: true` and continue from the snapshot, not from the live session.
4. **Worktree exactness.** The checkout still exists, `HEAD == git.head`, the tree matches, the branch matches
   (or both are detached), the tree is clean, and the task is not `MERGED` (an integrated branch is evidence;
   do not reopen it). Any mismatch is `worktree_moved`; NEXUS does not reset it.
5. **No active run.** The task/principal has no run with no end, no live lease, and no active provider process
   recorded. A busy session is refused, never killed.
6. **Harness version.** The recorded `harness_version` must match the installed/qualified version; a mismatch
   is `harness_version_changed` and refuses, because transcript formats and flags are not stable across
   releases.
7. **Apply.**
   - **Snapshot (worker only):** copy the verified snapshot to a new supervisor-owned path and continue from
     it as a **new** provider session. For Claude, pass `--fork-session` with the snapshot path so the copy
     cannot create a second transcript under the original session id; for Kilo, `import` creates a new session
     (pending qualification). The original live session is untouched; the new session id is observed from the
     run. Principal snapshot restore is deferred because it would have to redirect `architect_session` to a
     copied transcript and that is unqualified.
   - **Principal anchor:** re-point `architect_session` to `checkpoint.session_id` only if it is not already the
     same (a mismatch is `session_mismatch`, not a silent overwrite); record `checkpoint.restored`; the next
     owner-triggered activation resumes the exact session. No model/provider session call.
   - **Worker anchor:** write the owner's prompt to a supervisor-owned file under `<state>/prompts/`, set the
     task's `continue_prompt_file`, `resume_session=true`, `session_id=checkpoint.session_id`,
     `resume_checkpoint=checkpoint_id`, and state `CONTINUE` (dispatchable). The normal worker dispatch then
     runs `kilo run --session <id>` (or Claude `--resume`) in the original worktree. The prompt is bounded like
     other owner text.
8. Record `checkpoint_operations` with `kind=restore`, `result`, and a detail of the checks; emit
   `checkpoint.restored`. Same `command_id` replay returns the existing operation; it does not dispatch again.

**What restore means per harness:**

| Scope/harness | Restore |
|---|---|
| Kilo worker | Resume the same session in the same worktree with the owner's continuation prompt. Exact only if the session and worktree have not moved. |
| Claude worker (future adapter) | Resume with `--resume <id>` in the same worktree. Same exactness gate; no Claude worker is configured today. |
| Claude principal | Verify the session is still the current end and the main checkout is exactly the checkpoint commit; the next activation resumes it. No conversation rewind. If main has moved, refuse. |
| Kilo principal | Not applicable: Kilo is not the configured principal harness. |
| Snapshot checkpoint | If the provider accepts the snapshot, continue from the snapshot as a new provider session (Claude `--resume <copy> --fork-session`; Kilo `import`), so the original live session and transcript are untouched. The snapshot is exact at capture even if the live session moved. Cross-worktree placement still needs qualification. |

#### 3.5.3 `checkpoint_fork`

```json
{
  "checkpoint": "CKPT-…",
  "task": "NEW-TASK-ID",
  "prompt": "try the alternative approach…",
  "branch": "r2wb-alt",
  "confirm": true
}
```

Semantics: create an **independent** continuation and leave the original session, branch and worktree
untouched.

Validation adds:

- New task id matches `TASK_RE`, does not exist, and its write scope does not collide with an active task
  (the normal registration checks). Branch is a valid ref name and does not exist.
- Checkpoint `state=valid`; a degraded checkpoint is refused until it can be re-verified.
- **Conversation source.** With a verified snapshot, fork from the snapshot even if the live session moved.
  Without a snapshot, the same exactness gate as restore applies (no later session activity and the source
  worktree at the checkpoint commit). Forking a moved live session would fork the current conversation while
  checking out the old commit, which would be misleading; reject `conversation_ahead` and ask the owner to
  create a new checkpoint at the current end.
- The new worktree is created with the existing supervisor worktree procedure at `git.head` (new branch, no
  checkout in the original). The new task carries `forked_from_checkpoint`, `session_id` and
  `resume_session=true`, `fork_session=true`.
- The provider command is `kilo run --session <id> --fork …` or `claude -p --resume <id> --fork-session …` in
  the new worktree (or the corresponding snapshot path/copy when the snapshot is the source). The new session
  id is observed from the run's stream and stored in `checkpoint_operations.new_session_id`.
- The original session, branch and worktree are unchanged. `checkpoint.forked` is emitted after the run is
  observed, not at request acceptance.

**Fork support and where it is impossible:**

| Harness/surface | Fork support | NEXUS v1 |
|---|---|---|
| Claude Code CLI | `--fork-session` with `--resume`/`--continue`; new session id; original unchanged [20][22] | Design ready; cross-worktree placement must be qualified. |
| Kilo CLI | `--fork` with `--session`/`--continue`; whole-session fork; no cursor [29][32] | Design ready; the session's stored directory may override `--dir` [32], so cross-worktree fork is **not qualified**. |
| Kilo ACP | Advertised by the local probe; `session/fork` UNSTABLE upstream; not in `acp.py` [6][7][25][27][28] | Not used; follow-up probe only. |
| Claude `/branch` | Interactive same-process branch; not a CLI flag [20] | Not used. |
| Kilo `/fork` from message | Interactive TUI only [29] | Not used. |
| Arbitrary turn/part fork | No headless surface in either CLI | Impossible without an owner-approved snapshot or a future provider API. |
| Principal fork | No isolated principal worktree | **Refused** in v1 (`principal_fork_unsupported`); a principal workspace is a prerequisite. |

The fork is the only safe "go back and try another approach" operation because it preserves the original. A
restore is a verification-and-continue operation, not a rewind.

### 3.6 Matching worktree state to the conversation point

- The checkpoint binds a conversation to **one commit** (`head`) and **one tree** (`^{tree}`), captured only
  when the worktree is clean. A dirty worktree is refused: uncommitted files cannot be reconstructed from a
  commit and would make the record misleading.
- The branch name, detached state and `git status --porcelain=v2 --branch` digest are recorded so a branch
  switch or a dirty file is detected even if `HEAD` has the same value.
- `base_head` of the main checkout is recorded for context. If the base moves later, the checkpoint itself is
  still valid for its worktree, but a D53 `task_merged`/artifact criterion may be stale; the UI must show
  `base_stale` rather than treating the checkpoint as completion evidence [2].
- Restore never runs `git reset`, `git checkout`, `git clean` or `git stash`. If the head moved, the owner must
  decide; NEXUS refuses rather than discarding work.
- Fork uses `git worktree add -b <branch> <new-path> <head>` through the existing supervisor worktree
  procedure; it never switches the original worktree.
- The Kilo project id is the root commit, so two worktrees of one repository share one Kilo project; the
  `git.worktree` and `session_id` are both stored [4]. Claude transcripts are keyed by the encoded working
  directory; a fork into a new worktree changes that key, which is why cross-worktree resume needs a
  qualification [20][24].

### 3.7 Goal and evidence linkage (D53)

- A checkpoint may carry `goal_id`, `goal_version` and a `checkpoint_criteria` set with the criterion states at
  capture [2]. It does not create, satisfy or reopen a criterion.
- `checkpoint.created` can appear on the goal timeline as an owner action; `checkpoint.restored`/`forked` record
  what happened to the anchor. These are **not** completion evidence: only the D53 evidence gate
  (`task_merged`, authorized `verify_command`, artifact hash, owner review) can satisfy a criterion [2].
- **Recommended:** a checkpoint alone is **not** a D53 continuation progress marker. A fork that creates and
  dispatches a new task produces a `task.transition`/run event, which is the progress marker. This avoids a
  loop where creating anchors keeps a stalled goal alive.
- An owner review (`goal_review`) can name a checkpoint in its note; that is evidence of what was reviewed, not
  a new criterion kind.
- Goal limits, effort and billing are unchanged by checkpoint commands; fork/restore may start provider work
  and are therefore consequential owner actions.

### 3.8 Read model and UI (proposal)

- `GET /v1/projects/{id}/checkpoints` and `.../checkpoints/{checkpoint_id}` return metadata only: id, scope,
  task/run, harness/version, session id (owner view), head/tree, state, goal link, created_by/time, snapshot
  presence (boolean), and `degraded_reason`. They never return transcript text or an absolute path.
- The desktop shows a timeline marker on the task/goal view and a "Create checkpoint" action; restore/fork are
  hidden or disabled for unsupported scopes with the reason. A fork asks for the new task id and prompt and
  shows the cost/consequence confirmation.
- The UI must show `conversation_ahead`/`worktree_moved`/`transcript_unavailable` explicitly; it must not
  silently fall back to a new session.

---

## 4. Risks

1. **No stable conversation cursor.** Both transcript stores are internal. An anchor is exact only while the
   session is at the observed end; a snapshot is the only exact past point, and its provider acceptance is not
   yet qualified.
2. **Session-store retention is outside NEXUS.** Claude deletes transcripts after about 30 days by default and
   Kilo has no documented age sweep; a checkpoint can become `degraded` with no warning. [20][21][30]
3. **Cross-worktree resume/fork is unqualified.** Claude's lookup across projects is documented but its cwd
   behaviour for a copied/forked session is not; Kilo's source suggests the stored `session.directory` wins
   over `--dir`. Offering a fork into a new worktree before testing could run work in the wrong checkout
   [20][32].
4. **Kilo project id collision.** All worktrees of a repo share one Kilo project; resuming by `ses_…` alone can
   attach to the wrong worktree's context [4].
5. **Concurrent resume corrupts context.** Claude documents that two writers to one session can lose messages;
   Kilo's docs do not define a concurrent-resume guarantee. NEXUS must refuse restore/fork while any
   run/lease is active and must not attach to a busy session. [20]
6. **Principal fork is unsafe.** The principal shares the integration checkout. A fork in the same directory
   would mix two conversations and one git state; a new principal worktree does not exist. v1 refuses it.
7. **Provider checkpoint ≠ git checkpoint.** Claude's `/rewind` restores file snapshots and conversation, not
   git history; its Bash/subagent/symlink limitations are documented. NEXUS must not claim it has provider
   rewind. [21]
8. **Snapshot privacy.** A transcript copy contains prompts, tool output and possibly secrets. It is off by
   default; if enabled, it needs an owner-approved storage/ACL/retention policy. The Medium principal can read
   state directories (N1/D72), so a snapshot is not a secret from the principal. [2]
9. **Owner-only is cooperative under N1.** The API token is readable by Medium processes, and D72 records that
   limitation. Checkpoints must not be treated as an authorization boundary; fork/restore spend money and
   start sessions. A future Low principal or T2 authority store is required for enforcement. [2]
10. **Race between checkpoint capture and provider activity.** A checkpoint taken mid-turn, or while the
    provider is writing the transcript/DB, can bind a commit to the wrong conversation. The design refuses
    active runs and double-reads HEAD; a provider write can still land after the check, hence the exactness
    gate at restore/fork.
11. **Dirty worktrees.** The design refuses them. Owners may expect a checkpoint of uncommitted work; that is a
    different feature (stash/diff snapshot) and should not be silently mixed in.
12. **Schema rollout.** A v5 store is refused by older API/CLI readers until the supervisor migrates; a
    promotion that skips a supervisor start leaves clients unable to use checkpoints. [2][12]
13. **CLI upgrade.** Session formats, flags and store schemas can change (Claude says the transcript format is
    internal; Kilo upgrades its DB schema). A checkpoint must record and check the harness version.
14. **Billing.** `checkpoint_create` makes no model/provider session call; restore/fork may start a real provider run.
    Owner confirmation and normal cost gates apply. No paid run is allowed in tests [1].
15. **ACP fork.** Kilo advertises fork in the local ACP probe, but `session/fork` is unstable upstream and not
    implemented in `acp.py`; adopting it now would depend on an unversioned extension. [6][7][25][27][28]
16. **Storage growth.** Anchors are small; snapshots are not. A quota and per-project cap are required before
    snapshots are enabled.

---

## 5. Open questions

1. Does `claude -p --resume <absolute-copied-transcript-path> --fork-session` accept a snapshot copied outside
   `~/.claude/projects`, avoid a duplicate session id, and run in the worktree that launched it? Official docs
   document the path form but do not cover a NEXUS-managed copy or cross-worktree placement [20].
2. Does `kilo export`/`kilo import` preserve enough history and a session identity to be a true point-in-time
   fork, and can the imported session run in a new worktree? The docs document export/import but not these
   guarantees [29][30].
3. Does `kilo run --session <id> --fork --dir <new-worktree>` execute in the new worktree, or does the stored
   `session.directory` win as the v7.8.40 source suggests [32]?
4. Does Claude's session lookup and cwd behaviour for `--resume` from a new worktree of the same repository
   match the docs' "resumes it in place" wording, and what happens when the original worktree still exists
   [20]?
5. Should NEXUS create an automatic anchor at every run end, and at what retention cost? The owner-only command
   is the v1 proposal; automatic anchors are a follow-up.
6. Should snapshots be enabled by default? Recommendation: no, because of privacy and storage; owner decision.
7. Should a checkpoint count as a D53 progress marker? Recommendation: no; only the task/run transition that
   follows a fork counts.
8. What is the right principal workspace model for a true principal fork (separate worktree/session, or a
   read-only principal)? Not in scope here.
9. Should checkpoint restore/fork be exposed remotely after passkey step-up (R5), and at which tier? The
   proposal is restricted/refused remotely in v1.
10. How long should absolute transcript locators be kept before redaction? Proposal: owner-configurable,
    default never; the state DB is protected.
11. Should NEXUS copy the provider transcript at all, or only record the provider's own path and rely on its
    retention? Snapshot is the only exact-past-point path, but it is the largest privacy cost.
12. Do Kilo's `session`/`message`/`part` tables remain stable enough for a read-only metadata query, or should
    NEXUS always use `kilo db path` plus its own event high-water mark? The docs call SQLite the store but do
    not promise schema stability [30].

---

## 6. Test and qualification plan

### 6.1 Unit and store tests (no provider, no network)

- **Schema v5 migration.** Open a v4 fixture with checkpoint-free data; migrate; assert the three tables,
  indexes, `SCHEMA_VERSION=5`, backup file exists, and every v4 row is intact. Open the v5 store with the old
  `migrate=False` reader and assert a clear refusal.
- **Checkpoint insert/read.** Insert an anchor with all fields; read it back; assert no transcript content is
  stored in `events`; assert `checkpoint.created` validates against `contracts.KINDS`.
- **Dedupe/idempotency.** Same `(session_id, head, fingerprint)` returns the existing id; different head
  creates a new row; same command id replays without a second event; same command id with a different payload
  is a conflict.
- **Validation.** Missing scope/task, invalid ids, `criteria` without `goal`, foreign criterion, oversize
  label/reason/prompt, bad branch, `confirm` false/absent: each is refused with a stable reason.
- **Agent refusal (D26 both paths).** `ADCC_ROLE=principal` and `ADCC_TASK_ID=…` submissions of all three
  kinds are refused; an unmanaged `cli`/`desktop` issuer succeeds. This is the legitimate path test D26
  requires, not only the bad path [2].
- **Remote tier.** A paired device gets 403 for all three; no command is inserted; the audit records the
  refusal.
- **Goal linkage.** A checkpoint links to a goal and criteria; criterion states are snapshotted; creating the
  checkpoint does not change any criterion state or satisfy a goal.

### 6.2 Checkpoint creation with fixtures

- **Clean tree.** A disposable git repo at a known commit; a stub session log/DB; create succeeds; head/tree,
  branch, status digest and `last_event_seq` are exact.
- **Dirty tree.** One untracked/modified file → `dirty_worktree`, no row.
- **HEAD moves during capture.** A hook/test double moves HEAD between the two reads → `worktree_changed`, no
  row.
- **Missing transcript.** Locator absent → `transcript_unavailable`, no row.
- **Active run.** A run record with no end / live lease → `run_active`, no row.
- **Kilo metadata.** A fixture SQLite DB with the documented `session`/`message`/`part` shape; the metadata
  query reads only ids/timestamps, never `part.data`; a locked DB degrades safely.
- **Claude metadata.** A fixture transcript file; NEXUS stats it and records size/mtime; it never reads the
  content.

### 6.3 Restore tests (D26 legitimate path first)

- **Exact restore succeeds.** Anchor immediately after an ended run, unchanged store/HEAD → `succeeded`, task
  is `CONTINUE` with the owner prompt and `resume_session`, operation row and event recorded.
- **Conversation ahead refuses.** Append an event/advance the fixture transcript or DB after an anchor →
  `conversation_ahead`, no state change.
- **Snapshot point survives live movement.** Advance the live fixture session after a snapshot checkpoint; the
  restore uses the verified snapshot copy (`live_session_ahead: true`), the original live session is untouched,
  and the new session id is recorded.
- **Worktree moved refuses.** Commit after the anchor → `worktree_moved`, no reset.
- **Dirty worktree refuses.** `git status` non-empty → `worktree_dirty`.
- **Merged task refuses.** `MERGED` state → `task_merged`.
- **Busy session refuses.** No-end run/lease → `run_active`; no process is touched.
- **Harness version changed refuses.** Change the recorded version → `harness_version_changed`.
- **Snapshot corrupt refuses.** Flip one byte → hash mismatch, `snapshot_corrupt`.
- **Principal restore.** Same session and main head → `succeeded`; different `architect_session` →
  `session_mismatch`; moved main → `worktree_moved`.
- **Idempotent replay.** Same command id returns the same operation and does not dispatch twice.

### 6.4 Fork tests

- **Exact fork creates new refs.** A new task id, new branch at the checkpoint commit, new worktree; the
  original branch/head and session are unchanged; no provider run in the unit test (stub launcher).
- **Unqualified harness/worktree refused.** Kilo cross-worktree fork is refused with
  `cross_worktree_fork_unqualified` until the probe passes; principal fork is refused with
  `principal_fork_unsupported`.
- **Moved session refused.** Same gate as restore; no new task is registered on refusal.
- **Interrupted fork retry.** Simulate an existing branch/worktree from a failed attempt; a retry with the same
  command id either adopts an exact matching artifact or refuses with `fork_artifact_conflict`; it never
  deletes or resets.
- **No process termination.** All tests assert no `terminate` path is called; any started stub exits by itself
  or through the owned-job mechanism on the test's own process [1][2].

### 6.5 Real-provider qualification (owner-approved, billed, disposable repository)

These probes are **not** part of this docs task and must not run in a normal test suite. They need an explicit
owner approval, a disposable synthetic repository, the direct authorized route, and the heavy/native rules.

1. **Claude principal anchor.** Create an anchor after a real `claude -p` activation; record transcript
   size/mtime, `session_id`, `num_turns`, HEAD. Send one more owner-turn; assert the anchor's restore now
   reports `conversation_ahead`. Run `claude -p --resume <id> --fork-session` with a synthetic prompt; assert a
   new session id, the original transcript unchanged, and no duplicate commit. Verify the process exits by
   itself.
2. **Claude snapshot.** Copy the transcript at the anchor to a protected path; run
   `claude -p --resume <copy> --fork-session --output-format json "summarize the last decision"` in a
   disposable worktree; verify it recalls the anchor point and not later turns, returns a **new** session id,
   and leaves the original copy and live transcript unchanged. This tests the documented path form, the
   duplicate-id avoidance and cross-worktree placement.
3. **Kilo worker resume/fork.** Run a real worker; anchor after the run; run `kilo run --session <id>` with a
   synthetic follow-up; assert the DB `session.time_updated`/last message changes and the original anchor's
   restore refuses. Run `kilo run --session <id> --fork` with a new prompt; assert a new `ses_…` id, the
   original session unchanged, and the process exits. Verify no duplicate commits.
4. **Kilo directory binding.** Fork/resume with `--dir <new-worktree>` and a synthetic file write; observe
   which worktree receives the change. This decides whether cross-worktree Kilo fork is possible or must be
   refused [32].
5. **Kilo export/import snapshot.** `kilo export <id>` at an anchor to a protected file; `kilo import` it into
   a disposable environment; verify history and whether a fork is possible. Use `--sanitize` only for a
   separate privacy check, never for the functional test.
6. **Kilo ACP fork (optional).** With the owner's approval, start `kilo acp`, `initialize`, confirm advertised
   capabilities, and call `session/fork` only if advertised. Assert a new session id, no history pollution, and
   a self-exiting process. This is a protocol-extension probe; do not add it to `acp.py` before it passes and
   the unstable method is accepted.
7. **Retention.** In a disposable Claude config, set a short `cleanupPeriodDays`; confirm the transcript ages
   out and the checkpoint becomes `degraded`, not `valid`. Do not delete real data [21].
8. **Rollback.** Restore the pre-v5 backup and the previous runtime; verify the supervisor starts and
   checkpoints are absent without errors. Re-run the store tests on the restored v4 fixture.

### 6.6 Acceptance criteria

- An owner can create an anchor with no model/provider session call, and the row binds session, transcript metadata, NEXUS
  event high-water mark, git head/tree, and goal/criteria snapshot.
- A restore/fork of an exact anchor succeeds; every moved/unsafe case is refused with a stable reason and no
  destructive git operation or process termination.
- The legitimate owner path passes and the agent/remote paths are refused (D26).
- A degraded/missing provider transcript is visible and never silently treated as exact.
- No test uses a real provider, network, login, install or `<state>/logs/` content [1].

---

## 7. Owner approvals required

1. Approve store schema v5 (`checkpoints`, `checkpoint_criteria`, `checkpoint_operations`) and the new
   `checkpoint.*` contract events, with the supervisor as the only writer [12].
2. Approve the three owner-only command kinds and their restricted remote tier; approve `confirm: true` for
   restore/fork [13][16].
3. Approve the **anchor-only** default (no transcript copies) and decide whether snapshots are ever enabled,
   with their privacy, ACL and retention policy.
4. Approve the real-provider qualification probes in §6.5 (billed; disposable repository; direct authorized
   route) before any restore/fork implementation is accepted.
5. Approve the principal policy: principal checkpoints are verification anchors, and principal fork is refused
   until a separate principal workspace exists.
6. Approve the exactness policy: no transcript truncation, no git reset/rebase/checkout, and refusal rather
   than silent recovery when the session or worktree moved.
7. Approve checkpoint retention/redaction defaults and whether a checkpoint may count as D53 progress (the
   recommendation is no) [2].
8. Approve the UI/API read model and the explanation shown to the owner when a provider transcript has expired
   or a fork is unsupported.

---

## 8. Sources

Local records and code (read-only for this task):

1. `AGENTS.md`, this worktree — permanent safety rules (D1, no paid sessions in tests, privacy, honesty).
2. `docs/DECISIONS.md` — D1 (no process termination), D26 (legitimate-path tests), D35 (durable command inbox,
   `command_id` idempotency), D41 (`--resume`/new principal session), D48 (Kilo ACP qualification rules),
   D49 (command issuer), D53 (goals and evidence gate), D71 (Pi deferred; Claude/Kilo qualified), D81 (Low
   execution). Accessed 2026-12-06.
3. `docs/ARCHITECTURE.md` — architect activation, `--resume <session>`, lease and session storage. Accessed
   2026-12-06.
4. `docs/operations/PROVIDER_CAPABILITIES.md` — 2026-12-04 probes: Claude 2.1.336; Kilo 7.8.40; `session_id`
   and `--resume`; Kilo `sessionID`, `ses_…`, `projectID` = root commit, `-s` resume; installed versions.
5. `docs/research/PROVIDER_CANCELLATION.md` — provider launch shapes, session/stream details, D1 constraints.
6. `docs/research/acp.md` — ACP v1 surface, Kilo 7.8.40 ACP entry point, NEXUS client's implemented methods.
7. `docs/operations/EVIDENCE.md` — 2026-12-05 Kilo ACP qualification: declared load/close/fork/list/resume,
   `session/cancel` 293/425 ms, `session/load` history replay.
8. `docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md` — WS5 conversation checkpoints marked NOT-STARTED.
9. `docs/product/mandates/2026-12-05-REC-owner-decisions-and-reconciliation.md` — owner requirement for
   conversation checkpoints, session recovery and persistent workspaces.
10. `config/adapters/claude-code.json` — Claude Code 2.1.336 capability record.
11. `config/adapters/kilo.json` — Kilo 7.8.40 ACP record: `session/load` retains model/effort/history.
12. `src/command_center/store.py` — schema v4, migrations, `commands`, `events`, `runs`, `ingest_cursors`,
    `goals`; append-only design.
13. `src/command_center/commands.py` — command contract, `OWNER_ONLY`, validation and executor.
14. `src/command_center/contracts.py` — event `KINDS`, envelope, actor roles, provenance.
15. `src/command_center/orch.py` — architect `--resume`, `stream_session_id`, `architect_session`, worker
    `-s` resume, run records, worktree/head capture.
16. `src/command_center/gateway.py` — remote command tiers (emergency/standard/restricted).
17. `src/command_center/normalize_claude.py` — `session_id`, `num_turns`, fields retained/omitted.
18. `src/command_center/normalize_kilo.py` — `sessionID`, event shape, byte/line ingest.
19. `src/command_center/adcc_settings.py` — runtime defaults and configuration location.

Official provider and protocol documentation (accessed 2026-12-06):

20. Claude Code, "Manage sessions": <https://code.claude.com/docs/en/sessions> — resume by ID/name/transcript
    path, transcript storage, 30-day retention, fork/branch, cross-worktree lookup, concurrent-writer warning.
21. Claude Code, "Checkpointing": <https://code.claude.com/docs/en/checkpointing> — automatic per-prompt
    checkpoints, 100 recent, 30-day snapshots, `/rewind` options and limitations.
22. Claude Code, "CLI reference": <https://code.claude.com/docs/en/cli-reference> — `--resume`,
    `--fork-session`, `--session-id`, `--continue`, `--no-session-persistence`, `--input-format`,
    `--output-format`.
23. Claude Code, "Run Claude Code programmatically": <https://code.claude.com/docs/en/headless> — `-p`,
    stream-json session metadata, resume, terminal-only command limits.
24. Claude Agent SDK, "Work with sessions": <https://code.claude.com/docs/en/agent-sdk/sessions> — transcript
    path encoding, cross-host/session-store notes.
25. Agent Client Protocol, "Session Setup" (v1): <https://agentclientprotocol.com/protocol/v1/session-setup> —
    `session/new`, `session/load` (history replay), `session/resume`, `session/close`.
26. Agent Client Protocol, "Schema" (v1): <https://agentclientprotocol.com/protocol/v1/schema> — stable v1
    method surface.
27. Agent Client Protocol, "Schema" (draft): <https://agentclientprotocol.com/protocol/draft/schema> —
    `session/fork` marked **UNSTABLE**, behind `session.fork` capability.
28. Agent Client Protocol, "Forking of existing sessions" RFD:
    <https://agentclientprotocol.com/rfds/session-fork> — fork/cursor proposal and its unstable status.
29. Kilo Code, "CLI Command Reference": <https://kilo.ai/docs/code-with-ai/platforms/cli-reference> —
    `--session`, `--continue`, `--fork`, `kilo session list|delete`, `kilo export|import`, `kilo db path`,
    interactive `/fork`/`/timeline`.
30. Kilo Code, "Session History and Search":
    <https://kilo.ai/docs/code-with-ai/agents/session-history> — local SQLite store, `kilo db path`, session /
    message / part tables, no JSONL.
31. Kilo Code, "Sessions & Sharing": <https://kilo.ai/docs/collaborate/sessions-sharing> — local sessions,
    account-backed sessions, fork of shared sessions.
32. Kilo source, tag `v7.8.40`, `packages/opencode/src/cli/cmd/run.ts`:
    <https://raw.githubusercontent.com/Kilo-Org/kilocode/v7.8.40/packages/opencode/src/cli/cmd/run.ts> —
    `--fork` validation, `sdk.session.fork({sessionID})`, `cwd = sess.directory ?? directory`, `sessionID` in
    JSON events. Tag/accessed 2026-12-06; no commit hash recorded.

Installed CLI observations:

33. This session, 2026-12-06: `claude.exe --version` (`2.1.336 (Claude Code)`), `claude.exe --help`,
    `kilo.exe --version` (`7.8.40`), `kilo.exe --help`, `kilo.exe run --help`, `kilo.exe session --help`. All
    exit 0. This is the only provider-CLI activity in the task; no prompt, session, login, server or billed
    call.

**33 sources cited.** Local records: 19; official documentation: 13; installed CLI observations: 1.

---

## Appendix A — Why this is not just the provider's own checkpoint

Claude's checkpoint/rewind is useful for a person in an interactive session, but it is not available to
NEXUS's headless `-p` principal and it is not cross-harness. NEXUS needs something that:

- binds the conversation to the **git commit/branch/worktree** the supervisor is actually scheduling;
- survives provider transcript retention as metadata;
- can be linked to NEXUS goals and owner decisions;
- can be created and inspected without a model call;
- refuses unsafe restores rather than silently changing code or processes.

That is the reason for a supervisor-owned record rather than a wrapper around `/rewind`.

## Appendix B — Worked example (conceptual)

A Kilo worker finishes task `R2WB-DEMO` on branch `r2wb-demo` at commit `abc123`. The owner creates an anchor:

```json
{
  "checkpoint_id": "CKPT-20261206T101500Z-1a2b3c",
  "scope": "worker",
  "task": "R2WB-DEMO",
  "run": "R2WB-DEMO-a1",
  "harness": "kilo",
  "harness_version": "7.8.40",
  "session_id": "ses_…",
  "git": {"worktree": "<state>/../wt-r2wb-demo", "branch": "r2wb-demo", "head": "abc123…",
          "tree": "def456…", "dirty_count": 0},
  "transcript": {"kind": "kilo-sqlite", "locator": {"path_hint": "kilo-db"},
                 "position": {"last_event_seq": 901, "last_message_id": "msg_…", "message_count": 24}},
  "goal_id": "R2-DEMO",
  "created_by": "desktop",
  "state": "valid"
}
```

The owner later asks to continue. The restore gate finds one new `ses_…` event (seq 902) and the Kilo session
timestamp moved; it refuses with `conversation_ahead` and does not touch the worktree. If the owner instead
created the anchor immediately and no activity followed, a restore would set the task to `CONTINUE` with the
owner's prompt and the next dispatch would run `kilo run --session ses_…` in the same worktree. A fork would
require the qualifying probe first, because the stored session directory may override the new worktree.

This example is illustrative only; no real session id, path or owner data is recorded here.
