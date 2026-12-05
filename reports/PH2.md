# PH2 — Mission Control plan-hold banner

## What changed and why

- `apps/desktop/src/components/PlanHoldBanner.tsx` (new, named export `PlanHoldBanner`) — presentational banner for
  open plan holds (D66). Renders nothing with no open holds; one compact `role="status"` / `aria-live="polite"`
  banner for a single hold (title, mono message id, exact held count, opened time when known, the explanatory
  sentence, and an "Open Principal workspace" button); one banner with a plural title and one line per hold when
  several are open; the incomplete-window note when `windowComplete === false`. It never offers an Approve control:
  approval stays in the Principal workspace.
- `apps/desktop/src/components/PlanHoldBanner.css` (new) — `ph-` prefixed Signal 2 styling; amber/attention tone
  from `--amber` / `--amber-soft` and `color-mix`, no colour literals.
- `apps/desktop/src/views/MissionControl.tsx` — imports `../plans/holds` (read-only, from PH1), derives
  `planHolds(events, snapshot.tasks)` once with `useMemo`, renders `<PlanHoldBanner state={…}
  onOpenPrincipal={() => onOpen("principal")} />` at the top of the view, and labels plan-held `blocked` tasks
  `` `${id} is ${PLAN_HELD_LABEL}` `` in the attention list. Ordinary HOLD tasks created before a hold keep the
  existing `` `${id} is hold` `` label (D26). No prop or `App.tsx` change.
- `apps/desktop/src/components/PlanHoldBanner.test.tsx` (new) — banner behaviours: empty, one hold with two tasks,
  zero tasks, two holds, incomplete-window note, untrusted id rendered as text, and no Approve button.
- `apps/desktop/src/views/MissionControl.planhold.test.tsx` (new) — integration through `MissionControl`: banner +
  "P1 is held for plan approval"; an ordinary pre-hold HOLD task still says "is hold"; after
  `legacy.plan_hold_released` the banner and released tasks leave the attention list; the button calls
  `onOpen("principal")`.
- `reports/PH2.md` — this report.

No Python, Rust, `api/types.ts`, `api/bridge.ts`, `App.tsx`, existing MissionControl tests or npm dependencies were
touched.

## Decisions made alone

1. **Button in the multi-hold banner too.** The brief names the "Open Principal workspace" button under the
   single-hold case; I keep it for several holds as well, since approval always happens in the Principal workspace
   and the banner is the only entry point it offers. No Approve control exists in either case.
2. **Same count wording in the multi-hold lines.** Each line uses `heldText(n)`: "N held task(s)" or, for zero,
   "no tasks registered yet", matching the single-hold exact-count requirement instead of inventing a second
   phrasing.
3. **Opened time only when parseable.** Synthetic holds reconstructed from an out-of-window snapshot have
   `openedUtc: ""`; the banner omits the "opened …" fragment unless `Date.parse` succeeds, so it says nothing
   rather than showing "unknown" as an opened time.
4. **Attention assertions scoped to the region.** The new attention label also appears verbatim in the Attention
   KPI sub-line, so the MissionControl test queries inside the "Needs attention" region. This is test-only; the
   product text is unchanged.

## Commands and results (run in this session, final head)

- `node node_modules/typescript/bin/tsc --noEmit -p .` (from `apps/desktop`) — no output, exit 0.
- `node node_modules/vitest/vitest.mjs run src/components/PlanHoldBanner.test.tsx src/views/MissionControl.planhold.test.tsx`
  — 2 test files passed; 12 passed, 0 failed, 0 skipped; exit 0.
- `node node_modules/vitest/vitest.mjs run` (whole suite) — 51 test files passed; 554 passed, 1 skipped, 0 failed
  (555 total); exit 0; 31.81 s. The known `ActivityView` 10 000-event test did not time out.

An intermediate targeted run failed 2 of its 4 MissionControl assertions because the label is also rendered in the
Attention KPI sub-line, producing "multiple elements" in the unscoped query; the test was changed to query inside
the attention region and the final runs above are green.

