# WS5 integrated terminal: research and design (R2WA)

Status: research and design only. No dependency is added by this task. Implementation waits for the principal's
approval of the dependencies under POL2 (D57) and for the owner/principal decision on terminal teardown described in
§6.10.

- Repository: `dcc-auto`, worktree `wt-r2wa-terminal-research`, branch `r2wa-terminal-research`, base `main` at
  `b4549c3`.
- Access date for every external source: **2026-12-06**.
- Evidence labels: **[D]** official documentation or registry metadata; **[S]** observed in published source;
  **[T]** third-party report or review; **[I]** inference from the preceding evidence; **[R]** repository file.
- This note uses "terminal" for the owner-facing emulated terminal and "PTY" for the pseudo-terminal object.

## 1. Recommendation

| Layer | Recommendation | Why |
|---|---|---|
| PTY | **`conpty = "=0.7.0"`** (MIT) | Windows-only, 713 lines of Rust, one normal runtime dependency (`windows 0.54`), no build script, no NuGet, no sideloaded `conpty.dll`, and it calls `CreatePseudoConsole` with flags `0`. It therefore avoids two concrete Windows hazards in `portable-pty 0.9.0` (§4.3). |
| Fallback PTY | `portable-pty = "=0.9.0"` (MIT), **not approved without mitigations** | Actively maintained in WezTerm and widely used, but its Windows backend hard-codes `PSEUDOCONSOLE_INHERIT_CURSOR` and prefers a `conpty.dll` found through the DLL search path. It needs an explicit DSR responder, a kept-open writer, and DLL-search hardening before it is acceptable. |
| Renderer | **`@xterm/xterm = "6.0.0"`** with **`@xterm/addon-fit = "0.11.0"`** (MIT) | Mature, zero runtime dependencies, no current advisories, DOM renderer by default. Only the fit addon is needed initially. |
| Rejected renderer addons | `@xterm/addon-attach`, `addon-web-links`, `addon-clipboard`, `addon-image`, `addon-serialize`, `addon-ligatures`, `addon-canvas`, `addon-web-fonts`, `addon-unicode-graphemes` | The first is a WebSocket bridge; the others add navigation, clipboard, image, persistence, install-time downloads, or incompatible peer ranges. Details in §5.2. |
| Rejected PTY | `winpty-rs = "=1.0.8"` | Its build script requires `nuget.exe`, the `Microsoft.Windows.Console.ConPTY` NuGet package, an MSVC import library, and optionally the WinPTY SDK. That conflicts with D23 (GNU toolchain, no MSVC Build Tools) and adds an 8.3 MB source crate plus a build-time download. |

The rest of this note records the evidence, the binding security model, the exact Tauri command surface, and the
qualification plan.

## 2. Constraints taken from the repository

The repository references are [S49]–[S56]; S51 (AGENTS) is quoted directly in the rule-1 row.

| Ref | Constraint | Consequence for this design |
|---|---|---|
| D23 **[R]** | Tauri 2 desktop shell; Rust side minimal; webview has **no shell or broad filesystem permissions**; local API is the read-only state channel. | The terminal gets a dedicated, validated Tauri command set. It must not add `tauri-plugin-shell`, a generic `exec`, or a webview-supplied path/command. |
| D26 **[R]** | Every safety check needs a test that the legitimate path passes. | The qualification plan includes a positive test that a valid main checkout and task worktree open and echo, not only rejection tests. |
| D57/POL2 **[R]** | Research first; pin versions; verify provenance, licence, advisories and install scripts; new dependencies need a provenance entry. | Exact versions are proposed here; implementation waits for approval and a `docs/product/PROVENANCE.md` entry. |
| D75 **[R]** | Supervisor-state and secret files are labelled Medium no-read-up; Low processes cannot read them. | The owner terminal runs at Medium (it inherits the desktop token), so it **can** read state. That must be shown to the owner; it is not a sandbox. |
| D78 **[R]** | Option B: the principal and desktop stay at Medium; untrusted execution is routed to Low; N1 stays open against Medium agents. | The terminal does not create a new integrity boundary and does not make N1 worse; it is simply another Medium owner process. |
| D81 **[R]** | Verification commands and the principal sandbox run at Low in a fresh clone; the Medium principal's compliance is cooperative. | The terminal is **not** a substitute for `orch sandbox`; the owner is told to run untrusted code there, not in the terminal. |
| AGENTS rule 1 **[R][S51]** | No manual process termination; the only exception named is the supervisor's owner-authorized cancellation (D34). | Closing a PTY ends its attached clients by documented ConPTY behaviour. This needs a new, narrow decision/approval before implementation (§6.10). |
| D23 **[R]** | Current Cargo.lock: Tauri `2.13.0`, `webview2-com 0.39.1`; Rust GNU host toolchain; no MSVC Build Tools. | Prefer a pure-Rust Windows crate with a GNU target; avoid `winpty-rs`'s MSVC import libraries. |
| Existing app **[R]** | `apps/desktop/src-tauri/capabilities/default.json` grants only `core:default`; existing commands are `api_get`, `api_post_command`, `api_remote_confirm`, `dcc_control`, `dcc_project`, `api_subscribe`, `api_unsubscribe`. | No shell capability is added. The new commands follow the same validation/error style and are restricted to the `main` window. |

## 3. Host facts and assumptions

- Windows 11 with WebView2 is the target (D23). ConPTY is present; `CreatePseudoConsole` requires Windows 10
  version 1809 (build 17763) or later [S36].
- Tauri shell is `2.13.0` in `Cargo.lock`; `@tauri-apps/api` is `^2.13.0` in `apps/desktop/package.json`
  [R][S52][S53][S55].
- The desktop is a single `main` window (`tauri.conf.json`). The mobile PWA is a separate build and has no Tauri
  `invoke` bridge.
- This task did **not** compile a PTY crate, run a PTY, or change `Cargo.toml`, `Cargo.lock`, `package.json`, or
  `package-lock.json`. GNU-target compatibility of `conpty 0.7.0` is inferred from its pure-Rust `windows` binding
  and the presence of `windows_x86_64_gnu` in its dependency graph [S12][I]; it is not build-probed here.

## 4. Options: Rust pseudo-terminal crates

### 4.1 Summary

| Crate | Latest | Published | Licence | Maintainer | Windows/ConPTY | Direct deps | Crate size | Advisories | Maintenance signal |
|---|---|---|---|---|---|---|---|---|---|
| `conpty` | **0.7.0** | 2024-09-23 [S9] | MIT [S9] | `zhiburt` (Maxim Zhiburt) [S9][S11] | Windows-only; direct `CreatePseudoConsole`, flags `0` [S10] | 1 normal (`windows 0.54`); deps.dev: 20 nodes, 2 direct incl. a dev-only dep [S12] | 16,101 bytes (~16 KB) [S9] | deps.dev: none [S12] | Last release/commit 2024-09-23; 3 open items (2 issues + 1 PR); 23 stars, 9 forks [S11] |
| `portable-pty` | **0.9.0** | 2025-02-11 [S1] | MIT [S1] | `wez` (Wez Furlong) [S1][S5] | ConPTY through `kernel32` or a sideloaded `conpty.dll`; sets `PSEUDOCONSOLE_INHERIT_CURSOR` [S3] | 13 mandatory direct deps in crates.io metadata; 2 optional serde deps [S1]; independent build counted 17 crates compiled [S7] | 29,466 bytes (~29 KB) [S1] | deps.dev/RustSec: none; independent review: 0 advisories [S8][S7] | Last release 2025-02-11; upstream repo active (last push 2026-12-04; monorepo 2,013 open issues); 828 dependents, 33.9M downloads [S5][S1] |
| `winpty-rs` | **1.0.8** | 2026-10-28 [S13] | MIT OR Apache-2.0 [S13] | `andfoy` (Edgar Andrés Margffoy Tuay) [S16] | ConPTY and WinPTY backends; ConPTY path uses a NuGet `conpty.lib`/`conpty.dll`/`OpenConsole.exe` [S14][S15] | 8 runtime direct + 6 build-time direct [S13] | 8,679,611 bytes (~8.3 MB) [S13] | deps.dev: none [S17] | Active (last release 2026-10-28; last commit 2026-12-04); 11 open items; 46 stars [S16] |

