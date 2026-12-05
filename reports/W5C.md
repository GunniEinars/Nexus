# W5C — Team Builder view and App integration

## What changed

- **`apps/desktop/src/views/TeamBuilder.tsx`** (new) — the Team Builder view (named export):
  - Loads `bridge.execution(projectId)` and `bridge.snapshot(projectId)` together, with a loading state,
    an error state (`role="alert"` + Retry) and `unknown` for every missing server value.
  - **Principal and Worker cards**: current model/harness/effort facts, a live model field validated with
    `validateModelId(role, …)` from `../connections/model`, **Apply** → `set_model`, and a manifest-option
    effort select plus **Model default** and **Set effort** → `set_execution` (no `value` for Model default).
    The worker card shows the local-runtime/no-cloud-fallback hint when the proposed model is
    `ollama/…` or `lmstudio/…`. Apply is disabled while the model is invalid or already configured.
  - **Capacity card**: max workers (1..16, prefilled from `snapshot.configured.max_workers`) and local max
    workers (0..4, with “current value not reported” because no read API exposes it). **Apply capacity** sends
    `set_capacity` with only the fields the owner actually edited/filled; out-of-range values block it.
  - After every submit it shows the role-appropriate **“Accepted by NEXUS …”** text, then follows
    `bridge.commands(projectId, 20)` every 2 s for at most 30 s (interval cleared on unmount), matching the
    newest record with the same `kind` and equal args issued at/after the submit (5 s clock slack). A
    `succeeded` record shows **Applied** and silently re-reads `execution` + `snapshot`; `rejected`/`failed`
    shows `result.error` verbatim as React text under `role="alert"`; no record within 30 s shows
    “Outcome not reported yet — check the command log”. A thrown `submit` shows its error and keeps inputs.
  - Always-visible owner-defaults note and a **Restore defaults** button with inline confirmation. It only
    sends `set_execution` for `principal`=`medium` and `worker`=`high` when each token is declared in that
    role’s manifest `options`; otherwise it skips that role and states why. It never changes models or capacity.
  - One submit per click burst: an in-flight signature plus a 500 ms same-command window suppress double
    clicks; a failed submit clears that window so the owner can retry immediately.
  - Untrusted model ids, harness names and server errors are rendered only as React text.
- **`apps/desktop/src/views/TeamBuilder.css`** (new) — all custom classes use the `tb-` prefix and Signal 2
  tokens (`var(--…)`, `color-mix` with tokens); no hex/rgb/rgba literals.
- **`apps/desktop/src/views/TeamBuilder.test.tsx`** (new) — 11 tests covering the required cases plus the App
  integration test, using `FakeBridge` `data.execution`, `data.snapshots`, `data.commands` and a recording
  `submit`.
- **`apps/desktop/src/App.tsx`** — only the two lucide icon imports (`Plug`, `UsersRound`), the two view
  imports, the two `SECTIONS` entries directly after `"projects"`, and the two render lines (shown below).
  Settings is now the 12th section; the existing App suite passes unchanged.

`Plug` and `UsersRound` are exported by the installed `lucide-react` (checked with a Node import), so no
substitute icon was needed.

## Decisions made alone

- **Capacity “changed/filled” tracking.** The max-workers field is prefilled with the configured value for
  orientation, so a dirty flag per field (not “value differs from current”) decides what is sent. This is the
  only way to honour “only the fields the owner changed/filled” while still showing the current value.
- **Effort preselect.** The select starts at the current override when one exists and at “Model default” when
  none exists. A current override that is no longer in the manifest is added to the option list so it can be
  displayed and re-selected; nothing else is preselected.
- **Pending vs Applied.** The accepted notice and the followed outcome are separate lines, so the owner sees
  both “accepted” and the later truth (“Applied”, the server refusal, or “not reported yet”).
- **Outcome matching guards.** Besides the 2 s poll/30 s cap, only the newest same-kind/same-args record is
  used, reads older than the submit minus 5 s are ignored, and only the newest in-flight data read may update
  the screen (guards against retries/project switches racing).
- **Restore confirmation.** Implemented as an inline `role="alertdialog"` with Confirm/Cancel; no command is
  sent before Confirm.

## Commands and results (from `apps/desktop`)

- `node node_modules/typescript/bin/tsc --noEmit -p .` — clean, exit 0.
- `node node_modules/vitest/vitest.mjs run src/views/TeamBuilder.test.tsx` — **11 passed**, 0 failed,
  0 skipped, exit 0.
- `node node_modules/vitest/vitest.mjs run` — final-head green run: **47 test files passed**,
  **517 passed**, **1 skipped**, 0 failed, exit 0. (Start 13:28:22; duration 15.69 s, on head `6c81241`.)
