# NEXUS competitive comparison

> **Draft — principal decisions pending.** Nothing here is a decision. Recommendations become binding only as
> `docs/DECISIONS.md` entries. Owner brief: `docs/product/NEXUS_Competitive_Research_Addendum.md` §3 (matrix,
> decision vocabulary) and §6 (strategy). NEXUS baseline: `main` @ `a55f65b` (2026-12-04), runtime and evidence as in
> `docs/CURRENT_STATE.md` and `docs/operations/EVIDENCE.md` (R5, R6).

Sources: `docs/research/competitive/{t3-code,orca-dev,orca-cli,atrium,moshi,boxes-dev,bb,tastecode,conductor,visual-feedback-survey}.md`,
`docs/research/mobile/{architecture-options,threat-model}.md`. Nothing was re-researched for this draft. Every
competitor fact comes from those files.

Labels: **V-src** = verified in source at the recorded revision · **V-docs** = official docs · **claim** = marketing or
third-party · **unknown** = the research file does not say, or says only [inferred]. In the NEXUS column, `Dnn` is a
decision, `Rn` is an EVIDENCE section, and a hex value is a commit.

Hard constraints applied to every recommendation:
- no admin or elevation (D11);
- no hosted dependency;
- no billed route without the owner (D14, D33);
- no copying of GPL, AGPL or EPL code (D31 precedent);
- Job Object ownership is never weakened (D34);
- workers never drive the orchestrator (D17); the supervisor is the single writer (D35);
- local-first.

---

## 1. Products

| Product | Identity | Source revision inspected | Licence | Windows | Open / closed | Research date |
|---|---|---|---|---|---|---|
| **T3 Code** | T3 Tools Inc. "control plane for coding agents"; Node server + Electron/web/Expo clients | `pingdotgg/t3code` `9bc7148f` (main 2026-12-04), release v0.1.13 | MIT (trademarks excluded); bundles Claude Agent SDK (Anthropic commercial terms) | Native (installer, winget, scoop, Task Scheduler service); no Job Objects | Open | 2026-12-04 |
| **Orca** (orca.dev) | Stably AI; Electron "agent development environment" + `orca` CLI + Expo mobile | `stablyai/orca` `24706791` (2026-12-04), release v1.4.290 | MIT; Claude Agent SDK dependency is commercial | Native x64/arm64; bundled ConPTY; per-PTY Job Objects | Open (hosted relay/push/connector are partly private) | 2026-12-04 |
| **Orca CLI** | `orca-cli/orca`, a Go orchestrator skeleton (unrelated to Orca) | Go proxy zip `5beeefcb` (2026-05-08); canonical repo is **404** | MIT (all dependencies permissive) | **Unsupported** (release config only builds Linux and macOS) | Open, but unreachable now | 2026-12-04 |
| **atrium** | Jonny Asmar; closed Tauri app + `atriumd` daemon + open adapter SDK | SDK `jonnyasmar/atrium-adapters` `0128fff4` (app 0.390.0) | SDK MIT; app proprietary (free beta) | Native per-user, no elevation; **requires Git for Windows** | App closed, SDK open | 2026-12-04 |
| **Moshi** | Terminal/supervision client (iOS, Android, desktop) + `moshi-hook` host daemon | Closed; homebrew tap `d0550b67` (binary only); related `rjyo/osewa` `07c856c` | Proprietary; osewa and Herdr Apache-2.0; mosh GPL-3.0 | Native desktop client; host = WSL, native host "experimental" | Closed | 2026-12-04 |
| **Boxes.dev** | Hosted cloud Linux VM ("devbox") per agent thread | None (npm `@boxes-dev/cli` 1.0.1143, UNLICENSED) | Proprietary SaaS (US$19–249/user-month) | No Windows client found; execution is cloud Linux only | Closed | 2026-12-04 |
| **bb** | Terragon Labs (inferred); "agent IDE that builds itself", server + host daemon + clients | `get-bb/bb` `5a584e0a` (release 0.51.0) | MIT | **Alpha**; requires Git Bash; `taskkill`; browser automation refused on Windows | Open | 2026-12-04 |
| **TasteCode** | Leonxlnx/Blueemi; Electron workspace "with Design Mode" | `Leonxlnx/tastecode` `d6aec22f` (dev), tag v0.5.1 | Apache-2.0 | Native x64 (unsigned); `taskkill` | Open | 2026-12-04 |
| **Conductor** | Melty Labs, now "Conductor from Meta"; macOS app wrapping agent CLIs | None (closed); changelog 0.103.0 (2026-12-03) | Proprietary | **Unsupported** (macOS only) | Closed | 2026-12-04 |

Note on Conductor (`conductor.md` "Meta acquisition"): the Cloud shutdown announced on 2026-11-04 was **reversed on
2026-11-13**. Releases continue. The brief's premise is half-correct.

---

## 2. Comparison matrix

Columns: **NX** = NEXUS today · **T3** · **Orca** · **OCLI** = Orca CLI · **atr** = atrium · **Mos** = Moshi · **Box** = Boxes.dev · **bb** · **Taste** = TasteCode · **Cond** = Conductor.

