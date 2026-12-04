# Visual development workflow survey: screenshots, element inspection, visual regression

Research date: **2026-12-04**. Labels: **[verified-source]** means code, README, or spec read at the cited revision.
**[verified-docs]** means official docs (fetched). **[docs-excerpt]** means an official docs page seen only as a search excerpt.
**[claim]** means marketing or third-party material. **[inferred]** means our own reasoning.
Product-specific detail for bb, TasteCode, and Conductor is in `bb.md`, `tastecode.md`, and `conductor.md`.

## Identity & sources (components surveyed)

| Component | Source / revision inspected | Licence | Windows |
|---|---|---|---|
| Playwright | microsoft/playwright `main` (docs `docs/src/test-snapshots-js.md`), pushed 2026-12-04 | Apache-2.0 | native |
| Playwright MCP | microsoft/playwright-mcp @ `1c3292069e5e04b6f206734eaa64464c6fc10cea` | Apache-2.0 | native (README has a Windows section) |
| Chrome DevTools MCP | ChromeDevTools/chrome-devtools-mcp @ `dff6128a7aca57ad2b8655285adeacd00a1b4d5f` (Puppeteer-based) | Apache-2.0 | native. Edge and **WebView2** are documented by Microsoft (learn.microsoft.com, doc commit `1b1d5c9`, 2026-11-23) |
| pixelmatch | mapbox/pixelmatch @ `40558aa7a835ce822771b564c88b644b455627df` | **ISC** | pure JS |
| odiff | dmtrKovalenko/odiff @ `6dd1e9629810042c03a81fc787f37b245772970a`, release v4.5.0 | **MIT** | `odiff-windows-x64.exe`, `-arm64.exe` release assets |
| looks-same / Resemble.js / ssim.js | gemini-testing/looks-same (2025-08) / rsmbl/Resemble.js (last push 2024-02) / obartra/ssim (**archived**) | MIT / MIT / MIT | JS |
| dssim | kornelski/dssim | **AGPL-3.0** | n/a (reject for code reuse) |
| BackstopJS / reg-suit / Lost Pixel | garris/BackstopJS / reg-viz/reg-suit / lost-pixel (**archived 2026-04**) | MIT | JS |
| Axe.Windows | microsoft/axe-windows @ `8d461c3bbcc0b107d9254c6111d7617c56b24776` | MIT | native, NuGet |
| Accessibility Insights for Windows | microsoft/accessibility-insights-windows @ `424dbec2cc4b24dde0a4d99fcf02f0a7012e139f` | MIT (`license.txt`; GitHub API shows "Other") | native |
| WinAppDriver | microsoft/WinAppDriver @ `09e3f7111eb2fae2b4eff0ab058cc7a5dbc14d02`, **last push 2025-04-14** | MIT | native |
| FlaUI | FlaUI/FlaUI @ `fd7cc64ab01908a0ae4cc7d05e704caa34f98d16` | MIT | native (.NET UIA wrapper) |
| dev-browser | SawyerHood/dev-browser @ `520ba5cb4fa2856a501376cd8a62fe54a6576549` | MIT | **"Windows … not yet supported"** (README) |

## Summary
1. Every agent IDE that does visual feedback has converged on the same primitive: **pick an element in an embedded browser, then send selector + text + box + a few computed styles + (React/Vue) component stack + a cropped screenshot into the prompt**.
   - Confirmed in source: bb agent-annotations, TasteCode annotations.
   - Confirmed in docs: Grok Build (ex-Cursor) Design Mode, Claude Code desktop, Devin Desktop (ex-Windsurf) "Send element".
2. "Agent verifies its own UI" is real but thin. Claude Code desktop's auto-verify screenshots, inspects the DOM, and clicks [verified-docs]. Only TasteCode documented a rigorous capture-settle-and-review protocol, and it has since removed that workflow.
3. For web content the inspection channel is CDP or DOM injection, and it works on Windows. NEXUS's own UI is **WebView2**, so CDP is obtainable without elevation, through Tauri `additionalBrowserArgs`, `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`, or in-process `CallDevToolsProtocolMethod`.
4. For native Windows, UI Automation reads any **same-or-lower integrity** process's tree from a normal medium-IL client. Elevated windows are off-limits without signed `uiAccess` in Program Files. Per-process scoping is a client-side filter, not a security boundary.
5. Visual regression on the open-source side is pixel diff with anti-alias detection (pixelmatch, used by Playwright; odiff for speed). Baselines are keyed by browser and platform. Hosted "AI visual review" services are claims, not reusable components.

