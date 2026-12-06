# Lightweight coding harnesses: Pi and comparable open-source agents (R2F update to D71)

Mission R2, task R2F. This is a **docs-only research update** to D71. Nothing was installed, no harness was run,
no model was called and no provider login was made. The host facts for this wave are that `pi`, `codex` and
`antigravity` are **not installed**; no `--help` or `--version` of them was available to run.

- Read/access date for every URL below: **2026-12-06**, unless a source says otherwise.
- NEXUS baseline read: `main` at `6653c43` in this worktree; D71 and the D71 source study were read in full.
- Labels: **V** = verified from the pinned source/docs/repository API; **C** = official claim not executed here;
  **I** = inferred from source/docs, not observed; **U** = unverified or not reachable.
- Third-party content is treated as untrusted data. No protected location, transcript or state directory was read.

## Summary

1. **D71's Pi is `earendil-works/pi` v1.8.0, commit `867444aa64f64a5dd69efe74a620530fa5fd37ea`, MIT.** It is
   still the latest release on 2026-12-06 (published 2026-12-03); the repository was pushed again on 2026-12-06.
   D71's assessment stands: tiny default prompt, JSONL/RPC, in-band abort, session resume, relocatable agent
   directory, native Windows, no permission layer, and the same operational gotchas.
2. **The one material change since the D71 write-up is native MCP.** Pi 1.8.0 ships built-in MCP (stdio and
   streamable HTTP), including the `2026-07-28` revision. D71's adapter sketch already runs `--no-mcp`; that remains
   the right probe setting. Pi still has **no ACP mode** documented and **no approval/permission layer**.
3. **The alternatives are real but not lighter for this purpose.** Goose 1.62.0 and OpenCode 2.4.5 are active,
   MIT/Apache-2.0, support MCP and ACP, local models, permission rules and headless JSON; Cline CLI 3.0.76 is active
   and similar but defaults to auto-approval and has no shell deny list; Crush 0.105.0 is FSL-1.1-MIT (not OSI
   until its two-year conversion) and has no documented one-shot JSONL; Aider is a pair programmer without a
   tool-call agent loop and has slowed; OpenHands CLI is explicitly no longer maintained; mini-swe-agent is
   unchanged and unsuitable on Windows.
4. **Recommendation against D71's criteria: keep "no adapter now".** Do not substitute another harness in this
   wave. The only next step remains **one bounded, owner-approved Pi probe**: pinned v1.8.0 Windows x64 binary,
   SHA-256 verified, no package manager, `--offline`, no MCP, no login, NEXUS-owned agent directory and guard,
   against the existing local Qwen3.5-4B. Exact install and approval text are in §3 and §7.
5. **What would change the recommendation.** Build the Pi adapter if the probe passes coding and correction where
   the lean Kilo agent failed, or if a GPU host with a context-limited model enters service. Re-open the comparison
   only if the owner prioritises ACP/permission plumbing over prompt size; in that case OpenCode or Goose deserve
   their own bounded evaluation, with a larger install and security surface than the Pi probe.

---

## 1. What D71 decided, and what R2F re-checked

D71 (2026-12-05) recorded the source study at Pi v1.8.0 and decided:

- no Pi adapter now;
- one bounded probe only with the owner's explicit approval;
- build the adapter if the probe passes coding and correction, or when a GPU host with a context-limited model is
  in use;
- drop it if it fails like lean Kilo and no GPU host is planned;
- Kilo and Claude Code stay the qualified integrations.

R2F re-checked the identity of the project, the current release and maintenance signal, the controls that matter to
a Windows supervisor, and the exact install cost. It also re-examined the other open-source harnesses D71 dismissed
so that the "no third harness" conclusion is current rather than inherited.

## 2. Pi: exact project and current assessment

### 2.1 Identity and release

| Property | Value | Label / source |
|---|---|---|
| Project | `earendil-works/pi` (the earlier personal `badlogic/pi-mono` name redirects here) | V, S5 |
| Product | Pi coding-agent CLI; `pi.dev`; npm `@earendil-works/pi-coding-agent` | V, S5, S6 |
| Pinned revision assessed by D71 | tag `v1.8.0` = `867444aa64f64a5dd69efe74a620530fa5fd37ea` | V, S2, S6 |
| Latest release on 2026-12-06 | `v1.8.0`, published 2026-12-03T12:41:14Z | V, S6 |
| Repository activity | `pushed_at` 2026-12-06T06:26:38Z; 333 open issues at the read | V, S5 |
| Licence | MIT | V, S5 |
| Windows artefact | `pi-windows-x64.zip`, 62,045,181 bytes (about 59 MiB) | V, S6 |
| Windows SHA-256 | `0281e77aa0f6f0c7d7dbdc06dd1506595641fc33668bade8ab5e319d686ed879` | V, S7 |
| ACP | No ACP page in the v1.8.0 docs directory and no `acp` command in `docs/cli.md` | not documented, S9, S18 |
| MCP | Built-in support, stdio and streamable HTTP, added in v1.8.0 | V, S6, S11 |

