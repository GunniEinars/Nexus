# Orca (orca.dev, `stablyai/orca`) — competitive research record

> Not to be confused with **Orca CLI (`github.com/orca-cli/orca`)**, an unrelated Go orchestrator skeleton — see
> `orca-cli.md`.

Research date: **2026-12-04**. Labels: **[verified-source]** (seen in code at the revision below; paths relative to the
repo root), **[verified-docs]** (orca.dev/docs or in-repo READMEs/guides), **[claim]** (marketing), **[inferred]**.
Nothing was installed, built or run; the repository was shallow-cloned read-only.

## Identity & sources

| Item | Value |
|---|---|
| Website | `https://orca.dev/` (HTTP 200). Its download links point to `github.com/stablyai/orca/releases/...`; the repository's `homepage` is `https://orca.dev` and its README links orca.dev — **ownership verified both ways**. (`orca.build`, named by a page summariser, refused connections; not used.) |
| Docs | `https://orca.dev/docs` (model, agents, review, editing, browser & design mode, bots, terminal, remote & SSH, CLI & skills, mobile, notifications, telemetry) |
| Repository | `https://github.com/stablyai/orca` — default branch `main`, created 2026-03-17, TypeScript, ~156k stars (GitHub API) |
| Revision inspected | commit **`247067916384979d512c5663e68bcb04ec334ed2`** (2026-12-04T23:29:24Z); latest release **`v1.4.290`** (2026-12-04); `package.json` `version` `1.4.214` |
| Company | Stably AI (YC); `LICENSE` copyright "Lovecast Inc." |
| Licence | **MIT** (root `LICENSE`; `cloud/README.md`: relay source "covered by the repository's root MIT license"). Notable deps: Electron 45.4.1, `node-pty` (patched), `@xterm/*` 6.1 beta, `monaco-editor`, `ssh2`, `ws`, `tweetnacl`, `zod`, `@modelcontextprotocol/sdk` 1.32.1 (all MIT/permissive); `playwright-core` (Apache-2.0; no import found in `src/main`/`src/cli`); **`@anthropic-ai/claude-agent-sdk`** (Anthropic commercial terms, not MIT). SQLite is Node's built-in `node:sqlite` — no third-party SQLite library. |
| Stack | Electron + React + TypeScript (`src/main`, `src/renderer`, `src/preload`, `src/cli`, `src/shared`), Rust/C++ natives (`native/*`), Expo/React Native mobile app (`mobile/`), separate cloud workspace (`cloud/`: relay, push gateway, contracts) |
| Platforms | macOS (arm64/x64), **Windows x64 and arm64** (`orca-windows-setup.exe`, `orca-windows-setup-arm64.exe`), Linux AppImage; iOS/Android companion |

## Summary

1. Orca is an Electron "agent development environment" that hosts **existing agent CLIs** (45 catalog ids, e.g.
   claude, codex, opencode, cursor, copilot, kilo, aider, goose, grok, antigravity) in PTYs or a chat view, each in its
   own git worktree, with Monaco diff review, an embedded browser, and an `orca` CLI the agents use to drive the app.
2. Orchestration is **agent-driven** over an authenticated local RPC: a coordinator agent runs
   `orca orchestration worker-start/check/ask/...`; state is a SQLite DB (`<userData>/orchestration.db`, schema v55)
   with tasks/DAG, dispatch contexts with a circuit breaker, a typed message mailbox, decision gates and idempotent
   mutation receipts.
3. Review/feedback loops: **diff notes** (line-anchored, stored in worktree metadata, formatted and bracket-pasted
   into the chosen agent's PTY as one prompt) and **browser Grab/Annotate** (the docs' "Design Mode": element
   payload with selector, HTML snippet, computed styles, React component, source file, bounds → Markdown prompt).
4. Windows is **native**: patched `node-pty` with bundled ConPTY (`conpty.dll`/`OpenConsole.exe`) and system
   fallback, **one kernel Job Object per PTY** for exact process-tree teardown, named-pipe RPC, Rust hook binary,
   UI Automation computer-use; PowerShell, cmd, Git Bash and WSL shells.