| Capability | NX (evidence) | T3 | Orca | OCLI | atr | Mos | Box | bb | Taste | Cond |
|---|---|---|---|---|---|---|---|---|---|---|
| Principal-led autonomous development | **Implemented**: Opus principal plans, reviews, merges (R3–R6) | `delegate_task` child threads; no integration authority (V-docs) | Coordinator agent drives workers through CLI (V-src) | Agent-driven via MCP (claim) | Directors/staff delegation (V-docs) | Absent; presentation layer only (V-docs) | unknown | Threads spawn threads; workflow `agent()` (V-src) | Absent; Design chain removed 2026-11-22 (V-src) | Agents create, message, archive workspaces (V-docs) |
| Parallel workers | **Implemented**: 3 parallel in R5/R6; global cap D40 | Parallel threads and delegated children (V-docs) | Up to ~4 workers, nested depth 4 (V-src) | claim | unknown | Many multiplexer sessions (V-docs) | One VM per thread, 3–25 awake (V-docs) | `parallel()`, `maxConcurrentAgents` (V-src) | unknown | Parallel agents in workspaces (V-docs) |
| Dependency scheduling | **Implemented**: only MERGED satisfies a dep (ARCHITECTURE; R6-CLI) | unknown | `tasks.deps` DAG; any success unblocks (V-src) | Edge table only, no scheduler (V-src) | unknown | Absent | unknown | Script order via `pipeline`/`phase` (V-src) | unknown | unknown |
| Worktree isolation | **Implemented**: outside repo, never deleted (D16, D40) | Per-thread worktrees (V-docs) | Worktree per worker, preparation pool (V-src) | Inside repo `.orca/runs`, archived by rename (V-src) | unknown | Absent; does not own processes (V-docs) | Whole VM per task (V-docs) | Under data dir + `.worktreeinclude` (V-src) | Worktrees and checkpoints, Git required (V-docs) | Worktree + branch + 10-port block (V-docs) |
| Agent review and correction | **Implemented**: NEEDS_FIX → same-session correction (R1, R5 Q3) | Inline diff comments → composer (V-docs) | Diff notes pasted into agent PTY (V-src) | Retry with feedback (claim) | unknown | Approvals only (V-docs) | Element review comments → agent (V-docs) | unknown | Bounded repair ≤2, historical, removed (V-src) | "Review" action; diff comments → agent (V-docs) |
| Integration and qualification gates | **Implemented**: principal merge; D8/D41 re-verify; promotion test gate (D16) | Hook-digest approval for agent pushes (V-docs) | Decision gates; no code-review gate (V-src) | Constraints table only (V-src) | unknown | Absent | Template agent verifies app runs (V-docs) | unknown | Hard phase gates, historical, removed (V-src) | Checks tab: git, CI, PR merge (V-docs) |
| Provider independence | **Partial**: Claude principal + Kilo workers only (D20, D25) | 10 drivers + any ACP agent (V-src) | 45 harness ids (V-src) | Adapter port, no adapters (V-src) | 14 adapters (V-src) | ~11 agents via hooks (V-docs) | Claude Code / Codex subscriptions (claim) | Claude, Codex, Pi, OpenCode/ACP… (V-src) | Codex, Claude Code, Grok (V-docs) | Claude, Codex, Cursor, OpenCode, more (V-docs) |
| Harness adapters | **Partial**: two hard-coded normalizers (`normalize_*.py`, D39) | `ProviderAdapterV2` capability contract (V-src) | Catalog: detect/launch/ready + 20 hook parsers (V-src) | Port only (V-src) | `adapter.json` manifest + script methods (V-src) | Closed hook installers (V-docs) | unknown | Bridge protocol v2 + conformance kit (V-src) | Thread→Turn→Item adapters (V-src) | Bundles CLIs/SDKs (V-docs) |
| ACP | **Absent**; Kilo `kilo acp` probe open (t3-code.md) | Full v1/v2 client + registry (V-src) | ACP layer, generated schema (V-src) | unknown | `chatTransport: acp` (V-docs) | unknown | unknown | ACP bridge (V-src) | unknown | unknown |
| Local models | **Absent**; auth route allows only DeepSeek (D25, D33) | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| Hybrid cloud and local teams | **Partial**: Claude + DeepSeek team, local execution (R5) | Delegate across provider, worktree, machine (V-docs) | Per-worker `--agent`; SSH/VM workspaces (V-src) | unknown | Remote SSH locations (V-docs) | Remote hosts over SSH (V-docs) | Cloud only (V-docs) | Remote host daemons (V-src) | unknown | Local + cloud workspaces (V-docs) |
| IDE independence | **Partial**: own app; IDE-closed run not qualified (CURRENT_STATE) | Standalone app (V-docs) | Standalone app (V-src) | CLI (V-src) | Standalone app (V-docs) | Standalone clients (V-docs) | Web/desktop/IDE-over-SSH (V-docs) | Standalone app (V-src) | Standalone app (V-docs) | Standalone app (V-docs) |
| Persistent workspaces | **Partial**: durable project state; UI layout not persisted (MISSION_04) | Durable app-level threads (V-docs) | Layout model + profile state (V-src) | unknown | Rooms, mosaic, git-snapshot Vault (V-docs) | Multiplexer sessions persist (V-docs) | Devboxes sleep with memory (V-docs) | Threads, cold storage (V-src) | unknown | Workspaces, restore from History (V-docs) |
| Integrated terminals | **Absent**: workers headless (ARCHITECTURE Runner) | node-pty, server scrollback (V-src) | xterm WebGL, daemon PTYs, ConPTY (V-src) | Absent (V-src) | xterm, ConPTY, survive crash (V-docs) | Core product: tmux/Zellij/Herdr (V-docs) | Watchable terminal tabs (V-docs) | node-pty, pwsh (V-src) | Server-owned PTYs (V-src) | Per-workspace terminal (V-docs) |
| File editing and navigation | **Absent** | File viewer/editor, workspace-confined writes (V-docs) | Monaco editor (V-src) | Absent | Monaco + LSP, web languages (V-docs) | unknown | unknown | Files route (V-src) | unknown | unknown |
| Git diff review | **Partial**: diff/spec API (D41); desktop inspector open | Turn/branch diffs, inline comments (V-docs) | Monaco diff, line-anchored notes (V-src) | Absent | Git pane (V-docs) | Diff viewer (V-docs) | unknown | Git/GitHub plugin; detail unknown (V-src) | unknown | Diff viewer with comments (V-docs) |
| Application previews | **Partial**: `native.py` isolated launch + CDP; no owner preview (D2, D6) | Built-in browser, loopback tunnel (V-docs) | Webview per worktree, CDP CLI (V-src) | Absent | CEF browser pane, scriptable (V-docs) | Browser preview via gateway (V-docs) | Ports, public URLs, shared browser (V-docs) | Browser tab; automation refused on Windows (V-src) | Browser tab on own dev server (V-docs) | Run actions, HTML preview, Spotlight (V-docs) |
| Visual feedback | **Partial**: principal reviews native screenshots (R5); no annotation | unknown | Grab/Annotate payload → agent (V-src) | Absent | unknown | Image paste into prompts (V-docs) | Element comments: selector, text, position (V-docs) | Agent-annotations: selector, styles, React (V-src) | Pins + crop from real pixels (V-src) | None found (V-docs) |
| Session recovery | **Implemented**: exact session resume; interrupted commands fail (D35, R5 handover) | Recovery service; `canResumeAfterRestart` (V-src) | Restored mail, mutation receipts (V-src) | claim | Adopt live sessions, else resume (V-docs) | Roaming + multiplexer reattach (V-docs) | Sleep/wake, snapshot recovery (V-docs) | Workflow replay by SHA-256 (V-src) | Sequence gap resync (V-src) | Restore with chat history (V-docs) |
| Remote supervision | **Absent**: loopback only; design R0 (mobile/architecture-options.md) | Scoped sessions, DPoP, T3 Connect relay (V-docs) | LAN/relay, E2EE, hosted push (V-src) | Absent | iPhone TestFlight, SSH locations (V-docs) | Core: mobile, push, Watch approvals (V-docs) | Web, iOS, Android clients (V-docs) | "bb connect" mobile (V-src) | Phone thin client (V-src) | iOS remote control (V-docs) |
| Resource consumption | **Partial**: global worker cap, timeout/stall (D34, D40); WebView2 | Linux cgroup limits; Electron ~237 MB (claim) | Job active-process limit (V-src) | unknown | unknown | 15–18 MB download (V-docs) | Box-hours, 4 vCPU/8 GiB (V-docs) | Workflow concurrency limits (V-src) | unknown | unknown |
| Extensibility | **Absent**: argv config only; no SDK or plugins | Zero-code ACP; driver packages (V-src) | Plugin tiers + skills (V-src) | Port only (V-src) | Open adapter SDK (V-src) | unknown | Automation API, idempotent (V-docs) | ~60 plugins, trusted code (V-src) | Creatify skill notes (V-src) | Agents edit repo scripts (V-docs) |
| Security | **Implemented**: privacy guard, token API, scopes, role guards (D17, D23, D25) | Per-RPC scope check, DPoP (V-src) | Token file; E2EE; plaintext push; telemetry on (V-src) | n/a | Hook ownership marker; Windows ACLs (V-docs) | E2EE; metadata visible to servers (V-docs) | VM isolation; bearer API (V-docs) | Unauthenticated loopback; trusted plugins (V-src) | Preview allowlist; validated protocol (V-src) | "Worktree is not a security boundary" (V-docs) |
| Windows compatibility | **Implemented**: Windows-first, Job Objects, no elevation (D11, D34) | Native; taskkill, no Job Objects (V-src) | Native; per-PTY Job Objects (V-src) | Unsupported (V-src) | Native; needs Git Bash (V-docs) | Client native; host WSL (V-docs) | No client found (V-docs) | Alpha; taskkill (V-src) | Native x64; taskkill (V-src) | Unsupported (V-docs) |
| Visual quality | **Partial**: Signal 2 native screenshots; owner acceptance pending (D42) | unknown | unknown | n/a | unknown | GPU-rendered, no browser engine (V-docs) | unknown | unknown | unknown | unknown |
| Daily usability | **Partial**: palette, drawer, wizard; R6 gaps open (EVIDENCE R6) | One-button commit/push/PR (V-docs) | Scheduled automations, triggers (V-src) | Absent | Tasks, notes, voice (V-docs) | Watch approvals, dictation (V-docs) | Slack/Linear/cron triggers (V-docs) | CLI parity for every feature (V-src) | unknown | Diff→Checks→PR→archive flow (V-docs) |

