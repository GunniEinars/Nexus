# Execution-configuration capability matrix (reasoning effort, thinking, inference parameters)

Research for owner mandate Part A (`docs/product/NEXUS_Mandate_Execution_Profiles_and_Mobile.md`, A2/A3/A5/A12).
Research date **2026-12-04**. Repository HEAD at time of research: `5551e5e`. No model calls, no logins, no installs,
no configuration changes were made. Labels: **[verified-source]** (code/spec/installed binary, revision cited),
**[verified-local]** (observed on this workstation: CLI help/version or retained architect logs),
**[verified-docs]** (official docs), **[claim]** (third-party/marketing), **[inferred]** (reasoning).

## 0. Sources and exact revisions

| Subject | Source | Revision / version inspected |
|---|---|---|
| Claude Code CLI (installed) | `C:\Users\goe\.local\bin\claude.exe --version/--help` | **2.1.336** (npm latest `@anthropic-ai/claude-code` = 2.1.337) |
| Claude Code effort docs | https://code.claude.com/docs/en/model-config | fetched 2026-12-04 |
| Claude API effort | https://platform.claude.com/docs/en/build-with-claude/effort ; `/effort-per-message` (beta `mid-conversation-output-config-2026-07-01`) | fetched 2026-12-04; API version header `2026-10-21` |
| Claude Agent SDK | https://code.claude.com/docs/en/agent-sdk/typescript | fetched 2026-12-04 |
| Kilo CLI (installed) | `...kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe --help`, `run --help`, `models --help` | **7.8.40** (npm `@kilocode/cli` latest = 7.8.40) |
| Kilo source | https://github.com/Kilo-Org/kilocode (MIT) | `main` @ `4f54b94bdae2bdd8cf079122ccfe04d989a6182b` (2026-12-04, package version **7.8.43**, i.e. 3 patch versions ahead of the installed binary) |
| models.dev catalog (Kilo/OpenCode model metadata source) | https://models.dev/api.json | downloaded 2026-12-04 |
| DeepSeek API | https://api-docs.deepseek.com/guides/thinking_mode ; `/quick_start/pricing` ; `/api/create-chat-completion` | fetched 2026-12-04 (pages carry no version/date) |
| OpenAI reasoning | https://developers.openai.com/api/docs/guides/reasoning | fetched 2026-12-04 |
| Codex CLI | https://learn.chatgpt.com/docs/config-file/config-reference ; https://learn.chatgpt.com/docs/app-server.md | fetched 2026-12-04; npm `@openai/codex` latest = 0.174.0 (not installed) |
| OpenCode | https://opencode.ai/docs/models/ , `/docs/agents/` | fetched 2026-12-04; npm `opencode-ai` latest = 1.19.6 (not installed) |
| Agent Client Protocol | https://github.com/agentclientprotocol/agent-client-protocol ; https://agentclientprotocol.com/protocol/session-config-options | `main` @ `69b215b69a45d4fad91a767aefe0cd3cbda7b8bb` (2026-12-04), schema crate **1.22.0** (CHANGELOG 2026-11-23); `schema/v1` and `schema/v2`; npm `@agentclientprotocol/sdk` 2.12.1 |
| Google Antigravity | https://antigravity.google/docs/models?app=cli ; `/docs/cli/headless` ; `/docs/cli/commands/effort` | fetched 2026-12-04 (no page dates) |
| LM Studio | https://lmstudio.ai/docs/developer/rest/chat ; `/docs/developer/openai-compat/chat-completions` | fetched 2026-12-04 |
| Ollama | https://docs.ollama.com/capabilities/thinking ; https://docs.ollama.com/api/chat | fetched 2026-12-04 |
| Bionic | https://lmstudio.ai/docs/bionic , `/docs/bionic/models`, `/changelog/bionic-v1.1.0` | fetched 2026-12-04 |
| NEXUS invocation | `src/command_center/orch.py` (L635–646, L858–870, L1205–1220), `adcc_settings.py` L70–71 | repo `5551e5e` (the running supervisor uses a runtime snapshot — not inspected; D16) |
| NEXUS project config | `C:\Users\goe\.dcc\projects\dcc-auto\command_center.json` `runtime` block | read 2026-12-04 |
| Principal observations | `C:\Users\goe\.dcc\projects\dcc-auto\state\arch-logs\architect-*.jsonl` (10 files, 2026-12-04 13:38–18:17), **only** `system/init` and `result` event keys/values | read 2026-12-04 |

## 1. Concepts kept distinct (A2)

