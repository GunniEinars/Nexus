# bb (getbb.app, get-bb/bb): competitive research

Research date: **2026-12-04**. Labels: **[verified-source]** means code or spec read at the cited revision.
**[verified-docs]** means official docs. **[claim]** means marketing or third-party material. **[inferred]** means our own reasoning.
All `file` citations are paths in `get-bb/bb` at the revision below.

## Identity & sources

| Item | Value |
|---|---|
| Product | **bb**: "The agent IDE that builds itself". It is a programmable, local-first workspace where coding agents (Claude Code, Codex, Pi, OpenCode/ACP, Grok Build, Antigravity …) run in *threads* |
| Official URLs | https://getbb.app · plugin guide https://getbb.app/plugin-guide · npm `bb-app` |
| Repository | https://github.com/get-bb/bb (the API reports `ymichael/bb` as **301 → get-bb/bb**, the original owner's path) |
| Inspected revision | `main` @ **`5a584e0ad89c0b5006b2fdb1436f5a4ad1745d61`** (2026-12-04T15:12:03-08:00). The latest release in the changelog is **0.51.0**, and the desktop tag `desktop-v0.51.0` is `2f766f5` |
| Licence | **MIT** (`LICENSE`, © 2026 Michael Yong) [verified-source]. The security contact is `support@terragonlabs.com` (`SECURITY.md`), so the company appears to be Terragon Labs [inferred] |
| Notable deps | Server: `hono` 4, `better-sqlite3` 12.11.1, `drizzle-orm`, `ws` (`apps/server/package.json`). Desktop: **Electron 44.10.2** (`apps/desktop/package.json`). PTY: `node-pty`, `@parcel/watcher`. Workflow sandbox: QuickJS WASM + Ajv. Browser runtime: `dev-browser@1.0.0-rc.4` (MIT, Sawyer Hood, `plugins/browser-automation/DEVBROWSER-LICENSE`) [verified-source] |
| Platforms | macOS arm64 is the primary target. Linux x64 AppImage and **Windows x64 installer are "alpha"**. WSL2 is supported. Native Windows **requires Git for Windows** (bash for setup/teardown scripts). UNC paths are refused, and "the server cannot be moved to a Windows machine" (`docs/platform-support.md`, `README.md`) [verified-source] |
| Telemetry | On by default in production runs (anonymous counts). Opt out with `BB_TELEMETRY=false` (`README.md`) [verified-source] |

### Identity resolution (how "bb" was pinned down)
- Accepted: **get-bb/bb**. Several sources independently place it among the T3 Code / Orca cohort. openalternative.co has `compare/bb/vs/t3-code` [claim]. superset.sh has "Superset vs bb (2026)" [claim]. flaviocopes.com has "bb: an IDE where your coding agents work together" [claim]. The repo itself ships a **`plugins/conductor`** layout that imitates Conductor [verified-source]. These match the brief's description: local-first orchestration, plugins, CLI + HTTP API, prompt-driven customization.
- Rejected: **Babashka `bb`**, a Clojure scripting runtime. It is not agent orchestration.
- Rejected: **Datahazed/bb**. It is an archived fork of the same repo (0 stars, last push 2026-09-20, GitHub API).
- Rejected: **"bb CLI" skill on typingmind.com (davidondrej)**. It is a third-party skill listing, not the product. Its contents were not verified.
- Rejected: Bitbucket "bb" CLIs, because of no relevance to agent orchestration.
- `ymichael/bb` is the same project (API 301 redirect).

## Summary
1. bb is a TypeScript monorepo with three processes: a **server** (Hono HTTP + WebSocket, SQLite/Drizzle), a per-machine **host daemon** (PTY, provider runtimes, workspaces), and thin clients (web, Electron desktop, Expo mobile, CLI).
2. The **CLI is first-class**. AGENTS.md mandates that "every end-user feature must also be usable through the SDK and `bb` CLI". Agents drive bb through the same CLI: threads spawn threads, `bb thread tell`.
3. Most features are **plugins**: worktree environments, Git/GitHub, memory, automations, workflows, browser automation, and even provider bridges. Each plugin has `server` / `host` / `app` parts against `@get-bb/plugin-sdk`.
4. The **Workflows** plugin runs agent-authored JavaScript in **QuickJS** with no fs/shell/net/clock. `agent()` calls fan out to hidden worker threads. Runs are durable via SHA-256-keyed replay of successful calls.
5. Security model: the loopback HTTP API is **unauthenticated by design** (`SECURITY.md`). Plugins are trusted code. Windows support is alpha.

