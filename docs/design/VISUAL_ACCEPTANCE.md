# Visual and usability acceptance (v1, 2026-12-04)

Mandate §13–§14. Functional tests never establish visual acceptance. A screen or component is accepted only after
**native rendering** in the Tauri application has been captured and inspected, and the defects found were fixed.

## Procedure

1. Build the app (`npx vite build`, `cargo build --release`).
2. Run `python tools/ui_snapshot.py --project <id> --out <dir>`: launches through `native.py` (native lane,
   isolated data directory, verified start, graceful close), captures **only the DCC window rectangle**, for each
   theme (dark, light) and window size (1280×800, 1600×1000, 1920×1080), for each screen (keyboard navigation).
3. Inspect every screenshot against the checklist below; record findings and fixes in the review record.
4. Repeat until no open defects; store accepted screenshots (synthetic or DCC's own data only) under
   `docs/design/screenshots/<date>/`.

Real project data may appear in screenshots only for projects whose content is not confidential (DCC itself and
synthetic projects).

## Gates

| ID | Gate | Evidence |
|---|---|---|
| V01 | Tokens only: no colours, font sizes, spacing or shadows outside `design/tokens.css` | lint test over `src/**` |
| V02 | State language: all eleven UI states distinct by colour + glyph + label; unknown never renders as success | unit test + screenshot |
| V03 | Typography and hierarchy: one H1 per screen, tabular numerals in metrics, no clipped text | screenshots ×3 sizes |
| V04 | Spacing/layout consistency on the 4 px grid; no overflow or horizontal scroll at 1280×800 | screenshots |
| V05 | Dark and light themes both professionally finished; contrast ≥ 4.5:1 (text) / 3:1 (UI) | screenshots + contrast check |
| V06 | High-DPI: crisp at 125 %, 150 % scaling (owner's monitors; DCC does not change display settings) | owner check |
| V07 | Empty, loading, error and disconnected states designed for every screen | screenshots via disconnected API / empty project |
| V08 | Keyboard: every action reachable, visible focus, command palette, shortcuts documented | manual + tests |
| V09 | Reduced motion respected; motion only from live events, none on replay | test + manual |
| V10 | Large data: 10,000 events and 200 tasks stay smooth (no frame drops on scroll) | measured |
| V11 | Long sessions: 8 h open with live streaming without degradation (memory bounded) | soak (plan A17) |
| V12 | Graphs interactive (pan, zoom, select, keyboard) and readable at all sizes | screenshots + manual |
| V13 | Native Windows: window state persisted, multi-monitor, DPI changes, notifications (when added) | manual |
| V14 | Final product screenshots: principal workspace, mission control, agent inspector, planning, quality, projects | final acceptance pack |

Status of each gate is tracked in `docs/acceptance/ACCEPTANCE_MATRIX.md`.
