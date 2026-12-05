# Lightweight coding harnesses: source-level study (LQC "Lightweight harness research"; D69 LA13)

Research note for owner mandate LQC (`docs/product/mandates/2026-12-05-LQC-local-qualification-conclusion.md`) and
D69. It follows the earlier survey `docs/research/harnesses/lighter-local-harnesses.md`, which picked Pi as the only
candidate. Read date: **2026-12-05**. The research was bounded to about 60 minutes.

Ground rules for this study:
- Nothing was installed. No harness was run, and no model was called.
- Source was read from shallow clones in the session scratchpad under `%TEMP%`, never inside the repository.
- All third-party content is treated as untrusted data (POL2).

Labels used throughout:
- **V** = verified from source at the pinned commit, or from the GitHub REST API or pi.dev.
- **C** = claimed in the project's own docs, not checked against code.
- **I** = inferred: reasoned from source or docs, not observed in a run.

All token figures are **I**: bytes ÷ 4, computed from source string sizes. Nothing here was measured.

## Summary

1. **What makes Pi different.** Pi (`earendil-works/pi`, MIT, v1.8.0) is purpose-built. It is not a stripped-down
   Kilo, and its whole first prompt is tiny.
   - Default first prompt (system prompt plus 4 tool schemas) is about **1.3–1.6k tokens (I)**. The comparable
     figures are Kilo standard at 21,054 tokens and the lean Kilo agent at 6,631.
   - With a NEXUS `--system-prompt`, the default sections (tool list, rules, docs) are dropped entirely, which gives
     about **1.2k tokens plus NEXUS's own text (V, I)**.
   - The prefix is stable across turns (no date or clock in the system prompt), so KV-cache reuse works. It runs
     natively on Windows, kills tool process trees with `taskkill /F /T`, has a strict JSONL event stream and an
     in-band RPC `abort`, and has exact session resume.
2. **Pi's default prompt gives a small model almost no help.** It contains no guidance on verifying, testing or
   finishing (V). D69 showed that removing guidance is exactly what broke the 4B model. Any value from Pi therefore
   depends on a short NEXUS-authored worker prompt that puts back the discipline small models need. A smaller harness
   alone does not supply it.
3. **Pi has no permission layer (V, by design).** The safety denies would live in a NEXUS-owned Pi extension that
   blocks commands through the `tool_call` hook, inside the existing Job Object and worktree confinement, with a
   post-run diff check.
4. **mini-swe-agent** (MIT, v2.4.6) is the most minimal (one `bash` tool, about 60 tokens of schema). It is
   **unsuitable as a NEXUS worker on Windows (V):**
   - it runs commands with `shell=True`, which means cmd.exe, under bash-only prompts;
   - on a timeout it kills only the shell on Windows;
   - it has no event stream.
   Its patterns are still worth borrowing (sentinel finish, bounded format-error retries).
5. **No third harness was studied.** The earlier survey's candidates are either heavier than Kilo (OpenHands, Qwen
   Code), rebuild the schema problem through MCP (Goose), have no agent loop (Aider), or are covered by another track
   (Codex).
6. **Recommendation: build the adapter later, not now. Do one bounded pre-adapter probe first** (§6). The adapter
   becomes worth building only if Pi plus a NEXUS worker prompt passes the qualification task that the lean Kilo
   agent failed. On GPU hosts, Pi's value is context headroom and slot density, not latency.

---

## 1. Authoritative sources and pins

| Harness | Authoritative repo | Pin | Verification | Label |
|---|---|---|---|---|
| Pi | `github.com/earendil-works/pi` (not a fork; created 2025-08-09; `badlogic/pi-mono` returns *Moved Permanently*) | tag **`v1.8.0` = `867444aa64f64a5dd69efe74a620530fa5fd37ea`**, "Release v1.8.0", 2026-12-03, published 12:41Z. The read was done at this tag. `main` HEAD `0c09d43a` (2026-12-05) differs from it by 13 files and 135 lines in `coding-agent/agent/ai` | `pi.dev` links only to `earendil-works/pi` (31 links) and npm `@earendil-works/pi-coding-agent`; `pi.dev/changelog` lists "Pi 1.8.0". The GitHub latest release is v1.8.0, with assets `pi-windows-x64.zip` and `SHA256SUMS` | V |
| mini-swe-agent | `github.com/SWE-agent/mini-swe-agent` (not a fork) | `main` `04d809ceab9df28f9adaed044884180159172930` (2026-09-03); latest tag `v2.4.6` = `a83fcae8` (2026-07-23) | GitHub API: MIT; pushed 2026-11-23 (no `main` commits since 2026-09-05 were returned) | V |
| Kilo (baseline) | `Kilo-Org/kilocode` `v7.8.40` `c0b44ac0` | — | the earlier survey; D48, D68, D69 | V (prior) |

