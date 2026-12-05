# Codex CLI and Google Antigravity: entitlement routes, interfaces, NEXUS adapter design (DEC2 §3)

Research date **2026-12-05**. Mandate: `docs/product/mandates/2026-12-05-DEC2-owner-decisions-mobile-bionic-codex-antigravity.md` §3.
Related: `docs/research/execution-profiles/capability-matrix.md` §2.4/§2.6, `docs/research/goals/codex-goals.md`, D46/D48/D53.

Labels: **[verified-local]** (observed on this workstation), **[verified-docs]** (official docs, fetched on the research
date as raw `.md` with `curl`), **[verified-source]** (code), **[claim]**, **[inferred]**.

**What was done.** Read-only detection only. Help and version commands ran on the installed Antigravity IDE binaries;
files were listed by name. No credential file was opened, no token was printed. Nothing was installed or logged
in, and no model turn or paid call was made. No configuration was changed.

## Sources

| Source | Revision / date |
|---|---|
| learn.chatgpt.com `docs/auth.md`, `docs/non-interactive-mode.md`, `docs/cli/reference.md`, `docs/app-server.md`, `docs/pricing.md`, `docs/windows/windows-sandbox.md`, `docs/config-file/config-reference.md`, `docs/codex/cli.md` | fetched 2026-12-05 (no page dates) |
| Codex release | GitHub `openai/codex` latest release `rust-v0.174.0`; npm `@openai/codex` latest `0.174.0` (2026-12-05). Licence Apache-2.0 (codex-goals.md) |
| antigravity.google `docs/install.md`, `docs/getting-started.md`, `docs/cli/headless.md`, `docs/cli/acp.md`, `docs/ide/extensions/acp.md`, `docs/cli/reference.md`, `docs/cli/modes.md`, `docs/cli/commands/effort.md`, `docs/cli/credits.md`, `docs/plans.md`, `docs/cli/troubleshooting.md`, `/terms` | fetched 2026-12-05 (no page dates) |
| Antigravity CLI | auto-updater manifest `manifests/windows_amd64.json` → version **1.5.25**. `cli/install.ps1` read, not run. Closed source; no licence file found |

## 1. Detection on this workstation (2026-12-05)

OS: Windows 11 25H2, build **26200.9974** [verified-local, registry `CurrentBuild`/`UBR`].

### Codex: not installed, not logged in

| Check | Result | Label |
|---|---|---|
| `codex` on PATH (`Get-Command`) | not found | verified-local |
| `%APPDATA%\npm` (npm global) | does not exist. `node` and `npm` are not on PATH either | verified-local |
| `%LOCALAPPDATA%\OpenAI`, `%LOCALAPPDATA%\Codex`, `%APPDATA%\Codex` | absent | verified-local |
| ChatGPT/Codex Appx package | none (`Get-AppxPackage` filter openai/chatgpt/codex) | verified-local |
| Auth: `CODEX_HOME` | unset | verified-local |
| Auth: `%USERPROFILE%\.codex` | does not exist, so no `auth.json` | verified-local |
| Credential Manager targets matching codex/openai/chatgpt | none | verified-local |
| `codex --version/--help`, `exec --help`, `login --help`, `login status`, `app-server --help` | could not be run (not installed) | — |

WSL distributions were not inspected (out of scope).

### Antigravity: IDE installed, CLI not installed, a stored credential exists

