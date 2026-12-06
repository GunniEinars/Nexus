# R4F — native visual regression and element-inspector support

Mission R4 (mandate APPR4, goal G-R4-engineering), WS3/WS6. Branch `r4f-native-visual`, based on `main`
at `82efe95`.

## What changed

### `docs/operations/probes/cdp_inspect.py`

- Extended the read-only allow-list with `DOM.querySelector` and `Page.getLayoutMetrics`. Mutating
  methods (`Runtime.evaluate`, `Input.*`, `DOM.set*`/`remove*`, `Page.navigate`, `Page.captureScreenshot`)
  remain outside the default set.
- `CdpConnection` / `ensure_allowed` now accept an explicit per-connection allow-list and an optional
  parameter guard. The default behaviour is unchanged; `visual_regression.py` uses its own narrower set.
- Added `layout_mapping(metrics)` and `screenshot_to_viewport(...)`:
  - CSS viewport size and scroll offset (`cssVisualViewport.pageX/pageY`, legacy fallback);
  - device-pixel ratio derived from the device/CSS layout-viewport widths (no `Runtime.evaluate`);
  - pure screenshot-pixel → CSS-point mapping, validated and tested for 1.0, 1.25, 1.5, 2.0 and 3.0 DPR
    with non-zero scroll.
- Added `ElementInspector.query_selector` / `run_query` / `query_port` and a `--selector` CLI form
  (`DOM.enable`, `DOM.getDocument`, `DOM.querySelector`, `DOM.describeNode`, `DOM.disable`). Empty and
  over-long selectors are refused before anything is sent; a miss (`nodeId: 0`) is reported, not raised.
- Point inspection now calls `DOM.getNodeForLocation` with `includeUserAgentShadowDOM: false` and
  describes the hit node with `depth: 1, pierce: true`, producing a bounded `context`:
  - `frame_id` from the hit test, `frames` for document content (iframe documents / `contentDocument`),
  - `shadow_roots` with `type` and `inspectable`,
  - `closed_shadow_root` when a closed root is encountered; the closed root is reported as not
    inspectable and is never entered.
  - If the hit test returns a document or an open shadow root (a container rather than an element), the
    walk descends to its first element child, bounded by depth and duplicate references.

### `docs/operations/probes/visual_regression.py`

- New `--cdp-attach 127.0.0.1:<port>` mode. It imports and reuses `cdp_inspect`'s loopback host
  validation, target discovery, `WebSocket` client and `CdpConnection`; nothing is duplicated.
- `VisualCaptureSession` sends only `VISUAL_METHODS = {Page.getLayoutMetrics, Page.captureScreenshot,
  Page.navigate}`. `Page.navigate` is accepted only through a guard that re-validates every call.
- Screenshot capture uses a CSS-pixel clip (`width`/`height` from `Page.getLayoutMetrics`, `scale: 1`),
  so the PNG is the window's CSS size even at DPR > 1. The report records the attach endpoint, target,
  and layout mapping under `cdp_attach`.
- `--sections` captures each desktop section id (copied from `apps/desktop/src/App.tsx`) as
  `native-<section>.png`. Navigation is `Page.navigate` with **only** a same-origin fragment change:
  scheme, host, port, path and query must be identical, and the fragment must match
  `^[a-z][a-z0-9-]{0,63}$`. `file:`, `javascript:`, credentials, other hosts/ports/paths/queries,
  empty or non-token fragments are refused before a frame is written.
- `--cdp-attach` refuses a URL, a non-loopback host, an invalid port and a non-loopback target
  websocket. `--sections` is rejected without `--cdp-attach`; `--cdp-attach` and `--base-url` are
  mutually exclusive. Existing headless-Edge behaviour and its injected-capture contract are unchanged.

### Tests and docs

- `tests/test_cdp_inspect.py`: extended the shared stub CDP server (layout metrics, screenshot PNG
  generation, navigation recording, selector and traversal responses) instead of adding a browser.
  New tests: DPR/scroll mapping (several DPRs), selector lookup end to end and refusals, iframe
  traversal, open shadow root reporting/descent, closed shadow root reported as not inspectable,
  missing hit node, allow-list composition.
- `tests/test_visual_regression.py`: new stub-backed tests for `--cdp-attach` end to end (PNG written,
  CSS size used, clip width/height, DPR from metrics), sections navigation, refused arbitrary
  navigation (no frame sent), mutating-method refusal before sending, loopback refusal, and CLI
  refusal. The existing tests still run unchanged.
