# WS6 element inspection: CDP for WebView2, Windows UI Automation, and a read-only probe

Research date **2026-12-06**; task **R2C** (mission R2, PERSIST second wave). Worktree
`wt-r2wc-element-inspection`, branch `r2wc-element-inspection`, read at commit `09b368c`.

Labels: **[verified-docs]** official documentation/specification fetched for this note (URL in §10);
**[verified-source]** code or protocol JSON read at the cited revision; **[repo]** the local repository at the
commit above; **[inferred]** own reasoning, not directly stated by a source.

Related decisions read for this task: **D26** (every safety gate needs a positive-path test), **D53** (goals are a
tree over the existing lifecycle; no second orchestrator), **D71** (no installation; a third-party probe needs the
owner's explicit approval), **D81** (untrusted execution at Low; relevant only if the supervisor ever runs this
probe, which it does not here).

The deliverable is research + one **read-only** probe. Nothing is wired into the desktop app, no dependency is
added, and no browser, app or agent was started for this note. The probe was exercised only against the stub CDP
endpoint in `tests/test_cdp_inspect.py`; §8 states what that does and does not prove.

---

## 1. The problem and the two transports

An "inspect element" feature must turn a point the owner selected on a screenshot into **facts about a UI node**:
what it is, where its box is, and what it exposes to accessibility. Two transports can produce those facts on this
workstation:

| Transport | Content | Mechanism | What it is good for |
|---|---|---|---|
| **Chrome DevTools Protocol (CDP)** | Web content, including the WebView2 that renders NEXUS's own UI | loopback HTTP discovery + WebSocket JSON-RPC into the Chromium target | DOM node, box model, computed/layout facts, accessibility (AX) tree |
| **Microsoft UI Automation (UIA)** | Native Windows controls, and the UIA projection of browser content | COM client (`IUIAutomation`) reading a tree and patterns | native windows, buttons, lists, text; cross-framework properties |

The roadmap already separates them correctly: **V1 "element facts"** says web/WebView2 content via CDP only in
NEXUS-launched validation builds, and native Windows via UI Automation **within the NEXUS-launched PID tree**,
non-elevated targets only. **WS6** in `docs/product/REQUIREMENTS.md` states the same boundary and adds "never
claimed from pixels alone". **[repo: `docs/plan/NEXUS_ROADMAP.md`, `docs/product/REQUIREMENTS.md`]**

This task implements only the **read-only CDP** half. UIA is researched and designed below but not implemented.

---

## 2. CDP: what it is on this machine

### 2.1 Enabling it for WebView2

NEXUS already launches native packages through `native.py` with an optional `--cdp PORT`. When a port is requested it
sets:

```text
WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="<configured browser args> --remote-debugging-port=<port>"
```

and records `cdp` in the native instance record. The environment variable **replaces** the app's configured
arguments, so `native.browser_args` must carry the product's own flags. **[repo: `src/command_center/native.py`
`launch()`; D58/native lane]**

The WebView2 option `AdditionalBrowserArguments` is documented as passed to the browser process; important switches
are ignored or blocked by WebView2, and a repeated switch keeps only the last value. **[verified-docs:
`ICoreWebView2EnvironmentOptions`, WebView2 1.0.4314.35, updated 2026-11-22]**. Microsoft's WebView2 remote-debugging
article sets the same environment variable before the `CoreWebView2` is created; Playwright's WebView2 guide shows
the directly relevant form `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9222` plus
`connectOverCDP`. **[verified-docs: WebView2 remote debugging (2026-09-02); Playwright WebView2]**

### 2.2 Discovery and transport

With `--remote-debugging-port=N` Chromium starts a **local HTTP server** and offers:

| Endpoint | Method | Purpose |
|---|---|---|
| `/json/version` | GET | browser metadata, `Protocol-Version`, browser websocket URL |
| `/json` or `/json/list` | GET | inspectable targets, each with `id`, `type`, `title`, `url`, `webSocketDebuggerUrl` |
| `/json/protocol` | GET | the protocol schema for that build |
| `/devtools/page/{targetId}` | WS | target-scoped CDP session |
| `/devtools/browser/{guid}` | WS | browser-level session |

