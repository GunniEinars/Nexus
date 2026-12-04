# DCC-01 — Event contract v1, durable state and authority (design record)

Status: **contract frozen 2026-12-04** (`src/command_center/contracts.py`, `SCHEMA_VERSION = 1`). Changes after
freezing are additive (new kinds, new optional payload keys) or a new schema version with a migration. DECISIONS D20.

## 1. Problem

The harness keeps state in files: `tasks.json` (scheduler state, one writer under `state.lock`), `events/*.json`
(wake-up queue with ack flags), `runs/*.json` (run records), raw provider logs. The product needs a replayable,
ordered, durable history that a UI can subscribe to, provider activity normalized across Kilo and Claude, and
one clear owner for every state transition — without breaking the orchestration that works today (R1, R2).

## 2. Decisions

1. **SQLite, one database per project** at `<state>/dcc.sqlite3`, WAL mode, `foreign_keys=ON`,
   `busy_timeout=10000`, every write in `BEGIN IMMEDIATE`. Per project (not global) keeps project isolation
   physical (plan §3 J6). Standard-library `sqlite3`; no server, no ORM.
2. **Append-only event log is the history of record.** `events.seq` (INTEGER PRIMARY KEY AUTOINCREMENT) is the
   monotonic per-project cursor used for replay and subscriptions; `event_id` (UUID) identifies an event
   globally; `idempotency_key` (UNIQUE, nullable) makes re-delivery harmless (`INSERT ... ON CONFLICT DO NOTHING`).
3. **Content is separated from metadata.** `events.payload` holds content-free metadata only (≤ 8 KiB);
   model/tool text goes to `event_content` with `visibility = transcript`. Agent sessions must not read
   `event_content` (same protection as raw logs); the owner's UI may.
4. **Normalizers are pure functions** `normalize(obj: dict, line_no: int, ctx: RunContext) -> list[dict]`
   (one module per provider). They never touch files, processes or the store. The **ingester** owns I/O:
   byte-offset cursors per log, complete lines only (a trailing partial line waits for the next pass),
   `provider.malformed` for non-JSON lines (offset/length only), and appends in one transaction per pass.
   Unknown provider types become `provider.unknown` with the type name and key names only.
5. **Phase A authority (now):** `tasks.json` stays authoritative for *scheduler state*; SQLite is authoritative
   for *history*. Every `save_tasks()` diffs the new registry against the on-disk pre-image (both under
   `state.lock`) and appends `task.created` / `task.transition` events in the same critical section, so no
   mutation path (tick, `orch set`, `add`, `new`) can change state without an event. SQLite's `tasks` table is a
   **projection** rebuilt from events; drift between projection and `tasks.json` is reported as
   `integrity.drift`, never silently repaired.
   **Phase B (DCC-02′):** the scheduler reads and writes SQLite in one transaction per transition (lease epoch
   as fencing token) and `tasks.json` becomes a read-only export. Phase B starts only after Phase A has run
   real missions without drift.
6. **Legacy `events/*.json` files remain the wake-up/acknowledgement queue** for `wait-event`, `ack` and the
   headless architect trigger; each is mirrored once into SQLite as `legacy.<kind>` (idempotency key = the file
   id). They are a delivery mechanism, not a second history.
7. **Writers:** the supervisor process, short-lived CLI processes holding `state.lock`, and detached runners
   (run end). All serialize through SQLite's write lock; none hold a transaction across provider I/O.
8. **Migrations** are numbered, transactional, recorded in `schema_migrations`; before applying any migration
   to a non-empty database the store takes an online backup (`sqlite3.Connection.backup`) to
   `<state>/backups/dcc-<version>-<time>.sqlite3`. A database newer than the code refuses to open.
9. **Integrity:** `PRAGMA integrity_check` and `PRAGMA foreign_key_check` on demand (`dcc store check`) and
   at supervisor start; projection-vs-registry drift on every tick.

## 3. Authority matrix

| State | Authoritative owner (Phase A) | Others hold |
|---|---|---|
| Task state, attempts, branch/worktree | `tasks.json` via `orch.py` under `state.lock` | SQLite projection (derived) |
| Task history, transitions, reviews, merges | SQLite `events` | `history` strings in `tasks.json` (legacy, informational) |
| Provider activity (messages, tools, usage) | raw provider log (bytes) | SQLite normalized events (derived, idempotent) |
| Run identity, exit, duration | run record `runs/<task>-<n>.json` (runner) | `run.started`/`run.ended` events |
| Provider session id | run record / architect stream | `provider.session_id` on events; `tasks.json.session_id` |
| Wake-up queue and acks | `events/*.json` | `legacy.*` mirror |
| Architect authority | `architect.lease` | `lease.changed` events |
| Project identity, runtime pin | `~/.dcc/projects/<id>/project.json` | `meta` table of the project database |
| Owner instructions/approvals | SQLite `owner_messages` (Phase A: CLI writer) | `owner.instruction` events |

## 4. Envelope v1

