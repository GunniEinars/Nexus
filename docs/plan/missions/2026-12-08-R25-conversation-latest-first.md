

## Task section (R25A): Principal conversation opens on the latest page, principal-authored, executes owner mandate DECIDE9 §4 (D134)

**The problem (measured 2026-12-08).** In the real build the Principal view rendered its conversation only after about 20 s:
- `PrincipalWorkspace.tsx` loads the **whole** history from `after=0` (9,000+ items, 9 pages of 1,000) through `collectConversation`;
- it then repeats that full reload every 2 s.

**The API is already done (D134).** `GET /v1/projects/{id}/conversation?before=<seq>&limit=N` returns the **latest** N items with seq < before, in ascending order, plus:
- `earlier` (whether older items exist);
- `first_seq` (the cursor for the next older page).

`after=<seq>` incremental polling is unchanged.

| Id | Requirement | Write scope |
|---|---|---|
| **R25A** | Latest-first loading in the Principal view | `apps/desktop/src/views/PrincipalWorkspace.tsx`, `apps/desktop/src/principal/**`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, `apps/desktop/src/api/bridge.test.ts` |

1. **Bridge.** Add `conversationLatest(projectId, limit)` (`before=9007199254740991`) and `conversationBefore(projectId, firstSeq, limit)`, with types for `earlier` and `first_seq`.
2. **View.**
   - Open with `conversationLatest(…, 500)`.
   - Poll **only** `after=<last seq>` every 2 s and append; never reload the whole history.
   - "Show earlier" calls `conversationBefore(first_seq, 500)`, prepends, keeps the scroll position, and hides itself when `earlier` is false.
   - The session facts (`lastSession`) come from the loaded items. If the latest page holds no `session.started`, keep paging back until one is found or `earlier` is false, at most 10 pages.
   - Remove the full-history `collectConversation(…, 0)` from the view. Mission Control may keep its own bounded use.
3. **Tests** (vitest with a mocked bridge, D26):
   - with a 9,000-item history, the first render needs **one** request and shows the last turns and the session facts;
   - polling requests only `after=<last>`;
   - "Show earlier" prepends and disappears at the beginning;
   - a latest page without a session still finds the session by paging back.
4. Run `npx tsc --noEmit` and `npx vitest run` in `apps/desktop`.

**Write scope (D102):** only the files in your row, plus `reports/R25A.md`.

Commit with explicit paths; report; done file; stop.
