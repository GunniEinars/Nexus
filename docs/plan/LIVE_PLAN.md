# Live development plan

> **Current plan to "ready for daily use": [`READY_PLAN.md`](READY_PLAN.md)** (owner mandate READY, 2026-12-09). Status: [`STATUS_AUDIT_2026-12-09.md`](../status/STATUS_AUDIT_2026-12-09.md). The critical path there takes precedence over older rows below.


## Current plan (2026-12-07, owner mandate LEAD: principal-led end-to-end delivery)

**Target: NEXUS 1.0-RC, owner-local.** The owner directs goals from the desktop or the phone. NEXUS plans the work,
DeepSeek workers build it in isolated worktrees, the principal reviews it, and supervisor-owned gates integrate it.
The owner sees the evidence and controls autonomy, settings and spending. It runs safely on this workstation, with
no installer or distribution (C1).

### Streams and state

| Stream | Done (evidence) | Next |
|---|---|---|
| **Core loop** (goal → plan → workers → review → gate → merge) | Qualified (LQC, R1–R18 missions); merge gate supervisor-owned and candidate-bound (D115) | R19–R20 through the loop; principal-side gate adoption observed (R18A first gate) |
| **Runtime reliability** | Dedicated Python, keeper, network-aware retries, breaker (D99–D105); torn reads fixed (D109, D115) | No autostart after a reboot (the owner rebooted 16:55, services stayed down until 19:08): **owner decision** on a logon start (MORN: startup policies need authorization) |
| **Filesystem and privacy boundaries** | Path-boundary plugin in every NEXUS Kilo worker (D114); worktree validation (D118); worker lane entry point (D116) | R18A R2 `external_directory` allowlist (qualify first), R3 plugin hardening, R5 agy policy; **never** install NEXUS plugins or change permissions in the owner's global Kilo config: it is shared by every project of this Windows user (D151, KILOSCOPE: the global install and global `ask` of D122 interfered with another project and were reverted). NEXUS Kilo runs use an isolated config home and their own complete config |
| **Owner settings (SETUI)** | Allowance (D106); runtime settings registry, command and API (D117) | R20A desktop Operations and provider policy UI; R20B mobile; owner-authority keys (provider permissions) through an audited flow |
| **Providers and billing (BILLMODES)** | Policy model, guard admission, owner command, API (D113); R17A facts | Guard service command and a bounded free Groq qualification (**owner**: key and authorization); a DeepSeek balance read (`/user/balance`) in Connections |
| **Workspace** | Checkpoints create (D107); ACP live (D108/D111); RunsView | R19A resume, fork and worktree restore (backend), then commands, API and UI wiring (principal), then desktop UI |
| **Visual acceptance** | 2026-12-06 packages | 2026-12-07 package after R20 (owner: visual acceptance) |
| **Security review** | Addendum through D97 | Addendum D98–D118; independent review OP8 |

### H1: owner daily use first (owner, H1DIR / D136; 2026-12-08). Supersedes the D128 order below.

| Step | What | Who | State |
|---|---|---|---|
| H1.1 | Integrate R23A, R24A, R24B and R25A into canonical (gated); R22A after the owner's review package | canonical principal | In progress |
| H1.0 | "Pause all autonomy" switch (D139) | canonical principal | Next |
| H1.2 | Workers at Low by default, owner-project toolchain included (D138) | **Done (D150)**: qualified at Low (Python, vitest, Android offline build+test), containment evidence; Rust at Low and an OS boundary for adb remain | canonical principal (+ worker for tests) | After H1.0 |
| H1.3 | Project setup entirely in the app, Git first-class (D137) | principal (backend), worker (UI) | — |
| H1.4 | Owner approval: integration branch → local merge to main; owner Push | principal + worker | — |
| H1.5 + H1.7 | Stable built app with Start-menu shortcut; updates from the app | canonical principal | — |
| H1.6 | Qualification on a clone of AndroidControl, owner-driven from the app | owner (principal watches) | — |

Deferred until H1 is qualified: the phone route and Tailscale, PORTABLE, DeepSeek through the guard (H2).

### Delivery order to the release candidate (DECIDE8 / D128; superseded by H1 above)

| # | Step | State |
|---|---|---|
| 1 | R23 portability audit (DeepSeek) | Merged in dcc-auto (`436551f`); dcc-auto gate pending; then canonical |
| 2 | dcc-auto workers default to Low (restricted-workers) | Next (principal) |
| 3 | DeepSeek through the inference guard: guard service, per-run tokens, Kilo pointed at the guard, SSE streaming, binding caps, fail closed (D147, size L). Today no production path uses the guard and caps are not enforced on worker dispatch | After 2 |
| 4 | Cross-network phone route: research done (`docs/research/mobile/CROSS_NETWORK_RECOMMENDATION.md`), **owner approval**, then build | Awaiting owner |
| 5 | First-run checklist and tool detection (D127 #2, #3) | After 4 |
| 6 | RC qualification (refreshed ACCEPTANCE_MATRIX incl. cross-network row; D130 adapter freeze in force) | Last |

RC-blocking PORTABLE items (D127): #1 no machine paths, #4 keys/billing owner-only (done), #5 services in the app,
#2 checklist, #3 detection, #6 QR pairing across networks. Rules: no ungated commits in canonical (docs included);
scope acceptances recorded (D129); every report names the repository of each merge.

### Working rules (LEAD)

- **Delegation.** Workers (DeepSeek through dcc-auto) take every non-protected module, the UI and research. The
  principal takes the protected modules, wiring, security and integration.
- **Integration.** Through `dcc integrate` dry runs, then a candidate branch gated by pytest, tsc and vitest, then a
  fast-forward, then a runtime promotion.
- **Sync.** canonical → dcc-auto only while dcc-auto's principal is idle (a sync during its gate invalidates the gate,
  as observed 19:2x).
- **Owner decisions** are collected in each report and never assumed.

---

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
