# IDE integrations: VS Code, Visual Studio, JetBrains IDEs and Trae (R7D / UN5)

**Research date:** 2026-12-06. **Web access:** yes. The official pages in §2 were reached in this session by direct
fetch or through the search provider, all on 2026-12-06. **Scope:** documentation and repository research only. No
extension was created, built, installed or run; no IDE was launched; no dependency was added; no provider was
called. Related: `docs/ARCHITECTURE.md`, `docs/security/THREAT_MODEL.md`, `docs/security/FINDINGS_REGISTER.md`,
DECISIONS D23 (local API), D26 (positive-path tests), D36 (command inbox), D49 (issuer), D50 (execution options),
D53 (goals), D72 (loopback parsing), D75 (Low-integrity state), D90 (owner approvals).

**Labels**

- **[repo]** read from this repository in this session (file and line noted).
- **[docs]** stated in an official vendor page in §2, accessed 2026-12-06.
- **[recommendation]** my engineering or product recommendation; not a vendor fact.
- **[unverified]** could not be established from the repository or official documentation in this session.

**Answer in one paragraph.** A read-only IDE integration is feasible today with **no API change**: each IDE
extension reads the local API endpoint file, sends `Authorization: Bearer <token>` to `http://127.0.0.1:<port>`,
and renders the existing read model (projects, tasks, runs, events, goals, diff, file, previews). The extension must
not become a second orchestrator, must not add IDE origins to the API, and must not expose owner-authority commands.
Start with one dependency-free VS Code extension packaged as a `.vsix`, load the same package in Trae for
verification, and add Visual Studio and JetBrains shells only after the read contract is stable. Actions come later
and only in the lower tiers; approvals, billing and security commands stay out of the IDE.

**Sourced claims:** 40 (F1–F40). **Unverified claims:** 8 (U1–U8). The count is mechanical: one row per claim in §3
and §10; the report verifies it with a command.

---

## 1. What the repository already provides [repo]

The IDE work does not need a new backend. The local API already exposes the read model and the owner-command
inbox, and the desktop shell already demonstrates the client pattern.

| # | Repository fact | Evidence |
|---|---|---|
| R1 | The local API is version 1, binds **127.0.0.1 only**, and requires `Authorization: Bearer <token>` on every request. The token is random per server instance. | `src/command_center/api.py:1-15`, `:783-818`, `:1136-1145` |
| R2 | The API writes the URL and token to `<data root>/api/endpoint.json`. The desktop shell reads that file, validates the URL as exactly `http://127.0.0.1:<port>`, and injects the bearer header itself; the webview never sees the token. | `apps/desktop/src-tauri/src/main.rs:28-83` |
| R3 | The Host header must name `127.0.0.1` or `localhost`; an `Origin` header, when present, must be in `DEFAULT_ORIGINS`, currently only `tauri://localhost`, `http://tauri.localhost`, `https://tauri.localhost`; there is no CORS wildcard. | `api.py:64`, `:783-827` |
| R4 | The read model includes `GET /v1/projects`, `/snapshot`, `/events`, `/stream`, `/commands`, `/conversation`, `/execution`, `/goals`, `/goals/tree`, `/tasks/{task}/tree`, `/tasks/{task}/file`, `/tasks/{task}/diff`, `/tasks/{task}/spec`, `/visual`, `/visual/{capture}/image`, `/tasks/{task}/previews`, and `/v1/host`. | `api.py:17-41`, `:972-1046` |
| R5 | `/snapshot` already carries tasks (from the authoritative `tasks.json`) and runs (from the event store), plus supervisor liveness, lease, drift and `auth_hold`. `/tasks/{task}/diff` returns bounded unified patch text marked `trust: untrusted`. | `api.py:257-300`, `:710-753` |
| R6 | The only project-state writes from clients are the durable command inbox (`POST /commands`), preview start/stop, and remote-device confirmation. A command is only **accepted** (202); the supervisor executes it later and records `accepted → executing → succeeded / failed / rejected`. | `api.py:38-41`, `src/command_center/commands.py:1-7` |
| R7 | Command kinds and owner-only kinds are closed and validated. `OWNER_ONLY` contains `approve`, `set_model`, `set_capacity`, `set_execution`, `goal_review`, `goal_edit`, `goal_cancel`, `new_principal_session`. | `commands.py:18-48`, `:76-78` |
| R8 | The gateway (mobile remote channel) is a separate loopback-only process with a fixed narrow route table, per-device HMAC authentication, pairing/confirmation, replay protection and command tiers. It "never proxies or reveals the local API or its token". | `src/command_center/gateway.py:1-22`, `:55-64` |
| R9 | Local resource limits: at most 8 concurrent SSE streams and 60 `POST /commands` per client host per minute, both applied after authentication. | `api.py:68-74`, `:854`, `:1089-1100` |
| R10 | The threat model records **N1**: the API token is readable by every same-user process, and any holder submits commands recorded as the constant issuer `desktop` (owner). D75 makes the labelled state and token unreadable to **Low** processes, but not to **Medium** agents or ordinary same-user programs. | `docs/security/FINDINGS_REGISTER.md:39`, `docs/security/THREAT_MODEL.md:8-30`, `docs/security/CAPABILITY_BROKER.md:20` |

Consequences that follow directly from R1–R10:

- A read-only extension needs **no new endpoint and no API change**. It needs the token, because even GETs are
  authenticated.
- An extension cannot get a stronger guarantee than the desktop: it runs as the same user at Medium integrity, so
  reading `endpoint.json` makes it owner-equivalent for the API. That is the central security decision in §6.
- The remote gateway is the wrong transport. It is built for paired mobile devices, not for a local editor; using it
  would add device pairing, a network path and a second authentication system to reach data that the local API
  already serves.

---

## 2. Sources

All accessed **2026-12-06**.