### 4.2 `conpty 0.7.0` (recommended)

**What it is.** A small Windows-only abstraction over ConPTY. `Process::spawn` creates input/output pipes, calls
`CreatePseudoConsole(size, input, output, 0)`, attaches the child with `PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE`, and
runs `CreateProcessW` with the caller's `Command` (cwd, args, env). It exposes `input()`, `output()`, `resize()`,
`wait()`, `is_alive()` and `pid()`; `Drop` calls `ClosePseudoConsole` [S10].

**Windows/ConPTY.** Direct use of the OS API; no `conpty.dll` sideload and no `PSEUDOCONSOLE_INHERIT_CURSOR` flag.
The flag `0` means the startup cursor-inheritance query (`ESC[6n`) that `portable-pty` triggers is not requested by
the host. A child may still send its own DSR; ConPTY answers that itself [T][S6]. `CreatePseudoConsole` is available
from Windows 10 1809 [S36].

**Environment/cwd.** Because it takes a `std::process::Command`, `env_clear()`, `env()`, `current_dir()` and fixed
arguments behave as standard Rust. The command line is assembled by joining the program and arguments with spaces
without quoting [S10]; the recommended shell path and arguments contain no spaces, so this is safe for the proposed
fixed shell. Do not make the shell path a free-form owner setting without adding quoting or switching to a crate that
quotes.

**Teardown.** `Drop` closes the pseudo console. Microsoft documents that `ClosePseudoConsole` sends
`CTRL_CLOSE_EVENT` to connected clients and terminates attached client applications, including a shell's process
tree [S37][S39]. That is the desired "closes with the window" behavior, but it is also why §6.10 needs an explicit
decision.

**Maintenance.** The release is old (2024-09-23) and the repository has no commits after that date [S11]. That is a
real risk. It is bounded here by: the crate is 713 lines; the ConPTY API is stable; there is no build script and no
third-party native download; the dependency graph is the Microsoft `windows` crate; and the implementation will pin
the exact version and run the qualification plan. If the principal will not accept a 2024 release, the fallback is
`portable-pty` with the mitigations in §4.3, not `winpty-rs`.

**Dependency/size.** One normal direct dependency (`windows 0.54`) [S12]. deps.dev reports 20 nodes (2 direct,
18 indirect), but one of the two direct entries is the dev-only `strip-ansi-escapes`; production is `windows` plus
the `windows-targets` platform crates, including `windows_x86_64_gnu` [S12]. Crate size is 16,101 bytes [S9];
compiled binary size was not measured.

**Advisories.** deps.dev reports no advisory keys for 0.7.0 [S12]. The `windows` crate's old `RUSTSEC-2022-0008`
unsoundness is patched from 0.32.0, so 0.54 is not affected [S41].

### 4.3 `portable-pty 0.9.0` (fallback only, with mitigations)

**What it is.** The PTY abstraction extracted from WezTerm. It provides `PtySystem`, `MasterPty`, `PtySize`,
`CommandBuilder` with `cwd`/`env_clear`/`env`, and `native_pty_system()` [S2][S4]. It is the most widely used Rust
PTY crate: 828 dependents and 33.9M downloads [S1].

**Windows/ConPTY.** The Windows backend opens `kernel32!CreatePseudoConsole` and prefers a `conpty.dll` found through
the normal DLL search path; it creates the console with
`PSUEDOCONSOLE_INHERIT_CURSOR | PSEUDOCONSOLE_RESIZE_QUIRK | PSEUDOCONSOLE_WIN32_INPUT_MODE` [S3]. Two consequences
are documented in the upstream issue #7025 [T][S6]:

1. `PSEUDOCONSOLE_INHERIT_CURSOR` makes the console host write `ESC[6n` and hold the child's attach until the host
   replies with a cursor position report. The `portable-pty` `whoami` example never replied, so it either hung or the
   child was killed, depending on the console host and timing [S6]. Microsoft documents the same deadlock risk when
   the cursor-inheritance query is not answered [S38]. A host must answer `ESC[6n` and keep the writer open until the
   reader sees EOF [S6][S48].
2. If `conpty.dll` is on `PATH` (for example from a WezTerm installation), `portable-pty` loads that copy rather than
   the OS one. That is both a reliability problem and a DLL-search-order risk: a user-writable directory on `PATH`
   could supply a `conpty.dll` [S6][I].

**Why it is not the primary choice.** Both problems are avoidable with a DSR responder and strict DLL-search
hardening, but those add code and process-wide Windows configuration to a security-sensitive component. `conpty`
0.7.0 avoids both by construction. `portable-pty` remains a credible fallback if its maintainers fix this or if the
principal prefers an actively released crate; it must not be adopted as-is.

**If used, the minimum mitigations are:**
- Answer `ESC[6n` in the Rust reader with `ESC[1;1R` and keep the writer alive until reader EOF [S6][S48].
- Prevent the `conpty.dll` sideload: control the process DLL search path before the first PTY (or verify that no
  `conpty.dll` is reachable outside System32) and test with WezTerm installed and absent [S6][I].
- Use `env_clear()` plus the allowlist in §6.5; keep `CommandBuilder`'s quoting.

### 4.4 `winpty-rs 1.0.8` (rejected for this host)

`winpty-rs` is actively maintained and supports ConPTY and legacy WinPTY [S16]. Its build script, however, is
disqualifying here:

- It requires `nuget.exe` and downloads `Microsoft.Windows.Console.ConPTY` (pinned to `1.25.260930003` in the
  current source) at build time, then links `conpty.lib` and copies `conpty.dll`/`OpenConsole.exe` [S14][S15].
- The optional WinPTY backend needs `winpty.lib`, which is an MSVC import library [S14].
- The crate is 8.3 MB because it carries native artifacts [S13].

D23 records a GNU Rust host with no MSVC Build Tools and no elevation. A build-time NuGet download and MSVC import
libraries are outside that environment and add supply-chain risk. Rejected. If a future host has MSVC and the
ConPTY NuGet package is explicitly approved, this could be revisited, but it is not the minimal path.

### 4.5 Other crates and approaches

- **The `pty` crate** is unmaintained; RustSec RUSTSEC-2022-0015 records the repository as without updates since 2017
  and recommends maintained alternatives [S40]. Rejected.
- **`replit_ruspty`** was removed from crates.io for malicious code (RUSTSEC-2025-0154) [S40]. Never use.
- **`node-pty`** is a Node native addon; using it would require a Node sidecar and another IPC bridge. It does not
  put the PTY in the Tauri process and violates the minimal-surface goal. Rejected.
- **WinPTY alone** predates ConPTY and requires extra agent DLLs. Not needed on Windows 11. Rejected.
- **A PowerShell/ConHost sidecar** would put the terminal outside the Tauri process and require a socket or pipe.
  Rejected by the "PTY in the Tauri process, no listener" constraint.