| Check | Result | Label |
|---|---|---|
| Antigravity IDE (current) | `%LOCALAPPDATA%\Programs\Antigravity IDE\Antigravity IDE.exe`, `product.json`: ideVersion **2.5.5**, VS Code base 1.107.0, commit `ecfbad74d939…`, build 2026-08-13 | verified-local |
| Antigravity IDE (older copy) | `%LOCALAPPDATA%\Programs\Antigravity\Antigravity IDE.exe`: ideVersion 2.0.1, commit `bf9a033f…`, 2026-05-19 | verified-local |
| IDE CLI wrapper | `…\bin\antigravity-ide.cmd` (Electron `cli.js`; not on PATH). `--version` → `1.107.0 / ecfbad74… / x64`. `--help`: editor flags plus subcommands `chat`, `serve-web`, `tunnel` | verified-local |
| `antigravity-ide chat --help` | opens a chat in an IDE window (`-m ask/edit/agent`, `-a`, `-n/-r`). There is no headless or machine-readable output | verified-local |
| Antigravity CLI `agy` | not on PATH; `%LOCALAPPDATA%\agy\bin` absent. Not installed | verified-local |
| Antigravity App (hub, current 2.38.0 per download page) | not installed | verified-local; verified-docs |
| `%APPDATA%\Antigravity\bin\agy-node.cmd` | 3-line launcher: runs the old IDE exe with `ELECTRON_RUN_AS_NODE=1`. Not the `agy` CLI | verified-local |
| `~\.gemini\antigravity-ide\bin\agentapi.bat` | wraps `language_server_windows_x64.exe agentapi` (`get-conversation-metadata`, `new-conversation [--model=flash_lite\|flash\|pro]`, `send-message`) | verified-local |
| Language-server flags (`--help`) | internal flags (`-headless`, `-standalone`, `-persistent_mode`, `-override_oauth_client_id`, `-subclient_type=cli`, …) | verified-local |
| Stored auth (presence only) | Windows Credential Manager target **`LegacyGeneric:target=gemini:antigravity`** (user `antigravity`). Its validity and expiry are unknown | verified-local |
| Data dirs | `~\.gemini\antigravity-ide\` last written **2026-08-27** (conversations, brain, `mcp_config.json`); `~\.gemini\antigravity\` 2026-05; `~\.antigravity*\argv.json` | verified-local |

**Conclusion.**
- **Codex:** no existing authorized route on this machine yet. It needs an install and a `codex login`.
- **Antigravity:** an earlier personal sign-in exists (keyring entry, IDE used until 2026-08-27). The only supported
  automation surface, the `agy` CLI (headless and ACP), is not installed.
- **Shared credential [inferred, unverified]:** the docs say the App, CLI, IDE extensions and SDK share one sign-in.
  Whether `agy` silently reuses the IDE's `gemini:antigravity` keyring entry is unverified. The standalone IDE is not
  named in the "Available on" list of the Authenticate page.

## 2. Supported programmatic interfaces under subscription auth

### 2.1 Codex

| Item | Finding | Label |
|---|---|---|
| Auth routes | auth.md: "Sign in with ChatGPT for subscription access" / "Sign in with an API key for usage-based access"; "When you sign in with an API key, Codex uses standard API pricing instead of included ChatGPT plan credits." | verified-docs |
| Plan coverage of CLI | pricing.md Plus card: "Codex on the web, in the CLI, in the IDE extension, and on iOS". **Free and Go list only "GPT-6 Luna … in the desktop app, subject to rollout"**, so the CLI needs Plus or higher [inferred from the card lists]. "ChatGPT Work and Codex share pricing, credits, and usage limits." | verified-docs; inferred |
| exec uses plan auth | non-interactive-mode.md: "`codex exec` reuses saved CLI authentication by default." An "advanced" section covers ChatGPT-managed auth in CI for "users who need ChatGPT/Codex rate limits instead of API key usage" | verified-docs |
| Billing trap | `CODEX_API_KEY=<key> codex exec …` switches to API-key billing for that run. "You can use `CODEX_API_KEY` with `codex exec`, `codex review`, the TypeScript SDK…" | verified-docs |
| Overage | pricing.md: "After you reach your included limits, available credits let you continue working." | verified-docs |
| Login | `codex login` (browser ChatGPT OAuth); `--device-auth` (beta; must first be enabled in ChatGPT security settings); `--with-api-key`, `--with-access-token` (Enterprise). `codex login status`: "Print the active authentication mode and exit with 0 when logged in." | verified-docs |
| Credential store | `~/.codex/auth.json` ("plaintext file … or in your OS-specific credential store"); `cli_auth_credentials_store = file\|keyring\|auto\|ephemeral`; CLI and IDE extension share cached login; tokens refresh automatically | verified-docs |
| `codex exec --json` | JSONL on stdout. "Event types include `thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, and `error`." Items: agent messages, reasoning, command executions, file changes, MCP tool calls, web searches, plan updates. `turn.completed.usage {input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens}`; `thread.started.thread_id` | verified-docs (upgrades matrix §2.4 row from *claim*) |
| exec flags | `--sandbox read-only\|workspace-write\|danger-full-access` (exec default read-only); `--ask-for-approval on-request\|never`; `--approve-for-me`; `--yolo` (forbidden); `--full-auto` "no longer supported"; `--ephemeral`; `--ignore-user-config` ("Authentication still uses `CODEX_HOME`"); `--ignore-rules`; `--output-schema`; `-o`; `--skip-git-repo-check` (Git repo required otherwise); `exec resume <id>\|--last`; `exec fork` | verified-docs |
| Effort | `-c model_reasoning_effort=<v>`. Config: "such as `low`, `medium`, `high`, `xhigh`, `max`, or `ultra`. Available levels depend on the model and client." app-server `model/list` → `supportedReasoningEfforts`, `defaultReasoningEffort`; `thread/start`/`turn/start` `effort` | verified-docs |
| app-server | `codex app-server --listen stdio://` (JSONL; websocket "experimental and unsupported"); `initialize` then `initialized`; `thread/start {model,cwd,approvalPolicy,sandbox}`, `thread/resume`, `thread/fork`, `turn/start`, **`turn/interrupt {threadId,turnId}` → `{}` then `turn/completed` with `status:"interrupted"`**; events `turn/*`, `item/started\|completed`, deltas, `turn/diff/updated`, `model/rerouted`, `thread/tokenUsage/updated` | verified-docs |
| app-server auth | `account/read` (type `chatgpt` with `planType`), `account/login/start {type:"chatgpt"\|"chatgptDeviceCode"}`, **`account/rateLimits/read`**, `account/usage/read`. Terms note: "App-server authentication has never been permitted for commercial or hosted services." | verified-docs |
| Windows | Native CLI. Installer `powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 \| iex"` or npm. Sandboxes: `mxc` (recommended; needs Windows 11 25H2 **build 26200.9278+**; "Remaining child processes stop when the foreground command exits"), `elevated` (admin setup, sandbox users, firewall rules), `unelevated`. Probe (CLI ≥0.162.0): `codex -c windows.sandbox=mxc sandbox --include-managed-config --permission-profile :workspace -- cmd.exe /d /c echo MXC_OK` | verified-docs |
| MXC on this machine | build 26200.9974 ≥ 26200.9278, so the OS baseline is met; the MXC capability rollout is unverified until the probe runs | verified-local; inferred |
| Goals | app-server `thread/goal/set\|get\|clear` + `thread/goal/updated\|cleared`; objective ≤ 4,000 chars; `tokenBudget`. `codex exec` has no goal option (codex-goals.md §8). D53: a native "complete" is a worker claim only | verified-docs; verified-source |
| ACP | No native `codex acp` documented; third-party adapters not assessed. app-server is the native control surface | verified-docs (absence) |

