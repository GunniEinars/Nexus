# Lighter local harnesses: shrinking Kilo's first prompt, and alternatives

Research note for D65 (Kilo 7.8.40's first prompt is about 21,000 tokens, which costs about 8 minutes of CPU prefill
at roughly 44 tok/s before the first output token). Read date for everything below: **2026-12-05**. Bounded research
of about 40 minutes. Nothing was installed. No harness was run against any model provider. Kilo was only run with
`--help`, `debug agent`, `debug config`, `debug paths`, `agent list` and `config check`, using a scratch `KILO_CONFIG`
in the session scratchpad. All third-party content is treated as untrusted data (POL2).

Labels: **verified** means confirmed from source at a pinned revision or by running a local help/debug command.
**claimed** means stated in official docs or a README but not checked. **inferred** means reasoned from source or
docs but not observed.

## Summary

1. **Try the Kilo configuration lever first.** Kilo 7.8.40 lets the NEXUS-owned config define its own primary
   agent with a short prompt that **replaces** the per-model base prompt, and a permission map that **removes denied
   tools from the request**. This was verified in source and with `kilo debug agent`. The Kilo-specific extras (cron,
   wakeups, background processes, goal and board tools, the skill catalogue, MCP, plugin tools) all go away with one
   `"*": "deny"` rule followed by explicit allows. Expected first prompt: about 3–5k tokens instead of 21k (an
   **estimate** that still needs measuring).
2. **At most one alternative: Pi** (`earendil-works/pi`, MIT). It has 4 default tools, a short default prompt,
   `--system-prompt`, `--tools`, `--no-context-files`, `--mode json` JSONL events, native Windows support and custom
   OpenAI-compatible providers. It is worth an adapter **only if** the Kilo lever, once measured, still leaves the
   prompt too large for CPU inference. The rest of this note explains why the other harnesses were not chosen.

---

## A. Kilo configuration lever

### A.1 Authoritative source