### 4.6 Assessment

`conpty 0.7.0` wins on the binding constraints: minimal code, no native build step, no DLL sideload, no
`PSEUDOCONSOLE_INHERIT_CURSOR` DSR trap, GNU-target dependency graph, and a direct OS API. Its stale release is the
cost. The qualification plan in §8 is the condition of approval; if it fails, the fallback is `portable-pty 0.9.0`
with the mitigations above, not a silent switch.

## 5. Options: webview renderer and addons

### 5.1 Core renderer

| Item | `@xterm/xterm` 6.0.0 |
|---|---|
| Published | 2025-12-22 [S18][S19] |
| Licence | MIT [S18] |
| Maintainer | `tyriar` / the `xtermjs` organisation [S18][S20] |
| Runtime dependencies | **0** [S18] |
| Unpacked size | 5,921,599 bytes (~5.9 MB), 161 files [S18] |
| Bundled size | Not measured here; the npm unpacked size above is the measured figure [S18]. |
| Maintenance | Active: last push 2026-12-05; 21,405 stars; 358 open issues/PRs; beta 6.1.0-beta.340 published 2026-11-27 [S20][S42] |
| Security | deps.dev: no advisories [S21]; Snyk: no direct vulnerabilities [S42]. Historical CVE-2019-0542 affected the unscoped `xterm` package (patched in 3.8.1, 3.9.2 and 3.10.1), not `@xterm/xterm` 6.0.0 [S43]. |
| Renderer | 6.0.0 removed the canvas renderer; the DOM renderer is the default and WebGL is an optional addon [S19]. |

Pin the scoped `@xterm/*` names exactly. The unscoped `xterm` package is the historical line; CVE-2019-0542 was
patched in 3.8.1, 3.9.2 and 3.10.1 [S43]. Do not use the unscoped package.

### 5.2 Addons (latest at 2026-12-06)

All are MIT. The 6.0.0-era addons were published on 2025-12-22 from commit `f447274`; `addon-canvas 0.7.0` and
`addon-web-fonts 0.1.0` are the two older/other-commit exceptions. Sizes are npm `unpackedSize` (source plus types),
not the bundled application delta.

| Addon | Latest | Published | Runtime deps | Unpacked | Decision | Reason |
|---|---|---|---|---|---|---|
| `@xterm/addon-fit` | 0.11.0 | 2025-12-22 [S22] | 0 [S22] | 20,727 B [S22] | **Approve** | Needed to fit the terminal to its container; no advisories [S23]. |
| `@xterm/addon-webgl` | 0.19.0 | 2025-12-22 [S24] | 0 [S24] | 2,358,509 B [S24] | Optional, not initially | DOM renderer is adequate; WebGL adds 2.3 MB and GPU/ANGLE complexity in WebView2. Revisit only after a measured performance need. |
| `@xterm/addon-web-links` | 0.12.0 | 2025-12-22 [S25] | 0 [S25] | 46,676 B [S25] | Reject | It opens URLs directly without the built-in OSC 8 confirmation; not needed. No external navigation from terminal output. |
| `@xterm/addon-attach` | 0.12.0 | 2025-12-22 [S26] | 0 [S26] | 19,723 B [S26] | Reject | It is a WebSocket bridge; violates "no network listeners / IPC only". |
| `@xterm/addon-clipboard` | 0.2.0 | 2025-12-22 [S27] | 1 (`js-base64 ^3.7.5`) [S27] | 69,293 B [S27] | Reject | OSC 52 clipboard access is not needed; adds a dependency and a clipboard write path from terminal output. |
| `@xterm/addon-image` | 0.9.0 | 2025-12-22 [S28] | 0 runtime [S28] | 718,554 B [S28] | Reject | SIXEL/IIP image decoding expands the attack surface and memory; not needed. |
| `@xterm/addon-serialize` | 0.14.0 | 2025-12-22 [S29] | 0 [S29] | 205,802 B [S29] | Reject | It exports the buffer as VT/HTML; conflicts with "no terminal transcript/persistence". |
| `@xterm/addon-search` | 0.16.0 | 2025-12-22 [S30] | 0 [S30] | 838,673 B [S30] | Optional later | Useful but not required; adds buffer search code. |
| `@xterm/addon-unicode11` | 0.9.0 | 2025-12-22 [S31] | 0 [S31] | 550,989 B [S31] | Optional later | Only if wide-character rendering needs it; not required for a PowerShell terminal. |
| `@xterm/addon-canvas` | 0.7.0 | 2024-04-05 [S32] | 0 [S32] | 540,692 B [S32] | Reject | Peer dependency `@xterm/xterm ^5.0.0`; canvas renderer removed in 6.0.0. Incompatible. |
| `@xterm/addon-ligatures` | 0.10.0 | 2025-12-22 [S33] | 2 (`font-finder`, `font-ligatures`) [S33] | 1,055,931 B [S33] | Reject | Font scanning at install/runtime, two extra dependencies, not needed. Its `prepare` script downloads fonts. |
| `@xterm/addon-web-fonts` | 0.1.0 | 2026-01-04 [S34] | 0 [S34] | 36,202 B [S34] | Reject | Peer dependency `@xterm/xterm ^6.1.0-beta.86`; not compatible with the stable 6.0.0 pin. |
| `@xterm/addon-unicode-graphemes` | 0.4.0 | 2025-12-22 [S35] | 0 [S35] | 618,063 B [S35] | Reject | Marked experimental; not needed. |

### 5.3 Recommended renderer subset

Approve only:

```json
"@xterm/xterm": "6.0.0",
"@xterm/addon-fit": "0.11.0"
```

Use the DOM renderer. Set `allowProposedApi: false`, `scrollback: 5000`, `convertEol: false`, `cursorBlink: true`,
`logLevel: "error"`, `linkHandler: { activate: () => {}, allowNonHttpProtocols: false }`, and
`windowsPty: { backend: "conpty" }`. Do not load the clipboard, web-links, image, serialize, attach or ligatures
addons. Do not wire `onTitleChange` to the window title. The built-in OSC 8 handler is neutralised by the no-op
`linkHandler`; without `addon-web-links` there is no direct URL opening [S45][S46][S47]. OSC 52 requires the
clipboard addon and its opt-in `allowClipboardAccess` option; not loading the addon keeps the default-off behaviour
[S44].

## 6. Security model and design (binding)

### 6.1 Owner only, never an agent tool

The terminal is an owner channel in the desktop webview. It is not:

- an MCP tool, CLI command, supervisor capability, gateway route, or `/v1/...` API endpoint;
- available in the mobile PWA or remote tiers;
- callable through `api_post_command`, `dcc_control`, or any DCC launcher action;
- a generic `exec`/`spawn` bridge. The webview cannot supply a program, arguments, environment, or working
  directory.

The only entry point is the Tauri `main` window. Each command checks `window.label() == "main"` and the session's
owning window; a future second window is denied unless explicitly added. The capability file remains
`core:default`; no `shell`, `fs`, `http`, or opener permission is added [R][S52].

Agents run outside the webview and cannot call Tauri IPC. This is a construction boundary for the normal agent
surface, not a promise that a compromised webview is harmless: the webview still renders untrusted text, so the
existing React escaping, `rehype-sanitize` on markdown, CSP, and the terminal renderer rules in §6.9 remain
mandatory.

### 6.2 Placement and data path: no listener