## `git diff main -- apps/desktop/src/views/MissionControl.tsx`

```diff
diff --git a/apps/desktop/src/views/MissionControl.tsx b/apps/desktop/src/views/MissionControl.tsx
index 998f50c..a28bf26 100644
--- a/apps/desktop/src/views/MissionControl.tsx
+++ b/apps/desktop/src/views/MissionControl.tsx
@@ -8,6 +8,8 @@ import type { DccEvent, Snapshot, TaskView } from "../api/types";
 import { describeEvent, groupActivity, type ActivityEntry } from "../activity/describe";
 import { AgentMark, Mono, StatusBadge, Timestamp, relativeTime } from "../design/primitives";
 import { STATE_ORDER, stateVisual, type UiState } from "../design/states";
+import { PlanHoldBanner } from "../components/PlanHoldBanner";
+import { isPlanHeld, PLAN_HELD_LABEL, planHolds } from "../plans/holds";
 import type { OpStatus } from "../shell/status";
 import { principalWorking } from "../shell/status";
 import { criticalPath } from "./PlanView";
@@ -123,6 +125,7 @@ export function MissionControl({ snapshot, events, liveSeqs, onOpen, bridge, pro
   const tasks = snapshot.tasks;
   const counts = useMemo(() => stateCounts(tasks), [tasks]);
   const path = useMemo(() => criticalPath(tasks), [tasks]);
+  const planHoldState = useMemo(() => planHolds(events, tasks), [events, tasks]);
   const running = tasks.filter((t) => t.state === "RUNNING");
   const pWorking = principalWorking(snapshot);
   const active = status ? status.active : running.length > 0 || pWorking;
@@ -139,7 +142,11 @@ export function MissionControl({ snapshot, events, liveSeqs, onOpen, bridge, pro
   const sparkActivity = useMemo(() => histogram(events, now, 24, 5 * 60_000), [events, now]);
   const attention = [
     ...tasks.filter((t) => stateVisual(t.state).ui === "failed").map((t) => ({ key: t.id, state: t.state, text: `${t.id} failed — needs principal review`, tone: "rose" })),
-    ...tasks.filter((t) => stateVisual(t.state).ui === "blocked").map((t) => ({ key: t.id, state: t.state, text: `${t.id} is ${t.state.toLowerCase()}`, tone: "amber" })),
+    ...tasks.filter((t) => stateVisual(t.state).ui === "blocked").map((t) => ({
+      key: t.id, state: t.state,
+      text: isPlanHeld(planHoldState, t.id) ? `${t.id} is ${PLAN_HELD_LABEL}` : `${t.id} is ${t.state.toLowerCase()}`,
+      tone: "amber",
+    })),
     ...(snapshot.auth_hold ? [{ key: "auth", state: "HOLD", text: `Principal activations halted: ${snapshot.auth_hold}`, tone: "rose" }] : []),
     ...(snapshot.drift && snapshot.drift.length ? [{ key: "drift", state: "HOLD", text: `State drift: ${snapshot.drift.join(", ")}`, tone: "amber" }] : []),
   ];
@@ -163,6 +170,7 @@ export function MissionControl({ snapshot, events, liveSeqs, onOpen, bridge, pro
 
   return (
     <div className={`mc2 ${active ? "is-active" : "is-idle"}`}>
+      <PlanHoldBanner state={planHoldState} onOpenPrincipal={() => onOpen("principal")} />
       {/* Hero */}
       <section className="mc-hero2" aria-label="Mission">
         <div className="hero-main">
```

## Limitations and open questions

- The desktop still learns plan holds from the mirrored `legacy.plan_hold_*` events (PH1 derivation); the snapshot's
  task records do not carry `plan_hold` today. If the backend later exposes it, the banner updates automatically
  through the existing derivation.
- When the hold was opened before the loaded event window, the synthetic open hold has no opened time; the banner
  shows counts from the snapshot but no timestamp and the incomplete-window note, per the truth rule.
- No visual/browser check was run; verification here is tsc plus the jsdom suite.