## Architecture (verified)
- **Server owns policy; daemon owns host primitives.** "Return raw host-local data from the daemon and assemble product behavior on the server" (`AGENTS.md`) [verified-source]. Default listener `127.0.0.1:38886`, optional `0.0.0.0` (`docs/configuration.md`). Routes are in `apps/server/src/routes/` (threads, projects, environments, terminals, plugins, queue, files, hosts) plus `apps/server/src/ws` [verified-source].
- **Thread lifecycle** is a persisted state machine that is the *only writer* of thread status (`apps/server/src/services/threads/lifecycle/machine.ts`). Diagrams are generated from code (`docs/lifecycle-diagrams.md`): pending/idle/starting/active/stopping/error, with supersession predicates such as `notArchived` and `notDeleted` [verified-source].
- **Provider bridge protocol v2** (`docs/provider-bridge-protocol.md`) is line-delimited JSON-RPC 2.0 over stdio. "The bridge knows the dialect, the runtime knows the timeline": bridges emit narrow semantic `thread/delta`s, and the runtime's delta assembler mints ids and owns ordering. Undecodable requests get `-32602` and are never dropped. Capabilities are "session-behavior facts" reported by the implementing code. A **conformance kit** runs against every bridge in CI [verified-source].
- **Worktrees** (`docs/worktrees.md`): `git worktree add` on a fresh branch under `<BB_DATA_DIR>/plugins/environment-git-worktree/host-data/worktrees/<thread-id>/<repo>`.
  - Smart base-branch default: local branch if ahead or diverged, else `origin/<b>`. The new branch does not track upstream.
  - **`.worktreeinclude`** uses gitignore syntax. It copies untracked matches, never symlinks, never overwrites tracked files, and reports skips.
  - **`.bb-env-setup.sh`** runs with `env bash` in the new worktree, only for provider-owned paths (`ownsPath: true`). There is a teardown script before removal [verified-source].
- **Persistence**: `bb.db` plus per-plugin `data.db` (SQLite WAL, checkpoints managed off the hot path). Archived threads can move to cold storage (0.51.0) [verified-source `docs/configuration.md`, `CHANGELOG.md`].
- **Windows process trees**: `packages/process-utils/src/windows-process-tree.ts` shells out to `taskkill.exe`. Tests cover "unverified tree cleanup when taskkill fails" and deadline fallbacks. There is **no Job Object** [verified-source].

## Capabilities by research area
- **Local-first orchestration.** Single-machine local mode is the default. Remote machines enroll through a host daemon, and mobile uses "bb connect" (`docs/multiple-devices.md`). The vision says hosted features "should not replace the core product" (`docs/VISION.md`) [verified-source]. Agents can spawn and manage other agents via the CLI [verified-docs README].
- **Custom workflows.** `plugins/workflows` (opt-in, off by default) [verified-source `plugins/workflows/README.md`]:
  - The only author tool is `bb_workflow_run`. Scripts come from inline source, `scriptPath`, or `.bb/workflows/<name>.js`, confined to the workspace root; traversal, UNC, and >512 KiB are rejected.
  - Primitives: `agent()`, `pipeline()`, `parallel()`, `phase()`, and one level of child `workflow()`.
  - Structured worker output uses a *restricted* JSON-Schema subset (no regex, refs, or combinators; 64 KiB / 4,096-node limits), with 2 corrective retries.
  - Durability: on restart the script re-evaluates from the start. Successful calls replay by SHA-256 key until the first divergence, and the suffix runs live. Transient provider errors are retried twice, and retry counts persist.
  - Settings: `maxActiveRuns`, `maxConcurrentAgents`, `maxAgentCalls`, `totalRunTimeoutMs`, `retentionDays`.
- **Extensible plugins.** About 60 bundled plugins in `plugins/` [verified-source]. Each plugin can contribute server routes and RPC, a host-side worker (`bb.host`), React UI slots (`app.slots.experimental_*`), CLI commands, skills, and provider bridges.
  - Rule: "A plugin API that performs a core action must be the path core uses for that action" (`AGENTS.md`).
  - Marketplace with `bb-official.json` and a `bb-community` index [verified-source].
  - Plugins run as trusted code in server or host processes. There is no sandbox except Workflows' QuickJS [inferred from the plugin-sdk contract and SECURITY scope].
- **Agent-accessible interfaces.** Agent shells get `BB_CLI` injected, and the standalone `bb` launcher hands off to it (`docs/configuration.md` table) [verified-source]. A bundled `bb-guide` plugin ships `bb-cli` and `bb-plugin-authoring` skills, so agents learn the CLI and plugin API in-band [verified-source `plugins/bb-guide/skills/`].
- **CLI and HTTP APIs.**
  - `apps/cli/src/commands/` covers thread, project, environment, terminal, plugin, marketplace, provider, machine, server, settings, skill, theme, browser, diagnostics, and more [verified-source].
  - HTTP is Hono with typed routes (`packages/hono-typed-routes`, `packages/server-contract`). WebSocket push uses tag invalidation (`runs:<threadId>`), and clients re-read; there are no plugin polling timers [verified-source `plugins/workflows/README.md`].
  - **No authentication on loopback** (`SECURITY.md`) [verified-source].