| ID | Official source | What it is used for |
|---|---|---|
| S1 | https://code.visualstudio.com/api/advanced-topics/extension-host | VS Code extension-host configurations and runtimes |
| S2 | https://code.visualstudio.com/api/references/vscode-api | `ExtensionContext.secrets` and `SecretStorage` |
| S3 | https://code.visualstudio.com/api/extension-capabilities/common-capabilities | Storage options; SecretStorage uses Electron safeStorage (desktop) / DKE (web); state stores are plaintext |
| S4 | https://code.visualstudio.com/api/extension-guides/webview | Webview isolation, `enableScripts`, `asWebviewUri`, `localResourceRoots`, message passing, CSP guidance |
| S5 | https://code.visualstudio.com/api/working-with-extensions/publishing-extension | `vsce`, `.vsix` packaging, Marketplace, `engines.vscode` |
| S6 | https://code.visualstudio.com/docs/configure/extensions/extension-runtime-security | Marketplace signing and publisher trust |
| S7 | https://code.visualstudio.com/api/references/commands | Built-in `vscode.openFolder` and `vscode.diff` commands |
| S8 | https://code.visualstudio.com/docs/configure/command-line | `code --diff`, `code --goto` |
| S9 | https://code.visualstudio.com/license | VS Code product licence; source is MIT |
| S10 | https://github.com/microsoft/vscode/blob/main/LICENSE.txt | Code - OSS MIT licence |
| S11 | https://aka.ms/VSMarketplace-ToU | Microsoft Visual Studio Marketplace Terms of Use: use is limited to In-Scope Microsoft products |
| S12 | https://learn.microsoft.com/en-us/visualstudio/extensibility/visualstudio-extensibility/overview/what-is-vs-extensibility?view=visualstudio | VisualStudio.Extensibility out-of-process model and benefits |
| S13 | https://learn.microsoft.com/en-us/visualstudio/extensibility/visualstudio-extensibility/get-started/create-your-first-extension?view=vs-2022 | Out-of-process extension runs outside the VS process |
| S14 | https://learn.microsoft.com/en-us/visualstudio/extensibility/signing-vsix-packages?view=vs-2022 | VSIX signing; self-issued certificates not accepted by the Marketplace |
| S15 | https://learn.microsoft.com/en-us/visualstudio/extensibility/walkthrough-publishing-a-visual-studio-extension?view=vs-2022 | VSIX build and Visual Studio Marketplace publishing |
| S16 | https://learn.microsoft.com/en-us/visualstudio/extensibility/visualstudio-extensibility/ship/overview?view=vs-2022 | VSIX package format; both extension models use it |
| S17 | https://learn.microsoft.com/en-us/visualstudio/ide/reference/diff?view=visualstudio | `devenv /Diff` |
| S18 | https://learn.microsoft.com/en-us/visualstudio/ide/finding-and-using-visual-studio-extensions?view=vs-2022 | Marketplace signature and verification |
| S19 | https://github.com/microsoft/VSExtensibility | VisualStudio.Extensibility repository is MIT |
| S20 | https://learn.microsoft.com/en-us/visualstudio/extensibility/visual-studio-sdk?view=vs-2022 | Visual Studio SDK is an optional Visual Studio component |
| S21 | https://visualstudio.microsoft.com/license-terms/ | Visual Studio licence terms directory |
| S22 | https://plugins.jetbrains.com/docs/intellij/welcome.html | IntelliJ Platform Plugin SDK |
| S23 | https://plugins.jetbrains.com/docs/intellij/intellij-platform.html | IntelliJ Platform is Apache-2.0 and supports plugins |
| S24 | https://plugins.jetbrains.com/docs/intellij/publishing-plugin.html | Publishing to JetBrains Marketplace |
| S25 | https://plugins.jetbrains.com/docs/intellij/plugin-signing.html | Author signing and Marketplace countersigning |
| S26 | https://plugins.jetbrains.com/docs/intellij/tools-intellij-platform-gradle-plugin-tasks.html | `signPlugin`, `verifyPlugin`, `verifyPluginSignature` |
| S27 | https://plugins.jetbrains.com/docs/marketplace/jetbrains-marketplace-approval-guidelines.html | Plugin Verifier is required for compatibility |
| S28 | https://plugins.jetbrains.com/docs/intellij/custom-plugin-repository.html | Custom plugin repository (private distribution) |
| S29 | https://plugins.jetbrains.com/docs/marketplace/legal-agreements.html | Marketplace Developer Agreement and Developer EULA |
| S30 | https://plugins.jetbrains.com/docs/intellij/persisting-sensitive-data.html | `PasswordSafe` and OS-specific credential storage |
| S31 | https://www.jetbrains.com/help/idea/command-line-differences-viewer.html | `idea diff` |
| S32 | https://docs.trae.ai/ide/manage-extensions | Trae extension installation, VS Code Marketplace `.vsix`, local VSIX, API-version caveat |
| S33 | https://docs.trae.ai/ide/get-started-with-trae-desktop?_lang=en | Trae IDE window supports VS Code extensions |
| S34 | https://open-vsx.org/about | Open VSX is a vendor-neutral registry for VS Code extensions |
| S35 | https://www.eclipse.org/legal/open-vsx-registry-faq/ | Open VSX Publisher Agreement and licensing requirement |
| S36 | https://learn.microsoft.com/en-us/dotnet/standard/security/how-to-use-data-protection | .NET DPAPI `ProtectedData` |
| S37 | https://learn.microsoft.com/en-us/windows/win32/secauthn/credentials-management | Windows Credentials Management API |
| S38 | https://code.visualstudio.com/api/extension-guides/workspace-trust | Workspace Trust (extensions may be restricted in untrusted workspaces) |
| S39 | https://plugins.jetbrains.com/docs/intellij/plugin-class-loaders.html | Each IntelliJ plugin has a dedicated class loader |
| S40 | https://www.jetbrains.com/legal/docs/plugins_site/plugin_marketplace/ | JetBrains Marketplace Agreement: third-party plugin use is governed by its licence |

