# Local models (LM Studio, Ollama) and LM Studio Bionic: integration research

Research for owner mandate DEC2 §2 (`docs/product/mandates/2026-12-05-DEC2-owner-decisions-mobile-bionic-codex-antigravity.md`).
It extends `docs/research/execution-profiles/capability-matrix.md` §2.7–2.9.

- **Research date:** 2026-12-05. Repository HEAD: `8d7d135`.
- **Nothing was changed on the machine.** No installs, downloads, model pulls, model loads, server starts, paid
  calls or configuration changes. No model was invoked.
- **Local observations were read-only:**
  - CLI `--help`/`version`/`ls`/`status`
  - directory and file **names**
  - Ollama manifest/config/template JSON blobs, plus executable version resources and registry URL-protocol keys
  - one string scan of the Bionic and Kilo bundles
- **Labels:**
  - **[verified-docs]**: official docs.
  - **[verified-local]**: observed on this workstation.
  - **[verified-source]**: code or bundle, revision cited.
  - **[claim]**: third-party.
  - **[inferred]**: reasoning.

## 0. Sources

| Subject | Source | Revision / version |
|---|---|---|
| Bionic docs | https://lmstudio.ai/docs/bionic , `/docs/bionic/models` | fetched 2026-12-05 (no page dates) |
| Bionic changelog | https://lmstudio.ai/changelog/bionic-v1.1.0 | fetched 2026-12-05 |
| Bionic launch post | https://lmstudio.ai/blog/introducing-lm-studio-bionic | dated 2026-07-16 |
| Bionic as MCP client (third party) | https://developers.cloudflare.com/agent-setup/bionic/ | fetched 2026-12-05 |
| Bionic installed | `%LOCALAPPDATA%\Programs\Bionic\Bionic.exe` | **1.2.4** (`package.json` version `1.2.4+8`, `name: lm-studio`, `license: other`) |
| LM Studio installed | `%LOCALAPPDATA%\Programs\LM Studio\LM Studio.exe`; `~\.lmstudio\bin\lms.exe` | app **0.4.21** (+2); lms CLI commit `138dcff` |
| LM Studio docs | `/docs/cli`, `/docs/developer/openai-compat/chat-completions`, `/openai-compat/tools`, `/docs/developer/anthropic-compat` | fetched 2026-12-05 |
| Ollama installed | `%LOCALAPPDATA%\Programs\Ollama\ollama.exe` | client **0.40.16** |
| Ollama docs | https://docs.ollama.com/api/openai-compatibility , `/context-length` , `/integrations/claude-code` , `/integrations/codex` ; https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M | fetched 2026-12-05 |
| Kilo CLI installed | `C:\Users\goe\.trae\extensions\kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe` | **7.8.40** |
| Kilo docs / schema | https://kilo.ai/docs/code-with-ai/agents/custom-models , `/docs/ai-providers/ollama` , `/docs/ai-providers/lmstudio` ; https://app.kilo.ai/config.json | fetched 2026-12-05 |
| OpenCode docs | https://opencode.ai/docs/providers/ | fetched 2026-12-05 (OpenCode not installed) |
| Claude Code gateway docs | https://code.claude.com/docs/en/llm-gateway | fetched 2026-12-05; installed `C:\Users\goe\.local\bin\claude.exe` (2.1.336 per capability matrix) |
| NEXUS | `config/adapters/{claude-code,kilo}.json`, `src/command_center/authroute.py`, `orch.py` L793–798 | `8d7d135` |

## 1. LM Studio Bionic: external agent-control interface

**Conclusion.** No *supported* external agent-control interface was found for LM Studio Bionic: no documented CLI,
HTTP/WebSocket control API, ACP agent server, MCP *server* mode, SDK, headless mode or documented URL scheme.

Bionic is an end-user desktop agent and is a *client* of model APIs and MCP servers. It cannot be driven by the NEXUS
supervisor. Per DEC2 §2, NEXUS should **not** build an integration. Bionic remains usable by the owner next to NEXUS.

