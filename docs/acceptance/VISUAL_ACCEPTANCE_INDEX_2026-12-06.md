# Visual acceptance index — 2026-12-06 checkpoints

Purpose: the owner's visual acceptance of the 2026-12-06 checkpoints (APPR4 §7). The four screenshot sets are kept unchanged; this index only describes them.
Desktop: a native Tauri release build captured with `qualify_w3_ui.py` + `gallery_drive.mjs` (1600×1000). Mobile: `mobile_gallery.py`, headless Edge at 390×844, against the real loopback gateway with G6f pairing.
Active set: 10:20–10:28 UTC, while mission R2 ran (2 workers, 51/59 integrated). Idle set: after missions R1–R3 completed (0 workers, 63/64 integrated). Evidence: `docs/operations/EVIDENCE.md`, the "Visual checkpoint, active/idle state, 2026-12-06" sections.

Defects listed here are only those visible in the PNGs or already recorded in EVIDENCE. Outstanding items are named only on the screens they affect. Numbers in brackets such as [D3] refer to "Defects to decide".

## 1. Desktop — active (`checkpoint-active/`, 14 PNG)

| File | Section | State | Demonstrated workflow | Known defects | Outstanding functionality |
|---|---|---|---|---|---|
| [mission-control](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-mission-control.png) | Mission Control | active | Current mission R2 with 59 planned/51 integrated, 2 workers ring, KPI tiles, live team cards, needs-attention, work-by-state donut, event feed, "Talk to the principal". | Headline is the provenance preface, cut off with "…" [D1]. "Test receipts 28 passing · 3 failing" disagrees with Quality's 26/3/2 unknown [D3]. "Attention items 0 · no failures" while 3 receipts fail [D4]. Worker model cut off as "deepseek/deepse…" [D8]. | — |
| [team](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-team.png) | Team | active | Graph: principal → R2D and R2WC, with advisor and supervisor shown. Worker detail panel (branch, model, elapsed, "Open latest run R2D-1"). Scrollable member list. | Large empty area below the graph [D13]. The latest-activity text "Worker R2D: Usage observed" is a low-level step, not a meaningful activity. | — |
| [activity](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-activity.png) | Activity | active | Plain-language event timeline with filters (All/Important/Workers/Principal/Owner/Errors 3; kind, task, role, provenance), search, and a low-level toggle. | None seen. | — |
| [plan](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-plan.png) | Plan | active | Critical path R1E. Outstanding 7, running 2, integrated 51. Dependency graph with outstanding/all/critical filters. Harness-state board (RUNNING, READY, WORKER_DONE, CANCELLED, MERGED). | The graph shows one column of nodes with no visible arrows and a mostly empty canvas. The graph says "Submitted" where the board column says WORKER_DONE [D7]. | — |
| [runs](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-runs.png) | Runs & review | active | Run list (worker and principal runs, with model, age and status icon). The detail pane asks the owner to select a run. | The right two-thirds is empty until a run is selected; nothing is selected by default. | — |
| [visual-feedback](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-visual-feedback.png) | Visual feedback | active | "Capture running build" with optional task and label. Two capture cards (title, package, revision, feedback count, review state). | The only captures are from 2026-12-05 ("revision unknown", "not reviewed"); the current build has none. The "not reviewed" pill is clipped by the card's bottom edge [D9]. | External screenshot import, before/after and task linking (R4G). Element inspector not wired in. Native visual-regression baselines (R4F). |
| [quality](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-quality.png) | Quality | active | Evidence window 09:11–10:26. KPI tiles, integration throughput chart and table, run outcomes donut, test-results table with provenance, corrections after review. | Counts 26 passed / 3 failed / 2 unknown, while Mission Control shows 28/3 [D3]. The "Failures 0" tile appears next to 3 failed receipts [D4]. | Native visual-regression baselines (R4F). |
| [projects](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-projects.png) | Projects | active | Five project cards (supervisor state, base branch, events, runtime, path; Open, Start supervisor, Archive) and "Register a project". dcc-auto is current and dispatch is paused. | Temp-folder paths are cut off with "…" [D8]. The events value shows "unknown" for two projects. | — |
| [connections](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-connections.png) | Connections | active | This computer (host, OS, CPU, memory, GPU, data root), the read-only host resource policy, and a harness table (Claude Code and Kilo found; Codex, Gemini and opencode not found). Rediscover. | Harness paths cut off ("…\.local\bin\cl…") [D8]. "This computer" is repeated as its own subtitle. The OS value wraps mid-token. Discovery was 17 h old [D12]. | Codex not installed; Antigravity not listed at all in this build. |
| [team-builder](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-team-builder.png) | Team Builder | active | Principal (claude-code/opus) and worker (kilo/deepseek-flash) model and effort, with Apply and Set effort. Capacity (max 3, local 1). Restore owner-approved defaults. | "Fill a valid value to send capacity" is shown even though valid values are filled in [D13]. | Harness choice per role is not shown in this build. |
| [settings](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-settings.png) | Settings | active | Settings nav (9 groups), value-label legend, Appearance (theme and motion), and the start of Providers & models. | None seen. | — |
| [principal-chat](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-principal-chat.png) | Principal — Chat | active | Conversation with grouped tool calls and activation markers, "Principal is working" banner, and Chat composer with model/effort. Side panel: session, Stop principal, team now, recent integrations, goals. | Session id, worker models and composer hint are cut off with "…" [D8]. | Integrated terminal (R4A), not in any screenshot. |
| [principal-plan](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-principal-plan.png) | Principal — Plan | active | Plan mode composer with "Execute directly" checkbox; same conversation and side panel. | Composer hint cut off ("…scopes, risks, verif…") [D8]. | — |
| [principal-goal](../design/screenshots/2026-12-06/checkpoint-active/nexus-state-principal-goal.png) | Principal — Goal | active | Goal form: title, level, parent, priority, outcome, criteria ("Add criterion"), "Create goal" (disabled until valid). | The form covers the end of the conversation; the last line is clipped ("Merging (docs") [D10]. No Mandate field yet (added by R3C, see the idle set). | Goal budgets and limits (R4H). |