## 1. How screenshot capture and annotation feed agents

| Tool | Mechanism | What the agent receives | Label |
|---|---|---|---|
| **Claude Code desktop** | Browser pane over a dev server started from `.claude/launch.json` (`runtimeExecutable`, `runtimeArgs`, `port`, `autoPort`, `url`, `env`). **`autoVerify` on by default**. "Select an element in the Browser" shortcut (Ctrl+Shift+B on Windows). Computer use (macOS and Windows) is the slowest fallback after connectors → Bash → Browser pane | "takes screenshots, inspects the DOM, clicks elements, fills forms, and fixes issues it finds"; selected element as context. Exact payload not documented | [verified-docs code.claude.com/docs/en/desktop] |
| **Grok Build (formerly Cursor; renamed 2026-11-30; cursor.com docs 308-redirect to docs.grok.com)** | Design Mode in the agents-window browser: click element, drag a box, freehand, ellipse, arrow annotations; text edits wait for Send | tag, id, classes, attributes, CSS selector path, **first 200 chars of text, size and position, six computed styles** (color, background, font-size, font-family, display, position), **React/Vue/Svelte component name + stack**, and a **cropped screenshot** of the element | [verified-docs docs.grok.com/build/…/design-mode.md]; rename [claim: press] |
| **Devin Desktop (formerly Windsurf) Previews** | In-IDE preview tab or external Chromium browser with listeners; remote/WSL via preview proxy | "Send element" inserts an `@` mention of the DOM element; console errors are captured as pending context | [verified-docs docs.devin.ai/desktop/previews.md] |
| **v0** | Design mode: select element, badge in prompt, related elements highlighted | targeted prompt context (payload undocumented) | [docs-excerpt / community.vercel.com] |
| **Lovable** | "Preview toolbar" (replaced Visual edits): Select-elements mode + natural-language change | targeted element context | [docs-excerpt docs.lovable.dev/features/preview-toolbar] |
| **Figma MCP** | Design-side, not runtime: `get_design_context` (reference code + screenshot + metadata), `get_screenshot` (node render), `create_design_system_rules` | design intent for implementation; no running-app feedback | [docs-excerpt developers.figma.com/docs/figma-mcp-server/tools-and-prompts]; guide repo has no licence in the API |
| **bb agent-annotations** | Electron desktop Browser tab; injected page script | URL, selector, text, attributes, size, key styles, React names via `__reactFiber$` | [verified-source get-bb/bb@5a584e0 `plugins/agent-annotations/page-script.ts`] |
| **TasteCode annotations** | Sidebar Browser tab; numbered pins; Zod-validated probe | ≤21 targets {selector ≤2048, tag, sanitised text ≤1000, box}, comment ≤2000, **crop computed from real capture pixels** | [verified-source tastecode@d6aec22 `apps/web/src/ui/workspace/browser-annotations.ts`] |
| **Playwright MCP** | Default is accessibility-tree **snapshot** with element refs ("better than screenshot"). `browser_take_screenshot` is available; coordinate clicks need `--caps=vision`; `--image-responses allow\|omit\|only` | structured a11y tree; optional images | [verified-source README @1c32920] |
| **Chrome DevTools MCP** | Puppeteer over CDP. `take_snapshot` (uids), `take_screenshot`, input by uid or `click_at` x/y, performance traces, network, console, memory, WebMCP; `--browser-url`, `--autoConnect` + `--user-data-dir` (reads `DevToolsActivePort`) | a11y snapshot with uids, PNGs, traces | [verified-source README + `docs/tool-reference.md` @dff6128] |

