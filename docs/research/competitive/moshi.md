# Moshi (getmoshi.app) — competitive research

Research date: **2026-12-04**. Labels: **[verified-source]** code/spec read at the cited revision ·
**[verified-docs]** official docs · **[claim]** marketing / competitor comparison · **[inferred]** own reasoning.

## Identity & sources

| Item | Value |
|---|---|
| Product | Moshi — SSH/Mosh/ET terminal for phones and a thin native desktop client for supervising coding agents; companion host daemon `moshi-hook` |
| Official URLs | https://getmoshi.app/ · https://getmoshi.app/compare/t3-code · https://getmoshi.app/desktop · https://getmoshi.app/docs/install-moshi-hook · /docs/hooks · /docs/security-sync · /docs/e2ee · /articles/moshi-vs-ade |
| App / hook source | **Closed source.** `moshi-hook` is a single Go binary distributed from `cdn.getmoshi.app` [verified-docs]. Tap `github.com/rjyo/homebrew-moshi` @ `d0550b67eaa310957308863214f74c5681e7cce9` ships **binary-only** formula `Formula/moshi-hook.rb` v0.4.73, no licence field, `service do run [moshi-hook, "serve"]; keep_alive true` [verified-source] |
| Related open components (same author, rjyo) | `rjyo/osewa` — "Persistent remote terminals over QUIC and TLS WebSocket, built on libghostty-vt (Rust)", **Apache-2.0**, HEAD `07c856c0511696181a39787b2b7e2211003e931c`, "experimental transport in Moshi" [verified-docs README]. Other rjyo repos (moshi-skill, moshi-sandbox) have **no licence** [verified-docs GitHub API] |
| Persistence layer it relies on | tmux (ISC), Zellij (MIT), **Herdr** — `ogulcancelik/herdr`, **Apache-2.0**, Rust, HEAD `e8d7d9705a7a2c89cef4dd42079379f05685af87` [verified-docs GitHub API]; mosh (GPL-3.0), Eternal Terminal (Apache-2.0), OpenSSH |
| Licence | Proprietary app; free tier + "Pro" subscription [verified-docs home] |
| Platforms | iOS/iPadOS, Android; desktop native macOS (.dmg 18.4 MB), **Windows x86_64 installer (15.0 MB)**, Linux .deb; hosts: macOS, Linux, **WSL** ; moshi-hook "experimental Windows support" with "current-user logon entry (no elevation)" and unsigned PowerShell installer [verified-docs /desktop, /docs/install-moshi-hook]. /docs/hooks says nothing about native Windows hosts and points Windows users to WSL + OpenSSH [verified-docs] — the two pages are inconsistent |

## Summary

1. Moshi deliberately does **not** own agent processes: agents run inside tmux/Zellij/Herdr on the user's host; Moshi is a presentation layer that attaches over SSH/Mosh/ET.
2. Agent awareness comes from `moshi-hook`, a per-user daemon that installs hook configs into ~11 agents, receives events on a local socket, serves a loopback gateway (`127.0.0.1:24543`) and keeps a WebSocket to Moshi's servers for push + approvals.
3. Normalised, deliberately small event vocabulary: `approval_required`, `task_complete`, `session_started`, `tool_running`, `tool_finished` (throttled).
4. Approvals round-trip: blocking agent hook → daemon → WebSocket → phone → back to the blocked hook; optional E2EE with a host-held key distributed only over verified SSH.
5. For NEXUS the transferable ideas are the execution/presentation split (already partly true), the minimal event vocabulary for remote supervision, blocking-hook approvals, and "snapshot the screen, don't replay the backlog" reconnection — not tmux/mosh themselves.

## Architecture (verified)

