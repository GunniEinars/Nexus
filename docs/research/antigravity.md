# Google Antigravity: interfaces, authentication, headless operation and NEXUS fit

Research date **2026-12-06**. Mission R2, task R2E. Related: `docs/research/harnesses/codex-and-antigravity.md`
(the earlier 2026-12-05 note), `docs/research/harnesses/draft-antigravity.json` (draft manifest),
`docs/research/execution-profiles/capability-matrix.md` §2.6, D46/D48/D53/D71/D81.

**Scope.** Documentation research only. Nothing was installed, no account was logged in, no Antigravity command was
run, and no provider or billed call was made. The `agy` CLI is **not installed** on this workstation; only the GUI
Antigravity IDE is present. This note is written so it can be used without the earlier 2026-12-05 harness note.

**Labels**

- **[docs]** stated in an official Google page fetched on 2026-12-06 (URL in §1).
- **[local]** measured on this workstation in this session by a read-only presence check.
- **[inferred]** my conclusion from documented facts; Google does not state it verbatim.
- **[unverified]** could not be established without an install, login or real run.

Page revisions are not published on the docs pages, so "no page date" means the page showed no revision date. Version
facts are recorded where a page or manifest gave one.

## 1. Sources (21 official Google-hosted pages/artifacts)

All fetched **2026-12-06** unless a fetch note says otherwise. Every URL below returned content in this session.

| # | Source | Version / date shown |
|---|---|---|
| 1 | https://antigravity.google/ | Product home; newest blog post Dec 3, 2026 |
| 2 | https://antigravity.google/docs/getting-started.md | Download path pins App `2.38.0-4725664708952064`; no page date |
| 3 | https://antigravity.google/docs/install.md | Serves the **Authenticate** page; signing-in surfaces; no page date |
| 4 | https://antigravity.google/docs/plans.md | Consumer plan/quota/overage rules; no page date |
| 5 | https://antigravity.google/docs/models.md | Model availability by plan; effort levels; no page date |
| 6 | https://antigravity.google/docs/workspace.md | Workspace accounts; no page date |
| 7 | https://antigravity.google/pricing | Plan cards; business `$30 USD`/seat and `$0` seat fee; no page date |
| 8 | https://antigravity.google/terms | Google Antigravity Additional Terms of Service; no page date |
| 9 | https://antigravity.google/docs/cli/headless.md | Headless flags, events, statuses, exit codes; no page date |
| 10 | https://antigravity.google/docs/cli/acp.md | `agy acp`; no page date |
| 11 | https://antigravity.google/docs/ide/extensions/acp.md | ACP protocol **version 1**, cancel/resume/config options; no page date |
| 12 | https://antigravity.google/docs/cli/reference.md | All flags, subcommands, `settings.json` keys; no page date |
| 13 | https://antigravity.google/docs/cli/commands/effort.md | `/effort`; `--effort`; no page date |
| 14 | https://antigravity.google/docs/cli/troubleshooting.md | Keyring, PATH, self-updater locks, `AGY_CLI_DISABLE_AUTO_UPDATE`; no page date |
| 15 | https://antigravity.google/docs/mcp.md | MCP stdio/Streamable HTTP; MCP Apps; no page date |
| 16 | https://antigravity.google/docs/settings.md | Data collection, settings scopes, sandbox caveats; no page date |
| 17 | https://antigravity.google/docs/sdk/overview.md | SDK `google-antigravity` `v0.1.24`, Apache-2.0, alpha; no page date |
| 18 | https://antigravity.google/docs/sdk/authentication.md | SDK auth paths (API key, ADC, local); no page date |
| 19 | https://antigravity.google/docs/changelog.md | App **v2.38.0** latest; entry date rendered `3, 2026` (month masked in fetch; correlated with the Dec 3, 2026 product-home post) |
| 20 | https://antigravity.google/cli/install.ps1 | Windows installer source; SHA-512 verification; auto-update notice |
| 21 | https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/windows_amd64.json | **`version: "1.5.25"`**, URL and SHA-512 (quoted in §3) |

Referenced by the docs but **not fetched** in this session: `https://agentclientprotocol.com` (ACP specification),
`https://github.com/google-antigravity/antigravity-sdk-python` (SDK source, Apache-2.0), `https://pypi.org/project/google-antigravity/`.
They are named so the reader can find them; no claim below depends on their un-fetched content.

## 2. Host state on this workstation (2026-12-06)

Measured read-only with `Get-Command` and `Test-Path`; no process was started and no credential store was opened.

