# DCC design system — "Signal" (v1, 2026-12-04)

Implements the UX mandate (`docs/product/DCC_Product_Design_and_UX_Mandate.md`) §3, §4, §11, §12. Code:
`apps/desktop/src/design/` (tokens, state and agent identity, primitives). **Every view uses these; workers may not
introduce colours, font sizes, spacing values, shadows or animations outside the tokens** (review rejects it).

## 1. Identity

DCC is an instrument panel, not a poster. Surfaces are quiet obsidian and slate; **colour is reserved for meaning**
— who acts (agent identity) and what state work is in. Light is used as a *signal*: something brightens or moves
only because a real runtime event arrived. The result should read like a precision instrument: dense, calm,
legible for hours, and visibly alive exactly when the team is working.

Principles:
1. **Signal, not decoration.** No gradients on content, no glowing borders, no animated backgrounds. One accent per
   element. Shadows only to express layering (popover above panel above canvas).
2. **Truth first.** Every number, state, animation and colour traces to an API field or event. Unknown is shown as
   "unknown" in muted text — never hidden, never guessed (plan §1.4).
3. **Density with hierarchy.** 13 px base, tight rows, strong typographic hierarchy instead of boxes. Cards only
   where an object is independently actionable.
4. **Keyboard is first-class.** Everything reachable without a mouse; visible focus ring on every control.
5. **Calm motion.** 120–240 ms, ease-out, opacity/transform only; disabled under `prefers-reduced-motion`.

## 2. Tokens (`design/tokens.css`)

Defined as CSS custom properties on `:root[data-theme="dark"]` (default) and `:root[data-theme="light"]`.

| Group | Tokens | Notes |
|---|---|---|
| Surfaces | `--bg-canvas`, `--bg-panel`, `--bg-raised`, `--bg-overlay`, `--bg-hover`, `--bg-selected` | dark: obsidian `#0b0d12` → slate `#1b2130` |
| Text | `--fg-strong`, `--fg`, `--fg-muted`, `--fg-faint`, `--fg-on-accent` | body contrast ≥ 7:1, muted ≥ 4.5:1 on panels |
| Lines | `--line`, `--line-strong`, `--focus` | focus = electric blue 2 px ring |
| Accents | `--blue`, `--violet`, `--emerald`, `--amber`, `--rose`, `--cyan` and `-soft` variants (12–16 % alpha) | soft variants for fills, solid for text/icons/strokes |
| Type | `--font-ui` (Inter Variable), `--font-mono` (JetBrains Mono Variable); sizes `--text-xs` 11, `--text-sm` 12, `--text-base` 13, `--text-md` 14, `--text-lg` 16, `--text-xl` 20, `--text-2xl` 26 | tabular numerals for all metrics (`font-variant-numeric: tabular-nums`) |
| Space | `--s-1` 4 px … `--s-8` 32 px (4 px grid) | |
| Radius | `--r-sm` 4, `--r-md` 6, `--r-lg` 10 | no pill-shaped cards; pills only for badges |
| Elevation | `--shadow-1` (raised), `--shadow-2` (overlay) | dark theme uses lighter borders more than shadows |
| Motion | `--dur-fast` 120 ms, `--dur` 180 ms, `--dur-slow` 240 ms, `--ease-out` | all zero under reduced motion |

## 3. Work-state language (`design/states.ts`)

The mandate's eight states are distinct in colour **and** glyph **and** label (never colour alone):

| UI state | Harness states | Colour | Glyph |
|---|---|---|---|
| active | RUNNING | blue | filled circle with a pulse *on event arrival only* |
| waiting | READY, CONTINUE (queued), RETRY_WAIT | slate (muted) | hollow circle |
| blocked | HOLD, PARKED, unmet dependency / scope wait / auth hold | amber | bar |
| reviewing | REVIEWING (and WORKER_DONE while a principal activation holds the lease) | violet | eye |
| submitted | WORKER_DONE | cyan | arrow-up |
| correction | NEEDS_FIX, CONTINUE after review | amber outline | rotate |
| accepted | ACCEPTED | emerald outline | check |
| integrated | MERGED | emerald solid | check in filled circle |
| failed | WORKER_FAILED, WORKER_STOPPED, DISPATCH_FAILED | rose | cross |
| cancelled | CANCELLED | faint | slash |
| unknown | anything unmapped | faint | question mark |

`stateVisual(harnessState)` is the single mapping; unit-tested so a new harness state can never render as success.

## 4. Team identity (`design/agents.ts`)

| Role | Colour | Mark | Notes |
|---|---|---|---|
| Principal engineer | electric blue | hexagon "P" | one per project |
| Advisor | violet | diamond "A" | shown **only** with its real availability (`unknown`/`off`/`available`); consultation is drawn only from an observed event — never simulated (D14) |
| Worker n | emerald family | rounded square with the task id | identity = task + attempt + provider session |
| Owner | amber | circle "O" | owner instructions, approvals |
| Supervisor | slate | square "S" | infrastructure events |

Model attribution is always the observed model string (`claude-opus-5-5`, `deepseek/deepseek-flash`), with
"configured" explicitly labelled when no observation exists (D29).

## 5. Motion and feedback (mandate §11)

Feedback is a short, single highlight (≤ 600 ms) on the element the event concerns, triggered by the event's arrival
in the stream: `task.dispatched` (row enters, blue), `legacy.worker_done` (cyan), a principal activation starting
(violet), `task.transition → MERGED` (emerald fill settles), `test.result` with zero failures (emerald tick).
No confetti, no counters, no looping animation. With reduced motion the same events change colour without movement.
Replayed history (initial load, reconnect catch-up) never animates.

## 6. Primitives (component contracts)

`StatusBadge`, `AgentMark`, `Kbd`, `Panel` (header/body/toolbar slots), `Section`, `Empty`, `Loading`, `ErrorState`,
`Unknown`, `Timestamp` (absolute + relative, tabular), `Id` (monospace, copyable), `UntrustedText` (plain text,
labelled, never HTML). Later stages add: `DataTable` (React Aria + TanStack Virtual), `SplitPane`
(react-resizable-panels), `CommandPalette` (cmdk), `Graph` (@xyflow/react + dagre), `Markdown` (react-markdown, no raw
HTML), `CodeBlock`/`Diff` (shiki + parse-diff), `TimeSeries` (uPlot). Technology decision: DECISIONS D31.

## 7. Rules for contributors (workers and principal)

- Import tokens through CSS variables only; no hex colours, px font sizes or ad-hoc shadows in components.
- Use `stateVisual()` and `agentIdentity()`; never colour a state by hand.
- Every view must define its empty, loading, error and disconnected states (see `docs/design/UX_SPEC.md`).
- Every view gets a native screenshot review before acceptance (`docs/design/VISUAL_ACCEPTANCE.md`).
