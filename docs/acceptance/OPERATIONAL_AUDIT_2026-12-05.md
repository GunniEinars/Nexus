# Operational qualification audit, 2026-12-05

> **Update (same day, by the NEXUS principal):** the truncation found during this audit (EVIDENCE.md in dab9575, DECISIONS.md in 3490522; caused by a faulty doc-patch pattern) has been repaired. Both files were restored from git with every later addition kept, and `tests/test_docs_integrity.py` now guards them. Rows marked † therefore again cite evidence present in the current EVIDENCE.md.

> **Update 2026-12-05 evening (NEXUS principal):** after the LQC qualification runs, ten rows were reclassified from recorded evidence:
> - Plan mode end to end, supervisor crash recovery, durable commands across a restart, API recovery,
>   multi-project concurrency, the global cap, and a real goal through the evidence gate: now qualified.
> - Mobile render, WS5 and GL6: progressed but still partial.
> The class counts in the summary predate this update.


> **Update 2026-12-06 11:10 UTC (STATUS4): 119 rows.** Previous checkpoint in parentheses.
>
> | Class | Product | Security | Total | % |
> |---|---|---|---|---|
> | Operationally qualified | 26 (26) | 12 (12) | 38 (38) | 31.9% |
> | Implemented, awaiting qualification | 23 (23) | 1 (1) | 24 (24) | 20.2% |
> | Partial | 29 (27) | 8 (8) | 37 (35) | 31.1% |
> | Not started | 4 (8) | 0 | 4 (8) | 3.4% |
> | Owner-blocked | 15 (13) | 1 (1) | 16 (14) | 13.4% |
> | Host-blocked | 0 | 0 | 0 | 0% |
>
> Moved:
> - WS5 checkpoints and WS6 now partial (designs and the CDP probe).
> - WS5 terminal and U3 Codex/Antigravity now owner-blocked (owner-decisions #15, #16).
> - WS4, GL3 and WS3 progressed within partial.

> **Update 2026-12-06 09:57 UTC (NEXUS principal, owner mandate PERSIST §6): full scoreboard, 119 classified rows**
> (97 product rows + 22 security rows SG1–SG8, SD1–SD14).
>
> | Class | Product (97) | Security (22) | Total | % |
> |---|---|---|---|---|
> | Operationally qualified | 26 | 12 | 38 | 31.9% |
> | Implemented, awaiting qualification | 23 | 1 | 24 | 20.2% |
> | Partial | 27 | 8 | 35 | 29.4% |
> | Not started | 8 | 0 | 8 | 6.7% |
> | Owner-blocked | 13 | 1 | 14 | 11.8% |
> | Host-blocked | 0 | 0 | 0 | 0% |
>
> Changed today:
> - A08 now partial (crash-injection suite, D86).
> - Stale-API indicator now implemented.
> - OP8 and the architecture review are now owner-action (instructions ready).
> - GL3, U1, WS3 and WS4 now partial (mission R1).
> - GL7 now implemented (D87).
> - SD14 (persistent mission) is partial: active with evidence, but continuation across the end of a conversation is
>   not yet observed.
>
> The per-row classes below are authoritative.

> **Update 2026-12-06 (NEXUS principal): security acceptance scoreboard.** Security requirements added since this
> audit: SG1–SG8 (SEC) and SD1–SD13 (SECDEC, N6R, PYRT). Statuses are in REQUIREMENTS.md; per-finding classification
> is in `SECURITY_REREVIEW_PACKAGE_2026-12-06.md`.
> - **Qualified with real runs:** SD5 (agent Git), SD6/SD9 (process ownership), SD11/SD12 (dedicated runtime, Q6),
>   SG5 (restricted workers, Q2–Q6).
> - **Implemented and tested, awaiting operational qualification:** SG2, SG4 (mobile re-run pending), SG6, SD2, SD7.
> - **Restricted workers only:** SG1, SG3 (N1 open against Medium agents).
> - **Outstanding:** SG8 (independent review), G11, G12, G17, G18.
> - `restricted-workers` is not Mode 1.
> - The 97-row product scoreboard is unchanged by this update. Area 9 (OP8) now has a prepared re-review package; the
>   review itself is still outstanding.

Serves owner mandate LAI §12 "Operational qualification" (requirement LA10), including its closing instruction:
"Identify which requirements are genuinely complete and which still require operational evidence. Do not repeatedly
implement new features while leaving previous operational acceptance requirements unresolved."

Sources: `docs/product/REQUIREMENTS.md`, `docs/acceptance/ACCEPTANCE_MATRIX.md`, `docs/operations/EVIDENCE.md`
(the current file and its git history, see below), `docs/product/MANDATES.md`, `docs/DECISIONS.md` (the current file
and its git history), the M04 and LAI mandates, `docs/CURRENT_STATE.md`, `docs/plan/NEXUS_ROADMAP.md`,
`docs/operations/IDE_CLOSED_QUALIFICATION.md`. Repository HEAD at audit time: `1e1dbb0`. Nothing was run for this
audit; no provider, app or worker log was touched.

> **Update 2026-12-07 ~13:00 UTC (NEXUS principal, owner mandate MORN §23): comparable 119-row scoreboard against
> the CONSOL 01:45 baseline.** The denominator is unchanged and no row was removed.
>
> | Class | CONSOL 01:45 | Now | % now |
> |---|---|---|---|
> | Operationally qualified | 49 | 50 | 42.0% |
> | Implemented, awaiting qualification | 23 | 23 | 19.3% |
> | Partial | 29 | 28 | 23.5% |
> | Not started | 6 | 6 | 5.0% |
> | Owner-blocked | 12 | 12 | 10.1% |
>
> Changed:
> - **U1** (ACP worker adapter): partial → **qualified, mode0 scope**. QACP1 ran on real `kilo acp` 7.8.40 with:
>   - the model pinned by NEXUS (`deepseek/deepseek-flash`, attributed in the events);
>   - the permission policy enforced and audited;
>   - the session resumed (`ses_dafe4c56…`);
>   - the owned job and structured `acp` events;
>   - the worker's own test run: 5 passed;
>   - a commit and the done file, then principal review.
>
>   Under restricted-workers ACP is refused and never downgraded (D95 §3); that is disclosed, not hidden.
>
> Unchanged, with reasons:
> - **WS5 checkpoints** stay partial. Anchor creation is wired through store v5, the owner command, the API and the
>   desktop panel, and was created live on a real Kilo session (`CKPT-20261207T120104Z-08d4e4`). Restore and fork are
>   not offered, and the panel has not yet been run natively.
> - **A08/A12** unchanged.
>
> **Tracked separately:**
> - **Qualified:**
>   - SD33 runtime independence: supervisors, API, keeper, runners and the workers of NEXUS's own project run on the
>     dedicated Python, observed through dispatch, recovery, promotion and Modern Standby;
>   - SD38 scope gate: refusal tested before merge, then used live for R13A, R13C and the R14 dry runs;
>   - SD35 recovery and SD31/G21, both earlier.
> - **Implemented and tested, not live-triggered:**
>   - SD37 network resilience: simulated outages; standby survival observed, but no worker ran during the real network
>     loss;
>   - SD39 principal breaker;
>   - SD40 allowance controls: the desktop panel from R14F, not yet run natively.
> - **Partial:**
>   - SD29 SILENT: windows A and C1 recorded 0 windows; a watcher gap of about 09:36–11:13 means R14 is not a
>     complete observation;
>   - SD36 checkpoints;
>   - SD41 SETUI: audit done (`docs/product/SETTINGS_AUDIT.md`); file-only gaps remain for owner-authority keys,
>     retry and recovery policies, quota reserves and the global cap.
> - **Research:** RX1 and RX4 OmniRoute prepared. A controlled trial waits for owner accounts.

> **Update 2026-12-07 ~01:45 UTC (NEXUS principal, owner mandate CONSOL §32): comparable 119-row scoreboard against the
> AUTH8 20:40 baseline.** The denominator is unchanged and no row was removed or merged.
>
> | Class | AUTH8 20:40 | Now | % now |
> |---|---|---|---|
> | Operationally qualified | 43 | 49 | 41.2% |
> | Implemented, awaiting qualification | 27 | 23 | 19.3% |
> | Partial | 31 | 29 | 24.4% |
> | Not started | 6 | 6 | 5.0% |
> | Owner-blocked | 12 | 12 | 10.1% |
> | Host-blocked | 0 | 0 | 0% |
>
> Changed. Each is a native desktop driver run against the live API, recorded as `RESULT PASS`, with screenshots in
> `docs/design/screenshots/2026-12-06/qualification/`:
> - **GL3** (goal hierarchy) and **GL6** (goal UI and limits): implemented → qualified (`goals_drive.mjs`).
> - **WS2 (rest)** (import, before/after, task link): implemented → qualified (`visual_import_drive.mjs`, 36 checks).
> - **WS4** (per-task previews): implemented → qualified (`preview_drive.mjs` on live task QPV1, 22:41; start at
>   Low, URL answers, a second start refused, stop, URL gone).
> - **WS5 file inspection**: partial → qualified (`files_drive.mjs` on QPV1, 22:38, 23 checks: tree, file, before/after).
> - **WS6** (element inspection): partial → qualified (`inspect_drive.mjs`).
>
> Unchanged, with reasons:
> - **A08/A12** stay partial. Live supervisor recovery is now qualified (SD35 below), but the A12 native lifecycle
>   is not exercised.
> - **U3** stays partial: Codex is not qualified, see D100 and CXQ1.
> - **WS5 checkpoints** stay partial: the module exists, but it is not wired into the store, supervisor or UI.
>
> **Tracked separately (mandate-added rows, not in the 119):**
> - **Operationally qualified:**
>   - SD35 recovery: supervisor, API and keeper killed during active DeepSeek work and recovered with no manual
>     action, no duplicate dispatch and runners adopted;
>   - SD31/G21: 287 of 287 paths readable from Low before, 0 after, and every harness route still works.
> - **Partial:**
>   - SD33 runtime independence: services run on the dedicated Python. Workers of the NEXUS project still use the
>     Store package alias through `extra_path`. Project runtimes stay project-owned by design.
>   - SD29 SILENT: four observation windows, 0 visible console windows; still not closed, pending a full mission run
>     from start to completion.
> - **Blocked by host limitation, then partially cleared:** SD32 Codex. MXC confinement passed with the NEXUS deny
>   profile; CXQ1 has not been run yet.
> - **Pending:** SD36 checkpoints wiring.
> - **Research, delivered, owner decisions pending:** RX1 OmniRoute and free providers; RX2 and RX3 100X research.

> **Update 2026-12-06 ~20:40 UTC (NEXUS principal, owner mandate AUTH8 §7): scoreboard against the 17:00 STATUS5 baseline.**
>
> | Class | STATUS5 | Now | % now |
> |---|---|---|---|
> | Operationally qualified | 40 | 43 | 36.1% |
> | Implemented, awaiting qualification | 28 | 27 | 22.7% |
> | Partial | 31 | 31 | 26.1% |
> | Not started | 8 | 6 | 5.0% |
> | Owner-blocked | 12 | 12 | 10.1% |
> | Host-blocked | 0 | 0 | 0% |
>
> Changed:
> - Now qualified:
>   - **GL4** (guarded continuation: controlled run);
>   - **GL8** (no effort, provider or spend change: activation execution records);
>   - **A13** (hostile-path suite; four defects fixed).
> - **EP6** now implemented (was not started): R7B usage view.
> - **UN5** now partial (was not started): R7D research.
> - **U3** stays partial: Antigravity is qualified for bounded mode0 dispatch, but Codex awaits the owner's login.
>
> Native drivers for WS4, GL3/GL6 and WS2 exist (R8A–R8C) but have **not been run yet**, so those rows are not
> reclassified.

> **Update 2026-12-06 ~17:00 UTC (NEXUS principal, owner mandate STATUS5): scoreboard against the 09:57 baseline.**
>
> | Class | 09:57 | Now | % now |
> |---|---|---|---|
> | Operationally qualified | 38 | 40 | 33.6% |
> | Implemented, awaiting qualification | 24 | 28 | 23.5% |
> | Partial | 35 | 31 | 26.1% |
> | Not started | 8 | 8 | 6.7% |
> | Owner-blocked | 14 | 12 | 10.1% |
> | Host-blocked | 0 | 0 | 0% |
>
> Changed:
> - WS5 terminal is now qualified (was owner-blocked): native desktop end to end passed.
> - SD14 is now qualified: continuation after a development turn ended was observed for R1–R3 and R6.
> - Now implemented, awaiting qualification:
>   - WS4 previews (was partial);
>   - GL3 (was partial);
>   - GL6 (was partial);
>   - WS2 (rest) (was partial).
> - U3 is now partial (was owner-blocked).
>
> The new requirement rows SD15–SD22 (APPR4) are tracked in REQUIREMENTS outside this 119-row baseline: SD15, SD20
> and SD22 done; SD16–SD19 and SD21 partial or active.

> **Update 2026-12-06 ~15:35 UTC (NEXUS principal, owner mandate APPR4):** rows WS5 terminal, WS5 checkpoints, U1, U3, WS3, WS6 and A08 updated. WS5 terminal and U3 moved from OWNER-ACTION to PARTIAL: decisions #15 and #16 were approved and implementation is underway. Mission R4 (R4A–R4H) and R5 (R5A–R5B) are in the durable queue on dcc-auto. No row is reclassified to COMPLETE-QUALIFIED by this update.

## Classes

| Class | Meaning |
|---|---|
| **COMPLETE-QUALIFIED** | A real run with real providers, devices or apps is recorded in EVIDENCE.md. |
| **IMPLEMENTED-NEEDS-EVIDENCE** | Code and tests exist (status I/S), but no operational run is recorded. The missing run is named. |
| **PARTIAL** | Part is qualified or implemented; the missing part is named. |
| **NOT-STARTED** | No product code; at most research or design. |
| **OWNER-ACTION** | Blocked on the owner; the action is named. |

A status is never raised above what EVIDENCE.md records. Screenshots, unit tests, FakeBridge tests and statuses in
REQUIREMENTS.md that have no EVIDENCE.md entry do not count as qualification.

## Finding 0: evidence and decision records were truncated (must be fixed first)

**EVIDENCE.md lost most of its content.**
- Commit `dab9575` ("W3 backend (D58) …", 2026-12-05) changed `docs/operations/EVIDENCE.md` by +21/−305 lines. Its
  commit message mentions no evidence removal.
- The file it left contains only the W3 capture section. Later commits appended the other 2026-12-05 sections.
- Removed from the current file, and present only at `957980d` (the parent of `dab9575`):
  - the index header;
  - provider probes; R1; the promotion gate refusal; R2; R3; R4;
  - cancellation probes; desktop smoke tests; stress testing;
  - Mission 03 and the R5 outcome;
  - **R6**;
  - **Kilo ACP cancellation qualification**;
  - **NEXUS Mobile 14/14**.
- REQUIREMENTS.md and the acceptance matrix still cite these entries ("R1–R6 (EVIDENCE)", "EVIDENCE 2026-12-05").

**DECISIONS.md lost D1–D58.**
- Commit `3490522` (HOST mandate, D59 stage 1) changed `docs/DECISIONS.md` by +48/−907 lines.
- The current file starts at D59.
- D1–D58 survive only at `ebd9cb1` (the parent of `3490522`). They include D40 multi-project, D44 principal run
  end, D48 ACP, D52 gateway and D54 attribution.

**How this audit treats them.** The removed evidence was recorded in EVIDENCE.md with exact commits, sessions and
results, so this audit still counts it. Every such citation is marked **†**, meaning "record present only in git
history (`git show 957980d:docs/operations/EVIDENCE.md`)". Until both files are restored, a fresh session reading
the current files cannot verify any † item. Restoring them is next-evidence item 1 below. It is a documentation
repair; no new run is needed.

## Area 1: Mission 04 remaining requirements

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| M04 §2, UX4 | Principal workspace: conversation, continuation, markdown, new session, interrupt | PARTIAL | Real desktop conversation with exact session continuation is recorded: "First real desktop conversation (17:59)… same session as R3/R4" (Mission 03†). Real in-band interrupt: A0-8 (CLI, probe). **Missing:** an interrupt sent from the UI to a real principal; a genuinely new session started from the UI against a real principal; long-conversation rendering on real history; recovery after desktop or supervisor interruption. |
| M04 §2 | Real incremental streaming | IMPLEMENTED-NEEDS-EVIDENCE | A04 "live event stream" (PART, REAL data). **Missing:** a recorded run showing incremental principal output in the workspace. |
| M04 §3, UX2/UX3 | Mission Control and live team from real events | COMPLETE-QUALIFIED† | R6†: "Desktop: switching back to dcc-auto shows R5's own mission, counts and team"; screenshots `r6-12-team-live.png`, `r6-13-mc-live.png`. |
| M04 §4, A11 | Per-task cancellation in the UI | IMPLEMENTED-NEEDS-EVIDENCE | Real owned-job cancellation is qualified (Mission 03†: "Real cancellation (D34) of worker F1"), but A11 still says "per-task cancel button in the UI missing". **Missing:** a cancel issued from the UI to a real worker, recorded. |
| M04 §4, D41 | Recorded test results (worker `test.result` receipts) | IMPLEMENTED-NEEDS-EVIDENCE | R6† defect 5: "0 `test.result` events for 4 tested worker runs". Fixed by D41 (history). **Missing:** a real worker run that produces `test.result` events. |
| M04 §4, UX8 | Command palette, shortcuts | IMPLEMENTED-NEEDS-EVIDENCE | Palette I (D42), Ctrl+, (D63). **Missing:** a native keyboard pass recorded (V08 PART). |
| M04 §4, UX8 | 1280×800 and 1920×1080 passes | PARTIAL | Screenshots exist for Mission Control, Runs and Principal (`2026-12-05/*-1280x800.png`, `*-1920x1080.png`). No EVIDENCE entry. **Missing:** the remaining views. |
| M04 §4, D51 | Contrast measurement | IMPLEMENTED-NEEDS-EVIDENCE | S: a measured token gate in vitest. **Missing:** a measurement on natively rendered pixels. |
| M04 §4, V06 | High-DPI rendering | OWNER-ACTION | Matrix V06: "OPEN, owner monitors". **Action:** the owner provides a high-DPI display session, or approves a scaling-setting change for the test. |
| M04 §4, V10/V11 | Long event and conversation histories (soak) | NOT-STARTED | Matrix: "no soak yet"; A17 OPEN. |
| M04 §4, V07 | Empty, error and disconnected states | PARTIAL | Implemented; matrix: "disconnected screenshot not yet taken". |
| M04 §5, OP5/UX6 | Register and validate an independent project from the desktop | COMPLETE-QUALIFIED† | R6†: "Registered with the onboarding wizard… validate step showed all 5 checks green". |
| M04 §5, OP5 | Archive / restore (registry only) | IMPLEMENTED-NEEDS-EVIDENCE | D40 (history) and tests. **Missing:** a real archive and restore of a registered project from the app, with the repository verified untouched. |
| M04 §5 | Wizard sets the principal's autonomy settings | PARTIAL | R6† open item: "Registration doesn't set autonomy". Not recorded as fixed. |
| M04 §6, UN6 | Provider readiness and authentication | PARTIAL | W5 native check 8/8 (EVIDENCE "W5 Connections / Team Builder…", 2026-12-05) shows harnesses, runtimes and models. UN6: "authentication, readiness and qualification still P". |
| M04 §6, D29 | Configured vs observed model identifiers | COMPLETE-QUALIFIED† | Desktop smoke test 3†: "Runs view with observed attribution". A0-3 is at alias level ("concrete version not exposed"). |
| M04 §7 | DCC-08 items | see Areas 3–5 | — |
| M04 §8 | R6 | see Area 2 | — |
| M04 §9, UX9 | Owner visual acceptance | see Area 15 | — |
| M04 §10, OP8 | Security and reliability review | see Area 9 | — |
| M04 §11, OP1 | Autonomous development operation | see Area 8 | — |

## Area 2: R6 independent project qualification

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| M04 §8 steps 1–12, OP5, UX6 | Independent project through the native app: register, validate, project principal session, real mission, planning, parallel DeepSeek workers, review, merge, inspection, switch back, separation | COMPLETE-QUALIFIED† | R6† (2026-12-04): `nexus-r6-units`; 4 tasks, 3 in parallel; merges `a6ae0f4`, `155cd8b`, `e074a2b`, `81ad855`; principal session `3b0de2a0…` distinct from dcc-auto `92eae73a…`; "526 passed"; isolation negative controls with positive controls. |
| M04 §8 "Review and correct deficient implementations" | Correction cycle inside R6 | PARTIAL | R6†: "Corrections 0" on all four tasks. The correction loop is qualified elsewhere (R1, R2, R3, R5†), not in an independent project through the app. |
| D44 | Principal activation run records end (`ended_utc`, `exit_code`) | IMPLEMENTED-NEEDS-EVIDENCE | R6† open item; fix D44 (history). **Missing:** a real principal activation whose run row has an end, recorded. |
| — | R6 record in the current EVIDENCE.md | — | Removed by `dab9575` (Finding 0). Must be restored. |

## Area 3: Operation with Trae/IDE completely closed

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| OP6, A03 (IDE-closed part), M04 §7 | A real mission continues with no `Trae.exe`; the desktop reconstructs the state | OWNER-ACTION | Procedure ready: `docs/operations/IDE_CLOSED_QUALIFICATION.md`. **Action:** the owner runs it (close Trae completely for 10–15 minutes during a bounded mission), then asks for the audit. |
| A07 | UI closed while development continues | IMPLEMENTED-NEEDS-EVIDENCE | Matrix A07 OPEN. The supervisor is detached, and R6† ran a supervisor that was a child of the desktop app. **Missing:** a recorded run that closes the NEXUS desktop app (not the IDE) mid-mission and reopens it with the state restored. This needs no owner action. |
| UN1 | IDE independence of supervisor and workers | PARTIAL | R5/R6† ran from the desktop. The Kilo binary on this host is still found in the Trae extension folder. D59 discovery also searches other editors and `PATH`. Not qualified with Trae closed. |

## Area 4: Supervisor recovery

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| OP7, A0-15 | Test-gated promotion and supervisor handover | COMPLETE-QUALIFIED† | R1†/R2† handovers; "Promotion gate refusal (2026-12-04 11:35)"†; Mission 03†: "the set of running worker processes was identical before and after the supervisor handover". |
| A0-15 rollback | Promote an older snapshot | IMPLEMENTED-NEEDS-EVIDENCE | Matrix: "Rollback… not yet exercised for real". **Missing:** one real rollback promotion and restart. |
| OP2 / state integrity | Migrations and integrity on real data across a restart | COMPLETE-QUALIFIED† | Mission 03†: v2 and v3 migrations, "integrity OK"; Mobile 14/14†: "store migrated v3 → v4, with an automatic backup". |
| M04 §7 | Recovery of interrupted workers after an unexpected supervisor exit | COMPLETE-QUALIFIED | EVIDENCE "Operational qualifications, 2026-12-05 (LQC priorities 1–4)" §4: the supervisor was terminated abruptly twice (identity verified); PH1's worker kept running and was re-adopted (attempts 1). (updated 2026-12-05 evening) |
| M04 §7 | Recovery of interrupted principal sessions (process loss) | PARTIAL | A0-8: in-band interrupt and resume REAL; "process loss not tested". |
| M04 §7 | Recovery of durable commands across a restart | COMPLETE-QUALIFIED | EVIDENCE "Operational qualifications, 2026-12-05 (LQC priorities 1–4)" §4: `recovery-cmd-2` was accepted during the outage, not executed (priority stayed 50), then executed after the restart (50 → 70). (updated 2026-12-05 evening) |
| M04 §7, OP3 | Worker timeout and stall handling | IMPLEMENTED-NEEDS-EVIDENCE | D34 limits. The R4† watch-mode incident predates them. **Missing:** a real run where the wall-clock or stall limit fires. |
| OP3 | Owned cancellation | COMPLETE-QUALIFIED† | Mission 03†: "owned job terminated… IDE's own Kilo processes untouched". The D61 run (current EVIDENCE) also cancelled through the owned Job Object. |
| A08, A12 | Crash-injection suite; native process lifecycle | PARTIAL | A08 implemented (D86): `tests/test_crash_injection.py` kills a real supervisor process 6× during live (stub) work; 3 crash-consistency bugs found and fixed; 5/5 runs green. A12 native lifecycle not exercised. (2026-12-06) **2026-12-06:** an intermittent failure in one promotion run was traced to two supervisor-lock defects (empty `supervisor.pid` after a kill blocked restarts for 10 s; a sharing violation crashed startup). Both were reproduced deterministically and fixed (D91); 4/4 crash tests pass. A second occurrence with full diagnostics showed the actual cause: an **empty `state.lock`** left by a kill wedged the project (D91 addendum: all exclusive files created complete). Regression test fails on old code; 20/20 load runs and promotion `4137eadbe8c7` (680 passed) green with the fix. |
| OP9, R6h | Locked workstation, sleep and reboot | OWNER-ACTION | Roadmap R6h: "Startup entries and power settings only with owner approval". **Action:** the owner approves a lock/sleep test window. |

## Area 5: API recovery

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| — | Restart a stale local API onto the promoted runtime | COMPLETE-QUALIFIED | EVIDENCE "W3 UI native end-to-end", 2026-12-05: "The local API was a stale runtime… The API was restarted through its STOP file". Also R6† defect 6. |
| — | The desktop shows which runtime the API runs, and that a newer one was promoted | IMPLEMENTED-NEEDS-EVIDENCE | T7B/T7C integrated: `/v1/health` `runtime` live-verified (`stale: false`, EVIDENCE 2026-12-05/06); desktop warning and T8B restart not yet observed natively. (2026-12-06) |
| V07 | API unreachable, then recovered, while the desktop is open | COMPLETE-QUALIFIED | EVIDENCE "Operational qualifications, 2026-12-05 (LQC priorities 1–4)" §3: native 5/5, offline card after 4 s, recovered through the app button in 5 s; screenshots `nexus-api-recovery-*`. (updated 2026-12-05 evening) |

## Area 6: Project isolation

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| OP5, A13 | Data separation (stores, API, worktrees, sessions) | COMPLETE-QUALIFIED† | R6†: "R6 store: 526 events, all `project_id = nexus-r6-units`… dcc-auto store: 3,475 events… Cross-project… → 404; `../` traversal → 404". |
| A13 | Hostile-path tests | COMPLETE-QUALIFIED | R7C hostile-path suite (task ids, write scopes, worktree names, file API, previews, checkpoint locators: traversal, absolute, UNC, device names, ADS, trailing dots, long paths), with the legitimate path alongside each. Its four real defects were fixed by the principal engineer (`9184580`); all tests pass. |
| D40 | Several projects with active development at the same time | COMPLETE-QUALIFIED | EVIDENCE "Multi-project concurrency and the global worker cap": dcc-auto and nexus-r6-units supervisors with real workers at the same time; isolation observed. (updated 2026-12-05 evening) |
| D40 | Global worker cap across projects | COMPLETE-QUALIFIED | EVIDENCE "Multi-project concurrency…": `global_max_workers` 2, peak 2; R6-SPEED held with `global_cap_wait` for 4 min, dispatched on the freed slot. (updated 2026-12-05 evening) |
| R6 defect 3 | Project-scoped owner-command tracking | IMPLEMENTED-NEEDS-EVIDENCE | Fixed (`08d986d`/`4610510`/`c42d3b2`, unit tests). **Missing:** a native project switch with a command in flight. |

## Area 7: Provider and model attribution

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| A0-3, A0-6 | Observed model and session per run (cloud) | COMPLETE-QUALIFIED† | Probes†: `deepseek/deepseek-flash` (alias level), `claude-opus-5-5`; R6† "observed models from provider events". |
| D61 | Observed model for a local route, with no cloud model | COMPLETE-QUALIFIED | EVIDENCE "Local-model worker qualification (D61)": "Observed model in normalized events is the local one… no cloud model observed". The run itself did not qualify. |
| D54 | Harness attribution by executable file name | IMPLEMENTED-NEEDS-EVIDENCE | D54 (history), stub tests. **Missing:** a real Kilo and a real Claude run after D54, with `harness_id` checked in the run record. |
| DEF1, EP3 | Principal runs with no `--effort` flag; requested/applied/confirmed per run | IMPLEMENTED-NEEDS-EVIDENCE | REQUIREMENTS DEF1: "Q pending a real-run record showing no flag". **Missing:** one real principal activation whose `execution` record shows `applied: none`. |
| EP7 | Applied effort reaches the harness | PARTIAL | ACP†: effort `high` was set and reported by Kilo ("the agent reported `high`"). Not recorded for `kilo run` or Claude. |
| EP6 | Usage reporting (tokens, cost, estimates labelled) | IMPLEMENTED-NEEDS-EVIDENCE | R7B Usage view built from `usage.observed` events (tokens per run, task and provider; money only when a provider reports a cost). Integrated; no native run yet. Real agy usage events are now ingested (AGQ1/AGQ2). |
| — | Remote stop and billing after a cancel | PARTIAL | ACP†: "Whether DeepSeek stopped generating and billing… is not confirmed". The providers do not report it. |

## Area 8: Real multi-agent engineering operations

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| OP1, A0-16 | Principal-led autonomy with parallel DeepSeek workers in worktrees | COMPLETE-QUALIFIED† | R3† ("3 concurrent DeepSeek workers"), R4†, R5†, R6†. |
| A05 | Review loop: rejection, correction in the same worker session, merge | COMPLETE-QUALIFIED† | R1† (seeded defect), R2† (S1 rejected), R3† (N1/N2 rejected), R5† (Q3 rejected). |
| A05 (UI) | Review loop driven from the UI (W1 diff notes as corrections) | IMPLEMENTED-NEEDS-EVIDENCE | Matrix A05: "Not yet from a UI". W1 is merged; its diff inspector has native render screenshots. **Missing:** line notes sent from the UI → the principal → a worker correction → merge. |
| A06 | 4 concurrent workers with overlap blocking | PARTIAL | "3 concurrent real workers (R3/R4)… 4-worker run not done". |
| A0-17 | Write-scope overlap blocked | PARTIAL | SYNTH plus "enforced in R4"†. No overlap refusal is recorded with a real conflicting pair. |
| — | Delegated missions W1, R2, W3, G4, W5 run by the dcc-auto team (2026-12-05) | IMPLEMENTED-NEEDS-EVIDENCE | Merges are listed in MANDATES (e.g. "merged 97b5388 G4A…"). **Missing:** EVIDENCE entries for these real runs: tasks, sessions, corrections, independent verification. |

## Area 9: Independent security review and architecture qualification

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| OP8, M04 §10, A14 | Security and reliability review with independent reviewers and adversarial tests (all 19 M04 §10 topics) | OWNER-ACTION | Re-review package (SECURITY_REREVIEW_PACKAGE_2026-12-06.md), reviewer instructions (INDEPENDENT_REVIEW_INSTRUCTIONS.md) and OS-level adversarial suites ready; the independent review must be started by the owner in a separate session. (2026-12-06) |
| MB2 (partial) | Gateway refusals against the real supervisor | COMPLETE-QUALIFIED | EVIDENCE "Mobile path re-qualification…", 17/17: pending, revoked and restricted refused; signed responses. This covers the gateway only. |
| — | Independent architecture qualification | OWNER-ACTION | Covered by the same independent review (instructions prepared). (2026-12-06) |

## Area 10: Cross-workstation portability (HOST, D59)

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| C11, HO1 | No workstation-specific code; configurable hosts | PARTIAL | D59 audit: "No user name, organisation or absolute path in product code". The desktop host configuration UI (H2) is P. |
| HO2, A19 | Discovery and configuration on another Windows computer | OWNER-ACTION | I, S (`dcc host discover`). **Action:** the owner runs discovery and a bounded stub smoke test on a second computer (personal computer). Nothing may be synchronized (C12). |
| HO3 | Network-provider independence | IMPLEMENTED-NEEDS-EVIDENCE | By design (loopback port plus Host allow-list). **Missing:** any real network front (blocked by HO5/R3). |
| HO4 | Host identity, proof, ES256 pinning | PARTIAL | Loopback qualified, 17/17 (EVIDENCE 2026-12-05). Real device: P. Two hosts: not done. |
| HO5 | Full remote mobile qualification on the personal computer | OWNER-ACTION | **Action:** the owner provides the personal computer session and network. |

## Area 11: Persistent Goals and Plan mode (including D66)

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| LA12, D66 | Supervisor-enforced Plan approval | COMPLETE-QUALIFIED | EVIDENCE "Operational qualifications, 2026-12-05 (LQC priorities 1–4)" §2: real principal; PH1–PH3 held by the supervisor (plan_hold, 0 attempts); approved through the native app; released and built by DeepSeek workers. (updated 2026-12-05 evening) |
| GL2, GL5 | Goals over the lifecycle; completion only on objective evidence | COMPLETE-QUALIFIED | EVIDENCE "Real goal completed through the evidence gate": G-plan-visibility, merge + ancestry verified for PH1–PH3, complete at 17:25:13Z. (updated 2026-12-05 evening) |
| GL4 | Safe continuation (opt-in) | COMPLETE-QUALIFIED | Controlled operational qualification on nexus-r6-units, 2026-12-06 17:49–18:17 (EVIDENCE): continuation woke the principal, which created and merged CQ1, and the goal completed without restarting; an unsatisfiable goal was blocked after the no-progress limit; owner pause suppressed continuation and resume restored it; no duplicate principal sessions. |
| GL6 | Chat/Plan/Goal UI, Goals panel, notifications | IMPLEMENTED-NEEDS-EVIDENCE | G4 native 6/6 and Plan mode end to end; goal creation in the GoalForm; budgets and limits in the inspector and form (R4H) wired to the API (R4I). Needs a native run creating a goal with limits through the UI. (2026-12-06 STATUS5) |
| GL3 | Full goal hierarchy | IMPLEMENTED-NEEDS-EVIDENCE | Goal tree API, desktop tree, parent selection (R1B/R1F); goal fields and mandate in the inspector and GoalForm (R3C); goal mandate forwarded (R3E). Needs a native run creating a child goal through the UI. (2026-12-06 STATUS5) |
| GL7 | Goals survive compaction, client closure and recovery | IMPLEMENTED-NEEDS-EVIDENCE | D87: goals in SQLite + durable goal brief in every principal activation + mandate link; unit-tested; awaiting an observed session renewal/compaction with a live goal. (2026-12-06) |
| GL8 | Goals never change effort, provider or spend | COMPLETE-QUALIFIED | The four continuation-driven activations (18:01:13, 18:04:05, 18:05:21, 18:08:24) recorded Claude Code `opus` with the effort flag omitted (default), on the subscription route; the worker ran on the project default (DeepSeek Flash). EVIDENCE 2026-12-06 guarded continuation. |
| GL9 | Native Codex Goals | OWNER-ACTION | Depends on U3. **Action:** Codex login through an existing ChatGPT entitlement (DEC2 §3); no billed API. |

## Area 12: Universal Connections

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| UN2 (Claude Code, Kilo) | Qualified harnesses | COMPLETE-QUALIFIED† | Probes k1–k3 and c1–c3† (PROVIDER_CAPABILITIES); R1–R6†. |
| OP4 | Kilo ACP in-band cancel and `session/load` | COMPLETE-QUALIFIED† | ACP†: "293 ms… 425 ms… `session/load`… history replayed". |
| U1 | ACP worker adapter in the product | PARTIAL | `acp.py` client integrated. ACP worker transport is task R4B (running); the principal wires it into `runworker` behind the Low launcher. (2026-12-06 APPR4) |
| U3 | Codex, Antigravity | PARTIAL | **Antigravity: dispatch qualified** on real bounded runs (AGQ1/AGQ2, gate refusal and pass, review and merge, quota 100->76%; mode0 scope; EVIDENCE 2026-12-06). **Codex:** 0.174.0 installed and verified; awaiting the owner's ChatGPT login; dispatch not yet integrated. (2026-12-06 AUTH8) |
| UN5 | IDE integrations (discover editors; open project, file or diff) | PARTIAL | R7D research `docs/research/ide-integrations.md` (VS Code, Visual Studio, JetBrains, Trae; loopback API extension; first slice and approvals needed). No implementation. |
| UN6 | Connections workspace | PARTIAL | Native 8/8 (EVIDENCE 2026-12-05, W5). Authentication, readiness and qualification: P. |
| UN3, LA6 | Local coding-agent qualification | PARTIAL | Route verified, not qualified (D61 EVIDENCE). Root cause: Kilo's 5-minute timeout (EVIDENCE "LAI checks"). **Missing:** a re-run with `options.timeout` (D65) or a lighter harness. Not a release gate on this host (LAI §15). |
| UN4, U5 | Bionic external control | OWNER-ACTION | Identity still to be confirmed by the owner (MANDATES). D65: "none is documented". |

## Area 13: Engineering workspace

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| WS1 | Inline diffs and line notes | IMPLEMENTED-NEEDS-EVIDENCE | Native render screenshot `nexus-diff-inspector-integrated-1920x1080.png`; no EVIDENCE entry. **Missing:** an end-to-end run, as in A05 (UI). |
| WS2 | Native capture, annotation, feedback to the principal | COMPLETE-QUALIFIED | EVIDENCE "W3 native capture qualification", 7/7, and "W3 UI native end-to-end", 9/9 ("delivered to the dcc-auto principal"). |
| WS2 (rest) | Import of external screenshots; before/after; task linking acceptance | IMPLEMENTED-NEEDS-EVIDENCE | R4G: external PNG/JPEG import (10 MB cap), before/after comparison and task linking, with vitest coverage. No native run yet. (2026-12-06 STATUS5) |
| WS3 | Visual regression | PARTIAL | R1C harness integrated. Native attach mode is task R4F (queued); the principal then captures the native baselines. (2026-12-06 APPR4) |
| WS4 | Per-task application previews | IMPLEMENTED-NEEDS-EVIDENCE | R1A/R1E backend, API and panel. The Low launcher is bound in `api.serve` (D89; the test proves Low integrity, the committed clone and the denied trusted write) and the Tauri `api_preview_control` command exists. No native start/stop run from the desktop yet. (2026-12-06 STATUS5) |
| WS5 | Integrated terminal | COMPLETE-QUALIFIED | APPR4 dependencies verified and pinned. Backend qualified natively (cargo, real ConPTY: I/O, resize, exit code, job ends descendants). Front end R4A, emergency-stop wiring R6A (dcc-auto). **Native desktop end to end PASS** (`terminal_drive.mjs`, runtime `50b7f0bcfe0f`): the owner session is Medium in the registered checkout with no provider key; the task sandbox is Low (S-1-16-4096) in a clone with no provider key; its write to the trusted worktree is denied; Close all ends both sessions and the Low clone is removed. Screenshots in `docs/design/screenshots/2026-12-06/terminal-native/`. (2026-12-06 STATUS5) |
| WS5 | File and worktree inspection | PARTIAL | D70 read-only tree and file API through git with tests; UI delegated (mission W6); no native run yet. (updated 2026-12-05 evening) |
| WS5 | Conversation checkpoints | PARTIAL | Anchor mode approved by APPR4 §4 interpretation (D90). Implementation is task R4C (running on dcc-auto); the principal wires the store v5 migration and owner-only commands. (2026-12-06 APPR4) |
| A0-7 | Persistent principal sessions (exact continuation) | COMPLETE-QUALIFIED† | A0-7; session `92eae73a…` carried across R3, R4 and R5†. |
| WS6 | Element inspection (CDP, UI Automation) | PARTIAL | Read-only CDP probe integrated. R4F (queued) adds DPR mapping, selector lookup and iframe/shadow traversal; the principal runs it against the native app. Not yet wired into Visual feedback. (2026-12-06 APPR4) |

## Area 14: NEXUS Mobile

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| MB2 | Gateway, pairing, tiers, revocation, audit (loopback, real supervisor) | COMPLETE-QUALIFIED | EVIDENCE 2026-12-05: 17/17, plus 14/14†. |
| MB1 | Device keys, replay protection | IMPLEMENTED-NEEDS-EVIDENCE | D52 single-use nonces and a 60 s window, with unit tests. REQUIREMENTS still lists these as P, which is out of date. **Missing:** a replay and stale-clock refusal added to the real-supervisor probe. |
| MB3 | Mobile PWA rendered | PARTIAL | EVIDENCE "Visual checkpoint, active state": a loopback render at 390×844 in headless Edge with the real pairing; 7 screenshots. Real device: OWNER-ACTION (B12). (updated 2026-12-05 evening) |
| MB4 (R3) | Private network path | OWNER-ACTION | Owner decision DEC2 (Tailscale Personal). On this workstation it needs admin and organisational authorization; otherwise use the personal computer. |
| MB4 (R4) | Push notifications | OWNER-ACTION | Not implemented. **Action:** approve outbound push and the preview policy (roadmap R4). |
| MB4 (R5) | Passkey step-up; remote approvals (restricted tier) | NOT-STARTED | Restricted commands are refused remotely by design until R5. D66: "a plan cannot be approved from a phone in v1". |
| MB5, B12 | End-to-end on real devices from a separate network | OWNER-ACTION | **Action:** the owner provides a phone, the network and the session (personal computer allowed). |
| G4D | Mobile goal controls; desktop goal notifications | IMPLEMENTED-NEEDS-EVIDENCE | Unit and FakeBridge only (MANDATES G4 row). |

## Area 15: Visual acceptance (owner)

| Req | Requirement | Class | Evidence / what is missing |
|---|---|---|---|
| UX9, A20 | Owner visual acceptance of Signal 2 / NEXUS | OWNER-ACTION | **Action:** the owner reviews the screenshot pack and accepts it or returns findings. |
| LA11, V14 | Current screenshot checkpoint of all listed views, active and idle | PARTIAL | 2026-12-05 screenshots exist for: Plan, Goal, Goals panel, Connections, Team Builder, Visual feedback, diff inspector, Mission Control at 1280×800, effort control. **Missing:** Projects, Settings, Quality at the NEXUS checkpoint; the mobile interface; Mission Control active state at this checkpoint. |
High-DPI (V06) is counted once, in Area 1.

## Counts

| Class | Rows |
|---|---|
| COMPLETE-QUALIFIED | 19 (14 marked †, record in git history only) |
| IMPLEMENTED-NEEDS-EVIDENCE | 29 |
| PARTIAL | 21 |
| NOT-STARTED | 17 |
| OWNER-ACTION | 11 |
| **Total** | 97 |

Only 5 COMPLETE-QUALIFIED rows rest on the current EVIDENCE.md alone: API restart, the D61 local-route attribution,
gateway refusals and MB2, and WS2.

Documentation lag, noted rather than counted: REQUIREMENTS.md still shows LA1, LA3, LA4, LA5, LA7 and LA12 as P,
although D65 and D66 implemented them and EVIDENCE "LAI checks" records LA1 (LM Studio 0.4.30 verified; watcher
ended, no process left). MB1's replay protection is also listed as P although D52 implemented it.

## 1. Operational evidence to produce next on this workstation (no owner action needed)

1. **Restore the records.** Bring the sections removed by `dab9575` back into EVIDENCE.md from `957980d`, and D1–D58
   back into DECISIONS.md from `ebd9cb1`, keeping every later entry. Documentation only; it turns all † items back
   into verifiable records.
2. **D66 Plan approval end to end.** Promote the runtime with D66 and restart the supervisor and API. Send one
   bounded Plan-mode message to dcc-auto from the desktop. Record `plan_hold_opened`, HOLD tasks, the principal's
   refused release and the owner's "Approve plan" → `plan_hold_released` → dispatch.
3. **A real goal to completion.** One bounded goal with a `task_merged` or `verify_command` criterion, completed by
   the real team, with the evidence gate observed. Record the execution records too: no effort flag (DEF1) and
   Kilo/Claude `harness_id` (D54).
4. **Supervisor and command recovery.** During a real worker run: stop the supervisor abruptly through its owned
   mechanism, with an owner command pending in the inbox. Restart, then record worker adoption or a clean failure,
   no duplicate dispatch, and the command executed exactly once. Also do one real rollback promotion.
5. **Desktop closed and reopened mid-mission (A07).** Close the NEXUS app, not the IDE. Also record the
   API-unreachable → "Start local API" → restored flow (V07).
6. **Multi-project concurrency and the global cap.** Run dcc-auto and `nexus-r6-units` supervisors at the same time
   with `global_max_workers` set below their combined demand. Record `global_cap_wait`, slot reclaim and isolation
   re-checked. Include a project switch with a command in flight.
7. **Review loop from the UI (A05/WS1).** Send diff line notes from the UI as a correction, followed through to the
   worker's correction and the merge. Include worker `test.result` receipts (D41), a principal run with an end
   recorded (D44), and a per-task cancel from the UI.
8. **Record the delegated-mission runs.** Add EVIDENCE entries for W1, R2, W3, G4 and W5: tasks, sessions,
   corrections, independent verification. Then a 4-worker run (A06).
9. **Mobile loopback render.** Render `/app/` in a desktop browser at phone size (labelled "not a device"), and add
   replay and stale-clock refusals to `qualify_mobile_gateway.py`.
10. **LA11 screenshot checkpoint.** Projects, Settings and Quality; Mission Control active; mobile (loopback).
11. **Independent security and architecture review (OP8).** Use independent reviewers and adversarial tests over the
    M04 §10 list. Write a report with findings, fixes and regression tests.
12. **Local route re-run with D65's `options.timeout`.** Optional: bounded, and not a release gate (LAI §12, §15).

## 2. Owner actions outstanding

- Run the Trae-closed procedure, `docs/operations/IDE_CLOSED_QUALIFICATION.md` (OP6, A03).
- Visual acceptance of the NEXUS / Signal 2 screenshot pack (UX9, A20).
- High-DPI display session (V06).
- Approve a lock/sleep/reboot test window (OP9, R6h).
- Second Windows computer: run `dcc host discover` and a stub smoke test there (HO2, A19). Remote mobile
  qualification on the personal computer (HO5).
- Private network path for mobile (R3); outbound Web Push approval and preview policy (R4); real phone, B12 from a
  separate network (MB5).
- Codex login (ChatGPT entitlement) and Antigravity login (Google account), if adapter work needs them (U3, GL9).
  No billed API.
- Confirm Bionic's identity and whether it has any external control interface (UN4, U5).
- Standing: Fable, Gateway and paid benchmarks stay unauthorized (C3); no installer or distribution (C1).

## 3. Not started

- U1 ACP worker adapter.
- U3 Codex and Antigravity adapters.
- UN5 IDE integrations.
- WS3 visual regression.
- WS4 per-task previews.
- WS5 integrated terminal and conversation checkpoints.
- WS6 element inspection.
- GL3 goal hierarchy.
- GL7 goal durability across compaction and recovery.
- EP6 usage reporting.
- MB4/R5 passkey step-up (remote approvals).
- OP8 independent security review, and independent architecture qualification.
- A08 crash-injection suite; A12 native process lifecycle.
- V10/V11 soak (long histories).
- API-runtime / stale-API indication in the desktop.