## 2. Desktop — idle (`checkpoint-idle/`, 14 PNG)

| File | Section | State | Demonstrated workflow | Known defects | Outstanding functionality |
|---|---|---|---|---|---|
| [mission-control](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-mission-control.png) | Mission Control | idle | "Mission complete" with a short title, provenance in muted text, 64 planned/63 integrated, 0 workers "Idle · Ready for a mission". Team-at-rest card with recent workers; "Nothing needs you". | R3A fix confirmed [D1]. The derived title starts mid-sentence in lowercase ("visual-acceptance defects, …") [D2]. "19 passing · 0 failing" against Quality's 18 passed + 1 unknown [D3]. Cut off: "model observed on ne…", "deepse…" [D8]. | — |
| [team](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-team.png) | Team | idle | Team at rest: 63 runs completed of 71, 63 integrated, 9 handbacks, 0 corrections. Recent-worker tiles. Principal detail (6 delegations, 9 handbacks, 12 integrations). Member list. | Empty area below the at-rest card [D13]. | — |
| [activity](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-activity.png) | Activity | idle | Timeline of R3 completion: integrations, supervisor stop and start, principal messages, tests passed (699 passed). Errors 0. | The label "Goal: state" (11:38:24) reads as a raw event kind. | — |
| [plan](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-plan.png) | Plan | idle | Critical path "none", outstanding 0, integrated 63. The graph's empty state points to the board. Board: CANCELLED 1 (F1), MERGED 63. | None seen. The arrow drawing from [D7] cannot be re-checked here, because nothing is outstanding. | — |
| [runs](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-runs.png) | Runs & review | idle | Run list headed by principal activations and the R3 worker runs, all with success marks. | Same empty detail pane as in the active set; no run is selected by default. | — |
| [visual-feedback](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-visual-feedback.png) | Visual feedback | idle | Same as active: capture form and the same two 2026-12-05 captures. | Same as active, unchanged [D9]. | R4G import, before/after and task linking. Element inspector not wired in. R4F baselines. |
| [quality](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-quality.png) | Quality | idle | Evidence window 10:21–11:50. 12 integrated, 12 first pass, 0 corrections or failures, 19 receipts. Throughput chart, 15 runs exited cleanly, test table (vitest 699 passed). | 18 passed / 0 failed / 1 unknown, while Mission Control shows 19 passing [D3]. | R4F baselines. |
| [projects](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-projects.png) | Projects | idle | Same cards as active. dcc-auto is "running" (no longer paused), with 15,606 events and runtime 622214dc08a7. | Same path truncation and "unknown" events as active [D8]. | — |
| [connections](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-connections.png) | Connections | idle | New "Coding harnesses" card (R3D): Kilo and Claude Code integrated (Kilo ACP integration pending). Codex and Antigravity "Not installed — owner action required", with research-note paths. Pi research only. Gemini and OpenCode have no adapter. | Same subtitle repetition and OS wrap as active. Discovery 19 h old [D12]. | Codex and Antigravity not installed or not logged in (owner action). Kilo ACP integration pending. |
| [team-builder](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-team-builder.png) | Team Builder | idle | As active, plus "Harness availability": principal harness radio list (Claude Code current; Codex and Antigravity disabled with reasons). | None seen in the visible area. Capacity is now below the fold. | Switching a role's harness is "not yet supported" (stated on the screen). Codex and Antigravity unavailable. |
| [settings](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-settings.png) | Settings | idle | Identical to active. | None seen. | — |
| [principal-chat](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-principal-chat.png) | Principal — Chat | idle | The principal's R3 completion report (checks run, goal state, open decisions #10, #13, #15, #16, #17). Idle principal with "New session"; Team now shows 0 workers. | Session id and composer hint are cut off [D8]. | Integrated terminal (R4A); decision #15 shown here concerns its dependencies. |
| [principal-plan](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-principal-plan.png) | Principal — Plan | idle | Plan mode with "Execute directly", over the same report. | Composer hint cut off [D8]. | — |
| [principal-goal](../design/screenshots/2026-12-06/checkpoint-idle/nexus-state-principal-goal.png) | Principal — Goal | idle | Goal form now includes "Mandate (optional)" with the PERSIST placeholder (R3C); other fields as in the active set. | The form overlaps the conversation; "Open decisions for you" is half-hidden behind the mode bar [D10]. | Goal budgets and limits (R4H). |