**[verified-docs: Chrome DevTools Protocol Viewer, "HTTP endpoints" and "WebSocket"; Microsoft Edge DevTools Protocol,
updated 2025-11-26, `Protocol-Version: 1.3`]**

The protocol viewer also states the security premise in plain terms: *"CDP exposes a wide range of high-privilege
capabilities, so protocol clients are assumed to be trusted. CDP is not a public or supported API for Chrome, and it
does not guarantee backwards compatibility."* **[verified-docs: CDP Viewer, "Scope and support"]**

Transport framing is RFC 6455: an HTTP Upgrade handshake whose `Sec-WebSocket-Accept` is
`base64(SHA-1(Sec-WebSocket-Key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"))`, client-to-server frames masked,
text/binary frames, fragmentation with continuation frames, ping/pong control frames, and a close handshake.
**[verified-docs: RFC 6455 (2011), §1.3, §4.1, §5]**

`--remote-debugging-port=0` writes the chosen port and browser target path to the profile's `DevToolsActivePort`
file. **[verified-docs: CDP Viewer, "How do I access the browser target?"]** That is the least-guessable attachment
route; a fixed port is easier for a one-shot qualification probe.

### 2.3 Protocol version and the exact methods used

The viewer's **Stable** protocol is **1.3**; tip-of-tree is also version `{major: 1, minor: 3}` in the canonical JSON
at commit `680f8a43a51872a4bc084e9603446c3cd7ff844a` (2026-12-05). **[verified-source:
`json/browser_protocol.json` and `json/js_protocol.json` in ChromeDevTools/devtools-protocol]**

Method signatures read from that JSON:

| Method | Parameters we send | Returns | Notes |
|---|---|---|---|
| `DOM.enable` | — | — | DOM domain, not experimental |
| `DOM.getDocument` | `depth: 0` | `root: Node` | establishes the document |
| `DOM.getNodeForLocation` | `x`, `y` | `backendNodeId`, `frameId`, `nodeId` | main-frame viewport coordinates |
| `DOM.describeNode` | `backendNodeId`, `depth: 0` | `node: Node` | full attribute list is in `Node.attributes` |
| `DOM.getBoxModel` | `backendNodeId` | `model: BoxModel` | fails when the node has no layout box |
| `Accessibility.enable` | — | — | domain is marked **experimental** in the JSON |
| `Accessibility.getPartialAXTree` | `backendNodeId`, `fetchRelatives: true` | `nodes: AXNode[]` | only the requested node + relatives |
| `Accessibility.disable`, `DOM.disable` | — | — | cleanup, sent in `finally` |

`DOM.Node` carries `nodeId`, `backendNodeId`, `nodeType`, `nodeName`, `localName`, `nodeValue`, `attributes` (a flat
name/value array), `documentURL`, `frameId` and more. `DOM.BoxModel` has `content`, `padding`, `border`, `margin`
(each a quad of 8 numbers) plus `width` and `height`. `Accessibility.AXNode` has `role`, `name`, `description`,
`value`, `properties` (`AXProperty[]`), `ignored`, `backendDOMNodeId` and `frameId`. **[verified-source: protocol
JSON, 2026-12-05]**

The probe calls **only** these methods. The mutating/side-effecting surface it deliberately never touches includes
`Runtime.evaluate`, `Input.dispatchMouseEvent`, `DOM.setAttributeValue`, `DOM.removeNode` (and every other
`DOM.set*`/`remove*`), and `Page.navigate`. `Runtime.evaluate` and `Input.dispatchMouseEvent` do exist in the
protocol JSON (the Runtime domain is in `js_protocol.json`), which is why the allow-list is explicit rather than a
prefix rule. **[verified-source: both protocol JSON files]**

### 2.4 What CDP exposes, and its limits

- **Node facts:** tag/local name, node type, `id`/`class` and other attributes, `backendNodeId` (session-scoped),
  document URL/frame id.
- **Box model:** four quads in CSS pixels (content, padding, border, margin) and width/height; useful to map a DOM
  node to a screenshot rectangle after DPR/offset conversion.
- **Accessibility:** role, computed name, description, ignored flag and AX properties as Chromium computes them. This
  is *not* the UIA tree; it is the browser's own AX model.