5. Mobile/remote: desktop is the host; the phone connects **directly on the LAN (WebSocket :6768) or through
   Orca's hosted relay**, with QR pairing, a pinned Curve25519 host key, NaCl-box E2EE and per-device tokens; push
   goes through an **Orca-hosted push gateway** (APNs/FCM) with plaintext title/body. Telemetry (PostHog US) is on
   by default.

## Architecture (verified)

- **Main process** `src/main/*` (≈180 feature folders: one per agent provider, `runtime/`, `daemon/`, `pty/`,
  `browser/`, `git/`, `ssh/`, `wsl/`, `windows/`, `bots/`, `automations/`, `mcp-servers/`, `native-chat/`, `acp/`)
  [verified-source].
- **Local runtime RPC** `src/main/runtime/rpc/` — one dispatcher over several transports
  (`transport.ts`: "RPC binds messages across Unix sockets, WebSockets and named pipes") [verified-source].
- **Terminal daemon** `src/main/daemon/` (PTY subprocess, headless emulator, history) out of the Electron main
  process; optional Rust host `native/orca-terminal-host` (ConPTY via direct `CreatePseudoConsole`, named pipes,
  `binary-v1` framing; opt-in `ORCA_USE_RUST_DAEMON=1`) [verified-source].
- **Persistence**: `node:sqlite` databases under userData — `orchestration.db`, `agent-session-journal.db`,
  `agent-session-domain.db`, `agent-identities.db`, `agent-model-catalog.db`, `mobile-notification-dismissals.db`,
  `bot-work.sqlite`, `bot-items.sqlite`, profile state (`src/main/persistence/profile-state/profile-state-sqlite-authority.ts`);
  JSON files (`orca-runtime.json`, `orca-data.json`, usage files) written by `persistence/atomic-snapshot-writer.ts`
  [verified-source].
- **Cloud** `cloud/` — relay (director/cell/edge/ingress/fence-broker), push gateway, connector-wake; production
  deployment in private `stablyai/orca-cloud`; Slack/Linear/GitHub connector service hosted and **not in the repo**
  (`cloud/README.md`) [verified-docs].

## Capabilities by research area

### Coordinator agents and parallel worker orchestration

- **Agent surface**: `skills/orchestration/SKILL.md` is a stub that resolves the binary (`ORCA_CLI_COMMAND`, then
  `orca-dev`/`orca-ide`/`orca`) and prints the version-matched guide via `orca skills get orchestration`; full guide
  `skill-guides/orchestration.md` + `references/` (coordinator loop, messaging & gates, recovery & cleanup, placement)
  [verified-source].
- **Commands** (`src/cli/specs/orchestration*.ts`): `run-create/-use/-current/-list/-show`, `task-create/-list/-update`,
  `worker-start/-show/-read/-stop/-abandon/-release/-keep-open/-retain/-list`, `send`, `check`, `reply`, `inbox`,
  `ask`, `brief`, `gate-create/-resolve/-list`, `approve`, `deny`, `dispatch`, `coordinator-start/-stop`
  [verified-source].
- **Coordinator loop**: start up to ~4 workers with `worker-start --spec … --worktree current|new-child|new-top-level
  --agent <id>`, then end the turn; Orca wakes the coordinator when mail arrives (polling is forbidden by the guide);
  workers report with `worker_done` "exactly once, even on failure" or block on `ask` [verified-docs].
  A built-in `Coordinator` class also exists (`src/main/runtime/orchestration/coordinator/coordinator.ts`, phases
  `decomposing|dispatching|monitoring|merging|done`, `MAX_CONCURRENT_DEFAULT=4`) [verified-source].
