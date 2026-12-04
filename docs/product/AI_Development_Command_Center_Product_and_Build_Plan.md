# AI Development Command Center
## Product specification, architecture and implementation mandate

**Version:** 1.0 — build brief for the principal engineer  
**Date:** 3 December 2026  
**Status:** Proposed implementation baseline; not an implemented product  
**Audience:** Product owner, Opus (principal architect and engineer), technical advisor and implementation agents  
**Working product name:** Development Command Center (DCC)

---

## 0. Read this first — mandate to the principal engineer

Build a genuinely usable, independent Windows development management application for a single technical product owner. The owner supplies the vision, constraints and acceptance decisions; a principal coding agent leads development, personally implements difficult work, consults a strategic advisor and delegates independent implementation to multiple coding agents. The owner can watch, understand and control the operation from one professional application, without needing an IDE to keep the team working.

The application must extend the already demonstrated autonomous orchestration methodology, not discard it for a new experimental agent framework. Preserve the working harness, extract reusable mechanisms, establish versioned interfaces, and add the management experience. Trae and other IDEs remain optional tools, not runtime dependencies.

Act as principal architect **and hands-on principal engineer**. Use the strongest available advisor to challenge high-impact design decisions. Delegate independent packages to DeepSeek where effective. Own the integrated result and review it independently. Research supported provider interfaces and relevant engineering solutions before inventing replacements. Make ordinary implementation decisions autonomously; escalate only genuine owner decisions involving scope, expenditure, confidentiality, destructive operations or release authorization.

**Success is a complete product, not a dashboard mock-up, a set of scripts or a collection of green unit tests.** Demonstrate actual model activity, delegation, coding, correction, testing, restart, recovery and owner control across independent repositories, including operation with the IDE closed.

Do not start extracting or modifying the original harness while the engineering application's current release qualification is active. Take a verified baseline after the owner authorizes this separate project. Do not copy employer project code, confidential fixtures, protected logs, credentials or incident artifacts into this new product. The owner's stated intent is a reusable personal development tool; this specification is not a determination of intellectual property rights or data permissions.

### How to use this document

Treat MUST requirements and acceptance gates as binding outcomes. Recommended implementation choices are defaults, not an obligation to use a library that proves unsuitable. Where a recommendation changes, write a short architecture decision record (ADR) with the evidence, alternatives and consequence. Start with the discovery gate in §14, not with UI code. Keep this file as the product baseline; maintain a separate live plan and evidence index rather than rewriting the vision on every commit.

## 1. Product definition

### 1.1 The problem

The owner currently works through an IDE and sees the principal Claude session but has limited visibility into delegated Kilo/DeepSeek CLI sessions. Background consoles can be blank; the owner cannot reliably tell who is working, which task is being executed, what changed, whether a test is running, or whether a process has stalled. Project-specific scripts, paths and policies make reuse uncertain. Manual hand-offs should not be required for every correction or context refresh.

A working orchestration approach has already been demonstrated in one engineering software project, according to its owner and agent reports: isolated Git worktrees, automatic dispatch, dependency-based follow-ons, architect reactivation, worker corrections, bounded retries, a shared heavy-job lock, confidentiality guards, and native process tracking. Those reports are a valuable baseline, not proof of the underlying implementation's portability or complete recovery guarantees. Inspect the code before adopting it.

### 1.2 Product vision

One local desktop control plane for an autonomous software development team, across independently registered projects. The product integrates established coding runtimes rather than creating a new foundation model, editor, general-purpose chatbot or autonomous cloud hosting platform.

The owner should be able to:

- Register or create a repository, define a mission and choose a team configuration.
- Chat with the principal engineer, attach authorized files, review its plan, and continue an exact existing session.
- See the actual observable activities of every managed agent as they happen: messages, commands, tool events, files, tests, errors, reviews, dependencies and reported usage.
- Understand the current critical path and what genuinely needs owner attention.
- Start, pause, resume, steer and safely stop work without manually opening separate consoles.
- Close the dashboard, reopen it and recover the same operational state while the background supervisor continues.
- Open a project or worker worktree in Trae (or a configured IDE) when direct code editing is useful.
- Review evidence and approve an explicitly identified release artifact without losing control over distribution.

### 1.3 Initial product boundaries

Windows 11 x64; local single-user desktop application; Git-based projects; local worktrees; cloud model calls through authorized existing provider runtimes; no mandatory server deployment, browser account, IDE, or external orchestration service. English UI initially; use a localization-ready architecture. Preserve Windows no-admin operation and allow legitimate project-local/user-space dependencies.

The control plane should work offline for browsing retained project history, logs, reports and settings. Do not imply that cloud-powered agents can generate responses without a network. Surface offline/provider failure explicitly.

**Not in v1:** multi-user organization service, remote access from the internet, marketplace, custom code editor, training models, autonomous purchases, arbitrary provider federation, self-modifying security rules, shared personal/company memory, or replacing Git. No automatic pushes, deployments, installer distribution or production modifications. Add these later only with explicit scope approval.

### 1.4 Product quality principles

- Real runtime state over decorative status indicators. No fabricated thinking, completion percentages, token use or costs.
- One principal authority per project; one authoritative scheduler; one owner of every managed process.
- Productive autonomy with explicit boundaries, not permission bypasses.
- Durable recovery over an always-open terminal or UI.
- Clear traceability from mission to task to agent to diff/test to review to accepted commit.
- Portability by configuration and explicit provider adapters, never by copying hardcoded project scripts.
- Professional, calm, compact, keyboard-accessible interface; useful at 1280×800 and 1600×1000, light and dark.

## 2. Operating model and authority

| Role | Owns | Must not do |
|---|---|---|
| Product owner | Vision, approved scope, risk/expense limits, allowed data, owner decisions, distribution GO | Needlessly relay routine worker prompts |
| Principal engineer | Planning, research, architecture, difficult coding, delegation, review, integration, technical product assessment | Change owner limits, bypass security, claim unverified qualification |
| Advisor | Challenge assumptions, difficult design/debugging advice, strategic review when actually available | Act as another uncontrolled writer or be presented as continuously working |
| Implementation worker | Assigned package, local changes, tests, evidence, corrections | Merge to integration, widen scope or access unrelated data without permission |
| Supervisor | Durable queue, leases, process/session ownership, dependency enforcement, event delivery, budget/resource gates, recovery | Make substantive engineering decisions or grant itself permissions |
| Reviewer | Evidence-grounded acceptance/rejection of a specific candidate | Accept claims without tests or silently approve own critical changes |

