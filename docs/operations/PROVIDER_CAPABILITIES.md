# Provider capability record

Evidence from bounded probes on **2026-12-04** on the owner's workstation, against disposable synthetic
repositories (no real data). "Verified" = observed in this session with the real provider; "documented" = official
documentation only; "not verified" = neither. Re-probe after any CLI upgrade (plan §5, fault matrix "unexpected
provider CLI upgrade"). Raw probe output was kept outside the repository; only structure is recorded here.

## Installed runtimes (`python src/command_center/dcc.py probe`)

| Runtime | Path | Version |
|---|---|---|
| Claude Code CLI | `%USERPROFILE%\.local\bin\claude.exe` | 2.1.336 |
| Claude Code (IDE extension, owner's interactive sessions) | Trae extension `anthropic.claude-code-2.1.283` | 2.1.283 |
| Kilo CLI | **NEXUS's pinned copy** `%USERPROFILE%\.nexus-tools\kilo\7.9.0\kilo.exe` (D207; manifest `nexus-kilo.json`, SHA-256 `ef937118…478a`, Authenticode Valid, signer Anaconda, Inc.). Was the Trae extension `kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe` until Trae's auto-update removed it (16 Dec 23:02 UTC) | 7.9.0 (event stream verified on 7.8.40 only; 7.9.0 probe pending) |
| Python | Microsoft Store Python | 3.12.10 |
| Git | user-space Git for Windows | 2.52.0 |

Workstation notes: neither `claude` nor `kilo` is on PATH in agent shells (DCC resolves them by `dcc probe` /
configuration); in this agent session `PATH` itself was the literal string `${PATH}` (an environment
configuration defect outside this repository — the supervisor must be started with a sane PATH). The Store
Python virtualizes writes under `%LOCALAPPDATA%` (D18).

## Claude Code (principal)

| Capability | Status | Evidence |
|---|---|---|
| Account route | **Verified**: `claude auth status` → `authMethod: claude.ai`, `apiProvider: firstParty`, `subscriptionType: team`; no `ANTHROPIC_API_KEY` in the environment; headless init reports `apiKeySource: none` | probe c1 |
| Headless run `-p --output-format stream-json --verbose` | **Verified**: exit 0, events `system/init`, `assistant`, `user`, `rate_limit_event`, `result/success`; wrote and committed a file in a toy repo | probe c1 (8.6 s) |
| Model identity | **Verified**: `--model opus` → `claude-opus-5-5` (init `model` and `result.modelUsage`). **Without `--model` the headless default was `claude-sonnet-5-5`** — DCC must always pass the model | probes c1, adv |
| Session identity | **Verified**: `session_id` in init and result events | probe c1 |
| Exact session continuation `--resume <id>` | **Verified**: same session id; the model recalled earlier content without re-reading | probe c2/c3 |
| Interruption and recovery | **Verified (bounded form)**: a turn ended by `--max-turns 2` returned `result/error_max_turns`, exit 1; a resumed turn on the same session reconciled from git and made no duplicate commits. Process-level interruption (killing a principal) is not tested: D1 forbids terminating processes | probes c2, c3 |
| Prompt on stdin | **Verified** (probes pass the prompt on stdin). Arguments starting with `/` are rewritten into paths by Git Bash (observed) — another reason for stdin (D13) | probe adv |
| Cost/usage fields | `result.total_cost_usd`, `usage`, `modelUsage.<model>.costUSD` are present. Under the Team subscription these are the CLI's **computed estimates, not observed charges** (probe c1 reported 0.166 for a 2-turn run). Display as "estimated (subscription)" | probe c1 |
| MCP loading in headless runs | **Verified**: without `--strict-mcp-config` the run connected 22 account MCP servers (310 tools). DCC passes `--strict-mcp-config` (D13) | probe c1 |
| Permission modes | `acceptEdits` + `--allowedTools` verified for git/file work; others documented only (`auto`, `dontAsk`, `plan`, `manual`, `bypassPermissions` — the last is never used) | probes; CLI help |
| PreToolUse hooks in `-p` mode | **Not verified** (the privacy hook template is not installed by this repository; docs do not state it explicitly) | — |
| Supported cancellation | **Verified**: `--input-format stream-json` + `control_request` `interrupt` → `control_response` success, `result` `error_during_execution`/`aborted_tools`, CLI exits after stdin closes, tool child stopped. Implemented (D27). Claude Code blocks standalone foreground `sleep` | cancel probe |
| Unrecognised stream type | `tool_progress` (long-tool heartbeat; keys `tool_name`, `tool_use_id`, `elapsed_time_seconds`, `written_at`, …) → `tool.progress`. Lines carry `written_at` (provider write time) | R3/R4 ingestion |
| Advisor | **Verified availability, not exercised**: `--advisor` flag exists (hidden from `--help`); with `--model opus --advisor fable` the launch-time pairing check passed and `/advisor` reported `Fable 5.2`; account default `Advisor: off`. Opus 5.5 + Fable is an accepted pairing per docs. A Fable advisor **bills usage credits** on plans where Fable usage does → owner gate (D14). Advisor events in stream-json: not observed | probe adv; docs R2 |
| Legal route | Docs (R3): OAuth sign-in is for subscription purchasers' "ordinary use of Claude Code"; DCC launches the unmodified CLI with the user's own login, never extracts tokens, and does not use the Agent SDK with subscription credentials | docs |

## Kilo CLI (workers)

| Capability | Status | Evidence |
|---|---|---|
| Credential routes | **Verified (names only)**: `kilo auth list` shows Kilo Gateway (OAuth), OpenRouter (API), Google (API), DeepSeek (API) and env `DEEPSEEK_API_KEY`. The configured default model is `deepseek/deepseek-flash` = the **direct DeepSeek API route** (existing arrangement). The Gateway/OpenRouter routes bill differently and are not used without owner authorization | `kilo auth list`, `kilo.jsonc` model keys only |
| Model catalog | **Verified**: `kilo models` lists 789 entries; DeepSeek ids include `deepseek/deepseek-flash`, `deepseek/deepseek-v4-pro` (direct) and `kilo/deepseek/deepseek-v4.1-flash-1017` (Gateway). The owner's "DeepSeek V4.1 Flash 1017" exists only on the Gateway route | `kilo models` |
| Headless run `run --format json --dir <wt> -m <model>` | **Verified**: exit 0 in 21.7 s; wrote and committed a file | probe k1 |
| Event stream | **Verified shape (7.8.40)**: one JSON object per line, `type` ∈ {`step_start`, `tool_use`, `text`, `step_finish`}, each with top-level `sessionID`, `timestamp` and a `part` (`part.type` `step-start`/`tool`/`text`/`step-finish`; tool parts carry `tool`, `callID`, `state.status`; step-finish carries `tokens`, `cost`, `reason`). No non-JSON lines on stdout, nothing on stderr | probes k1–k3 |
| Model identity | Not in the run events. **Verified via `kilo export <session>`**: `providerID: deepseek`, `modelID: deepseek-flash` (an alias; the concrete DeepSeek version is not exposed) | export of probe k1 session |
| Session identity | **Verified**: `ses_…` ids; Kilo's `projectID` is the repository's **root commit hash**, so every worktree of one repository shares a Kilo project | export |
| Exact continuation `-s <session>` | **Verified**: same session id; recalled prior work from context | probe k2 |
| Concurrent independent workers | **Verified**: two runs in different repositories overlapped (11:15:34–11:15:58), both exit 0 with their own sessions and commits | probes k2+k3 |
| Cost fields | `part.cost` per step (provider-reported, e.g. 0.0034 for probe k1) and `part.tokens`; currency/unit as reported by Kilo, not independently verified | probes |
| Permission handling | No `--auto` is passed; the global Kilo permission configuration and the content-free guard plugin apply (the guard's load marker advanced) | `guard_loaded_advanced` field |
| Supported cancellation | **Verified unavailable for `kilo run`**: `--port N` does not listen; the run's process tree has no listening socket, so `/session/<id>/abort` cannot be reached. Remaining route `kilo serve` + `run --attach` needs an owner decision (server lifecycle vs D1) | cancel probes |
| Privacy guard | Global plugin refuses shell calls when the guard (Python) is unavailable ("CONTENT-FREE GUARD unavailable") — fail-closed observed | cancel probe |
| Recoverable provider/network failures | **Not verified with the real provider** (only the supervisor's fast-fail retry with stubs) | — |
