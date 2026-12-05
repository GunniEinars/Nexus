# G4D — Mobile goal controls

Mission G4, task 4 of 4. TypeScript only; no Python, Rust, npm dependency or changes outside the write scope. Depends
on G4A (`../goals/model`, read-only here); independent of G4B/G4C.

## Files changed

- `apps/desktop/src/mobile/GoalsScreen.tsx` (new) — `GoalsScreen` inspection and the three remotely allowed commands.
- `apps/desktop/src/mobile/GoalsScreen.test.tsx` (new) — required behaviour tests with a fake `MobileClientLike`.
- `apps/desktop/src/mobile/main.tsx` — only the `goals` route: route comment, import, `Route` union member,
  `matchRoute`, and the render-switch case.
- `apps/desktop/src/mobile/main.test.tsx` — one added `it` asserting the goals route and the invalid-id fallbacks.
- `apps/desktop/src/mobile/ProjectHome.tsx` — one `<a href="/app/p/<id>/goals">` row link.
- `reports/G4D.md` — this report.

No other file was touched. `apps/desktop/dist-mobile/` was produced by the mobile build check and is git-ignored; it was
not committed. `docs/DECISIONS.md` was not edited because the task's write scope is the mobile files above (D60 already
records mobile goal controls).

## Behaviour

`GoalsScreen({ client, projectId, onBack?, onPairAgain? })`:

- Loads `client.get<GoalsInfo>(projectPath(projectId, "/goals"))`.
- Loading, and errors through `ErrorNotice`/`describeError` (all `MobileError` kinds; Retry for load failures, Pair
  again when the device is revoked).
- `schema: "pre-v4"` renders "Goals are not available for this project yet" with no actions at all (not even Refresh).
- Empty `goals` renders "No goals yet" (Refresh still available).
- Otherwise a flat list of `goalTree` with indentation. Each goal shows its title (text), id, state badge
  (`stateTone` → existing `mt-tone-*` classes), `progressText`, `blocked_reason`, and each criterion with kind, a
  plain-words spec and its state.
- Actions, each through the existing `ConfirmSheet` and sent only from its confirm, with `{confirmed: true}`:
  - Pause for `active` goals → `goal_pause {goal}`;
  - Resume for `paused`/`blocked` goals → `goal_resume {goal}`;
  - Accept/Reject for `owner_review` criteria that are not `satisfied` while the goal is not `complete`/`cancelled`
    → `goal_review {goal, criterion, decision, note?}`, with an optional single-line note.
- After success: `role="status"` text "Accepted — not yet executed", then a refetch. A busy guard allows one command
  per confirmation. No create/edit/cancel or completion control exists anywhere.
- All gateway text is rendered as React text; no `dangerouslySetInnerHTML`, `innerHTML` or `eval`.

## Decisions made alone

1. **No background polling.** Polling every ≤ 15 s was optional. I kept only the required Refresh button so the screen
   makes no unsolicited requests and tests stay deterministic. Reload after a successful command still happens.
2. **Blocked reason is rendered verbatim, without a "Blocked:" prefix**, in the existing amber `mt-warning` surface.
   The state badge already says `blocked`, and keeping the reason as its own text node guarantees untrusted text is a
   single React text child (the malicious-text test asserts exactly this).
3. **Plain-words criterion text is a small local helper.** `criterionPlain` is not exported by the read-only
   `../goals/model`; reimplementing the labels locally avoids editing it. Unknown kinds render "Criterion details
   unknown" rather than guessing.
4. **Pre-v4 is action-free.** The Refresh control is hidden for `pre-v4`, matching "no actions" literally.
5. **A back button, not the bottom nav.** The spec passes `onBack`, and `NavTarget`/`BottomNav` are out of scope, so the
   screen uses `ScreenHeader onBack` and `mt-main is-notabbed`.
6. **Goal hierarchy reuse.** Indentation depth comes from `goalTree` and `calc(<depth> * var(--s-4))`; no nesting
   logic is duplicated.
7. **Note field.** Single-line `mt-input`, capped at 2000 characters (the backend `note` limit), trimmed and omitted
   entirely when blank, so the command args match the contract exactly.
8. **ProjectHome link styling.** The link reuses the existing `.mt-project` row (`mt-project-name` / `mt-project-id`)
   so it is a ≥ 44 px touch target without new CSS; `main.tsx`'s existing anchor handler performs client-side
   navigation.

## Commands and results (from `apps/desktop`, final head)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0 (no output).
- `node node_modules/vitest/vitest.mjs run src/mobile/GoalsScreen.test.tsx src/mobile/main.test.tsx src/mobile/ProjectHome.test.tsx`
  — 3 files passed, 28 tests passed, exit 0 (development run before the whole suite).
- `node node_modules/vitest/vitest.mjs run` (whole suite) — 41 files passed, 428 tests passed, 1 skipped (429 total),
  exit 0; duration 47.81 s.
