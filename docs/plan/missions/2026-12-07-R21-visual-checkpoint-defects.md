Delegated mission R21 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates LEAD and GROQ §12, the visual package): fix the desktop defects found by the 2026-12-07 visual checkpoint.

Tracked by goal **G-R21-visual-defects** (level mission, mandate LEAD). Its criterion is the merge of R21A.

The rules of mission R4 apply. Do not edit Python: the backend answers correctly, as verified by the principal against the live API.

**Evidence.**
- The release build at `79f8f0f` was driven read-only by `docs/operations/probes/gallery_drive.mjs` against dcc-auto. The screenshots are in `docs/design/screenshots/2026-12-07/checkpoint-lead/`.
- Three failures:
  1. **Principal Chat, Plan and Goal: "content did not render".** `nexus-state-principal-chat.png` shows an empty conversation, and the context panel shows model, session and last activation as *unknown*. Yet `GET /v1/projects/dcc-auto/conversation` returns about 9,000 items in 9 pages of 1,000 (0.6 s in total), with principal `session.started` events through today.
     - `PrincipalWorkspace.tsx:192` reloads the **whole** conversation from `after=0` every 2 s (`collectConversation`, up to 50 pages).
     - `lastSession` scans the items for `session.started` with `actor_role === "principal"`.
     - Find why nothing renders at this size. Likely candidates: the cost of the full reload every 2 s and re-render, a turn-building or windowing bug with large histories, or an item shape that throws.
     - Fix it properly: load the tail first, then fetch incrementally (`after = last seq`) instead of the full history on every poll, and keep "load earlier" paging.
  2. **Connections, Codex card:** "rendered no status levels" (`nexus-state-connections-codex.png`; selectors `section[data-harness-detail='codex']`, `tr[data-level]`). Find which data the card expects (`GET /v1/host` profile, `/v1/services`) and why no level rows appear. Render an explicit "unknown" or "not probed" row rather than nothing.
  3. **Runs & review, Files tab of run R19B-1:** "the Files listing did not load" (`nexus-state-review-files.png` still shows the Timeline tab). `GET /v1/projects/dcc-auto/tasks/R19B/tree` answers in 0.24 s with entries. Check the tab switch (`role=tab data-tab='files'`) and `review/FileBrowser.tsx` loading.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R21A** | Fix the three defects with regression tests | `apps/desktop/src/views/PrincipalWorkspace.tsx`, `apps/desktop/src/principal/**`, `apps/desktop/src/views/ConnectionsView.tsx`, `apps/desktop/src/connections/**`, `apps/desktop/src/views/RunsView.tsx`, `apps/desktop/src/views/RunInspector.tsx`, `apps/desktop/src/review/**`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/bridge.test.ts` | — |

## R21A

- For each defect, write a vitest regression test that fails before the fix and passes after it:
  - a conversation fixture of at least 9,000 items, with principal sessions near the end, renders the last turns and the session facts;
  - the Codex card with an empty or partial profile still renders level rows or an explicit unknown row;
  - the Files tab loads the listing after the tab switch.
- Keep the D26 rule: the legitimate path is tested, not only the failure.
- If you hold the native lane (`{PYTHON} {ORCH} heavy acquire --lane native`), you may verify in the real build with `native.py`. This is optional; the principal re-runs the gallery after the merge.
- Run `npx tsc --noEmit` and `npx vitest run` in `apps/desktop`.

## Checks and report

- Write scope (D102): only the files in your row, plus `reports/R21A.md`.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