| Concept | Meaning used here | Example |
|---|---|---|
| Reasoning effort | Provider behavioural signal for how much work (incl. thinking) the model spends; **not a token budget** | Claude `output_config.effort`; OpenAI `reasoning.effort`; DeepSeek `reasoning_effort` |
| Thinking mode | Whether/how the model emits thinking: adaptive / enabled (fixed budget) / disabled / between_tools / toggle | Claude `thinking.type`; DeepSeek `thinking.type`; Ollama `think`; LM Studio `reasoning` |
| Thinking budget | Hard/soft token cap for thinking | Claude `budget_tokens` (only legacy/extended-thinking models), Kilo/Bedrock `budgetTokens` |
| Reasoning variant | **Harness-level named bundle** of provider options (not a provider concept) | Kilo/OpenCode `--variant high` → `{reasoningEffort:"high"}` |
| Reasoning mode | OpenAI `reasoning.mode` standard/pro (more model work) | GPT-5.6/GPT-6 |
| Inference parameters | temperature, top_p, top_k, min_p, seed, penalties | Ollama `options`, LM Studio request fields |
| Context window / max output | Model limits; local runtimes make context a **load-time** parameter | Opus 5.5 1,000,000 / 128,000 |
| Scope | session (launch/thread) vs request/turn | Claude Code `--effort` = session; `ultrathink` = turn |

## 2. Matrix

### 2.1 Claude Code (harness) + Claude models — NEXUS principal

| Item | Finding | Label |
|---|---|---|
| Effort values | `low, medium, high, xhigh, max` (`--effort <level>` help text: "Effort level for the current session (low, medium, high, xhigh, max)"). Plus Claude-Code-only `ultracode` (workflow switch, not a model effort; sets xhigh) | verified-local (help 2.1.336); verified-docs |
| Per-model availability | Opus 5.5 / Sonnet 5.5 / Haiku 5.5 / Opus 5 / Sonnet 5 / Opus 4.8 / 4.7: all five; Opus 4.6 / Sonnet 4.6: no `xhigh`. "Not every model that supports `max` supports `xhigh`" | verified-docs |
| Model default effort | API: **Opus 5.5 and Haiku 5.5 → `medium`**; other effort models → `high`. Claude Code doc: Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 → `medium`; Opus 4.7 → `xhigh`; others `high`. **Conflict:** API doc says Sonnet 5.5 API default is `high`, Claude Code doc says `medium` in Claude Code — harness default ≠ API default; record both. An organisation default can override the model default | verified-docs |
| Thinking mode | Opus 5.5: adaptive thinking **always on**; `thinking:{type:"disabled"}` → HTTP 400 at every effort. Sonnet 5.5: `thinking:{type:"between_tools"}` allowed at low/medium/high, 400 at xhigh/max. Haiku 5.5: `disabled` allowed ≤ high. Claude Code: cannot turn thinking off on Opus/Sonnet/Haiku 5.5 or Fable; `MAX_THINKING_TOKENS=0`, `alwaysThinkingEnabled`, Alt+T toggle apply only to models where it can be turned off; `CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING=1` reverts Opus/Sonnet 4.6 to fixed budget | verified-docs |
| Thinking budget | `budget_tokens` only for extended-thinking-only models (Opus 4.5, deprecated); effort is the control elsewhere. Agent SDK `thinking: {type:'adaptive'|'enabled'|'disabled', budgetTokens}`; `maxThinkingTokens` deprecated | verified-docs |
| How set (Claude Code) | Precedence (first wins): **1 `CLAUDE_CODE_EFFORT_LEVEL` env** (`auto`/`unset` = send none; `ultracode` not allowed) → 2 in-session (`/effort <level>`, `/model` slider, SDK `applyFlagSettings({effortLevel})`) → 3 `--effort` → 4 settings `modelSettings.<model>.effortLevel` or top-level `effortLevel` (**top-level ignored in user settings for Opus 5.5/Sonnet 5.5/Haiku 5.5/Fable 5.2+**) → 5 model default. Skill/subagent frontmatter `effort:`. Enterprise caps (`maxEffortLevel`, org limits): "`--effort` above cap runs at the cap" (silent downgrade except a warning in plain-text `--print`) | verified-docs |
| How set (API) | `output_config.effort` per request; per-message `{"role":"system","content":[],"output_config":{"effort":"low"}}` with beta header `mid-conversation-output-config-2026-07-01` (Opus 5.5 supported; preserves prompt cache); top-level change between requests may invalidate cache | verified-docs |
| Scope / mid-session | `--effort`, env, settings: session. `/effort` in `-p`: session-only. `ultrathink` keyword: one turn, raises to `xhigh`. SDK `applyFlagSettings({effortLevel})`: "applied from Claude Code's next call to the model" (**no restart, next model call**). Installed binary contains control subtypes `apply_flag_settings` (56 hits), `set_model`, `set_max_thinking_tokens`; **no `set_effort`/`set_thinking`** | verified-docs; verified-local (binary string scan) |
| Confirmation | `system/init` carries **`per_turn_effort_active: true`**, `ultrathink_available: false`, `model`, `claude_code_version`, `apiKeySource` — **but no effort level field**. `result` carries `usage.output_tokens_details.thinking_tokens`, `modelUsage.<model>.thinkingTokens`, `contextWindow`, `maxOutputTokens`, `costUSD` (estimate under subscription), but **no effort**. Claude Code exports the session's level to tool subprocesses as env **`CLAUDE_EFFORT`** (observed `CLAUDE_EFFORT=medium` in this research agent's own environment; binary has `${CLAUDE_EFFORT}` skill substitution) — a harness-reported, not provider-reported, value. `/effort status` shows `auto (currently <level>)` interactively. API responses do not echo effort | verified-local; verified-docs |
| Binary-embedded schema (2.1.336, `@internal`, may change without notice) | String scan of `claude.exe` shows: (a) an init field described as "reports as applied.effort … null when no effort parameter will be sent (a model without effort, `CLAUDE_CODE_EFFORT_LEVEL=unset`, or an internal numeric budget). Present on Remote Control bridge init frames …; absent on hosts that do not publish it" — i.e. **not emitted in our `-p` init frames** (consistent with the logs); (b) a `system/per_turn_effort_changed` event (`per_turn_effort_active` always false) emitted when the server refuses per-turn effort, after which effort changes rewrite the cached prefix; (c) a control refusal code `update_settings: invalid_effort_level` ("names no level that this build knows … nothing was written") — evidence that a settings-update control validates effort; (d) an embedded model catalog entry with `effort_levels:["low","medium","high","xhigh","max"]`, `default_effort:"medium"`, `max_input_tokens:1e6`, `max_output_tokens:128000`, capabilities incl. `per_turn_effort`, `org_locked_thinking`. Internal fields must not be relied on without a qualification probe | verified-local (binary strings) |
| Context / max output | Opus 5.5: **1,000,000 / 128,000** (observed in `result.modelUsage.claude-opus-5-5.contextWindow/maxOutputTokens`; models.dev agrees); Sonnet 5.5 & Haiku 5.5: 1,000,000 / 128,000 (models.dev; Sonnet 5.5 docs: 128k max). Native 1M on Opus ≥4.7, Sonnet ≥5, Haiku 5.5; `[1m]` suffix only for 4.6 models. `--autocompact <auto|tokens>` | verified-local; verified-docs |
| Other params | Claude Code exposes **no** temperature/top_p/seed. `--max-budget-usd` (only `--print`, API-billed), `--fallback-model` (effort is carried to the fallback model), `--betas` (API-key users only) | verified-local (help) |
| Auth / billing | Owner route: `authMethod: claude.ai`, Team subscription, `apiKeySource: none` (PROVIDER_CAPABILITIES). Higher effort consumes more subscription usage; does not change route. `--advisor` (hidden) bills Fable credits → D14 gate. `ultracode` starts multi-agent workflows — usage multiplier [inferred] | verified-local; inferred |