- **Three layers** [verified-docs /compare/t3-code, /articles/moshi-vs-ade]: (1) execution: agent CLI in a multiplexer session on the host ("Moshi never owns the process"); (2) host companion `moshi-hook` (Go, launchd / systemd user service / Windows logon entry); (3) clients: native GPU-rendered desktop app "with no browser engine", mobile apps, or a browser UI via the `moshi` command. Desktop "binds exclusively to localhost"; remote reach is via user SSH only [verified-docs /desktop].
- **moshi-hook** [verified-docs /docs/install-moshi-hook, /docs/hooks]: installs hooks into `~/.claude/settings.json`, `~/.codex/hooks.json` (+config flag), `~/.config/opencode/plugins/moshi-hooks.ts`, `~/.cursor/hooks.json`, `~/.gemini/settings.json`, `~/.qwen/settings.json`, `~/.grok/hooks/…`, `~/.pi/agent/extensions/…`, Kimi/Hermes configs; "owns the local Unix socket agents post events to"; HTTP gateway `127.0.0.1:24543` used by diff viewer, browser preview and Chat View transcript streaming; WebSocket to Moshi servers. Multiplexer detection by env probing (`$TMUX_PANE`, `$ZELLIJ`, `$HERDR_ENV`).
- **Server role** [verified-docs /docs/security-sync, /docs/e2ee]: only hook events, approvals and usage transit Moshi servers; terminal, transcripts, diffs, files, previews and agent credentials stay on the direct host↔client path. With E2EE (default for new setups) servers still see event/session ids, agent name, event type/category, host id, IP and timing. Key lives on host, obtained by phone only over SSH, stored in Keychain (not iCloud); rotation with 7-day read-back or `rotate --revoke`.
- **Herdr** (the agent-oriented multiplexer Moshi integrates) [verified-docs herdr README + /docs/windows-beta]: Rust server/client; background server keeps terminals across client detach; socket API lets agents spawn panes, read output and wait on each other; pane state working/blocked/idle detected from foreground process + output patterns; after a machine restart "restores the saved layout" but "the original processes do not survive". On Windows: **ConPTY**, servers survive logout when started via Windows OpenSSH; unsupported: `herdr terminal attach`, Unix foreground process groups, fd handoff, live server handoff ("Unix-only").
- **osewa** [verified-docs README @ `07c856c`]: host daemon keeps each PTY in its own process with the real screen in libghostty-vt; reconnect sends a **full screen snapshot instead of replaying missed output**; QUIC (connection ids survive address change) raced against TLS 1.3 WebSocket (300 ms QUIC head start); input sequence-numbered and resent until acked; priority + credit flow control (control > terminals > exec > forwards); hosts Linux/macOS only.

## Capabilities by research area

- **Lightweight native clients** — desktop 15–18 MB download, ~52 MB installed, GPU-rendered, no bundled browser engine vs Electron T3 Code 237 MB [claim /compare/t3-code; sizes verified-docs /desktop].
- **Persistent agent execution** — delegated to the multiplexer; "Close Moshi and your agents keep running" [verified-docs]. Survival across *host reboot* is not provided by tmux; Herdr restores layout only [verified-docs herdr].
- **Separation of execution runtime from presentation** — core thesis: closed UI over open persistence layer gives operational independence ("attach to the same tmux or Herdr session" from any terminal) [claim, /articles/moshi-vs-ade]. Agent turn state, approvals and usage are a side channel (hooks), not scraped from the terminal [verified-docs].
- **Terminal multiplexing** — tmux, Zellij, Herdr pickers, panels, swipe-to-switch; Pro auto-reattach [verified-docs home]. Transports: SSH (free), Mosh and Eternal Terminal (Pro), osewa (experimental) [verified-docs].
- **Session recovery** — network/sleep/app-kill survival via Mosh/ET/osewa roaming + multiplexer reattach [verified-docs]. Screen-state resync (osewa) rather than backlog replay [verified-docs osewa].
- **SSH / remote access** — user-managed keys (iOS Keychain + biometrics), SSH agent forwarding with per-signature Allow, Tailscale guide, dev-server tunnelling over SSH with automatic port detection [verified-docs].
- **Mobile supervision** — push notifications, Live Activities, Apple Watch approvals, Chat View (agent TUI as conversation), diff viewer, browser preview, on-device dictation (Parakeet/Whisper/Apple or cloud), image paste into prompts, usage tracking [verified-docs home, /compare].
- **Agent portability** — 18+ agents via hooks; sessions remain plain multiplexer sessions independent of Moshi's existence [verified-docs + claim].

## Windows support
Client: native Windows desktop app [verified-docs]. Host side: WSL is the documented path; native Windows moshi-hook is "experimental", per-user logon entry, unsigned PowerShell installer [verified-docs]. The persistence substrate is Unix-centric: tmux/mosh/ET are Unix-only (on Windows only via WSL); Herdr runs natively via ConPTY but with Unix-only features missing; osewa hosts are Linux/macOS [verified-docs].

### Transfer to a Windows-first NEXUS runtime (no elevation, no Windows services)