The ConPTY object and the shell process live **inside the Tauri process**. There is no sidecar, Node process,
PowerShell bridge, named pipe, TCP/UDP listener, WebSocket, or HTTP terminal endpoint.

```
xterm.onData ──invoke terminal_write──▶ Rust session ──▶ ConPTY input
xterm.write  ◀── emit_to("main","nexus-terminal") ── Rust reader ◀── ConPTY output
```

The existing read-only loopback API may be used only to resolve the project/task registry metadata (project `repo`,
task `worktree`) as in §6.3. No terminal bytes go through HTTP or SSE, and the terminal adds no listener. The existing
`dcc-stream` SSE event stream is not used for terminal data.

### 6.3 Scope: task worktree or main checkout

`terminal_open` takes **IDs, never a path**:

- `project_id` must pass the existing `valid_project` rule: 2–40 characters, first alphanumeric, then lowercase
  letters/digits/hyphen [R][S52].
- `task_id` is optional; if present it must match `^[A-Z][A-Z0-9-]{0,39}$` (the D82 task-id shape).
- The command resolves the path from the existing read-only API:
  - main checkout: `GET /v1/projects`, find the project, use `repo` [R][S54];
  - task worktree: `GET /v1/projects/{id}/snapshot`, find the task, use `worktree` [R][S54].
- The resolved path must be absolute, exist, be a directory, and contain a `.git` entry (file or directory). It is
  canonicalised with `std::fs::canonicalize`; the canonical result must **exactly equal** the canonical registry
  path. No prefix match, no symlink/junction escape, no relative path, no UNC path, no drive-relative path.
- Refuse a path under `%SystemRoot%`, `%ProgramFiles%`, `%ProgramFiles(x86)%`, `%ProgramData%`, the DCC data root,
  or the project's DCC `state/` directory. The registry is the authority, but this is defence in depth against a bad
  registry.
- A task that has no worktree (not dispatched yet) is refused; there is no fallback to the main checkout.
- The webview may already have `worktree` in its snapshot data, but the command deliberately ignores it and
  re-resolves from the API.

### 6.4 Shell

Use the absolute Windows PowerShell 5.1 path:

```
%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe -NoLogo -NoProfile
```

- Absolute path prevents a project directory or a user `PATH` entry from shadowing `powershell.exe`.
- Windows PowerShell 5.1 is present on Windows 11; PowerShell 7 (`pwsh.exe`) is not guaranteed.
- `-NoProfile` avoids executing user profile scripts, makes startup deterministic, and avoids profile code touching
  secrets. A future owner setting may offer `pwsh.exe` or a profile, but only with an explicit warning and a new
  approval.
- The shell path and arguments are fixed in Rust. The webview cannot change them.
- If the shell is missing, `terminal_open` fails; it does not silently fall back to `cmd.exe`.

### 6.5 Environment: allowlist, no DCC/provider secrets

Start from an empty environment (`Command::env_clear()`), then copy only these keys from the Tauri process if
present:

```
SystemRoot, SystemDrive, windir, COMSPEC, PATHEXT, PATH,
TEMP, TMP, USERPROFILE, HOMEDRIVE, HOMEPATH,
APPDATA, LOCALAPPDATA, ProgramData, ProgramFiles, "ProgramFiles(x86)",
CommonProgramFiles, "CommonProgramFiles(x86)",
NUMBER_OF_PROCESSORS, PROCESSOR_ARCHITECTURE, OS,
USERNAME, USERDOMAIN, LOGONSERVER, SESSIONNAME
```

Then set:

```
TERM=xterm-256color
COLORTERM=truecolor
PSModulePath=%ProgramFiles%\WindowsPowerShell\Modules;%SystemRoot%\system32\WindowsPowerShell\v1.0\Modules
```

Never present (because the base is empty, and the allowlist does not name them):

```
DCC_DATA_ROOT, ADCC_ROLE, ADCC_TASK_ID,
ANTHROPIC_API_KEY, ANTHROPIC_*, CLAUDE_*, DEEPSEEK_*, OPENAI_*, KILO*,
GH_TOKEN, GITHUB_TOKEN, NPM_TOKEN, AWS_*, AZURE_*, GOOGLE_APPLICATION_CREDENTIALS,
SSH_AUTH_SOCK, any DPAPI/device/host key material
```

`PATH` and the other Windows variables are inherited because the shell must find normal tools; they are not
secrets. `PSModulePath` is set to system locations only, so a user module directory cannot inject code at startup.
The test plan asserts the absence of the secret-like names and the presence of the legitimate shell variables (D26).

The shell can still **read files** as the owner, including `%USERPROFILE%\.dcc` and the API token. The environment
rule does not change file permissions. That is why the integrity warning in §6.6 and §6.7 is binding.

### 6.6 Integrity: Medium, not Low (D75/D78/D81)

| Aspect | Owner terminal | Low worker / `runverify` |
|---|---|---|
| Token | Inherits the desktop's Medium token | Duplicated/lowered Low token |
| Can read labelled DCC state/API token | **Yes** (owner authority) | No (D75 labels) |
| Can write the trusted checkout | Yes | No; fresh Low clone (D81) |
| Entry point | Tauri `main` window only | Supervisor dispatch / `orch sandbox` |
| UI label | "Owner terminal · Medium · not a sandbox" | "Sandboxed · Low" |
| Suitable for agent-written code | **No** | Yes |

The terminal does not lower or raise integrity and does not change the Option B boundary (D78) [S50]. Under
`restricted-workers`, agents stay Low and cannot reach the terminal. The owner must not paste or run agent-written
code in the terminal: that code would run at Medium and escape the Low sandbox. The UI must say so and point to
`orch sandbox` (D81). The terminal is not used by the supervisor for verification; `runverify` remains the Low path.

### 6.7 Owner awareness

- **First open:** a modal: "This opens PowerShell as you at Medium integrity. It is not a sandbox. It can read
  NEXUS state and secrets. Do not run untrusted or agent-written code here; use `dcc orch sandbox`." The owner must
  confirm once per app version.
- **Persistent header:** `OWNER TERMINAL` badge, `MEDIUM` chip, `NOT A SANDBOX`, the canonical cwd, and the shell
  name. No agent/model label; no "safe" or "sandbox" wording.
- **Restricted-workers hint:** when the project profile is `restricted-workers`, show "Agents are Low; this terminal
  is Medium. Untrusted code belongs in `orch sandbox`."
- **No remote/mobile entry:** the terminal is absent from the mobile build and remote gateway. A direct attempt from
  a non-main window is refused.
- **Closing:** the terminal panel says that closing the window ends the session. No transcript is saved.

### 6.8 Content handling: no DCC events or logs

- The Rust layer never calls the DCC store, `orch` event emission, the audit log, the local API command inbox, or
  `eprintln!`/`log` with PTY bytes. Error returns include a session id and a code, not output.
- The Tauri event is `nexus-terminal`, emitted with `emit_to("main", ...)`. It is **not** `dcc-stream` and is not
  forwarded to the SSE stream.
- Terminal content is memory only: xterm scrollback (5,000 lines) plus bounded queues (§6.11). No file, ring buffer,
  SQLite row, or crash-report attachment.
- No `addon-serialize`; no HTML/VT export; no copy-to-DCC. The owner can select and copy text, which is normal owner
  action.
- Shell history is a residual, not a DCC log: PowerShell's PSReadLine may write its own history file. The terminal
  does not write a transcript. If the owner wants no shell history, that is a separate shell configuration decision.