The repository is highly active and moves quickly. A probe and any later adapter must pin the version and verify the
release hash; `main` is not a stable target.

### 2.2 Architecture

- **Agent loop.** Two nested loops: the inner loop continues while the last assistant message has tool calls or
  steering messages are queued; the outer loop consumes queued follow-ups. The run ends when an assistant message
  has no tool calls and nothing is queued, or early on `stopReason` `error`/`aborted`, or when an extension's
  `finishTurn` hook returns `end`. **There is no core turn or step limit**; NEXUS must supply a wall-clock or
  turn-count bound. V at v1.8.0, S2; unchanged by the 1.8.0 release notes, S6.
- **Tools and schemas.** Defaults are `read`, `bash`, `edit`, `write`. Optional built-ins are `powershell`, `grep`,
  `find`, `ls`, `codemode` and `tool_search`; MCP tools are named `mcp__<server>__<tool>`. The 1.8.0 CLI can replace
  the whole selection with `--tools` and remove tools with `--exclude-tools`. V, S9, S11.
- **Prompt.** The default first prompt is about **1.3–1.6k tokens (I)** by D71's source estimate; the 4-tool schema
  block is roughly 650–800 tokens (I). `--system-prompt` replaces the default preamble and suppresses the generated
  tools/rules/docs sections, so NEXUS would own the worker instructions. The prefix contains no date or clock, so
  it is cache-stable. V/I, S2, S9.
- **Context.** History is append-only; compaction is LLM summarisation. Defaults are `reserveTokens: 16384` and
  `keepRecentTokens: 20000`, which is too much reserve for a 32k model. Per-model overrides exist. V, S13.
- **Cancellation.** RPC mode accepts `{"type":"abort"}`, waits for the session, and emits
  `agent_settled {aborted:true}`. Tool process trees are killed with `taskkill /F /T` on Windows. Under NEXUS the Job
  Object remains the authoritative boundary; Pi's own tree kill is third-party behaviour inside that job. V, S2,
  S14, S15, S16.
- **Headless output.** `--mode json` writes strict LF-framed JSONL (session header, agent/turn/message/tool events,
  `agent_end`, `agent_settled`); `--mode rpc` is the long-lived JSONL control protocol. Stdout is reserved for the
  protocol. V, S10, S14.
- **Exit-code trap.** In `--mode json`, `exitCode` stays **0 even when the final message is `error` or `aborted`**.
  Only text mode sets 1 for those; only a thrown exception returns 1. The supervisor must read `stopReason`, never
  the exit code. V, S16.
- **Resume and relocation.** `--session-id`, `--session-dir`, `--session`, `--fork`, `--continue` and `--no-session`
  cover session identity and resume. `--agent-dir` relocates settings, auth, models and default session storage away
  from `~/.pi/agent`, which lets NEXUS own the whole agent directory. V, S9.
- **MCP.** v1.8.0 adds built-in MCP over stdio and streamable HTTP, with OAuth, tool exposure controls
  (`codemode`/`deferred`/`direct`/`hidden`), and the `2026-07-28` stateless revision. `--no-mcp` disables it for one
  run. Every MCP call passes through the tool pipeline, so a `tool_call` extension can block it. V, S11.
- **ACP.** No ACP mode is documented. The v1.8.0 docs directory has no `acp.md`, and `docs/cli.md` lists no `acp`
  subcommand. Do not plan on ACP for Pi without a separate source/probe check. Not documented, S9, S18.
- **Permissions and sandbox.** There is **no approval prompt before every tool call and no permission engine**.
  The security page is explicit: Pi can read, change and execute files with the account's permissions; project trust
  only gates project resources; safety must come from limiting files, credentials, processes and network, preferably
  a container/VM. A `tool_call` extension can block or rewrite calls. V/C, S8.

### 2.3 Providers and local models

- Built-in provider catalog (the major hosted providers, including Anthropic, OpenAI, Google and OpenRouter) plus a
  native **llama.cpp router**. Ollama, LM Studio, vLLM, SGLang and other OpenAI-compatible servers are configured in
  `models.json` with `api: "openai-completions"` and a base URL. V/C, S12.
- There is **no fallback for models without native tool calls**. The runtime (LM Studio, Ollama, llama.cpp
  `--jinja`) must return OpenAI `tool_calls`. V, S2, S12.
- `httpIdleTimeoutMs` defaults to **300000 ms** (5 minutes), the same shape as the D65 failure. The probe must set it
  from `local_request_timeout_ms`. V, S13.
- `models.json` `apiKey` accepts `!command`, which runs a shell command at request time. NEXUS must write this file
  itself and never let project configuration supply it. V/C, S12.
- `--offline` / `PI_OFFLINE=1` disables automatic network activity, including the version check and model-catalog
  refresh. C, S9.