## 3. Mobile — active (`checkpoint-active-mobile/`, 7 PNG, 390×844)

| File | Section | State | Demonstrated workflow | Known defects | Outstanding functionality |
|---|---|---|---|---|---|
| [pairing](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-pairing.png) | Pairing | active | Enter the one-time pairing secret (masked) and press Pair; a note says the secret is never stored. | None seen. | — |
| [pairing-code](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-pairing-code.png) | Pairing code | active | Six-digit device code with T9B guidance (Connections → Mobile devices, or `dcc remote pending`) and waiting state. | None seen. | — |
| [projects](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-projects.png) | Projects | active | One project, dcc-auto, with the badge "running · paused" and a chevron that opens it. | The name wraps over 5 lines, and the slug joins the name with no space ("clone)dcc-auto") [D11]. | — |
| [project-home](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-project-home.png) | Project home | active | Header "Paused · 2 running", hold-to-confirm emergency stop, current mission card, Goals link, two workers with branch and model, and the bottom tab bar. | "Current mission: No active mission" while the desktop shows mission R2 running [D5]. Branch names break mid-word. | — |
| [conversation](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-conversation.png) | Conversation | active | Read principal messages as cards. | Shows five early "ORCH six tasks" messages, not R2-era messages. No timestamps. No composer or tab bar in the frame. The right margin is wider than the left [D6]. | — |
| [controls](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-controls.png) | Controls | active | Emergency stop, plus Work: Pause, Drain, Stop and Resume ("Resume asks first"). Principal reasoning-effort chips (Model default, low, medium, high). | Pause and Resume look the same, although the project is paused; the current state is not shown here. | — |
| [goals](../design/screenshots/2026-12-06/checkpoint-active-mobile/nexus-mobile-goals.png) | Goals | active | Goal list with status (complete, active), criteria counts, and per-criterion "satisfied" badges; Refresh; back arrow. | Every criterion has the same generic title "task merged". No space between the "3 of 3 criteria satisfied" line and the first criterion. | Goal budgets and limits (R4H). |

## 4. Mobile — idle (`checkpoint-idle-mobile/`, 7 PNG, 390×844)

| File | Section | State | Demonstrated workflow | Known defects | Outstanding functionality |
|---|---|---|---|---|---|
| [pairing](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-pairing.png) | Pairing | idle | Identical to active. | None seen. | — |
| [pairing-code](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-pairing-code.png) | Pairing code | idle | New code 244872; otherwise identical to active. | None seen. | — |
| [projects](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-projects.png) | Projects | idle | dcc-auto shows "running". | The name still wraps (3 lines), and the slug still joins it with no space [D11]. | — |
| [project-home](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-project-home.png) | Project home | idle | "Idle · Ready for a mission", 0 workers, "No worker is running right now", "Nothing needs you", and the start of Recent integrations (3). | None seen. "No active mission" agrees with the idle state. | — |
| [conversation](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-conversation.png) | Conversation | idle | Identical to active. | The same five early messages are shown, while the desktop shows the R3 completion report [D6]. | — |
| [controls](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-controls.png) | Controls | idle | Identical to active. | None seen. | — |
| [goals](../design/screenshots/2026-12-06/checkpoint-idle-mobile/nexus-mobile-goals.png) | Goals | idle | G-R1-roadmap is now "complete", 5 of 5 criteria. | Same generic "task merged" titles as active. | Goal budgets and limits (R4H). |

## Defects to decide

1. **[D1] The Mission Control headline is the provenance preface.** It reads "Delegated mission R2 (principal-authored…" and is cut off.
   - Severity: cosmetic.
   - Files: desktop active `nexus-state-mission-control.png`.
   - Status: **fixed in idle (R3A).**