| Check | Result | Label |
|---|---|---|
| `agy` on `PATH` | not found | local |
| `%LOCALAPPDATA%\agy\bin\agy.exe` | absent | local |
| `~\.gemini\antigravity-cli\` (CLI data/config dir) | absent | local |
| `%LOCALAPPDATA%\Programs\Antigravity IDE\Antigravity IDE.exe` | **present** | local |
| `%APPDATA%\Antigravity\bin\agy-node.cmd` | present (Electron-as-Node launcher, not the `agy` CLI) | local |

**Conclusion.** The task's host fact ("Antigravity is not installed") is true for the **automatable surface**: the
`agy` CLI, its ACP server and its headless mode are absent. The GUI IDE is installed. The earlier 2026-12-05 note also
reported a stored Windows Credential Manager entry `gemini:antigravity` and an IDE `product.json` `ideVersion 2.5.5`;
that was **not re-read here** and is not relied on. [inferred, from local presence + prior note]

## 3. What Antigravity is, surfaces and platform support

Google describes Antigravity as "our agentic development platform, allowing anyone to build in the agent-first era"
[source 1]. It is not a model API; it is a harness (agent loop, tools, permissions, artifacts, subagents) exposed on
five surfaces [sources 1, 2, 9, 11, 17]:

| Surface | What it is | Automatable by NEXUS? |
|---|---|---|
| **Antigravity App** | Desktop "command center" for parallel local agents, Projects, scheduled tasks, built-in browser | No usable machine interface documented; GUI only. Reject for NEXUS. |
| **Antigravity CLI (`agy`)** | Terminal TUI, **headless/print mode**, and **ACP server** | **Yes** — the target |
| **Antigravity IDE** | Standalone agentic IDE (VS Code-derived in the prior note) | GUI only |
| **IDE extensions** | VS Code, Visual Studio, Eclipse, JetBrains, Android Studio, Zed, Xcode | Host-driven; not an orchestrator surface |
| **Antigravity SDK** | Python package `google-antigravity` embedding the harness in your process | Possible, but a different route (API key / ADC / local models), not the consumer entitlement |

### 3.1 Interfaces

- **CLI headless mode** — `agy -p/--print/--prompt` with `--output-format text|json|stream-json`, optional
  `--input-format stream-json`, `--json-schema`, `--print-timeout`, resume flags. This is the simplest programmatic
  surface. [source 9]
- **ACP (Agent Client Protocol)** — `agy acp` starts a JSON-RPC-over-stdio server. Google states it "speaks ACP
  protocol version 1 over `stdio` and identifies itself as `Antigravity ACP Server`." It supports tool calls,
  diffs, permission requests, steering, **cancel**, and session load/resume/list/close. [sources 10, 11]
- **MCP (Model Context Protocol)** — supported on App, CLI, IDE and IDE extensions via
  `~/.gemini/config/mcp_config.json` (global) or `<workspace>/.agents/mcp_config.json` (workspace). Local `stdio`
  and remote **Streamable HTTP** servers; legacy HTTP+SSE is not supported. MCP Apps (interactive `ui://` views) are
  an App feature; non-UI surfaces such as the CLI run the same tools as plain text. [source 15]
  - NEXUS relevance: MCP is *inbound tools for the Antigravity agent*, not a NEXUS control channel.
- **SDK / API** — the Python SDK `google-antigravity` (`v0.1.24`, Apache-2.0, **alpha**) embeds the agent loop and a
  bundled Go `localharness`; it is **separate** from the App/CLI/IDE sign-in and authenticates with a Gemini Developer
  API key, Gemini Enterprise Agent Platform (Express API key or Standard ADC), or local models. [sources 17, 18]
  - A managed cloud "Gemini API Antigravity Agent" REST/gRPC service is referenced but was not fetched. [source 17]

### 3.2 Platform support (Windows)

| Surface | Windows support | Label |
|---|---|---|
| App | Windows 10 (64-bit) or Windows 11; x64 and ARM64 installers | docs [source 2] |
| CLI (`agy`) | PowerShell `irm https://antigravity.google/cli/install.ps1 \| iex`, CMD `install.cmd`, or Unix shell installer; default `%LOCALAPPDATA%\agy\bin` | docs [sources 2, 20] |
| IDE | Windows 10 (64-bit)+ | docs [source 2] |
| IDE extensions | VS Code, Visual Studio 2026 (17.8+) on Windows; others per editor | docs [source 2] |
| SDK | Python 3.10+; Windows wheels published | docs [source 17] |