- `node node_modules/vitest/vitest.mjs run --maxWorkers=1` — **47 files passed, 517 passed, 1 skipped**,
  exit 0, used as corroboration while the workstation was busy.

Environment note (honesty): on this shared workstation several default-parallelism full-suite runs timed
out in the pre-existing `ActivityView` 10 000-event render test (5 s test timeout; unrelated file, no
dependency on this change). The same file passes alone, the whole suite passes with a single worker, and the
suite passed on the exact default command once the external CPU load dropped from 50–82 % to 1 %. The final
number above is that green exact-command run.

## Limitations / open questions

- Local max workers has no read API, so the field always starts empty and the UI says the current value is
  not reported; applying it is the owner’s explicit choice.
- The followed outcome depends on `bridge.commands` containing the command within 30 s. If the supervisor is
  stopped, the UI honestly ends at “Outcome not reported yet — check the command log”.
- Effort is only read from `execution`; the view does not add a periodic refresh (it re-reads after a
  succeeded command and on Retry), so external edits appear after reopening/reloading.
- Out of scope: changing the host resource policy from the UI and token/cost views (D62 “Not in v1”).

## `git diff main -- apps/desktop/src/App.tsx`

```diff
diff --git a/apps/desktop/src/App.tsx b/apps/desktop/src/App.tsx
index d3096dd..40cce73 100644
--- a/apps/desktop/src/App.tsx
+++ b/apps/desktop/src/App.tsx
@@ -1,6 +1,6 @@
 import { useCallback, useEffect, useMemo, useState } from "react";
 import { Activity, Bot, ChartColumn, CirclePlay, FolderKanban, LayoutDashboard, MessagesSquare, Moon, Network, OctagonX,
-  Pause, PanelLeft, Play, Power, RotateCcw, ScanEye, Settings, Square, Users, Waves } from "lucide-react";
+  Pause, PanelLeft, Plug, Play, Power, RotateCcw, ScanEye, Settings, Square, Users, UsersRound, Waves } from "lucide-react";
 import type { Bridge } from "./api/bridge";
 import type { ProjectSummary } from "./api/types";
 import { HealthBar } from "./components/HealthBar";
@@ -18,6 +18,7 @@ import { loadCollapsed, saveCollapsed, Sidebar } from "./shell/Sidebar";
 import { operationalStatus, principalWorking } from "./shell/status";
 import { useProject } from "./shell/useProject";
 import { ActivityView } from "./views/ActivityView";
+import { ConnectionsView } from "./views/ConnectionsView";
 import { MissionControl } from "./views/MissionControl";
 import { PlanView } from "./views/PlanView";
 import { PrincipalWorkspace } from "./views/PrincipalWorkspace";
@@ -25,6 +26,7 @@ import { ProjectsView } from "./views/ProjectsView";
 import { QualityView } from "./views/QualityView";
 import { RunInspector } from "./views/RunInspector";
 import { SettingsView } from "./views/SettingsView";
+import { TeamBuilder } from "./views/TeamBuilder";
 import { TeamView } from "./views/TeamView";
 import { VisualView } from "./views/VisualView";
 import "./shell/layout.css";
@@ -46,6 +48,8 @@ export const SECTIONS = [
   { id: "visual", label: "Visual feedback", icon: ScanEye, group: "Engineer", subtitle: "Capture the running build, annotate, send to the principal" },
   { id: "quality", label: "Quality", icon: ChartColumn, group: "Engineer", subtitle: "Tests, reviews and integration evidence" },
   { id: "projects", label: "Projects", icon: FolderKanban, group: "Workspace", subtitle: "Registered projects and onboarding" },
+  { id: "connections", label: "Connections", icon: Plug, group: "Workspace", subtitle: "Harnesses, local runtimes and this computer" },
+  { id: "teambuilder", label: "Team Builder", icon: UsersRound, group: "Workspace", subtitle: "Models, effort and capacity per role" },
   { id: "settings", label: "Settings", icon: Settings, group: "Workspace", subtitle: "Appearance, models, policies and shortcuts" },
 ] as const;
 export type SectionId = (typeof SECTIONS)[number]["id"];
@@ -261,6 +265,8 @@ export function App({ bridge }: { bridge: Bridge }) {
           {section === "projects" && projects && (
             <ProjectsView projects={projects} selected={selected} bridge={bridge} defaults={snap?.configured ?? null} onOpen={(id) => { openProject(id); setSection("mission"); }} />
           )}
+          {section === "connections" && <ConnectionsView bridge={bridge} />}
+          {section === "teambuilder" && selected && <TeamBuilder bridge={bridge} projectId={selected} submit={submit} />}
         </main>
       </div>
 
```