---

## 3. Sourced facts

### 3.1 VS Code

| ID | Fact | Source |
|---|---|---|
| F1 | Extensions run in an **Extension Host**. On desktop, the local host is a Node.js process on the user's machine; web extensions run in a browser WebWorker; a remote host may run in a container, SSH host or Codespace. | S1 |
| F2 | An extension can declare `extensionKind` to say it must run near the UI (`ui`) or where the workspace is (`workspace`). In a remote configuration there may be no local extension host. | S1 |
| F3 | `ExtensionContext.secrets` is a `SecretStorage` for sensitive values; it is stored encrypted and is **not synced across machines**. | S2 |
| F4 | On VS Code desktop, SecretStorage uses Electron's `safeStorage`; on VS Code for the Web it uses Double Key Encryption. | S3 |
| F5 | `workspaceState` and `globalState` are for key/value state and are **not** a secret store; the documentation recommends `secrets` for passwords and other secrets. | S3 |
| F6 | A webview is an isolated iframe. Scripts are disabled unless `enableScripts: true`; local files are loaded through `webview.asWebviewUri`; `localResourceRoots` limits which local roots may be loaded. | S4 |
| F7 | Webview scripts do not have the VS Code API; extension and webview communicate by message passing. | S4 |
| F8 | Official webview guidance: set a content security policy such as `default-src 'none'`, re-enable only what is needed, sanitize user input, and do not rely on sanitization alone. | S4 |
| F9 | Extensions are packaged as `.vsix` with `vsce package`; `vsce` is the command-line tool for packaging, publishing and managing VS Code extensions. | S5 |
| F10 | `engines.vscode` in `package.json` declares the VS Code versions an extension is compatible with. | S5 |
| F11 | The Visual Studio Marketplace signs all extensions when they are published, and VS Code verifies that signature at install. | S6 |
| F12 | Since VS Code 1.97, installing a third-party extension prompts the user to trust the publisher; a publisher installed from the command line is not automatically trusted. | S6 |
| F13 | VS Code has built-in commands `vscode.openFolder` and `vscode.diff`. | S7 |
| F14 | The `code` CLI supports `--diff <file1> <file2>` and `--goto <file:line[:character]>`. | S8 |
| F15 | The VS Code **product** is under a Microsoft product licence; the `microsoft/vscode` source ("Code - OSS") is MIT. | S9, S10 |
| F16 | The Microsoft Visual Studio Marketplace Terms of Use say Marketplace offerings are intended for use only with In-Scope Products and Services (Visual Studio, VS Code, GitHub Codespaces, Azure DevOps and successors). | S11 |

### 3.2 Visual Studio

| ID | Fact | Source |
|---|---|---|
| F17 | VisualStudio.Extensibility runs extensions **out of process** from Visual Studio; it is the recommended model for new extensions, and isolating extension failures is stated as a reliability benefit. | S12, S13 |
| F18 | Visual Studio extensions are distributed as **VSIX** packages; both VisualStudio.Extensibility and VSSDK extensions use the same VSIX format. | S16 |
| F19 | Visual Studio extensions are built as VSIX projects and published to the Visual Studio Marketplace; `VsixPublisher.exe` is the command-line publisher. | S15 |
| F20 | VSIX signing is optional but recommended; self-issued certificates are **not accepted** by the Visual Studio Marketplace. | S14 |
| F21 | The Visual Studio Marketplace signs all extensions when they are published, and Visual Studio verifies the signature at install. | S18 |
| F22 | `devenv /Diff SourceFile TargetFile [SourceDisplayName [TargetDisplayName]]` compares two files in Visual Studio. | S17 |
| F23 | The VisualStudio.Extensibility repository is MIT-licensed; the Visual Studio SDK is an optional component installed with Visual Studio and is governed by the Visual Studio licence terms. | S19, S20, S21 |

### 3.3 JetBrains IDEs

| ID | Fact | Source |
|---|---|---|
| F24 | Third parties extend JetBrains IDEs through the **IntelliJ Platform Plugin SDK**. | S22 |
| F25 | The IntelliJ Platform is open source under the **Apache License 2.0**. | S23 |
| F26 | Plugins can be published to the **JetBrains Marketplace**; a **custom plugin repository** (`updatePlugins.xml` over HTTPS) is supported for private or non-Marketplace distribution. | S24, S28 |
| F27 | Plugin signing is a two-step process: the author signs the distribution, then the Marketplace verifies and countersigns it. A missing or revoked certificate produces an install-time warning. The Gradle `signPlugin` task performs author signing. | S25, S26 |
| F28 | The **Plugin Verifier** checks binary compatibility with IDE builds; Marketplace approval guidelines require compatibility to be verified with it. The Gradle `verifyPlugin` task runs it. | S27, S26 |
| F29 | `PasswordSafe` stores credentials in OS-specific storage: a KeePass-format file on Windows, Keychain on macOS, and Secret Service/libsecret on Linux. | S30 |
| F30 | `idea diff <file1> <file2>` opens the IDE's diff viewer from the command line. | S31 |
| F31 | Publishing to JetBrains Marketplace requires signing the Developer Agreement; use of a third-party plugin is governed by the publisher's Developer EULA or an open-source licence. | S29, S40 |

### 3.4 Trae

| ID | Fact | Source |
|---|---|---|
| F32 | Trae's IDE window is documented as supporting **VS Code extensions**. | S33 |
| F33 | Trae extensions can be installed from the TRAE extension store, from the VS Code Marketplace by manually downloading a `.vsix`, or by importing a local `.vsix`. | S32 |
| F34 | Trae's documentation warns that an extension version which depends on APIs from a newer VS Code may be incompatible with Trae and suggests installing an older version. | S32 |
| F35 | Platform-specific extensions (for example C/C++) cannot be installed from the TRAE store by that method; the user must download the matching platform VSIX. | S32 |
| F36 | The reviewed TRAE documentation does not describe a public plugin-publishing programme, publisher terms, review process or VSIX signing requirement. | S32, S33 (documentation review; absence) |

