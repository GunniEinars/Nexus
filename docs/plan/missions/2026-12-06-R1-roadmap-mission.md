Delegated mission R1 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST, "Persistent Autonomous Development and Roadmap Execution", 2026-12-06): engineering workspace, goal hierarchy and harness integration, first wave.

This mission is tracked by goal **G-R1-roadmap** (level mission) in this project. Its criteria are the merges of the tasks below, decided by the supervisor's evidence gate (D53). Goal continuation is enabled with guard rails: when nothing is in flight and criteria are unmet, the supervisor wakes you to continue.

## Overall objective

Advance NEXUS toward completion against the operational audit (`docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md`) and the security acceptance requirements (REQUIREMENTS SG/SD). The work must be integrated into the real desktop experience and qualified with evidence, not only unit-tested.

## Binding rules

- `AGENTS.md`.
- Never read any `state/logs/` folder.
- No new dependency without a recorded research note (POL2) and principal approval.
- Python stdlib only.
- Every control needs a test of the legitimate path (D26).

**Security boundaries** (THREAT_MODEL §6a, D78–D85). Do not touch:
- `orch.py`, `commands.py`, `store.py` (except as stated in R1B), `gateway.py`, `lowil.py`, `safeint.py`,
  `statelabels.py`, `broker.py`, `ownedjob.py`, `agentgit.py`, `agentpython.py`, `sigstore_min.py`, `host.py`;
- `docs/security/`;
- anything that weakens authentication, the profiles or the labels.

Previews and any execution of project code must stay behind an injectable launcher. The principal engineer wires them to Low-integrity execution (D81).

**Model defaults:** principal Opus 5.5 at Model default (Medium); workers DeepSeek Flash at Model default (High). No escalation, Fable disabled.

## Work packages (use exactly these task ids, so the goal gate can track them)

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R1A** | WS4 per-task previews: backend module | `src/command_center/previews.py` (new), `tests/test_previews.py` (new) | — |
| **R1B** | GL3 goal hierarchy: read API and desktop tree | `src/command_center/api.py`, `tests/test_api.py`, `apps/desktop/src/goals/*`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, matching tests | — |
| **R1C** | WS3 visual-regression harness | `tools/visual/` (new), `docs/operations/probes/visual_regression.py` (new), `tests/test_visual_regression.py` (new) | — |
| **R1D** | ACP (Agent Client Protocol) adapter, implementable without credentials | `docs/research/acp.md` (new), `src/command_center/acp.py` (new), `tests/test_acp.py` (new), `tests/stubs/stub_acp_agent.py` (new) | — |
| **R1E** | WS4 previews: API routes and desktop panel | `src/command_center/api.py`, `tests/test_api.py`, `apps/desktop/src/views/PreviewsPanel.tsx` (new) plus its test, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts` | R1A, R1B |

### R1A — previews backend

- A `PreviewManager` for per-task application previews.
- Previews are declared in owner config under `previews`: name → `argv` (list, no shell), `port_env` (env var name),
  `ready_path` (HTTP path), `timeout_s`.
- **Port allocation:** a free loopback port per task, never reused while live.
- **Lifecycle:** start, readiness check (loopback HTTP GET of `ready_path` within `timeout_s`), status, stop,
  teardown on task end.
- **Launcher:** injected (a callable that starts argv in a given cwd and env and returns a handle with `pid`, `poll`,
  `terminate`). The default launcher in tests is a stub. **No real process management here:** the principal engineer
  binds the launcher to the owned-job and Low execution path.
- Loopback only. Bounded status records.
- Tests: allocate, ready, timeout, stop, teardown, port collision, refusal of a non-loopback ready URL, and the
  legitimate path end to end with a stub HTTP server.

### R1B — goal hierarchy

- `GET /v1/projects/{id}/goals/tree`: goals nested by `parent_id` with level, state, criteria states and
  dependencies. Read-only, and bounded (at most 500 goals, depth at most 6).
- Desktop goals panel:
  - a collapsible tree view (level badges, state, criteria progress, dependencies, blocked reason);
  - GoalForm gains an optional parent selection, limited to valid higher levels and passed as `parent_id` in
    `goal_create`;
  - do not change the store schema.
- Tests: API (tree, bounds, unknown project) and vitest (tree rendering, parent selection, text-only rendering).

### R1C — visual-regression harness

- Uses the existing Edge-in-owned-job drivers (see `docs/operations/probes/*_drive.mjs`).
- Captures the desktop web build at fixed viewports and the mobile app at phone size into
  `tools/visual/baselines/<name>.png`.
- Compares new captures with a perceptual tolerance: stdlib PNG decoding plus per-pixel delta and a changed-pixel
  ratio threshold. Writes a diff image and a JSON report.
- `--update` refreshes baselines, explicitly.
- Tests: identical, tolerated noise and real change are distinguished (synthetic PNGs); a missing baseline is
  reported, not silently created.

### R1D — ACP adapter

- Research the Agent Client Protocol: the official specification and repository, JSON-RPC over stdio, sessions,
  prompt turns, tool-call and permission requests, cancellation.
- Record it in `docs/research/acp.md` with sources and versions, and state which installed harnesses on this host
  expose ACP (check `--help` only; **no installation, no login, no provider call**).
- Implement `acp.py`, a client that starts an ACP agent process through an injected launcher. It provides
  initialize, a session, a prompt turn with streamed updates mapped to NEXUS normalized events (see
  `normalize_kilo.py` for the target shape), permission requests answered by a policy callback (default deny),
  cancel, and bounded message sizes.
- Tests against `stub_acp_agent.py`.

### R1E — previews API and panel

- `POST /v1/projects/{id}/tasks/{task}/previews/{name}` to start (owner token), `DELETE` to stop, and `GET` for
  status. They delegate to R1A's manager, behind the same token and rate limits.
- Desktop: a Previews panel in the task inspector shows status and the loopback URL, with Start and Stop.
- Previews of untrusted code are started only through the configured launcher. **Do not open external network
  addresses.**

## Principal responsibilities (you, the dcc-auto principal)

- Register the five tasks with exact write scopes and dependencies.
- Review each diff against this mission and re-run the tests yourself (D8).
- Merge one at a time with the normal pause, merge, test and resume discipline.
- Record decisions in `architect-decisions.log`.
- Report blockers to `owner-decisions.md` with the exact question.

**The principal engineer (not you) owns:**
- binding previews to Low execution;
- integrating `acp.py` into harness selection;
- G17, G18, A08 crash injection, GL7 goal durability and the G20 audit;
- final qualification and promotion.

## Verification

- Full `python -m pytest` and `npx vitest run` green on the merged main.
- Each task's tests reproduced by you before merge.

## Stop conditions

- All five tasks MERGED: goal criteria satisfied, so the goal completes.
- The goal is blocked by the continuation guard (no measurable progress after 3 continuations, or the continuation
  limit reached).
- The owner pauses or stops the project.
- Any security boundary above would need to be crossed: stop that task and write an owner-decisions entry.

## Owner approval requirements

- None for this wave.
- Codex and Antigravity logins, the Pi probe (installs software) and paid routes stay **out of scope** until the owner
  authorizes them.