## 2. Pi: source findings (v1.8.0, `867444aa`)

Paths are relative to `packages/`.

### 2.1 Execution loop

- `agent/src/agent-loop.ts` (lines 175–330) has two nested loops. **V**
  - The inner loop runs while the last assistant message had tool calls, or steering messages are queued. The outer
    loop picks up queued follow-up messages.
  - The run ends when an assistant message has no tool calls and nothing is queued. It also ends early on
    `stopReason` `error` or `aborted`, or when the `finishTurn` hook returns `end`.
- **No turn or step limit** exists in the core loop or the coding agent; a grep for `maxTurns`/`maxSteps` finds
  nothing. **V** A supervisor wall-clock limit, or an extension that ends the run after N turns, has to provide the
  bound (**I**).
- If `stopReason` is `length` (output cut off), every tool call in that message is failed instead of executed,
  because the arguments may be truncated (`failToolCallsFromTruncatedMessage`). **V**
- **Retries:** `coding-agent/src/core/settings-defaults.ts` sets `retry {enabled:true, maxRetries:3, baseDelayMs:2000,
  provider.maxRetryDelayMs:60000}`. `agent-session.ts` emits `auto_retry_start` and `auto_retry_end`. **V**
- Unknown tools and invalid arguments come back to the model as error tool results (`docs/extensions.md` §tool_call,
  **C**).
- Tool calls from one assistant message are preflighted one at a time and then **executed in parallel** by default.
  **C** (`docs/extensions.md` line 979)

### 2.2 Tools and schema cost

Defaults are `read, bash, edit, write` (`coding-agent/src/core/system-prompt.ts`, `normalizeBuildSystemPromptOptions`).
Optional tools: `grep, find, ls, powershell, codemode, tool_search`. **V**

| Tool | Parameters (TypeBox, `core/tools/*.ts`) | Description |
|---|---|---|
| read | `path`, `offset?`, `limit?` | Truncates at 2,000 lines or 50 KB and says "continue with offset" |
| bash / powershell | `command`, `timeout?` (seconds, no default) | Output keeps the last 2,000 lines or 50 KB; the full output goes to a temp file |
| edit | `path`, `edits[] {oldText, newText}` | Exact and unique replacements, several disjoint edits per call, no overlaps |
| write | `path`, `content` | Creates or overwrites, and creates parent directories |

- For OpenAI-compatible APIs, only `name`, `description` and `parameters` are sent, plus `strict` when the endpoint
  supports it (`ai/src/api/openai-completions.ts` lines 1443–1452). **V** The `outputSchema` fields are not sent
  (**I**, from that conversion code).
- The 4-tool schema block is roughly 2.5–3 KB of JSON, so **about 650–800 tokens (I)**. Kilo standard sends about 25
  tool schemas, estimated at about 10k tokens (prior survey, **I**).

### 2.3 System prompt construction

`coding-agent/src/core/system-prompt.ts`, `buildSystemPromptSections` (**V**). The default prompt has these sections:

| Section | Content |
|---|---|
| `preamble` | one sentence |
| `<tools>` | one-line snippets per tool |
| `<rules>` | "Use read … instead of cat or sed"; "Use edit for targeted changes. Batch changes to one file"; the exact-match rule; "Use write only for new files or complete rewrites"; "Be concise"; "Show file paths clearly" |
| `<docs>` | about 1.1 KB of pointers to Pi's own documentation |
| `<cwd>` | the working directory |
| optional | `<addendum>` (`--append-system-prompt`), `<project_context>` (AGENTS.md / CLAUDE.md), `<skills>` |