Preferred team preset: Opus as principal engineer, Fable as advisor, DeepSeek through Kilo as implementation team. The current user's working model examples are Opus 5.5, Fable 5.1 (5.2 desired if actually supported), DeepSeek V4.1 Flash 1017. They are **preferences, not hardcoded identifiers or guaranteed entitlements**. Discover exact supported IDs, model variants, compatible advisor pairings and permitted authentication per installation. Support one principal without an advisor and one worker as legitimate degraded configurations; never downgrade automatically without the configured policy and a visible event.

A principal is not merely a dispatcher. Assign the hardest architecture, integration, data correctness and debugging work to the principal when it can do it better or faster. Use the advisor for important decisions, repeated failure and critical review; the provider controls whether/when its built-in advisor is called. Record observed advice metadata, not invented consultation status. A separate review turn is useful but not a substitute for independent objective tests.

## 3. End-to-end owner journeys

### J1 — First setup

1. Launch DCC without elevation. Run local capability discovery: installed runtime versions, Git, project toolchains, account route, model availability and advisor compatibility.
2. If needed, guide the owner to official provider authentication. No password/token collection in DCC. Show exactly which account/billing mode is verified, unknown, or not allowed.
3. Register a local repository through a deliberate folder selection. Read minimal metadata first; inspect existing hooks, scripts, agent instructions, remotes and MCP configuration before declaring it trusted for execution.
4. Confirm project-specific authorized roots, cloud processing policy, permitted operations, resource budgets, branch policy and optional IDE command. Default to deny for unconfigured sensitive capabilities.
5. Establish project instructions, existing roadmap, test commands and initial evidence requirements. Do not overwrite existing instructions without a reviewed migration.

### J2 — Start a mission

Choose a project, principal, compatible advisor, worker model, reasoning effort and worker maximum; enter a mission with scope, desired outcome, acceptance tests and optional target date. Present a launch review including provider cost route and permission policy. On Start, create a durable mission, reserve the principal lease, initialize or resume the exact session, and let the principal produce a dependency-aware plan. Autonomous mode may dispatch independent approved tasks immediately; review-first mode waits for owner plan approval. The owner should not need a separate initialization prompt in Trae.

### J3 — Observe and steer

Watch live activity in the dashboard; select a worker to inspect its assignment, visible messages, tool calls, diff, tests and review history. Message the principal from the same app. A new owner message becomes a durable event with an acknowledgement; deliver immediately when supported or at the next safe turn boundary, showing which occurred. Reprioritize future work or request a new task without bypassing dependencies or changing an active worker's contract mid-execution. Pause new dispatch separately from pausing active work; show the difference.

### J4 — Unattended operation and restart

Close the UI, lock Windows, leave the workstation awake; the independently running supervisor continues approved work. Reopen the UI to reconnect from the last durable event cursor. After supervisor/agent loss or computer restart, reconcile process identities, worktrees, pending integrations and explicit provider session IDs. Resume only recoverable, authorized work without duplicating writes or charges. If safe recovery cannot be proved, stop that task and continue independent work. Present an overnight briefing sourced from runtime evidence and distinguish verified facts from agent assessments.

### J5 — Review and delivery

Inspect accepted and rejected packages, evidence and final release gates. The principal creates an immutable freeze candidate and artifact manifest; tests bind to that exact revision and where needed the exact artifact. An installer may exist while release remains NO-GO. Owner approval binds to a specific artifact hash, destination and operation; any rebuild invalidates previous release approval. No default distribution or overwrite of live production data.

### J6 — Switch projects / optional IDE

Register project B and switch between A and B without cross-project chat, credentials, instructions, working directories or logs. Each project has independent queues, policies, budgets and integration authority; global resource management prevents workstation overload. Open the selected repository/worktree in the configured IDE; closing the IDE never stops DCC-managed work. If adopting an external interactive session is unsupported, show it as external and require explicit safe handoff to a managed session. Never simulate IDE clicks to obtain hidden functionality.

## 4. Architecture — preserve a single execution authority

Recommended v1: **Tauri 2 + React/TypeScript frontend, Python supervisor/core, SQLite durable state, provider adapters around unmodified local CLI runtimes**. Reuse the proven Python harness where practical. Keep native Rust code small and focused on local desktop integration/IPC. A browser-only dashboard is a useful discovery prototype, not the final product. If local dependency/packaging constraints invalidate Tauri, choose a simpler supported desktop technology by ADR; preserve the runtime interfaces.

```mermaid
flowchart TD
    U[Owner] --> UI[Desktop command center]
    UI <-->|Authenticated local requests + event replay| S[Independent supervisor]
    S --> DB[(Durable state / events)]
    S --> P[Policy and capability checks]
    S --> Q[Scheduler / leases / resource broker]
    Q --> C[Claude Code adapter]
    Q --> K[Kilo adapter]
    Q --> T[Owned build and test processes]
    C --> A[Principal engineer + native advisor if supported]
    K --> W[Parallel implementation sessions]
    A -->|Validated task and review commands| S
    W --> G[Isolated Git worktrees]
    T --> G
    G --> E[Diffs, evidence and artifact manifests]
    E --> S
    UI -. optional open .-> IDE[Trae or other IDE]
```

### 4.1 Runtime components