- **State storage (resolved)**: SQLite `<userData>/orchestration.db`
  (`src/main/runtime/orchestration/db/orchestration-db-file.ts`), `node:sqlite` `DatabaseSync`
  (`src/main/sqlite/sync-database.ts`), WAL, `PRAGMA user_version` migrations to v55 (`db/schema/migrate*.ts`), file
  permissions hardened (`db/database-file-permissions.ts`). Key tables (`db/schema/create-core-tables-sql.ts`,
  `create-graph-tables-sql.ts`) [verified-source]:
  - `runs` (objective, coordinator handle/pane/session, `consumer_generation`)
  - `tasks` (`status` CHECK `pending|ready|dispatched|completed|failed|blocked`, `deps` JSON array = DAG, `parent_id`, `result`)
  - `dispatch_contexts` (`pending|dispatched|completed|failed|circuit_broken`, `retry_of_dispatch_id`, `failure_count`, depth, fencing generation, `last_heartbeat_at`)
  - `worker_dispatches` (`starting|ready|start_unknown|failed|succeeded|stopping|stop_unknown|stopped|abandoned`, `effects`, `residual_resources`)
  - `messages` (type CHECK `status|dispatch|worker_done|merge_ready|escalation|handoff|decision_gate|question|heartbeat`, priority, thread) + `deliveries`
  - `decision_gates` (`pending|resolved|timeout`)
  - `mutation_receipts` (PK `caller_fingerprint, request_id`, `payload_hash`, `pending|completed`) — idempotent replay of CLI mutations
  - federation/peer tables for remote hosts.
- **Delivery to agents**: terminal agents get a short "pointer" written into their PTY telling them to run
  `orca orchestration check` (`mailbox/terminal-pointer/mailbox-pointer-pty-write.ts`); chat/ACP workers get a new
  turn (`turn-delivery/send-agent-turn.ts`); `send --interrupt` interrupts a busy Claude/Codex turn; delivery is held
  when input readiness cannot be confirmed (`mailbox/delivery-hold/`) [verified-source].
- **Completion/failure**: explicit `worker_done`; `workers/turn-stops/*` raises an `escalation` with a `stopReason`
  (lost, exited, stall, usage limit, provider death, unconfirmed start) from hook/OSC status; DAG convergence
  `coordinator/coordinator-dag-convergence.ts` [verified-source].
- **Retry**: circuit breaker (`db/dispatch-context/dispatch-completion.ts`): below threshold the task returns to
  `ready`; at threshold (3) the dispatch is `circuit_broken` and the task `failed` [verified-source].
- **Review gates**: no code-review gate; `decision_gates` re-block tasks, `merge_ready` message type, opt-in
  coordinator `approve/deny` of worker permission prompts. Guide: a dependent task starts on *any* success of its
  dependency [verified-source/docs].
- Nested worker depth default 4; heartbeat 1–60 min (default 5) [verified-docs].

### Worktrees

`git worktree add --no-track -b <branch> <path> <base>` with Windows long-path args
(`src/main/git/worktrees/creation/worktree-add.ts`); a preparation pool pre-creates checkouts
(`workspaces/creation/preparation/worktree-create-preparation-pool.ts`); `orca.yaml` `scripts.setup` hooks with
`ORCA_WORKTREE_PATH` etc. (`src/main/workspace-hooks/`); per-workspace environment recipes (create/suspend/resume/destroy
scripts for VM/container/SSH hosts). Ports are discovered by scanning listening sockets and attributing them to a
workspace by process path, not allocated (`src/main/ports/`) [verified-source].

### Supported coding harnesses

Catalog `src/shared/agent-launch/catalog/tui-agent.ts` — **45 ids** (claude, claude-agent-teams, codex, opencode,
opencode2, cursor, copilot, grok, kilo, kiro, aider, goose, amp, cline, continue, droid, kimi, qwen-code, devin,
antigravity, …; no `gemini` id). Each entry has `detectCmd`, `launchCmd`, `promptInjectionMode: 'argv'|'stdin-after-start'`,
ready signals. Status comes from managed hooks POSTing to a loopback hook server (`src/main/agent-hooks/`, 20 provider
parsers), with OSC 7501 parsed from PTY output as fallback [verified-source]. Chat mode tails the agent's own
transcript files for 8 agents (`src/shared/native-chat/native-chat-agent-support.ts`); structured sessions use the
Claude Agent SDK/stream-json, the Codex app-server, or **ACP** (`src/main/acp/`, generated schema, per-agent dialects)
[verified-source]. Website "27+" is a [claim] that the code exceeds.

### Integrated terminals and split panels

xterm.js 6.1 beta with WebGL renderer, context-loss handling and DOM fallback
(`src/renderer/src/lib/pane-manager/terminal-rendering/`); kitty keyboard protocol [verified-docs]. PTYs in the
out-of-process daemon survive renderer reloads; the Rust host adds survive-upgrade handover on Unix only
[verified-source]. Layout model `src/shared/workspace-layout/workspace-layout-model.ts`: tabs, tab groups as a binary
split tree (`TabGroupLayoutNode`), terminal pane split trees, `viewMode: 'terminal'|'chat'` [verified-source].

