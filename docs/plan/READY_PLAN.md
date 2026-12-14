# READY PLAN: NEXUS ready for daily use (owner mandate READY, 2026-12-09)

**Goal (fixed).** NEXUS is built, tried and tested end to end, so the owner uses it for real projects, personal and
work, **from the app alone**: without the principal as intermediary and without a terminal.

**Current status:** `docs/status/STATUS_AUDIT_2026-12-09.md` (v2). Sizes are **estimates** (S under a day of work,
M one to three days, L more). "Workers" means DeepSeek workers at Low, directed through NEXUS (LEAD).

## 1. Definition of Done: "NEXUS ready for daily use"

Every scenario is performed **by the owner, from the Start-menu or desktop shortcut**:
- not a development build;
- no console window, no terminal, no principal in the loop;
- no hand-editing of files.

Each scenario passes on the owner's machine with real providers.

**"No principal in the loop"** (READY2 A) means **no interactive Claude Code session is open**:
- the owner writes missions in the app's Principal view;
- NEXUS starts the headless principal itself.

CP8 records that no interactive session was running during the run (process list).

**Only the app needed (owner, 2026-12-09).** At "ready" the owner never has to leave NEXUS. The list below
names everything that still makes the owner leave it; it must be **empty** at CP11, and every check-in shows it.

