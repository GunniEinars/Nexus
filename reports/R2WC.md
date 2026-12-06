# R2WC — WS6 element inspection: research, design and read-only CDP probe

## Outcome

Delivered the WS6 groundwork for mission R2, task C:

- `docs/research/element-inspection.md` — research and design for CDP over a loopback WebView2 debug port and
  Windows UI Automation, their security models, the exact CDP methods used, and how element facts should attach to
  the fixed W3 visual-feedback contract.
- `docs/operations/probes/cdp_inspect.py` — a stdlib-only, **read-only** CDP probe. It reads `/json/list`, picks a
  page target, verifies the loopback websocket URL, speaks a bounded RFC 6455 client, and sends only nine
  allow-listed methods. `Runtime.evaluate`, `Input.*`, `DOM.set*`/`remove*` and `Page.navigate` are refused before a
  frame is written.
- `tests/test_cdp_inspect.py` — a stdlib stub CDP server in a thread plus framing edge cases; the legitimate
  inspection path is covered end to end (D26).

No runtime behaviour of the supervisor or desktop app changed, no dependency was added, and no browser, app, agent
or provider was started. The probe has **not** been validated against a live WebView2 in this session; §6 says
exactly what the stub does and does not prove.

## Files changed

- `docs/research/element-inspection.md` (new)
- `docs/operations/probes/cdp_inspect.py` (new)
- `tests/test_cdp_inspect.py` (new)
- `reports/R2WC.md` (this report)

No other file was modified. In particular `DECISIONS.md` was not touched: the write scope excludes it, and this
task only adds a research note and an unwired probe, not a behaviour change that a decision entry would govern.

## What the probe does

1. `validate_host` accepts only `127.0.0.1`/`localhost`; `localhost` is additionally resolved and refused if any
   address is not loopback. The CLI has no host flag and always uses `127.0.0.1`.
2. `fetch_targets` uses `http.client` directly (no proxy, no redirects) to read `http://127.0.0.1:<port>/json/list`;
   the response is bounded at 4 MiB.
3. `pick_target` selects the explicit `--target` id or the first `type: "page"` target, and validates every
   candidate's `webSocketDebuggerUrl` first.
4. `WebSocket.connect` requires `ws://`, a loopback host, no credentials, no fragment and a valid non-zero port; it
   performs the RFC 6455 handshake and verifies `Sec-WebSocket-Accept` with a constant-time compare.
5. The client handles masked client frames, 7/16/64-bit lengths, text, fragmentation/continuation, ping→pong and the
   close handshake. Incoming and outgoing messages are bounded at 8 MiB; a server close/EOF is a clear error.
6. `ElementInspector` sends `DOM.enable`, `Accessibility.enable`, `DOM.getDocument`, `DOM.getNodeForLocation`,
   `DOM.describeNode`, `DOM.getBoxModel`, `Accessibility.getPartialAXTree`, then disables both domains in `finally`.
   The allow-list is enforced in `ElementInspector.request` **and** in `CdpConnection.build_message`.
7. Output JSON contains the target, the point, the node (`nodeName`, `localName`, `nodeType`, `backendNodeId`,
   `id`/`class` attributes), the box model (content/padding/border/margin quads + width/height) and the AX facts
   (role, name, description, ignored, bounded properties). Untrusted strings are truncated at 2000 characters;
   attribute pairs are scanned up to 256 and AX properties up to 64.

## Decisions made alone (and why)

1. **The CLI is fixed to `127.0.0.1`; only the library takes a host.** The task CLI is `--port` only and says
   "loopback only". A `--host` flag would invite misuse; tests can still call `validate_host`/`fetch_targets` with a
   bad host to prove the refusal. The library keeps a `host` parameter so that refusal is testable without touching
   a real endpoint.
2. **`--json` means compact JSON; the default is the same JSON, pretty-printed.** The spec says the output is JSON
   and also lists `[--json]`; this keeps both invocations machine-readable while making the flag meaningful.
3. **A missing box or AX node degrades instead of failing the whole inspection.** `DOM.getBoxModel` legitimately
   fails for elements with no layout box (e.g. `display:none`), and the AX domain is experimental. The probe keeps
   the node facts and records `box_model: null` + `box_error`, or an `accessibility.error`; a missing node from
   `getNodeForLocation` is fatal because there is nothing to report.
4. **Only `id` and `class` attributes leave the module.** The spec asks for those; exposing every attribute would
   increase untrusted text and privacy exposure for no product value.
5. **The AX output also includes `description` and `ignored`.** They are already in the bounded `AXNode` and cost
   nothing; `ignored` helps the consumer choose the right node when Chromium returns relatives.
6. **`wss://`, credentials, fragments and port 0 are refused.** The probe implements plaintext `ws` for a loopback
   endpoint; TLS is not implemented, and the other forms are never produced by a local CDP endpoint. Failing closed
   is safer than accepting a URL the client cannot handle correctly.
7. **`DOM.enable` and `Accessibility.enable` are sent even though some targets answer without them.** They make the
   node/AX answers deterministic across Chromium versions; `disable` is sent in `finally` and its errors are
   swallowed so cleanup cannot mask the real result.