### 3.5 Neutral registry and OS secret storage

| ID | Fact | Source |
|---|---|---|
| F37 | Open VSX is a vendor-neutral, open registry for VS Code extensions, operated by the Eclipse Foundation; it is used by environments that support VS Code extensions. | S34 |
| F38 | Open VSX publishers must sign the Eclipse Open VSX Publisher Agreement; every extension must be licensed; there are no registry fees. | S35 |
| F39 | .NET `System.Security.Cryptography.ProtectedData` exposes Windows DPAPI and can encrypt for the current user or the local machine. | S36 |
| F40 | Windows provides a Credentials Management API for storing credentials; .NET DPAPI and the Windows credential store are both available to a Visual Studio extension. | S37, S36 |

---

## 4. Integration architecture [recommendation]

### 4.1 One read contract, thin IDE shells, no second orchestrator

NEXUS stays IDE-independent. An IDE integration is an **optional client** of the same local API that the desktop
uses; it is never a dependency of the supervisor, workers, goals or the desktop. Three thin shells can share one
written contract and one conformance checklist:

| IDE family | Shell | Language / runtime | Reuse |
|---|---|---|---|
| VS Code and Trae | one extension package (`.vsix`) | TypeScript/JavaScript on the VS Code extension API; Node.js local host | same package, verified separately in Trae |
| Visual Studio | VSIX using VisualStudio.Extensibility (out of process) | .NET | shared JSON contract and test vectors |
| JetBrains IDEs | IntelliJ Platform plugin | JVM/Kotlin or Java | shared JSON contract and test vectors |

**Do not** create a NEXUS sidecar daemon, MCP server or new gateway for the IDE. A daemon would duplicate the
token, create another process to own and audit, and become a second integration surface. The API is already local,
authenticated and rate-limited. If duplication later becomes a real cost, the correct refactor is a small shared
contract test suite, not a new privileged process.

### 4.2 Client sequence (all IDEs)

1. **Discover.** Read `%USERPROFILE%\.dcc\api\endpoint.json`, or `<DCC_DATA_ROOT>\api\endpoint.json` when
   `DCC_DATA_ROOT` is set. The file has `url`, `token`, `pid`, `api_version` (R2).
2. **Validate.** Parse the URL; accept only scheme `http`, host exactly `127.0.0.1` (or `localhost`), an explicit
   numeric port, no user-info, path, query or fragment. Mirror the desktop's exact check (R2) and the repository's
   D72/G8 rule: parse, never prefix-match.
3. **Call.** Send `GET`/`POST` to `<url>/v1/...` with `Authorization: Bearer <token>`. Do not send an `Origin`
   header. Disable system proxies for loopback and never follow redirects.
4. **Recover.** On connection refused, a 401, or a changed port, re-read the endpoint file once and retry once.
   A restarted API has a new token; a cached token is invalid. Never fall back to another port, host or gateway.
5. **Dispose.** Clear the token from memory when the extension deactivates; never write it to settings, state,
   logs, telemetry or the webview.

The API's Host check (R3) is satisfied by a normal loopback request. The Origin check is not exercised when the
client does not send `Origin`; that is deliberate, not an allow-list bypass: the extension host is not a browser
origin, and the extension must not put the token in a browser context.

### 4.3 Read views and the endpoints behind them

| View | Data | Endpoint |
|---|---|---|
| Projects and health | registered projects, supervisor liveness, API version | `GET /v1/projects`, `GET /v1/health` |
| Tasks and runs | task state, attempts, branch, worktree, priority, session id; runs with exit codes and times | `GET /v1/projects/{id}/snapshot` |
| Activity / audit | events after a sequence, content for an event | `GET /events?after=`, `GET /events/{seq}/content` |
| Live updates | replay then live event stream | `GET /stream?after=` (one of 8 streams, R9) |
| Review | unified patch, commit list, file stats, integrated-merge label | `GET /tasks/{task}/diff` |
| File navigation | committed file text at `branch` or `base`, bounded, marked untrusted | `GET /tasks/{task}/tree`, `/file` |
| Goals | goals, criteria, evidence, tree | `GET /goals`, `/goals/tree` |
| Commands | accepted/executing/succeeded/failed/rejected command records | `GET /commands`, `/commands/{id}` |
| Owner conversation | owner messages and principal activity, text inline and untrusted | `GET /conversation` |
| Visual review | captures and annotated images | `GET /visual`, `/visual/{capture}/image` |
| Previews | configured previews and task status | `GET /tasks/{task}/previews` |

All response text that originates from workers, providers, repositories or owners is **untrusted**. Render it as
text only; no HTML, Markdown-to-HTML, link auto-opening or script evaluation. The API itself labels the file, spec,
diff and content payloads `trust: untrusted` (R5).

### 4.4 Opening a project, worktree, file or diff

This is the part that is genuinely IDE-specific; keep it thin and optional.

- **VS Code / Trae:** use the built-in commands `vscode.openFolder` with a `file:` URI and
  `{ forceNewWindow: true }` for a worktree, `vscode.window.showTextDocument` for a file, and `vscode.diff` with two
  URIs for a side-by-side comparison (F13). The CLI fallback is `code --diff` / `--goto` (F14). Trae's own CLI was
  not verified; do not assume the `code` flag names are identical.
- **Visual Studio:** from an out-of-process extension, use the VS API if it exposes the operation, or launch
  `devenv /Diff` for a comparison (F22). The out-of-process API's editor coverage is explicitly incomplete for some
  advanced features, so a hybrid in-process component may be needed for deep editor integration; that is a design
  decision for the Visual Studio slice, not for the shared read client.
