# Orca: what NEXUS can reuse

Read-only study of `research-sources/orca/` at commit `4717e18fea1cf4d745d7a015728a66132c3d861b` (2026-12-11).
MIT: `LICENSE:1,3,5-12` ("MIT License"; "Lovecast Inc."; permission notice). No build or run. Sizes are
files/bytes measured with `Get-ChildItem` for the named directory. Orca paths are relative to `research-sources/orca/`;
NEXUS paths are relative to this repository. **CHECKED** = seen in the cited file or measured; **NOT CHECKED** =
inference/estimate.

## 1. Agent and worktree panes — reimplement

Orca keeps one `WorkspaceLayout` per worktree (`src/shared/workspace-layout/workspace-layout-model.ts:102-118`), with
tab kinds terminal/editor/diff/agent-session/browser (`src/shared/workspace-layout/tab-groups/tab-types.ts:19-29`) in a
binary split tree (`tab-types.ts:5-17`). A terminal tab has `viewMode: 'terminal'|'chat'` and `agentSessionAgent`
(`workspace-layout-model.ts:32-34`); leaves hold `ptyId`, `ptyGeneration` and resume state (`:87-100`). The pane wrapper
is 7 lines (`src/renderer/src/components/terminal-pane/TerminalPane.tsx:1-7`). Worktrees use
`git worktree add --no-track -b <branch> <path> <base>` (`src/main/git/worktrees/creation/worktree-add.ts:237-267`) plus a
preparation pool (`src/main/workspaces/creation/preparation/worktree-create-preparation-pool.ts`, 10,196 B). The layout
directory is 170 files/846,605 B; `src/main/git/worktrees` 89 files/527,772 B. **CHECKED** (measured).

The model imports 12 Orca modules (`workspace-layout-model.ts:3-14`) and the UI is bound to Orca's Electron store.
NEXUS already creates out-of-repo worktrees (`src/command_center/dcc.py:11`; `src/command_center/orch.py:1795-1810`)
and already has terminal/review panes (`apps/desktop/src/terminal/TerminalView.tsx:25-32`;
`apps/desktop/src/review2/ReviewPanel.tsx:7-8`). Borrow the split-tree/tab-kind shape only. **NOT CHECKED** (judgment).

## 2. Live agent status — reimplement detection, borrow the model

Two channels feed one store: per-agent hooks POST to a loopback hook server, and OSC 7501 is read from PTY output
(`src/main/agent-hooks/README.md:3-9`). Hooks win, OSC fills gaps (`README.md:11-21`); the OSC program-status facet
never decides state (`:23-27`). States are `working|blocked|waiting|done`
(`src/shared/agent-status/contracts/agent-status-types.ts:31`). The hook server is Node `http`
(`src/main/agent-hooks/server/server-lifecycle.ts:5,210`), bound to `127.0.0.1` on an ephemeral port
(`src/shared/agent-hook-listener/transport/agent-hook-startup.ts:78`; `server-lifecycle.ts:212-219`). Rows carry
provenance `hook|osc|title|process|launch|orchestration|structured` plus an authority revision/incarnation
(`src/shared/agent-status/contracts/agent-status-observation.ts:7-23,28-40`). Sizes: `src/main/agent-hooks`
238 files/1,279,049 B; `src/shared/agent-status` 200 files/726,578 B. **CHECKED**.

Detection needs installed hooks and PTY bytes, but NEXUS workers are headless and report completion through the done
file (`AGENTS.md:40`). The useful borrow is the four-state vocabulary and provenance/ordering. If a TS live-event store
is added, the only safe copies are `agent-status-observation.ts` (130 lines/6,050 B) and
`src/shared/identifiers/non-secure-context-uuid.ts` (31 lines/1,371 B), both pure; optional, not required.
**CHECKED** (files/deps); **NOT CHECKED** (judgment).

## 3. Diff review with inline comments — reuse the model/formatter

`DiffComment` holds `filePath`, `selectedText`, `startLine`, `lineNumber`, `body`, `sentAt`, `scope`, `diffIdentity`
and `side` (`src/shared/file-review/diff-comment-types.ts:23-43`). The formatter escapes quotes/newlines and prints
`Scope: file`, `Line: N` or `Lines: a-b`, joining notes with blank lines
(`src/shared/file-review/diff-comments-format.ts:8-40`). Both files have no runtime dependency (only a type import in
the formatter, `:1`). Notes persist on worktree metadata (`src/shared/worktree/types.ts:167`;
`src/main/ipc/worktrees/metadata/worktree-metadata-merge.ts:122`). The viewer is Monaco
(`src/renderer/src/components/editor/diff/monaco-view/DiffViewer.tsx:4-5`) and reads Orca's store (`:70-86`). Delivery
formats (`src/renderer/src/components/editor/diff/review/DiffNotesSendMenu.tsx:6,66-100`), hands the prompt to an agent
(`src/renderer/src/components/editor/review-note-delivery/ReviewNotesSendMenuContent.tsx:240`), then bracketed-pastes
into the PTY after readiness (`src/renderer/src/lib/agent-session/messaging/terminal/active-agent-note-send-delivery.ts:3-8`;
`src/renderer/src/lib/agent-session/messaging/paste/agent-paste-draft.ts:9-12,21,28-29`).
Sizes: `src/shared/file-review` 5 files/10,507 B; `diff-comments` 18 files/97,410 B; `monaco-view` 17 files/54,030 B.
**CHECKED** (measured).