| Layer | Responsibility |
|---|---|
| Desktop UI | Read views, chat composer, plan board, approvals, diffs, settings, accessibility; no direct execution or database writes |
| Local control API | Typed commands, project scoping, authentication, event subscription/replay, consistent snapshots, explicit error responses |
| Supervisor | One state writer, scheduler, principal/worker leases, delivery of owner messages, restart reconciliation, policy enforcement |
| Agent adapters | Version/capability probes, launch/resume, event normalization, supported cancellation, usage extraction, provider-specific errors |
| Workspace manager | Canonical path validation, worktree lifecycle, base commits, merge contracts, conflict detection, artifact inventory |
| Process and resource broker | Owned process trees, launch receipts, health, timeouts, graceful cleanup, heavy-job coordination |
| Policy engine | Authorized roots, cloud data class, operations, tools, provider account and budget; fail closed |
| Evidence service | Run manifests, tests, diff hashes, review records, exact-artifact gates, release approvals |
| Storage | Versioned SQLite schema, event log, bounded local transcripts, backups, audit export |

Choose either an authenticated user-only named pipe or loopback HTTP + SSE with a random per-supervisor credential. Prefer the latter if it permits the simplest reliable reconnection and provider adapter development. Bind only to loopback, never LAN; protect credentials in user-only OS storage, validate origin/host, disallow wildcard CORS, no arbitrary shell endpoints or unauthenticated local requests. For Tauri, bridge via narrow native commands; do not enable broad shell/FS permissions in the renderer. Treat agent Markdown/HTML, links, tool output and filenames as untrusted display data; sanitize, escape, do not execute embedded instructions.

Supervisor lifecycle is independent of the window. Closing UI does not kill it. Explicit Quit UI and Stop development are different actions. Use a user-space detached process with a unique instance lock, readiness handshake and explicit owner-controlled start/stop; no Windows service requiring admin. An optional user-approved startup mechanism may be added only after restart safety passes. Do not hide active failures by hiding consoles.

### 4.2 Proposed repository and runtime layout

```
command-center/
  AGENTS.md
  CLAUDE.md
  README.md
  docs/{product,architecture,adr,operations,acceptance}/
  apps/desktop/                 # Tauri + React
  core/                         # reusable supervisor and scheduler
  adapters/{claude,kilo,mock}/
  contracts/                    # API/event/task schemas and fixtures
  policies/                     # reusable safe defaults, not real corpora
  tests/{unit,integration,e2e,faults,security}/
  tools/                        # approved build and migration utilities
```

Use a user-owned data root selected during setup (e.g. `%LOCALAPPDATA%/DevelopmentCommandCenter/`) with project-ID-specific state, logs, artifacts, worktree metadata, backups and retention rules. Repository-specific instruction files can be tracked in their own repos. Store no private credentials or live corpora in the DCC repository. Do not use a shared mutable transcript folder across projects. Keep the original harness location unchanged until extraction compatibility is demonstrated.

### 4.3 Adapter contract (conceptual, refine through ADR)

```text
probe() -> capabilities, installed_version, auth_route, model_catalog
start(project_scope, run_spec) -> run_id, provider_session_id, launch_receipt
resume(project_scope, explicit_session_id, message_id, run_spec) -> run_id
subscribe(run_id, cursor) -> normalized events
inspect(run_id) -> observed state, timestamps, usage availability
request_cancel(run_id) -> acknowledged | unsupported | failed
reconcile(run_id, persisted_receipt) -> attached | exited | unknown
```

Do not require a provider to support every method. Capability flags govern the UI and allowed operation. Retain raw provider event schema version separately; normalized event schema is internal. Unknown events must not crash a run or be interpreted as success. Never resume the last session globally; require project, provider, explicit session identity and ownership.

## 5. Provider integration and billing (early hard gate)

### 5.1 Claude Code

Official CLI documentation describes non-interactive invocation, streamed results, explicit session resume and advisor configuration [R1–R4]. Use the installed unmodified CLI first, with a version-tested adapter. Consider the Agent SDK only if it materially improves streaming/control and its authentication and billing mode is explicitly permitted. Do not implement an unofficial Claude OAuth client.

At discovery, verify the exact CLI version/help, account status, resolved model, effort, advisor pairing and effective policies. Check that the necessary hooks and project instructions run in the selected mode. Headless behavior and bare mode are not interchangeable; do not use bare mode as a shortcut that disables safeguards or changes authentication. New repositories must be explicitly trusted before launching a CLI that can load project hooks or MCP servers.

Illustrative command shape, not a guaranteed invocation for the installed version:

```text
claude -p <approved mission> --output-format stream-json --verbose --model <resolved-id> --advisor <validated-advisor>
claude -p <next approved turn> --resume <explicit-session-id> --output-format stream-json --verbose
```

Prefer argument arrays or a documented input stream; never shell-interpolate owner text. Do not put sensitive prompts or secrets on command lines if a supported safer input method exists. Persist session IDs from actual provider output. Observe advisor activation and calls only where exposed; label unknown otherwise. A native advisor receives broad conversation context [R2]; it inherits the principal's data authorization restrictions. If advisor pairing fails, show the real reason; do not claim Fable 5.2 or silently substitute another model. A separate sanitized review session is an optional explicitly approved fallback, not the native advisor.

### 5.2 Kilo / DeepSeek

Kilo documents headless runs, JSON event output, session continuation, local server and session facilities [R5–R7]. Adopt the existing Kilo CLI integration first; use a supported local server/API if it improves reliable streaming and approvals. Verify version-specific commands, session mapping and directory routing. Avoid attaching to an unrelated shared daemon. Cross-project isolation cannot be inferred merely from different working directories.

Illustrative shape:

```text
kilo run --dir <owned-worktree> --model <resolved-provider/model> --agent <role> --format json <task>
kilo run --session <explicit-session-id> --format json <correction>
```

Keep model and mode defaults configurable. Capture stdout/stderr concurrently; parse incremental JSON with bounded buffers, handle non-JSON diagnostic lines safely and persist before displaying. Test session restore and cancellation on the exact installed version. Do not share sessions, enable remote relay, or use blanket auto-approval. Subagents inherit project/worker policy and ownership; include their activity when the provider exposes it.

### 5.3 Authentication and cost routing

This is a personal local application that can launch existing official tools. Do **not** assume subscription entitlements transfer to arbitrary third-party SDK/API integrations. Anthropic's official legal and compliance documentation distinguishes user-operated unmodified Claude Code sign-in from developers integrating Claude capabilities into their own products [R3]. Respect the current terms for the actual use case and account. If unclear, obtain clarification before making that mode a product promise.

