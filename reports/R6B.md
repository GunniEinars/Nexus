# R6B — Plan dependency graph (visual acceptance D7)

## What changed

- `apps/desktop/src/views/PlanView.tsx`
  - Added exported `boardStateLabel(state)`: the one human label for a harness state, used by the graph nodes,
    the board columns and the legend. It keeps the Signal 2 work-state vocabulary but names `WORKER_DONE` as
    **"Worker done"** (not "Submitted"), gives `AWAITING_REVIEW` a real label (it previously fell through to
    "Unknown"), and shows an unmapped harness state as its own token instead of guessing a UI state.
  - Dagre's layout now records each node's `rank` and each edge's dagre `points`. Edges are rendered as a `<path>`
    through those waypoints, with endpoints pinned to the prerequisite's right border and the dependant's left
    border.
  - The graph SVG defines two arrowhead markers (`plan-arrow`, `plan-arrow-critical`) and every dependency edge uses
    `marker-end`; edges carry `data-from`/`data-to`.
  - Node buttons carry `data-task-id`, `data-state`, `data-state-label`, `data-rank`, `data-x`, `data-y` so the
    layout and label parity are testable without reading pixels.
  - When the shown tasks have no dependency edges between them, the graph renders a compact CSS grid
    (`.plan-grid`) with the note **"No dependencies between these tasks"** instead of a tall dagre canvas.
  - Plan holds (`PLAN_HELD_LABEL`), critical-path classes/markers and cycle classes/notes are unchanged; the only
    change to held nodes is that the fallback label now comes from `boardStateLabel`.
- `apps/desktop/src/views/PlanView.css`
  - Edge stroke changed from `--line-strong` to `--fg-faint` (critical edges stay `--violet`), with rounded joins.
  - Added `.plan-arrowhead` fill rules and the `.plan-no-deps` / `.plan-grid` styles (grid mode overrides the
    absolute node positioning).
- `apps/desktop/src/views/PlanView.graph.test.tsx` (new): dependency arrows/markers, depth layout, label parity for
  every board state, and the no-dependency grid case.

## Root cause of the invisible arrows

Two independent causes combined in the D7 screenshot. First, **layout**: dagre's `LR` layout puts nodes with no
edges at the same rank, and for a left-to-right rank that is one vertical column. In the active checkpoint the
outstanding tasks' dependencies pointed at already-merged (hence hidden) prerequisites, so the outstanding-scope
graph had no edges among its shown nodes and dagre stacked all of them in a single column. Second,
**paint**: even when an edge existed, it was stroked with `--line-strong` at 1.5px on `--bg-sunken`. Measured from
the token values, that is **1.57:1** in the dark theme and **1.27:1** in the light theme — effectively invisible.
`--fg-faint` measures **4.12:1** dark / **3.10:1** light and `--violet` **7.40:1**, so the new stroke is visible.
The old arrowhead was also a tiny second subpath in the same faint stroke; it is now an SVG marker with its own
fill.

## Decisions made alone

1. `boardStateLabel` keeps `stateVisual(...).label` for states where that wording already fits the board
   ("Waiting" for READY, "Blocked" for HOLD/PARKED, "Active" for RUNNING, etc.). This preserves the existing
   user-facing vocabulary and the existing tests' expectations, while overriding only where the old label was
   wrong or missing (`WORKER_DONE` → "Worker done", `AWAITING_REVIEW` → "Awaiting review"). Unmapped harness
   states render as their own token rather than "Unknown", and graph nodes, board headings and legend all use the
   same function, so parity holds even for unknown states.
2. The legend groups by UI state (READY and RETRY_WAIT share one filter), so it keeps using one representative
   harness state's `boardStateLabel` for its text; the filter behaviour itself is unchanged.
3. "No dependencies" is decided from the edges actually drawn among the visible tasks (`graph.edges.length === 0`),
   not from the raw `depends_on` lists. This is what the graph can honestly claim and also covers dependencies on
   tasks hidden by scope/filters.
4. The arrowhead is drawn as an SVG `<marker>` (with separate normal/critical fills) rather than a second path
   subpath, so the arrow and the line stay in sync and the marker can scale independently of the stroke.
5. Grid mode omits the inline absolute position/size on node buttons and lets CSS grid size them; it still uses the
   same node button markup and selection/detail behaviour.

## Commands and results (all run here)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` → exit code 0.
- `node node_modules/vitest/vitest.mjs run src/views/PlanView.test.tsx src/views/PlanView.planhold.test.tsx src/views/PlanView.graph.test.tsx`
  → 3 test files passed, 33 tests passed, exit code 0, 7.43 s.
- `node node_modules/vitest/vitest.mjs run` (whole suite) → 63 test files passed, 820 passed / 1 skipped (821
  total), exit code 0, 34.08 s.
- Re-ran both checks after committing the code (the head then differs only by this report): `tsc` exit 0; the whole
  suite again reported 63 files passed, 820 passed / 1 skipped, exit 0, 25.88 s.

Contrast numbers above were measured from the `tokens.css` hex values with a one-off `node -e` calculation in this
session (not from a screenshot).

## Limitations / handed back

- The heavy-lane helper command from the assignment was attempted before the full suite, but the content-free
  privacy guard refused it ("recursive enumeration of the user profile root (inside a script the command runs)").
  I did not work around it. The whole suite then ran in 34.08 s, well under the five-minute threshold that would
  require the heavy lane.
- No screenshot was captured in this worktree; D7's visual confirmation is from the automated DOM/label/layout
  tests above. The principal's visual re-capture should show left-to-right ranks, visible arrows and "Worker done".
- No Python, Rust, API, dependency or `design/states.ts` change was made.