- **JetBrains:** the platform APIs can open an editor and show a diff; the dependency-free fallback is
  `idea diff <file1> <file2>` (F30). A plugin should use the platform API where possible and the launcher only as
  an explicit, owner-visible fallback.

For the first slice, **do not open arbitrary paths supplied by task text**. Paths must come from the API's
registry-derived fields (`worktree`, task tree entries) and must be validated as inside the project/worktree. A diff
is shown either as the API's patch text in a read-only virtual document or as two `task_file` documents; both keep
untrusted text as text.

### 4.5 Refresh strategy

- Poll `/snapshot` at a modest interval (for example 10–15 s) while a NEXUS view is visible, and on explicit
  refresh.
- Prefer `/events?after=<seq>` for incremental activity; use `/stream` only when the IDE view is open and the
  8-stream cap (R9) cannot be exhausted by multiple windows. Reconnect with the last delivered sequence.
- The extension must show **stale** data explicitly when the API is unreachable, rather than an empty "no tasks"
  state. A disconnected API is the normal state when NEXUS is not running.

---

## 5. Read-only views versus actions, and confirmation tiers [recommendation]

### 5.1 What belongs in an IDE

An IDE is good at: seeing the state of the work that touches the open repository, navigating to a worktree/file,
reading a diff, and starting a review. It is bad at: being the authority for approvals, billing, provider routing,
security policy or the owner's identity. Those are owner decisions with a different trust requirement and a
different audit trail.

Therefore:

- **Ship read-only first.** Tasks, runs, events, goals, diff, files, previews, command history and conversation.
- **Add only low-consequence controls later**, if the read-only extension proves useful. Every control must show
  the difference between **accepted** and **executed** (R6).
- **Never expose owner-only or billing/security commands in the IDE.** The API cannot distinguish an owner from a
  same-user extension holding the token (R10, N1).

### 5.2 Confirmation tiers

These are IDE UX tiers, not the gateway's remote tiers. A local owner process is not a remote device, so the
gateway's refusal of "restricted" commands remotely is not the model here; the model is: the IDE is convenient,
but it is not the owner's strongest channel.

| Tier | Command kinds | IDE UI | Why |
|---|---|---|---|
| **T0 — View** | all `GET` endpoints | none | no state change |
| **T1 — Routine, bounded** | `pause`, `resume`, `set_priority`, `goal_pause`, `goal_resume`, `visual_capture` | one click; toast shows command id and "accepted"; refresh to observe execution | reversible or bounded; no owner authority |
| **T2 — Run-affecting** | `drain`, `stop`, `cancel_task`, `cancel_principal`, `emergency_stop`, `set_task_state`, `owner_message`, `visual_feedback` | modal naming the exact task/run and consequence; `emergency_stop` requires typing `STOP`; `owner_message` requires an explicit Send and states that the text reaches the principal as untrusted text | interrupts or redirects work; no undo; a mistaken click is expensive |
| **T3 — Owner authority** | `approve` (plan release and write-scope acceptance), `set_model`, `set_capacity`, `set_execution`, `new_principal_session`, `goal_create`, `goal_edit`, `goal_cancel`, `goal_review`, `visual_review` | **not in the IDE** until a per-client credential and issuer exist; desktop owner channel only | approvals, billing route, capacity and security are the owner's; the API currently records any token holder as `desktop`/owner (R10) |

Two guardrails for any future action support:

1. **No silent retry of a command.** `command_id` is the idempotency key; generate it once per user action and
   never reuse it across a retry of a *different* action.
2. **Show the outcome.** Accepted (202) is not success. The extension must read `/commands/{id}` or events and show
   `executing`, `succeeded`, `failed` or `rejected`, including a stable error code; never manufacture success.

### 5.3 What not to put in an IDE even after actions exist

- Approving a plan or a write-scope violation (`approve` with `scope:` or `plan:`).
- Changing the model, capacity or execution profile.
- Creating/editing/cancelling goals or recording an owner review.
- Starting a new principal session.
- Visual review decisions.
- Any remote-device pairing or confirmation.
- Any terminal, preview launcher or file-write capability. The desktop's terminal is explicitly not reachable
  through the API or gateway (D90); the IDE must not recreate it.

---

## 6. Security [recommendation, grounded in R1–R10 and F1–F40]

### 6.1 Trust model: the extension is owner-equivalent

Every candidate IDE runs the extension under the owner's Windows account. VS Code's local extension host is a
Node.js process on the same machine (F1); Visual Studio's preferred model runs the extension out of process (F17);
a JetBrains plugin is loaded by the IDE with its own class loader (S39). None of these is a security boundary
against the API: the threat model treats every same-user process at Medium integrity as able to read the token and
state (R10).

Because the token is readable by any same-user process (R10/N1), an extension that holds the token can issue every
API request, including `POST /commands`. The extension's own code is therefore part of the trusted computing base
for the API. This is exactly why:

- the first extension is **read-only by construction** — no command POST code path is shipped;
- the dependency surface is minimal and no dependency may execute remote code;
- the extension is distributed through a signed or verified channel and pinned by version;
- the webview never receives the token;
- a future per-client, least-privilege token is an explicit API change, not a workaround.

This is a cooperative boundary, not an enforced one. State it in the extension's README and in the marketplace
listing. Do not claim that an IDE extension is a sandbox.

### 6.2 Token handling per IDE

**Preferred v1 (all IDEs): do not store the token.** Read `endpoint.json` on activation and after an auth failure,
keep it only in memory, and clear it on deactivate. The token rotates with the API server instance (R1), so a
persisted copy is both a secret to protect and a stale value to debug.

If a future design issues a **per-extension credential** (recommended before any write action), store it in the
platform's own secret store:

| IDE | Store | Notes |
|---|---|---|
| VS Code | `context.secrets` (`SecretStorage`) | encrypted, platform-specific, not synced (F3, F4). Never `globalState`/`workspaceState` (F5). |
| Visual Studio | Windows DPAPI `ProtectedData` with `CurrentUser`, or Windows Credential Manager | DPAPI is the documented .NET mechanism (F39, F40). Do not write a plaintext settings file. |
| JetBrains | `PasswordSafe` | OS-specific storage; Windows uses a KeePass-format file (F29). |
| Trae | VS Code-compatible `context.secrets` **if present** | Trae documents VS Code extension support (F32) but does not document SecretStorage behaviour; treat as **unverified** (U1) and fail closed (refuse to persist) if the API is absent. |

Never put the token in `package.json` settings, a workspace file, a `.env`, a log line, an error message, telemetry,
a webview message, or a URL query parameter. Redact `Authorization` in any diagnostic.

### 6.3 Allowed origins: keep the allow-list unchanged

The API accepts an `Origin` only if it is in `DEFAULT_ORIGINS`, which today contains only the three Tauri origins
(R3). **Do not add IDE origins.** Concretely:

- Do not add `vscode-webview://*`, `vscode-file://*`, `jetbrains://*`, `devenv://*`, `null`, or `*`.
- Do not weaken the Host check or the loopback bind.
- The extension host calls the API as a local HTTP client without an `Origin` header. The request is authenticated
  by the bearer token, not by a browser origin.
- A webview never calls the API. It receives already-fetched, already-untrusted data from the extension host by
  message passing (F7).

If a future IDE genuinely needs a browser-origin call, that is an API change with a named origin, a threat-model
update and a positive-path test (D26) — not a wildcard.

### 6.4 Webview CSP and untrusted text

If a webview is used for a rich task list or diff viewer:

- Start from `default-src 'none'`.
- Allow only the extension's own webview source for scripts/styles/images:
  `script-src ${webview.cspSource}; style-src ${webview.cspSource}; img-src ${webview.cspSource} data:;`
- Set `connect-src 'none'` so the webview cannot reach the API, a provider or the internet. The extension host owns
  all network access.
- Set `localResourceRoots` to the extension's media directory only (F6).
- No inline scripts or styles; no `unsafe-inline`; no remote fonts, images or scripts.
- Render every API-derived string with `textContent` / React text nodes. No `innerHTML`, `dangerouslySetInnerHTML`,
  `document.write`, `eval` or dynamic `Function`.
- Do not make links clickable automatically; if a link is offered, require an explicit owner action and show the
  full URL. Never auto-open a path or URL from task text.

### 6.5 Why the remote gateway is excluded

The gateway is a separate mobile channel (R8): loopback listener, paired devices, per-request HMAC, nonce/clock
checks, a fixed narrow route table, tiered commands and its own audit chain. It never proxies or reveals the local
API or its token. Using it from an IDE would:

1. add a **device identity and pairing ceremony** to a local editor;
2. route local IDE traffic through the **remote** trust model, including the restricted-command refusal, without
   giving the owner any benefit;
3. expand the remote attack surface (pairing, device keys, audit chain) for a client that never leaves the machine;
4. require new gateway routes or a proxy for read views the gateway does not expose, and a change to a security
   component;
5. contradict the R7 instruction that the remote gateway is not used.

The correct transport is the local API over loopback with the existing bearer token.

### 6.6 Supply chain and least privilege

- Pin the extension's dependencies; prefer zero runtime dependencies. The VS Code API itself is provided by the
  IDE; no npm runtime package is needed for HTTP, JSON or SSE.
- Publish an artifact that the marketplace signs or that the owner verifies (F11, F21, F27).
- Do not add telemetry, crash reporting or auto-update from a non-official URL.
- Do not read provider credential files, environment variables or the Kilo/Claude configuration. The extension only
  needs the NEXUS endpoint file.
- Respect Workspace Trust: a workspace can be untrusted, and an extension should state whether it works there
  (S38). NEXUS data does not depend on the open workspace, so a read-only view can work in a restricted mode, but
  file-opening commands should require trust.

---

## 7. Packaging, marketplaces, signing and licences

### 7.1 Per-IDE matrix

| IDE | Package | Build / publish | Marketplace(s) | Signing | SDK / API licence |
|---|---|---|---|---|---|
| **VS Code** | `.vsix` (F9) | `vsce package` / `vsce publish` (F9); `engines.vscode` pins compatibility (F10) | Visual Studio Marketplace (VS Code section); Open VSX is an alternative neutral registry (F37) | Marketplace signs every published extension; VS Code verifies at install (F11); publisher trust prompt (F12); no author signing required by the docs | VS Code product is proprietary (F15); source is MIT (F15); Marketplace ToU restricts use to In-Scope products (F16); Open VSX requires a Publisher Agreement and a licence (F38) |
| **Visual Studio** | `.vsix` (F18) | VSIX project, Release build; `VsixPublisher.exe` or Marketplace UI (F19) | Visual Studio Marketplace | Optional author signing with a CA certificate; self-issued certificates are rejected by the Marketplace (F20); Marketplace also signs every extension and VS verifies (F21) | VisualStudio.Extensibility repo is MIT (F23); VS SDK is an optional VS component under Visual Studio licence terms (F23) |
| **JetBrains IDEs** | plugin ZIP/JAR built with the IntelliJ Platform Gradle plugin (F24) | Gradle `buildPlugin` / `publishPlugin` (F24, F26) | JetBrains Marketplace; custom HTTPS repository for private distribution (F26) | Author signs with a key/certificate, Marketplace verifies and countersigns; unsigned/revoked certificate warns at install (F27); `signPlugin` (F27); `verifyPlugin` (F28) | IntelliJ Platform Apache-2.0 (F25); Marketplace Developer Agreement + Developer EULA (F31) |
| **Trae** | `.vsix` (F33) | Build the same VS Code package; install through TRAE store, VS Code Marketplace manual `.vsix`, or local VSIX (F33) | TRAE extension store; manual VSIX import; Open VSX as a neutral channel (F37) | TRAE docs do not state a signing requirement (F36; **unverified** U2) | TRAE docs do not state SDK/API licence terms for extensions (F36; **unverified** U2); the extension's own licence applies |