Points that matter for NEXUS:
- **Size:** about 2.4 KB, so roughly 600 tokens (**I**).
- **Small-model guidance:** none about running tests, verifying, when to stop, or how to report completion (**V**).
- **`--system-prompt` replaces the preamble.** When a custom prompt is given, the `tools`, `rules` and `docs`
  sections are **not generated at all**. Only the addendum, project context, skills and cwd are still appended.
  **V** NEXUS would therefore fully own the worker's instructions.
- **No date, time or model id in the system prompt (V)**, unlike Kilo's environment block, so the prefix is
  byte-stable across runs on the same task.
- **Mid-session changes are appended, not rewritten.** Changes to tools or sections later in a session are sent as
  appended system-message updates (`agent-loop.ts` `declareToolChanges`; `openai-completions.ts` lines 1167–1180).
  **V** Some local chat templates reject a system message that is not first (Qwen-family Jinja templates do, **I**).
  A headless NEXUS run with a fixed tool set would produce no such updates (**I**).

### 2.4 Context management

- History is append-only. Truncation happens at the tool output level (2,000 lines or 50 KB per read or bash
  result). **V**
- **Compaction** is summarisation by the LLM.
  - Settings: `compaction {enabled:true, reserveTokens:16384, keepRecentTokens:20000}`.
  - Trigger: `contextTokens > contextWindow − reserveTokens` (`core/compaction/compaction.ts` `shouldCompact`). **V**
  - On a 32k-context local model, that trigger fires at about 16k tokens, and each compaction costs a full LLM
    summarisation call. That is expensive on CPU (**I**). NEXUS must set these values per model.
- **Cache friendliness:** the prefix is stable and history is append-only. `core/cache-warmer.ts` and
  `ai/src/api/openai-prompt-cache.ts` deal with provider prompt caching. On llama.cpp-class servers, the KV cache for
  the common prefix should be reused turn to turn (**I**). The `usage` field on each assistant message reports
  `input`, `output`, `cacheRead` and `cacheWrite` (`docs/message-types.md`, **C**), which gives NEXUS the
  first-prompt token count directly.

### 2.5 Model compatibility

- About 30 built-in providers. Ollama, LM Studio, vLLM and SGLang are reached by a `models.json` entry with
  `"api": "openai-completions"` and a `baseUrl` (`coding-agent/docs/models.md` §"Configure a compatible endpoint",
  **C**).
- There is first-class llama.cpp router support (`docs/llama-cpp.md`, `LLAMA_BASE_URL`, **C**).
- Per-endpoint `compat` flags exist, such as `supportsDeveloperRole`, `supportsStrictMode`,
  `requiresAssistantAfterToolResult` and `requiresToolsWithToolHistory`. **V/C** `system` is used instead of
  `developer` for non-OpenAI hosts (`openai-completions.ts` line 1584). **V**
- **No fallback for models without native tool calls.** A grep for `<tool_call>` or `<function=` parsing finds
  nothing. The runtime (LM Studio, Ollama, or llama.cpp `--jinja`) must return OpenAI `tool_calls`. **V** The same is
  true of Kilo today.
- **HTTP timeout:** `httpIdleTimeoutMs` defaults to **300,000 ms** (headers and body idle timeout,
  `core/http-dispatcher.ts`; `docs/settings.md` line 129). **V** This is the same 5-minute shape that caused the D65
  Qwen3-4B failure. A NEXUS-owned `settings.json` must set it from `local_request_timeout_ms` (**I**: whether a
  streaming server sends headers before prefill finishes varies by runtime).
- `models.json` `apiKey` accepts `!command`, which runs a shell command at request time (`docs/models.md`, **C**).
  NEXUS must write this file itself and never let project config supply it.

### 2.6 Permissions and sandbox

- There is none: no approvals and no deny rules. `docs/security.md` and `SECURITY.md` state this (**C**), and no
  permission engine exists in `core/tools` (**V**).
- **Project trust** only gates `.pi/` settings, extensions, skills, MCP and SYSTEM.md (`docs/security.md`).
  `-na/--no-approve` ignores them. AGENTS.md and CLAUDE.md load regardless unless `-nc` is given. **C**