### 2.2 Antigravity (`agy` CLI 1.5.25)

| Item | Finding | Label |
|---|---|---|
| Auth (personal) | "Antigravity uses a unified authentication layer across Antigravity App, Antigravity CLI, Antigravity for IDEs, and the Antigravity SDK. Signing in on one local surface shares your credentials across your local environment." CLI: "attempts to access your operating system's native secure keyring (… Windows Credential Manager). If a valid token profile is found, the CLI authenticates your session silently." Otherwise run `agy` → **Google OAuth**. `agy acp --login` = terminal code paste | verified-docs |
| Billed alternatives (not authorized) | Gemini API key (`modelProvider:"gemini"` + `GEMINI_API_KEY`); ADC/Google Cloud project (`AGY_ADC_AUTH=true`; pay-as-you-go); Gemini Enterprise | verified-docs |
| Plans | Personal Google accounts: Free/AI Plus (weekly quota, Gemini 4 Hydrogen), AI Pro (5-hour refresh, frontier Gemini and paid-tier third-party models), Ultra. Workspace accounts have no Antigravity plan. "Access to all product features, such as scheduled tasks and the CLI" on all plans | verified-docs |
| Overage | Pro/Ultra: "purchased AI credits … consumed at standard Gemini Enterprise consumption pricing"; setting **AI Credit Overages = Never/Always**; CLI `useG1Credits` (default `false`) | verified-docs |
| Headless | `agy -p` / `--print`; `--output-format text\|json\|stream-json`; `--input-format stream-json` (multi-turn in one process); `--json-schema`; `--print-timeout` (default no limit); `--continue`, `--conversation <id>`; "Headless mode uses your cached credentials. Authenticate once with an interactive `agy` session first." Unauthenticated, no-TTY runs exit with `authentication required` | verified-docs |
| Events | `init` (cwd, tools, permission_mode, model/agent when overridden), `step_update` (step_index, state ACTIVE/DONE, step_type `user_input\|agent_response\|tool\|checkpoint`, text_delta, tool_info, subagent_info, usage), `result` (conversation_id, status `SUCCESS\|ERROR\|CANCELED\|INTERRUPTED\|INVALID\|WAITING\|RUNNING`, response, usage **cumulative per session**) | verified-docs |
| In-band control | stream-json input accepts only `user` events. `control_request` gives an `ERROR` result and **exit 2**; slash commands such as `/model` also end the session. Closing stdin ends the session after the current turn. **No in-band cancel in headless mode** | verified-docs |
| Model / effort | `agy models` (per account); `--model <slug>` (unknown → exit 1, "doesn't silently fall back"); `--effort low\|medium\|high\|xhigh\|max` per invocation ("doesn't change the default saved in your settings"); `/effort <level>` interactive **persists**; `agy -p "/effort" --output-format json` = read-only inspection; slugs embed effort (`gemini-4-neon-xhigh`) | verified-docs |
| Permissions | `--mode accept-edits\|auto\|plan` (auto: Windows v1.4.4+, needs the terminal sandbox, personal accounts; **if unavailable it silently runs `default`**); `--sandbox` ("no effect if the sandbox isn't available"); `permissions.allow` rules in `~/.gemini/antigravity-cli/settings.json`; `--dangerously-skip-permissions` | verified-docs |
| ACP | `agy acp` (stdio JSON-RPC). Supports permission requests, steering, **cancel** ("Cancelling a turn ends open tool calls and abandons pending permission requests"), session load/resume/list/close ("Resuming … without replaying its history"). Session options **Model** and **Thinking level `Low, Medium, High, Extra, Max`**. Auth error `-32000`. Flags `--add-dir --agent --sandbox --dangerously-skip-permissions --process-per-session --log-file --disable-telemetry`. Logs `~/.gemini/antigravity-cli/log/acp-*.log`. "Third-party models are only offered to JetBrains IDEs…, Android Studio, Android Performance Analyzer, Zed, and Xcode." | verified-docs |
| Self-update | install.ps1: "The Antigravity CLI automatically self-updates in the background." No opt-out found | verified-source (script); not verified (opt-out) |
| Windows | Installer `irm https://antigravity.google/cli/install.ps1 \| iex` → `%LOCALAPPDATA%\agy\bin\agy.exe` (or `install.cmd`); keyring = Windows Credential Manager | verified-docs; verified-source |