**Real vs claimed.**
- Real: element payload contents for bb and TasteCode (source); for Grok Build and Claude Code (official docs).
- Claimed or unverifiable here: quality of "auto-verify" judgments; v0 and Lovable payloads; "pixel-perfect" design-to-code from Figma MCP.
- Evidence of fragility: Cursor forum thread "Agent Window > Browser Panel > Select Element is non-functional" (forum.cursor.com/t/137613) [claim].

## 2. Element inspection: web (DOM/CDP) vs native Windows (UI Automation)

### Web content (including WebView2, which is NEXUS's own UI)
- **CDP is the universal channel.** WebView2 accepts `--remote-debugging-port` via `CoreWebView2EnvironmentOptions.AdditionalBrowserArguments`, the `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` env var, or the per-exe registry policy `HKCU\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments` [verified-docs learn.microsoft.com Edge devtools-mcp-server; Playwright `docs/webview2`].
- Playwright attaches with `connectOverCDP` [verified-docs playwright.dev/docs/webview2]. Chrome DevTools MCP attaches with `--autoConnect --user-data-dir=<…>\EBWebView` [verified-docs].
- **Tauri 2** exposes `additionalBrowserArgs` in window config ("Defines additional browser arguments on Windows"; windows with different args need different data directories) [verified-docs v2.tauri.app/reference/config].
- In-process alternative: no port. `ICoreWebView2::CallDevToolsProtocolMethod(Async)` and `CapturePreview(Async)` (webview-content-only PNG/JPEG) [verified-docs learn.microsoft.com API refs, excerpt]. Reaching them from Tauri needs the platform webview handle in Rust [inferred].
- **Security caveat.** A loopback remote-debugging port is unauthenticated. Any local process at the same IL can attach and read or drive the page, including the NEXUS token if it is held in JS [inferred].
  - Chrome 136+ ignores remote-debugging flags on the default profile [verified-source dev-browser README]. Microsoft's guidance also requires a non-default user-data-dir for Edge [verified-docs].
  - For NEXUS: use port `0` + read `DevToolsActivePort` from the NEXUS-owned data dir, only in validation launches (`native.py --cdp`), never in owner builds [inferred recommendation].
- **What you get**: full DOM, computed styles, box model (`DOM.getBoxModel`), accessibility tree (`Accessibility.getFullAXTree`), layout metrics, `Page.captureScreenshot` with clip and `captureBeyondViewport`, console and network, and performance traces. Component names are available only through framework internals (React fibers) [inferred; bb and Grok Build do this].

### Native Windows (UI Automation)
- A normal (non-elevated, medium-IL) UIA client **can read and drive other medium-IL processes** in the same session.
- It "**cannot access elevated ('medium+' IL) process UI**". With `uiAccess="true"` but a non-admin user it runs at "medium+" and still cannot access "high" IL apps.
- `uiAccess` requires an **Authenticode-signed binary installed in a secure location (e.g. Program Files)**. Nothing reaches system-IL UI [verified-docs learn.microsoft.com uiauto-securityoverview, doc commit `0c26f44`].
- NEXUS should therefore expect: its own windows, and windows of any app the owner launched normally, are inspectable. UAC prompts, elevated tools, and secure desktop are not. This is consistent with the NEXUS no-elevation policy [inferred].
- **Per-process scoping.** UIA has no per-process permission; any client sees the whole desktop tree. Scoping is done by the client: tree walk from the process's top-level windows, or a `ProcessId` property condition.
  - Axe.Windows exposes this as `Config.Builder.ForProcessId(pid)` [verified-source axe-windows README @8d461c3].
  - This is a filter, not a boundary. NEXUS's privacy guard must enforce it, for example by refusing reads outside the launched package's PID tree, which matches `native.py` ownership [inferred].
- **What you get**: ControlType, Name, AutomationId, ClassName, BoundingRectangle, IsOffscreen, patterns (Invoke, Value, Toggle, Text …), and focus events.
  - For WebView2/Chromium content, Chromium surfaces its accessibility tree through UIA. Fidelity is lower than CDP (no CSS, no selectors) [inferred].
  - Screen capture of a single window: `Windows.Graphics.Capture` or `PrintWindow(PW_RENDERFULLCONTENT)` for DirectComposition content [inferred; not verified in this pass].