- **Extension hook `tool_call`** can return `{block:true, reason, terminate?}` or change the input. Bundled
  examples: `permission-gate.ts`, `protected-paths.ts`, `confirm-destructive.ts` (`docs/extensions.md` lines 973–1004;
  `coding-agent/examples/extensions/`). **C/V** (the files exist)
- Published advisories (GitHub API, all 2026-06-08):
  - GHSA-mqxh (medium): project extensions loaded without approval
  - GHSA-jfgx (high): predictable temp extension-install paths on shared Linux hosts
  - two lows: auth.json write race; HTML-export XSS

  **V**

### 2.7 Cancellation and process tree

- **Tool processes:**
  - On Windows, `spawn(..., {detached:false})`. On abort or timeout, `killProcessTree` runs
    `%SystemRoot%\System32\taskkill.exe /F /T /PID` (`core/tools/bash.ts` lines 118–190; `utils/shell.ts` lines
    289–330).
  - On Unix, the process group gets SIGSTOP and then SIGKILL.
  - A signal-killed command reports exit code 128+n.

  **V**
- **Print/JSON mode:** SIGTERM or SIGHUP runs `killTrackedDetachedChildren` and a disposal, then exits 143 or 129. A
  second signal forces the exit (`modes/print-mode.ts` lines 55–70). **V** A Windows Job Object termination
  bypasses these handlers. That is acceptable because Pi's shells stay in the job (they are not detached on Windows)
  (**I**).
- **In-band abort:** `--mode rpc` accepts `{"type":"abort"}` (`modes/rpc/rpc-mode.ts` line 447). The session then
  emits `agent_settled {aborted:true}` (`core/agent-session.ts` lines 217 and 1171). **V** This is the Pi equivalent
  of Kilo's ACP `session/cancel` (D48). Its latency has not been measured.

### 2.8 Headless output

- `--mode json` writes strict LF-framed JSONL: a session header (`type:"session", id, cwd`), then `agent_start`,
  `turn_*`, `message_start/update/end`, `tool_execution_start/end` (with `isError` and `durationMs`), `auto_retry_*`,
  `agent_end` and `agent_settled` (`modes/print-mode.ts`, `modes/json-event.ts`; `docs/json.md`). **V/C**
- Stdout is reserved for the protocol, and diagnostics go to stderr. The docs warn that Node `readline` must not be
  used to split the stream (U+2028 separators). **C**
- **Exit code:** in `--mode json`, `exitCode` stays **0 even when the final message is `error`/`aborted`**. Only text
  mode sets 1 for those, and only a thrown exception returns 1 (`print-mode.ts` lines 128–176). **V** The supervisor
  must take the outcome from the last `message_end`/`agent_end` `stopReason`, never from the exit code.
- Prompt input: piped stdin is read when stdin is not a TTY (`main.ts` `readPipedStdin`). **V** This fits the NEXUS
  rule of passing prompts on stdin.

### 2.9 Session resume

- `--session-dir <dir>`, `--session-id <id>` (opens the session or creates it), `--session <path|id>`, `--fork`, and
  `--no-session` (`docs/cli.md`). **C**
- Sessions are JSONL files with a tree structure (`docs/session-format.md`). **C**
- `--agent-dir <dir>` (or `PI_CODING_AGENT_DIR`) relocates settings, auth, models and default session storage away
  from `~/.pi/agent`. **C** NEXUS would own the whole agent directory. That is cleaner than Kilo, where the global
  config is always deep-merged (prior survey §A.2).

### 2.10 Windows, licence, maintenance, footprint, supply chain

- **Windows:** native.
  - The `bash` tool uses Git Bash, found through known paths, then `git var GIT_SHELL_PATH`, then PATH. The legacy
    WSL `bash.exe` is skipped (`utils/shell.ts` lines 17–190). **V**
  - The optional `powershell` tool prefers pwsh 7 and falls back to Windows PowerShell 5.1 with `-NoProfile
    -NonInteractive -ExecutionPolicy Bypass`. It forces UTF-8 output and works around the 5.1 native-stderr `$?`
    quirk (`core/tools/powershell.ts`). **V** That quirk is the same one this repository's tooling notes describe.
