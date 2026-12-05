# W3C — Visual feedback workspace view and App integration

## What changed

- `apps/desktop/src/views/VisualView.tsx` (new): the Visual feedback workspace.
  - Gallery from `bridge.visualCaptures(projectId)` in the order the bridge returns (newest first), with a Refresh
    button and a 5 s poll that is cleared on unmount and re-created on project change.
  - Lazy thumbnails through `bridge.visualImage` for rendered cards only, cached per project/capture/file, with a
    placeholder while loading and "Image unavailable" for a null result.
  - Card metadata: `created_utc`, package ("unknown" when missing), task ("no task" when missing), short revision
    (7 characters) or "revision unknown", feedback count and a review badge (accepted / rejected / not reviewed).
  - Capture form: optional task select over `snapshot.tasks` ("No task" default), optional label (≤ 200), submits
    `visual_capture` with empty keys omitted. Shows "Capture requested — accepted by NEXUS…", refreshes the gallery,
    and changes the notice to the number of new captures when the gallery count grows after a refresh.
  - Detail: full image, untrusted window title as plain React text, package/task/revision/size, `AnnotationCanvas`
    with Box/Arrow/Note/Select toggle buttons (`aria-pressed`), "Link to task" defaulting to the capture task,
    "Compare with…" over the other captures (older first) with an overlaid before/after frame and a 0..100
    "Before/after split" range, owner note (≤ 4000, code-point counter), validation errors as text, one guarded
    `visual_feedback` submit, draft clearing and the "Sent — accepted by NEXUS…" status.
  - Past feedback: annotated image via `visualImage(projectId, captureId, record.annotated)`, note or "no note",
    annotation count, task, `compare_to`, `message_id`, `created_utc`, plus an optional "Open read-only" view of the
    record's annotations on the original through `AnnotationCanvas readOnly`.
  - Review: optional note, Accept/Reject guarded submits of `visual_review`, current review from `capture.review`,
    and "Review sent — accepted by NEXUS".
  - States: loading, load error (`role="alert"` + Retry), no project ("Select a project"), no captures (explains
    the native-lane scope, D58), and "Image unavailable" for null images.
- `apps/desktop/src/views/VisualView.css` (new): Signal 2 tokens only, all classes prefixed `vv-`, no colour literals.
- `apps/desktop/src/views/VisualView.test.tsx` (new): 13 tests covering the required gallery, truth, untrusted-text,
  capture, drafting/sending, rejection, review, past feedback, state and polling cases plus the App integration.
- `apps/desktop/src/App.tsx`: only the allowed additions — `ScanEye` on the existing lucide import, the `VisualView`
  import, one `SECTIONS` entry directly after `"runs"`, and the one visual section render next to the other
  Engineer/Workspace section renders.
- `apps/desktop/src/App.test.tsx`: only the shortcut-number shifts — Alt+8 for Quality, Alt+9 now Projects (with the
  Alt+0 "stays put" check), Alt+8 in the Quality test, and Settings opened by its sidebar button instead of Alt+9.

## Decisions made alone

1. **Compare slider implementation.** A 0..100 range labelled "Before/after split" clips an overlaid before image
   from the left; the after image is the base. Captures offered for comparison are the *other* captures sorted by
   `created_utc` ascending (older first). Visible text names which side is before and which is after.
2. **Thumbnail cache key.** Cached per `project + capture + file`, not only capture id, because the same capture has
   an original and annotated variants (`fbN.png`); this still satisfies "cached per capture id" and avoids serving an
   annotated image as a thumbnail.
3. **"New capture arrived" outcome.** On request the current gallery length is recorded; after any refresh a larger
   count replaces the request notice with "Capture received — N new captures added to the gallery." This is the
   count-change signal the spec asked for and needs no extra API.
4. **Capture and review rejections also render `role="alert"`.** The spec mandates this only for `visual_feedback`;
   applying the same truthful error surface to the other two submits keeps the view consistent and never hides a
   rejected command.
5. **The native-lane explanation appears twice on an empty gallery** (capture-form hint and empty-state detail). The
   capture form stays available when the gallery is empty, so both surfaces need the D58 scope explanation.
6. **Read-only past feedback is implemented** even though the spec says "may": it reuses the already-loaded original
   image and `AnnotationCanvas readOnly`, so there is no extra bridge call.
7. **Note length counts Unicode code points** (`[...note].length`) to match the backend's `len()`, and the input also
   carries `maxLength={MAX_NOTE}` for the browser's own limit.
8. **App placement follows the neighbours.** The render sits inside the existing `selected && snap` block; the view
   itself also renders "Select a project" when given a null project (covered by a direct-render test).

