# LIVE_PLAN history (to 2026-12-07)

Extracted from `docs/plan/LIVE_PLAN.md` (lines 66-163) on 2026-12-14; the previous plan, kept for history.


**Previous plan (2026-12-05, kept for history):** `docs/plan/NEXUS_ROADMAP.md` (phases F, W, R, G, U, H, V) together with the owner
mandates registered in `docs/product/MANDATES.md`. Status at this checkpoint:

| Area | State |
|---|---|
| W1 diff inspector, W3 visual feedback, W5 Connections/Team Builder | Done and natively checked |
| G1–G4 goals (evidence gate, verify commands, continuation, Chat/Plan/Goal modes, mobile goal controls) | Done; G5 (native Codex goals) waits for a Codex adapter and authorization |
| R1/R2 gateway + mobile app; D59 multi-host stages 1–2 | Done (loopback 17/17); R3–R5 real-device network path: owner (personal computer possible) |
| U2 local models: route, discovery, qualification harness | Done; Inkling 2 Mini qualification pending (owner idle + RAM) |
| H1 portability; H2 host panel | H1 done; host resource-policy editor in the UI next |
| Next | Inkling qualification when possible; ACP worker adapter (U1); hybrid local/cloud teams; F5 hardening; W4 previews; V1/V2 visual qualification; owner visual acceptance |

**Security track (owner mandates SEC/ISO), next in order:**
1. Live-state labelling: a migration and recovery procedure for `~\.dcc`, tested on a scratch data root first.
2. Capability broker (T2, CAPABILITY_BROKER.md): closes N1/N3/N4 together with the labels.
3. Principal at Low: Claude Code, agent-only Git copy, `CLAUDE_CONFIG_DIR`, principal review and tests at Low.
   It closes G23 (Git credentials) and G25 (the owner-only command refusals are cooperative at Medium), together
   with N1 for the principal.
4. Worker Low PATH should provide an interpreter.
5. Mount the mobile Re-pair notice.
6. Re-review package.

---


The product plan (`docs/product/...Build_Plan.md`) is the fixed vision; this file is the moving plan. Update it
when a package changes state. Evidence: `docs/operations/EVIDENCE.md`; gates: `docs/acceptance/ACCEPTANCE_MATRIX.md`.

## DCC-A0 — Operational Bootstrap (inserted before DCC-01; does not replace any package)

Goal: a verified, reusable activation mechanism so DCC coordinates real AI-assisted development (including its
own) before the desktop application exists. Status 2026-12-04:

| Item | State |
|---|---|
| Baseline reproduced and tagged | done (`baseline/extraction-cf7f226`, 49 passed) |
| Provider qualification (Kilo/DeepSeek, Claude headless, resume, concurrency, advisor availability) | done to the levels in PROVIDER_CAPABILITIES; cancellation and real network-failure recovery open |
| `dcc.py` activation: projects, snapshots, promotion, supervisor lifecycle | done (D16–D19) |
| Real activation on a disposable repository with review/correction loop | done (EVIDENCE R1) |
| Self-hosted run on the DCC repository | done (EVIDENCE R2; promoted runtime `3ec3bc0c0f3e`) |

## Critical path (reconciled against the extracted harness)

The harness already provides most of DCC-02 (scheduler, worktrees, retry, lanes) as files + CLI. The plan's
desktop UI (DCC-06/07) must consume real state and events, so the path runs through the contracts and the
event store first:

```
A0 (done/closing) -> 01 contracts + SQLite event store + project registry (from dcc.py)
                  -> 03 Claude adapter (stream-json normalizer, resume, advisor status)   } parallel after 01
                  -> 04 Kilo adapter (json normalizer, session export for model id)      }
                  -> 02' scheduler migration onto 01 state (compatibility layer over tasks.json)
                  -> 06 local API + event replay + read-only dashboard -> 07 controls -> 08 daemon lifecycle
```

## Status 2026-12-04 (end of Mission 02 session)

| Package | State |
|---|---|
| DCC-01 contracts, store, ingestion | done (Phase A, D20–D22); real R3/R4 logs ingested; re-derivation of history open |
| DCC-02 scheduler | operational on real providers; scopes/auth/launch-env gates (D25); Phase B (SQLite authority) open |
| DCC-03/04 adapters | normalizers real-verified; Claude cancel done; Kilo cancel blocked (owner); auth-route checks done |
| DCC-05 policy | privacy guard (existing), auth route, scopes; hostile-path/injection suite open |
| DCC-06 API + read-only desktop | done to a first operational level (API v1, Tauri app, 4 views, health bar) |
| DCC-07 owner controls in UI | not started (CLI controls exist) |
| DCC-08..10 | not started; no installer (not authorized) |

## Next eligible work

1. **DCC-07 command API** (principal): authenticated POST endpoints routed through the supervisor's single-writer
   path (pause/resume, mission/owner message, cancel-principal, cancel task) with idempotency keys and audit events;
   then UI controls (delegate views).
2. **Phase B (DCC-02′)**: scheduler state in SQLite with lease epochs as fencing tokens; `tasks.json` as export.
3. **Re-derivation**: versioned re-ingestion of raw logs into a new projection when normalizers change.
4. **Per-task wall-clock limit** and stall detection from event silence (R4 V2).
5. **Owner decisions** (see below) unblock Kilo cancellation and headless `npm` verification.

## Earlier queue (kept for history)

(dependency order)

1. **DCC-01a Event contract v1** (principal): versioned normalized event schema (plan §7) as JSON Schema +
   fixtures from the recorded probe shapes; a pure-Python normalizer for Kilo json lines and Claude stream-json.
   Freeze before delegating adapters.
2. **DCC-04a Kilo event normalizer** (worker, after 1): parse runner logs incrementally into normalized events
   with bounded buffers; unknown events preserved, never treated as success. Fixtures only — no live runs in tests.
3. **DCC-03a Claude event normalizer** (worker, after 1): same for architect `arch-logs/*.jsonl`.
4. **DCC-01b SQLite store** (principal): schema v1 (projects, tasks, runs, provider_sessions, events with
   monotonic `seq`), migrations, single writer = supervisor; import of existing file state.
5. **A0 follow-ups**: provider cancellation research (`claude --bg`/`stop`, `kilo serve` abort API) as an ADR;
   auth-route mismatch detection at launch (expected vs. actual `apiKeySource`/provider); task overlap
   footprint checks before dispatch.

## Owner decisions pending

See the report of 2026-12-04 (Fable advisor billing, Kilo route for "V4.1 Flash 1017", NOTICE/licence,
source-project name in history, Store Python vs. a user-space CPython).