### 2.4 Windows

Pi runs natively on Windows. The `bash` tool uses Git Bash found at the standard Git for Windows paths, through
`git var GIT_SHELL_PATH`, or as a `bash.exe` on `PATH`. An optional `powershell` tool uses
`pwsh.exe` first, then Windows PowerShell with `-NoProfile -NonInteractive -ExecutionPolicy Bypass`. The Windows
docs also record conhost bugs and recommend Windows Terminal. V/C, S17.

The probe does not install Git for Windows. If Git Bash is absent, the probe must use the `powershell` tool instead
or stop; installing Git Bash is a separate owner approval.

### 2.5 Maintenance

- Latest release v1.8.0 on 2026-12-03; repository pushed on 2026-12-06; 333 open issues. V, S5, S6.
- The project is very active and changes quickly, so pinning is mandatory. The source study itself is only one day
  old relative to this note, but that is not a reason to follow `main`.

### 2.6 What changed relative to D71

| Item | D71 | R2F at 2026-12-06 |
|---|---|---|
| Latest Pi release | v1.8.0 | **v1.8.0 still latest** (2026-12-03) |
| MCP | Not mentioned; adapter sketch uses `--no-mcp` | **Built-in MCP in v1.8.0**; keep `--no-mcp` for the probe |
| ACP | Not present | Still not documented |
| Permission layer | None | **Still none** |
| JSON exit code on error/abort | 0 | **Still 0** (`print-mode.ts`) |
| Turn limit | None | **Still none** |
| HTTP idle default | 300 s | **Still 300000 ms** |
| Compaction reserve | 16k | **Still 16384** |
| `models.json` command execution | Risk | **Still `!command`** |
| First prompt | ~1.3–1.6k (I) | Same tag and prompt builder; estimate stands |
| Windows controls | JSONL, abort, tree kill, resume, relocatable config | All still present |

The net change is **more capability (MCP) without more safety**. For NEXUS the probe should keep MCP off, keep the
NEXUS-owned agent directory, keep the guard extension, and keep the Job Object as the real process boundary.

## 3. What a bounded probe would install

This is the exact proposal. Nothing in this table was executed in R2F.

| Item | Exact value | Label |
|---|---|---|
| Package manager | **None.** Manual download of the release archive. No npm, pip, winget, choco, brew or go install. | design |
| Package / version | Pi coding-agent **v1.8.0** | V, S6 |
| Artefact | `pi-windows-x64.zip` | V, S6 |
| Download URL | `https://github.com/earendil-works/pi/releases/download/v1.8.0/pi-windows-x64.zip` | V, S6 |
| Size | **62,045,181 bytes** (about 59 MiB compressed); extracted footprint not measured | V, S6 |
| SHA-256 | `0281e77aa0f6f0c7d7dbdc06dd1506595641fc33668bade8ab5e319d686ed879` | V, S7 |
| Install location | `%USERPROFILE%\.dcc\tools\pi\1.8.0\` (D71 says under `%USERPROFILE%\.dcc\tools`, D18) | design |
| Files written by the install | The extracted archive contents. The exact file list is **not enumerated** here because the archive was not downloaded. | U |
| Files written by the probe | NEXUS-owned agent directory `%USERPROFILE%\.dcc\pi\agent\` (`models.json`, `settings.json`, worker prompt, guard extension, no auth), sessions under `%USERPROFILE%\.dcc\pi\sessions\`, and a disposable scratch worktree. The probe is designed to write only there; whether Pi touches `~/.pi` outside `--agent-dir` is unverified. No registry, machine PATH or system-directory writes. | design, U |
| Network during install | One HTTPS download from GitHub. | design |
| Network during run | `--offline` and `PI_OFFLINE=1`; only the loopback LM Studio endpoint (`127.0.0.1:1234`). No pi.dev, no OAuth, no provider API, no billed call. | design, S9 |
| Model | The existing local **Qwen3.5-4B Q4_K_M** in LM Studio, as used by D69. If it is not present, a model download is a separate approval and is **not** part of this install. | design |
| Git Bash | Not installed by the probe. If absent, use the `powershell` tool or stop. | design |
| Elevation | None. User-space only (D11). | design |
| Cleanup | Delete `%USERPROFILE%\.dcc\tools\pi\1.8.0` and `%USERPROFILE%\.dcc\pi`. No uninstaller, no registry entries. | design |

Proposed run shape (inside the existing Job Object, in a disposable worktree, prompt on stdin):

```text
pi --mode rpc --agent-dir %USERPROFILE%\.dcc\pi\agent --session-dir %USERPROFILE%\.dcc\pi\sessions
   --session-id <task>-a<attempt> --offline -na -nc -ns -np -ne
   -e %USERPROFILE%\.dcc\pi\agent\nexus-guard.ts --no-mcp
   --tools read,edit,write,bash --system-prompt %USERPROFILE%\.dcc\pi\agent\nexus-worker-prompt.md
   --provider lmstudio --model <qwen3.5-4b-model-id>