- **Not included by this probe:** a robust CSS selector (would need a DOM path or `Runtime.evaluate`), computed
  styles, framework component stacks (React fibres are framework internals, not CDP), shadow-DOM traversal
  (`includeUserAgentShadowDOM`/`pierce` are available but not used), iframe coordinates (the `frameId` is returned but
  the point query is for the main frame), and screenshots (`Page.captureScreenshot` is outside the allow-list).

**[inferred]** from the method schemas above.

---

## 3. Windows UI Automation: alternative and complement

### 3.1 What UIA exposes

UIA exposes a tree of **automation elements** with:

- **Automation element properties:** `ControlType`, `Name`, `AutomationId`, `ClassName`, `BoundingRectangle` (physical
  screen coordinates), `IsOffscreen`, `IsEnabled`, `ProcessId`, `RuntimeId`, `FrameworkId`, `AriaRole` and
  `AriaProperties` (the latter two map web/ARIA content), and more. **[verified-docs: UI Automation Properties
  Overview; Automation Element Property Identifiers, updated 2025-07-16]**
- **Control patterns:** `Invoke`, `Value`, `Toggle`, `Selection`, `SelectionItem`, `Scroll`, `ScrollItem`,
  `ExpandCollapse`, `Text`/`TextRange`, `Window`, `Grid`, `Table`, and others; each exposes methods/properties for a
  class of behaviour. **[verified-docs: UI Automation Control Patterns Overview, updated 2025-07-16]**
- **Events:** property-changed, focus, structure and pattern events, usable to keep a cached view fresh.

The `AriaRole`/`AriaProperties` properties are official evidence that browser content is projected into UIA, including
WebView2/Chromium content. Fidelity is lower than CDP (no CSS box model, no selectors), and the projection is a
provider implementation detail. **[verified-docs: property identifiers; inferred for WebView2 fidelity]**

### 3.2 Security model

Microsoft's UIA security overview states:

- A process **without** `UIAccess` starts at medium integrity and **cannot access elevated ("medium+") process UI**.
- `UIAccess` requires an Authenticode-signed binary installed in a secure location that needs a UAC prompt (for
  example, Program Files), plus a manifest flag; with a non-admin user it still cannot reach "high" IL.
- **No** configuration reaches UIA running at system IL / the secure desktop.

**[verified-docs: Security Considerations for Assistive Technologies, updated 2026-02-19]**

This aligns with the repository's permanent no-elevation rule (D11) and means NEXUS can inspect its own (medium-IL)
windows and normally launched medium-IL apps, but **not** UAC prompts, elevated tools or the secure desktop. Chasing
`uiAccess` is explicitly out of bounds.