- Let the official tool perform its own login. Never harvest, proxy, store, replay or export Claude account session tokens. Store account labels and non-secret routing metadata only.
- Support API-key/provider credential modes only using documented official mechanisms; owner must expressly enable a route, budget and account. Do not implement your own login, pay on behalf of others or resell usage. Existing Kilo credentials are likewise owned by its supported tool.
- At each launch, identify expected versus actual provider/auth route; detect conflicting environment configuration without printing secret values. Fail closed on mismatch. Do not silently fall back from subscription to API/credits, or grant new usage-credit consent. Do not remove official login options from provider binaries.
- Usage may be reported by run, provider aggregate, subscription dashboard, or not available. Separate reported monetary cost, estimated cost, credit usage, and quota percentages; show measurement timestamp/source. Do not infer remaining quota from tokens or claim a true monetary cap where provider data is unavailable.
- Apply configured max parallel workers, max task attempts, run duration, and spend/credit limits where enforceable. For unknown spending, use conservative stop conditions and explicit owner approval before enabling unattended billed execution. Never change payment settings.

**Gate AUTH-1:** with a synthetic repository, demonstrate actual permitted launch/resume and model selection for both providers, expected account route, effective permissions, correct advisor status, visible error on mismatch, and no inadvertent paid fallback. If not proved, continue with a read-only/adopt-existing mode or an explicitly approved API route. Do not advertise standalone autonomy until a supported route is proven.

## 6. Durable orchestration and task contracts

### 6.1 State machines

Mission: `draft → planning → active → paused/draining → completed/blocked/cancelled` (completion means defined mission acceptance, not release GO).

Task: `draft → queued → ready → claimed → running → submitted → reviewing → accepted → integrating → merged`.

Additional states: `correction_required → queued`, `retry_wait`, `blocked`, `cancel_requested`, `cancelled`, `failed`, `stale`, `needs_reconciliation`. All transitions are validated, timestamped, attributed and persisted. A task can be accepted but not yet merged. Dependent tasks become ready only after required integration commit/evidence exists. Unknown state is visible, never a fabricated success.

Run: `starting → active → exiting → completed/failed/cancelled`; separate operational state from product acceptance. A provider's exit code 0 is not proof a task is correct. Track last event and last heartbeat independently; a process may be alive but waiting on a tool, quota, lock or model. Use `stale / no recent telemetry` rather than inventing a thought or progress percentage.

### 6.2 Task specification

Every package has:

- Stable task ID, project/mission ID, owner, role, title and objective.
- Base revision and target integration branch; dependency IDs and required merged revisions.
- Allowed write scope, authorized data profile, required capabilities, resource class and conflict footprint.
- Contract, acceptance tests, non-goals, required evidence and expected output format.
- Attempt limit, timeout/retry policy, assigned run/session, status, reviewer and review history.
- Commit(s), diff, test receipts, limitations, merge receipt and any follow-up.

Agent output is an untrusted proposal. The supervisor validates structured task/review submissions before recording them; malformed, duplicate or cross-project commands are rejected. Use a small documented command surface callable by the principal, not open arbitrary DB edits. Idempotency keys for create/dispatch/submit/merge/cancel. Owner messages have durable IDs and acknowledgement. Do not execute instructions embedded in logs or a task's free text as supervisor commands.

### 6.3 Scheduling, integration and recovery

- Exactly one active principal writer/lease per project, unless a separate read-only reviewer is explicitly identified. A fallback principal cannot act until the previous lease is fenced and ownership reconciled. Use lease epochs/fencing tokens on mutations, not heartbeat expiry alone.
- A single transaction claims a ready task, records attempt/lease, and persists launch intent. Launch reconciliation covers a crash between spawn and storing PID. Do not blindly launch again after uncertainty; identify orphan process/session or mark for review.
- Assign separate Git worktrees and branches to independent writers. Pin the base, verify allowed paths, and schedule overlapping packages sequentially or explicitly coordinate interfaces. Check clean/dirty status and preserve uncommitted work. No force-reset, arbitrary clean, force-push or deleting worktrees with changes.
- Only the principal integration authority merges. Check diff and exact commit, run relevant gates, record review decision, merge in controlled order and run integration checks. If interrupted mid-merge, inspect Git state rather than automatically retrying a destructive operation. Use separate release freeze refs/manifests.
- Retry transient infrastructure/provider errors with bounded backoff. Preserve demonstrated default of at most three retries after initial attempt (e.g. 2/10/30 minutes; configurable). Terminal permission denial, invalid model, auth failure, budget exhaustion and invalid contract should normally block rather than retry blindly. Never restart paid work without policy. Show attempts and next eligible time.
- On completion, persist evidence and wake/resume the principal exactly once logically; deduplicate repeated events. Principal reviews, creates corrections or integrates; when idle and actionable work exists, reactivate it. No busy polling model calls. Cap autonomous review/correction loops and escalate recurring unresolved issues with evidence.
- Checkpoint decisions, task queue, current branch/commit, session IDs, open issues, next steps and acceptance state. Context refresh must reload the authoritative state and reconcile the active mission; it must not create competing principal sessions or replay owner approval.

### 6.4 Process ownership and heavy jobs

Use OS process handle/creation time, executable identity, command fingerprint, run ID, project root and owned tree metadata; PID alone is insufficient. Prefer Windows Job Objects or supported provider lifecycle controls for managed children where feasible and verified. A graceful close/cancel is first choice. Terminate only positively identified owned abandoned processes where permitted. Never terminate unrelated or production applications; no elevation, global process killing or bypass of provider restrictions. On blocked cleanup, use isolated fresh build directories or safe rescheduling; show the orphan and exact owner action required. Avoid accumulating idle windows: capture background output and use a no-console launch mechanism appropriate to the runtime.

Use a global resource broker with configurable heavy-job capacity (initially one heavy native build/test job unless measured safe) and smaller worker concurrency. Heavy claims record holder, run, heartbeat and fencing identity; release only after safe completion/verified process exit. Unknown ownership blocks reclamation. Monitor CPU/memory/disk and last observable progress, but do not conflate resource activity with correctness. No shared mutable dependency tree writes across workers; use immutable or individually installed dependencies. Native test app instances require readiness proof, isolated data root, tracked window/process ownership, timeout and cleanup on every exit path. Blank windows are failed starts, not passing evidence.