```

- `-na`/`--no-approve` ignores trust-gated project resources; `-nc` disables project `AGENTS.md`/`CLAUDE.md`;
  `-ns` disables skills; `-np` disables prompt templates; `-ne` disables discovered/configured extensions while an
  explicit `-e` path still loads (the NEXUS guard). V, S9.
- `--no-mcp` removes the MCP surface added in 1.8.0. V, S9, S11.
- The NEXUS-owned `settings.json` must set `httpIdleTimeoutMs` and `retry.provider.timeoutMs` from
  `local_request_timeout_ms`, size compaction to the model's real context, set `enableAnalytics: false`, and select
  the shell. The NEXUS-owned `models.json` must contain one loopback provider, a literal dummy key and no `!command`.
  V/I, S12, S13.
- The guard extension's `tool_call` hook blocks the owner's global denies (winget, choco, msiexec, `-Verb RunAs`,
  `npm -g`, `*.msi`) and writes/edits outside the worktree. This is a guard rail, not a boundary; the Job Object,
  the worktree and the post-run diff check remain the enforced controls. D71's D26 rule applies: add a test that
  `python -m pytest` and `git commit` pass while `winget install` and an outside-worktree write are blocked.
- The probe is one D69 qualification task: coding, correction, cancellation. Bound it to 30 minutes wall clock and
  record first-step input tokens, time to first token, pass/fail per step, abort latency and the measured exit code.
  The outcome is read from `stopReason`, not from the exit code.

## 4. Comparable open-source harnesses

### 4.1 Method

Repository identity, licence, latest release, release date and last push came from the GitHub REST API or the
release Atom feed on 2026-12-06 (S5, S19-S21, S26-S27, S31-S32, S39-S41, S47-S48, S53-S54, S56-S57). Feature
claims come from the projects' official documentation and source at the version shown. No harness was installed or
run. "Not documented" means the current docs do not describe the feature; it is not proof that no hidden mode
exists.

### 4.2 Identity, currency and licence

| Harness | Repo / version assessed | Latest release (date) | Last push | Licence | Windows | Current? |
|---|---|---|---|---|---|---|
| **Pi** | `earendil-works/pi` v1.8.0 `867444aa` | v1.8.0 (2026-12-03) | 2026-12-06 | MIT | Native; Git Bash or PowerShell | Yes, very active |
| **Aider** | `Aider-AI/aider` v0.86.x | v0.86.0 (2025-08-09); tags v0.86.2/v0.86.3.dev (2026-02-12) | 2026-05-22 | Apache-2.0 | Supported via Python/`install.ps1` | Slowing; not current as an agent |
| **Goose** | `aaif-goose/goose` v1.62.0 | v1.62.0 (2026-12-04) | 2026-12-04 | Apache-2.0 | Native CLI and Desktop | Yes |
| **OpenCode** | `anomalyco/opencode` v2.4.5 | v2.4.5 (2026-12-04) | 2026-12-06 | MIT | Standalone Windows binaries; package managers unsupported | Yes, very active |
| **Crush** | `charmbracelet/crush` v0.105.0 | v0.105.0 (2026-12-03) | 2026-12-05 | **FSL-1.1-MIT** (not OSI until conversion) | Native | Yes, but licence excludes it |
| **Cline CLI** | `cline/cline` CLI v3.0.76 | CLI v3.0.76 (2026-11-26) | 2026-12-06 | Apache-2.0 | Node/npm; native desktop | Yes |
| **OpenHands CLI** | `OpenHands/OpenHands-CLI` 1.16.0 | 1.16.0 (2026-05-08) | 2026-10-22 | MIT | No Windows release asset | **No: README says no longer maintained** |
| **mini-swe-agent** | `SWE-agent/mini-swe-agent` v2.4.6 | v2.4.6 (2026-07-23) | 2026-11-23 | MIT | Effectively no | Maintained, but unchanged verdict |

### 4.3 Controls and fit

| Harness | Agent loop / tools | Sandbox or permission model | Local models | Headless / JSON | ACP | MCP | Probe install cost |
|---|---|---|---|---|---|---|---|
| **Pi** | Two nested loops; defaults read/bash/edit/write; optional powershell/grep/find/ls/codemode; no turn cap | **None**; `tool_call` extension hook; OS isolation recommended | llama.cpp native; Ollama/LM Studio/vLLM/SGLang via `models.json` | `--mode json` JSONL; `--mode rpc`; exit 0 on error/abort | No (not documented) | Yes, built-in in 1.8.0 | **62 MB zip, no package manager** |
| **Aider** | Pair programmer; model proposes edits, aider applies them; no model shell tool; aider can run tests/git | No OS sandbox; the model has no command tool | Ollama, LM Studio, OpenAI-compatible via LiteLLM | `--message` one-shot text; no JSON event stream documented | No | No | Python `aider-install` / `aider-chat` environment |
| **Goose** | Agent loop with extensions; built-in developer extension; `--max-turns` default 1000 | Approval modes `auto/approve/chat/smart_approve`; `--container` runs extensions in Docker; no OS sandbox documented | `goose local-models`; Ollama and many providers | `goose run --output-format text/json/stream-json` | **Yes** (`goose acp`, `goose serve`) | Yes, native extensions | Windows installer/portable ZIP or CLI script; Rust binary |
| **OpenCode** | Client/server agent loop with tools, subagents, plugins; shared background server owns sessions and tool execution | Ordered permission rules allow/deny/ask; `shell` runs with host authority; no OS sandbox documented | Ollama, LM Studio, vLLM built-in discovery; any OpenAI-compatible | `opencode run --format json` JSONL | **Yes** (`opencode acp`, v1) | Yes | Standalone Windows zip or npm `@opencode/cli` (postinstall) |
| **Crush** | Go TUI agent; tools, LSP, MCP, hooks, plugins; client/server mode | Permission prompts; `--yolo`; config is trusted Bash; no OS sandbox documented | Local models and custom OpenAI/Anthropic-compatible providers | TUI and `crush server` HTTP API; **no documented one-shot JSONL** | No documented command | Yes (http/stdio/sse) | npm `@charmland/crush`, winget, brew or Go |
| **Cline CLI** | Agent loop; tools, hooks, plugins, teams, schedules; shared engine with IDE/Desktop | **No shell allow/deny list**; `PreToolUse` hooks; auto-approve defaults to **true**; no OS sandbox documented | Ollama, LM Studio, Atomic Chat | `cline --json` JSONL | **Yes** (`--acp`) | Yes (`cline mcp`) | Global npm `cline` (Node) |
| **OpenHands CLI** | Agent SDK loop; tools; confirmation modes; subagents | Confirmation or `--always-approve`; no OS sandbox documented | LiteLLM providers and local endpoints | `openhands --headless --json` | **Yes** (`openhands acp`) | Yes | uv/Python tool install; no Windows binary |
| **mini-swe-agent** | One bash tool; sentinel finish; step/cost/time limits | Confirm/yolo; no deny list; Windows kills only the shell | LiteLLM/local endpoints | Trajectory file; no event stream | No | No | Python + large LiteLLM tree |

Hosted-provider coverage is broad in every candidate. Aider and OpenHands use LiteLLM; Goose and OpenCode use their
own catalogs (Anthropic, OpenAI, Google, OpenRouter, Bedrock, Azure/Vertex and OpenAI-compatible endpoints); Crush and
Cline list the same major providers plus custom endpoints. The differentiator for D71 is not the cloud list; it is
local-model support, the size of the first prompt, and the headless/cancellation contract.

Tool-schema weight is only measured for Pi. Goose, OpenCode, Crush and Cline expose a broad tool/extension surface
(shell, file edits, search, web, subagents, MCP/plugins); their first-prompt token counts were **not measured** and
should not be assumed small. Pi's four-tool default set is the reason it remains the only lightweight candidate.

### 4.4 Per-harness notes

**Pi** is the only harness here that is lightweight by design. It has a four-tool default set, a replaceable system
prompt and a 1.3–1.6k-token first prompt (I). Its controls fit a Windows supervisor: JSONL, RPC abort, session
resume, a relocatable agent directory and native Windows. Its weaknesses are equally clear: no permission layer, no
turn cap, a 5-minute idle timeout, a 16k compaction reserve, no text-tool-call fallback, and `models.json` command
execution. The 1.8.0 MCP addition is useful for other users but must be off for this probe. D71's gotcha list is
still accurate.

**Aider** is a different interaction model. The model does not call tools or use a shell; it returns edit blocks
that Aider applies, and Aider itself can run `--test-cmd` / `--auto-test` and commit. It supports local models through
LiteLLM/Ollama, but it has no documented JSON event stream and no MCP or ACP. Maintenance has slowed: the last
stable release in the API is v0.86.0 (2025-08-09), with newer tags v0.86.2 / v0.86.3.dev in February 2026 and a
last push in May 2026.
It is not a drop-in supervisor-driven worker.

**Goose** is the strongest ACP-native alternative. It has `goose acp`, an ACP HTTP server, native MCP extensions,
`goose run --output-format stream-json`, `--max-turns`, local-model commands, Windows installers and an explicit
approval system. It is also a much larger product: Rust binary/installer, extension/recipe model, and no OS sandbox
documented. It fails D71's "lightweight first prompt" criterion by design, and a probe would install far more than a
62 MB archive.

**OpenCode** is the most complete operational match: MIT, very active, full ACP v1 (load/resume/fork/cancel),
MCP, ordered permissions, local discovery for Ollama/LM Studio/vLLM, and `opencode run --format json`. It is not a
lightweight harness: a shared background server owns sessions and tool execution, the surface includes agents,
plugins, subagents, a desktop app and a web app, and no first-prompt measurement exists. It is a credible
**fallback if ACP/permissions become the priority**, not a substitute for the Pi probe.

**Crush** is capable and cross-platform, with MCP, LSP, hooks and client/server mode, but its licence is
**FSL-1.1-MIT**, which restricts competing commercial use until the two-year MIT conversion. That is not an OSI
licence at the assessed release and is enough to exclude it from this comparison, consistent with the earlier
survey's free/open-source preference. It also
lacks a documented one-shot JSONL mode; automation would use its HTTP server API.

**Cline CLI** is active and feature-rich: `cline --json` JSONL, `--acp`, MCP, local Ollama/LM Studio, sessions and
worktrees. The safety posture is the problem for NEXUS: the CLI has **no allow or deny list for shell commands**
(only `PreToolUse` hooks), and `--auto-approve` defaults to **true**. It is a global npm install and a full product
surface. It would need a strong hook policy and a separate security review before any probe.

**OpenHands CLI** is no longer a candidate. Its README says the project is "no longer actively maintained" and
recommends Agent Canvas. Its last release is 1.16.0 (2026-05-08), its last push is 2026-10-22, and its release assets
cover Linux and macOS but not Windows. It has ACP, MCP, headless `--json` and LiteLLM local models, but currency and
Windows support fail first.

**mini-swe-agent** is unchanged from D71. It remains minimal (one bash tool, sentinel finish, step/cost/time limits)
but its Windows execution and process-tree handling are unsuitable for NEXUS. The last release is v2.4.6
(2026-07-23); the repository was pushed on 2026-11-23. No re-probe is justified.

## 5. Recommendation against D71's criteria

| D71 criterion | Pi | Best alternative | Verdict |
|---|---|---|---|
| Tiny, cache-stable first prompt | ~1.3–1.6k (I), replaceable prompt, no clock | None measured; OpenCode/Goose/Cline are full products | **Pi only** |
| Windows supervisor controls | JSONL, RPC abort, tree kill, resume, `--agent-dir`, native Windows | Goose/OpenCode/Cline have ACP/JSONL and permission systems | Pi passes; alternatives pass with more surface |
| Small-model discipline | Default prompt has no test/verify/finish guidance | Not assessed for the alternatives | NEXUS must supply the prompt |
| Known gotchas handled | Exit 0 on error/abort, no turn cap, 300 s idle, 16k reserve, no tool-call fallback, `!command` | OpenCode also has non-interactive `ask` decisions; Cline defaults to auto-approve | Pi's list is known and testable |
| Permission layer | **None** | Goose/OpenCode/Cline have cooperative approvals; none is an OS sandbox | Pi needs the NEXUS guard; alternatives reduce this work but add surface |
| Bounded probe cost | **62 MB zip, no package manager, no login, no PATH/registry** | npm/Rust installer/Python tool installs; larger | Pi is the cheapest safe probe |
| Licence | MIT | Goose/OpenCode/Cline MIT/Apache-2.0; Crush FSL | Pi is clean |
| Currency | v1.8.0 latest, very active | Goose/OpenCode/Cline active; Aider/OpenHands not | Pi is current |

**Decision: keep D71's "no adapter now."** The evidence supports the same next step, not a new adapter:

1. **Run the one bounded Pi probe only with the owner's explicit approval** in §7. It is cheap, reversible, uses no
   package manager, no login and no network beyond the loopback model, and it answers the only question D71 left
   open: whether Pi plus a NEXUS short prompt can pass coding and correction where lean Kilo failed.
2. **Do not substitute OpenCode, Goose or Cline in this wave.** They are credible, but they are not lighter: a probe
   would install a larger product, open a broader permission/MCP/ACP surface, and require its own security review.
   Re-open that comparison only if the owner changes the priority from "smallest prompt on a CPU host" to "ACP and
   permission plumbing", or if a GPU host changes the economics.
3. **Build the Pi adapter only if the probe passes coding and correction**, or if a GPU host with a context-limited
   model is in service. **Drop it** if it fails like lean Kilo and no GPU host is planned. In that case the limit is
   model capability, not harness overhead, and Kilo's guidance-rich prompt is already qualified.
4. **Do not treat the 1.8.0 MCP addition as a reason to build.** It is a capability for other users; for NEXUS it is
   one more surface to disable in the probe and to guard if the adapter is built.
5. **Re-check the comparison if Pi gains a permission layer or ACP, or if Kilo gains a supported way to shrink its
   fixed prompt overhead.** Either change would alter the cost/benefit.

## 6. Limitations and unverified items

- **Nothing was installed or run.** Pi, Codex and Antigravity are not installed on this host; no `--version`, `--help`
  or model call was possible. Every runtime claim is from the pinned source/docs or D71's source study.
- **Pi's first-prompt figure is an estimate**, not a measurement. This note did not measure it. The same applies to
  every competitor; "not lightweight" is an inference from product shape and documentation, not a measured token
  count.
- **The extracted Pi footprint and file list are not measured.** The compressed asset size and SHA-256 are measured
  from the release metadata and `SHA256SUMS`. The archive was not downloaded.
- **Pi MCP is verified from the v1.8.0 release notes and docs**, but no MCP server was run.
- **Pi ACP is "not documented", not proven absent.** The v1.8.0 docs directory has no ACP page and the CLI reference
  has no ACP command. A source-level check of the current `main` was not performed.
- **OpenCode's non-interactive permission behaviour** is only partly documented. The official docs say
  non-interactive clients must decide how to handle `ask` and that configured denies remain enforced; third-party
  reports of exit-code behaviour on auto-rejection were not adopted as fact.
- **Goose, Cline and Crush sandbox statements** are "not documented as an OS sandbox" rather than a verified
  absence. Their approval/hook mechanisms are cooperative, like Pi's.
- **Aider's lack of MCP/ACP** is based on the absence of those features in the 0.86 docs, not on a full source
  audit.
- **GitHub metadata is a snapshot.** Versions, dates and last-push times change after 2026-12-06.
- **Web access worked from this session.** All cited URLs were reachable on 2026-12-06 unless marked otherwise.

## 7. Owner approvals and questions

### 7.1 Exact approval requested for the Pi probe

> I approve downloading and extracting the Pi v1.8.0 Windows x64 release `pi-windows-x64.zip`
> (62,045,181 bytes, SHA-256 `0281e77aa0f6f0c7d7dbdc06dd1506595641fc33668bade8ab5e319d686ed879`) into
> `%USERPROFILE%\.dcc\tools\pi\1.8.0`, and running one bounded Pi probe against the existing local Qwen3.5-4B
> LM Studio endpoint, inside a NEXUS Job Object and a disposable worktree, with `--offline`, `--no-mcp`,
> `--no-approve`, no provider login, no provider key, no network beyond loopback, a 30-minute wall clock, and no
> PATH, registry or administrator changes.

If the owner approves, the probe still has two prerequisites:

1. **Git Bash** must be present for the `bash` tool. If it is not, the probe uses the `powershell` tool or stops.
   Installing Git for Windows is a separate approval.
2. **The Qwen3.5-4B Q4_K_M model** must already be available in LM Studio. If it is not, downloading model weights
   is a separate approval; it is not part of the 62 MB Pi install.

If the owner refuses, D71's decision stands unchanged: no adapter, and no alternative harness is installed in this
wave.

### 7.2 Cleanup and retention

- The probe writes only under `%USERPROFILE%\.dcc\tools\pi\1.8.0`, `%USERPROFILE%\.dcc\pi` and the disposable
  worktree.
- Cleanup is deletion of those two Pi directories and the worktree. There is no uninstaller, no registry entry and no
  PATH change.
- If the probe passes, the binary and NEXUS-owned config can be retained for the adapter work. If it fails, delete
  them; the evidence (token counts, timings, abort latency, task result) belongs in EVIDENCE, not in the install.

## 8. Sources

All URLs were read on **2026-12-06** unless the entry says otherwise. Version/tag is stated where the source is
versioned. Local repository files are from `main` at `6653c43` in this worktree.

1. `docs/DECISIONS.md` D71, "Lightweight harness: Pi adapter deferred; one bounded probe only with the owner's
   approval" (read 2026-12-06).
2. `docs/research/harnesses/lightweight-harness-source-study.md`, Pi v1.8.0 `867444aa` and mini-swe-agent
   (read 2026-12-05).
3. `docs/research/COMPARISON.md` (draft; read 2026-12-06).
4. `docs/research/harnesses/lighter-local-harnesses.md`, earlier survey (read 2026-12-05).
5. https://api.github.com/repos/earendil-works/pi — repository metadata, MIT, pushed 2026-12-06.
6. https://api.github.com/repos/earendil-works/pi/releases/latest — v1.8.0, published 2026-12-03, asset sizes and
   digests.
7. https://github.com/earendil-works/pi/releases/download/v1.8.0/SHA256SUMS — `pi-windows-x64.zip` hash.
8. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/security.md — no
   permission layer, project trust, OS isolation.
9. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/cli.md — modes, session,
   tools, `--agent-dir`, `--no-mcp`, `--offline`, `--no-approve`.
10. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/json.md — JSONL framing
    and event types.
11. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/mcp.md — built-in MCP,
    exposure, permissions, protocol revisions.
12. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/models.md — local
    endpoints, llama.cpp, `models.json`, `!command`.
13. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/settings.md — 300000 ms
    idle timeout, 16384/20000 compaction defaults, tools.
14. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/rpc.md — RPC mode,
    lifecycle, abort, JSONL.
15. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/modes/rpc/rpc-mode.ts —
    `abort` command, shutdown, tool-tree cleanup.
16. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/modes/print-mode.ts —
    JSON mode exit 0 on error/abort.
17. https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/windows.md — native
    Windows, Git Bash, PowerShell, conhost issues.
18. https://api.github.com/repos/earendil-works/pi/contents/packages/coding-agent/docs?ref=v1.8.0 — docs listing;
    no ACP page.
19. https://api.github.com/repos/Aider-AI/aider — repository metadata, Apache-2.0, pushed 2026-05-22.
20. https://api.github.com/repos/Aider-AI/aider/releases/latest — v0.86.0, 2025-08-09.
21. https://github.com/Aider-AI/aider/releases.atom — v0.86.2 / v0.86.3.dev, 2026-02-12.
22. https://aider.chat/docs/scripting.html — `--message`, `--yes`, one-shot scripting.
23. https://aider.chat/docs/llms/ollama.html — local Ollama.
24. https://aider.chat/docs/install.html — `aider-install`, Python, Windows one-liner.
25. https://aider.chat/docs/config/options.html — `--test-cmd`, `--auto-test`; the docs list no model shell tool.
26. https://api.github.com/repos/aaif-goose/goose — repository metadata, Apache-2.0, pushed 2026-12-04.
27. https://github.com/aaif-goose/goose/releases.atom — v1.62.0, 2026-12-04.
28. https://goose-docs.ai/docs/guides/goose-cli-commands/ — `run --output-format`, `--max-turns`, `acp`, `serve`,
    `local-models`, modes.
29. https://goose-docs.ai/docs/quickstart — Windows CLI/Desktop installation.
30. https://goose-docs.ai/docs/guides/security/ — security guidance, approval/adversary modes.
31. https://api.github.com/repos/anomalyco/opencode — repository metadata, MIT, pushed 2026-12-06.
32. https://api.github.com/repos/anomalyco/opencode/releases/latest — v2.4.5, 2026-12-04.
33. https://opencode.ai/docs/cli/ — shared background server, `opencode run`, `--standalone`.
34. https://opencode.ai/docs/cli/commands — `run --format json`, `--auto`, `--session`, `acp`, `mcp`, `serve`.
35. https://opencode.ai/docs/acp/ — ACP v1, load/resume/fork, cancel, permissions, MCP.
36. https://opencode.ai/docs/permissions/ — ordered allow/deny/ask rules, `shell` host authority, non-interactive
    clients.
37. https://opencode.ai/docs/providers/ — Ollama, LM Studio, vLLM discovery, custom OpenAI-compatible providers.
38. https://opencode.ai/docs/ — Windows package managers unsupported; standalone Windows binaries.
39. https://api.github.com/repos/charmbracelet/crush — repository metadata, FSL/NOASSERTION, pushed 2026-12-05.
40. https://api.github.com/repos/charmbracelet/crush/tags?per_page=3 — v0.105.0.
41. https://api.github.com/repos/charmbracelet/crush/releases/latest — v0.105.0, 2026-12-03.
42. https://github.com/charmbracelet/crush — README, multi-model, MCP, Windows, install routes.
43. https://github.com/charmbracelet/crush/blob/main/LICENSE.md — FSL-1.1-MIT, competing-use restriction, MIT
    after two years.
44. https://crush.charm.land/reference/cli — `crush`, `crush server`, no documented one-shot JSONL.
45. https://crush.charm.land/configuration/index — Bash `crushrc`, permissions, MCP, trust.
46. https://crush.charm.land/providers/index — local/custom providers.
47. https://api.github.com/repos/cline/cline — repository metadata, Apache-2.0, pushed 2026-12-06.
48. https://api.github.com/repos/cline/cline/releases/tags/cli-v3.0.76 — CLI v3.0.76, 2026-11-26.
49. https://docs.cline.bot/cline-cli/overview — `npm i -g cline`, `--json`, headless, auto-approve, no shell
    allow/deny list.
50. https://docs.cline.bot/cline-cli/cli-reference — `--json` schema, `--acp`, `--data-dir`, hooks, MCP.
51. https://docs.cline.bot/provider-config/ollama — Ollama/LM Studio/Atomic Chat local models.
52. https://github.com/cline/cline — README, agent loop, plan/act, MCP, plugins, teams.
53. https://api.github.com/repos/OpenHands/OpenHands-CLI — repository metadata, MIT, pushed 2026-10-22.
54. https://api.github.com/repos/OpenHands/OpenHands-CLI/releases/latest — 1.16.0, 2026-05-08; Linux/macOS assets.
55. https://github.com/OpenHands/OpenHands-CLI — README, "no longer actively maintained", ACP, headless `--json`.
56. https://api.github.com/repos/SWE-agent/mini-swe-agent — repository metadata, MIT, pushed 2026-11-23.
57. https://api.github.com/repos/SWE-agent/mini-swe-agent/releases/latest — v2.4.6, 2026-07-23.