- **Licence:** MIT, © 2026 Earendil Inc. (`LICENSE`). **V**
- **Maintenance:** very active. The GitHub API pages report about 3.4k commits since 2026-11-05 and about 320
  contributors (anonymous contributors included). **V** That is high churn, so NEXUS would need to pin a version.
- **Footprint:** `@earendil-works/pi-coding-agent` has 6 workspace packages plus 23 direct dependencies
  (`coding-agent/package.json`). **V** The runtime closure resolved from `package-lock.json` is about **114 external
  packages** (**I**: lockfile walk). **Only `protobufjs` has an install script** (pinned by override to 7.6.6) (**V**,
  lockfile `hasInstallScript`). Pi's own packages have no pre- or post-install scripts. **V**
- **Release artefacts:** bun-compiled binaries (`pi-windows-x64.zip`), with `SHA256SUMS` generated and checked in CI
  (`.github/workflows/build-binaries.yml` lines 121 and 254). npm is published with provenance (same workflow, line
  383). **V** Installing the binary avoids npm install scripts entirely (**I**).
- **Network at startup:** a version check and a model-catalog refresh from `pi.dev`. `--offline` / `PI_OFFLINE=1`
  turns both off (`docs/environment-variables.md`). **C** `grep`/`find` download `rg`/`fd` from GitHub on demand
  (`utils/tools-manager.ts`). **V** Not selecting those tools avoids that.
- **Telemetry:** `enableAnalytics: false` by default. **V**

## 3. mini-swe-agent: source findings (`04d809c`)

Paths are relative to `src/minisweagent/`. A subagent read the source; the parts marked * were spot-checked
directly.

- **Loop** (`agents/default.py` lines 88–157): system and instance messages, then `step() = execute_actions(query())`
  until a message has `role:"exit"`.
  - Limits: `step_limit` (0 = none), `cost_limit` 3.0 and `wall_time_limit_seconds`.
  - **Finishing is environment-detected\***: the first output line must be exactly
    `COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` with return code 0 (`environments/local.py` `_check_finished`). **V**
  - Format errors go back to the model. After 3 in a row the run exits `RepeatedFormatError`. **V**
  - API retries: tenacity, 10 attempts, 4–60 s. **V**
