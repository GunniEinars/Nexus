# T3 Code — competitive research record

Research date **2026-12-04**. Labels: **[verified-source]** (code/spec at the recorded revision), **[verified-docs]**
(official docs, mostly the repo's own `docs/` at the same revision), **[claim]** (marketing/third-party),
**[inferred]** (reasoning). Paths below are relative to the T3 Code repository unless prefixed `ACP:`.

## Identity & sources

| Item | Value |
|---|---|
| Product | T3 Code — "The open-source control plane for coding agents" (`README.md`) |
| Vendor | T3 Tools Inc. (Theo / ping.gg) |
| Official URLs | https://t3.codes/ , https://t3.codes/docs (user guide; mirrors `docs/user/`), hosted web client https://app.t3.codes |
| Repository | https://github.com/pingdotgg/t3code (default branch `main`, created 2026-02-08, ≈89.5k stars) |
| Source revision inspected | **`9bc7148fab4b1c3db4f3f6a7d73c85292f6ea132`** (main, 2026-12-04T15:25:05-08:00, "fix(server): Codex sign-in status updates…"); shallow clone. `main` advanced after the clone. |
| Releases | latest stable `v0.1.13` (2026-11-26); nightlies `v0.1.14-nightly.20261204.*`. Assets include `T3-Code-0.1.13-*.exe` and `t3-0.1.13-win32-x64.zip` / `win32-arm64.zip` |
| Licence | **MIT** (`LICENSE`, "Copyright (c) 2026 T3 Tools Inc."); trademarks excluded (`TRADEMARK.md`) |
| Notable dependency licences | Bundled third-party notices only in permissive families: Apache-2.0, BSD-2/3, CC0, ISC, MIT, OFL-1.1, Unlicense (`third-party-licenses/spdx/v3.28.0/`). **`@anthropic-ai/claude-agent-sdk` ^0.3.321** (`apps/server/package.json`) is governed by Anthropic Commercial Terms, not an OSS licence [verified-docs, code.claude.com Agent SDK overview]. Also `@cursor/sdk`, `@muse-code/sdk` (vendor SDKs). |
| Stack | TypeScript monorepo (pnpm, Effect), Node server (`apps/server`), React web (`apps/web`), Electron 44.10.1 desktop (`apps/desktop`), Expo 58 / React Native 0.88 mobile (`apps/mobile`), Cloudflare relay (`infra/relay`) |
| ACP spec | https://github.com/agentclientprotocol/agent-client-protocol (Apache-2.0), main `69b215b69a45d4fad91a767aefe0cd3cbda7b8bb` (pushed 2026-12-04); latest tags `schema-v1.35.0`, `schema-v2.0.0-beta.4`, crate `v1.22.0` (2026-11-23) |
| ACP Registry | https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json (registry `version` 1.0.0, fetched 2026-12-04, 46 agents) |

## Summary

1. A local (or remote) **Node server owns all agent processes, terminals, Git, checkpoints and an SQLite event store**; web, Electron and iOS/Android apps are thin clients over authenticated WebSocket RPC.
2. Agents plug in through a **`ProviderAdapterV2` capability contract**; Claude (Claude Agent SDK), Codex (`codex app-server`), OpenCode, Cursor, Pi, etc. are dedicated drivers, everything else comes from the **ACP Registry or a local ACP command** via one strictly spec-compliant ACP adapter.
3. It **reuses the user's existing CLI logins** (never reads vendor credential stores in the generic path); per-account isolation via `CLAUDE_CONFIG_DIR` / `CODEX_HOME` instances; Codex additionally via an official OpenAI OAuth flow.
4. One durable **app-level thread** spans providers: same-provider model switches go to the live process; cross-provider switches use a **budgeted "portable handoff"** of history; delegated subagents can run on another provider, worktree or machine.
5. **Windows is native** (installer, winget/scoop, Task Scheduler service, `taskkill /T /F` tree kill) with optional WSL; but its strongest process-ownership guarantees (pid+starttime ownership records, systemd cgroup scopes) are **Linux-only** — no Windows Job Objects.

## Architecture (verified)

- **Ownership boundary** [verified-docs `docs/internals/01_architecture.md`]: "Server (`apps/server`) owns provider processes, terminals, Git, checkpoints, durable state, and project files." Clients share `packages/client-runtime`; the typed wire boundary is `packages/contracts`. "A remote client must never substitute its own filesystem, provider credentials, or machine state for the environment's." The desktop app bundles a server but its renderer follows the same boundary.
- **Event-sourced orchestration with transactional outbox** [verified-docs + verified-source]: `apps/server/src/orchestration-v2/Orchestrator.ts` serializes commands and decides events without I/O; `EventSink.ts` commits events, projections, command receipts and outbox effects in **one DB transaction**; `EffectWorker.ts` runs side effects after commit and feeds results back as commands. "A command acknowledgement therefore means intent committed, not that provider … work finished." "Effects tied to a lost provider process are retired on recovery rather than replayed." The event log has a **bounded replay window** — projections are the source of truth, not a full rebuildable log.
- **Persistence** [verified-source]: SQLite via Node's built-in `node:sqlite` (`packages/shared/src/nodeSqliteClient.ts`); DB file `statev2.sqlite` in the state dir (`apps/server/src/config.ts:154`); 162 migration files under `apps/server/src/persistence/Migrations/`. Default data dir `~/.t3/userdata` [verified-docs `docs/user/thread-migration.md`]. V1 `state.sqlite` is copied and migrated on first V2 launch.
- **Transport** [verified-source `apps/server/src/ws.ts:4024-4064`]: `/ws` route; `serverAuth.authenticateWebSocketUpgrade(request, "rpc")` then Effect `RpcServer` over WebSocket. HTTP for auth, assets, `/mcp`, preview tunnel.
- **Turn vs. settlement** [verified-docs]: a run is `completed` when the provider turn ends; checkpoint capture (hidden Git refs, never commits on the user's branch) is a later outbox effect; readers treat it as pending. Revert is rejected *before touching files* if the provider cannot roll back its conversation.
- **Desktop process isolation** [verified-docs]: native modules never load on Electron main's startup path; crash-prone native helpers run in child processes/workers with deadlines.

## Capabilities by research area

### Universal agent integration
- Built-in drivers registered in `apps/server/src/provider/builtInDrivers.ts` [verified-source]: `CodexDriver, ClaudeDriver, CursorDriver, FxDriver, OpenCodeDriver, AntigravityDriver, KiroDriver, PiDriver, MuseDriver, AcpRegistryDriver`. README lists Claude Code, Codex, Cursor, OpenCode, Grok Build, Antigravity, Kiro, Pi, Muse Code, fx "and any ACP agent" [verified-docs].
- Protocol per driver [verified-source]: Claude → `@anthropic-ai/claude-agent-sdk` `query()` with `pathToClaudeCodeExecutable` = the user's installed `claude` (`apps/server/src/provider/ClaudeProvider.ts:34,275`; adapter `apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts`, **16,618 lines**). Codex → `codex app-server` JSON-RPC (`apps/server/src/provider/codexLaunchArgs.ts:27`; typed client `packages/effect-codex-app-server/`; adapter `CodexAdapterV2.ts`, 10,255 lines). OpenCode → its HTTP server/SDK (managed local server or external URL). Others over ACP (`packages/provider-acp`, `packages/provider-acp-registry`).
- Policy [verified-docs `docs/internals/03_providers.md`]: "Orchestration and clients read declared capabilities, never provider names." "Route by provider instance, not driver kind" — two accounts on one driver never share mutable state; "Strip ambient credentials the instance did not configure."
- "Outside agents" [verified-docs `docs/user/outside-agents.md`]: the environment exposes an **MCP server at `/mcp`** (PKCE OAuth, `apps/server/src/auth/McpOAuth.ts`) so Claude Code/Codex in a terminal or ChatGPT can list/launch/message threads. Every MCP tool declares its access level in `apps/server/src/mcp/McpToolAccess.ts`. Agents inside T3 threads also get a thread-scoped T3 MCP server (`delegate_task`, thread reading).

### ACP architecture (T3's use) and the ACP specification
- **Spec facts** [verified-source ACP@`69b215b`]: JSON-RPC 2.0, UTF-8 (`ACP:docs/protocol/v1/overview.mdx`). Only standard transport is **stdio**: client launches agent as subprocess, newline-delimited messages, nothing but ACP on stdout; Streamable HTTP/WebSocket remote transport is still an RFD (`ACP:docs/protocol/v1/transports.mdx`). `protocolVersion` is a single integer **MAJOR** version (`ACP:docs/protocol/v1/initialization.mdx:89`). Flow: `initialize` → optional `authenticate` → `session/new` | `session/load` (capability `loadSession`) | `session/resume` → `session/prompt` with `session/update` notifications and agent→client permission/fs/terminal requests → `session/cancel` **notification**; the agent ends the turn by answering `session/prompt` with stop reason `cancelled`; the client SHOULD mark unfinished tool calls cancelled (`ACP:docs/protocol/v1/prompt-turn.mdx:632-646`). A v2 protocol is in `docs/protocol/v2` (schema `v2.0.0-beta.4`).
- **Spec version T3 pins** [verified-source `packages/effect-acp/scripts/generate.ts:16-17`]: `V2_SCHEMA_RELEASE = "schema-v2.0.0-alpha.3"`, `V1_SCHEMA_RELEASE = "schema-v1.21.0"` — **behind** current upstream (`schema-v1.35.0`, `schema-v2.0.0-beta.4`). Generated typed schemas in `packages/effect-acp/src/_generated/{schema,schema-v1,meta}.gen.ts`; method table includes `session/{new,prompt,cancel,list,delete,fork,resume,close,set_config_option}`, `auth/login|logout`, `providers/*`, `nes/*`, `document/*`. "Negotiates ACP v2 preview when supported and falls back to ACP v1 automatically" [verified-docs `docs/user/providers-acp.md`].
- **Strict-compliance rule** [verified-docs `03_providers.md`]: the shared ACP adapter must have no agent-id checks, vendor extensions or workarounds; non-compliant agents degrade via capabilities and authors are told to file upstream. Dedicated ACP "flavors" only for first-party drivers.
- **Registry runtime** [verified-docs + verified-source]: agents fetched from `ACP_REGISTRY_URL` (`packages/provider-acp-registry/src/server/AcpRegistrySupport.ts:53`), installed under `<t3-home>/tools/<agent-id>/<version>/` with SHA-256 verification when the registry provides it; background update checks; executable override; local ACP command with literal argv (no shell expansion).
- **Which harnesses implement ACP** (ACP Registry, fetched 2026-12-04) [verified-docs = registry entries]:

| Harness | Registry id / version | How | Windows in registry |
|---|---|---|---|
| Claude Code | `claude-acp` 0.115.0 | **Adapter, not native**: `@agentclientprotocol/claude-agent-acp` (repo licence Apache-2.0 per GitHub API; registry field says "proprietary" — inconsistent) | binary: macOS/Linux only; npx works anywhere Node runs |
| Codex | `codex-acp` 2.13.0 | **Adapter**: `@agentclientprotocol/codex-acp` (GitHub licence NOASSERTION) | npx |
| Gemini CLI | `gemini` 0.72.0 | **Native**: `@google/gemini-cli --acp` | npx |
| **Kilo** | `kilo` 7.8.32 | **Native**: `kilo acp` (Kilo-Org/kilocode, MIT) | **`kilo-windows-x64.zip` → `kilo.exe acp`**, also `@kilocode/cli@7.8.32 acp` |
| opencode | `opencode` / `opencode-v2` 2.4.4 | **Native**: `opencode acp` (anomalyco/opencode, MIT) | windows-x64/arm64 |
  Also present: Cursor, GitHub Copilot CLI, Goose, Cline, Junie, Kiro, Devin, Grok Build, Qwen Code, Mistral Vibe, etc. Note T3 itself does **not** use ACP for Claude or Codex — it uses the Agent SDK and `codex app-server` directly [verified-source].

### Provider adapters (how a harness is added)
- Contract: `packages/provider-core/src/server/ProviderAdapter.ts` (935 lines) [verified-source]. `ProviderAdapterV2SessionRuntime` exposes `events` (Stream), `ensureThread`, `resumeThread`, optional `injectHistory`, `startTurn`, `resumeTurn?`, `compactThread?`, `steerTurn`, `applyModelSelection?`, `applyThreadTitle?`, `stopTask?`, interrupt, runtime-request (approval/question) responses, snapshot read, rollback, fork, MCP apps/sign-in; flags `canResumeAfterRestart`, `backgroundTasksEndWithProcess`, `hasPendingBackgroundWork`. Typed errors include `ProviderAdapterThreadInUseError` ("native thread is live in another process… callers must not fall back"), `InterruptTimeoutError`, `SteerRunUnsupportedError`.
- Driver plumbing: `packages/provider-core/src/server/driver.ts`, `adapterDriver.ts`, `ProviderHost.ts` (host capabilities), `snapshotProbe.ts` (passive health). Rule: providers live in `packages/provider-<name>`, import only `@t3tools/provider-core/server/*`, contracts, shared; reference implementation **`packages/provider-pi`**; `./client` must be browser/React-Native safe [verified-docs `03_providers.md`]. Register in `apps/server/src/provider/builtInDrivers.ts`; adapters in `apps/server/src/orchestration-v2/Adapters/<Name>AdapterV2.ts` with `.testkit.ts` replay fixtures. A new dedicated driver "requires a maintainer's explicit decision"; the default path for a new harness is ACP (registry or local command) with **zero code** [verified-docs].
- Engineering rules worth copying [verified-docs `03_providers.md`]: declare only real capabilities; never emulate a permission mode by auto-answering; startup phases only from protocol signals, never timers; **gate cancellation on the provider's turn-started signal** ("Early Stop" trap); every terminal path settles open tool calls/subagents/requests; classify quota errors as `usage_limit` with reset time; health probes must be passive (never start MCP servers/hooks/login); updates only through a provably owning installer; test with **replay fixtures recorded from the real provider**.

### Use of existing subscription authentication
- Claude [verified-source/docs]: Agent SDK spawns the user's own `claude` executable, so the CLI's existing login (`claude auth login`) is used; multiple accounts via separate `CLAUDE_CONFIG_DIR` instances ("never `HOME`, so keychain paths stay intact"); API keys/OpenRouter only as instance env vars.
- Codex [verified-source `apps/server/src/provider/CodexChatGptAuth.ts`]: either an existing `codex login`, or a T3-managed Codex runtime signed in through OpenAI OIDC discovery (`https://auth.openai.com/.well-known/openid-configuration`), resource `https://api.openai.com/v1`, scope **`chatgpt.tokens.use.direct`**, dynamic client registration (`"dynamic_agent_client"`), loopback callback; "shadow home" for a second account sharing one `CODEX_HOME`.
- ACP agents: "Credentials stay in the agent's own store"; browser sign-in URL is opened on the client device while the agent runs on the server; terminal sign-in in an in-app server terminal [verified-docs].
- ToS: FAQ states "T3 Code stays within the TOS of Claude Code, Codex, Google Antigravity, Grok Build, and official ACP bindings" and deliberately has **no automatic multi-account switcher** "to avoid risking provider TOS bans" [**claim**, `docs/user/faq.md:48-54`]. Counterpoint [verified-docs, code.claude.com/docs/en/agent-sdk/overview, fetched 2026-12-04]: "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK." Whether T3 has approval is **not verifiable**; T3 does not itself offer a claude.ai login (it drives the user's CLI login) [inferred]. FAQ also notes an earlier Agent-SDK discrepancy that drained the Claude 5-hour limit faster, fixed in v0.1.7 [claim].

### Unified conversations
- Thread = durable app-level conversation that "survives provider process exits" (`docs/internals/00_glossary.md`); "App IDs are primary; provider IDs are refs" [verified-docs]. Threads hold provider-thread refs, runs, checkpoints, subagents in projections.
- Import of native sessions from ACP agents ("List sessions") and Claude history (`apps/server/src/claude-history-worker.ts`) [verified-docs/source]. Linked machines' threads are relayed read-only in the same stream format (`apps/server/src/peer/PeerThreadRelay.ts`) [verified-docs].

### Model and harness switching
- Same provider: `applyModelSelection` applies to the running process where possible, else next turn [verified-source `ProviderAdapter.ts`]. Accounts can switch mid-thread only among instances sharing the same config/`CODEX_HOME` [verified-docs].
- Cross-provider: **portable handoff** — fresh session on the target provider with a budgeted history selection (`T3CODE_CONTEXT_HANDOFF_TOKEN_CAP`, default 16000, range 1024–64000; fallback 128k window, ≥16k reserve; 1 token/byte estimate); original request + recent turns prioritised; reasoning, raw tool state and attachments not copied; omitted history retrievable via T3's thread-reading tool [verified-docs `docs/user/portable-handoffs.md`; code `ContextHandoffService.ts`, `provider-core/src/server/handoffBudget.ts`].
- Delegation: `delegate_task` lets an agent start a child thread on another provider/model, worktree or linked machine; `@opus` mention picks a delegate model; child can never exceed parent permission mode; Stop on parent stops delegated children [verified-docs `docs/user/subagents.md`].

### Integrated development tools
- Terminals on the host via `node-pty` (`apps/server/src/terminal/NodePtyAdapter.ts`) with libghostty-vt parsing (`native/libghostty-vt`), 5,000 lines / 8 MiB server-side scrollback surviving reconnects; `T3CODE_TERMINAL_SHELL` override (Git Bash example for Windows) [verified-source/docs].
- Diff pane: turn changes, uncommitted, branch vs base, last 100 commits; inline review comments attach to the composer; workspace file viewer/editor (code, Markdown, CSV, PDF, ZIP); writes confined to workspace root incl. symlinks (`apps/server/src/workspace/WorkspaceFileSystem.ts`) [verified-docs].
- Git: per-thread worktrees, commit/push/PR with one button; many forges (`packages/source-control-*`); agent-initiated pushes below Full access run with hooks disabled unless a person approves a digest of the hook files [verified-docs `04_environment-auth.md`]. Built-in browser/preview with loopback tunnel; HTML renders; issue trackers (Linear, Jira).

### Agent lifecycle management
- Start/turn/steer/interrupt/resume/compact/fork/rollback are adapter methods (above). Permission modes Supervised / Auto-accept edits / Auto / Full access mapped to provider-native enforcement only [verified-docs `docs/user/permission-modes.md`].
- **ACP cancel** [verified-source `packages/provider-acp/src/server/AcpSessionRuntime.ts:2660-2685`]: send `session/cancel`, await the active prompt fiber with `cancelTimeout`; on timeout raise "The ACP agent did not finish cancellation. Its process was stopped." and `retireRuntime` (kill). Process-tree stop: SIGTERM → 1 s grace → SIGKILL on POSIX process groups; on Windows `taskkill.exe /pid <pid> /T /F` (`AcpSessionRuntime.ts:1009-1087, 1554-1728`). Generic spawner: `apps/server/src/process/SpawnWorker.ts:490-520` (same taskkill tree kill, fallback kills direct child).
- **Process ownership across server restarts** [verified-source `apps/server/src/process/providerProcesses.ts`]: Linux only (`if (platform !== "linux") return …`). Per-launch immutable JSON records `{owner:{pid,startTime}, processes:[{pid,startTime,pgid}]}` with `startTime` prefixed by kernel `boot_id`; written via `.pending` + rename; on start, survivors of dead owners are SIGKILLed only if pid+starttime still match — "Never infer ownership from argv, executable names, or group membership." Linux agents also run in per-state-dir **systemd scopes** with memory/CPU limits and `cgroup.kill` (`apps/server/src/process/agentScope.ts`).
- Recovery: `ProviderRuntimeRecoveryService.ts`; effects tied to a lost process are retired, not replayed; `canResumeAfterRestart` decides resume vs. portable restart [verified-source/docs].

### Mobile and remote architecture
- Server/client split: one environment = one server; clients (desktop, web, iOS/Android, hosted `app.t3.codes`) connect over HTTP + WebSocket RPC; routes (LAN, Tailscale, SSH, T3 Connect) "do not introduce a different execution model" [verified-docs `05_remote.md`].
- Auth [verified-docs `04_environment-auth.md`]: environment-issued scoped sessions (`terminal:operate`, `orchestration:operate`, `filesystem:read/write`, `providers:manage`, `access:write`…); pairing links/QR (one-time, can only narrow scopes); **DPoP**-bound tokens (ES256); short-lived WebSocket tickets so long-lived tokens never appear in URLs; **per-RPC scope check** in `apps/server/src/auth/RpcAuthorization.ts`; guest links are HMAC tokens, not sessions. Hosted web pairing puts the secret in the URL fragment.
- T3 Connect [verified-docs `06_t3-connect.md`]: Clerk identity; Cloudflare relay Worker brokers links and mints DPoP-bound bootstrap credentials but **is not in the data path**; traffic goes to a managed cloudflared tunnel (post-quantum TLS mode); optional device approval. Free for 3 host machines; more with paid T3 Chat [verified-docs]. SSH environments: runtime downloaded to `~/.t3/runtime` on **Linux or Apple-Silicon macOS** hosts only.
- Peer links: one environment's agents act on another via its `/mcp` with mode ceilings that only narrow (`T3-Mode-Limit`) and `linkOrigin` fencing (`apps/server/src/mcp/linkOrigin.ts`).

## Windows support
- **Native** [verified-docs/source]: desktop installer `.exe` (x64/arm64), `winget install T3Tools.T3Code`, `scoop`, PowerShell installer `irm https://t3.codes/install.ps1 | iex`, CLI zips `win32-x64/arm64`; background service via **Task Scheduler** (windowless while signed in, auto-restart) (`docs/user/background-service.md:43`). Windows-specific code: `apps/server/src/process/windowsVerbatimSpawn.ts`, `windowsTcpListeners.ts`, `os-jank.ts`, taskkill tree kill.
- **WSL optional**: pick a distro in Settings → Sharing & access; T3 manages a server runtime inside WSL (`docs/user/install.md:68-70`).
- **Gaps on Windows** [verified]: no Job Objects anywhere in T3 code (grep for `CreateJobObject`/`AssignProcessToJobObject` finds only vendored `.repos/` trees); restart-orphan ownership records and cgroup scopes are Linux-only; preview-tunnel listeners "do not check the owner" on Windows (`05_remote.md`); SSH remote hosts cannot be Windows; Grok/Cursor SDK has no filesystem sandbox on Windows; Claude-in-Chrome unsupported under WSL.

## Licence & reuse assessment
- T3 Code is **MIT**: code may be adapted into NEXUS with attribution (copyright notice + licence text); names/logos may not (TRADEMARK.md). Practical code reuse is limited: everything is TypeScript on Effect, while NEXUS's supervisor is Python stdlib — reuse will be **pattern**, except possibly small TS UI pieces for the Tauri/React frontend.
- ACP spec and schema: **Apache-2.0** — schema JSON can be vendored with NOTICE.
- Claude Agent SDK: Anthropic Commercial Terms; NEXUS already drives `claude` headless, so no reason to add it.

## Relevance to NEXUS

| Finding | Decision | Reason |
|---|---|---|
| **Kilo speaks ACP natively** (`kilo acp`, Windows x64 binary in the registry) with a spec-defined `session/cancel` → `stopReason: cancelled` | **Adopt pattern (investigate first)** | Directly addresses D27 (Kilo cancellation blocked): an ACP-driven Kilo worker gives in-band cancel + `session/load` resume over stdio, with Job-Object kill as the fallback. Needs a bounded real-provider probe on the installed Kilo 7.8.40 before any decision (not done here). |
| Cancel = protocol cancel → bounded wait → retire runtime (tree kill) | **Adopt pattern** | Matches D34; T3 shows the timeout-then-kill sequencing and "gate cancel on turn-started" rule. NEXUS's Job Object ownership is stronger than T3's taskkill on Windows — keep it. |
| Capability-declared adapters ("orchestration reads capabilities, never provider names"; never emulate permission modes; startup phase only from real signals) | **Adopt pattern** | Fits NEXUS's principal/worker routing as more harnesses are added. |
| pid + start-time ownership records with atomic `.pending`→rename, never infer ownership from argv | **Already aligned** | NEXUS uses `<pid> <creation time>` in lock/pid files; T3 confirms the approach. |
| Transactional outbox: events + projections + receipts + effects in one SQLite transaction; ack = intent committed | **Adopt pattern** | Strengthens NEXUS's SQLite authority (D35) and command inbox semantics. |
| Replay fixtures recorded from real providers through the real orchestrator | **Adopt pattern** | Complements the stub-worker test rule (CLAUDE.md) without calling real providers in tests. |
| Portable handoff with explicit token budget for cross-harness switching | **Defer** | Useful if NEXUS lets the owner move a task between Claude and Kilo; not current scope. |
| Generic ACP client for "any agent" via registry download | **Defer** | Auto-downloading third-party binaries conflicts with NEXUS's privacy guard/owner-authorization posture; a pinned local ACP command is the safer subset. |
| Remote/mobile (relay, DPoP, scoped per-RPC auth) | **Defer** | NEXUS is loopback-only; if remote access is ever added, copy the model: environment-issued scoped sessions, tickets for sockets, per-RPC scope check, relay never in data path. |
| Codex ChatGPT OAuth, multi-account instances | **Reject (for now)** | No Codex in NEXUS; billed-route rules (D14) apply. |
| Using the Claude Agent SDK with subscription login | **Reject** | Anthropic's SDK note restricts third-party offering of claude.ai login; NEXUS's current owner-run `claude` CLI usage is the cleaner position. |

## Open questions
- Does Kilo 7.8.40 (NEXUS's installed version) honour ACP `session/cancel` and `session/load` on Windows, and are its ACP session ids the same sessions `kilo export` sees? Requires an owner-authorized bounded probe; not tested.
- Which ACP `protocolVersion` Kilo and opencode advertise (1 or 2) — not checked in their source.
- T3 pins ACP schema v1.21.0 / v2.0.0-alpha.3 while upstream is v1.35.0 / v2.0.0-beta.4; impact on compatibility not assessed.
- Whether Anthropic has approved T3 Code's use of subscription login via the Agent SDK — no public evidence found; FAQ "won't get banned" is a vendor claim.
- Registry licence field for `claude-acp` ("proprietary") contradicts the GitHub repo's Apache-2.0; `codex-acp` licence unresolved (NOASSERTION).
- How T3 handles orphaned agents after a server crash on Windows (no ownership records there) — appears unhandled; not confirmed by running.
- Hosted docs site content beyond the overview was not compared line-by-line with repo `docs/user/` (assumed identical source).