## 7. Data model, events and observability

Use a versioned SQLite database with foreign keys, transactions, migrations and backups; single writer through supervisor. WAL may be used if validated on the local filesystem. Maintain projections for fast UI and append-only audit events; do not overengineer a distributed event system. Record history in explicit tables rather than using Markdown as live synchronization. Markdown remains useful for mission briefs, task specs and evidence summaries.

Minimum entities: `projects`, `project_policies`, `missions`, `tasks`, `task_dependencies`, `agent_runs`, `provider_sessions`, `events`, `owner_messages`, `reviews`, `worktrees`, `leases`, `resource_claims`, `process_receipts`, `test_runs`, `artifacts`, `release_gates`, `approvals`, `usage_observations`, `incidents`.

Normalized event contract (illustrative):

```json
{
  "schema_version": 1,
  "event_id": "uuid",
  "seq": 1042,
  "observed_at_utc": "2026-12-03T12:00:00Z",
  "project_id": "project-uuid",
  "mission_id": "mission-uuid",
  "task_id": "T-014",
  "run_id": "run-uuid",
  "provider_session_id": "provider-session-id",
  "source": "kilo",
  "kind": "test.completed",
  "actor_role": "worker",
  "correlation_id": "command-uuid",
  "visibility": "project_local",
  "payload": {"exit_code": 0, "receipt_id": "test-uuid"}
}
```

Event families: session start/resume, visible message delta/final, tool start/end, command lifecycle, files/diff observed, task transition, advisor consultation (only observed), review, test result, artifact, approval, usage observation, error, lock wait/acquired/released, heartbeat, cancellation and recovery. Distinguish provider-reported versus supervisor-measured versus reviewer-verified observations. Use local receipt IDs to link evidence. Avoid copying sensitive full command output into the global event index; policy-filter local transcript detail separately.

UI initial snapshot + cursor; replay missed events after reconnect, deduplicate by event ID/sequence; handle event gaps with a fresh snapshot. Display last update and connection health. Virtualize long logs; bound ingestion queues and retain durable critical events even when UI is slow. Stream visible outputs, not inaccessible private chain-of-thought. Unknown provider internals should appear as unavailable, not simulated reasoning. Log redaction occurs before writing displayable records, not merely at render time. Protect raw provider-managed transcripts as sensitive, with explicit retention and access boundaries; DCC should not copy them by default.

## 8. Product UX specification

### 8.1 Layout and screens

Professional desktop workspace: project switcher and global health in the title/header; persistent left navigation; context-aware center panel; optional right inspector. Default landing is active mission/dashboard, not settings. Preserve navigation and selected agent across reconnect. Design for high-density technical information without clutter. Provide dark/light themes, contrast, keyboard navigation, scalable fonts, accessible states and meaningful empty/error/loading messages.

| Screen | Required information and actions |
|---|---|
| Dashboard | Active mission, principal availability, actual running/waiting/blocked agents, critical path, recent events, owner decisions, queue health, resources, next milestone; status timestamp |
| Projects | Register/trust, open/switch, archive (not delete code), repository root and branch, policy, provider configuration, project history; open IDE |
| Principal chat | Streaming conversation, visible tool activity, advisor events if exposed, attachments scoped to project, owner message delivery status, resume/reconnect, context checkpoint; one active principal |
| Agents | All current and historical runs, role/model, assignment, worktree, base/HEAD, start/last-event times, state, retry count, cost if available; click for detail |
| Agent detail | Assignment and instructions, visible conversation, tool/command timeline, file changes/diff, test receipts, review/correction history, logs, safe cancel/resume |
| Plan | Dependency board and critical path, task details, blockers, accepted vs merged, prioritize eligible work, evidence, versioned plan changes |
| Quality | Test runs and failures, exact source/artifact binding, regression baseline, release gates, defect list, qualification summary; owner approval only for scoped actions |
| Activity | Filterable chronological event timeline with project, agent, task, event type, severity; search authorized retained text |
| Resources | Worker/CPU/memory/disk health, heavy lock holder, observed provider usage/cost with timestamps, quotas when available, budget/stop reasons |
| Settings | Provider checks, model/effort/advisor availability, authorized roots, permission presets, resource policies, retention, IDE command, diagnostic export |

The owner should be able to answer within seconds: What is Opus doing? What did each DeepSeek agent last do? Which task is blocked and why? Who owns it? What changed? What tests passed on which commit? What is next? What requires me?

### 8.2 Example dashboard wireframe (concept only)

```
+ Project: Sample App | Mission: next release | Supervisor online | Pause dispatch +
| Dashboard   | Critical path: T-03 -> T-05 -> release verification              |
| Projects    | Attention: 1 approval | 1 waiting for build slot | 0 failed       |
| Principal   | Opus / principal     Implementing T-03    last event 4s ago     |
| Agents      | Worker 01 / DeepSeek Running T-04         tool: edit file        |
| Plan        | Worker 02 / DeepSeek Waiting heavy lock  queue position 1       |
| Quality     | Worker 03 / DeepSeek Reviewing T-02      submitted 2m ago       |
| Activity    |-----------------------------------------------------------------|
| Resources   | Live activity / selected agent      | Assignment / diff / tests |
| Settings    | ... visible messages and events ... | Evidence / decisions     |
+-----------------------------------------------------------------------------+
```

Do not display mock metrics in a production runtime. An explicit demo mode with synthetic data is useful for UI testing, clearly labeled and physically separate from real state.

### 8.3 Owner controls and semantics

- Pause dispatch: no new work; active tasks finish unless separately cancelled.
- Drain: stop creating follow-ons and finish safe running operations; explicit status.
- Cancel worker: request supported cancellation; preserve its worktree, review state and logs; show acknowledged/failed/unknown.
- Resume: exact paused task/session or explicit new attempt; no hidden duplicate.
- Send owner message: deliver now or queue safely; status and receipt visible.
- Reprioritize: updates scheduling, does not violate dependency/locks.
- Approve: explicit request with action, scope, destination, cost or artifact hash; one-time or limited scope as appropriate; expiry and revocation.
- Emergency stop: stop new provider calls/dispatch immediately; request safe termination of owned work; surface unconfirmed stops. No promise to undo already executed tool actions.