- xterm's own logger is set to `error` (not `debug`/`trace`) so parser content is not written to the webview console.

### 6.9 Renderer hardening

- Terminal output is untrusted text. xterm renders it as text; never pass it to `innerHTML`, `dangerouslySetInnerHTML`,
  Markdown, or a React HTML sink.
- Do not load `addon-web-links` (it opens URLs directly) [S25][S45]. Keep the built-in OSC 8 handler inert with a
  no-op `linkHandler` and `allowNonHttpProtocols: false` [S45][S46][S47].
- Do not load `addon-clipboard`; OSC 52 stays default-off [S44].
- Do not load `addon-image` (SIXEL/IIP) or `addon-serialize` (buffer export).
- Do not wire `onTitleChange` to the Tauri window title or document title. `windowOptions` stays at its secure
  default (all disabled) [S46][S47].
- CSP remains `default-src 'self'; script-src 'self'; ... connect-src ipc: http://ipc.localhost; ...` [R]. Do not add
  `https:` or `http:` to `connect-src`. xterm's CSS needs the existing `style-src 'unsafe-inline'`; no script
  relaxation.
- The terminal never sends data to a network endpoint. The only outbound calls are the existing local API metadata
  reads in §6.3.

### 6.10 Lifecycle and teardown

- `terminal_open` creates the PTY, spawns the fixed shell, starts a reader thread, takes a writer, and starts a
  watcher. The session is stored under an opaque id in Tauri `State`; no PID is returned.
- Normal exit: the owner types `exit`/Ctrl-D; the shell exits by itself; the reader sees EOF; the watcher reaps the
  child; a `kind: "exit"` event is emitted; the session is removed. This is the D26 legitimate path.
- Owner close: mark the session closing, drop the writer (EOF), keep draining the output pipe, and close the
  pseudo console from a worker thread (not the UI thread). Do not call `TerminateProcess`, `Child::kill`,
  `Stop-Process`, `taskkill`, or any PID-targeted termination.
- Window close: the same sequence for every session. ConPTY documents that `ClosePseudoConsole` sends
  `CTRL_CLOSE_EVENT` and terminates attached clients; this is how the shell ends when the window closes [S37][S39].
- **Approval gate:** AGENTS rule 1 names only the supervisor's D34 cancellation as an authorized termination path.
  `ClosePseudoConsole` is a resource-close that ends the clients this Tauri app created, not a PID-targeted kill, but
  the implementation must not ship until the principal/owner records a narrow exception (a new DECISIONS entry, e.g.
  "owner terminal lifecycle") and the qualification test in §8.5 passes. If that approval is refused, the feature
  cannot meet "closes with the window" without leaking a shell; do not ship it.
- Teardown hang: on Windows before 11 24H2, `ClosePseudoConsole` may wait for clients; keep draining and do not block
  the UI. If it does not finish, report it; do not force-kill.
- App crash: OS handle closure ends the pseudo console; no detached shell is created, so there is nothing to reattach.
- Webview reload: `terminal_close_all` is called on mount to remove stale sessions; terminal state is not restored.
  No session survives an app restart.

### 6.11 Bounds and backpressure

| Item | Bound | Behaviour |
|---|---|---|
| Sessions | 4 concurrent, one per `(project, task/main)` scope | `terminal_open` returns "close a terminal first"; reuse or close is explicit. |
| Output read | 8 KiB per read | Incremental UTF-8 decoder carries up to 3 trailing bytes; emits `String` chunks (Microsoft documents ConPTY streams as UTF-8 [S36]). |
| Output event | ≤16 KiB per event; bounded `sync_channel` (256 chunks) | Reader blocks when the dispatch queue is full; the child blocks rather than losing bytes. No silent drop. |
| Input | ≤64 KiB per `terminal_write` | Larger input is refused; the UI chunks paste. |
| Resize | cols 20–400, rows 5–200; debounce 100 ms | Out-of-range refused; `Process::resize` called. |
| Scrollback | 5,000 lines | Memory only; disposed on close. |
| Output errors | invalid UTF-8 | Replacement character after the carry; no panic, no log of bytes. |

Backpressure is intentional: a terminal that silently drops bytes corrupts the screen and can hide safety messages.
Blocking the child is the correct failure mode for a local owner terminal.

### 6.12 Failure modes

| Condition | Behaviour |
|---|---|
| ConPTY unavailable (< Windows 10 1809) | `terminal_open` fails with "ConPTY requires Windows 10 1809+"; no WinPTY fallback. |
| Shell missing | Fail; do not fall back to `cmd.exe`. |
| Local API not running | Fail with "start the DCC API"; do not read the registry files directly. |
| Project/task unknown, no worktree, or path missing | Fail; no fallback to a parent, main checkout, or user profile. |
| Path is a junction/symlink that canonicalises outside the registry value | Fail; exact canonical equality. |
| Output flood | Backpressure; webview may lag; no bytes dropped. |
| Webview reload | `terminal_close_all` on mount; no orphan; no scrollback restore. |
| PTY close hang | Keep draining; report; no manual kill. |
| Session id unknown/closed | Refuse with a generic error; do not leak another session's data. |
| Second window or mobile caller | Refuse; only `main`. |

## 7. Proposed Tauri command surface

### 7.1 Commands

| Command | Arguments | Returns | Validation |
|---|---|---|---|
| `terminal_open` | `project_id: String`, `task_id: Option<String>`, `cols: u16`, `rows: u16` | `{ session_id, cwd, shell, integrity: "medium" }` | `window.label() == "main"`; project/task id regexes; size bounds; resolve path via API; canonical exact match; `.git`; denylist; session cap; ConPTY available. `#[tauri::command(async)]`. |
| `terminal_write` | `session_id: String`, `data: String` | `()` | Main window; session exists and is open; decoded UTF-8 length ≤64 KiB; writer present; no command parsing. |
| `terminal_resize` | `session_id: String`, `cols: u16`, `rows: u16` | `()` | Main window; session exists; 20≤cols≤400, 5≤rows≤200; `Process::resize`. |
| `terminal_close` | `session_id: String` | `()` | Main window; session exists; idempotent; asynchronous drain/close; no kill. |
| `terminal_close_all` | none | `()` | Main window only; used on webview mount/window teardown; same close path. |

The JS argument names are camelCase (`projectId`, `taskId`, `sessionId`) as in the existing bridge [R][S56]; the
Rust parameters stay snake_case. Error strings are user-facing but never contain PTY output or secrets.

### 7.2 Event contract

```ts
type TerminalEvent = {
  session_id: string;
  kind: "data" | "exit" | "error" | "closed";
  data?: string;       // only kind === "data"; UTF-8 text, <= 16 KiB
  exit_code?: number;  // only kind === "exit"
  detail?: string;     // a short code, never terminal content
};
```

Emitted only as `emit_to("main", "nexus-terminal", event)`. It is not added to `dcc-stream`, the event store, or the
audit log. On `exit`, the frontend removes the session and shows the exit code; on `error`, it shows a fixed message.

### 7.3 Rust sketch

The following is design-level pseudo-code, not applied code:

```rust
#[tauri::command(async)]
fn terminal_open(
    window: tauri::Window,
    sessions: State<'_, TerminalSessions>,
    project_id: String,
    task_id: Option<String>,
    cols: u16,
    rows: u16,
) -> Result<TerminalOpened, String> {
    ensure_main(&window)?;
    let project = valid_project(&project_id).then_some(project_id).ok_or("invalid project id")?;
    let task = match task_id { Some(t) => Some(validate_task_id(&t)?), None => None };
    let (cwd, label) = resolve_terminal_cwd(&project, task.as_deref())?; // API -> canonical -> checks
    let size = validate_size(cols, rows)?;
    let shell = fixed_powershell()?;
    let mut cmd = std::process::Command::new(&shell);
    cmd.args(["-NoLogo", "-NoProfile"]).current_dir(&cwd);
    cmd.env_clear();
    apply_terminal_env(&mut cmd)?;
    let mut proc = conpty::ProcessOptions::default()
        .set_console_size(Some((size.cols as i16, size.rows as i16)))
        .spawn(cmd)?;
    // take input/output, start reader + watcher, store session under an opaque id
    // emit only nexus-terminal to "main"
}
```

The real implementation must keep the writer alive until reader EOF, close via `ClosePseudoConsole`/`Drop` off the
UI thread, and never call `Process::exit` (which is `TerminateProcess` in `conpty`) [S10].

### 7.4 Frontend sketch

```tsx
const term = new Terminal({
  allowProposedApi: false,
  scrollback: 5000,
  convertEol: false,
  cursorBlink: true,
  logLevel: "error",
  fontFamily: "JetBrains Mono, monospace",
  linkHandler: { activate: () => {}, allowNonHttpProtocols: false },
  windowsPty: { backend: "conpty" },
});
term.loadAddon(new FitAddon());
term.open(container);
term.onData((data) => invoke("terminal_write", { sessionId, data }));
term.onResize(({ cols, rows }) => invoke("terminal_resize", { sessionId, cols, rows }));
listen<TerminalEvent>("nexus-terminal", (e) => {
  if (e.payload.session_id !== sessionId) return;
  if (e.payload.kind === "data") term.write(e.payload.data!);
});
```

The component disposes the terminal and calls `terminal_close` on unmount. It never renders terminal output as HTML,
never adds a link/clipboard/image handler, and never writes terminal content to a DCC API or event call.

### 7.5 Capabilities and CSP

- Keep `apps/desktop/src-tauri/capabilities/default.json` at `"permissions": ["core:default"]`. Do not add
  `shell:allow-execute`, `fs:*`, `http:*`, or an opener permission.
- Custom commands are checked in Rust with `window.label() == "main"`; Tauri 2 app commands are not made safe by a
  plugin permission alone.
- Keep the existing CSP. `connect-src ipc: http://ipc.localhost` is Tauri IPC; no web origin is allowed. xterm's
  styles use the existing `style-src 'unsafe-inline'`.

## 8. Test and qualification plan

No test was run for this research task. This is the plan the implementation must satisfy; all counts below are
acceptance criteria, not measured results.

### 8.1 Rust unit tests (pure, no PTY)

- `valid_terminal_project_id` / `valid_terminal_task_id`: accept realistic ids; reject empty, too long, lowercase
  task ids, `..`, slash, colon, control characters.
- `resolve_terminal_cwd`: with a temporary fake registry and directories, accept the main checkout and a task
  worktree (D26 positive path); reject an arbitrary path, relative path, UNC path, `..`, missing path, file instead
  of directory, path without `.git`, task without worktree, project/task mismatch, and a junction/symlink whose
  canonical target differs from the registry value.
- `terminal_env_is_sanitized`: set the parent process environment with fake `DCC_*`, `ADCC_*`,
  `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `KILO_*`, `GH_TOKEN`, `GITHUB_TOKEN`, `NPM_TOKEN`, `AWS_*`; build the
  child env; assert none survive, while `SystemRoot`, `PATH`, `TEMP` and the fixed `TERM`/`COLORTERM`/`PSModulePath`
  are present.
- `valid_terminal_size`: 20/5 and 400/200 accepted; 19/4 and 401/201 refused.
- `session_scope_key` / cap: one session per `(project, task/main)`; the fifth open is refused.

### 8.2 Windows PTY smoke test

Marked `#[cfg(windows)]`; skip cleanly if `CreatePseudoConsole` is unavailable. Use only a command that exits by
itself:

- Open a PTY in a temporary directory, spawn `cmd.exe /d /c "echo nexus-terminal-ok"`, read until the marker or a
  bounded 5 s timeout, wait for natural exit, and assert the marker and exit code. This is the legitimate path
  required by D26.
- Re-run with a non-ASCII marker to exercise the UTF-8 carry.
- Test `resize` before spawn and after spawn within bounds.
- Test that dropping the session after natural exit emits `exit` and does not leave a reader thread.
- Do **not** test force-close by killing a process; the close test is §8.5.

### 8.3 Frontend tests (Vitest)

- `onData` calls `terminal_write` with the exact string; `onResize` calls `terminal_resize` with the exact bounds.
- A `nexus-terminal` event with the matching session id writes to the terminal; a different id is ignored.
- `terminal_close` is called on unmount; `terminal_close_all` is called on mount after a reload.
- The terminal options include `allowProposedApi: false`, `linkHandler` no-op, `windowsPty.backend === "conpty"`,
  `logLevel === "error"`; the component does not load `addon-web-links`, `addon-clipboard`, `addon-image`,
  `addon-serialize`, or `addon-attach`.
- A `javascript:` OSC 8 sequence and a plain URL do not call `window.open` or `navigator.clipboard.writeText`.
- A 64 KiB+ paste is split, and an oversized single call is refused.
- The panel always shows the owner/Medium/not-a-sandbox label and the canonical cwd.

### 8.4 Static/security checks

- No `TcpListener`, `UdpSocket`, `WebSocket`, `http://`, `https://`, `fetch(`, `axios`, or `addon-attach` in the
  terminal module.
- No `orch`/store/audit/event emission, no `dcc-stream`, no `println!`/`log` of terminal bytes.
- `cargo deny check advisories` (or the repository's equivalent) for `conpty 0.7.0` and its graph; `npm audit
  --omit=dev` for `@xterm/xterm 6.0.0` and `@xterm/addon-fit 0.11.0`; record the exact output.
- `git diff` confirms only the intended files; `Cargo.lock`/`package-lock.json` are updated only in the
  implementation task, with a provenance entry.

### 8.5 Manual qualification (owner-present, no force-kill)

On Windows 11 with WebView2:

1. Open the main checkout; run `pwd`/`Get-Location`, `git status`, and `whoami /groups`. Confirm the cwd and the
   Medium mandatory level.
2. Run `Get-ChildItem Env:` and confirm the secret-like names in §6.5 are absent; confirm `TERM`,
   `COLORTERM`, and the system-only `PSModulePath`.
3. Open a task worktree; confirm the cwd is the task path and not the main checkout.
4. Type `exit`; confirm the session ends by itself and the UI shows the exit code.
5. Reopen; close the window; confirm the shell and any child it started are gone. Record the before/after process
   list only to verify; do not use `taskkill`/`Stop-Process`.
6. Resize the window; confirm `ResizePseudoConsole` updates `$Host.UI.RawUI.WindowSize`/the prompt layout.
7. Paste Unicode, run a long-output command (for example a loop printing 100,000 lines), and confirm no crash,
   bounded memory, and no dropped bytes in the final prompt.
8. Emit OSC 8 (`echo` with `ESC]8;;https://example.invalid...`) and a plain URL; confirm no navigation and no
   confirmation dialog (the handler is inert). Emit an OSC 52 write attempt; confirm the clipboard is unchanged.
9. Under `restricted-workers`, confirm the terminal still reports Medium and can read state; confirm a Low worker
   cannot open it (no IPC). Confirm the warning points to `orch sandbox`.