### 2.3 Terms for automated use with a personal account

- **Antigravity** (Google Antigravity Additional Terms of Service, `/terms`, no date shown) [verified-docs], verbatim:
  > "Do not abuse, harm, interfere with, or disrupt the Service. This includes, but is not limited to: (a) using entitlements or credentials (such as OAuth tokens) provided by the Antigravity service directly within third-party software, tools, or services outside the official Antigravity runtime; (b) modifying or bypassing the Antigravity runtime, or repurposing the Antigravity harness to act as a raw model proxy for an external agent loop or inference backend; or (c) sharing, pooling, or reselling individual entitlements across multiple users. However, running the unmodified Antigravity harness through its supported interfaces—such as wrapping it with a third-party user interface (e.g., via agent client protocol), calling it as a tool or subagent from another harness, using the Antigravity CLI in headless mode, or configuring it through supported customization and extension mechanisms (such as custom agents, MCP servers, skills, rules, hooks, plugins, or supported prompt extensions)—is permitted."

  What this means for NEXUS:
  - **Permitted [inferred]:** NEXUS driving unmodified `agy` through headless mode or ACP falls in the "permitted" sentence.
  - **Forbidden:** reading the keyring token or calling Google endpoints directly (clause a).
  - **Avoid:** driving the IDE's internal `language_server … agentapi` is not a "supported interface", so reject it [inferred].
  - **Data use:** "We use Interactions to evaluate, develop, and improve…"; "Google employees and contractors may access,
    view, review and use Interactions", with an opt-out in settings. This conflicts with NEXUS's strict privacy guard
    unless the owner turns it off.
  - **Third-party models:** selecting Anthropic models binds the user to Anthropic's commercial terms.
