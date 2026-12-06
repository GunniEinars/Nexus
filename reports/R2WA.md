# R2WA — WS5 integrated terminal: research and design

Status: **AWAITING_REVIEW**. Docs-only task; no code or dependency was changed.

## What changed

- `docs/research/terminal.md` (new): the research and design note. It covers the Rust PTY options
  (`conpty`, `portable-pty`, `winpty-rs` and rejected alternatives), the xterm.js renderer and addon options,
  the binding owner-only security model, the exact proposed Tauri command surface, and the qualification plan.
- `reports/R2WA.md` (this file).

No other file was modified. `Cargo.toml`, `Cargo.lock`, `package.json`, `package-lock.json`, `apps/desktop/src-tauri/`,
`src/command_center/`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md` and `docs/CURRENT_STATE.md` are untouched.

## Recommendation (summary)

- **PTY: `conpty = "=0.7.0"`.** It is a small Windows-only ConPTY wrapper: 713 lines, one normal runtime dependency
  (`windows 0.54`), no build script, no NuGet, no `conpty.dll` sideload, and `CreatePseudoConsole` flags `0`. That
  avoids two concrete Windows hazards found in `portable-pty 0.9.0`: the hard-coded `PSEUDOCONSOLE_INHERIT_CURSOR`
  DSR stall and the `conpty.dll` DLL-search risk. The cost is a stale release (2024-09-23); the note makes the pin
  and qualification plan the condition of approval.
- **Fallback: `portable-pty = "=0.9.0"` only with mitigations.** It is actively maintained and widely used, but its
  Windows backend needs an explicit `ESC[6n` responder, a writer kept open until reader EOF, and DLL-search
  hardening. It is not approved as-is.
- **Rejected: `winpty-rs 1.0.8`.** Its build script requires `nuget.exe`, the ConPTY NuGet package and MSVC import
  libraries (`conpty.lib`, `winpty.lib`), which conflicts with the GNU/no-MSVC host (D23); the crate is 8.3 MB.
- **Renderer: `@xterm/xterm 6.0.0` + `@xterm/addon-fit 0.11.0`.** Both MIT, zero runtime dependencies, no current
  advisories. Use the DOM renderer. Reject `addon-attach` (WebSocket), `addon-web-links` (direct URL opening),
  `addon-clipboard` (OSC 52), `addon-image`, `addon-serialize`, `addon-ligatures`, `addon-canvas`, `addon-web-fonts`
  and `addon-unicode-graphemes`.
- **Security model.** Owner-only, never an agent tool; no MCP/CLI/API/gateway entry point; PTY and shell live in the
  Tauri process; no HTTP/WebSocket/named-pipe bridge; IDs (never paths) from the webview, resolved through the
  existing read-only API and validated by exact canonical equality with the project `repo` or task `worktree`;
  fixed absolute Windows PowerShell 5.1 with `-NoLogo -NoProfile`; allowlisted environment with no `DCC_*`,
  `ADCC_*`, provider keys or tokens; Medium integrity, explicitly labelled "not a sandbox"; no terminal content in
  DCC events, logs, store or audit; bounded output/input/resize with backpressure; no persistence.
- **Approval gate.** `ClosePseudoConsole` is the only mechanism that meets "closes with the window" (Microsoft
  documents that it sends `CTRL_CLOSE_EVENT` and terminates attached clients). Because AGENTS rule 1 names only the
  supervisor's D34 cancellation, the implementation needs a new narrow DECISIONS entry/owner approval before it
  ships. This is stated in the note and is the main open decision.

## Decisions made alone and why

1. **`conpty 0.7.0` over `portable-pty 0.9.0`.** The upstream issue #7025 root-cause comment and the
   `portable-pty` Windows source show the DSR stall and the `conpty.dll` sideload concretely; `conpty` avoids both
   by construction. The stale release is accepted only with an exact pin and the §8 qualification.
2. **Windows PowerShell 5.1, absolute path, no profile.** Guaranteed on Windows 11, deterministic, and no profile
   code at startup. A `pwsh`/profile option is a later owner decision.
3. **Environment allowlist, not a denylist.** New secrets are absent by default; `PSModulePath` is system-only.
4. **IDs only, never a path.** The webview may already receive `worktree` in the snapshot, but the terminal command
   ignores it and re-resolves from the API; exact canonical equality plus `.git` and a system-directory denylist.
5. **Only the fit addon and the DOM renderer.** Every other addon adds a bridge, navigation, clipboard, image
   parsing, persistence, install-time downloads, or an incompatible peer range.
6. **Inert OSC 8 and no OSC 52.** xterm's built-in link handler is neutralised; the clipboard addon/option is not
   loaded.
7. **UTF-8 strings over Tauri IPC, not base64.** Microsoft documents ConPTY streams as UTF-8; a 3-byte carry
   prevents split-character corruption.
8. **Backpressure, not loss.** A bounded queue blocks the reader/child; a terminal must not silently drop bytes.
9. **Four sessions, no persistence.** Bounds memory and matches "no transcript".
10. **Teardown is gated.** I did not assume permission to terminate the PTY's clients; the note records the exact
    approval needed.

## Commands run and results

No test command was run: this is a docs-only task and no Python/code changed. Per the task rules, `python -m pytest`
is not applicable.

| Command | Result |
|---|---|
| `git diff --check` | exit 0, no output (no whitespace errors) |
| `grep -c '^| S[0-9][0-9]* |' docs/research/terminal.md` | `56` source rows |
| `grep -o '\[S[0-9][0-9]*\]' docs/research/terminal.md \| sort -u \| wc -l` | `56` distinct cited source IDs |
| `wc -l docs/research/terminal.md` | `758` lines |
| `git status --short` (before staging) | `?? docs/research/terminal.md`, `?? reports/R2WA.md` |

Web research used the search and fetch tools. The exact 56 source URLs/versions are in
`docs/research/terminal.md` §11 (48 external URLs, S1–S48, plus 8 repository sources, S49–S56), all accessed
2026-12-06. No build probe was run; no process was started; no dependency was installed; no agent session, login or
billed provider call was made.

## Sources cited

**56** sources: 48 external (crates.io, docs.rs, GitHub, deps.dev, npm registry, Microsoft Learn, RustSec, Snyk,
GHSA, xterm.js docs/issues/typings) and 8 repository files (`AGENTS.md`, `docs/DECISIONS.md`,
`docs/security/THREAT_MODEL.md`, the Tauri `main.rs`/capabilities, `Cargo.toml`/`Cargo.lock`, `api.py`,
`package.json`, `bridge.ts`). The full list with URL, version/tag and access date is §11 of the design note.

## Limitations

- **No compile or runtime probe.** The note did not add `conpty` to the repo or compile it. GNU-target compatibility
  is inferred from the pure-Rust `windows` binding and the `windows_x86_64_gnu` dependency node; it is not
  build-probed. No PTY was opened.
- **`conpty 0.7.0` is a 2024 release.** That is a real maintenance risk. The recommendation is conditional on the
  §8 qualification and the exact pin; the fallback is `portable-pty` with mitigations, not an unmitigated switch.
- **Teardown needs approval.** `ClosePseudoConsole` ends the clients this Tauri app created, but AGENTS rule 1 names
  only D34. Implementation must not ship without the new decision/owner approval.
- **Web versions move.** All versions are what the registries showed on 2026-12-06; re-check before pinning.
- **No `pwsh`, profile, links or clipboard.** Those are deliberate scope limits, not omissions.
- **No `cargo deny`/`npm audit` run.** The note's plan requires them in the implementation task; only the public
  advisory data was inspected here.
- **Portable-pty fallback risk.** The DLL-search and DSR mitigations are design-level; they were not demonstrated.

## Owner approvals this would require

1. **POL2 dependencies:** `conpty = "=0.7.0"`, `@xterm/xterm = "6.0.0"`, `@xterm/addon-fit = "0.11.0"`, plus
   provenance entries in `docs/product/PROVENANCE.md`.
2. **Terminal lifecycle decision:** a new DECISIONS entry authorizing `ClosePseudoConsole` on a PTY the Tauri app
   created, owner-terminal only, no PID-targeted termination, no `taskkill`, with a recorded close state.
3. **Shell default:** confirm Windows PowerShell 5.1, absolute path, `-NoLogo -NoProfile`, or choose PowerShell 7
   under the same restrictions.
4. **Scope confirmation:** no remote/mobile terminal and no agent tool, now or in a future tier.

## Open questions

- If `conpty 0.7.0` is rejected for its stale release, should the principal approve `portable-pty 0.9.0` **with**
  the DSR responder and DLL-search hardening, or request a maintained alternative?
- Does the owner want a normal PowerShell profile/`pwsh.exe`, clickable links, or OSC 52 clipboard access? Each is a
  separate security decision.
- Is a four-session cap enough, or should it be raised (with the same memory bound)?

## Completion

No code changed; docs only. The completion file records `AWAITING_REVIEW`, the final short HEAD and this report.