**Windows caveat.** Antigravity's `auto` execution mode needs its terminal sandbox; on Windows it is documented for
CLI `v1.4.4+`, and "if the sandbox isn't available on your machine (for example, on Windows 10, earlier Windows 11
builds…), Sandbox Mode has no effect" and `auto`/`proceed-in-sandbox` are hidden or downgraded to `default`. [source 16]
NEXUS must not treat `--sandbox` as a security boundary; that is already how D81 frames untrusted execution.

## 4. Versions (as observed 2026-12-06)

| Artifact | Version | Evidence |
|---|---|---|
| Antigravity App | **2.38.0** (latest in the changelog, dated 2026-12-03) | [source 19]; download path in [source 2] |
| Antigravity CLI (`agy`) | **1.5.25** from the Windows manifest | [source 21] |
| CLI Windows binary URL | `https://storage.googleapis.com/antigravity-public/antigravity-cli/1.5.25-4542227695927296/windows-x64/cli_windows_x64.exe` | [source 21] |
| CLI Windows SHA-512 | `e1fed5a7e87a1235822a3714f898481bffa0597be98fa72bc6b1fce7e31930daf1b0d47c1d6ba949202d8853862551b3c9ab382d7c935a7af0e1d0bbc646f2e5` | [source 21] |
| ACP protocol | 1 | [source 11] |
| SDK `google-antigravity` | 0.1.24 (alpha) | [source 17] |

**Install precision.** The official Windows installer is **not version-pinned**: it reads
`<updater>/manifests/windows_amd64.json`, downloads whatever URL the manifest names, verifies the SHA-512, copies to
`%LOCALAPPDATA%\agy\bin\agy.exe`, then runs `agy install` for PATH/aliases. It prints that "The Antigravity CLI
automatically self-updates in the background." [source 20] To pin 1.5.25 one must download the storage URL above and
verify the SHA-512 out of band; the installer only verifies the manifest's current hash. [inferred]
`AGY_CLI_DISABLE_AUTO_UPDATE=true` is documented as the auto-update opt-out. [source 14]

The `/releases?tab=cli` page is client-rendered and returned only "Loading releases…" when fetched, so no per-release
CLI date list is available from it. [unverified] The manifest is the authoritative current-version source used here.

## 5. Authentication model

### 5.1 The route NEXUS would use: personal Google OAuth

Antigravity uses "a unified authentication layer across **Antigravity App**, **Antigravity CLI**, and **Antigravity for
IDEs**, so signing in on one local surface shares your credentials across your local environment." The **SDK** is the
exception: "authenticates per application using API keys, Google Cloud Application Default Credentials (ADC), or local
models." [source 3]

- **Personal Google Account (consumer):** Free, Google AI Plus, Google AI Pro or Google AI Ultra. Run `agy`, choose
  **Google OAuth** (not "Use a Google Cloud project"); the browser flow completes sign-in. [sources 3, 4]
- **Silent keyring sign-in:** "the CLI attempts to access your operating system's native secure keyring (… Windows
  Credential Manager). If a valid token profile is found, the CLI authenticates your session silently." [source 3]
- **Headless needs cached credentials:** "Headless mode uses your cached credentials. Authenticate once with an
  interactive `agy` session first. In a non-interactive environment with no terminal … a run that isn't already
  authenticated exits with an `authentication required` error instead of hanging." [source 9] ACP reports
  `Authentication required` (code `-32000`). [source 11]
- **Remote/SSH:** the CLI prints a URL, the user completes sign-in elsewhere, and pastes the alphanumeric code back;
  `agy acp --login` does the same in a terminal. [sources 3, 11]

### 5.2 Consumer vs Workspace vs enterprise

| Account | Antigravity entitlement | Label |
|---|---|---|
| Personal Google Account | Free baseline; Google AI Plus/Pro/Ultra raise quota and model access | docs [source 4] |
| Google Workspace / Cloud Identity | "Google Workspace plans don't include Antigravity plans or higher rate limits." Signing in gives a limited **Antigravity Starter Quota**; options are a personal account, a pay-as-you-go Google Cloud project, or Gemini Enterprise | docs [sources 3, 6] |
| Gemini Enterprise / Google Cloud | Business account under **Google Cloud Terms of Service**; seat licenses or pay-as-you-go; admin controls | docs [sources 3, 6, 7] |

**For NEXUS**, the owner is a single person on a workstation. The documented, non-billed-per-token entitlement route is
a **personal Google account** on a consumer plan. A Workspace account would not carry an Antigravity plan and would
force the owner into a personal account or a billed Google Cloud project. [inferred]

### 5.3 Where credentials are stored