### 7.2 Trae compatibility: verified, with limits

- **Verified:** Trae documents that its IDE window supports VS Code extensions (F32) and documents installing
  extensions from the TRAE store, from the VS Code Marketplace via a manually downloaded `.vsix`, and from a local
  `.vsix` (F33).
- **Verified limitation:** Trae warns that an extension version depending on newer VS Code APIs may be incompatible;
  use an older version (F34). Platform-specific extensions cannot be installed from the store and need the matching
  platform VSIX (F35).
- **Do not assume:** API parity, SecretStorage, webview CSP enforcement, TreeView behaviour, command names or the
  `code` CLI are identical to VS Code. The package must be built with a conservative `engines.vscode`, avoid recent
  APIs and proposed APIs, and be smoke-tested in Trae. These are **unverified** (U1).
- **Licensing conflict to respect:** Trae documents downloading extensions from the Microsoft Marketplace, but the
  Microsoft Marketplace Terms of Use limit offerings to In-Scope Microsoft products (F16). For Trae, distribute
  **our own `.vsix`** (and, if Trae accepts it, publish to Open VSX) rather than pointing users at the Microsoft
  Marketplace endpoint. This is a legal risk, not a technical one; it does not affect using a locally built VSIX.

### 7.3 The repository has no licence yet

`NOTICE.md` says ownership and licensing are unconfirmed and that no licence is granted until the owner records
one; it also says not to publish the code before that confirmation. Therefore **no extension package may be
published** — not to any marketplace, not to Open VSX, not to a public URL — until the owner records a licence for
the repository and the extension. Private, local installation of a self-built `.vsix` for evaluation is a separate
decision for the owner.

### 7.4 Marketplace publishing accounts and identities

- VS Code: a Microsoft account and a Marketplace publisher id; Microsoft's publishing page notes that global
  Personal Access Tokens were retired on 2026-12-01 and recommends federated identity (S5). Do not build a new
  workflow around a PAT; check the current Marketplace guidance.
- Visual Studio: a Microsoft account and a Visual Studio Marketplace publisher; `VsixPublisher.exe` supports a PAT
  or OIDC trusted publishing (F19).
- JetBrains: a JetBrains Account/vendor account, the Developer Agreement, and a Developer EULA; first publication
  is manual (F26, F31).
- Trae: a TRAE developer/publisher account and its terms; not publicly documented (F36, U2).
- Open VSX: an Eclipse account, GitHub account linkage, Publisher Agreement, a namespace and a licence (F38).

---

## 8. Recommendation and minimal first slice

### 8.1 Recommendation

1. **Adopt the local API as the only transport.** No gateway, no sidecar, no new API surface for read-only.
2. **Build one read-only VS Code extension** with zero runtime dependencies, packaged as a `.vsix`, and install it
   in VS Code and Trae for verification.
3. **Keep the common contract in writing**, not in a shared runtime: endpoint discovery, URL validation, bearer
   header, retry-once rules, untrusted text, command acceptance semantics, empty/error states. Add a small
   conformance checklist that every IDE shell must pass.
4. **Defer Visual Studio and JetBrains** until the VS Code/Trae slice has produced real usage. Then implement the
   same read contract in the platform's native model (out-of-process .NET for Visual Studio; IntelliJ Platform
   plugin for JetBrains).
5. **Do not implement actions in the first slice.** If actions are later approved, only T1/T2 from §5.2, never T3.
6. **Do not add IDE origins, CORS changes or a browser token path.** The extension host is the HTTP client.
7. **Record a repository/extension licence before any publication.** This is a hard blocker, not a paperwork step.

### 8.2 Minimal first slice (proposed next implementation task)

**Deliverable:** one VS Code extension (`.vsix`) that is also loadable in Trae.

**Read-only features**

- Discover and validate `endpoint.json`; show a clear "NEXUS API not running" state with the path checked.
- Projects list, with supervisor liveness.
- Tasks grouped by state, with branch, worktree, priority, attempts and session id.
- Runs per task from `/snapshot`.
- Open a task worktree with `vscode.openFolder`.
- Show a task diff from `/tasks/{task}/diff` in a read-only virtual document; optionally show a side-by-side
  `vscode.diff` from two `task_file` documents for text files.
- Refresh and a status-bar indicator; explicit stale/disconnected state.
- No command POST, no token persistence, no webview network, no telemetry.

**Acceptance checks for that task**

- Works with a stub or a live local API using a disposable state directory; never a real worker or provider.
- Missing endpoint file, malformed URL, a URL pointing at a non-loopback host, a 401 and a restarted API (new
  token/port) are all handled, with the legitimate path also passing (D26).
- The token never appears in logs, settings or the webview; the webview CSP is `default-src 'none'` plus the
  minimum; API text is rendered as text.
- The same `.vsix` loads in VS Code and Trae; the Trae result is recorded, including any API/feature gap.
- No new runtime dependency; any dev dependency (for example `@types/vscode` and the packaging tool) is approved
  separately.

**Explicit non-goals for the first slice**

- No writes/actions, no command inbox, no approval, no model/capacity/security controls.
- No Visual Studio or JetBrains plugin.
- No marketplace publication.
- No NEXUS-side installation or automation of IDE dialogs (D4).
- No change to `api.py`, `gateway.py`, `commands.py` or the desktop shell.

---

## 9. Approvals needed

