# Mission 04 — maturity reconciliation and sequence (2026-12-04)

Baseline: `main` `8dd3811`, runtime `3d5eb05c793b`, schema v3. Governing: product plan, UX mandate, D1–D39.

## 1. Maturity by package (honest levels: REAL = real providers, SYN = stubs/fixtures, OPEN)

| Pkg | Implemented and REAL | SYN only | Missing for daily use |
|---|---|---|---|
| 01 state | SQLite authority, commands, events, re-derivation (real data) | migrations v1→v3 tested | backup retention policy, export |
| 02 scheduler | dispatch, deps, scopes, owned jobs, stall/timeout | emergency stop, drain | per-project resource budgets, cross-project slots |
| 03 principal | headless run/resume/interrupt, desktop conversation, live ingest | — | new-session control, token streaming, attachments, approvals UI |
| 04 workers | Kilo runs, sessions, concurrency, real cancellation | stall/timeout | test receipts from workers |
| 05 policy | auth route, scopes, privacy guard, role guards | — | authorized roots for projects, security review |
| 06 API/UI | read API, commands, conversation, Signal views | V01 gate | diff/spec endpoints, palette, per-task cancel, search, window persistence |
| 07 controls | pause/resume/cancel/message from desktop | emergency/drain/stop | approvals, priority UI |
| 08 lifecycle | desktop-started supervisor, handover mid-run | recovery tests | Trae-closed run (owner), desktop close/reopen during a run |
| 09 multi-project | 3 projects registered via CLI | — | onboarding from the desktop, archive, isolation proof, R6 |

## 2. Dependency graph for this mission

```
contracts (me): diff + spec endpoints, test receipts, new principal session, project init/archive via launcher,
                provider readiness, authorized roots
   ├─► R7 (DCC develops DCC, DeepSeek workers): command palette, per-task cancel + priority UI, diff/spec inspector,
   │    code highlighting, test results in Quality, contrast/large-history checks
   ├─► Projects onboarding UI (me) ─► R6 independent project through the native app ─► isolation audit
   └─► security review (independent reviewers) ─► fixes ─► recovery qualification (desktop close/reopen, restart)
```
Visual maturation runs alongside: every merged view is reviewed natively; defects are product defects.

## 3. Multi-project behaviour (decision D40)
Each project has its own supervisor, database, principal session, worktrees and prompts; nothing is shared but the
promoted runtime code. Several supervisors may run at once; a global cap on concurrent workers across projects is
enforced through a shared lane file under the data root (no new infrastructure). Removing a project from DCC
archives its registry entry only; repositories, branches, worktrees and evidence are never deleted by DCC.