2. **[D2] The derived mission title starts mid-sentence in lowercase** ("visual-acceptance defects, goal fields, …").
   - Severity: cosmetic.
   - Files: desktop idle `nexus-state-mission-control.png`.
   - Status: new in idle, not fixed.
3. **[D3] Mission Control and Quality give different test-receipt counts.** Mission Control seems to count "unknown" receipts as passing: active 28/3 against 26 passed, 3 failed, 2 unknown; idle 19/0 against 18 passed, 1 unknown.
   - Severity: correctness.
   - Files: `nexus-state-mission-control.png` and `nexus-state-quality.png`, both sets.
   - Status: not fixed.
4. **[D4] "Attention items 0 · no failures, holds or drift" and "Failures 0" appear next to 3 failed test receipts** (Activity also shows Errors 3).
   - Severity: correctness.
   - Files: desktop active `nexus-state-mission-control.png`, `nexus-state-quality.png`, `nexus-state-activity.png`.
   - Status: cannot be re-checked in idle (0 failing).
5. **[D5] Mobile project home shows "No active mission" while mission R2 is running** on the desktop.
   - Severity: correctness.
   - Files: mobile active `nexus-mobile-project-home.png`.
   - Status: cannot be re-checked in idle (no mission is running).
6. **[D6] Mobile Conversation shows the same five early principal messages in both sets, not the latest ones.** It also has no timestamps, no composer in the frame, and an uneven right margin.
   - Severity: usability.
   - Files: `nexus-mobile-conversation.png`, both mobile sets.
   - Status: not fixed.
7. **[D7] The Plan dependency graph draws one column of nodes with no visible arrows**, on a mostly empty canvas. Its "Submitted" labels do not match the board's WORKER_DONE column.
   - Severity: usability.
   - Files: desktop active `nexus-state-plan.png`.
   - Status: cannot be re-checked in idle (nothing outstanding).
8. **[D8] Values are cut off with an ellipsis across the desktop:**
   - model ids ("deepseek/deepse…");
   - session id ("92eae73a-7f26…");
   - harness and project paths;
   - "model observed on ne…";
   - composer hints.
   - Severity: cosmetic.
   - Files: Mission Control, Principal (all modes), Projects and Connections, both sets.
   - Status: not fixed.
9. **[D9] Visual feedback has only two captures from 2026-12-05**, both "revision unknown" and "not reviewed", and the "not reviewed" pill is clipped by the card edge.
   - Severity: cosmetic.
   - Files: `nexus-state-visual-feedback.png`, both sets.
   - Status: not fixed.
10. **[D10] In Principal Goal mode, the goal form covers the end of the conversation**, and the last line is clipped behind the mode bar.
    - Severity: cosmetic.
    - Files: `nexus-state-principal-goal.png`, both sets.
    - Status: not fixed.
11. **[D11] On the mobile Projects list, the long project name wraps 3–5 lines** and the slug joins the name with no space ("clone)dcc-auto").
    - Severity: cosmetic.
    - Files: `nexus-mobile-projects.png`, both mobile sets.
    - Status: not fixed.
12. **[D12] Small Connections issues:** host discovery is 17–19 h old, "This computer" is repeated as its own subtitle, and the OS string wraps mid-token.
    - Severity: cosmetic.
    - Files: `nexus-state-connections.png`, both sets.
    - Status: not fixed.
13. **[D13] Empty space and a misleading hint:**
    - large empty areas below the Team graph and the at-rest card;
    - Team Builder shows "Fill a valid value to send capacity" even though valid values are present.
    - Severity: cosmetic.
    - Files: `nexus-state-team.png` (both sets), active `nexus-state-team-builder.png`.
    - Status: not fixed.
14. **[D14] The R3B mobile defects cannot be seen in either set.** EVIDENCE records them as fixed in the idle set (the Goals link row and the worker id/branch separator, from the 2026-12-05 checkpoint). But the active mobile project home already shows the standard Goals card and separate id/branch lines, so these two sets cannot show the before/after.
    - Severity: none; recorded for the owner's information.
    - Status: R3B fix as recorded; no defect visible.

## How to record acceptance

Reply with one verdict for each section (desktop: Mission Control, Team, Activity, Plan, Runs & review, Visual feedback, Quality, Projects, Connections, Team Builder, Settings, Principal Chat/Plan/Goal; mobile: Pairing, Pairing code, Projects, Project home, Conversation, Controls, Goals): **accepted** or **needs change**. Add a decision for each item in "Defects to decide": fix now, queue, or accept as is. The principal records the verdicts verbatim as a DECISIONS entry and a matching `docs/operations/EVIDENCE.md` entry that cites this index and the four set paths. Items marked "needs change" become tasks in the next mission. The screenshot sets themselves stay unchanged.