- `node node_modules/vite/bin/vite.js build -c vite.mobile.config.ts` — built in 21.12 s, exit 0.
  `dist-mobile/assets/mobile-*.js` = **463.91 kB** (gzip 143.08 kB); CSS = 37.36 kB (gzip 8.88 kB).

## `git diff main -- apps/desktop/src/mobile/main.tsx apps/desktop/src/mobile/ProjectHome.tsx`

```diff
diff --git a/apps/desktop/src/mobile/ProjectHome.tsx b/apps/desktop/src/mobile/ProjectHome.tsx
index dbd12fb..e95dd64 100644
--- a/apps/desktop/src/mobile/ProjectHome.tsx
+++ b/apps/desktop/src/mobile/ProjectHome.tsx
@@ -179,6 +179,11 @@ export function ProjectHome({ client, projectId, projectName, onNavigate, onPair
               </div>
             </section>
 
+            <a className="mt-project" href={`/app/p/${encodeURIComponent(projectId)}/goals`}>
+              <span className="mt-project-name">Goals</span>
+              <span className="mt-project-id">inspect · pause · resume · review</span>
+            </a>
+
             <section className="mt-card" aria-label="Workers now">
               <div className="mt-card-head">
                 <h2 className="mt-card-title"><Users size={16} aria-hidden /> Workers now</h2>
diff --git a/apps/desktop/src/mobile/main.tsx b/apps/desktop/src/mobile/main.tsx
index 36053fe..d448602 100644
--- a/apps/desktop/src/mobile/main.tsx
+++ b/apps/desktop/src/mobile/main.tsx
@@ -11,6 +11,7 @@
 //   /app/p/:id             project home
 //   /app/p/:id/chat        conversation
 //   /app/p/:id/controls    owner controls
+//   /app/p/:id/goals       goal inspection and pause/resume/review
 //   /app/p/:id/diff/:task  read-only task diff
 // Anything else, and any invalid id, resolves to /app/. Project and task ids are untrusted strings from the URL and
 // are only accepted when they match the gateway's own id shapes.
@@ -29,6 +30,7 @@ import { ProjectHome } from "./ProjectHome";
 import { ConversationScreen } from "./ConversationScreen";
 import { ControlsScreen } from "./ControlsScreen";
 import { DiffScreen } from "./DiffScreen";
+import { GoalsScreen } from "./GoalsScreen";
 
 const APP_ROOT = "/app/";
 const PROJECT_ID = /^[a-z0-9][a-z0-9-]{1,39}$/;
@@ -40,6 +42,7 @@ export type Route =
   | { name: "home"; projectId: string }
   | { name: "chat"; projectId: string }
   | { name: "controls"; projectId: string }
+  | { name: "goals"; projectId: string }
   | { name: "diff"; projectId: string; taskId: string };
 
 /**
@@ -60,6 +63,7 @@ export function matchRoute(pathname: string): Route {
   const section = rest[2];
   if (rest.length === 3 && section === "chat") return { name: "chat", projectId };
   if (rest.length === 3 && section === "controls") return { name: "controls", projectId };
+  if (rest.length === 3 && section === "goals") return { name: "goals", projectId };
   if (rest.length === 4 && section === "diff" && TASK_ID.test(rest[3])) {
     return { name: "diff", projectId, taskId: rest[3] };
   }
@@ -268,6 +272,16 @@ export function MobileApp({ client, store, initialSecret = null }: MobileAppProp
           />
         );
         break;
+      case "goals":
+        screen = (
+          <GoalsScreen
+            client={guarded}
+            projectId={route.projectId}
+            onBack={() => navigate(`/app/p/${route.projectId}`)}
+            onPairAgain={goPair}
+          />
+        );
+        break;
       case "diff":
         screen = (
           <DiffScreen
```

## Tests covered by `GoalsScreen.test.tsx`

- Renders goal state, progress text, blocked reason, criterion kind and plain-words spec.
- Pause: nothing until the sheet confirm; confirm sends exactly one `goal_pause` with `{confirmed: true}`; Cancel sends
  nothing; status text after success.
- Resume: nothing until the sheet confirm; sends exactly one `goal_resume`.
- Accept: sends exactly one `goal_review` with `decision: "accept"`.
- Reject: sends exactly one `goal_review` with `decision: "reject"` and the optional note.
- Asserts the absence of any button or link named create / new goal / edit / cancel goal / complete.
- Unauthorized (revoked) → re-pair notice and Pair again callback; forbidden; disabled; network → Retry refetches;
  `pre-v4` → the unavailable message with no buttons.
- A malicious title and blocked reason render as text, with no injected `script`/`img` element.

## Limitations / open questions

- There is no live polling, so a goal changed on the workstation appears only after Refresh (or after a command's
  refetch). This is within the optional-polling allowance.
- The mobile build result is a Vite production build, not a real-device or CSP/browser check.
- `criterionPlain` is duplicated locally because the merged G4A model does not export it; exporting it later would let
  the desktop inspector and mobile share one formatter.
- The confirmation sheet is reused unchanged; the optional review note is a plain input. No visual review on a phone
  was performed in this run.
