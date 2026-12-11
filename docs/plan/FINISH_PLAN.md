# Finish plan: from today to "ready"

Written 2026-12-10 for the owner, by the canonical principal. Sources:
- READY_PLAN (R1–R16, CP list, must-fix MF1–MF5);
- `docs/status/APP_AUDIT_2026-12-09.md`, `docs/status/NIGHT_2026-12-09.md`, `docs/plan/PRODUCT_VERDICT.md`;
- the owner's decisions D166–D168.

Sizes are estimates (S ≈ ½ day, M ≈ 1–2 days, L ≈ 3+ days of mixed principal and worker time). "P" means the principal
(protected modules, wiring, security, Rust, review); "W" means DeepSeek workers at Low. Night task ids (Nxx) refer to
the worker backlog in section 4.

## 1. "Ready" means

R1–R16 pass in the harness and in a real-provider run (CP8). The "leave the app" list (READY_PLAN §1) is empty. The CP9
owner trial is measured. The lead engineer can sign the CP11 statement.

## 2. Goals in order

| # | Goal | Acceptance (evidence) | Size | Depends | Who | Parallel |
|---|---|---|---|---|---|---|
| G1 | **Stronger review of merge, data and safety paths (must-fix FIRST).** The headless principal missed C3A's data-loss path and C12B's unmounted panel | (a) A review checklist injected into every principal review for tasks touching merge/git/file-deletion/security paths, with "show the test that fails without the change" required. (b) A `wiring` check: a new UI component must be reachable from `App` (whole-app test). (c) Mutation entries for each guard added. (d) Re-run on last night's two misses: both caught | M | — | P | with G2 |
| G2 | **Faster gating.** Last night's bottleneck was serial 13–15 min Low merge gates | Merge gates run **targeted tests** for the task's changed files (test selection N09) plus a smoke set; the **full** gate runs before promotion (Update NEXUS) and nightly. Measured: merge gate under 4 min for a single-module task; no loss of the full gate before deploy | M | N09 | P + W | with G1 |
| G3 | **CP3 review → approve/reject → merge → Push in the app (R2, R3, R13)** | Review panel with the diff (`@git-diff-view/react`), reject with a note to the principal, approve; merge `nexus/integration` → `main` through `integrate_flow` (never overwrites); Push with confirmation (GCM); conflicts when the owner changed `main` are shown in plain words with "let the principal update the integration branch". R2, R3, R13 pass in the harness | L | C3A (done), N01–N03 | P (wiring, merge, push) + W (UI) | — |
| G4 | **CP2 project setup in the app (R1, R1c)** | Register an existing repo, clone a URL, or create a brand-new project (R1CA engine; optional private GitHub repo through GCM, D168-6); build/test commands; integration branch; automatic principal on; Low toolchain detected and shown. R1 and R1c pass | L | R1CA, C2A (done), N04, N05 | P (security, GCM) + W (UI) | with G3 |
| G5 | **CP17 Claude accounts** | Account folders (D166 done) shown with sign-in state; one-click switch (global, per-project default, per-mission override); the active account shown in the header and on cost records; usage per account from Claude's own `rate_limit_event` windows | M | D166 | P + W (UI N07) | with G3/G4 |
| G6 | **CP15 long-run reliability (R11, R14, R15)** | Process-aware stall detection (CPU activity of the worker's job, N10) with an owner alert and a cancel/retry; sleep and network loss detected and parked with a reason (N11); limits resume (D159 done); budgets that bind per goal (N12) | M | C15A (done), N10–N12 | P (wiring) + W | yes |
| G7 | **CP12 cost and balance** | Per-mission cost (usage report done; Claude running totals fixed); DeepSeek balance in Connections (principal-side key use, N08 UI) | S–M | — | P + W | yes |
| G8 | **R16 overnight goal with a morning report** | A goal set in the app runs unattended for hours; the morning report (N06) lists done/rejected/parked with reasons and cost; R16 passes in the harness and once for real | M | G1–G7 | P + W | last |
| G9 | **Honest UI and audit remainder** | Humanized raw values, grouped restart churn, archived projects hidden with a "show archived" toggle, Kilo path warning, host discovery refresh (N13–N15) | S | — | W | yes |
| G10 | **Known-flaky tests fixed (D167)** | `test_merge_gate::…wakes_the_principal` deterministic under load (N16); label removed | S | — | W + P | yes |
| G11 | **CP13 Android signing, CP8 real-provider run, CP9 trial, CP11 decision** | As READY_PLAN | M + owner time | G1–G10 | P + owner | end |

## 3. Critical path and dates (estimates)

G1 + G2 (tonight and tomorrow) → G3 and G4 in parallel (2–3 days) → G5–G7 alongside → G8 (1–2 days) → G11.
- **Thin slice usable on the owner's own projects** (G3 + G4): about **Mon 15 Dec**.
- **"Ready" (CP11):** about **Fri 19 Dec**, range 17–23 Dec.

## 4. Tonight's worker backlog (registered on HOLD until "GO")

The principal defines every contract (API shape and Bridge method) in `apps/desktop/src/api/bridge.ts` before GO, so
frontend tasks write only their own folders.

| Id | Title | Size | Write scope | Depends |
|---|---|---|---|---|
| N01 | Review panel: diff view, approve, reject with a note | M | `apps/desktop/src/review2/**` | contracts, `@git-diff-view/react` |
| N02 | Merge-to-main panel: ahead/behind, conflicts in plain words, Merge, Push with confirmation | M | `apps/desktop/src/merge/**` | contracts |
| N03 | Conflict guidance view (R13): what changed on `main`, options | S | `apps/desktop/src/merge/conflict/**` | N02 |
| N04 | Project setup wizard: existing repo / clone URL / brand-new (+ private GitHub repo option) | M | `apps/desktop/src/setup/**` | contracts |
| N05 | Git state card on Projects | S | `apps/desktop/src/projects/gitcard/**` | contracts |
| N06 | Morning report generator (read-only store queries) | M | `src/command_center/morning_report.py`, `tests/test_morning_report.py` | — |
| N07 | Claude accounts panel: sign-in state, 5-hour/weekly usage per account, switch control | S | `apps/desktop/src/accounts/**` | contracts |
| N08 | DeepSeek balance row in Connections | S | `apps/desktop/src/connections/balance/**` | contracts |
| N09 | Test selection: changed files → targeted pytest/vitest sets | M | `src/command_center/test_select.py`, `tests/test_test_select.py` | — |
| N10 | Process activity sampler (CPU time of a job's processes) | S | `src/command_center/proc_activity.py`, `tests/test_proc_activity.py` | — |
| N11 | Sleep and network-loss detection (wall-clock gaps, reachability) | S | `src/command_center/host_events.py`, `tests/test_host_events.py` | — |
| N12 | Budgets that bind (activations, worker hours, spend per goal) | S | `src/command_center/budget.py`, `tests/test_budget.py` | — |
| N13 | Humanize raw values (timestamps, cost labels, long model ids) | S | `apps/desktop/src/shell/humanize*.ts`, `apps/desktop/src/views/RunInspector*.tsx` | — |
| N14 | Group restart churn in Activity into one "Runtime updated" row | S | `apps/desktop/src/activity/**` | — |
| N15 | Liveness panel ("right now": working / quiet / waiting / parked / stalled, with reasons) | S | `apps/desktop/src/liveness/**` | contracts |
| N16 | Make the known-flaky merge-gate test deterministic | S | `tests/test_merge_gate.py` | — |

Ordering for GO: N06, N09, N10 first (backend, no contracts), then N01, N02, N04, N05, N07, N08, N11, N12, N15, N13,
N14, N16, N03.

## Addendum 2026-12-11 (Fri): dates corrected

14 Dec 2026 is a **Monday**: §3's "Mon 15 Dec" is **Tue 15 Dec** and "Fri 19 Dec" is **Sat 19 Dec** (weekday errors;
the original text is left as written). The estimates move behind the weekly Claude reset (Mon 14 Dec 09:00 UTC); see
the addendum to `docs/status/NIGHT_2026-12-10.md` and `docs/plan/APP_VISION_GAP.md`, which supersedes them.