---

## 3. Per-capability assessment (DRAFT recommendations)

| Capability | Relevance | Recommendation | Reasoning (research reference) |
|---|---|---|---|
| Principal-led autonomous development | high | **Preserve** | This is NEXUS's distinctive core (R3–R6). Orca's coordinator approves worker permission prompts and nests workers (`orca-dev.md` "Relevance": Reject), and Orca CLI's agent-driven MCP control is the same model (`orca-cli.md` "Relevance": Reject). Both contradict D17 and single integration authority. |
| Parallel workers | high | **Preserve** | R5/R6 show 3 parallel workers under a global cap (D40). Orca's `MAX_CONCURRENT_DEFAULT=4` (`orca-dev.md` "Coordinator agents") is no better. |
| Dependency scheduling | high | **Improve** | Keep "only MERGED satisfies" (stricter than Orca's "any success", `orca-dev.md` "Review gates"). Add a table-driven `(from, event) → to` transition function enforced at the store write. Orca CLI omits that enforcement (`orca-cli.md` "Run state machine", "Relevance"); bb has a "single persisted state machine as sole writer" (`bb.md` "Architecture"). |
| Worktree isolation | high | **Improve** | Add `.worktreeinclude` (copy-not-symlink, never overwrite tracked files, report skips) through the privacy guard (`bb.md` "Architecture"; `conductor.md` "Worktree handling"). Add per-task port blocks (`conductor.md` "Relevance"; `boxes-dev.md` "Relevance"). Reject in-repo worktrees and rename-archive (`orca-cli.md` "Relevance"). |
| Agent review and correction | high | **Improve** | NEXUS corrects in the same session (R5 Q3). Add the owner's line-anchored diff notes, delivered as one NEEDS_FIX continue prompt through the inbox and never by PTY paste (`orca-dev.md` "Inline code review", "Relevance"; `conductor.md` "Review/merge flow"). |
| Integration and qualification gates | high | **Improve** | Make D41 test receipts actually produced (R6 defect 5). Then add optional supervisor-run declared constraints, recorded as supervisor-measured evidence under Job Object ownership (`orca-cli.md` "Relevance": pod constraints, Defer→consider). Add a review artifact with evidence type and confidence (`tastecode.md` "Automated visual review"). |
| Provider independence | high | **Improve** | Make providers data, not code. A declarative provider manifest (binary discovery, launch/resume argv, capability flags) maps onto PROVIDER_CAPABILITIES (`atrium.md` "Open adapter SDK", "Relevance"). Follow "orchestration reads capabilities, never provider names" (`t3-code.md` "Provider adapters"). |
| Harness adapters | high | **Adopt pattern** | bb's "bridge knows dialect, runtime knows timeline" with a per-bridge conformance kit (`bb.md` "Architecture", "Relevance"). Add T3's replay fixtures recorded from real providers (`t3-code.md` "Relevance"). Keep the stdlib Python implementation; reject bash/jq adapter scripts (`atrium.md` "Relevance"). |
| ACP | high | **Implement independently** (after an authorized probe) | `kilo acp` exists natively, with a Windows binary, and spec `session/cancel` → `stopReason: cancelled` (`t3-code.md` "ACP architecture"). This would give Kilo in-band cancel and resume (D27). It needs an owner-authorized bounded probe on Kilo 7.8.40 first. Use a pinned local ACP command only; registry auto-download → Defer (`t3-code.md` "Relevance"). ACP schema is Apache-2.0 and may be vendored with NOTICE. |
| Local models | med | **Defer** | No researched product documents local-model support (all cells unknown). The current auth route allows only DeepSeek (D25, D33). Once a provider manifest exists, a local model is one more route and needs its own owner decision. |
| Hybrid cloud and local teams | high | **Improve** | Keep the Claude principal + Kilo/DeepSeek workers team. Add per-role and per-task execution profiles (model, effort) applied through real harness flags and attributed from provider events (owner mandate Part A; D29). T3's `applyModelSelection` and atrium's `setModel`/`thinking` capability flags are the patterns (`t3-code.md` "Model and harness switching"; `atrium.md` "chatTransport"). Defer portable cross-provider handoff (`t3-code.md` "Relevance"). |
| IDE independence | high | **Improve** | Run the open IDE-closed qualification (CURRENT_STATE "Open"). Make "app closed ⇒ runs continue" a tested invariant (`moshi.md` "Relevance": execution/presentation split). |
| Persistent workspaces | med | **Adopt pattern** | Persist desktop layout and drafts with dirty-bit heartbeat + atomic rename (`atrium.md` "Workspace journaling", "Relevance"). Add periodic `VACUUM INTO` state backups and a pre-restore snapshot (`atrium.md` "Relevance": implement independently). Reject atrium's full Vault UI for now. |
| Integrated terminals | low | **Defer** | NEXUS workers are headless by design (`--format json`). A daemon-owned PTY is only needed for interactive terminals (`atrium.md`, `moshi.md`, `orca-dev.md` "Relevance": Defer/Reject). If built later: ConPTY in a NEXUS-owned process inside a Job Object (`moshi.md` "Transfer to Windows"). |
| File editing and navigation | med | **Defer** (read-only navigation: Implement independently) | The owner edits in an IDE. A read-only file and spec viewer over the D41 contracts covers inspection. Monaco + LSP (`atrium.md` "Integrated editor") is a large surface with little gain for a principal-led product. |
| Git diff review | high | **Implement independently** | The API exists (D41); the desktop inspector does not (MISSION_04 "06 API/UI"). Build it with `parse-diff` + shiki (D31). Use Orca's `DiffComment` model (`filePath`, `startLine`, `scope`, `diffIdentity`, `sentAt`) as the pattern, stored in SQLite and not in UI state (`orca-dev.md` "Inline code review"). |
| Application previews | high | **Implement independently** | Add a desktop "Open preview" that runs `native.py launch` for the task worktree build with its allocated ports. Loopback only, no public URLs (`boxes-dev.md` "Relevance"). Add a preview-command allowlist: no `npx`, no shell metacharacters, script must be declared (`tastecode.md` "Frontend implementation workflows"). Defer Spotlight; it touches the main checkout (`conductor.md` "Relevance"). |
| Visual feedback | **high (owner's top need)** | **Implement independently**; **Adapt licensed code** for web content | No competitor covers native Windows desktop apps (`visual-feedback-survey.md` §2). For WebView2/web: adapt TasteCode's annotation probe, `annotationText` sanitiser and `annotationCrop` (Apache-2.0, `tastecode.md` "Licence & reuse"). Add Orca's payload shape and "images as file paths, no bytes in stored notes" (`orca-dev.md` "Visual design tools"). For native apps: UIA via ctypes/comtypes scoped to the owned PID tree, without elevation (`visual-feedback-survey.md` §2 "Native Windows"). Never claim inspection where only a screenshot exists (brief §4). |
| Session recovery | high | **Preserve**, small **Adopt pattern** | Exact resume, interrupted-command handling and handover with workers continuing are qualified (D35, R5). Add: dispatch fencing (attempt id in done files; `start_unknown`/`stop_unknown`) (`orca-dev.md` "Relevance"). Add the explicit rule "adopt, don't relaunch; a failed resume errors, never silently starts fresh" (`atrium.md` "Recovery"). Add snapshot-not-replay on SSE reconnect (`moshi.md` "Relevance"). |
| Remote supervision | high | **Implement independently** (phased R1→R5) | Follow `mobile/architecture-options.md` §7: PWA + loopback remote gateway + owner/IT-approved Tailscale Serve + Web Push with content-free payloads. Adopt T3's scoped sessions, short-lived socket tickets and per-RPC scope check, and Orca's QR pairing and hashed device tokens. Reject both vendors' hosted relays and Orca's plaintext push (`orca-dev.md` "Relevance"). R3+ needs owner approval (architecture-options §8). |
| Resource consumption | med | **Improve** | Add per-project budgets (MISSION_04 "02 scheduler"). Services a task starts (dev servers, DBs) must live inside the task's job (`boxes-dev.md` "Relevance": per-task process group). Keep WebView2/Tauri and reject a thin native client (`moshi.md` "Relevance"). |
| Extensibility | med | **Adopt pattern** (manifest), **Defer** (plugins) | Add a declarative, versioned provider manifest with exact capability declarations (brief §5; `atrium.md` "Open adapter SDK"). Defer plugins. If they come, use graded execution tiers with user-approved capabilities (`orca-dev.md` "Plugins and skills"). Never use bb's trusted-code plugins (`bb.md` "Relevance"). No unrestricted plugin execution (brief §5). |
| Security | high | **Preserve** | NEXUS is stronger than bb (unauthenticated loopback, `bb.md` "Security model") and Orca (plain `===` token compare, telemetry on, `orca-dev.md` "Agent-accessible CLI"). Add a payload hash to command idempotency (`orca-dev.md` "Relevance": `mutation_receipts`). Add a lint/test banning `taskkill`/`TerminateProcess` outside `ownedjob.py` (`orca-dev.md` "Windows support"). |
| Windows compatibility | high | **Preserve** | NEXUS and Orca are the only researched products with Job Object ownership (`orca-dev.md` "Windows support"). T3, bb and TasteCode use `taskkill` (`t3-code.md` "Windows support"; `bb.md`; `tastecode.md`). Reject Git Bash as an adapter runtime (`atrium.md` "Relevance"). |
| Visual quality | high | **Improve** | Add objective gates next to owner review. Port pixelmatch-style diffing (ISC) with baselines keyed by screen/theme/DPI/WebView2. Use the TasteCode capture-settle protocol. Adapt TasteCode's DOM-audit IIFE (Apache-2.0) over CDP (`visual-feedback-survey.md` §3, "Relevance"; `tastecode.md` "Automated visual review"). Defer Axe.Windows (.NET host). |
| Daily usability | high | **Improve** | Close the R6 items (EVIDENCE R6 "Open"): autonomy settings in the wizard, runtime-drift indicator for API/supervisor, principal run records. Add per-task cancel and priority UI and window persistence (MISSION_04). Add Boxes' explicit `delivery: next|steer` on owner messages (`boxes-dev.md` "Automated task initiation"). |

---

## 4. Source-level findings worth adopting

| # | Finding | Exact source | Licence | Use | NEXUS target |
|---|---|---|---|---|---|
| S1 | Annotation probe: selector ≤2048, sanitised text ≤1000 (control/bidi stripped), box, ≤21 targets, comment ≤2000; crop computed from actual capture pixels | `Leonxlnx/tastecode@d6aec22` `apps/web/src/ui/workspace/browser-annotations.ts` | Apache-2.0 | **Adapt code** (keep NOTICE, state changes) | Desktop visual-feedback tool for WebView2 content |
| S2 | Bounded DOM audit IIFE (light DOM + open shadow roots, ≤20,000 elements, `coverage: partial`) | `tastecode@d6aec22` `apps/desktop/src/preview-dom-audit.ts` | Apache-2.0 | **Adapt code** | Run over CDP `Runtime.evaluate` in `native.py --cdp` validation launches |
| S3 | Capture-settle protocol (isolated renderer, origin-confined, lazy scroll, fonts/decode, two rAFs, 30 s deadline, 12,000 px cap) | `tastecode@d6aec22` `apps/desktop/src/preview-capture.ts`, `preview-settle.ts`; `docs/DESIGN-AGENT.md` | Apache-2.0 | Pattern | `docs/design/VISUAL_ACCEPTANCE.md` capture procedure |
| S4 | Element payload + redaction (`clampGrabPayload`), Markdown formatter, stored notes drop screenshot bytes, images passed as file paths | `stablyai/orca@2470679` `src/shared/browser/element-grab/browser-grab-types.ts`, `src/shared/browser/annotations/browser-annotation-output.ts`, `store/slices/browser/annotations/browser-page-annotation.ts` | MIT | Pattern (TS formatter adaptable) | Visual-feedback command payload; redaction through the privacy guard |
| S5 | `DiffComment` model + `formatDiffComments` batching | `orca@2470679` `src/shared/file-review/diff-comment-types.ts`, `diff-comments-format.ts` | MIT | Pattern | Owner diff notes → NEEDS_FIX continue prompt via the inbox |
| S6 | `mutation_receipts` (caller fingerprint + request id + **payload hash**) | `orca@2470679` `db/schema/create-core-tables-sql.ts` | MIT | Pattern | Harden D35 inbox idempotency |
| S7 | Dispatch fencing; `start_unknown`/`stop_unknown`; circuit breaker at 3 | `orca@2470679` `db/dispatch-context/dispatch-completion.ts`, `worker_dispatches` | MIT | Pattern | Attempt id in done files; refuse stale completions |
| S8 | Lint ban on bare `taskkill` | `orca@2470679` `config/ast-grep/rules/no-bare-taskkill.yml` | MIT | Pattern | pytest that greps for termination calls outside `ownedjob.py` |
| S9 | Pure transition table `state.Apply` + exhaustive table test (not enforced at write: the gap to avoid) | `orca-cli/orca@5beeefcb` `internal/state/transition.go` | MIT (canonical repo 404; proxy zip provenance) | Pattern | Task transition table enforced in `Store.commit_registry` |
| S10 | Provider manifest schema (binaryDiscovery, `build_launch_command`, `build_resume_command`, capability booleans) | `jonnyasmar/atrium-adapters@0128fff` `schemas/adapter.schema.json`, `adapters/claude-code/adapter.json` | MIT | Pattern / adapt schema | Python/JSON provider manifest; capabilities = PROVIDER_CAPABILITIES |
| S11 | Canonical session events + `checkpoint{complete, malformed, unrecorded}`; `_atrium` write envelope (writeKind, filePaths) | `atrium-adapters@0128fff` `schemas/canonical-event.schema.json`, `HOOK_ENVELOPE.md` | MIT | Pattern | `dcc store check` integrity signal; provider-neutral write-scope evidence (D25) |
| S12 | Hook install with ownership marker + settings lock | `atrium-adapters@0128fff` `adapters/claude-code/hooks.sh` | MIT | Pattern (no bash) | Installing the privacy-guard hook without clobbering user hooks |
| S13 | Provider bridge protocol v2 (semantic deltas, runtime mints ids, never-drop `-32602`) + conformance kit | `get-bb/bb@5a584e0` `docs/provider-bridge-protocol.md` | MIT | Pattern | Normalizer conformance suite per provider (D26) |
| S14 | `.worktreeinclude` semantics; setup/teardown only for owned paths | `bb@5a584e0` `docs/worktrees.md` | MIT | Pattern | Worktree creation in `orch.py` dispatch |
| S15 | Restricted JSON-Schema subset (no regex/refs/combinators; 64 KiB / 4,096 nodes) | `bb@5a584e0` `plugins/workflows/README.md` | MIT | Pattern | Stdlib validation of done files and principal structured output |
| S16 | Durable replay of successful calls by SHA-256 until the first divergence | `bb@5a584e0` `plugins/workflows/` | MIT | Pattern | Resumable principal plans keyed (task spec hash, base commit) |
| S17 | ACP cancel: `session/cancel` → bounded wait → retire runtime | `pingdotgg/t3code@9bc7148` `packages/provider-acp/src/server/AcpSessionRuntime.ts:2660-2685` | MIT | Pattern | Kilo ACP worker; Job Object kill stays the fallback (D34) |
| S18 | Transactional outbox (events + projections + receipts + effects in one transaction; ack = intent committed) | `t3code@9bc7148` `apps/server/src/orchestration-v2/EventSink.ts`, `EffectWorker.ts` | MIT | Pattern | Already close to D35; formalise effects |
| S19 | Scoped remote sessions, per-RPC scope check, DPoP, short-lived WS tickets | `t3code@9bc7148` `apps/server/src/auth/RpcAuthorization.ts`; `docs/internals/04_environment-auth.md` | MIT | Pattern | Remote gateway (mobile R1) |
| S20 | Pairing offer with exact-host match, SHA-256-hashed device tokens, constant-time compare, purpose-bound device proofs | `orca@2470679` `src/shared/remote-runtime/pairing/pairing.ts`, `rpc/server/pairing/device-token-hash.ts`, `device-key-proof.ts` | MIT | Pattern | Remote gateway pairing (threat model S2) |
| S21 | Checkpoints as commit objects under app-owned refs; "restore snapshots first" | `tastecode@d6aec22` `apps/server/src/checkpoint.ts` | Apache-2.0 | Pattern | Undo of worker turns in worktrees without touching branches |
| S22 | pixelmatch AA-aware pixel diff (~300 lines) | `mapbox/pixelmatch@40558aa` | ISC | **Adapt code** (port to Python) or call odiff.exe (MIT, Windows binaries) | Visual regression gate |
| S23 | Axe.Windows `ForProcessId(pid)` rule scan | `microsoft/axe-windows@8d461c3` | MIT | Defer (.NET host) | Native accessibility gate |

### Reuse and provenance

NEXUS's own licence is **unresolved** (`docs/product/PROVENANCE.md`, NOTICE.md). Adapted permissive code must keep its
notices in a third-party notices file. Nothing may be distributed until the owner decides (D33).

| Component | Licence | Allowed use in NEXUS | Conditions / exclusions |
|---|---|---|---|
| T3 Code | MIT | Code or pattern | Copyright + licence text; no T3 names/logos (`TRADEMARK.md`); exclude `@anthropic-ai/claude-agent-sdk` (commercial terms) and T3 Connect/relay |
| ACP spec + schema | Apache-2.0 | Vendor schema JSON | Keep NOTICE; pin the schema version (T3 lags upstream: v1.21 vs v1.35) |
| Orca (`stablyai/orca`) | MIT | Code or pattern | Exclude Claude Agent SDK, hosted relay/push/connector, PostHog telemetry |
| Orca CLI | MIT | Pattern | Canonical repo unreachable; cite proxy zip `5beeefcb` as provenance |
| atrium adapter SDK | MIT | Schemas / pattern | App is proprietary: pattern from docs only |
| Moshi, moshi-hook | Proprietary | Pattern only | — |
| osewa, Herdr | Apache-2.0 | Pattern (Rust) | NOTICE if code is ever adapted |
| mosh | GPL-3.0 | **None** | Hard constraint |
| moshi-skill, moshi-sandbox | No licence | **None** | — |
| Boxes.dev | Proprietary (UNLICENSED) | Pattern only | Hosted; never a dependency |
| bb | MIT | Code or pattern | `dev-browser` MIT but no Windows build |
| TasteCode | Apache-2.0 | **Adapt code** (S1, S2) | Keep `NOTICE`, state changes; audit `THIRD_PARTY_NOTICES.md` first (not done) |
| Conductor | Proprietary | Pattern only | Hosted API/MCP is a billed route (D14) |
| pixelmatch / odiff | ISC / MIT | Code or binary | Attribution |
| Playwright, Playwright MCP, Chrome DevTools MCP | Apache-2.0 | Code or tool | D31: Playwright only with installed Edge, no browser download |
| Axe.Windows, FlaUI, Accessibility Insights | MIT | Library | .NET host, validation-only |
| WinAppDriver | MIT | Reject | Unmaintained since 2025-04 |
| dssim, stagewise | AGPL-3.0 | **None** (pattern only) | Hard constraint |
| elkjs | EPL-2.0/GPL-3.0 | **None** | Already rejected in D31 |

---

## 5. Gap analysis (ranked by owner value)

Owner profile from the brief: builds complex Windows desktop apps, gives visual feedback through screenshots, and
wants daily usability, mobile control, model/effort control and universal harnesses.

| Rank | Gap | NEXUS today | Best-in-class reference | Proposed direction (draft) |
|---|---|---|---|---|
| 1 | **Visual feedback for native Windows apps**: attach or capture an owned window, annotate it, send it as a structured command, link it to the task, compare before and after | Principal reads native screenshots (R5); no attachments in the composer (MISSION_04 "03 principal") | Web only: Orca Grab/Annotate (V-src), TasteCode crop (V-src). **No one does native Windows** (survey §2) | Image attachments in owner commands (quarantined, threat model T3). Window capture scoped to the `native.py` PID tree. Annotation layer. UIA element facts when available, labelled "screenshot only" when not. Before/after pairs in an evidence registry |
| 2 | **Diff review with line notes → correction** | API only (D41) | Orca diff notes (V-src); Conductor comments → agent (V-docs) | Inspector view + `DiffComment`-style notes in SQLite, delivered as one NEEDS_FIX continue prompt (S5) |
| 3 | **Execution profiles (model + reasoning effort per role/task)** | Model from config only; no effort; observed model attributed (D29) | T3 `applyModelSelection` (V-src); atrium capability flags (V-src); Boxes `execution.reasoning` (V-docs) | Profiles applied through real flags (`claude --effort`, Kilo variants), refused when unsupported, attributed from provider events (mandate Part A) |
| 4 | **Mobile / remote supervision** | Absent; design complete (mobile R0) | T3 scoped auth (V-docs); Orca pairing + E2EE (V-src); Moshi attention vocabulary (V-docs) | R1 gateway + R2 PWA need no approval. R3–R5 need owner/IT approval (architecture-options §7–8) |
| 5 | **Universal harnesses (manifest + ACP)** | Two hard-coded providers | T3 zero-code ACP (V-src); atrium manifest (V-src); bb conformance kit (V-src) | Provider manifest (S10) + conformance suite (S13). Authorized `kilo acp` probe; on success, an ACP worker path with in-band cancel (S17) |
| 6 | **Owner app preview and per-task ports** | `native.py` launch for validation only (D2, D6); manual `cdp_port` | Conductor 10-port block, Run actions (V-docs); Boxes ports (V-docs) | Supervisor-allocated port block per task exported to the worker. Desktop "Open preview" for the task build. Teardown inside the job |
| 7 | **Daily-use completeness** | R6 open items; per-task cancel/priority UI, window persistence missing | Conductor end-to-end workflow (V-docs); bb CLI parity (V-src) | Autonomy in the wizard, runtime-drift banner, per-task controls, layout persistence (atrium pattern) |
| 8 | **IDE-closed operation qualified** | Not demonstrated (CURRENT_STATE) | Moshi/atrium: clients detach, agents run on (V-docs) | Run the owner procedure. Add a test for "desktop closed ⇒ supervisor and runs continue" |
| 9 | **Automated visual gates** (pixel diff, DOM audit, a11y) | Human native review (D31, D32) | TasteCode settle + audit (V-src); Playwright/pixelmatch (V-src) | S2, S3, S22. Baselines keyed by screen/theme/DPI. Axe.Windows later |
| 10 | **Worker-turn checkpoints / undo** | Worktrees preserved; no turn-level undo | TasteCode app-owned refs (V-src); T3 hidden-ref checkpoints (V-docs); Conductor revert (V-docs) | Commit objects under `refs/nexus/checkpoints/*`, snapshot before restore (S21) |
| 11 | **Attention notifications** | Toasts and drawer in-app only | Moshi minimal vocabulary (V-docs); Orca notification inbox (V-docs) | An attention projection (`approval_required`, `task_complete`, `blocker`) feeding desktop notifications now and Web Push later |
| 12 | **Worktree setup/teardown + `.worktreeinclude`** | `worktree_links` junctions only | bb, Conductor (V-src / V-docs) | Copy-only includes through the privacy guard. Setup/teardown with timeouts inside the job; teardown always runs; never deletes worktrees |

Deliberately not gaps:
- interactive terminals and a full editor (Defer);
- hosted VMs, relays and public preview URLs (Reject: local-first, D14);
- an agent-driven coordinator or recursive orchestration (Reject: D17);
- `taskkill`-based process control (Reject: weaker than D34).