- **Tools\***: one OpenAI function `bash(command)` of about 60 tokens (`models/utils/actions_toolcall.py` lines
  11–27). **V** A text variant parses a ```` ```mswea_bash_command ```` block and requires exactly one
  (`models/litellm_textbased_model.py`). **V** This is a real fallback for models without native tool calls.
- **Prompts:**
  - `config/mini.yaml` is about 3 KB, roughly 750 tokens (**I**). Its guidance is strong and explicit: echo the
    sentinel alone to finish, each action runs in a fresh subshell, create files with heredocs, edit with `sed -i`.
  - It is Unix-only: it injects `platform.uname` and has a macOS `sed` note, but says nothing about Windows. **V**
- **Context:** strictly linear history with no compaction, which keeps the prefix stable. Observations above 10,000
  characters are cut to the first and last 5,000 by the template. **V**
- **Models:** LiteLLM (`api_base` for local servers). With an unknown model's cost it raises unless
  `MSWEA_COST_TRACKING=ignore_errors` is set. **V**
- **Windows\***: `subprocess.Popen(shell=True)`, which is **cmd.exe** under bash-only prompts. On a timeout, Windows
  gets only `process.kill()`, so grandchildren are orphaned. POSIX gets `killpg(SIGKILL)` (`environments/local.py`
  lines 72–92). **V**
- **Headless:** `mini -y` (yolo) writes a whole-file trajectory JSON (`trajectory_format: mini-swe-agent-1.1`) after
  each step. There is no event stream and no documented exit codes. **V**
- **Permissions:** `human` / `confirm` / `yolo` modes and a regex whitelist that skips confirmation. There is no deny
  list. **V**
- **Licence and footprint:** MIT, Python ≥ 3.10.
  - Runtime dependencies include litellm (with known-compromised versions excluded), openai, pydantic, textual,
    rich, `datasets` and others. **V**
  - There are no install scripts. **V** The LiteLLM dependency tree is large (**I**).
  - The core is about 5,200 lines of code. **V**

## 4. Comparison

| | Kilo 7.8.40 standard (qualified) | Kilo lean agent (D68, opt-in) | **Pi 1.8.0** | mini-swe-agent 2.4.6 |
|---|---|---|---|---|
| First prompt | **21,054** (measured, D69) | **6,631** (measured, D69) | ~1.3–1.6k default; ~1.2k + NEXUS prompt (I) | ~0.8k (I) |
| Tools | ~25 + skills catalogue | bash, read, glob, grep, edit, write | read, bash/powershell, edit (multi-edit), write | bash only |
| Small-model guidance | rich (soul + default.txt) | NEXUS short prompt | **none by default**; fully NEXUS-owned with `--system-prompt` | strong, explicit sentinel finish |
| Stop condition | no tool calls / step finish | same | no tool calls; no turn cap (V) | sentinel output; step/cost/time caps (V) |
| Prefix stability | env block includes the date (prior survey) | same | **no date/clock (V)** | stable (V) |
| Compaction | Kilo/opencode | same | LLM summary; reserve 16k / keep 20k (V) | none (V) |
| No native tool calls | no fallback | no | **no fallback (V)** | text-block fallback (V) |
| Permissions | rule engine (`permission`) + plugin guard | rule engine | **none**; `tool_call` extension hook (C) | confirm/yolo; no denies |
| Cancellation | ACP `session/cancel` 0.3–0.4 s (D48) + Job Object | same | RPC `abort` → `agent_settled{aborted}` (V); `taskkill /T` for tools (V) | Windows: kills shell only (V) |
| Headless events | `--format json`; ACP | same | strict JSONL; **exit 0 even on error in json mode (V)** | trajectory file only |
| Resume | ACP `session/load` (D48) | same | `--session-id/--session-dir` (C) | none |
| Windows | native, qualified | native | native; Git Bash or PowerShell (V) | effectively no (V) |
| Licence / footprint | MIT / Bun binary | same | MIT / 114-pkg closure, 1 install script; signed SHA256SUMS binaries (V/I) | MIT / LiteLLM tree |
| HTTP timeout trap | `options.timeout` (D65 fix) | same | `httpIdleTimeoutMs` 300 s default (V) | LiteLLM default (not checked) |

## 5. NEXUS adapter sketch (Pi; not to be built yet)

**Manifest `config/adapters/pi.json`** (`nexus.exec-capabilities/1`):
- `harness {id:"pi", tested_version:"1.8.0", source:"earendil-works/pi@867444aa", artifact:"pi-windows-x64.zip",
  sha256:<from SHA256SUMS, checked at install>}` and `roles:["worker"]`.
- `controls.reasoning_effort`:
  - kind `cli_flag` `--thinking`, with values per model only once verified against the endpoint's
    `thinkingLevelMap`;
  - local models start at `default: null` (flag omitted), following the D46 rule "unsupported values are refused,
    never translated".
- `cancel {mechanism:"rpc_abort", confirm_event:"agent_settled.aborted", fallback:"job_object"}` and
  `resume {mechanism:"session_id"}`.

**Owned files** (written by `localroute`, never taken from the project), all under `<state>/pi/agent/`:
- `models.json`: one discovered local provider, `api:"openai-completions"`, a literal dummy key and no `!command`.
- `settings.json`:
  - `httpIdleTimeoutMs` and `retry.provider.timeoutMs` set to `local_request_timeout_ms`;
  - compaction `reserveTokens`/`keepRecentTokens` sized to the model's loaded context;
  - `enableAnalytics:false`;
  - `shellPath` set to Git Bash, or `defaultTools` using `powershell`.
- `nexus-worker-prompt.md`: about 400–700 tokens. Contents: the worker role, edit-then-test discipline, an explicit
  "run the tests, then finish with the done-file protocol", Windows notes, and the output contract. This file is
  where the D69 lesson applies, and it is the variable to qualify.
- An `AGENTS.md` the agent directory may need: whether Pi loads a global `AGENTS.md` from the agent directory has not
  been verified (**I**).

**Launch** (inside the existing Job Object, in the task worktree, prompt on stdin, PATH and environment from
`launchenv`/`authroute` with cloud credentials stripped):

```
pi --mode rpc --agent-dir <state>/pi/agent --session-dir <state>/pi/sessions --session-id <task>-a<attempt>
   --offline -na -ne -e <state>/pi/agent/nexus-guard.ts -ns -np --no-mcp --no-themes
   --tools read,edit,write,bash --system-prompt <state>/pi/agent/nexus-worker-prompt.md
   --provider <local> --model <id>