- `tools/visual/README.md`: documents native attach, its allow-list and section limitation.

## Decisions made alone

1. **No existing hash router.** `apps/desktop/src/App.tsx` keeps the section in React state and does
   not read `location.hash`; there is no section hash route or non-input command reachable through CDP.
   I implemented the spec's explicitly allowed fallback: `Page.navigate` to a same-origin `#<section>`
   fragment, guarded to that exact form. I did **not** change `apps/desktop` (outside write scope).
   Consequence: real section captures will only be visually distinct after the desktop adds hash
   handling (wiring request below). This is also the reason sections are captured immediately after
   navigation: `Runtime.evaluate`/`Input.*` are forbidden, so there is no read-only settle check.
2. **Two allow-lists, one transport.** Rather than adding `Page.captureScreenshot`/`Page.navigate` to
   the inspector's default read-only list, the connection takes an explicit set and an optional guard.
   This keeps the inspector's guarantee intact while letting the capture mode reuse the same client.
3. **CSS-size capture via a clip.** `Page.captureScreenshot` without a clip returns device-pixel-sized
   output; the requirement is the window's CSS size, so the clip is derived from `Page.getLayoutMetrics`
   with `scale: 1`. DPR is still recorded for the mapping helper.
4. **DPR derivation.** Chromium's legacy `layoutViewport` values are device pixels and the `css*`
   fields are CSS pixels, so DPR = `layoutViewport.clientWidth / cssLayoutViewport.clientWidth`.
   Older builds without `css*` fall back to ratio 1.0.
5. **Traversal semantics.** A hit test normally returns the deepest exposed element. Only when it
   returns a document or shadow-root container does the walk descend (first element child). For a hit
   host, open shadow roots are reported (and can be traversed), while a closed root is reported as
   not inspectable rather than guessed at. This avoids claiming an element inside a closed root.
6. **Section ids** are the `SECTIONS` ids in `App.tsx`; target names are `native-<id>`, so `--only
   native-visual` filters one section.

## Commands and results (this session)

- `python -m py_compile docs/operations/probes/cdp_inspect.py docs/operations/probes/visual_regression.py tests/test_cdp_inspect.py tests/test_visual_regression.py`
  → exit 0, no output.
- `python -m pytest tests/test_cdp_inspect.py -q`
  → **43 passed**, exit 0.
- `python -m pytest tests/test_visual_regression.py tests/test_cdp_inspect.py tests/test_visual.py -q`
  → **74 passed**, exit 0.
- `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q`
  → **743 passed in 499.91s**, exit 0 (no failed/skipped/errors reported).
- Heavy-lane acquire was attempted first with the prescribed command for package R4F. The
  content-free privacy guard refused it ("this call touches a protected location ... recursive
  enumeration of the user profile root"). I did not work around the guard; the suite ran without the
  lane, as the earlier R2C qualification also recorded.

No browser, app, agent CLI, provider or network call was started. All CDP interaction in tests is the
stdlib stub server over a loopback socket in a thread.

## Limitations

- **Not qualified against a live WebView2.** The principal must capture the real native baselines and
  verify target discovery, `Page.getLayoutMetrics`, capture and hash navigation on the built desktop.
- **Desktop has no section hash route.** `--sections` currently produces one capture per navigation,
  but the app will not switch sections until `App.tsx` reads the hash (see wiring request).
- No settle wait after section navigation, because `Runtime.evaluate`/`Input.*` are forbidden in this
  mode. A real capture may need a short fixed delay or a desktop-side readiness signal.
- Selector lookup is against the main document only; shadow-root selectors are not searched.
- The traversal contract is necessarily conservative: it reports closed roots and iframe context but
  cannot identify an element inside a closed root or a cross-process frame.
- No `docs/DECISIONS.md` entry was added because that file is outside this task's write scope.

## Wiring request (principal)

Add hash-based section routing to `apps/desktop/src/App.tsx` (outside R4F write scope), so
`--sections` is meaningful against the real desktop:

- on mount, read `window.location.hash` (strip `#`), and if it matches a `SECTIONS` id, select it;
- listen for `hashchange` and apply the same mapping (ignore unknown values);
- keep normal state-based selection unchanged, and do not derive any new authority from the URL.

Optionally record the native-attach/allow-list design in `docs/DECISIONS.md` (D-numbered) if the
principal wants the two-allow-list split and hash-navigation guard recorded as a decision.