| Credential | Store | Label |
|---|---|---|
| Antigravity account session (App/CLI/IDE) | OS keyring — **Windows Credential Manager** on Windows | docs [source 3] |
| CLI settings (model, effort, permissions, agent mode) | `~/.gemini/antigravity-cli/settings.json` (plain JSON, `0600`-style user-only rewrite) | docs [sources 12, 16] |
| CLI logs | `~/.gemini/antigravity-cli/log/` (`acp-*.log`) | docs [source 11] |
| MCP OAuth access tokens | `~/.gemini/antigravity/mcp_oauth_tokens.json` | docs [source 15] |
| Claude/Gemini API keys (if chosen) | environment (`GEMINI_API_KEY`); never in Antigravity's own keyring | docs [sources 3, 18] |
| ADC (enterprise/pay-as-you-go) | Google Cloud ADC store (`gcloud auth application-default login`) | docs [sources 3, 18] |

The prior 2026-12-05 note reported a Windows Credential Manager target `gemini:antigravity` left by the IDE. That
entry's validity and whether `agy` reuses it were not verified here. [unverified]

### 5.4 API keys and service accounts

- **Gemini API key:** exists, but it is a **different billing route**. Setting `GEMINI_API_KEY` alone does nothing;
  the CLI requires `"modelProvider": "gemini"` in `settings.json`, then "Model requests go directly to the Gemini API,
  and the CLI never establishes an account session." Only `GEMINI_API_KEY` is read (not `GOOGLE_API_KEY`, not `.env`).
  [sources 3, 12]
- **ADC:** supported for the CLI with `AGY_ADC_AUTH=true` (and optional `GOOGLE_CLOUD_QUOTA_PROJECT`,
  `GOOGLE_CLOUD_LOCATION`), and for business/pay-as-you-go or Gemini Enterprise. [sources 3, 18]
- **Service accounts:** the **SDK in Standard ADC mode** can run on attached service accounts or Workload Identity
  Federation in Cloud Run/GKE/Compute, and the CLI/business path is governed by Google Cloud IAM. No documented
  service-account sign-in exists for the **consumer CLI entitlement**. [sources 3, 18; inferred for the last clause]
- **No BYOK/BYO endpoint** is offered "for additional rate limits" on the consumer plans. [source 4]

**Therefore** a NEXUS adapter using the owner's consumer entitlement must use the OAuth personal route and must treat
`GEMINI_API_KEY`, ADC and Gemini Enterprise as separate, owner-authorised (and potentially billed) modes. [inferred]

## 6. Headless / non-interactive agent mode (the orchestrator surface)

### 6.1 Invocation and output

Documented headless shape [source 9]:

```text
agy -p "<prompt>" --output-format json --model <slug> --effort <level> --print-timeout 15m
agy --input-format stream-json --output-format stream-json   # prompts as stdin "user" events, one process, many turns
```

| Item | Documented behaviour | Label |
|---|---|---|
| Output formats | `text` (default), `json` (one envelope at completion), `stream-json` (NDJSON events) | docs |
| Stream events | one `init`, then `step_update` events, then one `result` per turn | docs |
| `step_update.step_type` | `user_input`, `agent_response`, `tool`, `checkpoint`; `state` `ACTIVE`/`DONE` | docs |
| `result.status` | `SUCCESS`, `ERROR`, `CANCELED`, `INTERRUPTED`, `INVALID`, `WAITING`, `RUNNING` | docs |
| `result.usage` | `input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`, `total_tokens` | docs |
| Usage scope | **cumulative per session**, not per turn (`response` is per turn; `num_turns`/`usage`/`duration_seconds` cumulative) | docs |
| Structured output | `--json-schema` (string, file path, or primitive type); result in `structured_output` | docs |
| Session id | `conversation_id`; resume with `--continue` or `--conversation <id>` | docs |
| Time limit | `--print-timeout`; default `0s` = **no limit** | docs |
| Exit codes | `0` success; non-zero failure; `control_request`/`control_response` or a slash command in the stream ends the session with `ERROR` and exit **2** | docs |
| Not a model list source | `agy models` is per account; an unknown `--model` exits non-zero with `ERROR` and does not silently fall back | docs |

### 6.2 Cancellation

- **Headless mode has no in-band cancel.** `control_request` is explicitly rejected: `ERROR` result, session ends,
  exit 2. Closing `stdin` "exits after the input pipe is closed and the current turn completes" — it is not an
  interrupt. [source 9]
- `SIGINT` is documented to produce `INTERRUPTED`. Windows console-signal delivery to a child is **not** documented.
  [source 9; unverified on Windows]
