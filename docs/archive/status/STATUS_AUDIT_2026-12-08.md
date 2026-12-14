# NEXUS status audit, 2026-12-08

Owner request: "FULL STATUS AUDIT AND PATH TO DAILY USE" (2026-12-08), recorded as owner mandate AUDIT1.

**Conditions.**
- Written during a freeze: no code changes and no new missions by the canonical principal.
- Measured on canonical `9e19e9b` and promoted runtime `cc6d0ac2077c`, with the dcc-auto state as of 08:10 UTC.

**Status classes (owner's definitions):**
- **QUALIFIED**: real providers, real project, end to end.
- **E2E-SYNTH**: end to end with stubs or synthetic data.
- **IMPLEMENTED**: code and unit tests, never run end to end.
- **PARTIAL**, **BROKEN/FLAKY**, **DESIGNED**, **NOT STARTED**, **DEFERRED**.
- **STALE EVIDENCE**: the code changed after the cited run, so it is not counted as qualified.
- "Real project" in the evidence below means dcc-auto (NEXUS itself) or nexus-r6-units, a synthetic repository. **No
  owner project has ever been used.**

## 0. Sign-in check (D125): PASSED

| Time (UTC) | Event | Source |
|---|---|---|
| 07:50:43 | OS boot | `Win32_OperatingSystem.LastBootUpTime` |
| 07:51:07 | Owner sign-in | Winlogon 7001 |
| 07:51:08 | explorer.exe started | process table |
| 07:55:13 | `pythonw.exe "C:\Users\goe\.dcc\bin\dcc.py" keeper run`, pid 19680, **parent explorer.exe** (pid 9452) | The Startup-folder shortcut; the principal only ever starts `python.exe` |
| 07:55:14 | keeper pid 16468 (`pythonw.exe`), child of 19680 | keeper.log `started … pythonw.exe` |
| 07:55:18 | dcc-auto supervisor pid 12324 | keeper.log 07:55:52 `restarted` (logged after readiness) |
| 07:55:53 | nexus-r6-units supervisor pid 12664 | keeper.log 07:55:57 `restarted` |
| 07:55:58 | local API pid 22496 | keeper.log 07:55:58 `restarted` |

- The owner observed no console windows, no flashes and no focus stealing.
- Windows ran the Startup item about 4 min after sign-in; that delay is Windows' Startup-folder behaviour.
- The idle supervisors of `dcc`, `nexus-m1-qual` and `toy-calc` were correctly **not** restarted: each has a STOP
  file from an earlier intentional stop.
- **Defect (cosmetic):** the keeper's status reports those stopped supervisors as `ok`.

## A. Executive summary

- **Can the owner use NEXUS today to build a feature in their own project? Only with the principal's (Opus) help.**
  - The core loop works: mission → headless principal plans → DeepSeek workers build in worktrees → review → merge.
    It ran end to end on a non-NEXUS repository through the native app once (R6, 2026-12-04, synthetic repository),
    and continuously on NEXUS itself (131 merged tasks).
  - That R6 run was driven by the principal through the app, needed configuration edits outside the app, and is
    STALE EVIDENCE after four days of changes.
  - Workers still run at **Medium integrity**, able to read and decrypt anything the owner can (N1).
  - The desktop app exists only as a locally built release binary.
- **The three biggest gaps to daily use:**
  1. **Onboarding and running a new owner project from the app alone** has not been qualified since R6.
     Registration does not set principal autonomy or the worker harness; R6 needed manual configuration.
  2. **Safety for real projects.** Workers are Medium by default (N1: the credential store and the profile are
     readable). The fix is LIVE_PLAN steps 2–3.
  3. **Merges land directly on the project's base branch** under the principal's review only. There is no owner
     "approve before merge into my repository" step and no tested flow for the owner's own remote or push
     conventions.

## B. Capability inventory

Evidence references are EVIDENCE.md headings, with dates. "App alone" means usable from the desktop app without a
terminal or the canonical principal.

| Area | Capability | Status | Evidence | App alone? | Gap to done |
|---|---|---|---|---|---|
| Supervisor and dispatch | Tick loop, worktrees, lanes, retries, global cap, write-scope serialization | QUALIFIED | "LEAD … 2026-12-07"; "DECIDE8 execution 2026-12-08" (dcc-auto R19–R25 dispatched live) | Yes, start and stop from Projects | — |
| Supervisor | Network-aware retries, principal breaker (D105) | IMPLEMENTED | unit tests only; no live network failure since | — | Live network-drop qualification |
| Principal (headless) | Event-driven activations; plans, reviews, merges | QUALIFIED | "LEAD …" and "DECIDE8 execution" (dcc-auto principal merged R18A–R25A through gates) | Yes; works by itself | Allowance and cost visibility |
| Principal (interactive) | Owner chat, plan mode, goal form in the Principal view | PARTIAL | "R6 … 2026-12-04" (mission sent from the app; STALE); "DECIDE9 …" (view renders; first load ~20 s, fix R25A in dcc-auto only) | Yes, slow | Integrate R25A |
| Principal | Supervisor-owned merge gate (D115) | QUALIFIED | "LEAD …" (first live gate; invalidated then passed) | Automatic | — |
| Workers: Kilo/DeepSeek | Mode0 (Medium) workers | QUALIFIED | "DECIDE8 execution", "D119 qualification 2026-12-07" | Automatic | Default to Low (D128 step 2) |
| Workers: Kilo/DeepSeek at Low | restricted-workers clone, broker, dedicated Python | QUALIFIED on the synthetic toy project only; **STALE EVIDENCE** | "Dedicated runtime in real Low workers (Q5, Q6) 2026-12-06" | — | No Node and no `node_modules` link in the Low clone; not run on NEXUS or an owner project |
| Workers: Kilo ACP transport | Live ACP session, resume | QUALIFIED; **STALE EVIDENCE** | "Midday 2026-12-07: ACP live qualification" (QACP1) | — | Re-run after the R15A coalescing and the D134 changes |
| Workers: Claude Code | As principal only (frozen, D130) | QUALIFIED as principal | as above | — | As a worker: DEFERRED |
| Groq via the guard | Guard library: free-only admission, attribution, audit | **Correction (D147):** no production route uses the guard. Tests with a mock upstream, plus one real request made by the principal calling the guard in-process (2026-12-07 23:19, D123); no worker or NEXUS route | D123, D147 | No; no guard service exists | Guard service, per-run tokens, a real worker route (D147 step 3) |
| Review and merge | Scope check (D102, D129, D131) | QUALIFIED for canonical integration | "DECIDE9: merge-check audit" | No; `dcc integrate` is a principal CLI | — |
| Review | Diff, Files and checkpoints in Runs & review | E2E-SYNTH (real data, read-only) | "DECIDE9" visual checkpoint 64/64 | Yes | Owner "approve or reject" from the diff (A05) |
| Integration into canonical | dcc-auto → canonical, gated | QUALIFIED (principal procedure) | "DECIDE8 execution" | No; principal and terminal | Only relevant to NEXUS-on-NEXUS |
| Goals engine | Goals, criteria, evidence gate, continuation | QUALIFIED; **STALE EVIDENCE** | "Real goal completed through the evidence gate 2026-12-05"; "Guarded goal continuation 2026-12-06" | Partly: goal form in the app | Re-qualify |
| Chat, Plan and Goal modes | Plan hold and approval (D66) | QUALIFIED; **STALE EVIDENCE** | "Operational qualifications 2026-12-05 (LQC)" | Yes | Re-check |
| Desktop views | 14 sections (Mission Control, Principal, Team, Activity, Usage, Plan, Runs & review, Visual feedback, Quality, Terminal, Projects, Connections, Team Builder, Settings) | E2E-SYNTH: render on real data, read-only driver | "DECIDE9": 64/64 checks, 26 screens | Yes | Owner visual sign-off (A20, V14); 20 s Principal load |
| Desktop | Settings → runtime settings and provider policy (R20A); keys and services (R22A) | IMPLEMENTED (vitest) | merged in **dcc-auto** only (R20A in canonical; R22A not) | Will be | Integrate R22A; native check |
| Desktop app delivery | Release binary built by hand (`cargo build --release`) | PARTIAL | — | No: built and launched from the repository | Start-menu shortcut (no installer, C1) |
| Mobile app | PWA through the gateway; pairing, signed requests, host proof, ES256 pinning | E2E-SYNTH on loopback (headless browser "phone") | "Mobile gateway re-qualification … 18/18 2026-12-06" | Pairing from the app: yes | Real phone (MB5) |
| Mobile settings and operations screens (R20B) | Runtime settings, provider policy read-only | IMPLEMENTED (vitest) | in canonical since `bc6468d` | — | Native and phone check |
| Cross-network route | Tailscale Personal (D132), drift check (D133) | IMPLEMENTED (drift check, CLI deny); route DESIGNED | `tests/test_tailnet.py` | No | Owner install; fixed port, outbox, QR, real-phone test (D126) |
| Local API | Loopback, token, read endpoints, command inbox | QUALIFIED | used live by the app in every checkpoint | Start and restart from the app | — |
| Privacy guard | content-free guard (Formatting project's copy for Kilo; NEXUS rules for the principal) | QUALIFIED (live refusals observed) | "RGSEARCH 2026-12-07" | Automatic | The owner's global guard is maintained in the Formatting project |
| Boundary plugin | Path boundary (D114), external-directory allowlist (D119), tailscale deny (D133) | QUALIFIED for D119 | "D119 qualification 2026-12-07" | Automatic | Shell commands bypass it (in-process guard) |
| Security modes | mode0 / restricted-workers | PARTIAL | Q5/Q6 (2026-12-06) | No | Low by default (step 2) |
| Capability broker | Heavy lane, report verbs for Low workers | QUALIFIED; **STALE EVIDENCE** | "Real Low worker using the capability broker (Q4) 2026-12-05" | — | Re-run with Low by default |
| Owner settings (SETUI) | Registry, command, API (D117) | E2E-SYNTH plus one live command | "D119 qualification" (`qext1-on` live) | Desktop UI in canonical (R20A) | Owner-authority keys still file-only |
| Billing modes (BILLMODES) | Policy, owner command, API (D113); admission inside the guard | **Correction (D147):** IMPLEMENTED in the guard only. Caps are **not enforced on worker dispatch**: DeepSeek workers get the key and call DeepSeek directly. **Current control (D148): the owner-managed prepaid DeepSeek balance** (requests stop at zero until a top-up); out of credit parks tasks, holds DeepSeek dispatch and alerts the owner | D113, D123, D147 | UI in canonical (R20A) | Caps on worker requests need D147 step 3 |
| Keys and services (APPCTL) | Key store from the app, injection per route, keeper and sign-in controls (D123) | IMPLEMENTED (tests); the sign-in start is QUALIFIED by §0 | §0 above; D123 | Screens R22A in dcc-auto only | Integrate R22A; native check |
| SILENT (no windows) | Hidden consoles, windowless sign-in | QUALIFIED | "SILENT … clean 30-minute observation 2026-12-06"; §0 | — | — |
| PORTABLE | No machine paths; first-run checklist; tool detection | DESIGNED (D124, D127); audit R23A done in dcc-auto | `docs/research/PORTABILITY_AUDIT.md` (dcc-auto) | No | Six RC items (D127) |
| New non-NEXUS project | Register from the app (wizard), start supervisor, send a mission | QUALIFIED once; **STALE EVIDENCE** (needed manual configuration) | "R6 … 2026-12-04" | Partly | Wizard sets autonomy and harness; re-qualify on an owner project |
| Recovery | Keeper restarts, crash-injection suite, exactly-once events (D120) | QUALIFIED (keeper §0; crash recovery "MXCOMNI/CONSOL … recovery qualified 2026-12-07") | as cited | Automatic | Keeper status label |
| Snapshots and promotion | Immutable runtime, test-gated promotion, rollback | QUALIFIED (rollback "Attribution … real runtime rollback 2026-12-05", STALE) | — | **No: terminal only, principal** | An app action (D124 #5) |
| Observability | Activity, Runs, Quality, Usage views; event store | E2E-SYNTH (real data) | checkpoints | Yes | — |
| Cost tracking | Tokens per run, task, provider; reported cost | PARTIAL | Usage view; numbers §I | Yes | Claude cost is a cumulative CLI estimate (not spend); DeepSeek is provider-reported but not reconciled |
| Codex, Antigravity, local models, OmniRoute, Pi | Adapters | DEFERRED (D130) | — | — | After 1.0 |
| Installer and distribution | — | DEFERRED (C1, not authorized) | — | — | — |

## C. Owner workflow walkthrough (an owner Git project, not NEXUS)

| Step | How it is done today | Status | Needs the principal or a terminal? | Missing |
|---|---|---|---|---|
| 1. Register the project | Projects → Register (wizard: validate, then register; D42) | QUALIFIED once (R6); STALE | No for registration | Harness and model linking per host; autonomy settings |
| 2. Configure | Team Builder (models, effort, capacity); Settings (runtime settings R20A); the principal's autonomy (allowed tools, turns, `auto_architect`) and the worker command path live in `command_center.json` | PARTIAL | **Yes**: autonomy and the worker command need file edits | Autonomy in the wizard; detected Kilo link (D127 #3) |
| 3. Start | Project card → Start supervisor; API start from the app | QUALIFIED | No | — |
| 4. Write the mission or goal | Principal view: Chat, Plan or Goal | QUALIFIED (R6 mission; goal form); STALE | No | Re-check |
| 5. Plan | Headless principal plans tasks; Plan mode holds them for approval (D66) | QUALIFIED (LQC 2026-12-05); STALE | No | — |
| 6. Workers | DeepSeek via Kilo, Medium | QUALIFIED | No | Low by default; Node at Low |
| 7. Watch progress | Mission Control, Team, Activity, Runs, Usage | E2E-SYNTH | No | Principal view first load |
| 8. Review the diff | Runs & review: Changes and Files tabs | E2E-SYNTH | No (read) | An owner decision tied to the diff (A05) |
| 9. Approve | The principal reviews and merges; the owner can send instructions | PARTIAL | — | No owner approval gate before merge into the owner's repository |
| 10. Merge into the project | The principal merges into the project's base branch in its checkout, gated by the supervisor merge gate | QUALIFIED on NEXUS and R6 | No | Merge target choice (base branch or an integration branch) |
| 11. Owner pushes | Owner's own git | — | Owner's terminal or IDE | — |

**Has NEXUS ever done a mission on a project other than itself and the small test project?**
- **No.** The only non-NEXUS work was:
  - R6 (nexus-r6-units, a synthetic repository, 2026-12-04, "R6 … verified here");
  - toy-calc and nexus-m1-qual (scratch qualification projects);
  - QEXT1 and QEXT2 on nexus-r6-units (2026-12-07).
- No owner project has been registered.

## D. Broken, flaky or fragile

- **Principal view first load about 20 s.** The fix (R25A) is merged in dcc-auto, not in canonical, because of the
  audit freeze.
- **Keeper status says `ok` for intentionally stopped supervisors** (§0).
- **Deployment is a manual principal CLI procedure:** commit → snapshot → promote → restart.
  - Snapshot ids were typed by hand twice today; both failed safely.
  - One path-like id was written into `current.json` and repaired (D135).
  - No app action exists.
- **Load-sensitive tests.** The full pytest run takes 12–16 min under load. Recent flakes, all fixed:
  - `test_goals` cancel window;
  - the `architect.lease` sharing violation (D115);
  - the crash-injection dispatched event (D120);
  - the shortcut held by the scanner (`2f2fc52`).

  Unknown whether others remain.
- **canonical and dcc-auto diverge** by R22A, R23A, R24A, R24B and R25A, all merged and gated in dcc-auto only.
- **Low workers cannot run desktop (Node) tests:** no `node_modules` link and no Node on the Low PATH (step 2
  blocker).
- **R6 open items, status unknown since:** principal run records without `ended_utc` and `exit_code`.
- **Autonomous principal during freezes.** The dcc-auto principal created and ran R24B (03:01–03:25 UTC) on its own
  after R25A. The canonical principal had told the owner "nothing queued" moments earlier. It is idle now.
- **The desktop app is a hand-built release binary**, rebuilt with `cargo build --release` for every visual
  checkpoint.
- **The owner's global Kilo guard plugin is maintained in the Formatting project.** NEXUS's boundary copy in
  `~/.config/kilo/plugin` was removed on 2026-12-09 (D151, KILOSCOPE): NEXUS never installs anything in the
  global Kilo config; its workers run with an isolated config home.

## E. Open findings and risks

- **N1 (open, high for real projects).** Same-user Medium processes, including the principal and mode0 workers, can
  read and DPAPI-decrypt the credential store. The DeepSeek key is in the worker environment by design. Fix: D128
  steps 2–3.
- **Shell bypass.** In-process guards (the path-boundary plugin, `external_directory`, the privacy rules) do not stop
  an obfuscated shell command. OS containment is Low workers.
- **R18A open recommendations:** R3 (non-protected external paths), R6 (principal `--add-dir` breadth).
- **Not done:** the independent security review (OP8); review question 26 (asymmetric device keys) before the
  mobile route goes live.
- **Tailscale route** (D133 residuals): the policy file and port mapping are owner-verified only; the drift window is
  5 min.
- **Stale docs:**
  - `docs/acceptance/ACCEPTANCE_MATRIX.md` in canonical (the R24A and R24B refresh is in dcc-auto only);
  - `docs/CURRENT_STATE.md` and `docs/product/IMPLEMENTATION_BASELINE.md`, last reconciled 2026-12-05 or earlier.
    Unknown how far they lag.
- **Technical debt:** `orch.py` is very large (protected); the event store and `tasks.json` dual authority.
- **Single points of failure:**
  - one workstation;
  - the principal is Claude Code on the owner's subscription (no fallback);
  - workers depend on one provider (DeepSeek prepaid);
  - the keeper has no watchdog besides the supervisors restarting it;
  - the global Kilo configuration is shared with the owner's own sessions.

## F. Waiting on the owner (most unblocking first)

1. **Decide H1 and its order** (§G and §H). It decides what comes next.
2. **Decide where merges into owner projects should land:** the base branch, as today, or an integration branch with
   an owner approve step.
3. **Pick a first owner project to qualify H1 on** (personal, non-corporate). Can be a copy.
4. **Tailscale install** (`docs/operations/TAILSCALE_OWNER_SETUP.md`). Needed for the cross-network route.
5. **Visual sign-off** after R25A is integrated.
6. **Independent security reviewer** (OP8), a second Windows computer (HO2), a real phone on another network (MB5),
   high-DPI check (V06).
7. **Installer and distribution authorization (C1)**: only for H2 and beyond.

## G. What is left: two horizons

### H1: owner daily use (the smallest set; proposed **before** the 1.0-RC work)

| # | What | Status today | Size (estimate) | Depends on | Who |
|---|---|---|---|---|---|
| H1.1 | Integrate R22A, R23A, R24A, R24B and R25A into canonical; deploy | done in dcc-auto | S (≤1 mission) | freeze lifted | Principal |
| H1.2 | Low workers by default, including Node and `node_modules` in the Low clone | **Done 2026-12-08 (D150)**: QUALIFIED at Low (Q-PY, Q-VT, Q-AC); open: Rust at Low, an OS boundary for adb | M |
| H1.3 | Owner-project onboarding from the app: the wizard sets principal autonomy, the worker harness link (detected) and the merge target | PARTIAL | M | H1.2 | Principal (backend), worker (UI) |
| H1.4 | Owner approval before merge into an owner project (diff → approve or reject in the app), merge to a chosen branch | NOT STARTED | M | H1.3 | Principal and worker |
| H1.5 | Desktop launch without the repository: a Start-menu shortcut to a stable built copy (no installer) | NOT STARTED | S | — | Principal |
| H1.6 | **Qualification on one owner project:** register → mission → workers at Low → review → approve → merge → owner push, from the app alone | NOT STARTED | M | H1.2–H1.5 | Owner and principal |
| H1.7 | Deployment as an app action (promote and restart), or at least no hand-typed ids | PARTIAL | S–M | — | Principal |

DeepSeek through the guard (D128 step 3) is **not** in H1 unless the owner wants N1 closed for keys before daily
use. Low workers (H1.2) already stop Low workers reading the store (G21 labels); the remaining exposure is the key in
the worker's own environment.

### H2: 1.0-RC

The D127 blockers:
- #1 no machine paths: PARTIAL; R23A lists the gaps; M–L;
- #2 first-run checklist: NOT STARTED; M;
- #3 tool detection: PARTIAL (host discovery D59); M;
- #4 keys and billing owner-only: done;
- #5 services in the app: PARTIAL (D123 and R22A; promotion not yet in the app); S–M;
- #6 QR pairing across networks: DESIGNED and IMPLEMENTED in part (D132, D133); L.

Plus:
- D128 step 3, DeepSeek through the guard: M;
- the acceptance matrix A01–A21 and V01–V14, using the refreshed matrix in dcc-auto (R24A, R24B) once integrated;
- independent review (OP8);
- the adapter freeze is already in force (D130).

### Proposed sequence and interleave with D128

- **H1:** H1.1 → H1.2 (which is D128 step 2, unchanged) → H1.5 → H1.3 → H1.4 → H1.7 → **H1.6 qualification**.
- **H2, after H1.6:** D128 step 3 (guard) → D127 #1, #3 → #2 → #5 remainder → the mobile route build (#6, needs the
  owner's install) → RC qualification.
- **Change to D128:** the mobile route (step 4) moves **after** H1, because daily use on the desktop does not need
  it.

## H. Recommendations

- **Put H1 before mobile and PORTABLE.** The product's value to the owner starts when an owner project can be built
  from the app. Cross-network mobile is valuable, but it is the largest RC item and not needed to start daily use.
- **Treat merges into owner projects differently from NEXUS-on-NEXUS.** Default to an integration branch plus owner
  approval (H1.4). Autonomous merge into `main` is acceptable for NEXUS's own development, not yet for owner code.
- **Freeze control.** An autonomous principal can create missions on its own (R24B). Recommendation: a freeze should
  set `auto_architect: false` or pause dispatch through the owner's app. This is an owner decision.
- **Cut or defer:** keep Codex, Antigravity, local models, OmniRoute and Pi deferred (D130). Defer the full
  first-run wizard beyond the checklist (already D127).
- **Questions for the owner:**
  1. Is H1 the right next horizon, before mobile?
  2. Merge target for owner projects: base branch or an integration branch with approval?
  3. Is Medium acceptable for personal projects during H1, or is Low required first (recommended: Low first)?
  4. Which project for H1.6?
  5. Should freezes switch the autonomous principal off?

## I. Measured numbers (measured only)

- **Tests** at canonical `9e19e9b`, run during this audit:

  | Suite | Result | Exit |
  |---|---|---|
  | `python -m pytest` | 1861 passed | 0 |
  | `tsc --noEmit` | — | 0 |
  | `vitest run` | 1014 passed, 1 skipped | 0 |
  | `cargo test` | 15 passed | 0 |

  At its last promotion, the promoted runtime `cc6d0ac2077c` passed 1773 with 16 skipped. Snapshots omit `tools/`
  and repository-only tests.
- **Decisions:** D1–D135, 135 numbered entries.
- **Tasks (dcc-auto `tasks.json`):** 134 tasks, of which 131 merged and 3 cancelled.
  - 19 needed more than one attempt.
  - 13 have a REJECTED or CONTINUE transition in their history (rework).
- **Other projects:**
  - nexus-r6-units: 11 tasks (5 merged, 4 accepted, 2 cancelled);
  - toy-calc: 2 merged;
  - dcc: 3 (2 merged, 1 parked);
  - nexus-m1-qual: 6 cancelled (qualification runs).
- **Provider usage reported in the event stores** (`usage.observed`):
  - **DeepSeek through Kilo:** cost reported by the provider through Kilo: **$7.96** (dcc-auto, 6,645 events, about
    16.8 M tokens) + **$0.12** (nexus-r6-units, 186 events). **Not reconciled** with the DeepSeek account balance.
  - **Groq:** 121 tokens on the free tier, $0.
  - **Claude (principal):** **spend not recorded.** The CLI reports a cumulative per-session cost estimate on a
    subscription basis (`cost_basis` unknown or `estimated_subscription`). Summing it is invalid, so no number is
    given.
  - **Codex and Antigravity:** subscription routes; cost not reported.