| Interface | Finding | Label |
|---|---|---|
| Docs scope | The Bionic docs cover projects/sessions, accounts/billing, agent (documents, coding, skills), models (Cloud/Local/Remote), and voice input. None of these sections mentions a CLI, API, SDK, MCP server, ACP, headless operation or a URL scheme | verified-docs (absence) |
| Changelog 1.1.0 | The API names `/v1/responses`, `/v1/chat/completions`, `/v1/messages` appear only as model APIs Bionic *consumes* ("Image support in tool call results"). No control surface is listed | verified-docs |
| Launch post | "Bionic is a new, separate app from LM Studio. For advanced low-level configuration, you can continue to use LM Studio alongside Bionic." Local models are "powered by the LM Studio runtime". The post gives no API/CLI/automation statement | verified-docs |
| MCP | Bionic is an MCP **client**: "add Cloudflare as a remote MCP server" (Cloudflare guide). Its bundle ships `lib/mcpoauthworker.js`. No MCP server mode is documented | claim (Cloudflare); verified-local (bundle file name) |
| URL scheme | The registry key `HKCU\Software\Classes\bionic` → `Bionic.exe "%1"` is registered. The only literal route found in the main bundle is `bionic://auth-return` (sign-in callback). It is undocumented and is not a control interface | verified-local (registry; string scan of `resources\app\.webpack-bionic\main`) |
| CLI | `package.json` has no `bin` entry. Bionic bundles its own `lms.exe`, `node.exe`, `deno.exe` and `rg.exe` for agent tools. These are internal helpers, not a Bionic CLI. The stand-alone `lms` controls LM Studio's model server, not Bionic sessions | verified-local; inferred |
| ACP | The string `agent-client-protocol` does not appear in the main bundle | verified-local (absence in scan) |
| Licence / platforms | `package.json` `license: "other"` (proprietary). The installed Windows build is 1.2.4, an Electron app. Cloud models need "a signed-in LM Studio account with billing set up" and consume credits | verified-local; verified-docs |
| Billing hazard | Cloud model use consumes billed credits. Any future use from NEXUS would need the D14 authorization | verified-docs; inferred |

**What was not attempted, deliberately.** Driving Bionic through UI automation, the undocumented `bionic://` scheme,
or its Electron internals. These would be unsupported and fragile, and DEC2 §2 excludes them. If LM Studio later
publishes a control API or ACP mode, revisit this.

## 2. Local detection on this workstation (2026-12-05)

| Item | Observation | Label |
|---|---|---|
| Hardware | Intel Core Ultra 7 255U. **No discrete GPU and no `nvidia-smi`.** WMI shows `Intel(R) Graphics`, AdapterRAM 2 GiB (shared-memory iGPU; WMI caps at 4 GiB, so this value is not usable VRAM). RAM **31.4 GB total, 11.1 GB free** at observation time | verified-local |
| LM Studio | App 0.4.21 is installed; `lms` exists at `~\.lmstudio\bin\lms.exe` but is **not on PATH**. `lms server status` → "The server is not running." `lms ps` → no models loaded | verified-local |
| LM Studio models | `lms ls` lists one model, **`text-embedding-nomic-embed-text-v1.5`** (Nomic BERT, 84.11 MB, embedding only). `~\.lmstudio\models` holds no chat or LLM model, so **LM Studio has no usable coding model** | verified-local |
| Ollama | 0.40.16 is installed (`%LOCALAPPDATA%\Programs\Ollama`), **not on PATH**. The tray process `ollama app` has been running since 2026-12-04 01:26, and a Startup-folder shortcut exists. **The server is not running**: `ollama --version` warns "could not connect to a running Ollama instance", there is no `ollama.exe serve` process and port 11434 is not listening. It was **not started**. `ollama list` needs the server, so models were read from the manifests on disk | verified-local |
| Ollama models (manifests; 10.12 GB of blobs) | Five models (detail below). Two can tool-call; none is a coding-specialised model | verified-local |
| Bionic | Installed at `%LOCALAPPDATA%\Programs\Bionic`. Start-menu `Bionic.lnk` exists. **Running** (six `Bionic` processes). Version 1.2.4 | verified-local |
| Other harnesses | `claude.exe` is present at `~\.local\bin` (the NEXUS principal). The Kilo 7.8.40 extension binary is present. **OpenCode and Codex CLI are not installed** (not on PATH, not in npm global) | verified-local |
| URL protocols | `bionic`, `lmstudio` and `ollama` are registered under HKCU | verified-local |

