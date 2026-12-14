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

---

Older history: `docs/archive/plans/LIVE_PLAN_HISTORY_TO_2026-12-07.md` (archived 2026-12-14, nothing deleted).