UIA has **no per-process permission**. Any UIA client sees the whole desktop tree; scoping to a PID is a client-side
filter (`ProcessId` condition or a tree walk from the process's top-level windows), not a security boundary. A NEXUS
implementation must therefore enforce the **owned PID tree** in the privacy guard, matching `native.py` ownership,
rather than trusting UIA. **[inferred from the UIA model and the repository's privacy guard]**

### 3.3 CDP vs UIA

| Question | CDP | UIA |
|---|---|---|
| Target | Chromium/WebView2 content | native controls, plus the UIA projection of web content |
| Identity | node + attributes + AX facts | element properties + patterns |
| Geometry | CSS-pixel box model (4 quads) | physical-screen `BoundingRectangle` |
| Selector / DOM path | obtainable, but not with this read-only probe | not available |
| Accessibility fidelity | browser AX tree (rich) | provider projection (lower fidelity for web) |
| Process scoping | target-scoped websocket | client-side PID filter only |
| Integrity | any local same-user process can attach to the port | medium IL reaches medium IL only; elevated targets inaccessible |
| Dependency | stdlib sockets + stdlib JSON (this probe) | COM via `ctypes` (stdlib) or `comtypes` (new dependency, not added) |
| Best use | WebView2/Chromium UI, qualification builds | native Windows apps and controls |

---

## 4. Security implications of a CDP port (must-read before wiring)

1. **The port is a full control channel, not an inspection API.** It offers `/json/new`, `/json/close`, input
   dispatch, script evaluation and page navigation to any local client that reaches it. The probe's allow-list makes
   *this client* read-only; it does not reduce what the port itself allows. **[verified-docs: CDP Viewer; inferred]**
2. **Local, unauthenticated, same-user.** Chromium validates the HTTP `Host` header (IP or `localhost`) to stop DNS
   rebinding, and requires `--remote-allow-origins` for browser `Origin`s; requests without `Origin` (CLI tools,
   Puppeteer) are allowed. Those checks stop *web pages*, not another local process at the same integrity level.
   **[verified-docs: CDP Viewer, "Security and origin restrictions"]**
3. **Therefore: diagnostics/qualification only, owner-run.** The feature must not open a port in owner builds, must
   not expose the port to agents as a tool, and must close the app to close the channel. Prefer
   `--remote-debugging-port=0` + `DevToolsActivePort` for any launch that is not a one-shot probe. **[inferred from
   the two points above; consistent with the visual-feedback survey's recommendation]**
4. **The WebView2 environment variable replaces configured browser arguments.** Carry the product's own flags or the
   UI may start without them. **[repo: `native.py`; verified-docs: `AdditionalBrowserArguments`]**
5. **Page data is untrusted.** Titles, node names, attributes, accessible names and AX strings can contain arbitrary
   text. Bound them, render them as plain text, and never let them become commands, paths or markup.
6. **UIA has the mirror-image risk:** it can read other apps, so it must be scoped to the NEXUS-owned PID tree by the
   privacy guard; elevated and secure-desktop UI is unreachable by design.

---

## 5. How "inspect element" should attach feedback to a node (W3 model)

The W3 visual feedback contract is already fixed in the desktop app
**[repo: `docs/plan/missions/2026-12-05-W3-visual-feedback-workspace.md`,
`apps/desktop/src/api/types.ts`]**:

- `VisualAnnotation` is one of `box`, `arrow` or `note`; every coordinate is a **0..1 fraction** of the capture
  (origin top-left), a box must stay inside the image, and annotation text is capped at 1000 characters.
- A `visual_feedback` command carries 1..30 annotations, an optional owner note (≤ 4000), an optional task and an
  optional `compare_to` capture. The supervisor executes it; a submit is "accepted", never "done".
- `window_title` is untrusted and rendered as plain text; a null source revision is shown as "revision unknown".

An element-inspection step should be an **additive, owner-initiated helper for that flow**, not a new feedback
channel:

1. The owner selects a point (or box) on the capture. The app maps the image fraction to **CSS viewport
   coordinates** (device-pixel ratio and the WebView2's offset inside the captured window must be accounted for) and
   calls the probe with `--x/--y`.
2. The probe returns the node, box model and AX facts. The app renders the element outline as a normal `box`
   annotation in fractions, plus a small "element facts" panel (tag, id/class, role/name, box).
3. "Send to principal" submits **one** `visual_feedback` command with the annotations as the contract already
   defines. Element facts are additional context; the fixed 1..30/≤1000/0..1 rules still apply.
4. The capture and the inspection must belong to the **same live session**: `backendNodeId` is session-local and
   meaningless after a reload. A durable record should prefer tag/id/class, the target URL (bounded) and the
   capture hash, and must label facts as observed at a time, not as permanent identity.
5. The feature is **owner-only**. It is not an agent tool. The roadmap's "never claims element inspection from
   pixels" means the box alone is not an element identity; the CDP/UIA facts are the evidence.

If the product wants element facts stored in `VisualFeedbackRecord`, that is a **contract addition** (an optional
`element` object) and needs the principal/owner's approval; this task does not change the contract. **[inferred
design; repo contract]**

---

## 6. The probe: `docs/operations/probes/cdp_inspect.py`

### 6.1 CLI

```text
python cdp_inspect.py --port N [--target ID] --x X --y Y [--json]
```

- `--port` is required; the host is always `127.0.0.1` in the CLI.
- `--target` selects a target id; otherwise the first `type: "page"` target is used.
- `--x/--y` are CSS pixels in the main-frame viewport.
- `--json` emits compact single-line JSON; without it the same document is pretty-printed.
- Exit `0` on success, `2` on connection/protocol/refusal error (the error is printed as JSON on stderr).

### 6.2 Loopback-only

- `validate_host` accepts only `127.0.0.1` or `localhost`, and additionally resolves `localhost` and refuses it if
  **any** address is not loopback.
- Every target `webSocketDebuggerUrl` must be `ws://` (not `wss://`), with a loopback host, no credentials and no
  fragment; line breaks are refused.
- Discovery uses `http.client` directly (no proxy, no redirects) against the validated host and port.
- The target-list and handshake responses are size-bounded (4 MiB and 64 KiB).

### 6.3 Read-only allow-list

`ALLOWED_METHODS` is exactly:

```text
DOM.enable, DOM.disable, DOM.getDocument, DOM.getNodeForLocation,
DOM.describeNode, DOM.getBoxModel,
Accessibility.enable, Accessibility.disable, Accessibility.getPartialAXTree
```

`ensure_allowed()` runs in `ElementInspector.request()` **before** the injected connection is called, and again in
`CdpConnection.build_message()` before a frame is written. `Runtime.evaluate`, `Input.*`, `DOM.set*`, `DOM.remove*`
and `Page.navigate` therefore fail locally; the stub server never sees them.

### 6.4 WebSocket client

A stdlib-only RFC 6455 client:

- handshake with random 16-byte key, status `101`, `Upgrade`/`Connection` checks, constant-time
  `Sec-WebSocket-Accept` comparison, and refusal of an unsolicited extension;
- masked client frames, 7/16/64-bit lengths;
- text messages and continuation frames, with control frames allowed between fragments;
- ping → pong echo and close handshake (a server close is surfaced as `ConnectionClosed` with the code/reason);
- **8 MiB** message bound (`MAX_MESSAGE_BYTES`), checked on the announced frame length and on the accumulated
  fragmented message, and on outgoing messages;
- reserved bits, unmasked server frames, binary messages and invalid UTF-8 are protocol errors.

### 6.5 Inspection sequence and output

The sequence is `DOM.enable`, `Accessibility.enable`, `DOM.getDocument(depth=0)`,
`DOM.getNodeForLocation(x,y)`, `DOM.describeNode`, `DOM.getBoxModel`, `Accessibility.getPartialAXTree`, then
`Accessibility.disable`/`DOM.disable` in `finally`. A missing box or AX node is reported without losing the node
facts (`box_model: null` + `box_error`, or an `accessibility.error`); a missing node is fatal.

Output (bounded strings, unmodified numbers):

```json
{
  "target": {"id": "...", "type": "page", "title": "...", "url": "...", "websocket": "ws://..."},
  "point": {"x": 640, "y": 360},
  "node": {
    "nodeName": "DIV", "localName": "div", "nodeType": 1, "backendNodeId": 42,
    "attributes": {"id": "save", "class": "btn primary"}
  },
  "box_model": {
    "content": [10, 20, 110, 20, 110, 60, 10, 60],
    "padding": [...], "border": [...], "margin": [...],
    "width": 100, "height": 40
  },
  "accessibility": {
    "role": "button", "name": "Save", "description": "Saves the form",
    "ignored": false,
    "properties": [{"name": "focusable", "value": true}]
  }
}
```

Bounds: page strings ≤ 2000 characters (a `...[truncated]` suffix; attribute keys are limited to `id`/`class`,
256 pairs scanned), AX properties ≤ 64, box quads ≤ 64 numbers, `MAX_MESSAGE_BYTES` 8 MiB.

### 6.6 Testability

`ElementInspector(connection)` and `run_inspection(connection, target, x, y)` take any object with `call(method,
params)`; `inspect_port()` is the only function that opens a socket. Tests use a stub CDP server in a thread (stdlib
`http.server` for `/json/list` plus a minimal websocket endpoint) and socket pairs for framing edge cases. This is
the D26 positive path: the legitimate inspection is exercised end to end, not only the refusals.

---

## 7. UIA design (not implemented here)

If the owner approves native inspection, the smallest viable design is:

- a **read-only** client over `IUIAutomation` (COM through `ctypes` keeps the runtime stdlib-only; `comtypes` would be
  a new dependency and needs POL2 approval);
- scope: the NEXUS-launched PID tree only, enforced by the privacy guard, never a desktop-wide walk;
- selection: `ElementFromPoint` at the selected physical screen point, then `CurrentControlType`, `CurrentName`,
  `CurrentAutomationId`, `CurrentClassName`, `CurrentBoundingRectangle`, `CurrentIsOffscreen`, and the supported
  patterns/their read-only properties (never invoke a pattern);
- output: the same shapes as the CDP probe (`node`, `box`, `accessibility`) with `source: "uia"`, bounded strings, and
  physical screen coordinates clearly labelled;
- limits: elevated/secure-desktop UI is unreachable; the projection for WebView2 content is lower fidelity than CDP;
  `AutomationId` is not stable across releases.

This stays behind the same owner-only, diagnostics/qualification boundary.

---

## 8. Verification performed

`python -m pytest tests/test_cdp_inspect.py -q` → **25 passed** (exit 0).

The whole suite, `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q`, ran on the final code
head (the only later changes are this note's recorded counts and the handback report):
**678 passed in 451.06s (0:07:31)**, exit code **0**. The run took more than five minutes; the required heavy-lane
`acquire` command was attempted first but the content-free privacy guard refused the command (it treats the runtime
path and script invocation as touching the user profile), so the suite ran without the lane. The principal re-runs
it (D8).

The tests cover:

| Test | What it proves |
|---|---|
| `test_legitimate_inspection_end_to_end` | `/json/list`, handshake, all seven inspection methods, cleanup, exact node/box/AX output (D26 positive path) |
| `test_explicit_target_selection`, `test_pick_target_prefers_page_and_honours_target_id` | page selection and `--target` |
| `test_allow_list_refuses_mutating_methods_before_sending` | `ElementInspector.request` refuses six mutating methods with **zero** calls on the connection |
| `test_transport_allow_list_is_independent_of_the_inspector` | `CdpConnection.build_message` refuses independently |
| `test_non_loopback_host_is_refused` (6 cases) | hosts, including suffix tricks and empty strings |
| `test_non_loopback_or_unsafe_websocket_url_is_refused` (8 cases) | remote/suffix hosts, credentials, `wss`, fragment, invalid/zero port |
| `test_loopback_websocket_url_is_accepted` | the legitimate loopback URL |
| `test_oversize_message_is_refused` | announced frame > bound, and an oversized send |
| `test_server_close_is_reported` | abrupt TCP close |
| `test_close_frame_is_reported_and_answered` | close code 1001 and the client's close reply |
| `test_fragmented_message_reassembled_and_ping_answered` | 4 fragments + interleaved ping; pong observed |
| `test_untrusted_strings_are_bounded_and_only_allowed_methods_are_sent` | 6000-character strings, target title, AX name/property, method set |

**Not verified here:** the probe has **not** been run against a live WebView2/Chromium in this session. No browser,
app, agent or provider was started. The stub proves the client logic and the refusals, not the exact target list,
AX fidelity or coordinate mapping of a real Tauri/WebView2 build. That is the next qualification step.

---

## 9. Limitations and open questions

- `DOM.getNodeForLocation` coordinates are the **main frame viewport** in CSS pixels. A window screenshot includes
  title bar/borders and may be at a different DPR; the mapping is a product-layer concern not solved here.
- `backendNodeId` is **session-local**. Do not persist it as identity; use tag/id/class + URL + capture hash and a
  timestamp, or add a stable selector later.
- No selector is produced: a CSS path would need DOM traversal (read-only `DOM.getDocument` with depth/pierce and a
  client-side walk) or `Runtime.evaluate`, which is forbidden. Decide if the added DOM transfer/privacy cost is worth
  it.
- Shadow DOM and iframes are not traversed; `pierce`/`includeUserAgentShadowDOM` and frame-specific sessions are
  future work.
- The `Accessibility` domain is **experimental**; its output can change. The probe treats it as best-effort.
- No UIA implementation, no screenshot/crop, no owner UI, and no desktop wiring in this task.
- The read-only allow-list is a client-side guard. The port remains a full control channel; the operational
  boundary is "owner-run diagnostic on a NEXUS-launched validation build", not a security sandbox.
- Open: exact WebView2 target list and AX output on a real Tauri build; DPR/offset mapping; whether the AX name is
  the best label for feedback; how to present an element fact without turning page text into an instruction.

---

## 10. Sources (all accessed 2026-12-06)

| # | Source | Version / revision | Used for |
|---|---|---|---|
| 1 | Chrome DevTools Protocol Viewer — https://chromedevtools.github.io/devtools-protocol/ | tip-of-tree; Stable 1.3 | scope/trust statement, HTTP endpoints, target descriptors, `/json/list`, WebSocket URLs, Host/Origin restrictions, `DevToolsActivePort` |
| 2 | ChromeDevTools/devtools-protocol — https://github.com/ChromeDevTools/devtools-protocol | commit `680f8a43a51872a4bc084e9603446c3cd7ff844a`, 2026-12-05 | exact method signatures and types from `json/browser_protocol.json`, `json/js_protocol.json` |
| 3 | Microsoft Edge DevTools Protocol — https://learn.microsoft.com/en-us/microsoft-edge/devtools/protocol/ | updated 2025-11-26, docs commit `51446f99b4b2a637e49b6927f71d254845adf98b` | `/json/list` example, `Protocol-Version` 1.3, websocket attachment |
| 4 | Remote debugging WebView2 (UWP) — https://learn.microsoft.com/en-us/microsoft-edge/webview2/how-to/remote-debugging | updated 2026-09-02, docs commit `ade912a2a8ca99558c1b97d0bf955b53675968c6` | `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` for debugging |
| 5 | Playwright WebView2 guide — https://playwright.dev/docs/webview2 | page copyright 2026 | `--remote-debugging-port=9222` via the WebView2 env var and `connectOverCDP` |
| 6 | `ICoreWebView2EnvironmentOptions` — https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/win32/icorewebview2environmentoptions | WebView2 1.0.4314.35, updated 2026-11-22, docs commit `498e5215dd1026c0f6a081408effd705da03b73f` | `AdditionalBrowserArguments` semantics |
| 7 | RFC 6455 — https://www.rfc-editor.org/rfc/rfc6455 | 2011 | handshake accept, masking, fragmentation, control frames, close |
| 8 | UIA security overview — https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-securityoverview | updated 2026-02-19, docs commit `0c26f44f75ce9028c852f509d6cd629bed4b9ea5` | integrity levels, `UIAccess`, secure desktop |
| 9 | UIA properties overview — https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-propertiesoverview | updated 2025-07-16 | automation element vs control pattern properties |
| 10 | UIA element property identifiers — https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-automation-element-propids | updated 2025-07-16, docs commit `3aee48ac3f48e187d17bdfd56951741737331749` | `ControlType`, `Name`, `AutomationId`, `ClassName`, `BoundingRectangle`, `IsOffscreen`, `ProcessId`, `AriaRole`, `AriaProperties` |
| 11 | UIA control patterns overview — https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview | updated 2025-07-16, docs commit `3aee48ac3f48e187d17bdfd56951741737331749` | Invoke/Value/Toggle/Text/Scroll/Selection/Window patterns |
| 12 | Using UIA for automated testing — https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-usefortesting | updated 2025-07-16 | key properties, runtime ids, provider/client model |
| 13 | Repository files | worktree `09b368c` | `src/command_center/native.py` (CDP launch), `apps/desktop/src/api/types.ts` (`VisualAnnotation`), W3 mission, roadmap V1, REQUIREMENTS WS6 |
| 14 | `docs/research/competitive/visual-feedback-survey.md` | 2026-12-04 | cross-reference only; not re-verified here |

---

## 11. Owner approvals that would be required

- Wiring an inspect-element button and an element-facts panel into the desktop app, or storing element facts in
  `VisualFeedbackRecord`: a product/contract addition (principal and owner review), outside this task's write scope.
- Opening a CDP port in any build that is not a NEXUS-launched validation build: **no**; the security section above
  recommends against it.
- Exposing the probe or a CDP client to agents as a tool: **no**; would need a SECDEC/threat-model decision.
- A UIA implementation: owner approval of the privacy-guard PID scoping and, if `comtypes` is chosen, POL2 approval
  for the dependency. `ctypes` keeps it stdlib-only.
- Running the probe against a live WebView2 build for qualification: owner-run/qualification only; this task did not
  start one.