Ollama models on disk:

| Model | Size | Notes | Label |
|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 2.33 GB | Family qwen3, 4.0B, Q4_K_M. Its template has a `.Tools` section with `<tool_call>`, so it **can tool-call**. It has no think block (non-thinking instruct). Params: temperature 0.7, top_k 20, top_p 0.8 | verified-local |
| `qwen3-vl:4b-instruct` | 3.07 GB | qwen3vl, 4.4B, Q4_K_M, renderer and parser `qwen3-vl-instruct` | verified-local |
| Untagged `library/llamacpp/<sha>` | 3.11 GB | Config shows qwen3vl 4.4B Q4_K_M with projector, so it appears to be a duplicate of qwen3-vl imported via llama.cpp | verified-local; inferred |
| `nomic-embed-text:latest` | 0.26 GB | Embedding | verified-local |
| `maternion/LightOnOCR-2:1b` | 1.37 GB | OCR | verified-local |

The Ollama library page tags the qwen3 family "thinking, tools". The 2507-instruct tag's local template has no thinking
section. Treat it as **non-thinking** [verified-local over verified-docs].

## 3. Qualified coding-agent paths for local models on Windows

### 3.1 Server endpoints

| Runtime | Endpoint | Tools | Reasoning control | Context | Label |
|---|---|---|---|---|---|
| LM Studio | OpenAI-compatible `http://localhost:1234/v1` (`/chat/completions`, `/responses`). Anthropic-compatible `/v1/messages` (`ANTHROPIC_BASE_URL=http://localhost:1234`). Native REST `/api/v1/chat` | Native tool use for models whose template LM Studio supports (docs list Qwen2.5-Instruct, Llama 3.1/3.2, Ministral). Other models get a "default" prompt-based format, where "results will vary by model" | Native REST: `reasoning: off/low/medium/high/on` (errors if unsupported). The OpenAI-compatible chat page documents **no** `reasoning_effort`/`reasoning` request field | Load-time: `lms load --context-length N --gpu max|auto|0–1`. Headless: `lms server start`, `lms daemon up` (llmster) | verified-docs |
| Ollama | OpenAI-compatible `http://localhost:11434/v1` (`/chat/completions`, `/responses`, `/models`). Native `/api/chat`. Anthropic-compatible (Claude Code integration uses `ANTHROPIC_BASE_URL=http://localhost:11434`) | "Fully supports tool calling across chat and responses endpoints" for models with a tools template | Native `think: true/false/"low"/"medium"/"high"` (model-defined; discoverable via `/api/show`). On `/v1`, reasoning-effort values are mapped ("minimal"→low, "xhigh"/"ultra"→max) | **Default 4k context below 24 GiB VRAM, so this machine gets 4k.** "The OpenAI API does not have a way of setting the context size." Use `OLLAMA_CONTEXT_LENGTH`, the app slider, or a Modelfile `PARAMETER num_ctx`. Docs: agents/coding tools need "at least 64000 tokens". Check with `ollama ps` | verified-docs |

### 3.2 Harnesses

