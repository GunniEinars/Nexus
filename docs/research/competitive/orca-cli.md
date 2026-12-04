# Orca CLI (github.com/orca-cli/orca) — competitive research record

> Not to be confused with **Orca (orca.dev, `stablyai/orca`)**, an unrelated Electron "agent development
> environment" — see `orca-dev.md`. The two share only a name.

Research date: **2026-12-04**. Labels: **[verified-source]** (seen in code, path + revision), **[verified-docs]**
(project's own README), **[claim]** (README statements not backed by code at the inspected revision),
**[inferred]** (reasoning).

## Identity & sources

| Item | Value |
|---|---|
| Repository | `https://github.com/orca-cli/orca` — **returns HTTP 404 on 2026-12-04** (web page, `api.github.com/repos/orca-cli/orca`, `raw.githubusercontent.com`). The GitHub account `orca-cli` exists (type Organization, id 283005057) but lists **no public repositories**. Repository is private, deleted or renamed; no Wayback Machine snapshot exists. |
| Source actually inspected | Go module proxy copy: `https://proxy.golang.org/github.com/orca-cli/orca/@v/v0.0.0-20260508225502-5beeefcb5755.zip` (`@latest` and the only version in `@v/list`), Origin VCS hash **`5beeefcb57555962bb93facc54b5f82484731802`**, committed **2026-05-08T22:55:02Z**. 39 files. Also indexed at `pkg.go.dev/github.com/orca-cli/orca`. |
| Official site / docs | None found. README links `DOCS.md`, `CONTRIBUTING.md`, `assets/*.png` — **none of them are in the module zip** (unverifiable). |
| Install channel claimed | `brew install orca-cli/tap/orca`; `github.com/orca-cli/homebrew-tap` also 404. |
| Licence | **MIT** (`LICENSE`, "Copyright (c) 2026 orca-cli") [verified-source]. Dependencies: `modernc.org/sqlite` v1.50.0 (BSD-3-Clause), `spf13/cobra` (Apache-2.0), `google/uuid` (BSD-3-Clause), `stretchr/testify` (MIT) — all permissive (`go.mod`). |
| Language / runtime | Go 1.25, pure-Go SQLite (`CGO_ENABLED=0`), single binary. |
| Platform | README claims Linux, macOS, Windows binaries. `.goreleaser.yaml` builds **only `linux`, `darwin`** (amd64/arm64) — the `windows` zip `format_override` is dead config; CI matrix is `ubuntu-latest` + `macos-latest` only (`.github/workflows/ci.yml`). Windows: **unsupported at the inspected revision** [verified-source]. |

## Summary

1. A Go CLI intended to orchestrate any MCP-capable coding agent: SQLite run state, one git worktree per run, a pod
   = DAG of runs, constraint gates before review, `ship` to PR, and an MCP server (`orca mcp serve`) [verified-docs].
2. At the only obtainable revision (2026-05-08) it is an **early skeleton**: schema, migrations, a pure state machine,
   a worktree helper, an adapter port, a run repository; the CLI wires only `version` [verified-source].
3. The README describes 12 commands, MCP tools, a TUI, constraints, retry-with-feedback — **none implemented** in
   that revision; treat all of it as **[claim]**.
4. Its value to NEXUS is as a compact design reference (pure transition table, per-run worktree archive layout,
   FTS5 over logs) — not as a dependency or a competitor of substance.
5. The repository is currently not publicly reachable, so the project's present state is unknown.

## Architecture (verified, revision 5beeefcb)

```
cmd/orca/main.go                → internal/cli.Execute()        (Cobra root; only `version` registered: cli/root.go, cli/version.go)
internal/store/                 → SQLite store (Open: WAL, 1 open conn, busy_timeout 5000, foreign_keys on)
internal/store/migrations/0001_init.sql  → full schema (embedded, applied in lexicographic order, each in a tx)
internal/state/                 → pure state machine: Apply(from, event) (state.go, transition.go)
internal/worktree/worktree.go   → CreateForRun / Archive / Path (git CLI via os/exec)
internal/adapter/               → hexagonal port: Adapter{Name, Capabilities, Validate, Launch} + Registry (no concrete adapters)
internal/{config,constraint,mcp,pod,runner,tui}/doc.go → package comments only (no code)
```

### SQLite schema — `internal/store/migrations/0001_init.sql` [verified-source]

| Table | Columns (abridged) | Notes |
|---|---|---|
| `schema_migrations` | `version` PK, `applied_at` | migration ledger |
| `pods` | `id`, `name` UNIQUE, `base_branch`, `adapter`, `config_json` | group of runs sharing base branch/config |
| `runs` | `id` (UUIDv7), `short_ref` (`run_<8hex>`, not unique), `pod_id` FK cascade, `status` default `queued`, `prompt`, `worktree_path`, `adapter`, `branch`, `started_at`, `completed_at` | one agent execution |
| `run_dependencies` | (`run_id`, `dep_id`) PK, both FK → runs | DAG edges |
| `context_files` | `run_id`, `path`, `included` | extra context per run |
| `constraints` | `pod_id`, `name`, `command`, `timeout_s` (60), `enabled` | shell-command gates per pod |
| `logs` | `run_id`, `level`, `message`, `created_at` | "structured" = level + text lines |
| `events` | `run_id`, `kind`, `payload` JSON, `created_at` | "immutable audit trail" (comment only; no trigger enforces it) |
| `logs_fts`, `runs_fts` | FTS5 external-content tables | **insert triggers only** — no update/delete triggers, so the indexes go stale on edits/deletes |

IDs: UUIDv7 (`internal/store/ids.go`), short-ref prefix resolution with ambiguity error (`ResolveShortRef`).

### Run state machine — `internal/state/transition.go` [verified-source]

States: `queued, pending, running, blocked, ready, failed, shipped, killed`. Events: `pickup, constraints_passed,
block, fail, kill, ship, retry`. Table: `queued→running (pickup)`; `pending→running|killed`;
`running→ready (constraints_passed) | blocked (block) | failed (fail) | killed`; `blocked→running (retry) | killed`;
`ready→shipped | blocked | killed`; `failed→running (retry) | killed`; terminal `shipped`, `killed`.
Observations: `queued` cannot be killed; `pending` (waiting on deps) has no transition *into* it and no
dependency-satisfied event; `Store.UpdateStatus` (`internal/store/runs.go`) writes any status without calling
`state.Apply` — the guard is not enforced at the persistence boundary. README's lifecycle diagram conflicts with the
code ("blocked waits on an upstream dependency" vs code "blocked = constraint failure").

## Capabilities by research area

| Area | Finding | Label |
|---|---|---|
| SQLite orchestration state | Schema above; WAL; single connection; embedded idempotent migrations; `~/.orca/orca.db` location claimed in README. No backup-before-migrate, no schema-version refusal, no idempotency keys. | [verified-source] schema; [claim] path |
| Dependency-based execution | Only the `run_dependencies` table and `pending` state exist. No scheduler/runner code (`internal/runner/doc.go` is a comment). Pod "decomposes goal → DAG" (by whom is unspecified). | [verified-source] table; [claim] scheduling |
| Git worktree isolation | `CreateForRun`: `git worktree add -b orca/<runID> <repo>/.orca/runs/<runID> <base>`; refuses empty base (`ErrEmptyBase`); resolves repo root via `rev-parse --show-toplevel` + `EvalSymlinks`. `Archive`: `os.Rename` to `.orca/runs/_shipped|_killed/<runID>` then `git worktree prune` (branch kept). Worktrees live **inside** the repository. Tested (`worktree_test.go`, `testutil/gitfixture.go`). | [verified-source] |
| Structured run logs | `logs` (level, message) + `events` (kind, JSON payload) + FTS5. No writer code beyond schema. | [verified-source] schema only |
| Context preservation between runs | Core pitch: "Orca holds the state … so nothing gets lost between resets." Mechanism in practice = (a) DB state, (b) an instruction-file directive telling the agent to call `orca_list_runs` on every session start. No session-resume code. | [claim]; directive text [verified-docs] |
| Agent-driven scheduling | Agents are meant to drive Orca through MCP (create pods/runs, stage, review). Adapter port has `Launch(ctx, LaunchRequest{RunID, WorktreePath, Prompt, ContextFiles}) → Handle{PID, SessionID}` and `Result{Status, Decision: merge|abandon|needs_review}`; no implementations. | [verified-source] port; [claim] behaviour |
| MCP orchestrator control | `orca mcp serve` (stdio). Tool names appearing only in README prose: `orca_list_runs`, `orca_stage`, `orca_review`. `internal/mcp/doc.go` is a package comment; **no MCP code, no MCP SDK in `go.mod`**. Full tool list: not determinable. | [claim] |
| Review gates | `constraints` table (name, shell command, timeout) gating `running→ready`; `orca config validate` with `.orca/policies/*.yaml`; human `orca review` / `orca ship` → PR. Only the table + state transitions exist. | [verified-source] table; [claim] engine |
| Failure & retry | `failed/blocked --retry--> running` in the table; README: `orca retry <run-id>` "relaunch … with feedback". No retry counting, backoff or feedback storage in schema. | [verified-source] transitions; [claim] feedback |

## Comparison with the NEXUS supervisor

NEXUS references: `src/command_center/orch.py` (tick, dispatch, runner, retries), `store.py` (schema v3),
`commands.py` (owner command inbox), `docs/ARCHITECTURE.md`.

| Concern | Orca CLI (5beeefcb) | NEXUS |
|---|---|---|
| Authority store | SQLite `runs`/`pods`; status column mutated in place | SQLite append-only `events` with monotonic `seq`, `idempotency_key`, provenance, projections `tasks`/`runs`, `event_supersessions`; backup before migrate; refuses newer schema (`store.py`, D20/D22/D35/D39) |
| State machine | Pure `Apply` table, unit-tested, but not enforced on write | Task states in `orch.py` (READY/CONTINUE dispatchable, RETRY_WAIT, WORKER_*, REVIEWING, NEEDS_FIX, ACCEPTED, MERGED…), single writer under `state.lock`; `set` refused while runner alive |
| Dependencies | `run_dependencies` edges; no dependency-satisfied rule | Only `MERGED` satisfies a dependency (new worktrees branch from base) — stricter and implemented |
| Worktrees | Inside repo `.orca/runs/<id>`, archived by move | Outside the managed repo (`projects/<id>/worktrees/`, D16); never deleted by the supervisor (D1) |
| Execution | Not implemented | Detached runner, Windows Job Object ownership, wall-clock/stall limits, cross-project worker cap (D34, D40) |
| Retry | Manual `retry` claimed | Automatic fast-fail retry with backoff `[120,600,1800]` + architect `CONTINUE` with continue-prompt and session resume |
| Review gate | Shell-command constraints (claimed) → human ship | Principal review states; worker test receipts recorded as `provider_reported` and re-verified (D8, D41) |
| Agent control surface | MCP server (claimed) | CLI (`orch.py set/…`) + owner command inbox + loopback API/SSE; D17 forbids recursive orchestration |
| Search | FTS5 on logs and prompts | No FTS; raw worker logs are privacy-protected and never read by agents |
| Platform | Linux/macOS only (release config) | Windows-first |

## Windows support

Unsupported at the inspected revision: no Windows build target, no Windows CI; worktree code is portable Go
(`filepath`, `os.Rename`) but `os.Rename` of a directory holding open handles fails on Windows (sharing violation —
the very problem NEXUS solved with retries in D9/D24/D30) [inferred].

## Licence & reuse assessment

MIT; all dependencies permissive. Code could legally be adapted with attribution, but it is Go and NEXUS's supervisor
is Python stdlib, so reuse is **pattern-only** in practice. Note the provenance caveat: the canonical repository is
not reachable; the proxy zip is an immutable copy of commit `5beeefcb`.

## Relevance to NEXUS (do not replace the NEXUS supervisor)

| Item | Verdict | Reason |
|---|---|---|
| Pure, table-driven transition function (`state.Apply` + exhaustive table test) | **Adopt pattern** | NEXUS task transitions are spread through `orch.py` tick/`set` logic. A single `(from, event) → to` table, enforced *at the store write* (the step Orca omits), would make illegal transitions testable in isolation and give D26-style positive-path tests per edge. |
| FTS5 over event content | **Defer** | Useful for a timeline search in the desktop app over `event_content`; must respect privacy rules (never index raw `<state>/logs/`). Must keep FTS in sync on update/delete (Orca's insert-only triggers are the bug to avoid). |
| Short-ref ids with ambiguity detection (`run_<8hex>`, `ResolveShortRef`) | **Adopt pattern (minor)** | Owner-facing commands/palette could accept prefixes of run ids safely. |
| Explicit `Decision` in worker result (`merge / abandon / needs_review`) | **Implement independently (consider)** | NEXUS done files carry tests/head; a worker-stated recommendation (provenance `provider_reported`) could help principal triage, never as authority (D8). |
| Pod-scoped shell constraints as a pre-review gate | **Defer** | NEXUS already re-runs tests in principal review; a supervisor-executed, declared constraint list per task (`command`, `timeout_s`) recorded as supervisor-measured evidence is a plausible later addition, but would have to run under the lane locks and Job Object ownership. |
| Worktrees inside the repo, archive by rename | **Reject** | NEXUS deliberately keeps worktrees outside the managed repo and never deletes; rename-archive is fragile on Windows. |
| Agent-driven MCP control of the orchestrator | **Reject** for workers | Contradicts D17 (no recursive orchestration) and the single-integration-authority model. A read-only MCP surface for the principal could be considered separately. |
| Context-loss directive in CLAUDE.md ("call `orca_list_runs` on session start") | **Already covered** | NEXUS persists the principal session id, resumes it, and the supervisor wakes the principal with events. |

## Open questions

- Where did the repository go (private, renamed, deleted)? Is there a later revision with the runner, MCP server,
  constraint engine and TUI actually implemented? Only the 2026-05-08 proxy copy could be inspected.
- `DOCS.md`, MCP tool list, `.orca/orca.toml` vs `orca.yaml` (README vs `internal/config/doc.go` disagree), and the
  "cloud tier optional" mentioned in the README comparison table are all unverifiable.
- Search tried: GitHub web/API/raw, `orca-cli` org repo listing, homebrew tap, Wayback CDX/availability API,
  `pkg.go.dev`, Go module proxy (successful), web search.