| Reason to leave NEXUS today | Where it gets fixed |
|---|---|
| Register or create a project (terminal `dcc project init`, `git init`, GitHub website for a new repository) | CP2, R1c |
| Approve, merge and push the team's work (the principal merges by hand; Push only from a terminal) | CP3 |
| Write tasks and watch them (the principal registers tasks and polls from a terminal) | CP2/CP3, R16 |
| An interactive Claude Code session as the principal (tonight's lead engineer) | R16, CP14 |
| Sign an Android build (apksigner by hand) | CP13 |
| Edit a project's own rules file by hand (`CLAUDE.md` lines) | later: in-app owner edits |
| Install an APK on the head unit (USB, KDE Connect, the head unit's file manager) | outside NEXUS by design (the device route) |
| See Claude usage against the limits, or DeepSeek's balance (claude.ai / DeepSeek website) | CP12, CP17 |

**Honest UI (owner, 2026-12-09).** Anything that does not work end to end from the installed app is clearly marked
"coming soon" or disabled. Nothing may look finished when it is not (APP_AUDIT_2026-12-09 lists the cases).

| # | Scenario (the owner, in the app) | Passes when |
|---|---|---|
| R1 | **Register a project:** (a) an existing local repository; (b) a clone from a URL. Configure autonomy, the worker tool and model, build and test commands, and the integration branch (default `nexus/integration`) | The project card shows Git state (branch, dirty files, remote, ahead/behind). Workers run at Low by default. A dirty checkout or missing tool is reported in plain words |
| **R1c** | *(owner, 2026-12-09)* **Create a brand-new project from scratch in the app:** a new folder, `git init`, a starter `.gitignore`, and optionally a new private GitHub repository through the owner's Git sign-in (Git Credential Manager; no stored token); then straight into the first goal with the principal | The project exists locally (and on GitHub when chosen), the app shows it, and the first goal is accepted, with no terminal and no browser |
| R2 | **Mission → plan → Low workers → principal review → owner approval → local merge to main → owner Push** | The diff is reviewed in the app. Approve merges `nexus/integration` → `main` locally. Push shows the commits and destination, asks for confirmation, is audited, and goes through Git Credential Manager. *(COST)* The mission shows its cost: DeepSeek tokens and spend per task and in total, and the principal's Claude usage, each figure marked **measured** or **estimated** |
| R3 | **Reject and rework:** the owner rejects with a note | The principal gets the note, rework happens, and the reworked change is approved and merged |
| R4 | **Pause all autonomy, then resume** | Nothing new starts while paused, including after a supervisor restart; work resumes after |
| R5 | **Out of credit** (DeepSeek balance at zero) → alert → top-up → **Resume DeepSeek** | Tasks are parked, not retried; one action resumes |
| R6 | **Update NEXUS from the app:** snapshot → gate → promote → restart, no hand-typed ids | The app shows the gate result and the new version; a failed gate changes nothing; rollback is one action |
| R7 | **Reboot and sign in** | Keeper, supervisors, API and the app's data come back by themselves, with no windows |
| R8 | **Two project types:** AndroidControl (Android/Gradle) and one Python or web project | R1–R3 pass on both |
| R9 | **A project with its own guards** (Teikningayfirferð-style) | Its project-level guards apply in NEXUS workers; protected roots are refused (in-process and by label); its own sessions are unaffected by NEXUS |
| R10 | *(added)* **Keys and services from the app:** set or rotate the DeepSeek key; start or stop services | No key appears anywhere (R22GO tests); services react |
| R11 | *(added)* **A stuck or failed worker:** see why, cancel, retry | From the app; nothing outside NEXUS is touched |
| R12 | *(added)* **Owner alerts are visible and clear themselves** (protected list unreadable, a label failed, gate waiting) | Banner shown, then gone |
| R13 | *(READY2 B)* **Parallel owner work:** the owner commits to `main` while a mission runs | The conflict between `nexus/integration` and `main` is detected and shown in plain words, and resolved before approval: the principal updates the integration branch, or offers the owner the choice. Never a silent overwrite |
| R14 | *(READY2 C)* **Laptop sleep or network loss mid-run** | On wake or reconnect, work resumes or is cleanly parked with the reason shown. Nothing is half-merged; no task is falsely reported done |
| R15 | *(READY2 D)* **Claude usage limit reached** for the headless principal | Handled like R5: a clear alert, nothing lost, nothing looping; resumes when the limit resets (automatically, or with one action) |
| **R16** | *(VISION, the headline scenario)* **Overnight goal:** in the evening the owner sets a goal in the app; NEXUS works autonomously overnight (headless principal, workers, guarded continuation) with no intervention, and everything lands on `nexus/integration`. In the morning the app shows what was done, the evidence, what was rejected or parked and why, and the usage and cost; the owner approves, merges and pushes | Runs several hours unattended on a real project without stalling, looping or needing a terminal, **on a Claude Pro account: it pauses for the usage limits and resumes by itself** (ACCOUNTS) |

**Non-functional, in every scenario:**
- no console windows (SILENT);
- nothing runs as administrator;
- no NEXUS change to global state (D151);
- the owner's other projects' Kilo sessions are unaffected;
- every number shown is measured.

## 2. Remaining work to the finish line

The critical path is marked **CP**.

| ID | Work | Status today | Size (estimate) | Depends on | Who |
|---|---|---|---|---|---|
| **CP0** | Deploy the guards batch (D151–D154), the live protected-list check (counts only), Android labels and the adb check | Gate running | S | — | Principal |
| **CP1** | **Scenario harness first:** an automated end-to-end test with stub providers that drives R1–R7 and R13–R15 through the API and launcher commands the app uses. A scenario that cannot pass yet is a **strict expected failure**: it fails the gate the moment it starts passing, until it is promoted to a required test | DONE (2026-12-09: `tests/test_ready_scenarios.py`, 5 required (including READY2 A: a mission sent as the app sends it is answered by the headless principal NEXUS starts; no scenario assumes an interactive session), 8 strict expected failures; R7 reboot is covered by the keeper tests, not yet by this harness) | M | CP0 | Principal (harness); workers (fixtures) |
| **CP2** | **H1.3 project setup in the app** (after CP4, READY2 scheduling): register local or clone-from-URL, Git panel (branch, dirty, remote, ahead/behind, fetch/pull), autonomy, worker, build/test commands, integration branch, guards detected (D153) | PARTIAL (R6 wizard, stale) | L | CP1 | Workers (UI, vitest); principal (`dcc` wiring, Git, protected modules) |
| **CP3** | **H1.4 approval and merge:** diff → approve/reject with a note (to the principal); merge `nexus/integration` → `main` locally, refusing a dirty checkout; owner Push button (commits and destination shown, confirmed, audited, never by an agent) | NOT STARTED | M–L | CP2 | Principal (merge, push, security); workers (UI) |
| **CP4** | **H1.5 + H1.7 stable app and updates** (**moved ahead of CP2**): a built app outside the repository with **Start-menu and desktop shortcuts**; "Update NEXUS" runs snapshot → gate → promote → restart with progress, no ids; rollback | **REOPENED** (2026-12-09: reported done without opening the installed app; the owner's first launch failed, WebView2Loader.dll missing. Done only after the fixed install passes its start check and a real rollback, D157) | M | CP1 | Principal (launcher, Tauri); workers (UI) |
| **CP5** | **H1.6 from the app:** AndroidControl registered by the owner from the app; a small mission through R2 (not Mission 1, see §5) | NOT STARTED | S–M | CP2, CP3, CP4 | Owner, watched by the principal |
| **CP12** | **Per-mission cost (owner mandate COST; critical path, required before CP9), measured without reading any content.** *(ACCOUNTS)* The app shows each Claude account's usage against both limits (the 5-hour window and the weekly cap), every mission's cost record names the account it used, and before an overnight goal starts it estimates whether the goal is realistic within them: (1) DeepSeek tokens per model step are already in the content-free event store as `usage.observed` numbers, normalised from Kilo's structured step events (M1-A: 21 steps); aggregate per task and per mission, with Kilo's cost figure labelled *estimated (Kilo price table)*; (2) the DeepSeek balance read by NEXUS (never in a worker's environment) before and after each mission gives *measured* spend when missions do not overlap, and otherwise says so; this also delivers N3; (3) the headless principal's usage and cost from the Claude CLI's JSON result, labelled *estimated by CLI*, never shown as measured; (4) the app shows these per mission, each figure marked measured or estimated | STARTED (token counts already recorded) | S–M | CP1 | Principal (store, API); workers (UI) |
| **CP13** | **Automatic Android signing (owner mandate SIGN 1; critical path, before CP9):** after a build passes, NEXUS's own trusted code (launcher or supervisor at the owner's integrity level, never a worker) signs the APK with the owner's debug key; the keystore never enters a worker's folder, environment or prompt; the signed APK must carry the owner's certificate (d4bcf96f...) or delivery is refused with an owner alert; each signing is logged (build, hashes, never the password); output `<project>-builds\<mission>\<name>-signed.apk`; a test that a worker cannot reach the keystore, with a mutation entry | NOT STARTED | S | CP1 | Principal |
| **CP14** | **Goals engine and guarded continuation, re-qualified as core (VISION 2):** on a real project, with the current runtime; ends in an R16 run | STALE (qualified 28 min on a synthetic project, 2026-12-06) | M | CP3, CP15 | Principal |
| **CP15** | **Long-run reliability (VISION 3):** stall detection with a reason and automatic cancel/retry (R11); Claude usage limits (R15): on either Claude account (a 5-hour rolling window and a weekly cap, shared with the owner's own Claude chats) reaching a limit is a **normal state**: the principal parks cleanly, the reset time is recorded, it resumes automatically, with no lost work and no retry loops, while DeepSeek workers keep building; sleep and network loss (R14); budgets that bind (principal activations, worker hours, DeepSeek spend) per goal; clean parking with reasons; *(owner, 2026-12-10)* stall detection is **process-aware**: a worker in a long tool call (e.g. a full test run) emits no events but its processes are busy, so it is not stalled (found with task K1); *(proposal, ORCA/OpenBot)* an ordered per-project **model fallback** when a limit is hit or a provider is down (e.g. Opus → Sonnet on the same account → DeepSeek for triage-only steps), each attempt logged, never onto a billed route without approval (D14) and never across Claude accounts (ACCOUNTS) | NOT STARTED | M | CP1 | Principal (wiring); workers (UI, tests) |
| **CP16** | **Model mix per role (VISION 4, PROLIMITS, decided):** Opus only for planning and hard decisions, Sonnet for routine reviews, Haiku for triage and small checks; configurable per project; as much work as is safe shifted to DeepSeek, which keeps building while the principal waits for a reset; the routing shown in the morning report | NOT STARTED | S–M | CP12 | Principal |
| **CP17** | **Claude accounts (ACCOUNTS, with the owner's correction):** the owner has two Claude subscriptions, personal Pro and corporate Team (higher limits), each with a 5-hour rolling window and a weekly cap shared with normal chat use, and may use either on any project. A one-click switch in the app chooses the principal's account: global, with an optional per-project default the owner can change any time, and a per-mission override. The active account is always shown: in the header, on each mission and on its cost record. A switch applies to new principal activations and never disrupts a running one. No automatic jumping between accounts when one reaches a limit: the run waits for the account it uses (R15). Each account's usage against both limits is shown so the owner can pick the one with room before an overnight run. Each account has its own isolated principal configuration (the principal-at-Low config work, brought forward), with its sign-in files labelled no-read-up so no worker can read them | NOT STARTED | M | CP12 | Principal (security, wiring); workers (UI) |
| **CP18** | **Getting Started and honest providers (owner, 2026-12-09):** a short in-app guide (first steps, writing good goals, overnight runs and limits, what to check in the morning); Connections shows what is live (Claude Code, DeepSeek through Kilo) and what comes later (Antigravity, Codex, OpenRouter); every not-yet-working feature is marked or disabled (honest UI) | STARTED (guide: task G1) | S | — | Workers (UI), principal (review) |
| CP6 | Second project type (Python or web) through R1–R3 | NOT STARTED | S | CP5 | Owner |
| CP7 | Guarded-project scenario R9 on a Teikningayfirferð clone or a synthetic repository with project guards | IMPLEMENTED (D152–D154) | S | CP0, CP2 | Principal, then owner |
| **CP8** | **Real-provider qualification run** of R1–R15, recorded in EVIDENCE, with no interactive Claude Code session running (READY2 A), and each mission's cost figures (CP12) | NOT STARTED | M | CP2–CP7 | Principal (headless only) |
| **CP9** | **Owner trial (READY2 E, measurable):** at least 5 real missions over at least 3 days, on at least 2 projects, at least one of them work the owner would otherwise do by hand. Each mission shows its measured cost: DeepSeek spend and tokens; Claude usage as far as it can be measured honestly, otherwise "not measured". Friction log | NOT STARTED | (owner time) | CP8 | Owner |
| **CP10** | **Must-fix items** from the friction log | — | unknown | CP9 | Principal and workers |
| **CP11** | **"Ready" decision:** STATUS_AUDIT updated, DoD evidence, and the lead engineer's signed statement **"NEXUS delivers its value and I would choose to use it for real projects"** alongside the owner's decision (VERDICT 7; `docs/plan/PRODUCT_VERDICT.md` says why it cannot be signed yet) | — | S | CP10 | Principal, owner decides |
| N1 | Re-qualify the stale items (STATUS_AUDIT v2 §C): Medium workers and D119 under isolation, the sign-in check, the visual checkpoint, goals and modes, broker, ACP | STALE | S–M | CP0 | Principal (inside CP8 where possible) |
| N2 | Cargo at Low (Rust tasks back to workers) | NOT STARTED | M | — | Principal; **later** unless it blocks |
| N3 | DeepSeek balance in Connections | Folded into CP12 (COST) | S | — | With CP12 |

**Must-fix (VERDICT 5, judged against the VISION):** MF1 the thin slice, app → headless principal → workers → morning review → approve/merge/push with no interactive session (CP2, CP3), because otherwise every result needs the principal to finish it; MF2 long-run reliability (CP15), because any one gap ends an unattended night silently; MF3 the goals engine and guarded continuation re-qualified (CP14), because they are the mechanism of overnight autonomy; MF4 per-mission usage and cost with the principal included (CP12), because usage limits are what a long run must manage; MF5 the model mix (CP16), because Opus-only usage caps how long NEXUS can work.

**Must be fixed before "ready" (D167):** every test labelled `known_flaky`, starting with `test_merge_gate::test_a_passing_gate_is_bound_to_the_head_and_wakes_the_principal`.

**Later list** (not before "ready" unless it becomes a safety problem or blocks the critical path):
- a fast path for small changes (VISION 5: a later nice-to-have);
- an OpenRouter adapter (pay-per-use credit the owner already has; the key slot exists);
- DeepSeek through the inference guard (D147 step 3, L);
- the principal at Low with an isolated Claude config loading only NEXUS's hooks (RESUME, later);
- D149 flaky labelling and per-test rerun-rescue tracking;
- Tailscale and the phone route;
- PORTABLE;
- Codex, Antigravity, local models;
- an installer (C1).
- AndroidControl's Gradle wrapper: the jar is 8.9 while the properties say 8.11.1; regenerate it for 8.11.1 and add `distributionSha256Sum` (SIGN 2).

## 3. How it gets proven

1. **Automated scenario test (CP1)** in every gate. It drives R1–R7 with stub providers through the same API and
   launcher commands the app uses. Steps that guard safety get mutation entries (D146): no push without
   confirmation, no merge into a dirty checkout, rejection reaches the principal, pause holds across restart, update
   refused on a failed gate.
2. **Real-provider qualification (CP8):** R1–R12 with DeepSeek workers at Low and the real principal, recorded in
   EVIDENCE with commits, session ids and results.
3. **Owner trial (CP9):** a few days of real use, with a friction log (`docs/operations/FRICTION_LOG.md`, the owner
   writes and the principal triages). Each entry is classed **must-fix before ready** (a scenario fails, data or
   safety at risk, or the terminal or principal is needed) or **later**.
4. **"Ready"** is declared only when (1), (2) and every must-fix item of (3) are done. That is a decision entry, with
   STATUS_AUDIT updated.

## 4. Order: one change to the proposed order, argued (PRINCIPLE)

**Change:** the **scenario harness (CP1) comes before H1.3**, as failing acceptance tests that H1.3, H1.4 and H1.7
then make pass.
- **Why:** it pins the finish line in code, keeps the UI work honest (D8), and gives workers concrete targets.
- **Cost:** about a day before visible features.

**Order after VISION (2026-12-09):** the thin slice first (CP2 → CP3, closing the loop from the app with no interactive session), with CP12 and CP15 alongside, then CP16 and CP14 (ending in R16), then CP5–CP8, CP13 before CP9. CP4 is done.

**Approved order (READY2, with the owner's scheduling change; superseded by the line above):** CP0 → CP1 → **CP4** (built app on Start-menu and
desktop shortcuts, Update NEXUS) → CP2 → CP3 → CP5–CP7, with **CP12** (per-mission cost) alongside and finished before CP9 → CP8 → CP9 → CP10 → CP11.

**Estimated dates** (estimates, from the pace of 2026-12-07 to 12-09; the owner trial takes the days the owner gives
it):

| Milestone | Estimate | Range |
|---|---|---|
| App on Start-menu and desktop shortcuts (after CP1 and CP4) | ~2026-12-12 | 12-11 to 12-15 |
| "Ready" (CP11) | ~2026-12-30 | 2026-12-23 to 2027-01-08; holidays and the must-fix list are the main unknowns |
| Mobile app on the owner's real phone, if it follows right after "ready" | ~2027-01-08 | 1 to 2 weeks after ready |

**The mobile app today** is a web app (PWA), not a native app.
- It is served by the NEXUS remote gateway on the owner's PC and installed by opening its address in the phone's
  browser and choosing "Add to Home Screen". There is no app store.
- Pairing is by a QR code from the desktop app, with a per-device signing key and a confirmation code.
- It has been tested end to end only on loopback, with a headless browser "phone". On a real phone it needs the
  Tailscale route (deferred until after "ready", D132), so the phone reaches the gateway over HTTPS on the owner's
  tailnet.

## 5. Early use: AndroidControl Mission 1 now (advisor's proposal)

**Approved and started 2026-12-09 (READY2),** under these conditions:
1. **Branches.** In the AndroidControl clone, a branch `nexus/integration` is created from `main`. Merges go only
   there: never `main`, no push.
2. **Principal.** The canonical principal directs (the owner through the principal); no headless principal for that
   project.
3. **Workers.** At Low with the qualified toolchain, offline Gradle and no device. Each task needs `testDebugUnitTest`
   and `assembleDebug` to pass at Low.
4. **Review.** The principal verifies the behaviour-preserving refactor line by line, as approved in R22GO.
5. **Device test.** The owner installs the APK on the head unit for the smoke test, recorded as evidence.

- **Benefit:** real friction early, which shapes H1.3 and H1.4.
- **Cost:** about a day of principal time, partly delegated.
- **Proof stays separate:** the H1.6 from-the-app proof (CP5) uses a different small mission.
- **Not started until the owner says so.**
- **Status (PRIORITY, 2026-12-09):** finished quickly, no extra polish. M1-A (`d5f7e31`), M1-B (`e0efbdb`) and the
  owner's `CLAUDE.md` line (`23d4de2`) are on `nexus/integration`; the APK is handed over for the owner's smoke test.

**Mission 2 (AndroidControl Bluetooth audio stutter and mic check, mandate MISSION2F) is a planned CP9 trial
mission** (PRIORITY 2): deferred, no research or code before then; the owner runs it from the app. Its text and
the owner's answers are kept in `docs/product/mandates/2026-12-09-MISSION2F-androidcontrol-bluetooth-audio-mic-final.md`.

## 6. Scope discipline

**PRIORITY (owner mandate, 2026-12-09): NEXUS comes first.** All principal time goes to the critical path: CP4,
then CP2 → CP3, with CP12 (cost) and the R13–R15 work fitted in. DeepSeek workers run in parallel wherever possible
(LEAD); the principal keeps wiring, security and review.

- From here to "ready", no new side work unless it is a safety problem or blocks the critical path.
- Anything else goes on the later list above.
- Deviations are argued in the check-in, not taken silently.

## 7. Check-ins

After each CP milestone, a short report:
- **the progress meter (PRIORITY 6):** how many R-scenarios pass in the CP1 harness, as "R1–R15: n passing,
  m expected-fail";
- done, and the evidence;
- test counts (pytest, vitest, tsc, cargo, catalogue);
- which repository and commit;
- which principal did what;
- next.

LIVE_PLAN and CURRENT_STATE are kept in step.

## Addendum 2026-12-14: work projects

Owner decision D177: NEXUS may develop work projects; provider data use is accepted. The earlier "no client project
in NEXUS" rule (from the owner's prompts) is replaced; AGENTS.md rule 4 and the boundaries in D177 stay.