| Harness | Local-model path | Fit for NEXUS | Label |
|---|---|---|---|
| **Kilo CLI 7.8.40** (current NEXUS worker harness) | `kilo.jsonc` `provider.lmstudio` / `provider.ollama` / `provider.openai-compatible`. Per model: `tool_call: true`, `limit.context`, `limit.output` ("always set … Without these values, automatic context management is disabled"). `options.baseURL` on the provider. Model id is `<provider>/<model>`. Schema also has `small_model` ("title generation"), `enabled_providers` ("ONLY these providers will be enabled") and `disabled_providers`. The Ollama/LM Studio doc pages give **no default baseURL**; the Kilo binary string scan found `localhost:11434` only in the code-indexing embedder. Config locations: `~/.config/kilo/kilo.jsonc`, project `kilo.jsonc` or `.kilo/kilo.jsonc`. Tooling: `kilo debug config` ("show resolved configuration"), `kilo config check`, `kilo models <provider>`, `kilo roll-call <filter>` (connectivity and latency). Kilo docs recommend `qwen3-coder:30b` ("sometimes fails to call tools correctly") or `devstral:24b` and ≥32k context | **Best first path.** The same harness, normalizer, Job Object, ACP cancel (D48) and `-m` flag already used for DeepSeek | verified-docs; verified-local (help) |
| OpenCode | Built-in local discovery for LM Studio (`127.0.0.1:1234/v1`, models from `/api/v1/models`) and Ollama (probes `127.0.0.1:11434`, only models with `completion` capability). Custom provider via `package: "@opencode/ai/providers/openai-compatible"` + `settings.baseURL` (current docs use a newer key shape than Kilo's `options`/`npm`) | Not installed; Kilo is its fork with NEXUS integration done, so no added value now | verified-docs; verified-local |
| Claude Code | Runs against Ollama or LM Studio's Anthropic-compatible endpoint (`ANTHROPIC_BASE_URL` + `ANTHROPIC_AUTH_TOKEN=ollama`/`lmstudio`, `--model <local>`). But Anthropic "**doesn't support routing Claude Code to non-Claude models through any gateway**". Also, setting only `ANTHROPIC_BASE_URL` keeps the saved claude.ai login as the active credential, which **would send the subscription OAuth credential to the local server**. NEXUS `authroute` treats `ANTHROPIC_AUTH_TOKEN` as a route mismatch (D25) | **Reject** as a NEXUS worker path: unsupported by the vendor, a credential-leak hazard, and in conflict with the principal's subscription route | verified-docs; verified-source (`authroute.py` `CLAUDE_CREDENTIAL_ENV`) |
| Codex CLI | `codex --oss [-m model]`, `ollama launch codex`, or a profile with `[model_providers.<id>] base_url="http://localhost:11434/v1/" wire_api="responses"`. Needs ≥64k context. Warning: "web-search requests sent through the Ollama profile are executed by Ollama for both local and cloud models", so disable with `-c 'web_search="disabled"'` to keep it local. LM Studio via `oss_provider=lmstudio` (capability matrix) | Not installed. A candidate after the Codex adapter work (DEC2 §3); not the first path | verified-docs; verified-local |

### 3.3 Tool calling and thinking

- **Tool-calling requirements.** All four harnesses are tool-call-driven agents. A model qualifies only if:
  - its chat template has native tool calls (Ollama `tools` capability / `.Tools` template; LM Studio "native" tool
    use), and
  - context is large enough for the harness system prompt plus tool schemas.
  - Families documented with native tool calling: Qwen2.5/Qwen3 (incl. Qwen3-Coder), Llama 3.1/3.2, Mistral/Ministral,
    gpt-oss, Devstral [verified-docs: LM Studio tools page; Kilo/Ollama pages].
  - Reliability is model-size dependent: Kilo's own docs report that 30B Qwen3-Coder sometimes misses tool calls.
  - A **4B model is expected to be marginal** for multi-step coding [inferred]. It is a plumbing and safety
    qualification target, not a production worker.
- **Thinking toggles:**
  - Ollama native `think`, or `reasoning_effort` on `/v1`.
  - LM Studio native `reasoning`; on the OpenAI-compatible endpoint it is undocumented.
  - Kilo passes reasoning only through `--variant`, and only when the model entry has `reasoning: true`
    (capability matrix §2.7: variants map to `reasoningEffort`). Whether Kilo's openai-compatible transport delivers
    it to Ollama/LM Studio is **unverified**.
  - The present local model (`qwen3:4b-instruct-2507`) is non-thinking, so the manifest should declare **no
    reasoning control** for it. NEXUS then refuses any requested effort (D46), never maps it.

## 4. Recommendation: first NEXUS local-worker qualification

**Path: Kilo CLI 7.8.40 → Ollama 0.40.16 (local, `http://127.0.0.1:11434/v1`) → `qwen3:4b-instruct-2507-q4_K_M`
(present, 2.33 GB, tools template, non-thinking), CPU/iGPU inference.**

Why this path [inferred from §2–3]:
- It is the only harness × server × model combination fully present on this machine. LM Studio has no chat model;
  OpenCode and Codex are not installed.
- It reuses the qualified Kilo worker path.
- No download is needed.

**Prerequisites that need the owner, because they are machine-state changes:**
1. **Start the Ollama server.** The tray app is running but not serving. The owner can quit and relaunch the tray
   app, or run `ollama serve`.
2. **Raise the context length.** The default here is 4k, which is too small for Kilo's prompt. Choose one:
   - `OLLAMA_CONTEXT_LENGTH=32768` for the server, or
   - a local derived model (`ollama create nexus-qwen3-4b-32k` from a Modelfile with
     `FROM qwen3:4b-instruct-2507-q4_K_M` + `PARAMETER num_ctx 32768`). This is a local write, not a download.

   Rough memory estimate for qwen3-4B:
   - KV cache is about 147 KB per token at f16 (36 layers × 8 KV heads × 128 dims × 2 × 2 B).
   - 32k context ≈ 4.7 GB KV + 2.5 GB weights ≈ **7–8 GB RAM**. That fits the 11 GB free at observation; 64k
     (≈12 GB) does not reliably fit [inferred].
3. **Provide a NEXUS-owned Kilo config with only the local provider.** Do not edit the owner's global
   `~/.config/kilo/kilo.jsonc`. Do not write `kilo.jsonc` into task worktrees, where it would be committed.

   ```jsonc
   {
     "$schema": "https://app.kilo.ai/config.json",
     "enabled_providers": ["ollama"],
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "small_model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "provider": { "ollama": {
       "options": { "baseURL": "http://127.0.0.1:11434/v1" },
       "models": { "qwen3:4b-instruct-2507-q4_K_M": {
         "name": "Qwen3 4B Instruct 2507 (local)", "tool_call": true,
         "limit": { "context": 32768, "output": 4096 } } } } }
   }
   ```

   - `enabled_providers` + `small_model` close the two silent-cloud paths: another provider, and a hosted small model
     for titles or summaries.
   - **Open item:** how Kilo 7.8.40 is pointed at a non-default config file (an OpenCode-style
     `*_CONFIG`/`*_CONFIG_CONTENT` env var, or a config-home override) was **not verifiable** from the docs or the
     binary scan. Establish it from Kilo source before implementation. Fallback: a dedicated config home for the worker
     process.

**Bounded, non-billed qualification steps** (after the owner OKs 1–3; record in EVIDENCE as "real local provider",
never "stub"):
1. Pre-flight, read-only:
   - `kilo debug config` must show only `ollama` enabled, `baseURL` on loopback, and `model`/`small_model` local.
   - `kilo models ollama` lists the model.
   - `ollama ps` before and after shows context and CPU/GPU split.
2. Network guard: during the run, confirm no outbound connection from `kilo.exe` other than 127.0.0.1. Use
   `Get-NetTCPConnection -OwningProcess`, polled. Kilo telemetry or update checks may still phone home; record them,
   and disable them if Kilo offers a switch.
3. Connectivity: `kilo roll-call "ollama/qwen3"` with a 60 s timeout. This makes a single local "Hello" call.
4. One bounded task in a throwaway git repo (not a registered project's main tree). Use the NEXUS dispatch path
   (`kilo run --format json --dir <wt> -m ollama/qwen3:4b-instruct-2507-q4_K_M --title …`) with a small brief:
   "add function `add(a,b)` to `calc.py` and a pytest test; run pytest".
   - Hard limits: wall-clock (e.g. 15 min) and Job Object ownership.
   - Pass criteria:
     - JSON events normalize via `normalize_kilo`
     - at least one tool call (file write) succeeds
     - the diff exists in the worktree
     - **zero non-loopback connections**
     - `step_finish` tokens reported
     - cost = 0
   - Also run one cancel through ACP (`kilo acp` + `session/cancel`) to confirm D48 cancellation holds for a local
     provider.
5. Negative tests (D26 requires both the legitimate and the refused path):
   - Server down: dispatch must fail fast as `DISPATCH_FAILED` "local server unavailable", **not** fall back.
   - Insufficient free RAM: the guard refuses before launch.
   - Undeclared effort requested: refused (D46).
   - `enabled_providers` missing from the resolved config: refused.

**NEXUS changes required** (design; no code was changed):
- **Manifest** `config/adapters/kilo.json`, under `models`: add an entry for `ollama/qwen3:4b-instruct-2507-q4_K_M` with:
  - `route: {provider: "ollama", locality: "local", endpoint: "http://127.0.0.1:11434/v1", billing: "none",
    gateway: false}`
  - `tool_call: true`
  - `context: {configured: 32768, mechanism: "OLLAMA_CONTEXT_LENGTH|Modelfile num_ctx", default_on_this_host: 4096}`
  - `reasoning_effort: {values: [], default: null, note: "non-thinking instruct"}`
  - `resources: {weights_gb: 2.5, est_ram_gb_at_ctx: {"32768": 7.5}}`
  - `tested_version: {kilo: "7.8.40", ollama: "0.40.16"}`

  An LM Studio entry follows the same shape (`endpoint :1234/v1`, `reasoning` via native REST only) once a chat model
  exists.
- **Auth route** (`authroute._check_kilo`): today this checks only the provider *prefix*. A `local` route must also
  require:
  - the resolved `baseURL` host to be loopback (`127.0.0.1`/`::1`/`localhost`)
  - `enabled_providers` to equal the local provider set

  This matters because `ollama` and `lmstudio` provider ids can point at remote or billed hosts (models.dev lists the
  billed `ollama-cloud`). The check runs before launch from `kilo debug config` output (D25-style hold on mismatch).
- **Resource guard** (new, pre-dispatch):
  - Probe the server: `GET /api/version` or `/v1/models`. If down, refuse.
  - Read `/api/ps` or `ollama ps` (`lms ps` for LM Studio) for loaded models.
  - Check free physical RAM, and VRAM when a discrete GPU exists (`nvidia-smi`; none here), against the manifest's
    estimate plus a margin.
  - Cap concurrent local workers at 1 on this host.
  - Refuse with a reason, never queue silently onto a cloud route.
- **No silent cloud fallback:**
  - The per-task model is frozen at dispatch (D46).
  - On local failure the task goes `DISPATCH_FAILED`/`BLOCKED`. It is never retried with `deepseek/*` unless the owner
    explicitly reassigns it.
  - Run records carry `route.locality` and observed endpoint.
- **Bionic:** add a capability note only (no adapter): "LM Studio Bionic 1.2.4: no supported external control
  interface (2026-12-05)".

## 5. Open questions

1. The Kilo 7.8.40 mechanism for a per-process config file or content. Read from Kilo source (`packages/opencode/src/config`)
   at the installed tag; the local sparse clone at `4f54b94` lacks those files.
2. Whether Kilo's openai-compatible transport forwards `reasoningEffort` to Ollama/LM Studio (matters only for a
   thinking model).
3. Whether the Intel iGPU is used by Ollama 0.40.16 on Windows (Vulkan) or inference is CPU-only. Observe with
   `ollama ps` during qualification.
4. Why the Ollama tray app is running without a serving process. Owner-side; not investigated beyond observation.
5. A stronger local coding model (e.g. Qwen3-Coder 30B-A3B, Devstral 24B, gpt-oss-20b) would need a download (not
   authorized) and roughly 14–20 GB RAM at Q4 with 32k context [inferred]. That is marginal on 31 GB shared with the
   desktop.
