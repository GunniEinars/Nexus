# atrium (getatrium.dev) — competitive research

Research date: **2026-12-04**. Labels: **[verified-source]** code/spec read at the cited revision ·
**[verified-docs]** official docs · **[claim]** marketing / competitor comparison · **[inferred]** own reasoning.

## Identity & sources

| Item | Value |
|---|---|
| Product | atrium — "native workspace for coding agents" (directors/staff delegation, rooms, panes) |
| Official URLs | https://getatrium.dev/ · https://getatrium.dev/vs/t3-code · https://getatrium.dev/docs · https://getatrium.dev/changelog |
| App repository | **Closed source** ("The app is closed for now" — vs/t3-code [verified-docs]). Public issue tracker only: https://github.com/jonnyasmar/atrium-issues |
| SDK repository | https://github.com/jonnyasmar/atrium-adapters (public, created 2026-03-31) |
| Inspected revision | atrium-adapters `main` @ `0128fff4aec29dcdcbb3229a8f44158c49e114bb` (2026-12-04T16:39:45Z, "release-0.390.0") |
| App version referenced | 0.390.0 (changelog, 2026-12-04); "463 releases since March 2026" [claim] |
| Licence | SDK: **MIT** (`LICENSE`, © 2026 Jonny Asmar) [verified-source]. App: proprietary, free during beta [verified-docs] |
| Notable dependency licences | Adapters need `bash` + `jq` (MIT) + POSIX utils; some helpers in Python (`extract_session.py`) [verified-source]. App stack per docs: Tauri (`tauri-plugin-updater`), Monaco (MIT), xterm.js (MIT), CEF (BSD-3) [verified-docs] |
| Platforms | macOS 12+ (Apple Silicon/Intel); **Windows 10/11 x64 native**, per-user `atrium_<v>_x64-setup.exe`, "without administrator rights", **requires Git for Windows** and WebView2; Linux only as SSH "location" (incl. WSL2); iPhone/iPad TestFlight [verified-docs: /docs/install-windows, home page] |

## Summary

1. Closed Tauri desktop app + a background daemon (`atriumd`) that owns PTYs, agent sessions and activity; the window attaches to it.
2. Open MIT "Adapter SDK": per-agent JSON manifest (`adapter.json`, `sdkVersion: 2`) + small bash scripts; 14 adapters incl. Claude Code and OpenCode.
3. Recovery = atomic JSON state files + dirty-bit heartbeat writer + SQLite + periodic **git-commit snapshots** of the data dir ("Vault"), plus resume-by-session-id through the adapter, and *adoption* of still-running daemon sessions.
4. Workspace = projects → wings → rooms (tabs) → mosaic binary split tree of panes (terminal, chat, Monaco editor + LSP, markdown, notepad, CEF browser, git, tasks, search, vault…).
5. Most transferable to NEXUS: the adapter-manifest contract, the canonical session-event schema, the `_atrium` write-envelope for PostToolUse, the "adopt, don't relaunch" rule, and git-snapshot state history.

## Architecture (verified)

- **Daemon + attached UI** [verified-docs /docs/concepts/daemon]: `atriumd` "owns sessions, terminals, and activity state, and the atrium window attaches to it". IPC: Unix domain sockets (macOS/Linux), **named pipes on Windows**. Every spawned shell gets `ATRIUM_DATA_DIR` and `ATRIUM_SOCKET`; docs warn never to infer the instance from a channel name. Setting "Keep agents running when atrium closes" (default on). "Start atrium at login": launchd per-instance on macOS, **per-user startup entries on Windows** (no service, no elevation). Remote locations run their own provisioned `atriumd` over SSH.
- **Crash consistency contract** [verified-docs]: "no corruption, explicitly not no loss". App-only crash keeps daemon PTYs/agents (scrollback keeps growing); daemon crash loses live execution, "interrupted runs are marked interrupted".
- **State layout** [verified-docs /docs/concepts/persistence]: `~/.atrium/state.json` (open projects, geometry); `workspaces/{id}/workspace.json` (rooms, mosaic tree, pane snapshots: cwd, session refs, editor view state, browser URL/history); scrollback stored separately; `config.json`; `tasks.db`, `review.db` (SQLite); `~/.atrium/.git/` snapshot history. Files 0600/dirs 0700 on Unix, ACLs on Windows.
- **Adapter runtime** [verified-source `README.md`, `adapters/*/adapter.json`, `schemas/`]: atrium invokes adapter scripts (stdin `/dev/null`, no shell profile, one JSON object on stdout, ≤3 s; `list_recent_sessions` ≤50 ms). On Windows all scripts run through **Git Bash** (`adapters/shared/windows-hook-command.sh`; install-windows doc: "adapters cannot launch without it").
- **Hook bridge** [verified-source `HOOK_ENVELOPE.md`, `adapters/claude-code/hooks.sh`]: adapters install hooks into the agent's own config (e.g. `~/.claude/settings.json`) whose command is `atrium hook emit <event> --adapter <name> --pane-id $ATRIUM_PANE_ID --json`; ownership recognised by marker `ATRIUM_HOOK_MARKER=atrium-runtime-hook` + regex for legacy shapes; a lock file (`~/.claude/.atrium-settings.lock`) serialises settings.json rewrites.
- Canonical event schema references the closed app's Rust enum `src-tauri/src/fts/extractors/canonical.rs` with a cross-repo drift test [verified-source `schemas/canonical-event.schema.json` description] — confirms a Rust/Tauri backend with full-text session search.