## Commands and results (run in this session, from `apps/desktop`)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no diagnostics.
- `node node_modules/vitest/vitest.mjs run src/views/VisualView.test.tsx` — 1 file passed, 13 tests passed.
- `node node_modules/vitest/vitest.mjs run` — 39 test files passed; 381 passed, 1 skipped, 0 failed (382 total).

The full suite includes the V01 colour-literal scan and the Signal 2 contrast tests; both passed.

## `git diff main -- apps/desktop/src/App.tsx`

```diff
diff --git a/apps/desktop/src/App.tsx b/apps/desktop/src/App.tsx
index dc13573..249e279 100644
--- a/apps/desktop/src/App.tsx
+++ b/apps/desktop/src/App.tsx
@@ -1,6 +1,6 @@
 import { useCallback, useEffect, useMemo, useState } from "react";
 import { Activity, Bot, ChartColumn, CirclePlay, FolderKanban, LayoutDashboard, MessagesSquare, Moon, Network, OctagonX,
-  Pause, PanelLeft, Play, Power, RotateCcw, Settings, Square, Users, Waves } from "lucide-react";
+  Pause, PanelLeft, Play, Power, RotateCcw, ScanEye, Settings, Square, Users, Waves } from "lucide-react";
 import type { Bridge } from "./api/bridge";
 import type { ProjectSummary } from "./api/types";
 import { HealthBar } from "./components/HealthBar";
@@ -25,6 +25,7 @@ import { QualityView } from "./views/QualityView";
 import { RunInspector } from "./views/RunInspector";
 import { SettingsView } from "./views/SettingsView";
 import { TeamView } from "./views/TeamView";
+import { VisualView } from "./views/VisualView";
 import "./shell/layout.css";
 import "./shell/signal2.css";
 
@@ -41,6 +42,7 @@ export const SECTIONS = [
   { id: "activity", label: "Activity", icon: Activity, group: "Operate", subtitle: "Everything that happened, in plain language" },
   { id: "plan", label: "Plan", icon: Network, group: "Engineer", subtitle: "Tasks, dependencies and the critical path" },
   { id: "runs", label: "Runs & review", icon: Bot, group: "Engineer", subtitle: "Every worker run and principal activation, with evidence" },
+  { id: "visual", label: "Visual feedback", icon: ScanEye, group: "Engineer", subtitle: "Capture the running build, annotate, send to the principal" },
   { id: "quality", label: "Quality", icon: ChartColumn, group: "Engineer", subtitle: "Tests, reviews and integration evidence" },
   { id: "projects", label: "Projects", icon: FolderKanban, group: "Workspace", subtitle: "Registered projects and onboarding" },
   { id: "settings", label: "Settings", icon: Settings, group: "Workspace", subtitle: "Appearance, models, policies and shortcuts" },
@@ -247,6 +249,7 @@ export function App({ bridge }: { bridge: Bridge }) {
               {section === "activity" && <div className="page-body"><ActivityView events={project.events} /></div>}
               {section === "team" && <TeamView snapshot={snap} events={project.events} liveSeqs={project.liveSeqs}
                                                onOpenRun={(id) => { setRunId(id); setSection("runs"); }} />}
+              {section === "visual" && <VisualView bridge={bridge} projectId={selected} snapshot={snap} submit={submit} />}
               {section === "quality" && <div className="page-body"><QualityView events={project.events} snapshot={snap} /></div>}
             </>
           )}
```

### Shifted shortcut (principal decision)

The new seventh section moves Quality to Alt+8 and Projects to Alt+9. Settings is now the tenth section and has **no
Alt+digit shortcut** because `App.tsx` still only maps Alt+1..Alt+9 (the mission allowed no shortcut-code change in
`App.tsx`). The Settings test now opens Settings through the sidebar button; the missing Settings shortcut is left to
the owner. The `SHORTCUTS` list is generated from `SECTIONS`, so Settings displays "Alt+10" in the Settings view even
though no such key handler exists; recorded here rather than changed outside scope.

## Limitations and open questions

- Everything was verified with `FakeBridge` in jsdom. No real Tauri/native capture ran; D58 capture scope and the
  supervisor's image store are outside this task and were not exercised.
- The "new capture arrives" branch is implemented by count comparison but has no test that mutates `FakeBridge.data`
  between polls; the required polling test covers the re-fetch, not the notice change.
- An optional label is sent trimmed and omitted when empty; the task select and comparison are omitted when unset.
  `instance` is never sent (no instance chooser was required).
- No Python, Rust, `types.ts`, `bridge.ts` or dependency changes were made.