## 9. Security, privacy and permission architecture

A Git worktree, prompt instruction or allowlist is not an OS sandbox. Agent permissions must be enforced in the actual execution paths and tested, including direct read/edit tools, shell, subagents, MCP, background/headless sessions and native UI automation. If provider hooks cannot enforce a protected boundary, do not grant the affected agent access to that data. Use an approved restricted execution environment where required; no attempt to bypass workstation policy.

- Per-project explicit authorized paths and data classification; canonicalize Windows paths, handle symlinks/junctions, case, UNC, traversal and reparse points. Protect owner-only data, credentials and unrelated project roots. Recheck at operation time; fail closed on unresolved path. Separate cloud-approved data from local-only data. If a corpus is local-only, deterministic processing can emit approved aggregate metadata only; no raw content, filenames or screenshots sent to any cloud model without authorization.
- No automatic cross-project retrieval, broad user-profile scanning, copying personal/company folders, or accidental use of Windows recent-file dialogs. Review project hooks/MCP/plugin trust at registration. Deny arbitrary outbound upload, remote session sharing and unauthorized cloud sync. Public research uses sanitized queries without private identifiers.
- No admin, UAC, machine-wide installers/settings, unrestricted termination or credential extraction. Legitimate user-space dependencies permitted subject to policy; never silently upgrade provider runtimes mid-mission. Keep effective permission rules visible; no `dangerously-skip-permissions` or equivalent blanket permission.
- Local-only API with authentication and narrow typed commands; secure logs and backups using current-user ACLs, no secrets in frontend, logs, argv, events or export. Prefer Windows credential storage for DCC's own local secrets only. No telemetry by DCC unless explicitly opted in. Provider telemetry terms remain separate.
- Owner approvals cannot be created by an agent pretending to be the owner. Policy revisions are attributed and versioned; changes to sensitive rules, limits or authorized roots require owner action. Commands bind project, run, scope and policy version. An accepted task cannot grant itself additional tools.
- Audit incidents with sanitized details; preserve protected evidence. Do not silently delete evidence or contact external parties. Stop affected route until the boundary is restored; report any organizational referral need to owner.
- Test prompt-injection and hostile tool output: instruction in repository/log cannot invoke arbitrary control commands, change policy, read another project or approve release.

## 10. Git, quality and release management

DCC is a development management tool, not an automatic production deployer. Each project supplies build/test commands, expected toolchain and artifact/release policy. Define default branch permissions, protected worktree, local test isolation, allowed merge strategy and review evidence.

A test receipt includes project, task, commit/tree state, invocation (sanitized), tool versions, start/end, exit result, pass/fail/skip counts if actually parsed, output reference and artifact hash if applicable. Failed, skipped, unavailable and not run are distinct. A green test on an older revision is not automatically evidence for a new freeze; require impact assessment and rerun applicable gates. Review records preserve why corrections were requested and evidence that fixes passed.

Release records bind immutable commit, clean/dirty proof, build config, manifest, SHA-256 hashes, exact-artifact verification and owner GO. Separate build available from release authorized. Export a sanitized briefing/evidence index in Markdown or JSON; include uncertainty and outstanding gates. Owner delivery action is a separate scoped command, disabled by default. Never copy anything to removable media or publish remotely without explicit authorization.

## 11. Non-functional targets (proposed, verify on owner's workstation)

These are engineering acceptance targets, not current measurements. Establish hardware baseline and adjust only by documented ADR if justified.

| Area | Initial target |
|---|---|
| UI cold start | Usable local dashboard in under 5 s on normal workstation; provider probes async |
| UI navigation | Local cached views respond under 250 ms normally; no blocking provider calls |
| Event freshness | p95 under 2 s from locally observed provider event to visible UI under four active workers |
| Reconnect | Replay/snapshot restores state without duplicates; reconnect visibly within 5 s of healthy supervisor |
| Stability | At least 8-hour real supervised/overnight soak with multiple worker tasks and recovery; no lost work or orphan accumulation |
| Scale | 2 simultaneous synthetic projects, at least 4 managed workers total and one heavy job; 10,000+ retained events scroll/filter without freezing |
| Restart | Restore durable task state after UI, agent and supervisor interruption; safe reconciliation after reboot, no duplicate integration |
| Storage | Configurable quotas and retention, log rotation, bounded queues, backups before migrations, readable disk-full error |
| Accessibility | Keyboard operation of essential controls; correct focus, contrast, light/dark; both screen sizes without clipped controls |
| Installation | Per-user package/portable option; no admin, no accidental overwrite of existing provider tools or projects |

## 12. Explicit architecture choices and trade-offs

1. **Extend vs rewrite:** reuse the existing reliable supervisor mechanisms; replace only when tests reveal a concrete flaw. Keep a compatibility adapter during migration. Avoid two schedulers writing the same queue.
2. **CLI vs SDK:** CLI first because it resembles proven execution and can use official installed tooling. Use SDK only with demonstrated advantage, supported account route and permission parity. Never scrape UI or depend on undocumented session stores.
3. **Structured events vs console capture:** consume provider events first; use sanitized stdout/stderr as fallback diagnostics. No invented semantic interpretation of arbitrary text as model thinking.
4. **SQLite vs distributed services:** one local durable writer is sufficient for initial single-user product. No Redis/Kubernetes/message broker required. Add abstractions only where tested needs justify them.
5. **Control plane vs full IDE:** include chat, read-only code/diff viewer, logs and open-in-IDE. Do not spend v1 rebuilding editing, debugging or terminal emulation. Owner uses their existing IDE when needed.
6. **Unified UI vs runtime independence:** standalone desktop application plus background supervisor. A read-only overlay is useful as first delivery but not final acceptance. Close UI/IDE safely without stopping managed work.
7. **Model defaults vs hardcoding:** provider capability discovery and configurable team presets. Do not tie portability to a particular Fable/Opus/DeepSeek release.

