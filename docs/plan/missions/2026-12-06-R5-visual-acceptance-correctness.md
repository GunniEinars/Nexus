Delegated mission R5 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate APPR4 §7 and §9, "convert implemented and partial requirements into operationally qualified requirements"): correctness defects found by the visual acceptance index.

Tracked by goal **G-R5-correctness** (level mission, mandate APPR4). Its criteria are the merges of R5A and R5B. **These task ids were verified unused in this project before the goal was created.**

Evidence: `docs/acceptance/VISUAL_ACCEPTANCE_INDEX_2026-12-06.md`, section "Defects to decide". The screenshots are under `docs/design/screenshots/2026-12-06/`. Read the index rows and the defect texts. The PNGs themselves are not needed.

The rules of mission R4 apply: AGENTS.md, protected files, no dependency changes, D26, never read `state/logs/`, model defaults, untrusted text as text, Signal 2 tokens. Tests: `npx vitest run` and `npx tsc --noEmit` in `apps/desktop`. **No change to Python or the API.** If the data needed is not in the existing API responses, stop and hand back.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R5A** | Desktop count consistency and mission title (index D2, D3, D4) | `apps/desktop/src/views/MissionControl.tsx`, `apps/desktop/src/views/quality.ts`, `apps/desktop/src/views/QualityView.tsx` and their tests | — |
| **R5B** | Mobile current mission, conversation freshness, project list (index D5, D6, D11) | `apps/desktop/src/mobile/ProjectHome.tsx`, `ConversationScreen.tsx`, `ProjectsScreen.tsx`, `mobile.css`, `client.ts` and their tests | — |

## R5A

- **D3.** Mission Control's "Test receipts" must use the **same** classification as the Quality view: one shared function in `quality.ts`. "Unknown" receipts are never counted as passing; they are shown as their own count.
  - Test: a fixture with passed, failed and unknown receipts gives identical numbers in both views.
- **D4.** "Attention items" and its "no failures, holds or drift" text must count failed test receipts (and any existing attention sources). "0" next to failing receipts is a correctness defect.
  - Test: failing receipts give non-zero attention, and the text names them.
- **D2.** The derived mission title is capitalised at its first letter (only when it starts with a lowercase letter), without changing the rest.
  - Test: preserved for titles that already start uppercase or with a digit.

## R5B

- **D5.** The mobile project home must show the current mission whenever the desktop does. Use the same source and rule as desktop Mission Control (read `MissionControl.tsx` and the snapshot fields it uses). "No active mission" may appear only when that rule finds none.
  - Test: a snapshot with an active mission shows its title and state.
- **D6.** The mobile conversation shows the **latest** principal messages, newest at the bottom, auto-scrolled. It refreshes on open and on the existing refresh path, has timestamps (relative and absolute on long-press or title), and keeps the composer visible. Find why both checkpoint sets showed the same five early messages (ordering, pagination or cache) and fix that cause.
  - Tests: ordering, the newest message present after refresh, timestamps.
- **D11.** On the mobile Projects list, the project name and slug are separate elements, with the slug on its own line in muted text. A long name is limited to two lines with an ellipsis, and the full name is in `title`.
  - Tests.

## Stop conditions

- Both merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