- **ACP has cancel:** "Cancelling a turn ends open tool calls and abandons pending permission requests." The ACP
  method is `session/cancel`; Google's page describes the behaviour but does not print the JSON method name. [sources
  10, 11; method name inferred from the ACP standard]
- NEXUS therefore needs the **Job Object** (D34) as the bounded fallback, and must not equate "stdin closed" with
  "cancelled". [inferred]

### 6.3 Permissions in headless mode

- Since **v1.5.7**, if `agentMode` is unset, `agy -p` runs in `auto` where available and `default` otherwise; pin with
  `--mode accept-edits|auto|plan` or omit `--mode` for `default`. [source 9]
- In headless mode an approval that cannot be obtained is **soft-denied**: the run continues, **exits 0**, and prints
  a notice to `stderr` naming the tool. This is a correctness trap: exit 0 does **not** prove every requested action
  ran. [source 9]
- `permissions.allow` rules (e.g. `command(git)`, `command(regex:npm run (build|lint|test))`, `write_file(...)`) grant
  tools in advance; `--dangerously-skip-permissions` approves everything and must be forbidden in NEXUS. [source 9]
- `--sandbox` is "no effect if the sandbox isn't available on your machine"; it is not a boundary. [sources 12, 16]

### 6.4 Models and effort

- `agy models` lists identifiers available to the account. The docs example lists `gemini-4-neon-*`, `gemini-4-carbon-*`,
  `gemini-4-hydrogen-*`, `gemini-pro-orchestrator*`, legacy Gemini 3.x, and (per the model table) Claude Sonnet 5.5 /
  Opus 5.5 (thinking) on paid Pro/Ultra. [sources 5, 9]
- `--effort low|medium|high|xhigh|max`, model-dependent. Most adjustable Gemini models offer low/medium/high;
  Neon and Hydrogen add `xhigh` (`Extra` in the UI); `max` only where the model publishes it; **Orchestrator is not
  adjustable**. [sources 5, 13]
- `--effort` applies to that invocation only and does **not** change the saved default; interactive `/effort <level>`
  **persists**. Model slugs can embed effort (`gemini-4-neon-xhigh`), so NEXUS must not pass a slug and a conflicting
  `--effort`. [sources 5, 13]
- Always pass explicit `--model` and `--effort`; otherwise the saved `/model` and `/effort` defaults decide. [inferred;
  docs describe the persistence]

### 6.5 Quotas and overage

- All plans get a baseline quota; **Free/Google AI Plus** refresh **weekly**; **Pro/Ultra** refresh every **five
  hours** plus weekly limits. Rate limits are "primarily determined by available capacity and exist to prevent abuse."
  No numeric token quota is published. [source 4]
- Pro/Ultra may spend **purchased AI credits** above the baseline at "standard Gemini Enterprise consumption pricing";
  the **AI Credit Overages** setting is `Never` or `Always`. [source 4]
- CLI `useG1Credits` defaults **false**; when true, credits are used after quota runs out. [sources 12, 16]
- `/usage` (`/quota`) and `/credits` expose quota/credit state; there is no documented machine-readable quota endpoint
  on the CLI. [sources 12, 9]
- No BYOK/BYO endpoint for extra rate limits, and no custom organisational tier contract. [source 4]

## 7. Terms relevant to automation, data use and pricing

### 7.1 The automation clause (verbatim)

Google Antigravity Additional Terms of Service [source 8]:

> "Do not abuse, harm, interfere with, or disrupt the Service. This includes, but is not limited to: (a) using
> entitlements or credentials (such as OAuth tokens) provided by the Antigravity service directly within third-party
> software, tools, or services outside the official Antigravity runtime; (b) modifying or bypassing the Antigravity
> runtime, or repurposing the Antigravity harness to act as a raw model proxy for an external agent loop or inference
> backend; or (c) sharing, pooling, or reselling individual entitlements across multiple users. However, running the
> unmodified Antigravity harness through its supported interfaces—such as wrapping it with a third-party user interface
> (e.g., via agent client protocol), calling it as a tool or subagent from another harness, using the Antigravity CLI
> in headless mode, or configuring it through supported customization and extension mechanisms (such as custom agents,
> MCP servers, skills, rules, hooks, plugins, or supported prompt extensions)—is permitted."

Consequences for NEXUS [inferred unless stated]:

- **Permitted:** driving the **unmodified** `agy` through **headless mode** or **ACP**, including "calling it as a tool
  or subagent from another harness". NEXUS matches the permitted sentence.
- **Forbidden:** reading the keyring/OAuth token and calling Google endpoints directly; repurposing the harness as a
  raw model proxy; sharing/pooling/reselling the owner's entitlement.