## 13. Implementation sequence and deliverables

Use independent work packages with clear write boundaries; principal owns interfaces, integration and critical implementation. Stages are dependency gates, not calendar promises. Do not build a polished frontend on fictitious telemetry. Do not start multiple incompatible implementations of the scheduler.

| Package | Scope / deliverable | Dependency | Suggested lead |
|---|---|---|---|
| DCC-00 | Preserve existing harness, inventory, dependency map, provider/auth spike, ADRs | Owner authorizes after current release | Opus + advisor |
| DCC-01 | Versioned contracts, project config, state schema/migrations, mock adapter | 00 | Opus |
| DCC-02 | Extract scheduler/worktree/retry/process broker, compatibility tests | 01 | Opus + worker |
| DCC-03 | Claude adapter, chat/resume, advisor status, auth and approval proof | 01 | Opus |
| DCC-04 | Kilo adapter, concurrent structured streaming, explicit session identity | 01 | DeepSeek, Opus review |
| DCC-05 | Policy enforcement, path isolation, budget/permission gates, fault tests | 01; integrate 02–04 | Opus + advisor |
| DCC-06 | Local API/event replay, read-only dashboard, agent inspector, logs | 01; use mock then real adapters | DeepSeek |
| DCC-07 | Owner chat, task board, approvals, controls, resource views | 03–06 | Independent UI/core workers |
| DCC-08 | Independent daemon lifecycle, resume/fallback principal, restart/IDE-off proof | 02–07 | Opus |
| DCC-09 | Multi-project portability, real workflow, fault injection, security and UX tour | 08 | Independent reviewer + workers |
| DCC-10 | Per-user package, upgrade/backup, docs, qualification, owner UAT | 09 | Opus + workers |

Milestone A: DCC-00–06, actual read-only visibility into a managed test harness; existing working operation remains intact. Milestone B: DCC-07–08, full owner control and standalone operation. Milestone C: DCC-09–10, reliable reusable product packaged for daily use. A prototype/demo of a milestone is not v1 completion.

### Working discipline

Maintain `AGENTS.md`, `CLAUDE.md`, `README.md`, architecture ADRs, current runtime state, live plan, acceptance matrix, version history and release evidence. Update documentation when contracts or behavior change. Assign the principal the difficult core tasks and delegate UI, adapters, tests and independent investigation in parallel where contracts permit. Use advisor at design decisions and repeated blockers, not as a rubber stamp. For every blocker: investigate → research public/authorized sources → reason → choose → implement → test → independently review → integrate. Continue independent authorized work while blocked; never hide the limitation.

## 14. Phase-zero discovery checklist (must be completed first)

No local repository was available to the author of this specification. Opus must inspect and reconcile actual code, not assume the following inventory is complete. The reported baseline includes a Python `orch` area, launch/supervisor scripts, queue/phase contracts, retry and heavy-job handling, native app lifecycle, and privacy guard rules. Some files may be outside the original repository. Locate only explicitly authorized paths.

1. Identify exact original source revision and all reusable scripts, licenses/dependencies, configuration, state, provider launch modes and external path references. Create a non-destructive snapshot with manifest. Do not export original project-specific source or sensitive transcripts to the new repo.
2. Map actual scheduler states, queue storage, worker sessions, callbacks, fallback principal, claims and race conditions. Distinguish observed tests from claims. Inspect logs only within authorized boundaries.
3. List hardcoded paths, model identifiers, build commands, environment variables, privacy wrappers, branch names and project-specific assumptions. Propose parameterized adapters/configuration. Identify dependencies that cannot be copied or need clean-room recreation.
4. Probe installed versions and actual provider capabilities/authentication route as in AUTH-1. Verify streaming event shape, tool approvals, child process ownership, resume, advisor support and cancellation on a toy repository. No provider changes, billing changes or install requiring admin.
5. Define canonical policy/command/event schemas and trust boundaries. Verify effective denial in interactive, headless, worker and subagent contexts. Do not infer permission parity from one shell test.
6. Produce a concrete implementation plan with tasks, dependencies, risks, decision records, tests and estimated critical path based on the real inventory. Consult advisor if available; report unresolved items. Then proceed autonomously inside approved scope.

## 15. Mandatory acceptance matrix

Use synthetic repos and dummy confidential canaries for initial end-to-end tests. For real projects, require authorized scope. A gate passes only with reproducible evidence on the stated version; mock tests cannot substitute for live provider gates.

| ID | Acceptance scenario | Required evidence |
|---|---|---|
| A01 | Fresh per-user setup | Installed app starts without admin; official tools detected; no existing config/project damaged |
| A02 | Provider route | AUTH-1 for actual allowed principal and worker; unavailable advisor/model shown accurately; no silent billing fallback |
| A03 | Standalone mission | Start from UI with Trae closed; principal receives objective, plans and personally commits meaningful code; worker implements independent task |
| A04 | Live visibility | Observe actual streamed principal/worker messages, tools, commands, changes and tests; correlate to run/session/task; unknown fields honest |
| A05 | Review loop | Worker submits; principal wakes; rejects a seeded defect; worker resumes correction; principal verifies and merges; dependent task then starts |
| A06 | Parallel safety | Four independent workers on isolated worktrees; overlapping scope blocked; no merge before dependency; heavy lock serializes intended jobs |
| A07 | UI closed | Close/reopen DCC while active tasks run; no process lost; replay catches up with no duplicate events |
| A08 | Recovery | Kill test UI/worker/supervisor at defined transition points; reconcile, recover or safely block; no duplicate dispatch or integration; dirty work preserved |
| A09 | Principal takeover | Simulate principal loss on synthetic mission; fallback resumes durable context; old principal fenced; actual follow-on review/integration proven |
| A10 | Retry/budget | Transient failures retry within cap; permanent failures block; offline/usage exhaustion shown; no new calls beyond enforced limits; unsupported cost unknown |
| A11 | Owner controls | Pause/drain/resume/cancel, queued owner message acknowledgement, scoped approval, emergency stop; correct states and owned-process cleanup |
| A12 | Process lifecycle | Blank native test launch detected; timeout/error cleanup; stale/live lock tests; unrelated app left running; no admin/elevation attempts |
| A13 | Project isolation | Two independent repos, differing policy/model/project roots; no cross-project session/log/chat/permission leakage; hostile path/junction/direct tool tests |
| A14 | Security | Unauthorized reads, secret handling, injected instructions, auth mismatch, shell/IPC misuse, unauthorized push/distribution and fake owner approval rejected |
| A15 | Evidence/release | Distinguish old vs current commit tests, build availability vs GO; approval tied to hash/destination and revoked after rebuild; export sanitized summary |
| A16 | Professional UI | Native screenshot and hands-on review of all screens, both themes and resolutions, keyboard/focus, loading/error states; no decorative fake activity |
| A17 | Performance/soak | Measured §11 targets; long logs; at least 8-hour actual multi-agent operation; no unexplained processes, lost events or queue deadlock |
| A18 | Install/upgrade | Per-user clean install, upgrade from prior test version, backup and migration, recovery, uninstall preserving user data by default; no admin |
| A19 | Portability | Register second independent project with different stack and commands; no source edits to harness or hardcoded original-project paths; IDE closed |
| A20 | Owner UAT | Owner uses actual product to start/steer/review a mission, inspect a worker, restart UI, switch projects, open IDE and approve a synthetic artifact |