- **Codex** [verified-docs]:
  - The docs support plan-authenticated `codex exec` for automation.
  - app-server: "App-server authentication has never been permitted for commercial or hosted services."
  - Personal, local, non-distributed NEXUS use is within scope [inferred]. Re-check before any distribution, which
    DEC2 §7 does not authorize anyway.
  - OpenAI's general Terms of Use were **not** re-read for this note [unverified].

## 3. NEXUS adapter design (not implemented)

Draft manifests: `docs/research/harnesses/draft-codex.json` and `draft-antigravity.json`. Both are marked
`"draft": "not qualified"` with `tested_version: null`.

### 3.1 Codex worker

- **Transport.** Use **app-server over stdio** (`codex app-server --listen stdio://`) as the target, because it has
  an in-band `turn/interrupt`, live `effort` per turn, `model/list` capability discovery, `account/read` and
  `account/rateLimits/read`, and Goals. `codex exec --json` is the simpler first slice and the fallback.
- **Process and environment.** Run inside the task's Job Object (D34).
  - Strip `OPENAI_API_KEY`, `CODEX_API_KEY` and `CODEX_ACCESS_TOKEN`.
  - Pass `--ignore-user-config` so `~/.codex/config.toml` cannot override effort or model. Auth still resolves from
    `CODEX_HOME`.
- **Pre-flight on every launch.**
  - `codex login status` exit 0, or app-server `account/read`, must report **`chatgpt`**. Otherwise refuse with
    `AUTH_HOLD`; never fall back to an API key.
  - Effort must be in `model/list[model].supportedReasoningEfforts`. Otherwise `DISPATCH_FAILED`, never mapped (D46).
- **Invocation, exec slice.**
  `codex exec --json --ignore-user-config --sandbox workspace-write --cd <wt> --model <m> -c model_reasoning_effort=<e> -o <state>/last.txt -`,
  with the prompt on stdin.
- **Event normalization.**

  | Codex | NEXUS |
  |---|---|
  | `thread.started.thread_id` | session id |
  | `item.completed` `command_execution` / `file_change` / `agent_message` | tool / diff / message events |
  | `turn.completed.usage` | usage (incl. `reasoning_output_tokens`) |
  | `turn.failed`, `error` | `WORKER_FAILED` with the error |
  | app-server `turn/completed.status=interrupted` | `cancelled` (local end) |
  | usage-limit error / Goals `usage_limited` | billing hold (AUTH_HOLD pattern), never auto-retry |
  | `model/rerouted` | recorded as a model change, flagged to owner |
- **Cancellation.** app-server `turn/interrupt`, with the Job Object as the bounded fallback (D48 rule 1). Keep the
  local `interrupted` separate from any remote stop (D48 rule 4). exec: Job Object only.
- **Resume.** `thread/resume {threadId}` (app-server) or `codex exec resume <thread_id> -`. Measure what is retained.
- **Windows sandbox.** Run the MXC probe first.
  - Prefer `windows.sandbox=mxc` via `-c`.
  - `elevated` needs administrator setup that changes the workstation (sandbox users, firewall rules), so it needs
    owner authorization.
  - Note: MXC stops detached child processes when the foreground command exits.