- **Reject** the IDE's internal `language_server … agentapi` surface (reported by the prior note): it is not a
  documented "supported interface".
- Violations "may result in suspension of your Antigravity access with an appeal path for re-enablement. This will
  have no impact on your broader Google account." [source 8]

### 7.2 Data use

- "We use Interactions to evaluate, develop, and improve Google and Alphabet research, products, services and machine
  learning technologies." "Google employees and contractors may access, view, review and use Interactions." Users are
  told not to submit confidential data they would not want reviewed. [source 8]
- A telemetry preference exists: App **Settings > Account > Enable Telemetry**; CLI `/config` → **Enable Telemetry**.
  "Even when your Telemetry is toggled off, Google still uses your data to provide the service, process any feedback
  and help keep Antigravity safe." [sources 8, 16]
- **NEXUS conflict:** the repo's strict privacy guard assumes repository content is not sent to a provider that may
  human-review it. Before NEXUS sends repository content through Antigravity, the owner must decide on telemetry and
  accept the Terms' data-use language. [inferred]

### 7.3 Third-party models

"If you select a third party or open source model as your main agent model, you will be subject to the terms of that
model. For Anthropic specifically, you agree to be bound by its terms and conditions found at
`https://www.anthropic.com/legal/commercial-terms`." [source 8] Selecting a Claude model inside Antigravity therefore
binds the owner to Anthropic's **commercial** terms and is billed through Google, not through the owner's Anthropic
plan. [inferred]

### 7.4 Pricing / billing

| Plan | What the fetched page says | Label |
|---|---|---|
| Individual (Free) | `$0/month`; baseline quota; Gemini 4 Hydrogen | docs [source 7] |
| Google AI Pro | Higher 5-hour quota, higher weekly limits, optional AI credit overages; Neon/Carbon/Orchestrator, Claude Sonnet/Opus 5.5 (thinking) | docs [source 7] |
| Google AI Ultra | Highest quota, full third-party model access, AI credit overages | docs [source 7] |
| Business (Google Cloud) | Standard/Plus from **`$30 USD` per seat per month**; pay-as-you-go **`$0` seat fee**, consumption-based; spend caps | docs [source 7] |
| Overages | AI credits "consumed at standard Gemini Enterprise consumption pricing" | docs [source 4] |

The fetched pricing page did **not** print consumer Pro/Ultra dollar amounts (it links to Google One plans); those
numbers are not invented here. [unverified]

## 8. What NEXUS could integrate, and what it could not

### 8.1 Recommended adapter shape (not implemented)

This mirrors the existing `nexus.exec-capabilities/1` manifests (`config/adapters/kilo.json`,
`config/adapters/claude-code.json`) and D46/D48. A draft already exists at
`docs/research/harnesses/draft-antigravity.json`; it should be re-validated, not copied to `config/adapters/`, until
Phase 0/1 pass.

- **Role:** `worker` only. Antigravity is not a NEXUS principal.
- **Transport, preferred:** **ACP** `agy acp` (stdio JSON-RPC, protocol v1). It is the only documented in-band cancel
  and supports resume and session config options. Reuse the R1D ACP client (`docs/research/acp.md`, D48/U1).
- **Transport, simpler fallback:** headless `agy --input-format stream-json --output-format stream-json`. It has no
  in-band cancel, so cancellation is the Job Object only; this is a first slice, not the target.
