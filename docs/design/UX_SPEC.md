# DCC UI/UX specification (v1, 2026-12-04)

Source requirements: product plan §8 and the UX mandate. Visual language: `DESIGN_SYSTEM.md`. Acceptance:
`VISUAL_ACCEPTANCE.md`. Each screen lists the **real data it depends on**; a screen is built only when its data
exists (mandate §15) — until then it is absent, not mocked.

## 1. Shell and navigation

- **Window chrome:** project switcher (Ctrl+P), mission title, global health strip (API, stream, supervisor,
  drift, auth hold, configured vs observed models), command palette (Ctrl+K), theme (Ctrl+Shift+L).
- **Left rail:** Mission Control · Principal · Team · Plan · Agents · Quality · Activity · Projects · Settings
  (Alt+1…9). Collapsible to icons.
- **Layout:** resizable split panes with persisted sizes per project; the principal conversation can be docked
  beside any screen (mandate §6 split layout). Detachable panels = additional Tauri windows (stage DCC-07+).
- **Global search:** tasks, runs, sessions, commits, files, events (server-side query endpoint required).
- **States everywhere:** empty, loading, error, disconnected (API down / stream reconnecting with last seq), stale.

## 2. Screens

| Screen | Purpose | Data (available now = ✔, needed = ✚) | Stage |
|---|---|---|---|
| **Mission Control** | situational awareness in one glance: mission, principal activity, active workers with assignments, critical path, integrated work, test status, blockers, owner decisions, resources, health, next eligible work | ✔ snapshot (tasks, runs, lease, supervisor, configured), ✔ events stream, ✔ critical path (client); ✚ mission record, ✚ owner-decision queue, ✚ test receipts, ✚ resource observations | DCC-06 (now: partial) |
| **Principal workspace** | conversation with the principal; streaming response, markdown, collapsible tool activity, commands/test results, references to tasks/files/commits, attachments, delivery status, history, persistent session | ✔ principal events (messages, tools) via store; ✚ owner message command (DCC-07), ✚ principal session manager with stream-json input (D27 mechanism) for multi-turn delivery, ✚ attachment store | DCC-07 |
| **Team** | live team graph: principal, advisor (real availability), workers, delegation, handbacks, reviews, corrections, integration, blocked/interrupted | ✔ tasks/runs/events; ✚ advisor status probe record | DCC-07 |
| **Plan** | dependency graph, board, roadmap/timeline, critical path, assignments, review/correction history, integration evidence | ✔ registry + events (existing Plan view = first level); graph view ✚ | DCC-06/07 |
| **Agents (inspector)** | per agent/run: identity and model, objective, state, session, worktree/branch, messages, commands, tools, file changes, diffs, tests, reviews, corrections, usage/cost | ✔ run events + content endpoint (existing Run inspector = first level); ✚ diff/files endpoint (git on worktree, read-only), ✚ task spec endpoint | DCC-06/07 |
| **Quality** | regression results, test history, defects, gates, review outcomes, throughput, integration, runtime health, utilisation, release readiness | ✚ test receipts (`test.result` events from principal/worker test runs), ✚ acceptance-gate records, ✔ transitions for throughput | DCC-07/09 |
| **Activity** | filterable high-volume event stream (10k+) | ✔ (existing, windowed) | DCC-06 |
| **Projects** | registered projects, supervisors, runtime, switch | ✔ `/v1/projects` | DCC-06 |
| **Settings** | theme, motion, notifications, provider checks, layouts | local + ✚ provider probe records | DCC-07 |

## 3. Honesty rules (binding on every screen)

- No progress percentages or ETAs unless computed from recorded evidence (e.g. "3 of 7 tasks merged" is fine;
  "60 % complete" is not).
- Activity indicators move only on real events; replayed history never animates.
- Advisor consultation is shown only from an observed event; otherwise "advisor: off / not consulted".
- Cost shows its basis (`provider_reported`, `estimated_subscription`) and is never summed across bases.
- Provider/model/tool text is untrusted: rendered as text (or sanitised markdown without raw HTML), labelled.
- Every metric links to the events or receipts it was computed from (drill-down).

## 4. Performance budgets

Initial render < 1 s from cached snapshot; navigation < 100 ms; 60 fps scroll on 10,000 events (virtualized);
event-to-pixel < 2 s p95 (plan §11); no layout shift when events stream in.