| Item | Finding | Label |
|---|---|---|
| Kilo CLI repository | `github.com/Kilo-Org/kilocode`. Not a fork, MIT, active (pushed 2026-12-05). The CLI lives in `packages/opencode/` (an opencode fork, with changes marked `kilocode_change`). `Kilo-Org/kilo` is **archived** (last push 2026-02-24), so it is not authoritative. | verified (GitHub API) |
| Pinned revision | Tag `v7.8.40` = commit `c0b44ac0b63b4c8354db3b36ac0ed19a552ccc56`, which matches the installed binary (`kilo --help` prints `version=7.8.40`). Newer tag: `v7.8.43`. | verified |
| Upstream opencode | `github.com/anomalyco/opencode` (MIT, default branch `dev`; `sst/opencode` no longer resolves as a repo). Upstream docs now describe a **V2 config** (`agents`, `system`, `permissions` as an ordered list) and call `prompt`, `permission` and `tools` "legacy". Kilo 7.8.40 still accepts and resolves the V1 keys used below (verified with `kilo config check` reporting "No config warnings" and with `kilo debug agent`). Re-verify after any Kilo upgrade. | verified for Kilo 7.8.40; upstream docs claimed (https://opencode.ai/docs/agents/) |
| Kilo docs | Custom agents can live in `kilo.jsonc` under `agent` or as Markdown in `.kilo/agents/`. `prompt` accepts inline text or a file reference. Permissions: "the last matching rule wins". | claimed (https://kilo.ai/docs/customize/custom-subagents, https://kilo.ai/docs/customize/agent-permissions) |

### A.2 How the first request is assembled (source, v7.8.40)

- `packages/opencode/src/session/llm/request.ts` (`prepare`). The system message is
  `[soul.txt] + (agent.prompt ? [agent.prompt] : SystemPrompt.provider(model)) + input.system + user.system`.
  **A custom `agent.prompt` replaces the per-model base prompt.** For an unknown local model id that base prompt is
  `default.txt` (8,504 bytes, about 2.1k tokens). `soul.txt` (1,606 bytes, about 400 tokens) is always prepended,
  except for the `title` and `branch-name` agents. **verified**
- `packages/opencode/src/session/prompt.ts` (around lines 1825–1857). `input.system` is: environment block (model
  id, platform, date, config paths) + Kilo memory blocks (only when project memory is enabled) + instruction files +
  MCP server instructions + the skills catalogue. **verified**
- `packages/opencode/src/session/system.ts`. The skills catalogue is skipped entirely when the agent's permission
  disables `skill`. MCP instructions are skipped when every tool of that server is disabled. **verified**
- `request.ts` `resolveTools`. Tools are filtered with `Permission.disabled(...)`, so **denied tools are not sent to
  the model at all** (their schemas leave the prompt). This applies to built-in, plugin and MCP tools. **verified**
- `packages/opencode/src/session/instruction.ts`. Instruction files are added regardless of `instructions: []`:
  - Global: the first file that exists of `$KILO_CONFIG_DIR/AGENTS.md`, `~/.config/kilo/AGENTS.md`, and
    `~/.claude/CLAUDE.md`. The last one is used only if `KILO_DISABLE_CLAUDE_CODE(_PROMPT)` is unset and no Claude
    migration handoff has happened.
  - Project: the first of `AGENTS.md` / `CLAUDE.md` / `CONTEXT.md` found walking up from the worktree. This is
    skipped when `KILO_DISABLE_PROJECT_CONFIG=1`.
  - Plus anything listed in config `instructions`.

  **verified (source)**. On this host `~/.config/kilo/AGENTS.md` is 4,904 bytes (about 1.2k tokens) and goes into
  every NEXUS worker prompt today.
- `packages/opencode/src/config/config.ts` (around lines 459–790). The **global config
  (`~/.config/kilo/kilo.jsonc`) is always loaded, and `KILO_CONFIG` is deep-merged on top of it.** It is not a
  replacement. Verified with `kilo debug config` under a scratch `KILO_CONFIG`: the owner's global agents, permissions,
  `experimental` flags, MCP entry `rea` (disabled) and plugins all appeared. NEXUS therefore cannot *remove* global
  settings through `KILO_CONFIG`. It can only override them, for example per agent. **verified**

### A.3 Built-in tools and their approximate cost

`kilo debug agent <name>` prints the resolved tool map. For an agent with no tool restrictions in the NEXUS CLI
context, it lists: `invalid, question, bash, read, glob, grep, edit, write, task, webfetch, todowrite, websearch,
skill, plan_exit, suggest, goal_report, goal, board_read, board_post, kilo_local_recall, background_process,
schedule_wakeup, cancel_wakeup, cron_create, cron_list, cron_delete, agent_manager_models, link_pr` (**verified**).
Global config `experimental.batch_tool: true` adds `batch`. Default plugins add tools: `@kilocode/kilo-indexing`
adds `semantic_search`, and `@kilocode/plugin-atomic-chat` is the other default plugin (**verified** that both are
injected, see A.5).

Description text sizes at `v7.8.40`. Bytes ÷ 4 ≈ tokens. The JSON parameter schemas come on top, roughly another
30–60 % (an **estimate**).

| Tool | Description bytes | Tool | Description bytes |
|---|---|---|---|
| shell (`bash`) | 1,609 | todowrite | 2,351 |
| read | 1,158 | task (plus a list of subagents) | 2,305 |
| edit | 1,369 | background_process | 3,789 |
| write | 623 | cron_create / list / delete | 2,888 / 486 / 511 |
| glob | 517 | schedule_wakeup / cancel_wakeup | 2,169 / 781 |
| grep | 635 | semantic_search (indexing plugin) | 1,788 |
| webfetch / websearch | 750 / 1,033 | recall | 1,679 |
| question | 711 | agent_manager_models / link_pr | 1,076 / 497 |
| skill (plus the full skill list) | 399 + catalogue | plan_exit | 709 |

The skills catalogue is significant on this host. Kilo discovers about 25 skills under `~/.claude/skills/` (seen as
`external_directory` allow rules in `kilo debug agent`) and lists them twice: verbosely in the system prompt and
again in the `skill` tool description. Rough composition of today's ~21k tokens (**inferred**, not measured): soul
plus default prompt (~2.5k), environment (~0.2k), two AGENTS.md files (~2k), the skills catalogue (several k), about
25 tool schemas (~10k), and the NEXUS task prompt.

### A.4 Verified configuration (scratch test, 2026-12-05)

The following was merged via `KILO_CONFIG` and resolved by `kilo debug agent nexus-lean`. It produced the tool map
`bash, read, glob, grep, edit, write`, with every other tool `false`. The prompt was the file content, and
`kilo config check` reported "No config warnings". `{file:./…}` is resolved relative to the config file. `kilo agent
list` showed `nexus-lean (primary)`.

```jsonc
{
  "$schema": "https://app.kilo.ai/config.json",
  "default_agent": "nexus-worker",
  "agent": {
    "nexus-worker": {
      "description": "NEXUS lean local worker",
      "mode": "primary",
      "prompt": "{file:./nexus-worker-prompt.txt}",
      "permission": {
        "*": "deny",
        "read": "allow", "edit": "allow", "glob": "allow", "grep": "allow", "list": "allow",
        "bash": {
          "*": "allow",
          "winget *": "deny", "*winget install*": "deny", "choco *": "deny",
          "msiexec*": "deny", "*msiexec *": "deny", "*-Verb RunAs*": "deny", "*-verb runas*": "deny",
          "npm install -g*": "deny", "npm i -g*": "deny", "*.msi *": "deny"
        },
        "external_directory": "allow",
        "doom_loop": "allow"
      }
    }
  }
}
```

The prompt file should be a few hundred tokens: the worker role, "edit files with the tools, run the tests, finish
with the done-file protocol", Windows/PowerShell notes, and the exact output contract NEXUS expects.

Points that must be kept (all **verified** from the resolved rule list in `kilo debug agent`):

- **Rule order.** Per-agent rules are appended after the global rules, and the last match wins. As a result:
  - `"*": "deny"` placed after the global rules also overrides global `external_directory: allow` and
    `doom_loop: allow`. Re-state them explicitly, as above, or decide deliberately to tighten them.
  - A plain `"bash": "allow"` would override the global deny patterns for `winget`, `msiexec`, `RunAs`, `npm -g` and
    others, because it comes later. Use the object form and repeat the denies, as above. This is a safety
    regression to avoid, and the D26 rule applies: add a test that the legitimate path (`python -m pytest`) still
    passes and that `winget install` is stopped.
- **Prefer `permission` over `tools`.** The legacy `tools: {webfetch: false, ...}` key also works (Kilo converts it
  to `deny` rules; verified), but it only removes the tools you list. Any new Kilo tool would appear silently.
  `"*": "deny"` keeps future tools out by default.
- **Select the agent explicitly.** `kilo run --agent nexus-worker` exists in `kilo run --help` (**verified**). Add it
  to the worker argv in `orch.py` `runworker` in addition to `default_agent`, so that a global `default_agent` can
  never take over.

### A.5 Environment switches (set on the worker process only)

| Variable | Effect | Label |
|---|---|---|
| `KILO_DISABLE_DEFAULT_PLUGINS=1` | Removes the injected `@kilocode/kilo-indexing` and `@kilocode/plugin-atomic-chat`. Keeps the owner's `content-free-guard.js` plugin, which NEXUS checks through `guard_loaded_advanced`. | **verified** (`kilo debug config` plugin list) |
| `KILO_DISABLE_CLAUDE_CODE=1` | Stops `~/.claude/CLAUDE.md` fallback instructions, project `CLAUDE.md`, and discovery of Claude skills. | verified in source (`packages/core/src/flag/flag.ts`, `instruction.ts`); runtime effect inferred |
| `KILO_DISABLE_PROJECT_CONFIG=1` | Drops the project `AGENTS.md` and also project `kilo.json` / `.kilo/`. Use only if the NEXUS task prompt already carries the project rules: this is a product decision, because the project AGENTS.md is often what a worker must obey. | verified in source; runtime inferred |
| `KILO_CONFIG_DIR=<NEXUS dir>` containing an **empty** `AGENTS.md` | The global instruction lookup stops at the first file that exists, and empty content is filtered out. This would suppress `~/.config/kilo/AGENTS.md` (~1.2k tokens) without touching the owner's files. `KILO_CONFIG_DIR` also loads config from that directory (additively). | **inferred** from `instruction.ts`; must be verified by a measured run |
| `--pure` | Runs without external plugins. **Do not use**: it would also drop the content-free guard. | verified (`kilo --help`) |

There is no supported way to remove `soul.txt` (~400 tokens) or the environment block (~200 tokens) short of a
plugin hook (`experimental.chat.system.transform`, which exists in `request.ts`). That is not recommended: it is an
experimental API.

### A.6 Expected result and how to prove it

Estimate (**inferred**): soul 0.4k + custom prompt 0.2–0.5k + environment 0.2k + 6 tool schemas about 2–2.5k +
AGENTS.md files 0–2k + the NEXUS task prompt. That gives roughly **3–5k tokens, so about 1–2 minutes of prefill at
44 tok/s instead of about 8**. Nothing here is measured yet. The proof step belongs to NEXUS:

1. Add the agent and the env switches to `localroute.kilo_config` / `runworker` (local routes first), with tests for
   the generated config, rule ordering and the bash denies (D26).
2. Run one bounded local run through `dcc.py` and read the first step's input-token count from the
   `--format json` events. Record it in `docs/operations/EVIDENCE.md` against the D65 21k baseline.
3. Check worker quality on the same qualification task. A short prompt removes Kilo's guidance on edit discipline
   and verification, and small local models may need a few of those lines back in the prompt file.

---

## B. Lighter open-source harnesses

Criteria from the brief: authoritative, well maintained, open source, Windows-capable, works with OpenAI-compatible
endpoints, has file editing, shell and test running, and has a headless mode a supervisor can drive. Repository
metadata comes from the GitHub REST API on 2026-12-05 (**verified**). Stars and forks were not used as evidence.

| Harness (authoritative repo) | Licence, runtime | Prompt/tool model, first-prompt size | Headless / events / cancel | Windows | Maintenance | Verdict |
|---|---|---|---|---|---|---|
| **Pi**: `earendil-works/pi` (redirected from `badlogic/pi-mono`; `pi.dev` names this repo and npm `@earendil-works/pi-coding-agent`, by Earendil Inc. / Mario Zechner) | MIT. Node.js; about 23 runtime npm dependencies (`package.json` at `main`) | Default tools `read, bash, edit, write` (`src/core/system-prompt.ts`). `--system-prompt <text\|path>` replaces the default prefix, `--tools` / `--no-tools` select the declared tools, and `-nc --no-context-files`, `-ns --no-skills`, `-ne --no-extensions` are available. First prompt about 1–2k tokens with defaults (**inferred** from source; not measured) | `-p/--print`; `--mode json` gives strict JSONL with a session header, `turn_*`, `message_*`, `agent_end`, and `agent_settled{aborted}`; `--mode rpc` has an abort command (**claimed**, `docs/cli.md`, `docs/json.md`). Exit codes are not documented here. Cancellation: Job Object kill, plus RPC abort | Native, with Git Bash as the `bash` tool and an optional `powershell` tool (**claimed**, `docs/windows.md`) | Very active: release v1.8.0 on 2026-12-03, HEAD `0c09d43` | **The one candidate** (see below) |
| **mini-swe-agent**: `SWE-agent/mini-swe-agent` (Princeton/Stanford SWE-bench team) | MIT. Python + LiteLLM | Bash only, no tool schemas, actions parsed from text. Its prompts are about 1k tokens (**claimed** "minimal"; size inferred) | `mini` CLI with trajectory output; batch mode via `mini-extra` (**claimed**) | Not stated. Runs commands via `subprocess.run`, and its prompts assume a Linux shell, so it would use cmd.exe on Windows (**inferred**, weak) | Active: v2.4.6 (2026-07), pushed 2026-11-23 | Smallest prompt, but no edit tool (edits happen through shell heredocs, which are fragile on Windows) and no Windows story. Not recommended |
| **Aider**: `Aider-AI/aider` | Apache-2.0. Python with a large dependency tree | No tool calling: edit formats plus a repo map (`--map-tokens 0` turns the map off). The model has no shell; aider runs `--test-cmd` / `--auto-test` itself | `--message`, `--yes-always`; no JSON event stream (**claimed**) | Supported (**claimed**) | **Slowing**: last release v0.86.0 on 2025-08-09, last commit 2026-05-22 | A different interaction model (pair programmer rather than an agent). Maintenance risk. Not recommended |
| **Goose**: `aaif-goose/goose` (redirected from `block/goose`) | Apache-2.0. Rust binary | Extension (MCP) based; the developer extension provides shell and editor tools. Prompt size not measured (**inferred** moderate) | `goose run` headless (**claimed**) | Supported (**claimed**) | Active: v1.62.0 on 2026-12-04 | Credible, but MCP extension schemas recreate the size problem. Repository transfer needs separate POL2 verification. Not chosen |
| **Qwen Code**: `QwenLM/qwen-code` | Apache-2.0. Node.js (a Gemini CLI fork) | Gemini-CLI-style long system prompt and a large tool set (**inferred** ≥ Kilo-class) | Headless `-p`, JSON output (**claimed**) | Supported (**claimed**) | Very active: v0.29.4 on 2026-12-04 | Not lighter. Rejected for this purpose |
| **OpenHands CLI**: `OpenHands/OpenHands-CLI` | MIT. Python (OpenHands agent SDK) | Large agent prompt and many tools (**inferred**) | Headless mode (**claimed**) | Partial (**claimed**) | Release 1.16.0 on 2026-05-08, pushed 2026-10-22 | Heavier than Kilo. Rejected |
| **smolagents**: `huggingface/smolagents` | Apache-2.0. Python | A library, not a coding harness; tools and edit/test loop would have to be built | — | — | Active (v1.26.0) | Out of scope (NEXUS would be building a harness) |
| **Codex CLI**: `openai/codex` | Apache-2.0. Rust | Covered in `codex-and-antigravity.md`. Supports local OSS providers. Prompt is several k tokens (**inferred**) | `codex exec --json` | Supported | Very active | Already a separate harness track; not a "lighter local" answer |
| Crush: `charmbracelet/crush` | Licence `NOASSERTION` (FSL-style, not OSI) | — | — | — | Active | Excluded on licence (POL2 free/open-source preference) |

### Why Pi, and under what conditions

- It is the only candidate that is minimal by design **and** has the controls NEXUS needs: the system prompt can be
  replaced, the tool set can be chosen exactly, context files and skills can be switched off, there is a documented
  JSONL event stream with an explicit settled/aborted signal, native Windows support, and custom OpenAI-compatible
  and llama.cpp providers (`docs/models-configuration.md`, `docs/llama-cpp.md`, **claimed**).
- Risks:
  - Pi has **no approval or permission layer**. Its `docs/security.md` says model actions are untrusted and that
    isolation must come from the OS. NEXUS already confines workers with a Job Object and a worktree, but the Kilo
    `bash` deny rules and the `content-free-guard` plugin would have no equivalent. They would need to move into a
    Pi extension or into NEXUS.
  - The npm supply chain needs inspection.
  - The repository moved from a personal account to the `earendil-works` company organisation, which is consistent
    with `pi.dev`.
  - The project changes quickly.
- Pre-adapter POL2 checks still to do: release signatures and checksums, install scripts, open security advisories,
  test coverage, and a pinned version.
- **Decision rule:** build a Pi adapter only if the measured Kilo lean-agent prompt (A.6) is still well above about
  5k tokens, or if Kilo's remaining fixed overhead blocks CPU qualification. Otherwise recommend none, because a
  second harness doubles normalizer, cancellation and evidence work for a gain of about 2–3k tokens.

## Sources (read 2026-12-05)

- Kilo source, tag `v7.8.40` (`c0b44ac0`): `packages/opencode/src/session/llm/request.ts`, `session/prompt.ts`,
  `session/system.ts`, `session/instruction.ts`, `config/config.ts`, `kilocode/system-prompt.ts`,
  `kilocode/tool/registry.ts`, `kilocode/config/default-plugins.ts`, `packages/core/src/flag/flag.ts`, the tree sizes
  of `tool/*.txt` and `session/prompt/*.txt`. https://github.com/Kilo-Org/kilocode/tree/v7.8.40
- Local Kilo 7.8.40 binary: `--help`, `run --help`, `agent --help`, `debug --help`, `config check`, `debug agent`,
  `debug config`, `debug paths`, `agent list` (scratch config only, no model calls).
- https://kilo.ai/docs/customize/agent-permissions, https://kilo.ai/docs/customize/custom-subagents,
  https://opencode.ai/docs/agents/
- Pi: https://github.com/earendil-works/pi (`main` `0c09d43`): `packages/coding-agent/src/core/system-prompt.ts`,
  `docs/cli.md`, `docs/json.md`, `docs/windows.md`, `docs/security.md`, `package.json`; https://pi.dev
- https://github.com/SWE-agent/mini-swe-agent, https://github.com/Aider-AI/aider, https://github.com/aaif-goose/goose,
  https://github.com/QwenLM/qwen-code, https://github.com/OpenHands/OpenHands-CLI,
  https://github.com/huggingface/smolagents, https://github.com/openai/codex, https://github.com/charmbracelet/crush
  (GitHub REST API metadata: fork flag, licence, pushed_at, latest release).