10. Reload the webview; confirm `terminal_close_all` removes stale sessions and no orphan shell remains.
11. Repeat on a host with WezTerm installed and with a `conpty.dll` on `PATH` if the fallback `portable-pty` is ever
    considered; for `conpty 0.7.0`, confirm no `conpty.dll` is loaded.

### 8.6 Acceptance

The feature is acceptable only when: the positive path opens the main checkout and a task worktree; all escape
attempts are refused; the environment test passes; no listener/event/log path exists; the owner warning is visible;
the Medium/Low table is accurate; normal exit and window close are verified; the dependency audit is clean; and the
teardown decision is recorded.

## 9. Decisions made alone (and why)

1. **`conpty 0.7.0` over `portable-pty 0.9.0`.** The upstream evidence of a Windows `PSEUDOCONSOLE_INHERIT_CURSOR`
   stall and a `conpty.dll` sideload from `PATH` is concrete [S3][S6]. `conpty` avoids both; its stale release is
   accepted only with a pin and the qualification plan. The fallback is documented, not silent.
2. **Windows PowerShell 5.1, absolute path, `-NoLogo -NoProfile`.** Guaranteed on Windows 11, deterministic, and no
   profile code at startup. A shell picker is a later owner setting.
3. **Environment allowlist, not a denylist.** New secrets are absent by default; `PSModulePath` is system-only.
4. **IDs only, never a path from the webview.** Resolve from the existing read-only API and require exact canonical
   equality with the registry value plus `.git`; this is the strongest interpretation of "scoped to a task worktree
   or the main checkout".
5. **One renderer addon (`fit`) and the DOM renderer.** Every other addon either adds a bridge, navigation,
   clipboard, image parsing, persistence, install-time downloads, or an incompatible peer range.
6. **Inert OSC 8 handler and no OSC 52 addon.** xterm's built-in link handler is neutralised; clipboard access
   remains default-off.
7. **UTF-8 strings over IPC, not base64.** Microsoft documents ConPTY streams as UTF-8 [S36]; an incremental decoder
   with a 3-byte carry avoids split-character corruption and keeps the event payload small.
8. **Backpressure rather than loss.** A bounded queue blocks the reader/child; a terminal must not silently drop
   bytes.
9. **Four-session cap and no persistence.** Bounds memory and matches "no transcript".
10. **Teardown is a gated decision.** The only mechanism that meets "closes with the window" is ConPTY's documented
    client termination on `ClosePseudoConsole`; because AGENTS rule 1 names only D34, this needs an explicit new
    decision. I did not assume that permission.

## 10. Owner approvals and open questions

### Required before implementation (POL2)

1. **Approve the dependencies**: `conpty = "=0.7.0"`, `@xterm/xterm = "6.0.0"`, `@xterm/addon-fit = "0.11.0"`.
   Add provenance entries (upstream, exact version, licence, source URL) to `docs/product/PROVENANCE.md`.
2. **Approve the terminal teardown decision**: a new DECISIONS entry authorizing `ClosePseudoConsole` on a PTY the
   Tauri app created, limited to the owner terminal, with no PID targeting, no `taskkill`, and a recorded close
   state. Without it, implementation cannot satisfy "closes with the window" under AGENTS rule 1.
3. **Confirm the shell default**: Windows PowerShell 5.1, absolute path, `-NoLogo -NoProfile`, or choose
   PowerShell 7 with the same restrictions.
4. **Confirm there is no remote/mobile terminal and no agent tool**, now or in a future tier.

### Questions whose answer changes the design

- If the principal rejects `conpty 0.7.0` because of its stale release, approve the `portable-pty 0.9.0` fallback
  **with** the DSR responder and DLL-search hardening, or ask for a maintained alternative. Do not adopt it as-is.
- If the owner wants a normal PowerShell profile or `pwsh.exe`, that is a new approval: profile code can read
  secrets and change behavior.
- If the owner wants clickable links or clipboard integration, that is a separate security review (OSC 8 handler
  validation / OSC 52 opt-in), not part of this first terminal.
- If multiple tabs beyond four are required, the cap can be raised; the resource bound is deliberate.

## 11. Sources

All external sources were accessed **2026-12-06**. "Version" is the release/tag or the page/commit described.