## Capabilities by research area

### Open adapter SDK (declarative agent integration manifests)
- **Manifest** `adapter.json` [verified-source `schemas/adapter.schema.json`, README]: required `sdkVersion`(2), `name` (`^[a-z0-9-]+$`), `displayName`, `description`, `accent`, `binary`, `version`, `methods`. Optional: `binaryDiscovery {commands[], wellKnownPaths[]}` (PATH walk then fallbacks; Claude adapter lists `~/.local/bin/claude.exe`, `~/AppData/Roaming/npm/claude.cmd`), `install {macos|linux|windows: {cmd, postInstallAuth}}`, `updateCommand`, `hooks` (event → `atrium://hooks/<adapter>/<event>` URI), `skillInstallPath`, `skillsDir`, `sessionExtractor {script, schemaVersion, supportsDepths: quick|standard|deep, usage{source, roots, rootEnv}}`, `sessionStore {layout: directoryPerCwd, root, rootEnv, cwdKey}`, `retention {fields, readScript, writeScript}`, `hookEnvelopes` (per-event native hook-output shape for context injection), `chatTransport`, `manifestSections`, `icon` (sanitised SVG ≤64 KB).
- **Methods** (`methods.<name>: {script}|{static}`) with JSON-Schema'd outputs in `schemas/methods/`: `build_launch_command` → `{"command": [argv…]}` (additionalProperties false), `build_resume_command <session_id> <flags_json>`, `list_recent_sessions` → `{sessions:[{id, name?, cwd, lastActive, sourcePath?, sourceMtimeNanos?}]}` ("directly resumable, top-level sessions" only; subagent children excluded), `hooks install|uninstall|status`, `check_update`, `statusline`, `launcher_options` (toggle/select/text), `continue_args`, `list_plugin_skills`, plus legacy v1 `detect_binary`, `detect_running`, `extract_session_id`, `check_auth` [verified-source].
- **Discrepancy**: docs page /docs/adapters/building says v2 "replaces [scripts] with declarative JSON, retaining only hooks.sh" [verified-docs]; the repository README and every shipped adapter still use `build_launch_command.sh`/`build_resume_command.sh`/`list_recent_sessions.sh` [verified-source]. The contract is *declarative manifest + script methods*, not purely declarative.
- **chatTransport** `kind ∈ {acp, claude-sdk, codex-app-server, pi-rpc, muse-msp}` with capability booleans (`resume, setModel, thinking, permissionCallback, commandDiscovery, planMode, contextUsage, imageInput, checkpointing, subagentEvents, steering, backgroundTasks, conversationRewind`) [verified-docs + `adapters/claude-code/adapter.json`]. Claude Code uses `claude-sdk` with `DISABLE_AUTOUPDATER=1` [verified-source].
- **Canonical session events** (JSONL from `extract_session.sh`): `session_start{session_id, adapter, cwd, started_at, title?}`, `prose{role, text, at}`, `tool_use{tool, input, at, id}`, `tool_result{tool, tool_use_id, text, at, is_error?}`, `session_end`, `usage{… cost_usd, subagent, agent_id, fork_of}`, `checkpoint{path, resume, complete, events, malformed, reset, error, unrecorded{reason,count}}`; additive (no `additionalProperties:false`) [verified-source `schemas/canonical-event.schema.json`].
- **Write envelope** `_atrium {writeKind: edit|multi-edit|write|patch, filePaths[], lineStart, lineEnd}` added by each adapter's `normalize-hook-payload.sh` to PostToolUse payloads; absent for non-write events; passthrough on normaliser failure [verified-source `HOOK_ENVELOPE.md`].
- OpenCode adapter exists (`adapters/opencode/`, plugin `plugin/atrium.js`) [verified-source]; **no Kilo adapter** (Kilo is an OpenCode fork — [inferred] the OpenCode adapter is the closest template).
- Tooling: `validate-adapter.sh`, `test-adapter.sh`, `check-schemas.py`, per-adapter `tests/` fixtures [verified-source].