### Agent-accessible CLI — transport and authentication (resolved)

- `orca` CLI (`src/cli/cli-main.ts`, specs in `src/cli/specs/`) with groups orchestration, worktree, workspace,
  terminal, agent, tab/browser, computer, emulator, automations, webhooks, bot, plugin, skills, mcp, serve, pair,
  host, vm, ports, search, linear, jira, slack, google, … [verified-source].
- **Transport**: NDJSON request/response, 1 MB frames, 32 connections, 30 s idle timeout
  (`src/main/runtime/rpc/transports/unix-socket-transport.ts`). Windows: **named pipe**
  `\\.\pipe\orca-${pid}-${suffix}` — "Named pipes lack Unix chmod; use per-runtime suffixes to avoid stable,
  guessable endpoints" (`rpc/server/runtime-rpc-socket-metadata.ts`). Unix: socket chmod `0600`, client refuses a
  non-private directory [verified-source].
- **Authentication**: the runtime generates `authToken = randomBytes(24).toString('hex')` per start
  (`rpc/server/runtime-rpc-state.ts`) and publishes `{runtimeId, pid, transports, authToken, startedAt}` to
  `<userData>/orca-runtime.json` via `writeSecureJsonFile` (`rpc/server/runtime-metadata.ts`); every request carries
  `authToken` and is admitted as owner scope only on an exact match
  (`rpc/server/runtime-rpc-request-admission.ts`; plain `===`, not constant-time) [verified-source]. The CLI aborts if
  `runtimeId` changes mid-request (`src/cli/runtime/connection/transport.ts`). Orchestration requests add a contract
  version and `orchestrationRequestId`, which feeds `mutation_receipts` for idempotent retry [verified-source].
  Security of the pipe therefore rests on the token file's ACL, not on a pipe DACL [inferred].

### MCP (resolved)

Orca is an **MCP host/proxy, not a server of its own tools**: `orca mcp connect` runs as a stdio MCP server towards
the agent (`StdioServerTransport`) and bridges to the configured real server over Streamable HTTP or a command
(`src/main/mcp-servers/agent-files/mcp-connect-bridge.ts`, `mcp-http-bridge.ts`); one command server can be shared by
up to 256 agent sessions (`shared-process/shared-mcp-session.ts`); a server disabled for a session answers with no
tools; when Orca holds the sign-in, agents receive a relay address plus token so secrets stay out of agent argv/env.
CLI: `mcp list|connect|exec|env` (`src/cli/mcp/`). Agent control of Orca goes through the CLI + skills, not MCP
[verified-source; matches verified-docs `docs/cli/skills`].

### Browser and application interaction

Electron `<webview>` guest per worktree (`src/main/window/createMainWindow.ts` `webviewTag: true`); agents drive it
via CDP from `webContents.debugger` exposed through a loopback WebSocket proxy
(`src/main/browser/cdp/transport/cdp-ws-proxy.ts`) used by the spawned `agent-browser` helper; CLI verbs goto, click,
fill, snapshot, screenshot, eval, network, console, pdf (`src/shared/browser/automation/orca-browser-cli-commands.ts`).
Screenshots return as temp PNG paths with 24 h TTL (`src/cli/screenshots/cli-screenshot-temp-file.ts`). Windows
computer use: PowerShell serve-mode script compiling a C# helper (UI Automation patterns, `SendInput`, `PrintWindow`)
(`native/computer-use-windows/runtime.ps1`). Android via adb + scrcpy, iOS via simctl [verified-source].

### Visual design tools — "Design Mode" = Grab / Annotate / Markup (resolved)

Docs call it Design Mode; code calls it Grab/Annotate. Flow [verified-source unless marked]:
1. Grab mode (`src/renderer/src/components/browser-pane/annotate/grab/useGrabMode.ts`); main injects guest scripts
   (overlay, pick control, DOM navigation, React component detection, element context) via
   `src/main/browser/element-grab/browser-grab-session-controller.ts`; multi-select supported.