- **Tooling**:
  - Accessibility Insights for Windows (MIT; live inspect + FastPass);
  - **Axe.Windows** (MIT; automated rule scan as a library; outputs `.a11ytest`);
  - FlaUI (MIT; .NET UIA2/UIA3 wrapper);
  - **WinAppDriver** (MIT; WebDriver over UIA). The repo has had no push since 2025-04-14 [verified-source GitHub API], so treat it as unmaintained [inferred].
  - Python options for a stdlib supervisor: `comtypes` (MIT) or raw COM via `ctypes` [inferred].

## 3. Visual regression approaches
- **Pixel diff with anti-alias detection.**
  - **pixelmatch** (ISC): YIQ perceptual colour distance per pixel; `threshold` default 0.1; anti-aliased pixel detection (`includeAA` false by default) [verified-source README].
  - **Playwright `toHaveScreenshot` uses pixelmatch** with Playwright default `threshold` 0.2 plus `maxDiffPixels` / `maxDiffPixelRatio` [verified-source `docs/src/test-snapshots-js.md`].
- **odiff** (MIT): Zig with SIMD (SSE2/AVX2/AVX512/NEON), anti-aliasing handling, **server mode** to avoid per-call process spawn, Node binding, and **Windows x64/arm64 binaries** [verified-source README, release v4.5.0].
- **Perceptual metrics.**
  - SSIM (ssim.js, MIT, archived).
  - CIEDE2000 tolerance (looks-same, MIT).
  - dssim is **AGPL-3.0**, so use the pattern only and never copy or bundle it.
- **Baseline management.**
  - Playwright names baselines `<test>-<browser>-<platform>.png` because "screenshots differ between browsers and platforms due to different rendering, fonts", and updates them with `--update-snapshots` [verified-source].
  - BackstopJS and reg-suit (MIT) add reference/test/approve workflows and HTML reports.
  - Lost Pixel was archived in 2026-04 [verified-source GitHub API].
  - Hosted services (Chromatic, Argos, Percy, Applitools "Visual AI") are [claim] and SaaS, so they are out of scope for local-first.
