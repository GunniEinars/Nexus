Delegated mission R9 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate AUTH8 §5, §7 and §8): drivers for the refreshed visual acceptance package and for native qualification of file inspection and element inspection.

Tracked by goal **G-R9-package** (level mission, mandate AUTH8). Its criteria are the merges of R9A–R9C. **These task ids were verified unused in this project before the goal was created.**

The same driver rules as mission R8 apply. Read `docs/plan/missions/2026-12-06-R8-native-qualification-drivers.md`, "Context" and the driver pattern:
- Node ≥22 with built-in WebSocket and no packages;
- CDP only;
- markers that cannot be confused with echoed input;
- a JSON result, and exit code 0 only when every check passed;
- the legitimate path plus at least one refusal (D26);
- never launch the desktop yourself.

Append `node --check` coverage for each new driver to `tests/test_drivers_syntax.py`. The rules of mission R4 apply: AGENTS.md, protected files, no dependency changes, never read `state/logs/`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R9A** | Refreshed native gallery (AUTH8 §8) | `docs/operations/probes/gallery_drive.mjs`, `docs/operations/probes/mobile_gallery_drive.mjs`, `tests/test_drivers_syntax.py` | — |
| **R9B** | File and worktree inspection driver (WS5) | new `docs/operations/probes/files_drive.mjs`, `tests/test_drivers_syntax.py` | R9A |
| **R9C** | Native element inspection driver (WS6) | new `docs/operations/probes/inspect_drive.mjs`, `tests/test_drivers_syntax.py` | R9A |

## R9A — gallery

Extend `gallery_drive.mjs`, keeping the existing screens and file names, with:
- Terminal: an empty state, and an owner session that runs `Write-Output ('NEXUS'+'-GALLERY')` and is then closed;
- Usage;
- Connections scrolled to the harness cards: Antigravity, Codex, Kilo, Claude Code;
- Team Builder with the harness selector open;
- Plan with the dependency graph;
- the Principal Goal mode with the goal form and limits;
- Runs and review with the Files tab of the most recent task, if present.

Every screenshot waits for its content, not a fixed sleep. Use an optional third argument `tag` (`active` or
`idle`) in file names, as today.

Extend `mobile_gallery_drive.mjs` with the Goals screen showing limits (R8D).

The driver must not start previews, send messages or create goals.

## R9B — files (WS5)

Arguments: `<cdp-port> <out-dir> <task-id>`. In Runs and review, open the task's Files tab:
- list the tree;
- open a file and check that its content renders as text;
- open the before/after view for a changed file.

Refusal: a path-traversal attempt through any UI input that takes a path, if one exists, is rejected. Otherwise
assert that no UI path input exists.

Screenshots of the tree, the file and the diff.

## R9C — element inspection (WS6)

Arguments: `<cdp-port> <out-dir>`.
- Use the read-only `docs/operations/probes/cdp_inspect.py` (R2WC/R4F) as the reference for the allowed methods.
  The driver performs the same inspection in JavaScript over CDP, on the live desktop:
  - map a screenshot point to the element under it (DPR-aware);
  - resolve a CSS selector to a node and describe it (`DOM.describeNode`);
  - traverse an open shadow root or iframe, if present.
- Inspect three named elements: the sidebar "Mission Control" item, the health pill and the first Connections card.
  Report their text, role or aria-label, and their bounding box.

Refusal: any non-read-only CDP method is rejected by the driver's own allow-list.

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