| # | Approval | Why it is needed | Owner decision |
|---|---|---|---|
| A1 | **Record a repository/extension licence** | `NOTICE.md` grants no licence and forbids publication until the owner records one | choose the licence text and add it to the repository; required before any marketplace or Open VSX upload |
| A2 | **New development dependencies/toolchains** | The extension needs a Node/npm toolchain and `@types/vscode` plus a packaging tool; Visual Studio needs the .NET SDK; JetBrains needs a JDK/Gradle. None is added by this research task | approve each toolchain and pin versions; runtime dependencies should stay at zero |
| A3 | **Publisher/marketplace accounts** | VS Code Marketplace, Visual Studio Marketplace, JetBrains Marketplace, Open VSX and possibly TRAE each require an account and terms | choose which channels, who owns the accounts, and whether the first release is unlisted/private |
| A4 | **Signing material** | Visual Studio Marketplace rejects self-issued certificates; JetBrains requires author signing; VS Code uses Marketplace repository signing and verified publisher status | approve a CA-issued code-signing certificate for VSIX and a JetBrains key/certificate, or approve an unsigned private build |
| A5 | **API change for any future action** | Read-only needs no change. Writes need a per-client credential and issuer binding so an IDE action is not recorded as the constant `desktop` owner; owner-only kinds must stay out | approve a design change to `api.py`/`authroute`/threat model before any write UI; this research does not request it |
| A6 | **Security review of the same-user token model** | N1 is open for Medium processes (R10); the extension is owner-equivalent | accept the read-only risk with signed distribution, or require a read-scoped token first |
| A7 | **Naming and trademark** | Marketplace ids, display names, icons and the word NEXUS are public identity | approve the publisher id, extension id, display name and icon |
| A8 | **Trae distribution route** | Trae's publishing terms are undocumented; the Microsoft Marketplace ToU restricts use to Microsoft products | approve own-VSIX/Open VSX distribution and a Trae smoke test, not a Microsoft Marketplace dependency |

---

## 10. Unverified claims

| ID | Claim | Why unverified |
|---|---|---|
| U1 | Trae provides the same VS Code API surface as VS Code, including `SecretStorage`, webview CSP enforcement, TreeView and built-in command names. | Official Trae docs state VS Code-extension support and warn about newer-API incompatibility (F32, F34), but publish no API compatibility matrix. Must be tested with the real package. |
| U2 | Trae's extension store submission process, publisher terms, review criteria and signing requirements. | The reviewed TRAE documentation does not describe publishing (F36). Do not infer terms from VS Code. |
| U3 | Trae consumes the Open VSX registry directly. | Official Trae docs describe the TRAE store, VS Code Marketplace manual download and local VSIX (F33); they do not mention Open VSX. A third-party article suggests publishing Trae plugins to Open VSX, but that is not an official Trae statement. |
| U4 | JetBrains plugin behaviour is identical across IntelliJ IDEA, PyCharm, WebStorm, GoLand, Rider and other IntelliJ-based products. | The documents are platform-level (F24–F31); product-specific API availability and UI differ. Verify per target product with the Plugin Verifier. |
| U5 | VisualStudio.Extensibility can open a side-by-side diff and arbitrary file in the editor out of process. | The SDK page says some advanced editor features are not yet available out of process (F17). A hybrid in-process component or `devenv /Diff` may be needed. |
| U6 | VS Code remote/web extension hosts can reach the NEXUS loopback API. | The extension-host page says a remote host runs remotely (F1–F2). A loopback API on the user's desktop is not the remote host's loopback. The integration should target local desktop VS Code and refuse/disable remote mode. |
| U7 | The concrete JSON/SSE shapes as consumed by each IDE SDK (as opposed to the Python backend tests). | The API shapes were read from `api.py` and its tests in this session (R4–R6), but no IDE client was run against a live API. |
| U8 | Whether a TRAE extension can persist a secret through its VS Code-compatible context, and whether that storage is protected. | TRAE does not document `SecretStorage`; fail closed (do not persist) until tested. |

---

## 11. Limitations and open questions

- **No live IDE run.** This is documentation research. No extension was built or installed; no IDE was launched.
  Claims about marketplace behaviour are from vendor documentation, not from a publish.
- **Product coverage.** VS Code, Visual Studio, JetBrains IDEs and Trae are covered at the vendor-family level.
  Cursor, Windsurf, VSCodium, Antigravity and other VS Code-compatible editors are likely to reuse the VSIX, but
  their API level and marketplace rules were not verified here.
- **Version drift.** Marketplace policies, signing requirements and Trae compatibility change. Re-check the sources
  before publishing; the access date is 2026-12-06.
- **The API's own docstring says "GET only"** (`api.py:11`) while the implemented surface also has `POST /commands`,
  preview start/stop and remote confirmation (R6). The research uses the implemented routes. A future cleanup
  should correct the docstring; that is a documentation wiring request, outside this task's write scope.
- **Token rotation and multiple windows.** Each IDE window reads the same endpoint file. If the API restarts, all
  windows must re-read on 401; a shared cache keyed by URL/token would reduce churn but is an optimization, not a
  requirement.
- **Rate limits.** The 8-stream and 60-commands-per-minute caps (R9) are per API server, not per extension. A
  popular extension could exhaust them locally; v1 should prefer polling `/snapshot` and `/events` over one SSE
  stream per window.
- **Legal review.** The Microsoft Marketplace ToU restriction (F16), the absence of a repository licence and Trae's
  undocumented publisher terms need the owner's decision before distribution. This document is engineering
  research, not legal advice.
- **Wiring requests (outside this task's write scope, for a later task):**
  1. Correct the `api.py` module docstring's "GET only" statement.
  2. If actions are approved, add a per-client credential/issuer path and a read-scoped token; update the threat
     model and D26 tests.
  3. If a shared client library is desired, put it under a new `apps/ide/` area with its own licence and tests; do
     not add it to the Python runtime.