```

- RPC mode is preferred over one-shot `--mode json`, because it gives in-band `abort` and `steer` for corrections.
  This is the Pi analogue of the D48 ACP path.
- `PI_OFFLINE=1` is set as well.
- `-nc` is a product decision, as with `KILO_DISABLE_PROJECT_CONFIG` in the prior survey §A.5.

**Normalizer** (`normalize_pi.py`, which needs `contracts.SOURCES += "pi"`). Mapping into the D44 contract:

| Pi event | Contract event |
|---|---|
| session header `id` | `session.started` |
| `message_end` (assistant) | `message.final` plus `usage.observed` (`cost_basis:"unknown"` locally; `input`/`cacheRead` tokens give the first-prompt measurement) |
| thinking content | `reasoning.observed` |
| `tool_execution_start` | `tool.started` |
| `tool_execution_end` | `tool.completed` (`status` from `isError`) |
| `turn_end` | `step.completed` (`reason` = `stopReason`) |
| `auto_retry_start` | `error.provider` (`category:"retry"`) |
| final `stopReason` `error` | `error.provider` |
| `agent_settled` | `session.ended` (`reason` = completed or aborted) |
| anything else | `provider.unknown` |

- The supervisor still writes `run.ended` with its measured exit code (D44). The outcome comes from `stopReason`,
  because Pi's JSON-mode exit code is 0 on errors (§2.8).
- The reader must split on LF bytes, not with `readline`.

**Cancel:**
1. Send `{"type":"abort"}`. A success response maps to `cancel.state=acknowledged`.
2. `agent_settled{aborted:true}` followed by process exit maps to `terminated_confirmed`. Pi itself `taskkill /T`s
   the tool tree.
3. If either step does not arrive within a bound, the Job Object is terminated: `locally_terminated`.

D48 rule 4 applies: the local end and the remote stop stay separate.

**Safety denies.** Pi has no permission layer, so the denies live in three places:
1. **`nexus-guard.ts`**, a NEXUS-owned extension loaded explicitly with `-e` (it still loads under `-ne`, **C**).
   Its `tool_call` handler:
   - returns `{block:true, reason, terminate:false}` for bash/powershell commands that match the owner's global
     denies (winget, choco, msiexec, `-Verb RunAs`, `npm -g`, `*.msi`);
   - blocks `write`/`edit` paths that resolve outside the worktree;
   - carries the content-free-guard policy.

   On `session_start` it writes a load marker, which plays the same role as `guard_loaded_advanced`. Dispatch fails
   closed if the marker does not advance. D26 tests: `python -m pytest` and `git commit` pass; `winget install` is
   blocked; a path outside the worktree is blocked. Pattern denies are a guard rail, not a boundary. The same is true
   for Kilo's rules.
2. **OS confinement:** the Job Object (process tree and memory), the worktree, and an environment without
   credentials.
3. **Supervisor post-checks:** diff scope and the existing review gate (D41).

## 6. Expected value and recommendation

**(a) This 32 GB CPU-only host** (prefill about 27–44 tok/s per D65):
- Pi's first prompt of about 2–3k tokens with the NEXUS prompt and task, versus 21k, cuts the first-token wait from
  about 8 minutes to about 1 minute (**I**). Later turns reuse the KV cache in both harnesses, so the per-turn gain is
  small (**I**).
- **D69 already showed that a 69% prompt cut alone does not make a 4B model succeed.** Pi's value here is entirely
  conditional on a purpose-written short prompt plus a smaller, coherent tool set (multi-edit `edit`, no
  glob/grep/todo distractions) doing better than an amputated Kilo prompt.
- Expected value: **low to uncertain**. It is cheap to test, and not release-relevant (LQC).

**(b) GPU host** (prefill in the thousands of tok/s):
- Latency gain is negligible: a 21k prefill takes seconds.
- The real gains are **context headroom and density (I)**. With a 32k context, Kilo standard uses about two-thirds of
  the window before any work. With llama.cpp, context is shared across parallel slots, so a 1–3k prefix allows
  several more concurrent workers per GPU, and compaction fires far later.
- For strong local models (≥ 30B class), Pi's minimal prompt is less risky, because the models need less hand-holding
  (**I**).
- Expected value: **moderate** for hybrid and local-first presets (TEAM_CONFIGURATIONS), once such a host exists.

**Recommendation: build the adapter later, not now.** It is not release-blocking, it sits at LQC continuation item 8
(harness development), and it does not replace Kilo or Claude Code.

The step before any adapter is one **bounded pre-adapter probe**, with no NEXUS integration:
1. Install the pinned Pi 1.8.0 Windows binary after checking it against `SHA256SUMS`, into `%USERPROFILE%\.dcc\tools`
   (not `%LOCALAPPDATA%`, D18). This needs the owner's approval to install third-party software (POL2 §3).
2. Run it in a scratch worktree, using the owned agent directory and guard extension from §5, against the same
   Qwen3.5-4B Q4_K_M LM Studio model and the same D69 qualification task (coding, correction, cancellation).
3. Record in EVIDENCE: first-step input tokens, time to first token, pass/fail per step, and abort latency.

**Evidence that would change the recommendation:**
- **Build now** if the probe passes coding **and** correction where the lean Kilo agent failed, or if a GPU host
  enters service with a context-limited model where Kilo's 21k prefix forces early compaction or limits concurrency.
- **Not at all** if Pi plus the NEXUS prompt fails the same way the lean Kilo agent did, *and* no GPU host is planned.
  That would point to model capability, not harness overhead, as the limit, and Kilo's guidance-rich prompt is
  already qualified.
- **Re-check** if Pi gains a permission layer, or Kilo gains a supported way to shrink its fixed overhead.
- mini-swe-agent: **no adapter**, unless its Windows execution changes (bash shell selection and process-tree kill).
  Borrow its sentinel-finish and bounded format-error patterns for the NEXUS worker prompt and guard.

## Sources (read 2026-12-05)

- Pi `earendil-works/pi` @ `867444aa` (v1.8.0):
  - `packages/agent/src/agent-loop.ts`
  - `packages/coding-agent/src/core/{system-prompt.ts, settings-defaults.ts, agent-session.ts, http-dispatcher.ts,
    cache-warmer.ts, compaction/compaction.ts}`
  - `packages/coding-agent/src/core/tools/{read,bash,edit,write,powershell,truncate}.ts`
  - `packages/coding-agent/src/utils/{shell.ts, tools-manager.ts}`
  - `packages/coding-agent/src/modes/{print-mode.ts, json-event.ts, rpc/rpc-mode.ts}`
  - `packages/coding-agent/src/main.ts`
  - `packages/ai/src/api/openai-completions.ts`
  - `packages/coding-agent/{package.json, docs/cli.md, json.md, models.md, models-configuration.md, llama-cpp.md,
    security.md, windows.md, extensions.md, settings.md, environment-variables.md}`
  - `SECURITY.md`, `LICENSE`, `package-lock.json`, `.github/workflows/build-binaries.yml`
  - GitHub REST API (repo, latest release, security advisories, commits and contributors pagination); https://pi.dev;
    https://pi.dev/changelog
- mini-swe-agent `SWE-agent/mini-swe-agent` @ `04d809ce`:
  - `src/minisweagent/{agents/default.py, agents/interactive.py, environments/local.py,
    models/litellm_model.py, models/litellm_textbased_model.py, models/utils/actions_toolcall.py,
    models/utils/actions_text.py, config/mini.yaml, config/default.yaml, run/mini.py}`
  - `pyproject.toml`
  - GitHub REST API
- NEXUS: LQC mandate; POL2 mandate; `docs/research/harnesses/lighter-local-harnesses.md`; DECISIONS D44, D46, D48,
  D65, D68, D69; `docs/architecture/TEAM_CONFIGURATIONS.md`; `config/adapters/kilo.json`;
  `src/command_center/{contracts.py, normalize_kilo.py}`.