- **What actually stabilises screenshots** (TasteCode's documented protocol, [verified-source]):
  - an isolated renderer separate from the visible one;
  - origin-confined navigation;
  - scroll to trigger lazy content;
  - wait for fonts, image decode, and animation settle under a deadline, then two rAFs;
  - a height cap;
  - clearing cache and storage between captures.
  - Add to that fixed viewport, DPI scale, theme, locale, and fixture data [inferred].
- **Limits** (stated by TasteCode, and generally true): still images cannot verify motion playback, interaction correctness, or performance [verified-source `docs/DESIGN-AGENT.md`].

## Licence notes for reusable libraries
- **Reusable (code), with attribution**: pixelmatch (ISC); odiff (MIT, binary or Node); Playwright and Playwright MCP (Apache-2.0); Chrome DevTools MCP (Apache-2.0); looks-same, BackstopJS, reg-suit (MIT); Axe.Windows, Accessibility Insights, FlaUI, WinAppDriver (MIT); dev-browser (MIT); TasteCode annotation and DOM-audit code (Apache-2.0, keep NOTICE); bb agent-annotations page script (MIT).
- **Pattern only**: dssim (AGPL-3.0); stagewise (AGPL-3.0, below).
- **Not reusable**: Conductor, Grok Build, Claude Code desktop, Devin Desktop, v0, Lovable (proprietary).

## Relevance to NEXUS

| Item | Verdict | Reason |
|---|---|---|
| Element-annotation payload (selector, sanitised text, box, 6 computed styles, component stack, crop from real capture pixels) for NEXUS's own WebView2 UI | **Adapt code** (TasteCode Apache-2.0 / bb MIT) or **implement independently** over CDP | Gives the principal precise, low-token UI feedback during the Signal 2 visual reviews instead of free-text descriptions |
| CDP access to NEXUS WebView2 only in validation launches (port 0 + `DevToolsActivePort`, private user-data dir), or in-process `CallDevToolsProtocolMethod` | **Adopt pattern** | `native.py --cdp` already exists. Keep the port out of owner builds (unauthenticated local attach) |
| Pixel-diff regression of native screenshots with pixelmatch-style AA detection; baselines keyed by (screen, theme, resolution, DPI, WebView2 major) | **Adapt code** (pixelmatch ISC is ~300 lines and portable to Python; or call odiff.exe) | D31 keeps native screenshots authoritative. This adds an objective diff gate next to human review |
| Capture-settle protocol + DOM audit + review artifact with evidence type and confidence | **Adopt pattern** | Improves `docs/design/VISUAL_ACCEPTANCE.md` determinism and honesty |
| Axe.Windows scan scoped `ForProcessId(native.py PID)` as an automated accessibility gate | **Defer** (.NET dependency) | Valuable for A16 "Professional UI". It needs a .NET host; Python COM UIA is the stdlib-friendlier route |
| UIA for third-party native apps under development (non-web targets) | **Implement independently** (ctypes/comtypes), scoped to the owned PID tree | Works without elevation for medium-IL targets. Elevated targets are impossible by design; do not pursue `uiAccess` |
| WinAppDriver | **Reject** | Unmaintained since 2025-04 [inferred from push date]; requires Developer Mode [inferred, not re-verified] |
| Hosted visual-AI services | **Reject** | SaaS, billed, privacy (D14) |

## Open questions
- Exact payload of Claude Code desktop's "Select an element" and of v0 and Lovable selection (undocumented).
- Whether `CapturePreview` captures content outside the viewport. It is believed viewport-only; CDP `captureBeyondViewport` is the alternative [inferred].
- Practical UIA fidelity of Chromium/WebView2 content compared with CDP for NEXUS screens. Measure it on the Signal 2 build.

## Additional products
Up to three products with a materially relevant architectural advantage.

**1. dev-browser (SawyerHood/dev-browser, MIT, @`520ba5c`)**
- What it is: an agent-facing browser runtime. Agents send short Puppeteer scripts over stdin to a **persistent** Chrome. Named pages keep state across calls, and output is compact accessibility snapshots with stable refs. It can launch an isolated profile or attach to a running browser, and it handles the Chrome 136+ default-profile remote-debugging restriction with a dedicated profile [verified-source README].
- The advantage is the *script-not-tool-call* interface: one agent turn can navigate, act, and assert, instead of dozens of MCP round-trips.
- bb shows a hardened way to embed it [verified-source get-bb/bb `plugins/browser-automation/README.md`]:
  - pinned exact version;
  - `npm install --ignore-scripts` from a pinned registry;
  - `npm audit signatures` + SLSA provenance check against the tagged repo;
  - SHA-256-pinned platform binary;
  - atomic install.
- Limitation: **no Windows build** ("Windows and musl Linux are not yet supported"). For NEXUS that makes the supply-chain *pattern* reusable today, but not the runtime.

**2. stagewise (stagewise-io/stagewise, AGPL-3.0, @`b2f8b00`)**
- What it is: an "open source agentic IDE" built around the browser. The coding agent gets "full access to your tab's console and debugger" and can make temporary in-page test changes before connecting a codebase for permanent edits, plus component and style-system extraction from live sites [verified-source README; capability claims are the vendor's].
- The architectural advantage is treating the *running page* (console, debugger, live DOM edits) as the agent's primary workspace, with code edits as a second step. That suits fast UI iteration.
- AGPL-3.0 means **pattern only**; no code may enter NEXUS.

**3. Axe.Windows (microsoft/axe-windows, MIT, @`8d461c3`)**
- What it is: an embeddable library (NuGet) that runs Accessibility Insights' automated UIA rule set against a target scoped by `Config.Builder.ForProcessId(pid)`. It returns per-window error counts and optional `.a11ytest` files [verified-source README].
- It is the only surveyed component that turns the native Windows UIA tree into a **deterministic, non-visual acceptance gate**: missing names, focusability, and contrast on native controls. It complements screenshot review, which cannot see those.
- It runs without elevation against medium-IL targets [inferred from the UIA security model above]. It needs a .NET host process, which is acceptable as a validation-only tool outside the stdlib supervisor.