- **Prompt-driven workflow customization.**
  - "Add integrations with a prompt: a Linear panel, a custom agent skill, or a Slack trigger" [claim, README/marketing].
  - Mechanically, `bb plugin new` scaffolds server/host/app/CLI/skill parts. The `bb-plugin-authoring` skill tells the agent to build, install, and reload [verified-source `plugins/browser-automation/README.md`, `plugins/bb-guide/skills/bb-plugin-authoring/SKILL.md`].
  - Workflows are agent-authored JS [verified-source].
- **Visual feedback (cross-reference to the survey).**
  - `plugins/agent-annotations` works only in the desktop Browser tab. A click yields the URL, CSS selector, text, attributes, size, key computed styles, and React component names via `__reactFiber$` (`page-script.ts`) [verified-source].
  - `plugins/browser-automation` pins `dev-browser@1.0.0-rc.4` with SHA-256 + npm provenance verification. "**Windows has no upstream artifact and is refused**" [verified-source README].
- **Conductor compatibility.** `plugins/conductor` reproduces Conductor's sidebar (workspace = all threads sharing one environment), tabs, Run button, and "Fork to new workspace". It still reads `.conductor/settings.toml` / `conductor.json` `scripts.run` [verified-source]. Conductor itself no longer reads those files (see conductor.md) [verified-docs].

## Windows support
- Native Windows host is **alpha**: installer or `npx bb-app` in PowerShell/CMD. It requires Git for Windows bash for env scripts. Terminals use pwsh 7, falling back to Windows PowerShell. UNC paths are refused, and paths are case-insensitive and normalized [verified-source `docs/platform-support.md`].
- Source development on native Windows is "best-effort". There is a `docs/windows-ci.md` [verified-source].
- Process-tree kill uses `taskkill` with deadline fallbacks, which is weaker than Job Objects [verified-source].
- Browser automation is **refused on Windows** [verified-source].
- Partial checkout: a `git clone` of this repo on Windows failed to check out many paths (11,535 entries reported deleted in `git status`). Files were read via `git show` [verified locally]. This suggests file names that are invalid on NTFS, or path-length issues, in the repo [inferred].

## Licence & reuse assessment
- MIT means code **can be adapted with attribution**. `dev-browser` is also MIT.
- Practical reuse is mostly **pattern reuse**. bb is TypeScript/Node with Hono/Drizzle, while NEXUS is a Python stdlib supervisor plus a Tauri UI. The things worth taking are contracts (protocol grammar, worktree include semantics, replay rules), not code.

## Relevance to NEXUS

| Item | Verdict | Reason |
|---|---|---|
| Provider-bridge split: "bridge knows dialect, runtime knows timeline", semantic deltas, never-drop JSON-RPC errors, conformance kit run against every bridge | **Adopt pattern** | Maps directly onto NEXUS normalising Claude Code and Kilo event streams. A conformance test-suite per provider adapter fits D26 (legitimate-path tests) |
| Workflow durability: re-evaluate the script and replay successful calls by content hash until first divergence | **Adopt pattern** (implement independently in Python) | Gives resumable principal plans after supervisor restart without re-running finished worker tasks. NEXUS already has an authoritative SQLite task store, so the key is (task spec hash, base commit) |
| `.worktreeinclude` (gitignore syntax, copy-not-symlink, never overwrite tracked, report skips) + setup/teardown scripts only for owned paths | **Adopt pattern** | The same file name and semantics are used by Claude Code desktop and Conductor, so it is a de-facto standard [verified-docs both]. Must pass through the NEXUS privacy guard before copying |
| Single persisted state machine as sole writer of task status, with diagrams generated from code | **Adopt pattern** | Strengthens NEXUS task-state integrity. Generated docs avoid drift |
| Restricted JSON-Schema subset for structured agent output (bounded size/depth, no regex/refs) | **Adopt pattern** | Safe validation of worker or principal structured results in stdlib Python |
| QuickJS sandbox for agent-authored orchestration scripts | **Defer** | No embedded JS runtime in a stdlib supervisor. The NEXUS principal plans declaratively via the task store |
| Unauthenticated loopback API ("by design") | **Reject** | Conflicts with the NEXUS strict privacy guard. Any local process could drive agents. Keep a token on the NEXUS loopback API |
| Plugin system with UI slots / marketplace | **Defer** | Large surface. NEXUS scope is a single operator. Revisit after the core loop is accepted |
| `taskkill`-based tree kill | **Reject** | NEXUS Job Object ownership is strictly stronger (verified by bb's own "unverified tree cleanup" test case) |
| Agent annotations (selector + styles + component stack) | **Adapt (pattern)** | See visual-feedback-survey.md. NEXUS can obtain the same over WebView2 CDP |

## Open questions
- Plugin trust boundary: are third-party plugins isolated in any way (worker threads, permissions)? This was not found in the read files. It needs the `plugin-sdk/src/backend-contract.ts` audit.
- The exact causes of the Windows checkout failure in the repo (which paths fail on NTFS).
- Whether the "Terragon Labs" email domain means a company owner. Not verified beyond `SECURITY.md`.
