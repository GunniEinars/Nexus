# R9C — Native element inspection driver (WS6)

## What changed and why

| File | Change |
|---|---|
| `docs/operations/probes/inspect_drive.mjs` (new) | JavaScript port of the read-only `cdp_inspect.py` inspection over loopback CDP. Arguments `<cdp-port> <out-dir>`. Inspects the sidebar **Mission Control** item, the shell **health pill** and the **first Connections card** (selector → describe → box → AX role/name → bounded text → screenshot → DPR point mapping → `DOM.getNodeForLocation` hit test). Writes `inspect-mission-control.png`, `inspect-health.png`, `inspect-connections-card.png`, prints one JSON result and exits 0 only when every check passed. |
| `tests/test_drivers_syntax.py` | Appended `docs/operations/probes/inspect_drive.mjs` to `DRIVERS` and updated the comment, as R9C's write scope allows. |
| `reports/R9C.md` (new) | This report. |

No runtime Python, desktop source, dependency or configuration file was changed.

## How the driver satisfies the assignment

- **Allow-list.** `ALLOWED_METHODS` is the `cdp_inspect.py` set (`DOM.enable/disable/getDocument/getNodeForLocation/describeNode/querySelector/getBoxModel`, `Page.getLayoutMetrics`, `Accessibility.enable/disable/getPartialAXTree`) plus `Page.captureScreenshot`, `Page.enable` and `Runtime.evaluate`. Every send goes through `ensureAllowed(method)`, which throws synchronously before the frame is written; `writeFrame` increments `framesSent` only when the socket is actually used.
- **`Runtime.evaluate` only for navigation.** It is reached only through `navigate()` and the two fixed driver-authored functions `pageOpenConnections` and `pageOpenMissionControl`, which click the Connections nav item and the Mission Control nav item. No argument-built expression, no page text as code.
- **Per-target inspection.** `DOM.getDocument` + `DOM.querySelector` resolve the selector; `DOM.describeNode` with `depth: -1, pierce: true` describes it and supplies bounded text from text-node `nodeValue`s; `DOM.getBoxModel` supplies the box; `Accessibility.getPartialAXTree` supplies role/name; `Page.captureScreenshot` supplies the image; `Page.getLayoutMetrics` supplies CSS viewport, DPR and scroll via the `layout_mapping` formula (device layout width / CSS layout width); `screenshot_to_viewport` maps the screenshot-pixel centre back to a CSS point; `DOM.getNodeForLocation` hit-tests it and the result is compared with the target's described subtree by `backendNodeId`.
- **Shadow roots / iframes.** The deep, pierced `DOM.describeNode` tree is scanned for `shadowRoots` and `contentDocument`. Open roots/frames are traversed; `none present` is reported when there are none; a closed root is reported as `closed shadow root is not inspectable`.
- **D26 refusal.** The driver self-tests its own guard with `DOM.setOuterHTML`, `Runtime.callFunctionOn`, `Input.dispatchMouseEvent` and `Page.navigate`: each must throw with `framesSent` unchanged. A legitimate `Page.getLayoutMetrics` call must pass the guard and add exactly one frame. The fields named in the assignment (`name`, `selector`, `text`, `role`, `ariaLabel`, `box`, `hitMatches`) are reported for every target, together with node, AX, structure and geometry evidence.

## Selectors used (source of truth)

| Target | Selector | Source |
|---|---|---|
| Mission Control sidebar item | `nav[aria-label="Sections"] button.sb-item[aria-label="Mission Control"]` | `apps/desktop/src/App.tsx:46` (label); `apps/desktop/src/shell/Sidebar.tsx:34` (`aria-label="Sections"`), `:55-56` (`button.sb-item`, `aria-label={s.label}`) |
| Health pill | `header.page-header .page-actions button.status-pill` | `apps/desktop/src/shell/Operations.tsx:7-16` (`StatusPill`, class `status-pill`, `aria-label="Operations: …"`), rendered in the shell header at `apps/desktop/src/App.tsx:234` |
| First Connections card | `div.cv-connections section.cv-card` (first in document order) | `apps/desktop/src/views/ConnectionsView.tsx:269,366,449,682,706,769,834,892,937` (`section.card.cv-card`), `:1049` (`div.cv-connections`) |

## Decisions made alone (and why)