- **Process:** inside the task's Job Object (D34). Run in the worktree. Do not use the IDE.
- **Auth pre-flight (every launch):**
  - Require the owner's **`oauth-personal`** route. Refuse if `modelProvider: "gemini"` is set or `GEMINI_API_KEY` is
    present in the effective environment; refuse ADC (`AGY_ADC_AUTH`, `GOOGLE_CLOUD_PROJECT`) unless the owner has
    authorised that billed route. Failure is `AUTH_HOLD`, never a fallback. [inferred from sources 3, 12, 18]
  - Strip `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `AGY_ADC_AUTH`, `GOOGLE_GEMINI_BASE_URL`, and Cloud project/location
    variables from the child environment.
  - Check `settings.json` for `useG1Credits: true` and refuse, because that spends purchased credits. [sources 12, 16]
- **Version pin:** `agy` self-updates. Record `agy --version` every run and refuse a version the manifest has not
  qualified (D46 discipline). Optionally set `AGY_CLI_DISABLE_AUTO_UPDATE=true` for the child to prevent mid-run
  replacement. [sources 14, 20]
- **Model / effort:** pass explicit `--model <slug>` and `--effort <level>`; never pass a slug that embeds a
  conflicting effort; discover the account's models with `agy models` and the current/available tiers with
  `agy -p "/effort" --output-format json` (the latter is answered by the CLI; that it makes no model call is
  **unverified**). [sources 5, 9, 13]
- **Permissions:** pin `--mode` explicitly; grant only scoped `permissions.allow` rules; forbid
  `--dangerously-skip-permissions`; do not treat `--sandbox` as a boundary. [sources 9, 12, 16]
- **Event normalization:**

  | Antigravity | NEXUS |
  |---|---|
  | `init.conversation_id` | session id |
  | `step_update` `tool` (`tool_info{name,parameters,output,error}`) | tool event |
  | `step_update` `agent_response.text_delta` | message stream |
  | `result.status` `SUCCESS` / `ERROR` / `CANCELED` / `INTERRUPTED` / `WAITING` / `INVALID` / `RUNNING` | `WORKER_DONE` / `WORKER_FAILED` / cancelled / cancelled / blocked-on-input / `WORKER_FAILED` / in-progress |
  | `result.usage` (cumulative) | take per-turn deltas, never the raw total |
  | headless exit 0 with a stderr soft-deny notice | **not** automatic success; surface the notice |

- **Cancellation:** ACP `session/cancel`; Job Object fallback. Keep "local interrupted" distinct from any remote stop
  (D48 rule 4). Headless: Job Object only; stdin close is not a cancel.
- **Resume:** ACP session load/resume (history is not replayed) or headless `--conversation <id>`. [sources 9, 11]
- **Goals (D53):** Antigravity has `/goal`, `/swarm`, `/teamwork` and SDK triggers, but any native "complete" is a
  worker claim. NEXUS keeps cross-run continuation, criteria and completion. [sources 12, 17]

A minimal draft capability block would look like this (illustrative only; not written to `config/adapters/`):

```json
{
  "schema": "nexus.exec-capabilities/1",
  "harness": {"id": "antigravity", "executable": "agy", "tested_version": null,
              "self_update": "record `agy --version` every run; refuse unqualified versions"},
  "roles": ["worker"],
  "auth": {"required_mode": "oauth-personal",
           "forbidden_modes": ["gemini-api-key", "agent-platform", "oauth-business"],
           "strip_env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "AGY_ADC_AUTH", "GOOGLE_GEMINI_BASE_URL"]},
  "acp": {"command": ["agy", "acp"], "protocol_version": 1, "cancel": "session/cancel",
          "resume": "session/load", "options": ["Model", "Thinking level"]}
}
```

### 8.2 What NEXUS cannot do

| Cannot | Why | Label |
|---|---|---|
| Read the keyring/OAuth token and call Google directly | Terms clause (a); security boundary | docs [source 8] |
| Use Antigravity as a raw model proxy / inference backend | Terms clause (b) | docs [source 8] |
| Pool or share the owner's entitlement across users | Terms clause (c) | docs [source 8] |
| Drive the IDE internals (`language_server … agentapi`) | Not a documented supported interface; terms risk | inferred (prior note) |
| Get a guaranteed numeric token quota | Quotas are capacity-based and unpublished | docs [source 4] |
| Get Claude models over ACP in an arbitrary client | "Third-party models are only offered to JetBrains IDEs …, Android Studio, …, Zed, and Xcode" | docs [source 11] |
| Treat `--sandbox`/`auto` as a security boundary | Sandbox may have "no effect"; auto silently downgrades | docs [sources 12, 16] |
| Assume headless exit 0 means every action ran | Approval-needing actions are soft-denied and exit 0 | docs [source 9] |
| Use a per-run settings file | No documented per-run settings path; `settings.json` is global | unverified [inferred] |
| Avoid a one-time interactive login | Headless/ACP reuse cached credentials; a non-interactive unauthenticated run exits | docs [sources 9, 11] |

**No adapter now.** Following D71's pattern, the next step is a **bounded discovery probe**, not an implementation.
It needs the owner's explicit approval because it installs third-party software and authenticates an account.

## 9. Owner action required (ready-to-paste)

```text
Owner decision needed for R2E (Antigravity integration research).

Antigravity's automatable surface is the `agy` CLI, which is NOT installed. Only the GUI IDE is present.
NEXUS needs your explicit approval for each step below; nothing has been installed, logged in or called.

1) INSTALL (third-party software, user-space, no admin):
   Source: https://antigravity.google/cli/install.ps1
   Command: PowerShell `irm https://antigravity.google/cli/install.ps1 | iex`
   Installs to: %LOCALAPPDATA%\agy\bin\agy.exe (adds PATH via `agy install` unless --skip-path)
   Current version as of 2026-12-06: 1.5.25
     URL:    https://storage.googleapis.com/antigravity-public/antigravity-cli/1.5.25-4542227695927296/windows-x64/cli_windows_x64.exe
     SHA512: e1fed5a7e87a1235822a3714f898481bffa0597be98fa72bc6b1fce7e31930daf1b0d47c1d6ba949202d8853862551b3c9ab382d7c935a7af0e1d0bbc646f2e5
   Note: the installer is NOT version-pinned and the CLI self-updates in the background.
         Do you want a pinned install (download the exact URL and verify the SHA-512), or accept the
         current/auto-updating installer? May I set AGY_CLI_DISABLE_AUTO_UPDATE=true for NEXUS runs?