### 3.2 Antigravity worker

- **Transport.** Use **ACP (`agy acp`)** as the target: it reuses the Kilo ACP client work (D48 / U1) and is the only
  in-band cancel. Headless `agy --input-format stream-json --output-format stream-json` is the simpler first slice.
- **Process and environment.** Job Object.
  - Strip `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `AGY_ADC_AUTH`, `GOOGLE_GEMINI_BASE_URL` and `GOOGLE_CLOUD_*`.
  - Before launch, check that `~/.gemini/antigravity-cli/settings.json` has no `modelProvider`, has
    `useG1Credits` false and has no `--dangerously-skip-permissions` setting. A run that would bill outside the plan
    is refused.
- **Version pin.** `agy` self-updates, so record `agy --version` on every run and refuse a version the manifest has
  not qualified (D46 discipline).
- **Invocation, headless slice.**
  `agy --input-format stream-json --output-format stream-json --model <slug> --effort <e> --mode accept-edits --print-timeout <d>`,
  with cwd set to the worktree and the prompt as a stdin `user` event.
  - Always pass explicit `--model` and `--effort`: `/effort` persistence would otherwise decide.
  - Do not rely on `--sandbox` or `--mode auto`, which fall back silently. Grant `permissions.allow` rules in a
    NEXUS-owned settings scope; whether a per-run settings path exists is unverified.
- **Event normalization.**

  | Antigravity | NEXUS |
  |---|---|
  | `init.conversation_id` | session id |
  | `step_update` `tool` with `tool_info{name,parameters,output,error}` | tool events |
  | `agent_response.text_delta` | message stream |
  | `result.status` SUCCESS / ERROR / CANCELED / INTERRUPTED / WAITING | WORKER_DONE / WORKER_FAILED / cancelled / cancelled / blocked-on-input |
  | `result.usage` | **cumulative**: NEXUS must take deltas per turn |
- **Cancellation.** ACP `session/cancel`, with the Job Object as fallback. Headless has no in-band cancel. Closing
  stdin waits for the turn to finish, so it is not a cancel.
- **Resume.** ACP `session/load` / resume (history is not replayed), or headless `--conversation <id>`.
- **ACP effort.** Read `configOptions` at session start and set "Thinking level" explicitly (D48 rule 2). The config
  id and tokens (`Low…Max` display names vs `low…max`) must be recorded as returned, with no translation (D48 rule 3).
- **ACP model scope.** NEXUS as an "other" ACP client probably gets Gemini models only. Claude models in Antigravity
  would need the headless route [inferred].
- **Reject.** `antigravity-ide chat` (GUI only) and `language_server … agentapi` (internal; terms risk).

### 3.3 Qualification without billed spend

**Phase 0: discovery.** No model turn and no spend. It needs the install, and for the account-level calls a login.

| Codex | Antigravity |
|---|---|
| `codex --version`, `codex --help`, `codex exec --help`, `codex login --help`, `codex app-server --help` | `agy --version`, `agy --help`, `agy acp --help`, `agy help` |
| `codex login status` (presence and mode only) | `agy models` (account model list) |
| app-server: `initialize`, `account/read`, `account/rateLimits/read`, `model/list` (efforts per model) | `agy -p "/effort" --output-format json`, `agy -p "/usage"` (answered by the CLI itself; that they make no model call is unverified) |
| MXC probe `… sandbox … -- cmd.exe /d /c echo MXC_OK` (local only) | ACP `initialize` + `session/new` → read `configOptions` (no prompt) |

Fill the manifests' `tested_version`, effort lists and flag tokens from these outputs. Record them in EVIDENCE as
*discovery*, not *qualification*.

**Phase 1: one owner-authorized minimal real run per harness, under the existing entitlement.**
- Setup: a throwaway git repo, the cheapest model with an adjustable effort (from `model/list` / `agy models`),
  effort `low`, and a prompt asking for a single fixed reply.
- Then one cancellation probe: start a long tool-using turn and interrupt it after about 2 s
  (`turn/interrupt` / ACP `session/cancel`).
- Then one resume turn.
- Measure: event shapes, usage, interrupt latency, process exit when stdin closes, no partial files, and the
  rate-limit or quota delta (`account/rateLimits/read` before and after; Antigravity `/usage`).
- Expected cost: a few thousand tokens of included plan quota; no money if overage is off.

Record exact commits, versions, session ids and results in `docs/operations/EVIDENCE.md`.

## 4. Owner action list

**Codex**
1. **Authorize installing Codex CLI** (third-party software on the workstation). Options:
   - standalone: `powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"`;
   - npm `@openai/codex@0.174.0`, which first needs Node.js (not on PATH).