2. Payload `BrowserGrabPayload` (`src/shared/browser/element-grab/browser-grab-types.ts`): page (sanitized URL,
   title, viewport, DPR), target (`selector`, element path, `htmlSnippet`, text, `reactComponents`, `sourceFile`,
   attributes, accessibility, viewport/page rects, `computedStyles`, nearby elements), ancestor path, and a cropped
   screenshot data URL. Main re-validates and redacts with `clampGrabPayload` (secrets, query strings, fragments).
3. The user adds a comment and optional images; it becomes a `BrowserPageAnnotation` in renderer state. **Saved notes
   drop the screenshot bytes** (`store/slices/browser/annotations/browser-page-annotation.ts`: "Saved notes must not
   retain transient screenshot bytes"). Images reach the agent only as **temp-file paths** of user-pasted/attached
   images (`delivery/use-browser-annotation-images.ts` → `saveClipboardImageAsTempFile`). The docs' statement that
   "a cropped screenshot of the element" ships to the agent [verified-docs] could not be confirmed for the annotate
   path; the crop is used for the copy-screenshot (`s`) action.
4. `formatBrowserAnnotationsAsMarkdown` (`src/shared/browser/annotations/browser-annotation-output.ts`): per note
   heading with React component/tag, Intent, Selector, Source, Text, **Feedback**, "Images (open these files)", bounds,
   computed styles, DOM path, fenced HTML.
5. Send: user picks an existing agent tab or a new agent; the Markdown is delivered as a **bracketed paste into the
   agent PTY** once ready (`lib/agent-session/messaging/paste/agent-paste-draft.ts`), mirrored into the chat view for
   chat-capable agents; delivered notes are removed.
6. Markup mode draws on a page capture and puts the composed image on the clipboard
   (`annotate/capture/useMarkupMode.ts`, `markup-clipboard-delivery.ts`).

### Inline code review and diff comments (resolved)

- Viewer: Monaco diff editor (`src/renderer/src/components/editor/diff/monaco-view/DiffViewer.tsx`); gutter add
  button, drag ranges, view-zone cards (`components/diff-comments/`) [verified-source].
- Model `DiffComment {id, worktreeId, filePath, source:'diff'|'markdown', selectedText, startLine, lineNumber, body,
  createdAt, sentAt, scope:'unstaged'|'staged'|'branch', oldPath, diffIdentity, side}`
  (`src/shared/file-review/diff-comment-types.ts`) [verified-source].
- **Storage**: `diffComments` field of the **worktree metadata** in profile state, written per worktree in order;
  remote hosts via runtime RPC `worktree.set` (`store/slices/diff-comments/diff-comment-host-write.ts`,
  `src/main/persistence/loading-store/worktree-metadata/`) [verified-source].
- **Delivery**: `formatDiffComments` (`src/shared/file-review/diff-comments-format.ts`) renders
  `File: <path>\nLine: N` / `Lines: a-b` + `User comment: "<escaped>"` blocks joined by blank lines; "Send notes to"
  menu → same bracketed PTY paste as above; `sentAt` set on delivery; unresolved notes join the next batch
  [verified-source; batching rationale verified-docs `docs/review/annotate-ai-diff`].
- GitHub/GitLab PR comments are fetched, replied to and resolved in-app; "Fix with AI" builds a prompt with the PR
  comments as **untrusted JSON** and rules "no push/commit", "don't resolve threads on host"
  (`src/shared/source-control/review-comments/pr-comments-resolution-prompt.ts`). Local diff notes are not exported to
  GitHub [verified-source / inferred for absence].

### Plugins and skills

Plugin manifest `orca-plugin.json` v2 with graded `execution`: `data` < `declarative` < `sandboxed-ui` <
`trusted-worker` (out-of-process Node worker; hooks can change or refuse terminal text, workspace creation, agent
launches); capabilities need user approval; publisher derived from the repository owner; reserved publishers install
only from the official catalog (`docs/reference/plugin-manifest.md`, `src/main/plugins/`) [verified-source]. Skills:
11 bundled; stubs in `skills/*/SKILL.md` load version-matched guides from the running CLI; `orca skills install`
copies into `.agents/skills`, `.claude/skills`, `.cursor/skills`, … transactionally
(`src/shared/skills/installation/skill-install-providers.ts`) [verified-source].

### Automation and external integrations

Scheduled automations (`src/main/automations/automation-service.ts`: hourly/daily/weekdays/weekly/custom, local or
SSH target, new worktree per run, missed-run grace); bot event triggers for Slack, GitHub (~21 events incl.
`ci_failed`, `pr_opened`), Linear, webhooks, Gmail, Calendar (`src/shared/automation-event-triggers.ts`). External
events arrive through the **hosted connector** (`connector.orca.dev`; contract `cloud/packages/connector-contract`;
desktop side `src/main/connector-cloud/`) [verified-source]. Composio integration present.

## Mobile and remote architecture (mandate §B2)

| Topic | Finding | Label |
|---|---|---|
| Host architecture | The **desktop app (or a headless `orca serve`/`orcad` host) is the server**; the phone is a thin RPC client. The runtime RPC server listens on WebSocket port **6768** (`rpc/server/runtime-rpc-pairing-types.ts` `DEFAULT_WS_PORT`), bound to `127.0.0.1` by default and rebound to `0.0.0.0` only when a LAN pairing offer needs it (`WS_BIND_HOST_LOOPBACK/ALL_INTERFACES`, `exposeNetworkByDefault = false`, "pairing exposure transitions (STA-2370)" in `runtime-rpc-state.ts`). Headless hosts install as a service (`serve service install`, `src/cli/server/serve-service.ts`). Ways to run: local, SSH worktrees (`ssh2`, agents + git on the remote, UI local), self-run Remote Orca Servers, per-workspace VMs — "Orca does **not** sell managed VPS hosting". | [verified-source]; modes [verified-docs] `docs/ways-to-run` |
| Mobile client | `mobile/`: React Native/Expo app ("Monitor worktrees, view terminal output, and send commands from your phone", `mobile/README.md`); native modules for a web shell and gzip codec (`mobile/modules/`). Server-side **method allowlist** = routing table of ~264 phone methods (`rpc/server/runtime-rpc-mobile-method-routing.ts`, `runtime-rpc-mobile-method-allowlist.ts`: "allowlisting a method means routing it") — includes `agent.send/launch/read`, `terminal.create/close/...`, orchestration worker approvals and dock subscriptions. | [verified-source] |
| Relay | `cloud/apps/relay`: director assigns hosts to cells; phone and desktop each open an **outbound WebSocket** to a cell and the relay splices frames — "Phones and desktops never talk to each other directly". Production on Postgres, SQLite in dev; only required env is `ORCA_RELAY_ASSIGNMENT_SIGNING_KEY`. Desktop default director `wss://relay.orca.dev`, overridable with `ORCA_RELAY_URL` (`src/main/orca-profiles/cloud-auth/profile-cloud-auth-config.ts`). The desktop obtains relay access from Orca Cloud's `/v1/desktop/auth/relay-token` (account sign-in) [verified-source]; self-hosting the relay is therefore possible in code but would also need a compatible token endpoint [inferred]. Relay v1 is mobile-scope only (`mobile-relay-pairing-offer.ts`: "Relay is invalid for runtime scope"). | [verified-source/docs] |
| Push gateway | `cloud/apps/push` (Cloud Run): holds the APNs key, sends via APNs/FCM. The desktop authenticates with its **X25519 host key** answering an encrypted challenge to mint a 24 h session — "Host-key authentication keeps phone push available without a signed-in account" — then registers each paired phone's native push token. Per-host quotas; tokens retired when Apple/Google report them unregistered; logs are aggregate counters only. **Push payload carries plaintext `title` and `body`** plus `worktreeId`/`paneKey` (`cloud/packages/push-contract/src/send-messages.ts`, `kind: alert|dismiss|badge`) — visible to Orca's gateway and to Apple/Google. FCM offline collapse means "every pending alert is not guaranteed". | [verified-source], [verified-docs] `cloud/README.md` |
| Device pairing | Pairing offer = `orca://pair?code=<base64url JSON>` (QR), schema `{v, endpoint, deviceToken, publicKeyB64, pairedDeviceId?, scope: mobile|runtime, relay?{…, inviteExpiresAt ≤ 10 min}, hostDescriptor?}` (`src/shared/remote-runtime/pairing/pairing.ts`, `mobile-relay-pairing-offer.ts`); exact `orca://pair` host match prevents prefix spoofing. "Pairing pins the Curve25519 key." Device token = `randomBytes(24)` hex with `randomUUID` device id; the registry stores only a **SHA-256 hash** and compares in constant time (`rpc/server/pairing/device-credential.ts`, `device-token-hash.ts`). Devices carry `scope` and validated `grants` (`RuntimeDeviceGrant`). Optional device keys sign `orca-device-proof/v1 \0 purpose \0 transcriptHash` (purposes `auth|redeem|register|share-send`) binding a proof to one connection and purpose (`device-key-proof.ts`). Remote-host pairing distinguishes `host-identity-mismatch`, `different-server`, `protocol-incompatible` failures (`remote-pairing-verification.ts`). | [verified-source] |
| Transport security | Phone↔desktop frames are **end-to-end encrypted** with NaCl box (Curve25519 + XSalsa20-Poly1305 via `tweetnacl`; `nacl.box.before` shared key, random 24-byte nonce) (`src/shared/remote-runtime/e2ee/node/e2ee-crypto.ts`); v2 channel with compressed frames, outbound memory budget, and the channel closes after 5 consecutive decrypt failures (`rpc/mobile/e2ee/e2ee-channel.ts`). The relay therefore sees only ciphertext of RPC traffic [inferred from E2EE design]. | [verified-source] |
| Notifications | Desktop notification categories are authoritative; provider push is "the only ordinary mobile OS-banner path"; a notification socket is kept only for live dismissal and reconnect tray reconciliation; dismissals persisted (`mobile-notification-dismissals.db`). Docs: Notifications & Inbox, Agents feed. Windows: only Focus Assist state is read natively (`native/windows-notifications`). | [verified-docs] `cloud/README.md`; [verified-source] |
| Recovery | Relay reconnect with jittered exponential backoff 1 s → 5 min, single pending retry (`src/main/runtime/mobile-cloud-relay/authentication/relay-retry-schedule.ts`), session renewal with jitter (`session-lifecycle/`); runtime metadata republished if a dead runtime's `orca-runtime.json` is found and the CLI waits on a restart marker (`runtime-metadata.ts`, `cli/runtime/connection/runtime-restart-wait.ts`); terminals survive app restart in the daemon with headless-emulator snapshots; orchestration restores worker mail at startup (`runtime/orchestration/restored-worker-mail-startup.ts`) and replays mutations idempotently via `mutation_receipts`; worker dispatch states include `start_unknown`/`stop_unknown` for outcomes that cannot be proven. | [verified-source] |
| Remote operational controls | From the phone: launch/send/read agents, create/close terminals, answer worker permission approvals, keep-open/auto-close workers (allowlist above). From any CLI/automation: full orchestration and worktree surface. | [verified-source] |

## Windows support (process-tree cancellation resolved)

**Native** [verified-source]:
- ConPTY: `spawnWithSystemConptyFallback` tries the **bundled** `conpty.dll`/`OpenConsole.exe` first, then the system
  ConPTY (`src/main/windows/bundled-conpty-fallback.ts`); Rust host calls `CreatePseudoConsole` directly with
  `dwFlags=0` to avoid `INHERIT_CURSOR` hangs and DLL search-order hijacking (`native/orca-terminal-host/src/windows_conpty.rs`).
- **Process-tree cancellation**: "Kernel job handles own ConPTY descendants across PID reuse/reparenting … Per-PTY jobs
  make explicit teardown exact without kill-on-close, preserving background children on clean shell exit"
  (`src/main/windows/windows-pty-job.ts`; patched node-pty symbols `terminateJob`, `listJobProcessIds`,
  `setActiveProcessLimit`). Further: `windows-job-object.ts`, `windows-kill-on-close-job.ts`,
  `windows-job-suspended-child.ts`, Codex app-server jobs (`src/main/codex/app-server/shared-servers/codex-shared-server-windows-job.ts`),
  provider relay jobs; bare `taskkill` is banned by lint (`config/ast-grep/rules/no-bare-taskkill.yml`);
  `native/windows-security` provides `SpawnDetachedIsolated` / job breakaway and DACL helpers.
- Shells: PowerShell (pwsh vs Windows PowerShell setting), cmd, Git Bash (`src/main/pty/shell-startup/git-bash.ts`),
  WSL via `wsl.exe -d <distro>` with path translation and a guest-side hook relay (`src/wsl-guest/`).
- Native helpers: `windows-agent-hook` (Rust hook forwarder, loopback TCP, 1.5 s budget), `windows-cli-launcher` (runs
  the packaged Electron as Node for the CLI, avoiding `cmd.exe` `%*`/newline mangling), `windows-registry` (policy
  reads, fail closed).

## Licence & reuse assessment

MIT — code may be adapted with attribution, but the stack (Electron/Node/TS) differs from NEXUS (Tauri 2 + React over
Python stdlib), so reuse is **pattern-level**, with small TS UI pieces (formatters) adaptable. Exclude anything tied
to `@anthropic-ai/claude-agent-sdk`, Orca's hosted relay/push/connector services, or PostHog telemetry.

## Relevance to NEXUS

| Item | Verdict | Reason |
|---|---|---|
| Diff notes: line-anchored model (`filePath, startLine/lineNumber, scope, diffIdentity, sentAt`) + one batched, plain-text prompt | **Adopt pattern** | Fits D41 diff endpoints + owner command inbox: an owner review command carrying notes for one task, delivered as a single NEEDS_FIX continue-prompt; `sentAt` → a `command.state`/event. NEXUS must store notes in the SQLite store (not UI state) and deliver through the prompt file, never PTY paste. |
| Grab payload for visual feedback (selector, HTML snippet, computed styles, source file via source map, bounds, redaction of URL query/secrets) and **dropping screenshot bytes from stored notes, passing images as file paths** | **Adopt pattern** | Good bounded payload for the screenshot/visual-feedback workflow; file-path images fit NEXUS's prompt-on-disk model; redaction must go through the NEXUS privacy guard. |
| `mutation_receipts` (caller fingerprint + request id + payload hash) | **Already covered / align** | NEXUS command inbox has client `command_id` idempotency (D35); adding a payload hash to reject a reused id with a different payload is a cheap hardening. |
| Dispatch fencing (dispatch id/generation on completion; `start_unknown`/`stop_unknown` states) | **Adopt pattern** | Put the attempt id in done files and refuse a stale attempt's completion; NEXUS already marks interrupted commands failed — extend the "unknown outcome" idea to dispatch. |
| Per-PTY / per-process Job Object, no kill-on-close, lint ban on bare `taskkill` | **Already covered** | Matches NEXUS owned-process cancellation (D34); a lint/test that forbids `taskkill`/`TerminateProcess` outside the owned-cancellation module would mirror Orca's ast-grep rule. |
| Local CLI auth via random token in a private metadata file | **Adopt pattern (if NEXUS adds a CLI→supervisor channel)** | Use constant-time comparison and an explicit pipe DACL on Windows — Orca relies on the token file only. |
| Mobile: host-as-server, QR pairing with pinned host key, hashed per-device tokens with scopes/grants, method allowlist, E2EE frames, loopback-by-default bind | **Adopt patterns** (for the mandate's mobile track) | Sound, local-first-compatible building blocks. |
| Hosted relay and hosted push with plaintext title/body | **Reject as-is** | Conflicts with the privacy posture; if push is needed, send content-free pushes ("NEXUS needs you") and fetch details over the E2EE channel. |
| Agent-driven coordinator, nested workers (depth 4), coordinator approving worker permission prompts | **Reject** | Contradicts D17 and the single-integration-authority model. |
| Persistent PTY daemon, ACP chat layer, plugin execution tiers | **Defer** | Only relevant if NEXUS adds interactive terminals, multi-harness chat, or extensions. |

## Open questions

- Whether the element's cropped screenshot is ever attached automatically when sending annotations (docs say yes;
  source shows saved notes drop it and only user-attached images are delivered as paths).
- ACL applied to `orca-runtime.json` on Windows by `writeSecureJsonFile` (not inspected).
- Exact relay authorisation for self-hosted relays (token endpoint requirements) and the relay's account entitlement
  rules (`relay-auth-coordinator.ts` mentions entitlement; not read in full).
- Circuit-breaker threshold source of truth (log text says "/3"; constant not read).
- Source-level findings for orchestration, terminals, Grab/Annotate, diff comments and harness catalog came partly from
  two read-only exploration passes over the same clone; the key files were spot-checked directly.
