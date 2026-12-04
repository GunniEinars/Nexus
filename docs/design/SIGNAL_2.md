# Signal 2 — design evolution after the independent visual review (2026-12-04)

> Product identity: **NEXUS** (D43). Brand colour, assets and usage rules: [BRAND.md](BRAND.md). The NEXUS green is the
> brand layer of Signal 2; the semantic tones below are unchanged.

## 1. The review (owner + independent strategic reviewer, on the native Mission 03 / R5 screenshots)

Assessment ≈ **5/10**; target **≥ 9/10**. Functional and consistent, but a developer administration interface, not a
premium mission-control product. Recorded deficiencies: excessive empty space in large panels; weak hierarchy;
small, uniform typography; little distinction between product areas; generic icon-only sidebar; technical metadata
(pids, seq, configured model strings) in the persistent header; raw event names; weak identity and branding; an
oversized Team canvas with little information; basic conversation and composer; Quality charts with little insight;
Settings like a plain form; no visual adaptation between active and idle states; little sense of an engaging AI
engineering operation. Visual acceptance stays open until the owner reviews the redesigned application.

## 2. Principles (additions to DESIGN_SYSTEM.md)

1. **Hierarchy before decoration.** Every screen has one primary question it answers in the first second; type size,
   weight and position express importance — not borders and boxes.
2. **Human language first, evidence one click away.** Primary surfaces describe engineering meaning ("Worker Q3 handed
   back the Quality view"); raw kinds, ids, seq numbers and payloads live in expandable inspection surfaces.
3. **Adaptive, not empty.** Layouts change with the operation's state: *active* emphasises the live team and flow of
   work; *idle* emphasises achievements, next priorities and actions. No large empty containers.
4. **Monospace only for machine text** (code, hashes, ids, paths, commands).
5. **Truth unchanged.** All D32 honesty rules hold; derived descriptions are traceable to the events they summarise.

## 3. Tokens (Signal 2)

Type scale (Inter Variable; tabular numerals for metrics): `--t-display` 30/1.15/650 (page title), `--t-title` 20/600
(section/hero title), `--t-heading` 15/600, `--t-body` 14/1.55/400 (base, up from 13), `--t-small` 12.5/1.45,
`--t-micro` 11/600 uppercase tracked (sparingly, for group labels), `--t-metric` 34/1/600, `--t-reading` 15/1.7
(conversation). Surfaces gain one level: `--bg-sunken` (canvas wells) below `--bg-canvas`; panels use 1 px lines and
soft elevation; no panel is taller than its content.

## 4. Shell contract

- **Sidebar** (232 px, collapsible to 64 px, state persisted): DCC brand mark + wordmark; project switcher card (name,
  status dot, branch); navigation groups *Operate* (Mission Control, Principal, Team, Activity), *Engineer* (Plan,
  Runs & review, Quality), *Workspace* (Projects, Settings) with icon + label; footer: theme, shortcuts.
- **Page header** per screen: display title, one-line contextual subtitle, page actions on the right.
- **Operational status pill** (top right of every page): one of *Developing · n workers*, *Principal working*,
  *Idle*, *Paused*, *Supervisor offline*, *API unreachable*, *Auth hold*; opens the **Operations drawer** with owner
  controls (pause/resume/drain/stop/emergency) and **Diagnostics** (supervisor pid, runtime id, stream state and last
  seq, configured vs observed models, drift, API) — nothing removed, just moved out of the primary visual language.
- **Command palette** (Ctrl+K): navigate, switch project, run owner commands (with confirmation for consequential
  ones), open tasks/runs.

## 5. Activity language

`describeEvent(event) → {title, detail?, tone, actorRole, actorId, importance: "high"|"normal"|"low", raw}` and
`groupActivity(events)`: consecutive low-importance events of one run (tool steps, usage, step completions) collapse
into one line ("Worker Q3 worked through 14 tool steps"); failures, cancellations, corrections, merges, owner
commands and principal activations are always individual high-importance entries. Every entry exposes the raw
events behind it.

## 6. Screen contracts (summary)

- **Mission Control** — hero: project, mission title (first line of the latest mission), operational status, 4 key
  metrics from evidence (active workers, integrated tasks, needs-attention count, last integration). *Active*: live
  team strip (each worker: identity, task title, latest human-readable activity, elapsed) + meaningful activity feed;
  right column: needs attention, current priorities (critical path), recently integrated. *Idle*: achievements
  timeline, next priorities, primary actions (new mission, open principal).
- **Principal** — reading-measure conversation (≤ 760 px centred, panels resizable), owner messages as compact
  right-aligned cards, principal answers as documents (avatar header, rich markdown, code copy), tool activity as
  quiet inline chips; floating composer (mode segmented control Message/Mission, autosize, send states); context
  panel: session, what the team is doing now, recent integrations, open owner decisions.
- **Team** — two different structures, never mixed: *live team topology* (agent **instances**: principal, advisor,
  running workers → their current assignment, with delegation/handback/review edges from events) and the *task
  dependency graph* (in Plan). Canvas height adapts to node count; idle shows a compact roster, not a big canvas.
- **Quality** — test results from `test.result` receipts (worker-reported vs principal-verified labelled), review
  corrections, integration throughput, run outcomes, failures, gates; sources in detail drawers, not under every chart.
- **Settings** — categories (Appearance, Providers & models, Principal, Workers, Runtime & resources, Security &
  permissions, Project policies, Shortcuts, Diagnostics); each value labelled editable / configured / observed /
  unavailable / needs owner authorization.
- **Projects** — onboarding wizard (repository path → validation → identity → models → limits → register), project
  cards with status, archive (registry only).