8. **The full test suite ran without NEXUS's heavy lane.** The required `orch.py heavy acquire` command (and the
   same command wrapped in `privacy/content_free.py run --`) was refused by the content-free privacy guard because
   it treats the runtime path/script invocation as touching the user profile. I did not attempt any alternative
   spelling or workaround. The suite took 451 s; the result and the refusal are recorded here and in the research
   note.

## Sources consulted

Official documentation/specifications were fetched on 2026-12-06; every URL, version and commit is in
`docs/research/element-inspection.md` §10. The main ones:

- Chrome DevTools Protocol Viewer — https://chromedevtools.github.io/devtools-protocol/ (scope/trust statement,
  `/json/list`, websocket endpoints, Host/Origin restrictions, `DevToolsActivePort`; Stable 1.3).
- `ChromeDevTools/devtools-protocol` at commit `680f8a43a51872a4bc084e9603446c3cd7ff844a` (2026-12-05), raw
  `json/browser_protocol.json` and `json/js_protocol.json` (exact method signatures and types).
- Microsoft Edge DevTools Protocol — https://learn.microsoft.com/en-us/microsoft-edge/devtools/protocol/ (updated
  2025-11-26; `/json/list`, `Protocol-Version: 1.3`).
- WebView2 remote debugging — https://learn.microsoft.com/en-us/microsoft-edge/webview2/how-to/remote-debugging
  (updated 2026-09-02) and Playwright's WebView2 guide — https://playwright.dev/docs/webview2 (the
  `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9222` form).
- `ICoreWebView2EnvironmentOptions` — WebView2 1.0.4314.35, updated 2026-11-22 (AdditionalBrowserArguments).
- RFC 6455 — https://www.rfc-editor.org/rfc/rfc6455 (2011).
- UIA security overview (updated 2026-02-19), properties overview, element property identifiers, control patterns
  overview and "Using UI Automation for Automated Testing" (the last four updated 2025-07-16).
- Repo: `src/command_center/native.py`, `apps/desktop/src/api/types.ts`, the W3 mission plan, roadmap V1,
  REQUIREMENTS WS6, and `docs/research/competitive/visual-feedback-survey.md` (cross-reference only).

## Commands and results

All Python commands were run from the worktree root with `DCC_DATA_ROOT`, `ADCC_ROLE` and `ADCC_TASK_ID` unset.

| Command | Result |
|---|---|
| `python -m pytest tests/test_cdp_inspect.py -q` | **25 passed in 1.15s**, exit 0 |
| `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q` | **678 passed in 451.06s (0:07:31)**, exit 0 |
| `python -m py_compile docs/operations/probes/cdp_inspect.py tests/test_cdp_inspect.py` | exit 0 |
| `python docs/operations/probes/cdp_inspect.py --help` | usage printed; `--port`, `--target`, `--x`, `--y`, `--json`, `--timeout` |
| heavy-lane `acquire` (given command, then wrapped in `privacy/content_free.py run --`) | refused by the content-free privacy guard on both attempts; no exit code reported |

An earlier full-suite run on the pre-final code head (before the last port-validation fix and its test case) was
**677 passed in 494.60s**, exit 0. The 678-passed run is the final code; the only later commits add this report and
update the research note's recorded counts.

The 25 test cases cover the required list: legitimate end-to-end inspection (D26), the allow-list refusing six
mutating methods with zero connection calls, six non-loopback host forms, eight unsafe websocket URLs (including
port 0), oversize frames/sends, abrupt server close, close frame 1001 + reply, fragmented reassembly with an
interleaved ping, and bounded untrusted strings. The research note §8 has the per-test table.

## Security review of this change

- The only listening/connecting code is in the probe; it refuses non-loopback hosts and non-`ws` URLs. Tests use
  loopback sockets only and never start a browser or a process.
- The allow-list is a **client-side** guard, not a boundary: the CDP port itself remains a full control channel. The
  research note says this plainly and recommends diagnostics/qualification only, owner-run, never in owner builds.
- UIA is researched only. Its PID scoping is explicitly described as a client-side filter, not a security boundary,
  and no UIA code was added.
- No credentials, provider calls, installs, network tests or protected paths were used. Public documentation was
  fetched for the research.

## Limitations and open questions

- No live WebView2/Chromium qualification. The stub proves the client, protocol framing, refusals and output shape,
  not the real target list, AX fidelity or the Tauri/WebView2 coordinate mapping.
- No selector is produced. A durable element identity needs a selector or DOM path, which is future work; the current
  `backendNodeId` is session-local and must not be persisted as identity.
- Shadow DOM, iframes, DPR/offset mapping and screenshots are out of scope for this probe.
- UIA is not implemented; it needs the privacy guard's owned-PID-tree scoping and an owner decision on the COM
  approach (`ctypes` vs a new `comtypes` dependency).
- Wiring an element-facts panel or an `element` field in `VisualFeedbackRecord` is a contract/product change outside
  this task and needs principal/owner approval.
- The heavy-lane refusal is recorded rather than worked around; the principal may choose to re-run the suite under
  the lane.

## Owner approvals that would be required

- Integrating element inspection into the desktop UI or the visual-feedback record (contract addition).
- Opening a CDP port in anything other than a NEXUS-launched validation build — not recommended.
- Exposing any CDP client to agents as a tool — needs a SECDEC/threat-model decision.
- A UIA implementation — owner approval of PID scoping and, if `comtypes` is chosen, POL2 approval.