1. **Health pill = the shell `StatusPill`, not the drawer `HealthBar` section.** The assignment names `section[role=status][aria-label="Health"]` in `components/HealthBar.tsx:75` unless a more specific "pill" exists in the shell. That `HealthBar` is rendered only inside the Operations drawer (`App.tsx:329`), and the drawer is closed by default; opening it would need a click outside the narrow `Runtime.evaluate` navigation allowance (or a forbidden `Input.*` call), so it is not reachable by this driver. The always-visible shell element is literally the status pill (`StatusPill`, class `status-pill`, `aria-label="Operations: <state>"`), rendered in the page header at `App.tsx:234`; that is the more specific pill and is the element inspected. This is a deliberate consequence of the assignment's own "health pill" fallback.
2. **Bounded text comes from the described DOM subtree.** `Runtime.evaluate` may not be used for reading page text, so `DOM.describeNode` (`depth -1, pierce`) is walked for text-node `nodeValue`s, with a 500-character bound and an open-shadow-root/iframe traversal. This uses only the read-only allow-list.
3. **Coordinate convention.** `DOM.getBoxModel` coordinates are taken as document/CSS pixels, matching `cdp_inspect.layout_mapping`/`screenshot_to_viewport`: the visual-viewport scroll is subtracted to get viewport CSS, multiplied by the derived DPR for the screenshot-pixel centre, then divided by DPR with zero scroll for `DOM.getNodeForLocation` (which takes viewport-relative CSS). The three targets are inspected at scroll 0.
4. **Box centre below the fold.** A Connections card can be taller than the viewport. If the mapped box centre is outside the CSS viewport, the driver hit-tests the centre of the box's visible intersection instead and records `usedVisibleIntersection: true` in `geometry`, rather than failing a card whose top is visible. The normal path always uses the box centre.
5. **Hit check by backend id.** The hit node is accepted when its `backendNodeId` appears in the target's described subtree (target or descendant), which is the ancestry check the assignment allows.

## Commands run and results (this session, final head)

```text
node --check docs/operations/probes/inspect_drive.mjs
  exit code 0

env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest tests/test_drivers_syntax.py -q
  7 passed in 0.66s
  pytest exit code 0

env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q
  1355 passed, 6 xfailed in 511.23s (0:08:31)
  pytest exit code 0
```

These are the final-head runs (code head `3f04ade`). An earlier full run in this session printed the same
`1355 passed, 6 xfailed` plus the pre-existing `SyntaxWarning: invalid escape sequence '\T'` in
`tests/test_profiles.py:143`; the final-head run printed no warning summary. Any later commit is this report's own
markdown only and cannot change a test result.

The heavy-lane `acquire` command from the assignment was attempted first and was refused by the content-free privacy guard
(`CONTENT-FREE GUARD (WORKFLOW 4.2): this call touches a protected location …`). It was not worked around; the whole suite
was run directly as the R2/R8 reports did, and the guard failure is recorded here. The heavy lane is therefore not held
by this task.

## Not run here (honesty)

- The driver was **not** connected to any desktop/CDP endpoint in this session; `node --check` only parses it. The
  refusal self-test, the three target inspections, the DPR hit tests, the navigation clicks and the screenshots run only
  when the principal runs the driver on the native lane. The principal re-runs the tests (D8).

## Exact native-lane command

```text
python docs/operations/probes/qualify_w3_ui.py dcc-auto docs/design/screenshots/2026-12-06-r9c inspect_drive.mjs
```

`qualify_w3_ui.py` launches the freshly built desktop on the native lane with a loopback CDP port, then runs
`node inspect_drive.mjs <cdp-port> <out-dir>` and closes the instance gracefully. The output directory receives the three
PNG screenshots plus the single JSON result (exit code 0 only when all checks pass).

## Limitations, open questions

- The live hit test depends on the WebView2 build reporting usable `cssLayoutViewport`/`cssVisualViewport` metrics. The
  driver derives DPR from layout-viewport widths exactly as `layout_mapping` does; if a build omits the `css*` fields the
  ratio falls back to 1.0 (Python behaviour), and the screenshot-delta detail makes that visible.
- `backendNodeId` is session-local; the driver uses it only within the same session, as the reference probe requires.
- The Accessibility domain is experimental; role/name are best-effort and a missing AX node is reported as a failed check.
- The driver inspects the shell's status pill rather than the drawer `HealthBar` section (decision 1). If the mission
  intended the drawer section, the driver would need an authorised way to open the drawer, which the current navigation
  allowance does not provide.