### Persistent development rooms
Room = one screen of panes in a project with its own mosaic; internally `tab`/`TabSnapshot`; grouped into "wings" (default `main`); one active room per project; rooms of remote locations keep running on the owning daemon [verified-docs /docs/concepts/rooms]. "Initiatives" group work, questions and results across weeks [claim, home page].

### Workspace journaling
Three techniques [verified-docs persistence]: (1) dirty bit + heartbeat writer that skips unchanged state; (2) atomic temp-file + rename; (3) git snapshot history in `~/.atrium/.git/`, triggers: interval (default 30 min, 5 min–4 h/off), shutdown, pre-update, pre-restore, manual, events (project delete, settings reset, bulk deletes). Skippable triggers no-op when canonical state hash unchanged. SQLite copied via `VACUUM INTO` + JSON sidecars for readable diffs. Retention engine thins old snapshots. Restore shows a semantic diff (file-by-file JSON, row-by-row `tasks.db`) and commits a pre-restore snapshot first (restore is reversible); a shutdown gate prevents exit mid-snapshot. Snapshots exclude repositories, credentials, caches, scrollback. **Timeline** [verified-docs /docs/concepts/timeline]: agent turns, git commits/pushes per worktree, task and note events; backfilled from git log, task history and adapter transcripts with a per-project watermark; lifecycle churn filtered out.

### Recovery after interruption, crash or reboot (mechanism)
[verified-docs persistence + daemon] On launch: read `state.json` → load each `workspace.json` → rebuild mosaic → materialise panes lazily (only focused room mounts). Terminals **attach to a surviving daemon PTY or spawn fresh, replay scrollback** (xterm grid serialised as VT-escaped text; old formats silently discarded), then call the adapter resume path. **Adoption rule**: sessions the daemon still manages are re-subscribed and replayed, not relaunched ("preventing duplicate agents"). Failed resume surfaces an error rather than silently starting a fresh conversation. Unclean exit → **RestoreChooser** listing rooms/panes with running-process indicators (or auto-relaunch via setting). Slow startup → recovery screen ("stuck? reload"). After reboot the daemon is gone, so recovery is resume-by-session-id via `build_resume_command` [inferred from docs]. Not resumed: unsaved editor buffers (no buffer journal), in-flight foreground commands (Activity offers Replay), CEF cookies across engine upgrades. `atrium hq recover-chat` restores a director's chat (v0.359.0) [verified-docs changelog].

### Integrated editor + language server
Monaco; LSP "wired for common web languages (TypeScript, JSON, CSS, HTML) with per-server overrides" via `config.lspServers.<languageId>.command`; remote projects run LSP processes on the owning location [verified-docs /docs/panes/editor]. Narrow LSP coverage beyond web languages [verified-docs].

### Terminals
xterm.js with WebGL; ConPTY on Windows; default shell Git Bash, else PowerShell; split panes native (no tmux); scrollback survives quit and crash; panes "discoverable and writable from the `atrium` CLI" [verified-docs /docs/panes/terminal].

### Task cards
Tasks pane/board backed by `tasks.db`; filters by assignee and delegator (v0.361.0), "Hand off" to directors/sessions (v0.363.0), progress indicators (v0.384.0) [verified-docs changelog]. Card schema not public [could not verify].

### Notes
Notepad pane (persisted viewport, last keystrokes across switches v0.356.0), canvas notes rendered by `atrium note preview`, directors' "pinned notebook" (v0.354.0); syntheses (Brief/Update/Recap) land in the Notepad [verified-docs changelog, timeline].

### Browser integration
CEF Chromium pane on macOS and Windows; scriptable from the `atrium` CLI (DOM snapshot with element refs, click/fill/type/press/select, eval, wait, raw CDP); DevTools; passkeys; agent hands the browser to the user for login/CAPTCHA [verified-docs /docs/panes/browser; claim vs/t3-code].