| Moshi concept | Unix mechanism | Windows-native equivalent within NEXUS rules | Verdict |
|---|---|---|---|
| Agents outlive the client | tmux server | Detached runner (`DETACHED_PROCESS`, breakaway) already outlives UI and supervisor (ARCHITECTURE "Runner") | Already have it |
| Daemon autostart | launchd / systemd --user | Per-user logon entry (HKCU Run / Startup folder) or Task Scheduler user task — no elevation, not a service | Transferable (owner gate) |
| Local event socket | Unix domain socket | Named pipe (`\\.\pipe\…`, per-user ACL, no elevation) or AF_UNIX on Win10 1803+; NEXUS already uses loopback HTTP + SSE | Transferable; loopback HTTP sufficient |
| Interactive TTY persistence / attach | PTY + tmux | ConPTY (`CreatePseudoConsole`, user-mode, no elevation) held by a NEXUS-owned host process; attach = stream from that process | Transferable but NEXUS workers are headless (`--format json`), so not needed now |
| Roaming transport | mosh (UDP, GPL-3.0), ET, osewa QUIC | Not needed for local-first; remote access would require exposing a port or SSH server (Windows OpenSSH Server install needs admin) | Unix/remote-only — reject |
| Fd handoff / live server handoff | SCM_RIGHTS | Handle duplication needs `DuplicateHandle` into a target process — Herdr marks live handoff "Unix-only" | Reject; NEXUS uses D16 stop/start handover |
| Blocking-hook approvals | hook process waits on socket | Same pattern works on Windows (Claude PreToolUse hook already used by privacy guard) | Transferable |

## Licence & reuse assessment
- Moshi app, moshi-hook: proprietary, binary-only — **pattern only**.
- osewa and Herdr: **Apache-2.0** — code adaptable with attribution and NOTICE; Rust, so practically pattern reuse for a Python/TS codebase.
- mosh: GPL-3.0 — **no code reuse**.
- moshi-skill, moshi-sandbox: no licence — **no reuse**.

## Relevance to NEXUS

| Idea | Decision | Reason |
|---|---|---|
| Execution runtime independent of presentation (UI attach/detach, agents keep running) | **Adopt pattern (already largely present)** | NEXUS supervisor + detached runners + loopback API already separate execution from the Tauri app; make it an explicit invariant with a test (app closed ⇒ runs continue; open "IDE-closed qualification" item). |
| Minimal normalised supervision vocabulary (`approval_required`, `task_complete`, `session_started`, `tool_running/finished` throttled) | **Adopt pattern** | A compact "attention" projection over NEXUS's richer event store for notifications / drawer badges; throttling tool events matches SSE load concerns. |
| Blocking-hook approval round-trip | **Implement independently (defer)** | NEXUS's owner-command inbox is asynchronous; a synchronous approval path (PreToolUse hook waits on supervisor decision with timeout) is feasible on Windows, but would need an owner decision on which actions require approval. |
| Snapshot-not-replay on reconnect | **Adopt pattern** | For the desktop's SSE stream: on reconnect send current state snapshot + `seq` watermark instead of replaying the whole backlog (fits monotonic `seq`, D35). |
| Hook install into many agents' configs | **Adapt pattern** | Same need as atrium; NEXUS only needs Claude + Kilo (OpenCode plugin shape). |
| E2EE with host-held key exchanged over a trusted channel | **Defer** | Only relevant if NEXUS ever relays to a phone; local-first now. |
| tmux/Zellij/Herdr as persistence layer | **Reject** | Unix-centric; NEXUS workers are non-interactive; Herdr's Windows build lacks attach. |
| Mosh/ET/osewa roaming transports, mobile apps | **Reject / defer** | Remote and mobile out of scope; inbound access on a managed workstation is not authorised (D11). |
| Thin native client (no browser engine) | **Reject** | NEXUS chose Tauri 2/WebView2 (D23, D31); WebView2 is system-provided so footprint is already small. |

## Open questions
- Native Windows host support for moshi-hook: /docs/install-moshi-hook says experimental, /docs/hooks implies WSL only — unresolved.
- What transport the "local Unix socket" uses on native Windows (named pipe vs AF_UNIX) — undocumented, binary closed.
- How approval timeouts/defaults are handled when the phone does not answer — not documented.
- moshi-hook source and licence — not published (only CDN binaries).