**Copy** `diff-comment-types.ts` (44 lines/1,289 B) and `diff-comments-format.ts` (40 lines/1,409 B) with the MIT
notice, adapting field names. Add `startLine` ranges, `selectedText` excerpts and `sentAt` clearing to NEXUS's
`ReviewNote` (`apps/desktop/src/review/notes.ts:11-18`). Do not copy the Monaco viewer, store or PTY paste: NEXUS
already renders diffs (`apps/desktop/src/review2/ReviewPanel.tsx:7-8`) and sends one owner message
(`apps/desktop/src/review/DiffView.tsx:225-226`). **CHECKED** (files); **NOT CHECKED** (adaptation estimate).

## 4. Embedded terminal — reimplement, keep NEXUS's

Orca uses xterm `6.1.0-beta` (`package.json:317`) with `allowProposedApi`, kitty keyboard and a desktop scrollback
default (`src/renderer/src/lib/pane-manager/pane-terminal-options.ts:46-82`); rendering adds a large WebGL stack
(`src/renderer/src/lib/pane-manager/terminal-rendering/pane-webgl-renderer.ts:1-39`). PTYs are Node `node-pty`
(`package.json:251`; `src/main/daemon/pty-subprocess/native-pty-spawn.ts:7`) in a daemon with Windows job objects
(`native-pty-spawn.ts:15,74-76`). Sizes: `terminal-pane` 892 files/3,835,514 B; `pane-manager` 153 files/646,519 B;
`src/main/daemon` 582 files/3,018,631 B. **CHECKED** (measured).

NEXUS already uses xterm 6.0 + fit with `windowsPty: conpty` and 5,000 rows (`apps/desktop/src/terminal/xterm.ts:11-23`)
over its Python API (`apps/desktop/src/terminal/TerminalView.tsx:25-32`). Copying `node-pty` adds a Node sidecar and
violates the stdlib-Python rule (`AGENTS.md:39`; `docs/research/terminal.md:152-154`). Borrow option-level UX only
(kitty keyboard, scrollback, renderer fallback), not the daemon or Electron IPC. **CHECKED** (facts); **NOT CHECKED**
(verdict).

## 5. Mobile/thin viewer — reimplement, keep NEXUS's PWA

Orca Mobile is React Native/Expo (Expo `~58`, RN `0.88.1`, xterm webview, libsodium;
`mobile/package.json:35,39,72,74,80`), 4,222 files/31,110,791 B. The desktop is the server: the phone connects to the
desktop WebSocket RPC on port 6768 (`mobile/README.md:3-8`); phone methods are a routing allowlist including `agent.*`
and `git.diff` (`src/main/runtime/rpc/server/runtime-rpc-mobile-method-allowlist.ts:1-4`;
`runtime-rpc-mobile-method-routing.ts:26-33,141-143`). Pairing uses `orca://pair?code=...`
(`src/shared/remote-runtime/pairing/pairing.ts:18-19,40-43`); frames use a NaCl box
(`src/shared/remote-runtime/e2ee/node/e2ee-crypto.ts:1-15`). The relay is hosted (`cloud/README.md:3-9`, MIT-covered
`:13-14`). **CHECKED**.

NEXUS already ships a PWA (`apps/desktop/public/manifest.webmanifest:1-12`) and an HMAC-signed device client
(`apps/desktop/src/mobile/client.ts:1-5`). Do not copy Expo/RN (native modules; 31 MB source) and do not adopt the
hosted relay: project data should stay on the trusted route (`docs/research/ORCA_COMPANION.md:19,91`). Borrow pairing-key
and E2EE ideas only if a non-Tailscale route is approved, reimplemented with WebCrypto/Python. **CHECKED** (facts);
**NOT CHECKED** (verdict).

## Conflicts

- **Electron.** Orca pins Electron `45.6.1` (`package.json:327`) with main/renderer/preload; the status hook server is
  Node `http` (`server-lifecycle.ts:5`), so status code is main-process-only. **CHECKED**.
- **node-pty.** `node-pty` (`package.json:251`) is a Node native addon (`native-pty-spawn.ts:7`); NEXUS keeps a stdlib
  Python API and rejected it (`AGENTS.md:39`; `docs/research/terminal.md:152-154`). **CHECKED**.
- **Node backend.** Orca's persistence, RPC and Expo client assume a Node host; NEXUS is Tauri
  (`apps/desktop/package.json:17`) plus Python/SQLite (`AGENTS.md:39`). **CHECKED**.
- **Web-compatible, still coupled.** React 19/Monaco/xterm run in a webview, but Orca components read its store/IPC
  (`DiffViewer.tsx:6,70-82`), so only pure modules are safe copies. **CHECKED** (imports); **NOT CHECKED**
  (generalization).

## Ranked by value for NEXUS vs effort

Estimated ranking of the findings above (all **NOT CHECKED**):

1. **Diff comment model + formatter** — high / very low: copy ~2.7 KB, no deps, fits NEXUS's line-note flow.
2. **Four-state status vocabulary + provenance** — medium-high / low: borrow the model; optional ~7.4 KB copy.
3. **Terminal option UX** — medium / low: flags only on the existing xterm.
4. **Split-tree layout/tab-kind model** — medium / medium: reimplement a small model, not the 170-file directory.
5. **Mobile pairing/E2EE patterns** — medium / high: only for an approved remote route; never the hosted relay.
6. **Wholesale Orca panes/status/terminal/mobile code** — low / very high: Electron, node-pty and Expo make it a port.