2. **Confirm your ChatGPT plan.** Plus, Pro, Business or Enterprise includes the CLI; Free and Go list only the
   desktop app.
3. **Run `codex login` and choose "Sign in with ChatGPT"** (browser). Do **not** choose "Use API Key", and do not set
   `OPENAI_API_KEY` / `CODEX_API_KEY`. Optionally decide whether credentials go in `~/.codex/auth.json` (plaintext,
   the default) or the Windows credential store (`cli_auth_credentials_store = "keyring"` in
   `~/.codex/config.toml`). That is a configuration change for you to make or authorize.
4. **⚠ Possible charges.** Purchased ChatGPT credits are spent automatically after included limits ("available
   credits let you continue working"). Check that your account has no credit balance or auto top-up, or tell NEXUS
   to stop at the usage limit, which is the design default.
5. **Authorize Phase 1:** one minimal real turn + one interrupt + one resume, under the ChatGPT plan.
6. **Only if MXC is unavailable:** authorize `elevated` sandbox setup. It needs admin rights and creates sandbox
   users and firewall rules.

**Antigravity**
1. **Authorize installing the Antigravity CLI 1.5.25:** `irm https://antigravity.google/cli/install.ps1 | iex`
   (installs to `%LOCALAPPDATA%\agy\bin`, edits the PATH profile unless `--skip-path`). Note that it **self-updates
   in the background**.
2. **Run `agy` once interactively and sign in with Google OAuth** using your personal account, or confirm that it
   silently reuses the existing IDE credential. Do not pick "Use a Google Cloud project" (that is pay-as-you-go
   billing) or a Gemini API key.
3. **Confirm your Google AI plan** (Free / AI Plus / Pro / Ultra). It determines which models are available,
   including whether Claude models are offered.
4. **⚠ Possible charges.** Keep **AI Credit Overages = Never** and `useG1Credits` off. Otherwise purchased AI credits
   are billed at Gemini Enterprise pricing once the quota runs out.
5. **Privacy decision.** By default Google may use and human-review Interactions. Decide whether to turn this off in
   Antigravity settings before NEXUS sends repository content.
6. **Authorize Phase 1:** one minimal real turn + one ACP cancel + one resume, under the personal plan.

**Not authorized and flagged as billed:** OpenAI API keys, Codex access tokens (Enterprise), Gemini API key, Google
Cloud ADC / pay-as-you-go, Gemini Enterprise, purchased ChatGPT credits or Google AI credits.

## 5. Unverifiable or open items

- Every Codex CLI behaviour on this machine (not installed), including the real `--help` tokens, whether invalid
  `model_reasoning_effort` values are rejected or ignored, `item.updated` in exec JSON, `thread/resume` retention,
  interrupt latency and MXC capability.
- The owner's ChatGPT plan tier and credit settings; the owner's Google AI plan, and whether the IDE keyring credential
  is still valid and reusable by `agy`.
- Whether `agy -p "/usage"` / `"/effort"` make no model call; whether `--effort` alone rejects unknown values; the ACP
  thinking-level `configId`/category and protocol version; a per-run settings path; SIGINT/CTRL_BREAK behaviour on
  Windows; an auto-update opt-out.
- OpenAI general Terms of Use for automated plan use (not re-read). Google Universal Terms (not re-read; only the
  Antigravity Additional Terms were).
- Antigravity CLI licence and source: closed, no repository found.