| Field | Meaning |
|---|---|
| `schema_version` | 1 |
| `event_id` | UUID4 |
| `seq` | assigned by the store on insert (not by producers) |
| `kind` | registered kind (`contracts.KINDS`) or `legacy.<name>` |
| `observed_at_utc` | when the producer observed it (provider timestamp if given); store adds `recorded_at_utc` |
| `project_id`, `mission_id`, `task_id`, `attempt`, `run_id` | identities; `run_id` = `<task>-<attempt>` for workers, `arch-<time>` for principal activations |
| `source` | `supervisor`, `kilo`, `claude`, `owner`, `principal`, `cli`, `dcc`, `stub` |
| `actor` | `{role, id}`; role ∈ supervisor, principal, worker, owner, reviewer, system |
| `provider` | `{name, model, session_id}` — model exactly as observed (e.g. `deepseek/deepseek-flash`, `claude-opus-5-5`); never inferred |
| `correlation_id`, `causation_id` | command/operation identity and the event that caused this one |
| `idempotency_key` | stable key for re-delivery |
| `provenance` | `provider_reported`, `supervisor_measured`, `principal_verified`, `owner_stated` |
| `visibility` | `project_local` or `transcript` (has content) |
| `payload` | kind-specific metadata, content-free |
| `content` | optional text (stored in `event_content`) |
| `raw_ref` | `{log, line}` pointer into the raw log; never the raw bytes |

Kind families and required payload keys: see `contracts.KINDS`. Notable optional keys:
`usage.observed` — `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_read_tokens`,
`cache_write_tokens`, `cost`, `currency`, `cost_basis` (`provider_reported` for Kilo per-step cost,
`estimated_subscription` for Claude `total_cost_usd` under a subscription, `unknown` otherwise);
`tool.completed` — `status` (`completed`, `error`, ...), `duration_ms`; `test.result` — `passed`, `failed`,
`skipped`, `errors`, `commit`, `receipt` (counts only when actually parsed); `cancel.state` — `state` ∈
requested / acknowledged / terminated_confirmed / unresolved, `mechanism`.

## 5. Provider mapping (normalizer contract; fixtures in `tests/fixtures/providers/`)

**Kilo 7.8.40 `run --format json`** — one object per line with `type`, `sessionID`, `timestamp` (ms epoch),
`part`:

| Kilo | DCC |
|---|---|
| first line with a `sessionID` | `session.started` (set `ctx.session_id`) |
| `step_start` | nothing (no event) |
| `tool_use` (part `tool`, `callID`, `state.status`, `state.time`) | `tool.completed` (`status`, `duration_ms` from `state.time.end-start` when present); `content` = `state.title` only (not input/output) |
| `text` | `message.final` (`role: assistant`, `chars`), `content` = text |
| `reasoning` (if present) | `reasoning.observed` (`chars`), no content |
| `step_finish` | `step.completed` (`reason`) + `usage.observed` (`cost_basis: provider_reported`, tokens, `cost`; currency not stated by Kilo → omitted) |
| `error` | `error.provider` (`category` from the error name if present, else `unknown`) |
| other `type` | `provider.unknown` |

**Claude Code 2.1.336 `-p --output-format stream-json --verbose`**:

| Claude | DCC |
|---|---|
| `system`/`init` | `session.started` (`model` from the event → `provider.model`; `permission_mode`, `api_key_source`, `mcp_server_count`, `tool_count`) |
| `assistant` content `text` | `message.final`, content = text |
| `assistant` content `tool_use` | `tool.started` (`tool`, `call_id`); input not copied |
| `assistant` content `thinking` | `reasoning.observed` (`chars` of visible thinking text; often 0) — never invent reasoning |
| `user` content `tool_result` | `tool.completed` (`call_id`, `status` = `error` if `is_error` else `completed`) |
| `result` | `session.ended` (`reason` = `subtype`, `num_turns`, `is_error`) + `usage.observed` (`cost_basis: estimated_subscription` when `apiKeySource` was `none`, else `provider_reported`; tokens from `usage`) + `error.provider` if `is_error` |
| `rate_limit_event`, other `system` subtypes | `resource.observed` (`resource: rate_limit`) / ignored-with-count |
| other `type` | `provider.unknown` |

## 6. Schema v1 (tables)

`meta(key PK, value)` · `schema_migrations(version PK, applied_at_utc)` ·
`events(seq PK AUTOINCREMENT, event_id UNIQUE, idempotency_key UNIQUE NULL, schema_version, kind,
observed_at_utc, recorded_at_utc, project_id, mission_id, task_id, attempt, run_id, source, actor_role, actor_id,
provider, model, session_id, correlation_id, causation_id, provenance, visibility, payload_json, raw_ref_json)`
with indexes on `(task_id, seq)`, `(run_id, seq)`, `(kind, seq)` ·
`event_content(event_id PK → events.event_id, text)` ·
`tasks(task_id PK, state, attempts, branch, worktree, depends_json, last_seq)` (projection) ·
`runs(run_id PK, task_id, attempt, provider, model, session_id, started_utc, ended_utc, exit_code, last_seq)`
(projection) · `ingest_cursors(log PK, run_id, byte_offset, line_no, updated_utc)` ·
`owner_messages(message_id PK, created_utc, text, state, delivered_seq)`.

## 7. Risks and how they are handled

| Risk | Handling |
|---|---|
| Duplicate delivery (re-ingest, crash between append and cursor update) | idempotency keys `<run_id>:<line>:<sub>`; cursor and events in the same transaction |
| Partial last line while the provider is writing | only lines terminated by `\n` are consumed |
| Malformed/unknown provider output | `provider.malformed` / `provider.unknown`, run continues, never success |
| Prompt injection through provider text | text only in `event_content`; no consumer executes event content; UI escapes |
| Two state sources disagreeing | Phase A: single authority per row of §3; drift event; Phase B removes the duplicate |
| Database corruption / failed migration | WAL, integrity checks, pre-migration backups, refuse newer schema |
| Store unavailable | the supervisor records `supervisor_error` and keeps scheduling from `tasks.json` (Phase A); ingest resumes from cursors |
