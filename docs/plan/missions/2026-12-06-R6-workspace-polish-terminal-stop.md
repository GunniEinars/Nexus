Delegated mission R6 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate APPR4 §1, §7 and §9): terminal emergency-stop wiring and the remaining visual-acceptance defects.

Tracked by goal **G-R6-polish** (level mission, mandate APPR4). Its criteria are the merges of R6A–R6D. **These task ids were verified unused in this project before the goal was created.**

Evidence: `docs/acceptance/VISUAL_ACCEPTANCE_INDEX_2026-12-06.md` ("Defects to decide"), and D90 for the terminal. The rules of mission R4 apply: AGENTS.md, protected files, no dependency changes, D26, never read `state/logs/`, model defaults, untrusted text as text, Signal 2 tokens. Tests: `npx vitest run` and `npx tsc --noEmit` in `apps/desktop`. **No change to Python, Rust or the API.** If data is missing from the existing responses, stop and hand back.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R6A** | The terminal follows emergency stop (D90) | `apps/desktop/src/components/OwnerControls.tsx`, `apps/desktop/src/terminal/**` and their tests | — |
| **R6B** | Plan dependency graph (index D7) | `apps/desktop/src/views/PlanView.tsx`, `PlanView.css` and their tests | — |
| **R6C** | Principal workspace and Projects legibility (index D8 for those screens, and D10) | `apps/desktop/src/views/PrincipalWorkspace.tsx`, `PrincipalWorkspace.css`, `apps/desktop/src/views/ProjectsView.tsx`, `ProjectsView.css` and their tests | — |
| **R6D** | Connections, Team, Team Builder and Visual feedback cosmetics (index D8 for Connections, D9, D12, D13) | `apps/desktop/src/views/ConnectionsView.tsx`, `ConnectionsView.css`, `apps/desktop/src/views/TeamView.tsx`, `TeamView.css`, `apps/desktop/src/views/TeamBuilder.tsx`, `TeamBuilder.css`, `apps/desktop/src/views/VisualView.css` and their tests | — |

## R6A — emergency stop closes task sandboxes

- When the owner triggers emergency stop for a project in `OwnerControls`, and only after the stop command was
  accepted, call the terminal bridge's new
  `closeProject(projectId, "task-low")`, which invokes `terminal_close_project({projectId, profile: "task-low"})`.
  That command already exists in the backend and returns the number of sessions closed.
- Owner sessions (`owner` profile) are **not** closed by emergency stop.
- Show "N task sandbox terminal(s) closed" in the existing toast or notice style when N > 0.
- A failure to close must not hide or undo the stop. Report it separately.
- Add `closeProject` to `TerminalBridge`, `TauriTerminalBridge` and the fake.
- Tests:
  - the stop closes only task-low sessions of that project;
  - owner sessions remain;
  - a stop refused by the API closes nothing;
  - a close error is reported and the stop is still shown as accepted.

## R6B — Plan dependency graph (D7)

- Edges between dependent tasks must be visible: arrows from dependency to dependent, using the existing graph
  library.
- Lay out nodes by dependency depth instead of a single column.
- Node state labels use the same state names as the board ("Worker done", not "Submitted", for WORKER_DONE). Use
  one shared mapping.
- With no dependencies at all, show a compact grid and the note "No dependencies between these tasks".
- Tests: edges rendered for a dependency fixture, depth layout, state label parity with the board, and the
  no-dependency case.

## R6C — Principal and Projects (D8 for those screens, and D10)

- Every value truncated with an ellipsis (model ids, session ids, paths, "model observed on …") has its full text in
  `title`, and model and session ids get a copy button (`navigator.clipboard.writeText`, explicit click only).
- **D10:** in Principal Goal mode, the goal form must not cover the end of the conversation. Make the conversation
  scroll area end above the form or mode bar (layout, not overlap), so the last message is fully visible.
- Tests: `title` present on truncated values, the copy button, and the layout class or structure for D10.

## R6D — Connections, Team, Team Builder, Visual feedback (D8 for Connections, D9, D12, D13)

- **Connections:**
  - full-text `title` on harness and project paths;
  - "This computer" is not repeated as its own subtitle;
  - the OS string wraps at spaces only (`overflow-wrap: anywhere` is not allowed for it);
  - show the host-discovery age ("discovered 17 h ago") with the existing rediscover action next to it.
- **Team:** remove the large empty area under the graph and the at-rest card (fit the content height).
- **Team Builder:** the hint "Fill a valid value to send capacity" appears only when a value is actually invalid.
- **Visual feedback (D9):** the "not reviewed" pill is never clipped by its card (CSS only, in `VisualView.css`).
- Tests for each behaviour that is not pure CSS.

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
