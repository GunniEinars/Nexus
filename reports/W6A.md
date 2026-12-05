# W6A — Files tab in the run inspector

## Summary

Added a read-only file browser for a task's committed tree and a **Files** tab in the run inspector for runs that
carry a `task_id`. Content comes only from `Bridge.taskTree` / `Bridge.taskFile` (D70), so it is the committed branch
(After) or its base (Before); uncommitted worktree changes are never shown, and the API's `note` says so on screen.

## Files changed

- `apps/desktop/src/review/FileBrowser.tsx` (new) — named export `FileBrowser({ bridge, projectId, taskId })`:
  After/Before toggle (`branch` default, `base`), breadcrumb from the root, directory listing (directories first, then
  files, each sorted by name), plain-text file view with line numbers, and explicit loading/error/empty/missing states.
- `apps/desktop/src/review/FileBrowser.css` (new) — Signal 2 tokens only, all classes `fb-`-prefixed.
- `apps/desktop/src/review/FileBrowser.test.tsx` (new) — navigation, line numbers, binary/truncated, Before/After
  (both versions, not-present-on-base, removed-by-task), untrusted `<img onerror>` text, note, loading, error + Retry,
  keep-previous-content, and a stale-response test.
- `apps/desktop/src/views/RunInspector.tsx` — new `files` tab id added directly after Changes, rendered only when
  `run.task_id` is present; the arrow-key wrap target is now found by id (`raw`) instead of `tabs.length - 2`.
- `apps/desktop/src/views/RunInspector.test.tsx` — added a `RunInspector Files tab` describe block (presence/absence,
  ArrowRight Changes → Files, ArrowRight Files → Timeline, and the preserved ArrowLeft Timeline → Raw events). Existing
  tests are unchanged.
- `reports/W6A.md` — this report.

## Behaviour notes

- **Breadcrumb**: root label `root`; each cumulative path segment is a button. The root is always reachable.
- **Listing**: `sortEntries` puts `dir` before `file`, then `localeCompare` on the name. Directories use a folder icon;
  files show `N B` / `N.N KiB`, or `size unknown` when the API size is null. `Tree.truncated` shows `listing truncated`.
- **File view**: split on newlines after removing a single trailing newline (`fileLines`), so a 3-line file ending in
  `\n` renders numbers 1..3 and no 4th row. An empty string shows `empty file`; a file that is only `"\n"` still has
  one empty line. Each row is a number column (`user-select: none`) plus React text; no HTML is built.
- **Binary**: `binary`/`text === null` → `binary file, N bytes — not shown`.
- **Truncated file**: banner `File truncated: only the first 256 KiB are shown`.
- **Before / After**: switching ref re-runs the tree and open-file effects for the current path/file. A null file says
  `not present before this task` on Before and `removed by this task` on After. A null directory says it does not exist
  on that ref and offers **Go to root**.
- **Loading / error**: loading uses `role="status"`; errors use `role="alert"` with **Retry** and keep the previous
  listing/file visible. Each load effect cancels itself on dependency change, so a late response for an older
  path/ref cannot overwrite newer state (covered by a test that resolves the superseded branch request last).

## Decisions made alone (and why)

1. **Root breadcrumb label is the literal `root`.** The task text allowed "the task id or `root`". The inspector header
   already names the task, so the generic root label avoids repeating it in every breadcrumb.
2. **Keep the previous listing/content during a reload and on error.** The task requires keeping previous content on
   error; applying the same rule while loading gives a stable view and makes Retry meaningful. A `role="status"` line
   marks the reload. This does mean old content is briefly visible under the new breadcrumb while a load is in flight.
3. **Directory navigation clears the open file; a ref toggle keeps it.** Moving to another directory is a new context,
   while Before/After is meant to compare the same open file across refs.
4. **Missing-directory wording is ref-specific** ("before this task" vs "on the task branch"), followed by a **Go to
   root** button as required; a null root also offers the root so the state is never a dead end.
5. **The keyboard wrap target is `raw` by id**, not an index. This preserves ArrowLeft Timeline → Raw events and
   ArrowRight Raw events → Changes regardless of whether Files is present; ArrowRight from Changes reaches Files and
   the last tab wraps to Timeline.
6. **Files tab is gated on a truthy `run.task_id`**, matching the Changes tab's existing conditional.

## Commands and results (run from `apps/desktop` on the final code)

1. `node node_modules/typescript/bin/tsc --noEmit -p .`
   - Exit 0, no output (no type errors).
2. `node node_modules/vitest/vitest.mjs run`
   - `Test Files  53 passed (53)`
   - `Tests  581 passed | 1 skipped (582)`
   - Exit 0. Duration ~31 s.