### Voice workflows
"Local dictation" [claim, home page]; iPhone "Walk Mode" voice call with captions, per-director voices, vocabulary biasing to project/staff names (v0.346–0.372) [verified-docs changelog]. Engine/model not documented [could not verify].

### Flexible workspace arrangements
Mosaic = binary tree of horizontal/vertical splits, panes at leaves; drag/drop to edges/centres; lock/swap/equalise dividers; any non-browser pane can float as an overlay; vertical rooms sidebar or tab bar per project; whole tree serialised per room [verified-docs /docs/concepts/panes].

## Windows support
Native, per-user, no elevation [verified-docs]. Hard dependency on Git for Windows (bash) for every adapter call; named pipes for daemon IPC; ConPTY terminals; per-user startup entry for autostart; WebView2 for UI, CEF for browser pane. Adapter source contains explicit Windows workarounds: hook commands made of plain paths so PowerShell/cmd/Git Bash all parse them, `cygpath -ms` 8.3 short paths for paths with spaces [verified-source `adapters/shared/windows-hook-command.sh`].

## Licence & reuse assessment
- **Adapter SDK (MIT)**: schemas, manifest shape, `HOOK_ENVELOPE.md` contract, and Windows hook-command technique may be **adapted as code with attribution** (keep MIT notice). NEXUS is stdlib Python, so practically this is pattern/schema reuse, not script reuse (bash + jq dependency is unsuitable for NEXUS's no-Git-Bash-assumption workers).
- **App (proprietary)**: everything about rooms, journaling, recovery, browser is **pattern only**, from docs.

## Relevance to NEXUS

| Idea | Decision | Reason |
|---|---|---|
| Declarative provider manifest (binary discovery, launch/resume argv templates, session store layout, capabilities flags) | **Adopt pattern** | NEXUS has two hard-coded providers (Claude, Kilo) in normalizers/runner; a manifest with `capabilities` (resume, cancel, steering…) maps directly onto PROVIDER_CAPABILITIES and makes provider facts data, testable. Implement in Python/JSON, no bash methods. |
| Canonical session-event schema + `checkpoint{complete, malformed, unrecorded}` | **Adopt pattern** | Matches D20/D39 (event contract, re-derivation). `checkpoint` with explicit malformed/unrecorded counts is a good integrity signal for `dcc store check`. |
| `_atrium` write envelope (writeKind + filePaths) | **Adopt pattern** | Gives NEXUS a provider-neutral "which files did the worker write" signal for write-scope enforcement (D25) and inspector diffs, independent of tool names. |
| "Adopt, don't relaunch" + "failed resume errors, never silently starts fresh" | **Adopt pattern** | Same invariant as NEXUS's exact session continuation; worth stating as a tested rule for supervisor restart (D12/D16 handover). |
| Git-commit snapshots of state with `VACUUM INTO`, pre-restore snapshot, semantic restore diff | **Implement independently (defer)** | NEXUS already has SQLite authority; periodic `VACUUM INTO` backups + pre-promotion snapshot are cheap and stdlib-only. Full Vault UI deferred. |
| Dirty-bit heartbeat + atomic rename for UI layout state | **Adopt pattern** (desktop) | For persisting desktop layout/drafts; stdlib/Tauri trivial. |
| Daemon owning PTYs, window attaches; named pipes on Windows | **Reject for now** | NEXUS workers are headless (no PTY); supervisor already outlives the UI. Revisit only if interactive terminals are added. |
| Hook install into agent configs with ownership marker + lock | **Adopt pattern** | NEXUS installs Claude PreToolUse hook/Kilo plugin (privacy guard); marker regex + settings lock avoids clobbering user hooks. |
| Monaco/LSP, CEF browser, voice, mosaic panes, directors/staff UI | **Defer** | Product-surface features; out of current milestone. CEF adds ~heavy footprint; NEXUS native.py already supports CDP for app validation. |
| Bash/jq adapter runtime via Git Bash on Windows | **Reject** | Adds Git Bash path/quoting fragility NEXUS already fights (CLAUDE.md note on argument rewriting). |

## Open questions
- Task-card data model and `tasks.db` schema (closed app) — not verifiable.
- Voice engine (local model?) — undocumented.
- Whether `atriumd` on Windows survives logoff/reboot (only "per-user startup entries" documented).
- Docs vs source disagreement on script-free v2 adapters: which the shipping app actually requires.
- Telemetry defaults ("telemetry" key in `config.json` mentioned) not examined.
