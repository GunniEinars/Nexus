# R5B — Mobile current mission, conversation freshness, project list (D5, D6, D11)

Mission R5, task B. Desktop/TypeScript only; no Python, API, dependency or protected-file changes.

## Files changed

- `apps/desktop/src/mobile/ProjectHome.tsx` — D5 current mission.
- `apps/desktop/src/mobile/ProjectHome.test.tsx` — D5 tests.
- `apps/desktop/src/mobile/ConversationScreen.tsx` — D6 newest-first tail loading, timestamps, auto-scroll, pinned composer, explicit refresh.
- `apps/desktop/src/mobile/ConversationScreen.test.tsx` — D6 tests.
- `apps/desktop/src/mobile/ProjectsScreen.tsx` — D11 name/slug layout and `title`.
- `apps/desktop/src/mobile/ProjectsScreen.test.tsx` — D11 tests.
- `apps/desktop/src/mobile/client.ts` — `collectConversationTail` (tail discovery/paging), D6 root-cause fix.
- `apps/desktop/src/mobile/client.test.ts` — helper tests.
- `apps/desktop/src/mobile/mobile.css` — chat scroll container, sticky composer, message-time row, two-line project clamp.
- `reports/R5B.md` — this report.

`apps/desktop/src/views/MissionControl.tsx` was read only. The mobile rule is re-implemented locally, with comments naming the desktop `currentMission` selection and `missionTitle` it mirrors.

## Root causes found

### D5 — project home said “No active mission”

Two causes in `ProjectHome.tsx`:

1. It searched only the last **200** events (`RECENT_EVENTS = 200`). Desktop `MissionControl` runs on the last
   `MAX_EVENTS = 10,000` retained events (`shell/useProject.ts`). A mission delivered earlier than the mobile window
   was invisible, while desktop still had it.
2. Its fallback also accepted a `message`-mode `owner.instruction` as the mission. The required rule (and the
   desktop selection before its “latest instruction” fallback) is the latest `owner.instruction` whose
   `payload.mode !== "message"`; a chat message is not a mission.

The mission body is read from `conversation?after=seq-1&limit=5` (the gateway inlines `content`; there is no remote
`events/{seq}/content` route), with the instruction payload text only as a fallback. The title uses a local copy of
desktop `missionTitle`.

### D6 — both checkpoints showed the same five early messages

The conversation route only pages **forward**: `after` + ascending `next_after`, capped at 1000 per page. The old
screen walked it from sequence 0 with `MAX_PAGES = 20`, `PAGE = 500`, i.e. a fixed budget of 10,000 conversation
items. The conversation filter includes every `actor_role = principal` event, including each principal tool event, so
the history had grown past 10,000 items. The walk stopped inside the oldest 10,000 and never reached the current
mission; the only content-bearing items in that window were the five early “ORCH six tasks” messages. This is the same
class of defect recorded for the desktop bridge (`api/bridge.ts`: “a long history hid every message after the first
page”), but the mobile copy still had a hard cap.

Fix: `client.collectConversationTail` uses the snapshot `head_seq` to locate the newest conversation item with
one-item emptiness probes (exponential backward walk + binary search), then fetches one page back from it. The newest
item is always included regardless of history length; requests are bounded (`CONVERSATION_MAX_PAGES = 48`, tiny
probes). With no snapshot it falls back to the old bounded forward walk. Turns are sorted ascending, so the newest is
last; the thread auto-scrolls to a sentinel on open/refresh; the composer is sticky above the fixed tab bar; and every
turn shows a relative age with the absolute ISO time in `title` and on long-press.

### D11 — project name wrapping and slug

The name and slug were separate `span`s but inline inside a non-column parent, so the slug ran onto the name line
(“clone)dcc-auto”). The row is now a flex column: the slug is its own line with the muted token class, and the name is
clamped to two lines (`-webkit-line-clamp: 2` plus the standard `line-clamp: 2`) with the full name in `title`.

## Decisions made alone

- **Mirror the desktop retention bound (10,000) rather than the desktop’s initial 2,000-event load.** The desktop can
  grow its retained window live; 10,000 is the upper bound it keeps, so the mobile home now shows a mission whenever
  the desktop can. Cost: up to ten event pages on open (noted under limitations).
- **No remote `events/{seq}/content` route exists**, so mission text uses the conversation page (which inlines
  content) and only falls back to `payload.text`. No field/route is missing for the chosen rule.
- **Mission state** is the same operational status already shown in the hero plus the desktop-style eyebrow
  (“Current mission” / “Mission complete”), computed from `stateVisual` over the snapshot tasks.
- **Long-press duration 500 ms** (phone reveal of the absolute time); `title` always carries the ISO value.
- **Explicit refresh button** added to the conversation header so “the existing refresh path” is visible as well as
  the error-retry path; both increment the same reload counter.

## Commands and results (run in `apps/desktop` on the final head)

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit 0.
- `node node_modules/vitest/vitest.mjs run src/mobile/ProjectHome.test.tsx src/mobile/ConversationScreen.test.tsx src/mobile/ProjectsScreen.test.tsx src/mobile/client.test.ts`
  → 4 files passed; 74 passed, 1 skipped, 0 failed; exit 0.
- `node node_modules/vitest/vitest.mjs run` (whole suite) → 60 files passed; 753 passed, 1 skipped, 0 failed;
  exit 0.

Python is unchanged, so pytest was not run.

## Tests added (D26 legitimate + refused/empty paths)

- D5: active mission shows title + “Current mission” state; no instruction → “No active mission”; message-mode
  instruction alone → “No active mission”; a mission older than the previous 200-event window is still found.
- D6: oldest→newest order with newest last; 25,000-item history shows the newest message and not the early five
  (root-cause regression); refresh returning a newer item shows it last; absolute time in `title` and long-press;
  composer present.
- D11: name and slug separate elements, slug muted, full name in `title`.
- `collectConversationTail`: dense long history, sparse newest far from head, empty conversation, unknown head
  fallback, stalled cursor bound.

## Limitations / open questions

- **D5 payload cost:** the mobile home may fetch up to 10,000 events (ten 1,000-event requests) to match the desktop
  retention bound. If that proves heavy on a phone, a future task could page backwards only until a mission is found
  (the gateway has no `before`/tail parameter, so that needs either a new route field or a client-side progressive
  fetch).
- **D6 request count:** tail discovery is ~10–20 small one-item probes plus one 1,000-item page on a long project.
  It is bounded and small in bytes, but it is more requests than a single capped page.
- The visual fixes (composer pinning, two-line clamp, margins) were verified by class/structure tests and CSS
  inspection here; no headless-browser screenshot was taken in this worktree.