Earlier, after the source changes and before the final CSS padding line, the focused run
`node node_modules/vitest/vitest.mjs run src/review/FileBrowser.test.tsx src/views/RunInspector.test.tsx` reported
`Test Files 2 passed (2)`, `Tests 42 passed (42)`, exit 0. The whole-suite run above re-covers those files.

## Required diff: `git diff main -- apps/desktop/src/views/RunInspector.tsx`

```diff
diff --git a/apps/desktop/src/views/RunInspector.tsx b/apps/desktop/src/views/RunInspector.tsx
index 9cf934d..e968c02 100644
--- a/apps/desktop/src/views/RunInspector.tsx
+++ b/apps/desktop/src/views/RunInspector.tsx
@@ -7,6 +7,7 @@ import { type ActivityEntry, groupActivity } from "../activity/describe";
 import { agentIdentity } from "../design/agents";
 import { AgentMark, Empty, Mono, Timestamp, Unknown } from "../design/primitives";
 import { DiffView } from "../review/DiffView";
+import { FileBrowser } from "../review/FileBrowser";
 import "./RunInspector.css";
 
 const UNKNOWN = "unknown";
@@ -130,7 +131,7 @@ function runStatus(run: RunView): { label: string; tone: string } {
   return { label: `Ended · exit ${run.exit_code}`, tone: "rose" };
 }
 
-type TabId = "timeline" | "tools" | "usage" | "raw" | "changes";
+type TabId = "timeline" | "tools" | "usage" | "raw" | "changes" | "files";
 
 /** Embedded without a command channel: notes can be drafted but not sent. */
 const unavailableSubmit = (_kind: CommandKind, _args?: Record<string, unknown>): void => undefined;
@@ -269,14 +270,16 @@ export function RunInspector(props: {
     { id: "usage", label: "Usage", count: usageRows.length },
     { id: "raw", label: "Raw events", count: events?.length },
     { id: "changes", label: "Changes" },
+    ...(run.task_id ? [{ id: "files" as const, label: "Files" }] : []),
   ];
   const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
     if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
     const i = tabs.findIndex((t) => t.id === tab);
-    // The Changes tab was appended; the pre-existing wrap (Timeline ← Raw events) stays intact for the
-    // established keyboard contract. ArrowRight from Raw events still reaches Changes.
+    // The established contract is kept by id: ArrowLeft on Timeline reaches Raw events, and ArrowRight from Raw
+    // events reaches Changes. Files is appended after Changes, so ArrowRight from Changes reaches Files and
+    // ArrowRight from the last tab wraps to Timeline. A wrap target by index would move when Files is added.
     const next = e.key === "ArrowLeft" && i === 0
-      ? tabs[tabs.length - 2]
+      ? tabs.find((t) => t.id === "raw") ?? tabs[0]
       : tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
     setTab(next.id);
     const el = (e.currentTarget as HTMLElement).querySelector<HTMLElement>(`[data-tab="${next.id}"]`);
@@ -548,6 +551,19 @@ export function RunInspector(props: {
               </div>
             </section>
           )}
+
+          {tab === "files" && run.task_id && (
+            <section aria-label="Files" className="card ri-panel" role="tabpanel" id="ri-panel-files"
+                     aria-labelledby="ri-tab-files">
+              <div className="card-head"><div>
+                <h3 className="card-title">Files</h3>
+                <div className="card-sub">Committed files of this task&apos;s branch, or of its base before the task. Worktree changes are not shown.</div>
+              </div></div>
+              <div className="ri-files">
+                <FileBrowser bridge={bridge} projectId={projectId} taskId={run.task_id} />
+              </div>
+            </section>
+          )}
         </>
       )}
     </div>
```

## Limitations and open questions

- This is a TypeScript-only change; verification follows the mission's `tsc`/`vitest` checks. The repository's Python
  `pytest` suite was not run because no Python file was touched and the mission scopes checks to `apps/desktop`.
- Verification is unit/integration level in jsdom only; no native visual pass was performed in this task.
- No search, filtering or syntax highlighting: the contract asks for plain text, and a highlighter that builds HTML
  would conflict with the untrusted-text rule.
- While a reload is pending, the previous listing/file remains visible (by design, to keep context on error); it is
  replaced as soon as the current request resolves.
- The root label choice (`root` vs the task id) was explicitly left open by the task text; if the owner prefers the
  task id there, it is a one-line change.
- `RunInspector.css` was outside this task's write scope, so the Files panel reuses the existing card/panel styles; the
  file browser supplies its own `fb-` styles including card-edge padding.