| ID | Source | Version/commit described |
|---|---|---|
| S1 | https://crates.io/api/v1/crates/portable-pty/0.9.0 | portable-pty 0.9.0, published 2025-02-11; MIT; crate size; dependency metadata |
| S2 | https://docs.rs/portable-pty/0.9.0/portable_pty/index.html | portable-pty 0.9.0 API and traits |
| S3 | https://docs.rs/crate/portable-pty/0.9.0/source/src/win/psuedocon.rs | portable-pty 0.9.0 Windows source: `CreatePseudoConsole` flags and `conpty.dll` load |
| S4 | https://docs.rs/portable-pty/0.9.0/portable_pty/cmdbuilder/struct.CommandBuilder.html | `CommandBuilder` 0.9.0: `env_clear`, `cwd`, `env` |
| S5 | https://api.github.com/repos/wezterm/wezterm | wezterm repo metadata: last push, open issues, stars |
| S6 | https://github.com/wezterm/wezterm/issues/7025 | Issue #7025 (opened 2025-06-12; root-cause comment 2026-12-03): DSR and `conpty.dll` sideload |
| S7 | https://thecratedigest.com/en/crates/portable-pty-review | Third-party review of portable-pty 0.9.0 (2026-11-01): 17 crates compiled, 0 advisories |
| S8 | https://deps.dev/cargo/portable_pty | deps.dev portable-pty 0.9.0: no advisories, dependency resolution warning |
| S9 | https://crates.io/api/v1/crates/conpty/0.7.0 | conpty 0.7.0, published 2024-09-23; MIT; crate size |
| S10 | https://docs.rs/crate/conpty/0.7.0/source/src/process.rs | conpty 0.7.0 Windows source: flags 0, Drop, `TerminateProcess` only in `exit`, command-line assembly |
| S11 | https://api.github.com/repos/zhiburt/conpty | zhiburt/conpty metadata: last push 2024-09-23, 3 open items, 23 stars |
| S12 | https://deps.dev/cargo/conpty | deps.dev conpty 0.7.0: 20 nodes, no advisories, GNU target crates |
| S13 | https://crates.io/api/v1/crates/winpty-rs/1.0.8 | winpty-rs 1.0.8, published 2026-10-28; MIT OR Apache-2.0; 8.3 MB; dependency lists |
| S14 | https://raw.githubusercontent.com/andfoy/winpty-rs/main/build.rs | winpty-rs build script: NuGet ConPTY, `conpty.lib`, `winpty.lib`, MSVC |
| S15 | https://docs.rs/crate/winpty-rs/latest/source/CHANGELOG.md | winpty-rs 1.0.8 changelog and ConPTY NuGet notes |
| S16 | https://api.github.com/repos/andfoy/winpty-rs | winpty-rs metadata: last push, 11 open items, 46 stars |
| S17 | https://api.deps.dev/v3alpha/systems/cargo/packages/winpty-rs/versions/1.0.8 | deps.dev winpty-rs 1.0.8: no advisory keys; MIT OR Apache-2.0 |
| S18 | https://registry.npmjs.org/@xterm%2Fxterm/latest | @xterm/xterm 6.0.0: MIT, zero runtime deps, 5,921,599 B unpacked |
| S19 | https://api.github.com/repos/xtermjs/xterm.js/releases/latest | xterm.js 6.0.0 release, 2025-12-22; canvas renderer removed; ESM; OSC 52 |
| S20 | https://api.github.com/repos/xtermjs/xterm.js | xterm.js repo metadata: last push, 21,405 stars, 358 open issues |
| S21 | https://api.deps.dev/v3alpha/systems/npm/packages/%40xterm%2Fxterm/versions/6.0.0 | deps.dev @xterm/xterm 6.0.0: no advisories |
| S22 | https://registry.npmjs.org/@xterm%2Faddon-fit/latest | @xterm/addon-fit 0.11.0: MIT, zero deps, 20,727 B |
| S23 | https://api.deps.dev/v3alpha/systems/npm/packages/%40xterm%2Faddon-fit/versions/0.11.0 | deps.dev @xterm/addon-fit 0.11.0: no advisories |
| S24 | https://registry.npmjs.org/@xterm%2Faddon-webgl/latest | @xterm/addon-webgl 0.19.0: MIT, zero deps, 2,358,509 B |
| S25 | https://registry.npmjs.org/@xterm%2Faddon-web-links/latest | @xterm/addon-web-links 0.12.0: MIT, zero deps, 46,676 B |
| S26 | https://registry.npmjs.org/@xterm%2Faddon-attach/latest | @xterm/addon-attach 0.12.0: MIT, WebSocket bridge, 19,723 B |
| S27 | https://registry.npmjs.org/@xterm%2Faddon-clipboard/latest | @xterm/addon-clipboard 0.2.0: MIT, `js-base64 ^3.7.5`, 69,293 B |
| S28 | https://registry.npmjs.org/@xterm%2Faddon-image/latest | @xterm/addon-image 0.9.0: MIT, 718,554 B |
| S29 | https://registry.npmjs.org/@xterm%2Faddon-serialize/latest | @xterm/addon-serialize 0.14.0: MIT, 205,802 B |
| S30 | https://registry.npmjs.org/@xterm%2Faddon-search/latest | @xterm/addon-search 0.16.0: MIT, 838,673 B |
| S31 | https://registry.npmjs.org/@xterm%2Faddon-unicode11/latest | @xterm/addon-unicode11 0.9.0: MIT, 550,989 B |
| S32 | https://registry.npmjs.org/@xterm%2Faddon-canvas/latest | @xterm/addon-canvas 0.7.0: MIT, peer `@xterm/xterm ^5.0.0`, 540,692 B |
| S33 | https://registry.npmjs.org/@xterm%2Faddon-ligatures/latest | @xterm/addon-ligatures 0.10.0: MIT, `font-finder` + `font-ligatures`, 1,055,931 B |
| S34 | https://registry.npmjs.org/@xterm%2Faddon-web-fonts/latest | @xterm/addon-web-fonts 0.1.0: MIT, peer `@xterm/xterm ^6.1.0-beta.86`, 36,202 B |
| S35 | https://registry.npmjs.org/@xterm%2Faddon-unicode-graphemes/latest | @xterm/addon-unicode-graphemes 0.4.0: MIT, experimental, 618,063 B |
| S36 | https://learn.microsoft.com/en-us/windows/console/createpseudoconsole | `CreatePseudoConsole`: Windows 10 1809 minimum; UTF-8 stream; flags |
| S37 | https://learn.microsoft.com/en-us/windows/console/closepseudoconsole | `ClosePseudoConsole`: `CTRL_CLOSE_EVENT`, drain, termination of clients |
| S38 | https://learn.microsoft.com/en-us/windows/console/creating-a-pseudoconsole-session | ConPTY session lifecycle and the `PSEUDOCONSOLE_INHERIT_CURSOR` deadlock warning |
| S39 | https://devblogs.microsoft.com/commandline/windows-command-line-introducing-the-windows-pseudo-console-conpty/ | ConPTY introduction: closing terminates the console host and attached clients |
| S40 | https://rustsec.org/advisories/ | RustSec list: RUSTSEC-2022-0015 (`pty` unmaintained), RUSTSEC-2025-0154 (`replit_ruspty` malicious) |
| S41 | https://rustsec.org/advisories/RUSTSEC-2022-0008.html | `windows` unsoundness patched >=0.32.0; 0.54 unaffected |
| S42 | https://security.snyk.io/package/npm/%40xterm%2Fxterm | Snyk @xterm/xterm: no direct vulnerabilities; latest 6.0.0 |
| S43 | https://github.com/advisories/GHSA-mc23-976p-j42x | CVE-2019-0542: historical unscoped `xterm`; patched in 3.8.1/3.9.2/3.10.1; not 6.0.0 |
| S44 | https://github.com/xtermjs/xterm.js/pull/4220 | OSC 52 support and the opt-in `allowClipboardAccess`/clipboard addon |
| S45 | https://github.com/xtermjs/xterm.js/discussions/5301 | OSC 8 `linkHandler` and the direct-open behaviour of `addon-web-links` |
| S46 | https://raw.githubusercontent.com/xtermjs/xterm.js/6.0.0/typings/xterm.d.ts | xterm 6.0.0 typings: `linkHandler`, `windowOptions`, `allowProposedApi` |
| S47 | https://xtermjs.org/docs/api/terminal/interfaces/iterminaloptions/ | `ITerminalOptions` reference: `linkHandler`, `windowOptions` |
| S48 | https://github.com/mcaden/arborist/pull/218 | Third-party report: portable-pty 0.9 answers DSR and keeps the writer open on Windows |
| S49 | `docs/DECISIONS.md` (worktree HEAD `b4549c3`) | D23, D26, D57, D70, D71, D75, D78, D81 |
| S50 | `docs/security/THREAT_MODEL.md` (worktree HEAD `b4549c3`) | Actors, assets, Option B, Medium/Low boundaries |
| S51 | `AGENTS.md` (worktree HEAD `b4549c3`) | Permanent safety rules, especially rule 1 and no elevation |
| S52 | `apps/desktop/src-tauri/src/main.rs`, `capabilities/default.json` (HEAD `b4549c3`) | Existing commands, endpoint validation, `main` window, `core:default` |
| S53 | `apps/desktop/src-tauri/Cargo.toml`, `Cargo.lock` (HEAD `b4549c3`) | Tauri 2.13.0, `webview2-com 0.39.1`, edition 2021 |
| S54 | `src/command_center/api.py` (HEAD `b4549c3`) | `/v1/projects`, `/v1/projects/{id}/snapshot`, project `repo` and task `worktree` fields |
| S55 | `apps/desktop/package.json` (HEAD `b4549c3`) | Existing React/Vite/Vitest and `@tauri-apps/api ^2.13.0` |
| S56 | `apps/desktop/src/api/bridge.ts` (HEAD `b4549c3`) | Existing `invoke` argument naming (camelCase) |

## Appendix A: proposed pins (not applied)

```toml
# apps/desktop/src-tauri/Cargo.toml — proposed, not applied by R2WA
conpty = "=0.7.0"
```

```json
// apps/desktop/package.json — proposed, not applied by R2WA
"@xterm/xterm": "6.0.0",
"@xterm/addon-fit": "0.11.0"
```

Optional, only after a measured need and a separate approval:

```json
"@xterm/addon-webgl": "0.19.0"
```

No `@xterm/addon-attach`, `addon-web-links`, `addon-clipboard`, `addon-image`, `addon-serialize`,
`addon-ligatures`, `addon-canvas`, `addon-web-fonts`, or `addon-unicode-graphemes`.