2) ACCOUNT TYPE / LOGIN:
   NEXUS needs the personal-Google-OAuth route; that is the only non-per-token consumer entitlement.
   - Which Google account should `agy` use, and what is its plan (Free / Google AI Plus / Pro / Ultra)?
     (A Google Workspace account does NOT include an Antigravity plan; it gets a limited starter quota.)
   - Please run `agy` once interactively and choose "Google OAuth" with that personal account.
     Do NOT choose "Use a Google Cloud project" (pay-as-you-go) and do NOT set a Gemini API key.
   - The CLI may silently reuse an existing IDE sign-in from Windows Credential Manager. If you prefer a
     clean login, run `/logout` first, then sign in again.
   - Confirm you consent to the Google Antigravity Additional Terms and the data-use wording:
     Google may use and human-review "Interactions" to improve its products; telemetry can be turned off in
     Settings, but Google still uses data to provide the service.

3) BILLING SAFETY:
   - Please confirm "AI Credit Overages" is set to NEVER and `useG1Credits` is OFF, so no purchased AI credits
     are spent. (Overages bill at Gemini Enterprise consumption pricing.)
   - Confirm the account has no credit balance that could be consumed automatically.

4) CONSENT TO A BOUNDED PHASE 1:
   - One minimal real turn on the cheapest available model at effort `low`.
   - One ACP `session/cancel` probe on a long tool-using turn.
   - One resume turn.
   - No repository content beyond a throwaway test repo; expected usage is a few thousand tokens of included
     plan quota, and no money if overages are off.
   Do you authorize Phase 1 under your plan?

5) WINDOWS SANDBOX (only if you want `auto` mode):
   - `auto` needs Antigravity's terminal sandbox (CLI v1.4.4+ on Windows). If your Windows build does not
     support it, `agy` silently runs `default` and NEXUS will pin `default`/`accept-edits` explicitly.

If you would rather not install anything, say so; R2E stays at documentation and no Antigravity adapter is built.
```

## 10. Limitations and open questions

- **No live Antigravity run.** Every behavioural claim is from official docs fetched 2026-12-06; none was observed on
  this workstation. Headless event shapes, cancel latency, resume retention, Windows signal behaviour, and whether
  `agy -p "/effort"` / `"/usage"` make no model call are **unverified**.
- **No read of the stored credential.** The prior note's `gemini:antigravity` keyring entry was not re-checked; whether
  `agy` reuses it is unknown. No keyring entry, token or log was read.
- **Release dates.** The `/releases?tab=cli` page is client-rendered and returned no list; App 2.38.0's changelog date
  was partly masked in the fetch. CLI 1.5.25 comes from the official manifest, which is the strongest source here.
- **SDK route not assessed for NEXUS.** The Python SDK (0.1.24 alpha) is a plausible *second* route using a Gemini API
  key/ADC, but that is billed differently and is outside the owner's consumer entitlement. The managed cloud
  "Gemini API Antigravity Agent" REST/gRPC service was referenced but not fetched.
- **Third-party models over ACP.** Google's ACP page restricts third-party models to specific editors; whether a NEXUS
  ACP client would see Claude models is unknown. The headless route may differ, but that is unverified.
- **Per-run settings isolation.** No documented per-run settings path; the adapter would have to own/guard the global
  `~/.gemini/antigravity-cli/settings.json`, which is a shared resource. This needs a design decision and D26 tests.
- **Numeric quotas.** Not published; NEXUS can only observe `/usage`/`/credits` and usage events, not assert a budget.
- **Terms interpretation.** This note is engineering research, not legal advice. The permitted/forbidden reading is
  mine; the owner should confirm before any distribution or multi-user use.

## 11. Source count

**21** official Google-hosted pages/artifacts were fetched and are listed in §1. Two additional URLs
(`agentclientprotocol.com`, the SDK GitHub/PyPI pages) are named as references but were not fetched and are not
counted.