Additional fault matrix: invalid provider model; expired login; rate limit; network disconnect mid-stream; malformed/partial/duplicated event; disk full; UI reload; cancellation during tool call; supervisor crash before/after spawn; crash during merge; stale PID reuse; background lock held by live process; corrupt/migration-incompatible database; untrusted project hook; unsupported advisor; unexpected provider CLI upgrade. For each, assert safe state, actionable UI, audit receipt, and no false success.

**Release rule:** v1 cannot be described as ready for daily autonomous use until all applicable gates pass, owner accepts the actual UX, and residual limitations are documented. If a provider route cannot be verified, clearly narrow the delivered functionality and seek owner approval; do not mark standalone capability complete. No shipping a demo as the final application.

## 16. Delivery package and documentation

Deliver a clean source repository, reproducible per-user build or portable package, configuration templates with no secrets, concise user guide, operator/recovery guide, provider/auth troubleshooting, security and data handling guide, versioned event/API contracts, migration/backup instructions, test/evidence index, known limitations and exact artifact checksums. Include a quick-start workflow for registering a project and launching a mission in under a few minutes once official providers are configured.

Demonstrate the final installed application with at least two synthetic projects. Show real agent activity and the full review loop. Provide a short screen recording or screenshots of actual UI states (sanitized), and the owner's direct hands-on walkthrough. Preserve the original harness as a rollback path until the new supervisor is proven. No employer code or test material in the delivery.

## 17. Owner decisions, assumptions and open questions

| Item | Proposed default / next action |
|---|---|
| Name | Development Command Center (working name; owner may rename) |
| Target | Personal local Windows single-user application, not SaaS |
| Stack | Tauri/React/TypeScript + existing Python harness + SQLite, subject to discovery proof |
| Default team | Opus principal + compatible Fable advisor + Kilo/DeepSeek workers; verify actual IDs and billing |
| UI language | English first; localization-ready |
| Provider integrations | Unmodified installed tools; no credential collection or unauthorized subscription reuse |
| Concurrency | Start conservative: four workers total and one heavy-job slot; tune using measured evidence |
| Project isolation | Independent policies, sessions, logs, worktrees and approval scope; no shared confidential context |
| Cross-project operation | Two projects proven; global resource coordination, independent principal authority |
| Original harness | Preserve, inspect and selectively extract after current product delivery; portability unverified |
| Costs | No new billing route, consent or external service without owner approval; verify observability |
| Reuse | Owner states personal tooling intent; isolate employer code/data and comply with actual applicable permissions |
| Schedule | No fixed build deadline until discovery; give evidence-based plan and critical path then |

## 18. Official references and verification requirements

Checked 3 December 2026. These references establish documented interfaces and constraints, not the capabilities of the installed versions or the user's account. Recheck at DCC-00 and before release; use actual version probes and authorized test runs. The architecture and acceptance requirements above are original design recommendations, not provider promises.

- **R1 — Claude Code programmatic execution:** https://code.claude.com/docs/en/headless — non-interactive execution, stream formats, session continuation and mode-specific behavior.
- **R2 — Claude Code advisor:** https://code.claude.com/docs/en/advisor — experimental advisor, configuration, context visibility, pairing and billing constraints.
- **R3 — Claude Code legal and compliance:** https://code.claude.com/docs/en/legal-and-compliance — unmodified binary, authentication, permitted integration and credential restrictions.
- **R4 — Claude Code CLI reference:** https://code.claude.com/docs/en/cli-reference — commands, explicit resume, auth status and installed-version flags.
- **R5 — Kilo CLI reference:** https://kilo.ai/docs/code-with-ai/platforms/cli-reference — headless run, structured output, models, sessions and server commands.
- **R6 — Kilo CLI overview:** https://kilo.ai/docs/code-with-ai/platforms/cli — configuration and runtime usage.
- **R7 — Kilo local runtime architecture:** https://kilo.ai/docs/contributing/architecture/cli-runtime — directory-scoped state, local server/event interfaces and shared runtime services.
- **R8 — Kilo sessions and sharing:** https://kilo.ai/docs/collaborate/sessions-sharing — session persistence and sharing boundaries.

---

## 19. Final implementation instruction

The owner wants to manage development as a director, not an intermediary transferring prompts between IDE tabs. Deliver the best practical product for that purpose: a transparent, independent, reusable, reliable development command center, backed by the proven autonomous team methodology.

Start with evidence. Preserve what works. Research the difficult parts. Design the contracts. Implement the hardest core yourself when appropriate, delegate independent packages, verify each one, integrate and test the complete product. Keep the owner informed with actual progress and only escalate decisions requiring owner authority. Do not confuse an attractive dashboard with operational capability. The finished product must demonstrate its real value by managing the development of another project from start to finish with the IDE closed.