### 2.2 Kilo CLI (harness) + DeepSeek (provider) — NEXUS workers

| Item | Finding | Label |
|---|---|---|
| Mechanism | **Variants**: `kilo run --variant <name>` ("model variant (provider-specific reasoning effort, e.g., high, max, minimal)"); `--thinking` only *shows* thinking blocks. TUI: `/variant`, `Shift+Tab` cycles. Agent config key `variant` (used only if it names an existing variant of the agent's model). ACP: `kilo acp` publishes a config option `id:"effort"`, `category:"thought_level"`, options = variant names | verified-local (help 7.8.40); verified-docs; verified-source (`acp/config-option.ts` @4f54b94) |
| Variant resolution | `variants(model)` in `packages/opencode/src/provider/transform.ts` (@4f54b94): DeepSeek provider uses npm `@ai-sdk/openai-compatible` (models.dev) → variants **`low`, `medium`, `high`** each `{reasoningEffort:<v>}`; `max` is added **only when the API model id contains `deepseek-v4`** (so `deepseek-v4-pro`, `deepseek-v4-flash` get `max`; the alias **`deepseek-flash` does not**). Gateway/openai-compatible models with explicit `model.variants` use those instead | verified-source (7.8.43); **inferred** for installed 7.8.40 (binary compressed; strings not greppable) |
| Precedence | `input.variant` (CLI/ACP/prompt) → variant stored on the session's current model (resume) → agent `variant` (if valid for that model) → none. Variant persisted on the user message (`model.variant`) and session (`"default"` when none) → visible via `kilo export` | verified-source (`session/prompt.ts` L888–936) |
| Unknown variant | `request.ts` L98–101: `input.model.variants[variant]` → `undefined` merged as no-op; no validation found in `cli/cmd/run.ts`. **An invalid `--variant` appears to be silently ignored** (request sent at provider default) — violates A3 "never silently translate"; NEXUS must validate against the catalog before launch | verified-source; inferred (needs real check) |
| DeepSeek provider values | `reasoning_effort`: `low`, `high`, `max`. **Provider mapping: `minimal→low`, `medium→high`, `xhigh→max`, `ultra→max`.** Default: **thinking enabled, effort `high`**. Thinking toggle `{"thinking":{"type":"enabled"|"disabled"}}` | verified-docs |
| Consequence | Kilo's `medium` variant for DeepSeek is **silently executed as `high`** by DeepSeek; DeepSeek `max` is unreachable through Kilo for `deepseek-flash` unless a custom variant is configured; Kilo offers no `none`/thinking-off variant for DeepSeek | inferred from source+docs |
| Models | `deepseek-flash` → **DeepSeek-V4.1-Flash-1017**, 1M context, 384K max output, thinking default; legacy names `deepseek-v4-flash`, `deepseek-v4-flash-vision-exp` still accepted. `deepseek-v4-pro` → V4-Pro-0813, 1M/384K. models.dev: `deepseek-flash` name "DeepSeek V4.1 Flash 1017", context 1,048,576, output 393,216 | verified-docs |
| Scope / mid-session | Per message (variant is on each user message); `kilo run -s <session> --variant X` changes it on the next run; no restart needed [inferred from source] | verified-source/inferred |
| Confirmation | Kilo `step_finish` part carries `tokens` (incl. reasoning count, mapped by `normalize_kilo.py` to `reasoning_tokens`) and `cost`; **no effort field**. DeepSeek response has `usage.completion_tokens_details.reasoning_tokens`, `system_fingerprint`, **no effective effort**. Kilo `export` shows the requested variant (harness record, not provider confirmation) | verified-local (PROVIDER_CAPABILITIES k1); verified-docs; verified-source |
| Inference params | Thinking mode: DeepSeek ignores `temperature`, `presence_penalty`, `frequency_penalty` (no error); `deepseek-flash` restricts `top_p` to 0.95–1.0 in thinking mode. Kilo `topP()` forces **0.95** for ids containing `deepseek-v4-flash` on providers `deepseek`/`kilo`/`opencode*` (not for alias `deepseek-flash`). Agent config `options` and model `options` are merged into provider options (pass-through) | verified-docs; verified-source |
| Auth / billing | `deepseek/…` = direct DeepSeek API key (`DEEPSEEK_API_KEY`, per-token billing, cheap); `kilo/deepseek/…` = Kilo Gateway (different billing, D14 gate); OpenRouter also present. Effort raises reasoning tokens billed at output price (models.dev `cost.reasoning` = output) | verified-local; verified-docs |

### 2.3 OpenCode (upstream of Kilo)

| Item | Finding | Label |
|---|---|---|
| Mechanism | Variant selected by **`provider/model#variant`** (e.g. `opencode run --model openai/gpt-6.1-sol#high`; agent `"model":"anthropic/claude-sonnet-5-5#high"`). Custom variants: model `variants:[{id, settings, headers, body}]`; catalog override `capabilities.reasoning: {supported, effort:[…], toggle, budget:{min,max}}` (`toggle` adds `none`; `budget` ignored when `effort` set) | verified-docs (opencode 1.19.6 era) |
| Divergence | Kilo 7.8.x still uses `--variant`; Kilo's `config/v2-compat.ts` reports a `variant` key under `model` as unsupported and parses `model#variant` — the two harnesses' config shapes are diverging | verified-source |
| Confirmation | Same as Kilo (harness record only) | inferred |
| Note | `capabilities.reasoning` is a good **declaration pattern** for NEXUS (pattern reuse; MIT) | inferred |

### 2.4 OpenAI API + Codex CLI

| Item | Finding | Label |
|---|---|---|
| Effort values (API) | `reasoning.effort` ∈ `none, minimal, low, medium, high, xhigh, max` — model-specific subsets (e.g. GPT-6.1 Sol: no `none`/`minimal`, default `medium`; GPT-6.2 Astra/Sol reject `none`; gpt-5.5 default `medium`) | verified-docs |
| Reasoning mode | `reasoning.mode`: `standard` (default) / `pro` (more work, more cost) on GPT-5.6/GPT-6 | verified-docs |
| Mid-conversation | `configuration_update` item between user messages changes effort, keeps cache; **response `reasoning.effort` keeps reporting the request-level value, not the updated one** (echo ≠ effective) | verified-docs |
| Usage | `usage.output_tokens_details.reasoning_tokens`; `max_output_tokens` covers reasoning; summaries via `reasoning.summary` | verified-docs |
| Codex config | `model`, `model_reasoning_effort` ("such as low, medium, high, xhigh, max, or ultra" — model-advertised), `plan_mode_reasoning_effort`, `model_reasoning_summary` (`auto|concise|detailed|none`), `model_verbosity`, `model_context_window`, `model_provider`, `oss_provider` (`lmstudio|ollama`, with `--oss`), profiles `--profile`, `-c key=value` overrides | verified-docs |
| Codex app-server | `thread/start {model, effort}`; `turn/start {model, effort, summary, collaborationMode}` — "these settings become the defaults for later turns on the same thread"; `model/list` returns `supportedReasoningEfforts[{reasoningEffort, description}]`, `defaultReasoningEffort` (**capability discovery from the harness**); `model/rerouted {fromModel,toModel,reason}` | verified-docs |
| `codex exec --json` | `turn.completed.usage` incl. `reasoning_output_tokens`; effort via `-c model_reasoning_effort="high"` | claim (third-party crates/cheatsheets) |
| Auth / billing | ChatGPT-plan login vs `OPENAI_API_KEY` (per-token) are different routes [claim, not verified here]; not authorized for NEXUS | claim |

### 2.5 Agent Client Protocol (ACP)

| Item | Finding | Label |
|---|---|---|
| Standard mechanism | **Session Config Options**: agent returns `configOptions[]` (`id`, `name`, `category`, `type: "select"|"boolean"`, `currentValue`, `options`); client calls **`session/set_config_option {sessionId, configId, value}`**; agent replies with the **complete** config state and may push `session/update` `sessionUpdate:"config_option_update"`. Spec: "preferred way to expose session-level configuration… Clients SHOULD use them instead of the `modes` field" | verified-docs; verified-source |
| Categories | `mode`, `model`, `model_config`, `speed`, **`thought_level`** ("Thought/reasoning level selector"); `_`-prefixed = custom; "MUST NOT be required for correctness" | verified-source (`schema/v1|v2/schema.json` @69b215b, crate 1.22.0) |
| `session/set_mode` | Present in **schema v1**, **absent from schema v2** (v2 relies on config options). No `session/set_model` in stable or unstable meta (Kilo still implements `unstable_setSessionModel` from an older SDK) | verified-source |
| Scope | Session-level; values are agent-defined strings — no standard effort vocabulary, no per-turn override, no "effective value confirmed by provider" concept (agent's `currentValue` is a harness claim) | verified-source; inferred |
| Implementations | Kilo `kilo acp` exposes `effort` (`thought_level`) = Kilo variants; Codex/Claude ACP adapters not inspected | verified-source / not verified |

### 2.6 Google Antigravity (`agy` CLI)

| Item | Finding | Label |
|---|---|---|
| Models | Gemini 4 Neon / Carbon (paid), Gemini 4 Hydrogen (all plans), "Orchestrator" (paid, fixed reasoning), **Claude Opus 5.5 and Sonnet 5.5 (thinking variants)**, legacy Gemini 3.x Flash / 3.1 Pro (Enterprise). `agy models` lists identifiers per account | verified-docs |
| Effort | `--effort low|medium|high|xhigh|max` (single invocation, does not change defaults); `/effort <level>` persists as default for future sessions; most Gemini models `Low/Medium(default)/High`, Neon/Hydrogen add `Extra` (`xhigh`); Orchestrator not adjustable. Model slugs can embed effort (`gemini-4-neon-xhigh`) — two overlapping mechanisms | verified-docs |
| Headless | `-p/--print`, `--output-format text|json|stream-json`, `--input-format stream-json`, `--continue`, `--conversation <id>`, `--json-schema`, `--dangerously-skip-permissions` | verified-docs |
| Confirmation | json envelope `usage`: `input_tokens, output_tokens, thinking_tokens, cache_read_tokens, total_tokens`; effort echo not documented | verified-docs; unknown |
| Context | Gemini 4 Neon up to 512K | verified-docs |
| Auth / billing / Windows | Google subscription tiers; Claude models in Antigravity bill through Google, a different route from the owner's Anthropic Team plan. Windows support not established in this research | verified-docs; not verified |

### 2.7 LM Studio (local runtime)

| Item | Finding | Label |
|---|---|---|
| Native REST `POST /api/v1/chat` | `reasoning: "off"|"low"|"medium"|"high"|"on"` (default = model's automatic setting; **errors if the model does not support the setting** — good fail-safe), `temperature`, `top_p`, `top_k`, `min_p`, `repeat_penalty`, `max_output_tokens`, `context_length`, `store`, `previous_response_id`; stats `reasoning_output_tokens`, `model_load_time_seconds` | verified-docs |
| OpenAI-compatible `/v1/chat/completions` | `temperature, top_p, top_k, max_tokens, stop, presence_penalty, frequency_penalty, logit_bias, repeat_penalty, seed`; reasoning output for gpt-oss in `message.reasoning`; `reasoning_effort` not documented on that page | verified-docs |
| Context length | Load-time setting (also `context_length` on native chat, which may trigger a reload) | verified-docs; inferred |
| Via harness | Kilo/OpenCode `lmstudio` provider = `@ai-sdk/openai-compatible` at `http://127.0.0.1:1234/v1` → variants low/medium/high as `reasoningEffort` only if catalog marks model reasoning; whether LM Studio honours `reasoning_effort` on the compat endpoint is unverified. Codex: `--oss` + `oss_provider=lmstudio` | verified-source; not verified |
| Billing | Local; no provider cost. Must never fall back to cloud silently (A10) | inferred |

### 2.8 Ollama (local runtime)

| Item | Finding | Label |
|---|---|---|
| Thinking | `think`: `true` / `false` (or lowest level if model can't disable) / `null` (model default) / model-defined strings such as `"low"|"medium"|"high"`; "Numbers are not supported"; discover via `/api/show` → `"thinking": {"values": […], "default": "…"}` (**machine-readable capability discovery**) | verified-docs |
| Params | `options`: `num_ctx` (context), `num_predict` (max output), `temperature`, `top_p`, `top_k`, `min_p`, `seed`, `stop`; `keep_alive` (`0` unloads) | verified-docs |
| Confirmation | Response `message.thinking`, `prompt_eval_count`, `eval_count`; **no separate thinking-token count** documented | verified-docs |
| Via harness | models.dev lists only `ollama-cloud` (`https://ollama.com/v1`, **billed cloud**) — a local Ollama must be configured as a custom openai-compatible provider; risk of confusing local vs cloud route | verified-source; inferred |

### 2.9 "Bionic"

| Item | Finding | Label |
|---|---|---|
| Identity | **LM Studio Bionic** — "the AI agent designed for open models", a separate desktop app from LM Studio (launched 2026-07-16 per press; changelog 1.1.0). Name is ambiguous with unrelated products (e.g. the open-source "Bionic GPT" chat platform); the mandate's context (agent harness beside LM Studio/Ollama) makes LM Studio Bionic the likely referent — **owner should confirm** | verified-docs; claim (date); inferred |
| Models / billing | Cloud (requires LM Studio account **with billing, consumes credits**), Local, Remote (LM Link). Default "Root model" in Settings → General | verified-docs |
| Reasoning | "If the model supports configurable reasoning, you can also choose a reasoning level for the session" (session scope); bug report: Bionic 1.0.2 reasoning mode → `ngPredictTokens` HTTP 400 | verified-docs; claim (issue tracker) |
| Automation | No CLI, headless mode, ACP server or control API documented (1.1.0 notes mention `/v1/responses`, `/v1/chat/completions`, `/v1/messages` support as a *client* of model APIs). **Not drivable by the NEXUS supervisor today**; licence/Windows not established | verified-docs (absence); not verified |

### 2.10 Other qualified harnesses (brief)

| Harness | Relevant fact | Label |
|---|---|---|
| Claude Agent SDK | `effort`, `thinking` options; `applyFlagSettings` mid-session; but D-decisions forbid using the SDK with subscription credentials (PROVIDER_CAPABILITIES "Legal route") | verified-docs |
| Anthropic Managed Agents | `effort` on the agent's model object or session model override; per-message effort not available | verified-docs |

## 3. Current effective configuration in NEXUS (dcc-auto) — verified, not guessed

**Principal (Claude Code 2.1.336, `--model opus` → `claude-opus-5-5`)**
- Invocation (`orch.py` L1205–1220): `claude -p --model opus --permission-mode acceptEdits --output-format stream-json --verbose --input-format stream-json --add-dir … --strict-mcp-config --max-turns 150 --allowedTools …` [+ `--resume`]. **No `--effort`, no `--settings`, no thinking flag** [verified-source]. (`--max-turns` is not listed in 2.1.336 `--help` — hidden flag, previously verified working.)
- `child_env()` strips `CLAUDE_EFFORT` (owner IDE session's level must not leak, D13) but **does not strip `CLAUDE_CODE_EFFORT_LEVEL`**, which has the highest precedence. Not present in this agent's environment; the supervisor's own environment was not inspected [verified-source / unknown].
- `~/.claude/settings.json` `modelSettings["claude-opus-5-5"].effortLevel` and any Team-organisation default **were not read** (outside the research scope); top-level `effortLevel` is ignored for Opus 5.5 [verified-docs].
- Retained evidence: all 10 architect runs report `per_turn_effort_active: true`, no level; thinking tokens present (e.g. 5,478 of 33,712 output tokens in the 18:17 run).
- **Status: requested = not set; applied = unknown (model default `medium` unless a saved per-model setting, org default or `CLAUDE_CODE_EFFORT_LEVEL` applies); confirmed = no.** Thinking: adaptive (cannot be disabled on Opus 5.5).

**Workers (Kilo 7.8.40, `deepseek/deepseek-flash` direct DeepSeek API)**
- Invocation (`orch.py` L866–870): `kilo run --format json --dir <wt> -m <model> --title … [-s <session>] <prompt>`; **no `--variant`** [verified-source]. `make_task.py --model` allows per-task model override only.
- `kilo.jsonc` agent `variant` keys not inspected (PROVIDER_CAPABILITIES read model keys only).
- **Status: requested = not set; applied = likely no `reasoning_effort` sent → DeepSeek default (thinking enabled, effort `high`) unless a Kilo agent `variant` is configured; confirmed = no** (only reasoning-token counts).

## 4. Conflicts with `docs/operations/PROVIDER_CAPABILITIES.md`

1. PROVIDER_CAPABILITIES L48/L51: "DeepSeek V4.1 Flash 1017 exists only on the Gateway route" and `deepseek-flash` is "an alias; the concrete DeepSeek version is not exposed". **DeepSeek's pricing page (2026-12-04) states `deepseek-flash` = DeepSeek-V4.1-Flash-1017** on the direct API, and models.dev names it "DeepSeek V4.1 Flash 1017". The served version is still not exposed in Kilo events (that part stands); the "Gateway only" claim appears outdated or catalog-dependent [verified-docs vs earlier verified-local `kilo models`]. Re-run `kilo models --verbose deepseek` to reconcile.
2. Not a conflict but a gap: PROVIDER_CAPABILITIES records no effort/variant/thinking facts at all; init keys `per_turn_effort_active`, `ultrathink_available`, and `result.modelUsage.contextWindow/maxOutputTokens/thinkingTokens` are present in retained logs but unrecorded.
3. Installed versions match the record (Claude 2.1.336, Kilo 7.8.40); newer releases exist (Claude 2.1.337 on npm; Kilo source 7.8.43 unreleased on npm).

## 5. Recommended normalized capability declaration (adapters)

Versioned, per (harness version × provider route × model). Exact provider values are the keys; normalized labels are
optional display hints only — never used to translate.

```json
{
  "schema": "nexus.exec-capabilities/1",
  "harness": {"id": "kilo", "version": "7.8.40", "discovered_at": "2026-12-04T23:40:00Z",
              "discovery": {"method": "source+docs", "evidence": ["kilocode@4f54b94 transform.ts#variants", "api-docs.deepseek.com/guides/thinking_mode"]}},
  "route": {"provider": "deepseek", "auth": "api_key:DEEPSEEK_API_KEY", "billing": "per_token", "gateway": false,
            "authorization": "owner-approved:existing"},
  "model": {"id": "deepseek/deepseek-flash", "provider_model_id": "deepseek-flash",
            "provider_version": {"value": "DeepSeek-V4.1-Flash-1017", "state": "documented"},
            "context_window": {"value": 1048576, "source": "models.dev"},
            "max_output": {"value": 393216, "source": "models.dev"}},
  "controls": {
    "reasoning": {
      "kind": "harness_variant",
      "parameter": {"cli": "--variant", "acp_config_id": "effort", "provider_field": "reasoning_effort"},
      "values": [
        {"value": "low",    "provider_value": "low",    "provider_effective": "low",  "label_hint": "low"},
        {"value": "medium", "provider_value": "medium", "provider_effective": "high", "label_hint": "high",
         "warning": "provider maps medium->high"},
        {"value": "high",   "provider_value": "high",   "provider_effective": "high", "label_hint": "high"}
      ],
      "default": {"value": null, "meaning": "omit; provider default", "provider_default": "high"},
      "unsupported_but_provider_supported": ["max"],
      "invalid_value_behavior": "silently_ignored",
      "scope": "turn", "change_in_session": "next_turn", "requires_restart": false,
      "confirmation": {"effective_value": "none", "harness_record": "kilo export: user.model.variant",
                       "usage_signal": "step_finish.part.tokens.reasoning"}
    },
    "thinking": {"modes": ["enabled"], "default": "enabled", "toggle": {"available_via_harness": false,
                 "provider_field": "thinking.type", "provider_values": ["enabled", "disabled"]}},
    "inference": {
      "temperature": {"supported": false, "reason": "ignored by provider in thinking mode"},
      "top_p": {"supported": true, "range": [0.95, 1.0], "pass_through": "agent.options"},
      "seed": {"supported": "unknown"}
    }
  },
  "states": ["requested", "applied", "confirmed", "unsupported", "unknown"]
}
```

Per-run record (A12) — one object per control, never collapsed:

```json
{"control": "reasoning_effort", "requested": "high", "requested_from": "role:principal",
 "applied": {"value": "high", "via": "--effort high", "state": "applied"},
 "confirmed": {"value": null, "state": "unknown", "evidence": "init.per_turn_effort_active=true; no level field"},
 "harness_reported": {"value": "high", "via": "env CLAUDE_EFFORT in hook", "state": "harness_reported"},
 "usage": {"reasoning_tokens": 5478, "source": "result.usage.output_tokens_details.thinking_tokens"}}
```

State semantics: **requested** (resolved from the hierarchy) → **applied** (NEXUS put it on an actual invocation: flag/env/control message — provable from argv) → **confirmed** (the harness/provider reported the effective value: e.g. Codex `model/list` + turn metadata, ACP `currentValue`, Claude `CLAUDE_EFFORT` via hook; label which) → **unsupported** (capability declaration excludes it: refuse before launch) → **unknown** (no evidence). A request that cannot be applied exactly fails safe; it is never mapped to a "nearest" value.

## 6. Configuration precedence proposal (A5)

Order (later overrides earlier): **global → project → team preset → role → agent → mission → task → turn**.

- Each level stores only explicit overrides (`null` = inherit). The resolver produces `{value, origin_level, origin_id}` per control; the UI shows origin ("inherited from role: principal").
- Hard constraints are a separate, **non-overridable ceiling layer** (owner-approved route/budget/effort caps, provider/org caps). A resolved value above a ceiling is **rejected with an explanation**, not lowered (mirrors Claude's silent cap — which NEXUS must detect and report).
- Validation against the capability declaration happens at resolution time; invalid → task not launchable ("unsupported").
- **Queued work:** configuration is resolved and **frozen into the task/run record at dispatch** (not at enqueue), so edits to role/preset before dispatch apply; the frozen snapshot is shown on the queued item. An owner may pin a task's snapshot at enqueue ("pin config").
- **Running work:** never changed mid-execution. A change made while a run is active is recorded as *pending* and applied at the next natural boundary the harness supports: Claude principal → next turn via stream-json `apply_flag_settings`/`/effort` **only after a qualification probe** (otherwise next activation with `--effort`); Kilo → next attempt/`-s` continuation with `--variant`; providers needing restart → next session. The run record keeps both the old and new effective config with the boundary timestamp.
- **Turn level** (principal conversation): one-shot override for the next message only (like `ultrathink`), visibly marked; does not write back to agent/role/global.
- Session-level harness state outside NEXUS (Claude `~/.claude/settings.json` `modelSettings`, `CLAUDE_CODE_EFFORT_LEVEL`, Antigravity `/effort` persistence, Kilo agent `variant`) must be **neutralized or pinned**: NEXUS should always pass an explicit value (or explicit `auto`) and strip/override `CLAUDE_CODE_EFFORT_LEVEL` so out-of-band defaults cannot change effective effort.

## 7. Facts that require a real, owner-authorized provider call to qualify

1. Effective effort of the current principal: one bounded `claude -p --model opus` run in a toy repo that executes a tool printing `CLAUDE_EFFORT` (with and without `--effort`), plus `/effort status` — establishes whether a saved `modelSettings`/org default is in force.
2. Whether `--effort xhigh|max` changes anything observable in `system/init`/`result` (any new field) and its usage impact on the Team subscription.
3. Whether a stream-json `control_request` `apply_flag_settings {effortLevel}` is accepted in `-p --input-format stream-json` mode and applies at the next model call; whether `/effort` sent as a stream-json user message works.
4. Whether an org-level effort cap exists on the owner's Team plan (would silently run at the cap).
5. `ultrathink_available: false` in headless init — whether the `ultrathink` keyword works headlessly at all.
6. Kilo 7.8.40: actual variant list for `deepseek/deepseek-flash` (`kilo models --verbose deepseek` is catalog-only and may be enough; the help-only rule of this task prevented running it), and whether `--variant max` / an invalid variant is rejected or silently ignored (inspect `kilo export` + request debug logs on a bounded run).
7. Whether DeepSeek receives `reasoning_effort` from Kilo's openai-compatible provider (vs being dropped by the AI SDK), via `--print-logs --log-level DEBUG` on a bounded run; and the reasoning-token delta between `low` and `high`.
8. DeepSeek served model version on `deepseek-flash` (response `model`/`system_fingerprint`) to reconcile conflict §4.1.
9. Antigravity: whether `--effort` is accepted with Claude models and whether json output reports effort; Windows support; billing route (Google plan) — requires an Antigravity login (not authorized).
10. Codex CLI / OpenAI: all facts are docs-only; any qualification requires an OpenAI/ChatGPT route (not authorized).
11. LM Studio / Ollama: honouring of `reasoning`/`think`/`reasoning_effort` through Kilo's openai-compatible provider, context-length application, and tool-calling reliability — local, no billing, but requires installing a runtime and models (owner decision).
12. Bionic: identity confirmation from the owner; whether any automation surface exists.
