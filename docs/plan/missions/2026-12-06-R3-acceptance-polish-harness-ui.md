Delegated mission R3 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST, third wave): visual-acceptance defects, goal fields, and the Connections and Team Builder harness picture.

Tracked by goal **G-R3-acceptance** (level mission, mandate PERSIST). Its criteria are the merges of R3A–R3D. **These task ids were verified unused in this project before the goal was created.**

The same rules as missions R1 and R2 apply: `AGENTS.md`, the security boundaries listed in R1, D26, never read `state/logs/`, the model defaults, and no new dependency. Desktop work uses Signal 2 tokens only (V01); untrusted text is rendered as text. Tests: `npx vitest run` and `npx tsc --noEmit`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R3A** | Mission Control shows a short mission title | `apps/desktop/src/views/MissionControl.tsx`, its tests, and `apps/desktop/src/api/*` only if needed | — |
| **R3B** | Mobile visual defects | `apps/desktop/src/mobile/ProjectHome.tsx`, `apps/desktop/src/mobile/GoalsScreen.tsx`, `apps/desktop/src/mobile/mobile.css` and their tests | — |
| **R3C** | Goal fields in the desktop (GL3 completion, display side) | `apps/desktop/src/goals/GoalInspector.tsx`, `apps/desktop/src/goals/GoalForm.tsx`, `apps/desktop/src/goals/model.ts` and their tests | — |
| **R3D** | Harness availability in Connections and Team Builder | `apps/desktop/src/views/ConnectionsView.tsx`, `ConnectionsView.css`, `apps/desktop/src/views/TeamBuilder.tsx` and their tests | — |

## R3A — mission title

The current-mission card shows the delegated-mission provenance preface ("Delegated mission R2 (principal-authored…") as its headline (EVIDENCE: visual checkpoint 2026-12-06).
- Derive a short title: the text after the last `):` of the first line, else the first Markdown `#` heading, else the first sentence, capped at 120 characters.
- Show the provenance in smaller muted text.
- Tests: preface stripping, heading fallback, plain text, and length cap.

## R3B — mobile defects

From the 2026-12-05 checkpoint:
- the project-home worker line "Worker PH1ph1-plan-hold-model" lacks a separator between id and branch;
- the Goals card's link row ("inspect · pause · resume · review") renders as raw underlined monospace. Use the
  existing button or link styles.

Tests for both.

## R3C — goal fields

- The goal inspector shows the linked **mandate** (`spec.mandate`, D87) and any other `spec` fields as labelled text.
- GoalForm gains an optional "Mandate" field (an uppercase id such as PERSIST, validated by the same pattern as the
  API, `[A-Z][A-Z0-9-]{0,31}`), sent as `mandate` in `goal_create`.
- Tests: display, validation and submission.

## R3D — harness picture

The Connections view shows a "Coding harnesses" card from the host discovery data already returned by `/v1/host`:
- Kilo and Claude Code with version and status;
- ACP capability for Kilo (`kilo acp`; client implemented, D-R1D; integration pending);
- Codex and Antigravity as **not installed: owner action required**, linking to the research notes by path;
- Pi as research only.

Team Builder shows harness choices only for integrated harnesses (Kilo, Claude Code). Others appear disabled with
their reason. **No new API, and no change to Python.** Tests cover every state.

## Principal responsibilities, verification, stop conditions

As in mission R1: review each diff, reproduce the tests, merge one at a time.

Stop conditions:
- all merged, so the goal completes;
- the continuation guard blocks the goal;
- the owner pauses;
- a security boundary would be crossed.

No owner approvals are expected.
