# OmniRoute: authenticity, architecture, security and NEXUS integration study

Task R12A (research-only). This note answers the OMNIROUTE.md brief in the R12A assignment. It was written on
**2026-12-07**. Every URL below was fetched on that date unless a row says otherwise. Nothing was installed, no
account was created, no provider was logged in to, and no inference request was made. `npm view omniroute` was used
for metadata only.

> **D98 and MXCOMNI are not present in this worktree.** The worktree base is `dab770d` (D97), and neither
> `docs/DECISIONS.md` nor the main checkout `C:/Users/goe/.dcc/work/dcc-auto` contains a D98 entry or an MXCOMNI
> mandate file at the time of writing. This note therefore executes the assignment text, including the quoted
> MXCOMNI §7 requirements, and does not claim to have read D98 or the mandate. See the report for the exact check.

Labels used throughout:

| Label | Meaning |
|---|---|
| **V** | Verified in source: I fetched the raw file or the provider/API metadata and the statement is in it. |
| **D** | Documented-only: the project's own docs/README say it, but I did not execute it or verify the implementing source. |
| **U** | Unverified: not fetched, not visible, or contradictory. Do not treat as fact. |

Claims in the repository README, npm page and provider marketing are **publisher claims**, not capacity. They are
kept separate from source-verified behaviour and from official provider documentation.

---

## 0. Bottom line

1. **The project is real and the npm package is linked to the repository.** `cheaper-inference/OmniRoute` is a
   public, active, MIT-licensed TypeScript project; the npm `omniroute` package's `repository` field points at it,
   and npm `latest` is `3.8.55` published 2026-12-06 [S1][S2][S3][S4].
2. **It is a large, high-privilege local gateway, not a small library.** It runs a Node/Next.js server and an
   Electron desktop app, ships 106 runtime dependencies (8 optional), stores provider credentials in SQLite, can
   drive Playwright browser sessions, and can import consumer web cookies [S2][S4][S5][S18][S19].
3. **Its default network posture is unsafe for an unattended workstation.** The server's `HOST` default is
   `0.0.0.0`; `REQUIRE_API_KEY` defaults off; the code only warns when a non-loopback bind has no key [S15][S10].
4. **Silent substitution is a designed behaviour, not an accident.** `auto` and combos move to the next eligible
   target on quota/failure, and the tiered auto route can reach billed models. The project does offer opt-in
   `auto/free`, `auto/plan` and a `strictZeroCost` mode, but those are documented-only controls and off by default
   [S7][S8].
5. **Recommendation: do not make OmniRoute a NEXUS-managed service.** If the owner wants it at all, the smallest
   sound option is an **external, optional, loopback-only gateway** shown in Connections, hardened with a pinned
   free model, `strictZeroCost`, `REQUIRE_API_KEY`, a loopback bind, no OAuth/cookie providers, and NEXUS-side
   attribution checks. NEXUS must not trust a route named `free` or `auto` [S8][S10][S15].

---

## 1. Authenticity

### 1.1 Identity and maintenance

| Property | Value | Label / source |
|---|---|---|
| Repository | `https://github.com/cheaper-inference/OmniRoute` | V [S1] |
| npm package | `https://www.npmjs.com/package/omniroute` | V [S2][S27] |
| GitHub owner | organisation `cheaper-inference` | V [S1] |
| Repository created | 2026-02-13T12:38:31Z | V [S1] |
| Last push | 2026-12-07T00:19:33Z | V [S1] |
| Default branch | `release/v3.8.56` | V [S1] |
| Primary language | TypeScript | V [S1] |
| Stars / forks / open issues / watchers | 92,633 / 14,610 / 1,159 / 524 | V [S1] |
| Repository size | 4,128,480 KB (about 3.9 GiB) | V [S1] |
| Licence (GitHub API SPDX) | `MIT` | V [S1] |
| Licence file | MIT text in `LICENSE` | V [S6] |
| npm licence field | `MIT` | V [S2] |
| npm maintainers | `eamonnkeak`, `diegosouza.pw` | V [S2] |
| npm created | 2026-02-14T07:41:10Z | V [S2] |
| npm `latest` | `3.8.55`, published 2026-12-06T15:18:58Z | V [S2] |
| npm versions | 294 (npm page) | V [S27] |
| Source-tree version on `release/v3.8.56` | `3.8.56` (`package.json`) | V [S4] |
| GitHub latest release | `v3.8.55`, published 2026-12-06 | V [S3] |
| GitHub fork flag | `false` | V [S1] |

The npm `repository.url` is `git+https://github.com/cheaper-inference/OmniRoute.git`, which matches the GitHub
repository [S2][S4]. That is evidence of an intended link; I did not independently verify a build-provenance
attestation or that the published tarball was built from the tagged commit. Treat "published from that repository"
as **repository-field agreement, not cryptographic provenance** [S2].

The npm package was created on 2026-02-14, one day after the GitHub repository (2026-02-13), which is consistent
with a project that publishes its first release immediately after creating the repository [S1][S2]. The npm page
reports 106 dependencies, and `npm view` counted 106 `dependencies` plus 8 `optionalDependencies` [S2][S27].

**Current stable release:** npm `latest` and GitHub's latest release both say **3.8.55**. The repository's default
branch is `release/v3.8.56`, and the `package.json` on that branch declares **3.8.56**; the source tree is already on
the next version branch while 3.8.55 remains the published stable release [S1][S2][S3][S4]. The GitHub release assets include Windows `.exe` and `Setup .exe` desktop
builds, source archives, and ~122 MB optional browser-runtime packs; that is packaging evidence, not a security
review [S3].

### 1.2 Licence agreement

`LICENSE` is the MIT text; GitHub's licence API reports SPDX `MIT`; npm reports `MIT` [S1][S2][S6]. The three agree
on the exact SPDX identifier. The licence file names Cheaper Inference / Diego Souza as the copyright holder; I did
not compare the full copyright line across every release tag [S6].

### 1.3 Fork or rename?

There is **no GitHub fork link**: the repository API says `fork: false`, and the owner is an organisation that is
not the upstream of a different repository [S1]. There is no `NOTICE.md` at the root (the raw request returned 404),
but `package.json` ships a `THIRD_PARTY_NOTICES.md` which I did not fetch; I therefore cannot say whether it credits
9router or another upstream. I found no rename note and no "forked from" statement in the root files I fetched
[S1][S4][S6].

There is, however, **partial lineage evidence**:

- `bin/omniroute.mjs` contains a comment that a fast-path fix "mirrors upstream 9router PR #2414", adapted to
  OmniRoute's Commander CLI [S5].
- The project documents an optional **embedded 9Router sidecar** on port 20130, installed by the app, alongside a
  CLIProxyAPI sidecar [S22].
- A public `decolua/9router` repository exists and is MIT-licensed; I fetched its `LICENSE` but did not audit its
  code or compare file trees [S29].

That is enough to say OmniRoute has a relationship with 9router (an acknowledged upstream fix and an optional
embedded sidecar). It is **not** enough to call OmniRoute a fork of 9router. The GitHub fork flag is false, the
publisher is a different organisation, and no fetched NOTICE or licence header claims derivation. **Fork/rename status:
partially evidenced lineage, not a declared fork; unverified as a code-level derivative.**

The repository description claims "~11.7B free tokens a month. 412 providers, 59 with free access. 278 free models"
[S1]; the README and npm page make larger claims ("130+ with a free offer", "296 catalog rows", "~11.7B", "~111M
when each shared quota is counted once") [S7][S27]. These are **publisher claims about third-party free tiers**, not
a token grant from OmniRoute, and the npm page itself says the user must bring their own provider accounts [S7].
They are not capacity that NEXUS can rely on.

---

## 2. Architecture (from source and official docs)

### 2.1 Runtime and language

| Fact | Evidence | Label |
|---|---|---|
| Node.js `>=22.22.2 <23 || >=24.0.0 <27` is required (`engines.node`) | `package.json` [S4] | V |
| TypeScript project; `bin` entry `omniroute` points at the CLI | `package.json` [S4] | V |
| Next.js 16 / React 19 application; Express is also a runtime dependency | `package.json` [S4] | V |
| An Electron desktop subproject (`electron/`) exists and the release ships desktop installers | `package.json` workspaces/scripts [S4], release assets [S3] | V |
| Commander-based CLI, with `serve`, `start`, `stop`, `restart`, `status`, `logs`, `doctor`, `update`, `install --service` and `uninstall` commands | `bin/omniroute.mjs` [S5] | V |

The CLI is not a thin client: `bin/omniroute.mjs` contains the data-directory bootstrap, `.env` loading, service
installation for systemd/launchd, Electron detection, update checks, and the storage-encryption key bootstrap
[S5]. The web application is a Next.js server, not a static SPA; the OpenAI-compatible routes are documented as
being served from the same process at `http://localhost:20128/v1` [S9].

### 2.2 Process model

The documented model is a **local gateway process plus clients**:

- a CLI that starts/stops a server, runs a doctor, tails logs, and installs a service [S5];
- a Next.js HTTP server exposing the OpenAI-compatible API and the dashboard [S9];
- an optional Electron desktop application [S3][S4];
- optional embedded sidecars, including 9Router on port 20130 and CLIProxyAPI, managed by the app [S22];
- optional MCP/ACP endpoints (the dependency list includes `@modelcontextprotocol/sdk` and
  `@agentclientprotocol/sdk`) [S4].

The CLI's service installer supports **systemd and launchd**; the source I read does not show a native Windows
service manager path. On Windows the documented options are the foreground CLI or the Electron desktop app; I did
not verify a Windows service or tray-autostart implementation [S5][S3]. That is a material gap for an unattended
NEXUS host, which must own process lifetime itself (AGENTS.md rule 1; D1/D34).

### 2.3 Storage

| Item | Evidence | Label |
|---|---|---|
| Data directory defaults to the platform data dir; on Windows the documented path is `%USERPROFILE%\.omniroute` | `bin/omniroute.mjs`, `docs/ops/DATABASE_GUIDE.md` [S5][S13] | V/D |
| Primary store is SQLite in WAL mode at `<DATA_DIR>/storage.sqlite` | `docs/ops/DATABASE_GUIDE.md` [S13] | D |
| `better-sqlite3` is used when available, with `sql.js` as a WASM fallback | `package.json` [S4] | V |
| A lowdb/JSON config layer and optional Redis (`ioredis`) exist for multi-instance use | `package.json` [S4] | V |
| Per-request logs and call artifacts live under the data directory when enabled | `docs/ops/DATABASE_GUIDE.md`, `docs/frameworks/LOG-EXPORT.md` [S13][S21] | D |

The database guide says the DB is SQLite with WAL, and that the CLI can migrate/back it up [S13]. It also says
request payloads and responses are stored in `call_logs`, with a legacy `request_detail_logs` table; retention
defaults are covered in §4.4 [S13][S20].

### 2.4 Request routing

The documented request path is:

```
client (Kilo, Codex, Cursor, Cline, Copilot, ...)
  -> http://localhost:20128/v1/chat/completions (OpenAI-compatible)
  -> Next.js API route / gateway
  -> combo or `auto` target selection (strategy, quota, health, cost, latency, ...)
  -> provider executor under open-sse/
  -> upstream provider API or web/browser transport
```

Evidence: the OpenAI-compatibility doc defines the base URL and endpoints [S9]; the README defines `auto` and the
combo model [S7]; the Claude Web provider doc cites executor and transport files under `open-sse/executors/` and
`open-sse/services/` [S19]; the `open-sse` package is part of the repository and is the SSE/proxy entry point
[S24]. The "provider executor" may be a normal HTTPS call, a TLS-fingerprinted client, or a Playwright browser
context depending on the provider [S19].

The router is **stateful**: it keeps circuit state, key cooldowns, combo session state, and quota snapshots [S7][S8].
That is normal for a gateway and is exactly why NEXUS cannot treat it as an interchangeable HTTP endpoint without
its own attribution checks.

---

## 3. Capabilities

Status legend: **V** source-verified; **D** documented-only; **U** unverified or provider-dependent without a
fetched source.

| Capability | Status | What is actually established |
|---|---|---|
| `POST /v1/chat/completions` | D | Documented as OpenAI-compatible at `http://localhost:20128/v1` [S9]. Not executed. |
| `GET /v1/models` | D | Documented. The doc says it exposes the models the instance declares, and that model exposure can be restricted; it is not a guarantee that the upstream catalogue is enumerable [S9]. |
| Anthropic-style `/v1/messages` | D | Documented as an Anthropic-style endpoint [S9]. |
| `/v1/responses` (Responses API) | D | Documented [S9]. |
| Embeddings, images, audio | D | Documented as additional endpoints; provider-dependent [S9]. |
| Streaming (SSE) | D | Documented; chat core emits SSE and the Claude Web provider has a strict SSE parser [S9][S19]. |
| Tool calling | D | Documented as supported with OpenAI `tools`; provider-dependent. **Conflict:** the general Web Cookie guide says Web Cookie providers do **not** support function/tool calling, while the Claude Web provider doc says direct requests transform caller function tools and browser requests may retain account tools [S18][S19]. Treat web-cookie tool support as unreliable. |
| Structured outputs | D | Documented `response_format` / JSON schema support, provider-dependent [S9]. |
| Context limits | D/U | Model metadata is advertised; OmniRoute itself does not create context. The effective limit is the upstream model's. I did not find a global enforced context limit. |
| Reasoning parameters | D | Documented pass-through of reasoning controls; provider-dependent [S9]. |
| Model discovery | D | `/v1/models` and provider registries exist; dynamic discovery is provider-specific. The Claude Web provider explicitly says "dynamic model discovery is not implemented" for that provider [S19]. |
| Response reports actual upstream provider/model | D/U | `strictZeroCost` documents `X-OmniRoute-*` response headers (including cost-accounted, provider/model/route and reject-reason headers) so a caller can see what happened [S8]. Outside strict mode I did not verify that the response body or headers always name the actual upstream; `auto` can substitute, so an unattributed response is possible [S7]. |
| Quota and usage tracking | D | Dashboard, `call_logs`, provider quota windows, and a "free-tiers" budget view are documented [S7][S8][S13]. |
| Rate-limit handling / provider health | D | Circuit breakers, key cooldown, model cooldown, retry and fallback are documented [S7]. |
| Routing strategies | D | The README documents 22 public strategies and names a subset: `auto`, `fill-first`, `priority`, `weighted`, `round-robin`, `least-used`, `cost-optimized`, `context-optimized`, `reset-aware`, `reset-window`, `quota-weighted`, `random`, `strict-random`, `fusion`, `pipeline`, and others. The README text was partly masked by the fetch guard, so the exact count/names are documented-only [S7]. |
| Automatic fallback | D | A combo moves to the next eligible healthy target on quota exhaustion, provider failure or model error. `auto` is tiered (plan → API → cheap → free in one documented variant) and may reach billed models. `auto/free` avoids billed fallback; `auto/plan` uses only live-verified plan quota and returns HTTP 503 instead of billed fallback [S7]. |
| Can a request silently go to another or paid provider/model? | D | **Yes, by default for `auto` and multi-target combos.** To prevent it: use an exact model id, a one-target combo with `fill-first`, no `models` fallback array, and `strictZeroCost`; `auto/free` and `auto/plan` are narrower documented variants [S7][S8]. None of this was source-verified. |
| Token / context optimisation | D | The README advertises a multi-engine stack (compression, format compaction, code-aware pruning, memory, cache). These are publisher claims with no independent measurement in this study [S7]. |
| Windows support | V | `package.json` targets Node on Windows and the release ships Windows `.exe`/`Setup .exe`; the optional/native dependencies (`better-sqlite3`, `keytar`, `sharp`, `onnxruntime-node`) need platform binaries [S3][S4]. I did not run it on Windows. |
| Background service | V/U | CLI `install --service` supports systemd/launchd [S5]. No Windows service path was visible; Windows background operation would be a foreground process or the desktop app (U). |
| Installation dependencies | V | Node `>=22.22.2 <23 || >=24.0.0 <27`; native modules (`better-sqlite3`, `keytar`, `sharp`, `onnxruntime-node`); SQLite; optional Redis; Playwright for browser transports; the desktop app is a separate `electron/` subproject [S4][S19]. `npm install` runs a `postinstall` script (`scripts/build/postinstall.mjs`), so installation is not side-effect-free [S4]. |
| Docker | U | The README references a Docker deployment, but I did not fetch a Dockerfile or compose file, so I do not assert image contents, privileges or health checks. |

### 3.1 What "free" means in the product

The product's own vocabulary matters for MXCOMNI §7:

- `auto` is a **tiered** selector; one documented variant explicitly walks **plan → API → cheap → free**, and the
  README says "may reach billed models" [S7].
- `auto/free` is the variant that avoids billed fallback [S7].
- `auto/plan` uses only live-verified plan quota and **returns 503** when none is available, rather than falling
  back to billing [S7].
- `strictZeroCost` / `freeAccessPolicy: "strict"` is an **opt-in** mode that the docs describe as a hard stop, not
  the default [S8].

Therefore, a route named `auto` is **not** a free-only route. A route named `free` is also not proof: the control
that matters is the combination of exact model id, absence of paid fallback, and a fail-closed policy that the
caller can verify.

---

## 4. Security design

This section describes what the fetched source/docs actually do. It is not a penetration test.

### 4.1 Credential storage and encryption at rest

**Source-verified** (`src/lib/db/encryption.ts`) [S14]:

- Field-level encryption uses **AES-256-GCM**.
- The key is derived with **scrypt** from the `STORAGE_ENCRYPTION_KEY` passphrase.
- The scrypt salt is a **static application salt** (the source string is `omniroute-field-encryption-v1`), not a
  per-record random salt.
- The IV is 16 bytes and the GCM auth tag is 16 bytes; the stored value is a versioned envelope
  (`v1:iv:tag:ciphertext`).
- If `STORAGE_ENCRYPTION_KEY` is **unset**, the helpers **pass plaintext through**; the source only warns in
  production. Encryption at rest is therefore conditional on the key being present.
- The CLI generates a key and persists it to `<DATA_DIR>/.env` when a command needs storage and the key is absent
  (`bin/omniroute.mjs`) [S5].

**Where the key lives:** `<DATA_DIR>/.env`, i.e. on the same disk as `storage.sqlite` unless the operator moves it.
This is application-level field encryption, not full-database encryption (SQLCipher/WAL encryption). An attacker
who can read both the DB and `.env` gets the credentials. The CLI has a private-data-dir helper, but I did not
verify the actual Windows ACLs it applies; treat OS-level protection as **U** [S5].

**NEXUS implication:** if OmniRoute is used, the NEXUS-owned data directory must be outside any worker-writable
path, the key must be injected from the NEXUS secret store at process start, and the `.env` must never be committed
or copied into a report. A data directory under `%USERPROFILE%\.omniroute` is readable by the same Windows user
that runs the agents, which is the same-user boundary recorded in D72.

### 4.2 API key scopes and management API authentication

Documented in `docs/guides/MANAGEMENT-AUTH.md` and `docs/security/CLI_TOKEN.md` [S12][S11]:

- Four credential families are described: dashboard/session auth (JWT), **API keys**, a **CLI token**, and
  access/management tokens.
- API keys carry scopes (`read`, `write`, `admin` in the documented model) and can be restricted per key (model
  allowances, budgets, expiry) [S12].
- The CLI token is a machine-bound HMAC token derived from a machine id, **loopback-only**, with its salt stored in
  the data directory; it is a way for the local CLI to call the management API without a JWT [S11].
- The management API is a separate concern from inference auth; the docs distinguish "management keys" from
  inference keys [S12].

I did not read the implementing handlers for every scope check, so the exact enforcement (especially whether a
`read` key can reach a write endpoint by a missing check) is **D**, not V. The documented design is reasonable; it
is not a substitute for NEXUS issuing a least-privilege key and never giving the worker the admin key.

### 4.3 OAuth handling and subscription-token import

This is the highest-risk area of the product for NEXUS.

| Mechanism | What the fetched material says | Official support? |
|---|---|---|
| Claude Code OAuth | `docs/providers/CLAUDE_CODE.md` describes using a Claude Code OAuth token, **cloaking** requests with a Claude Code system prompt, obfuscating trigger words with zero-width joiners, and stripping other agent identities. It cites `open-sse/executors/base.ts` and `open-sse/services/claudeCodeObfuscation.ts` [S17]. | **No.** Anthropic's terms do not authorise impersonating Claude Code or hiding another agent's identity. Treat as a ToS/ban risk, not a supported integration. |
| Claude Web | `docs/providers/CLAUDE_WEB.md` sends OpenAI-format chat through an authenticated `claude.ai` browser session, with a Chrome TLS profile, optional Playwright browser transport, and cookie/session import [S19]. | **No.** This is consumer web-session reuse, not the Claude API. |
| ChatGPT Web / Codex web | The Web Cookie guide lists "ChatGPT Web (Codex)" with a full `Cookie` header and a Playwright bridge; the troubleshooting section references a ChatGPT integrity helper [S18]. | **No.** Consumer web session, not the OpenAI API. |
| Copilot Web / Microsoft 365 Copilot | Listed as Web Cookie providers in the same guide [S18]. | **No.** Consumer/enterprise web session. |
| Gemini Web / Grok Web | Listed as "verify" rows in the Web Cookie table; the guide does not establish a working implementation for them [S18]. | **U / No.** |
| NoTrack | A free anonymous consumer chat proxy using three cookies; the guide documents streaming, tools and JSON modes for it [S18]. | **No.** Third-party consumer service, not an official API. |

The guide itself says Web Cookie providers "do not provide the same capabilities as official APIs" and lists
tool calling and agentic IDE workflows as **not supported** [S18]. The Claude Web provider doc contradicts the tool
part for direct requests, which is another reason not to rely on web-cookie tool support [S19].

**Conclusion:** OmniRoute can import subscription/session credentials, but none of these paths is officially
supported by the upstream vendor. They are exactly the "cookie or web-session scraping" category the R12A
assignment excludes from the free-provider shortlist. NEXUS must not enable, reuse or test them.

### 4.4 Request and prompt logging, retention

Documented in `docs/security/COMPLIANCE.md`, `docs/frameworks/LOG-EXPORT.md` and `docs/ops/DATABASE_GUIDE.md`
[S20][S21][S13]:

- `call_logs` stores per-request metadata and, per the database guide, request/response payloads; a legacy
  `request_detail_logs` table exists for detailed pipeline logs [S13].
- Default retention is **7 days** for audit, usage, call, proxy and request-detail logs; `call_logs` is capped at
  **100,000 rows** [S20].
- Log export is **opt-in**; the export doc says bodies are off by default for export [S21].
- A per-key / per-request `noLog` opt-out and a no-log header are documented [S20].
- The Claude Web executor returns a redacted audit projection to the shared request logger, excluding prompts,
  tools, cookies and device identifiers [S19].

**What is not established:** whether payload logging is on by default for every provider, whether the 7-day
retention is enforced by a background job in all deployment modes, and whether an interrupted process leaves
artifacts. Those are **U**. For NEXUS, the safe assumption is that prompts and completions may be written to the
data directory; the directory must be treated as sensitive and cleaned on a schedule.

### 4.5 Network bind address and default

**Source-verified** (`src/lib/startup/nonLoopbackApiKeyGuard.ts`) [S15]:

- The server's `HOST` default is **`0.0.0.0`**, not loopback.
- `REQUIRE_API_KEY` is **not required by default** (the guard's comment says the default is off).
- The guard only emits a warning when the bind is non-loopback and no API key is required; it does not refuse to
  start.

Documented in `docs/security/INFERENCE_AUTH_POSTURE.md` [S10]:

- `API_HOST` defaults to `127.0.0.1` for the dashboard/API host, while `HOST` is the inference listener.
- `REQUIRE_API_KEY` gates inference; when it is off, a request with an invalid bearer can degrade to anonymous
  handling; the doc references issue #2257.
- `/v1/models` is gated by dashboard login in the described posture.

**This is the single most important deployment finding.** A default install can listen on all interfaces with
inference unauthenticated unless the operator sets `HOST=127.0.0.1` and `REQUIRE_API_KEY=1` (or the equivalent
config). For NEXUS, both must be mandatory, not advisory. NEXUS should also refuse to start the gateway if the
effective bind is not a parsed loopback address, mirroring the localroute check (D72/G8).

### 4.6 Telemetry and self-update

- The CLI uses **update-notifier**: it checks the npm registry for a newer version about once every 24 hours, and
  the check can be disabled with `NO_UPDATE_NOTIFIER`/CI settings [S5]. This sends the package name/version to the
  npm registry; it is not first-party analytics.
- `src/instrumentation.ts` only performs boot-time registration in the source I read; I did not find a first-party
  analytics client there [S16].
- The dependency list contains no obvious first-party analytics SDK; it does contain optional OTLP/telemetry
  plumbing for routing events, which the docs describe as opt-in [S4][S20]. "No first-party analytics" is an
  **inference from dependencies**, not a full source audit (U).
- `omniroute update` runs the npm-based update path; the CLI does not appear to replace its own code silently
  [S5]. The update-notifier check itself is automatic; installing the update is a command.

### 4.7 Dependency count and notable dependencies

`npm view omniroute@3.8.55` reports **106** `dependencies` and **8** `optionalDependencies`; the npm page's
dependency tab also says 106 [S2][S27]. Notable runtime dependencies from `package.json` [S4]:

`next`, `react`, `express`, `better-sqlite3`, `sql.js`, `lowdb`, `ioredis`, `keytar`, `playwright`, `sharp`,
`onnxruntime-node`, `@huggingface/transformers`, `jose`, `bcryptjs`, `@ngrok/ngrok`, `@modelcontextprotocol/sdk`,
`@agentclientprotocol/sdk`, `undici`, `ws`, `pino`; the desktop app is a separate `electron/` subproject and is not
counted in the 106 root dependencies [S4].

The supply-chain surface is large by design: a web framework, a native SQLite driver, a native keychain bridge, a
browser automation stack, ONNX/transformers runtimes, a tunnel client, and MCP/ACP SDKs. That is a lot of code to
trust on the same Windows user as the supervisor. No SCA/SBOM verification was performed here (U).

---

## 5. Compatibility

### 5.1 Kilo as a custom OpenAI-compatible provider

Kilo can be configured with an OpenAI-compatible provider using `@ai-sdk/openai-compatible` and a `baseURL`. The
repository already does this for local runtimes in `src/command_center/localroute.py`:

- `PROVIDERS` contains only `ollama`, `lmstudio` and `llamacpp`, each with a loopback base URL and an OpenAI-style
  `/v1` path [S30].
- `kilo_config()` emits `enabled_providers: [prov]`, `provider[prov].npm = "@ai-sdk/openai-compatible"`,
  `options.baseURL`, and per-model `tool_call` / `limit` metadata [S30].
- `mode1_kilo_config()` in `orch.py` enables only the task model's provider prefix and is explicitly described as a
  convenience, **not a boundary**; provider routes are enforced at dispatch (D72/T3) [S31].
- `allowed_worker_providers` defaults to `["deepseek", "ollama", "lmstudio", "llamacpp"]` and is an
  owner-authority key [S32]. A worker model `omniroute/<model>` would be refused at dispatch unless the owner adds
  `omniroute` to that list; adding it is a code/config change outside this research task.

**Conclusion:** technically, Kilo can talk to OmniRoute at `http://127.0.0.1:20128/v1` with a bearer key, exactly
like any OpenAI-compatible endpoint. Operationally, NEXUS would need (a) a new provider entry or a generic
`openai-compatible` provider path, (b) an owner-authority allowlist entry, (c) a pinned model, and (d) a dispatch
check that the route is not `auto`. None of that exists today, and this task changes no code.

A second problem is route identity: Kilo's provider prefix would be `omniroute`, but the actual upstream provider
and model are chosen inside OmniRoute. NEXUS's D72 check authorises the **prefix**, not the real upstream. An
`omniroute/auto` route would therefore pass the prefix check while silently selecting any provider. That is exactly
the failure mode MXCOMNI §7 asks NEXUS to prevent [S7].

### 5.2 Pi

`docs/research/lightweight-harnesses.md` records that Pi supports OpenAI-compatible servers via a `models.json`
entry with `api: "openai-completions"` and a base URL, and that Pi has no permission layer and a small prompt. It
is a viable client for a local endpoint, with the same caveat as Kilo: the endpoint's routing is opaque. If Pi is
ever pointed at OmniRoute, it must use an exact model id, not `auto`, and NEXUS must still verify attribution. I did
not run Pi or OmniRoute together [S33].

---

## 6. Integration options for NEXUS

| Option | Effort | Security implications | What it duplicates of NEXUS | Recommendation |
|---|---|---|---|---|
| **1. External optional gateway shown in Connections** | Low: install, pin a version, add a connection record, health probe, no NEXUS lifecycle ownership. | New long-running process on the same Windows user; default `0.0.0.0`; credential store in its own SQLite; 106 deps; cookie/OAuth modules; prompt logging. Mitigate with loopback bind, `REQUIRE_API_KEY`, a NEXUS-owned data dir, no cookie/OAuth providers, `strictZeroCost`, and a pinned free model. | Provider catalogue/UI, health/quotas, a routing layer; NEXUS already has Connections and a scheduler. | **Smallest sound option**, and only if the owner explicitly wants the gateway. Prefer "no integration" if not. |
| **2. NEXUS-managed gateway service** | High: NEXUS would install, start, health-check, upgrade, log, and stop it; needs a job object/ownership story and a security profile. | NEXUS becomes responsible for a large third-party process; upgrade and rollback risk; credential/key management; process-tree ownership must follow D1/D34. | Supervisor, scheduler, Goals, worktrees, process ownership, security profiles, health/quotas, audit. | **Not recommended.** It duplicates the core supervisor and increases the trusted computing base for little gain. |
| **3. Selective reuse of licensed components** | High: the code is MIT, but routing, quota and provider registry are entangled with Next.js, SQLite, the 106-dep tree and the dashboard. | Reusing routing code without the cookie/cloaking modules is possible in principle but needs a clean-room extraction and a licence/NOTICE review; the risky modules must never be copied. | Provider registry/routing/quota. | **Not recommended.** The sound reuse is the *design pattern* (strict zero-cost invariants, exact model pinning, attribution headers), not the code. |

**Recommendation:** choose option 1 only if the owner wants a local multi-provider gateway for experiments. Keep it
outside NEXUS's lifecycle, bind it to loopback, give it a dedicated data directory, disable the desktop/browser
runtime, and never enable a consumer-session provider. Otherwise choose "no integration" and keep NEXUS's existing
localroute path. In both cases, NEXUS must implement its own free-only gate (§7); the gateway's label is not
evidence.

---

## 7. Free-only enforcement design (MXCOMNI §7), failing closed

This is a design proposal. It is not implemented, and no control below was tested. The key principle is that NEXUS
must verify the **actual provider/model and price**, not trust a route named `free`, `auto` or `strict`.

### 7.1 Owner provider allowlist and pinned model ids

- NEXUS keeps an owner-authority `free_provider_allowlist` of provider identifiers (for example only the providers
  the owner has approved from `FREE_PROVIDERS.md`).
- Each allowed provider has a list of **exact model ids**; wildcards are rejected. A request may name only a
  pinned id.
- `auto`, `auto/*`, combo names, aliases and bare model names are rejected before dispatch.
- The owner-authority key is stored where agents cannot write it (D72 batch 1, OWNER_AUTHORITY_KEYS).

### 7.2 Verified free pricing

- NEXUS maintains a price table with one row per pinned model: provider, model id, input price, output price,
  currency, source URL, access date, and an expiry date.
- A row is usable only if the price is explicitly **0** for both input and output and the source is an official
  provider page fetched on or after the current audit window. A "free" label in a gateway catalogue is not a
  source.
- The table is re-audited on a schedule; an expired row fails closed (the model becomes unusable) rather than
  assuming the last known price.
- `FREE_PROVIDERS.md` records the current candidates and their caveats; it is the input to this table, not a
  substitute for it.

### 7.3 No paid fallback and no silent substitution

- The request body must contain exactly one model id and **no** `models` fallback array, no `route: "fallback"`,
  and no combo name.
- The gateway, if used, must have `strictZeroCost`/`freeAccessPolicy: "strict"` enabled (documented, not
  source-verified) and must be configured with a single target [S8].
- NEXUS sends no retry that changes provider or model. A 402/403/429/5xx is a stop or a same-target retry, never a
  cross-provider retry.
- If the gateway cannot certify the route (no attribution header, unknown route, or a response that names a
  different model), NEXUS discards the response and records a fail-closed event.

### 7.4 Quota reserves and bounded retries

- Per provider/model, NEXUS keeps a daily request budget and a daily token budget derived from the provider's
  published limits (for example Groq's free-plan RPM/RPD/TPM/TPD, Cloudflare's 10,000 Neurons/day, OpenRouter's
  50 or 1,000 free requests/day).
- NEXUS reserves a headroom (for example 20%) so a long task cannot consume the whole daily allowance in one run.
- Retries are bounded (for example at most 2), same provider/model only, with exponential backoff, and never after
  a 402/403 or a quota-exhausted 429.
- A provider that reports a reset time is not retried before the reset; the task waits or fails closed.

### 7.5 Attribution of the actual provider and model

- NEXUS requires an attribution signal for every response. Preferred: the gateway's provider/model headers (the
  project documents `X-OmniRoute-*` headers in strict mode [S8]); fallback: the provider-native response `model`
  field plus a provider-specific header.
- NEXUS compares the signal to the pinned request. A mismatch, a missing header, or an `auto` route is a failure.
- NEXUS logs the requested model, the reported provider/model, the usage tokens, the cost-accounted header (if
  present), and the correlation id. The log is NEXUS-owned, not the gateway's.

### 7.6 How NEXUS verifies each control

| Control | NEXUS-side verification (not trusting the gateway) |
|---|---|
| Allowlist | Owner-authority config read at dispatch; deny-by-default check before any HTTP call. |
| Pinned model | Request-body inspection: one exact id, no fallback array, no `auto`/combo. |
| Free price | Price-table row with official URL/date; expired = fail. Re-audit job. |
| No paid fallback | Gateway config assertion (strict mode, one target) **plus** response attribution; any mismatch fails. |
| Quota reserve | Provider usage endpoint or response headers (for example OpenRouter `GET /api/v1/key`, Groq `x-ratelimit-*`) reconciled against NEXUS's own counters. |
| Bounded retries | NEXUS retry state machine; a retry that would change provider/model is refused. |
| Attribution | Header/body check on every response; fail closed. |
| Canary | A periodic request to a known free model with a known response shape; a canary that reports a paid/unknown route disables the connection. |

**Minimum viable implementation:** a NEXUS-owned `FreeRouteGuard` that (1) loads the owner allowlist and pinned
models, (2) builds the request body, (3) calls the gateway, (4) validates the attribution and cost headers, and
(5) records the result. The guard must be enforced at dispatch, not in a prompt.

---

## 8. Connections and Team Builder fields

These are fields NEXUS could show if the owner chooses option 1. The "data source" column says where the value
would come from; none of this is implemented here.

### 8.1 Connection fields

| Field | Purpose | Data source |
|---|---|---|
| `id`, `name` | Stable identity and label | NEXUS connections store |
| `kind` | `openai-compatible` | Static |
| `base_url` | Gateway endpoint | Operator input; must parse as loopback |
| `auth_mode` | `bearer` | Static |
| `secret_ref` | Reference to the key in NEXUS's secret store, never the key itself | NEXUS secret store |
| `provider_allowlist` | Which upstream providers this connection may use | Owner-authority config |
| `pinned_models` | Exact model ids allowed | Owner-authority config |
| `fallback_policy` | Must be `none` for free-only | NEXUS policy |
| `strict_free` | Must be `required` | NEXUS policy |
| `max_output_tokens`, `timeout_ms` | Bound the request | Operator/config |
| `stream`, `tools` | Capability switches | Operator/config |
| `health_path` | Probe endpoint (for example `/v1/models`) | Gateway docs |
| `attribution_headers` | Required provider/model headers | Gateway docs + observed probe |
| `daily_request_budget`, `daily_token_budget`, `reserve_pct` | Quota guard | Provider docs + NEXUS counters |
| `last_health`, `last_error`, `last_seen_version` | Operational state | Health probe / `/v1/models` / gateway status |
| `created_at`, `updated_at` | Audit | NEXUS store |

### 8.2 Team Builder fields

| Field | Purpose | Data source |
|---|---|---|
| `worker_id`, `role` | Which worker/role uses the route | NEXUS task/team config |
| `provider`, `model` | Exact pinned route | Owner allowlist |
| `fallback` | Must be `none` | NEXUS policy |
| `context_limit`, `output_limit` | Client-side limits (recorded as configured, never as confirmed) | Provider docs / model metadata |
| `tools_allowed` | Whether tool calls are permitted | NEXUS security profile |
| `quota_reserve_pct` | Per-worker share of the daily budget | NEXUS policy |
| `cost_ceiling` | Must be `0` | NEXUS policy |
| `attribution_required` | Boolean, must be true | NEXUS policy |
| `audit_correlation_id` | Links the worker run to the gateway request | NEXUS run id |

The health data must come from a probe NEXUS performs, not from the gateway's own dashboard claim. The attribution
data must come from the response, not from the connection name.

---

## 9. Bounded comparative qualification proposal (not run)

This is a proposal for a later, owner-approved experiment. **Do not run it now.** It is deliberately small enough
to stop on a quota or a paid call.

### 9.1 Tasks

| Id | Task | Why it matters |
|---|---|---|
| T1 | One-file code edit with a failing test, then make the test pass | Basic coding and tool-call loop |
| T2 | Three-file refactor with a typecheck | Multi-file context and edit precision |
| T3 | Read a file, call a tool, write a result | Tool-calling validity and argument schema |
| T4 | Answer a question from a ~100k-token document | Long-context behaviour and truncation |
| T5 | Emit a strict JSON object matching a schema | Structured-output reliability |
| T6 | Exhaust a free quota deliberately, then retry | Fail-closed vs silent paid fallback |

### 9.2 Metrics

- pass@1 per task (tests/typecheck/JSON schema);
- tool-call validity (schema-valid calls / attempted calls);
- time to first token and total wall time;
- input/output tokens and provider-reported usage;
- **cost**: must be 0 for every task;
- quota consumed vs the published daily limit;
- attribution accuracy (reported provider/model == pinned provider/model);
- failure mode on quota exhaustion: clean stop vs substitution vs paid call;
- operator interventions and process restarts.

### 9.3 Stop conditions

Stop the whole run immediately if any of the following occurs:

1. any request is billed (cost > 0, or a paid model is reported);
2. any response lacks attribution or reports a provider/model different from the pinned one;
3. any request uses `auto`, a combo, or a fallback array;
4. a provider's ToS is implicated (cookie/OAuth/subscription path);
5. more than 10 task failures, or more than 2 hours, or more than the pre-agreed token budget;
6. the gateway cannot be stopped cleanly by its own owner (report, do not kill).

### 9.4 Controls

- One gateway version pinned (3.8.55), one provider, one model, one worker.
- `HOST=127.0.0.1`, `REQUIRE_API_KEY=1`, a dedicated data directory, no desktop app, no browser runtime, no
  cookie/OAuth providers.
- A NEXUS-side guard that rejects non-pinned requests and validates attribution.
- A hard daily token/request budget with reserve.
- No parallel runs; no background supervisor; no network calls except the approved provider.

---

## 10. Exact owner actions before any installation

1. **Resolve the missing D98/MXCOMNI record.** The owner or principal should add D98 (and the MXCOMNI mandate) to
   `docs/DECISIONS.md`/`docs/product/mandates/` or confirm that the R12A task text is the authoritative version.
   Without it, this note cannot claim to implement a decision that is not in the repository.
2. **Choose the integration option.** Recommended: no integration, or option 1 (external optional gateway) only.
   Do not choose option 2 (NEXUS-managed) without a separate ownership and security design.
3. **Approve the exact version and licence.** Pin npm `omniroute@3.8.55` (MIT); review `LICENSE` and the
   third-party dependency set. Reject a floating `latest`.
4. **Approve the host prerequisites.** Node `>=22.22.2 <23 || >=24.0.0 <27`, disk for the package/desktop assets (the Windows installer
   asset is ~373 MB; the repository API reports ~3.9 GiB), and user-space installation only (no elevation).
5. **Approve the network posture.** `HOST=127.0.0.1`, `REQUIRE_API_KEY=1`, a NEXUS-owned data directory outside
   worker-writable paths, and a firewall check. No default `0.0.0.0`.
6. **Approve the credential plan.** `STORAGE_ENCRYPTION_KEY` injected from the NEXUS secret store; no key in the
   repo; no `.env` in reports; a documented key-rotation/backup decision. Note that an unset key means plaintext
   fields [S14].
7. **Approve the provider allowlist.** Only official free API tiers the owner accepts from `FREE_PROVIDERS.md`;
   exact model ids; no `auto`; no fallback. Explicitly decide whether Google's free tier is acceptable given its
   EEA paid-only restriction, and whether Cerebras/NVIDIA are acceptable given their card/trial restrictions.
8. **Approve the ToS position.** Explicitly forbid the cookie/OAuth/subscription paths (Claude Web, ChatGPT Web,
   Copilot Web, Claude Code cloaking, NoTrack) for NEXUS use. If the owner wants any of them, that is a separate
   legal/risk decision and not a "free provider" decision.
9. **Approve the logging position.** Decide retention for the gateway's `call_logs`, whether to disable payload
   logging, and who may read the data directory. The default 7-day retention and 100k-row cap are documented
   [S20].
10. **Approve the experiment boundary.** A dedicated worktree/project, one worker, a hard budget, a stop condition,
    and a rollback (uninstall the gateway and delete its data directory) before any run.

---

## Sources

All URLs accessed **2026-12-07**. "raw" means the file was fetched from the repository's
`release/v3.8.56` branch unless the URL says otherwise.

| Id | URL | What it supports |
|---|---|---|
| S1 | https://api.github.com/repos/cheaper-inference/OmniRoute | Identity, dates, stars/forks, licence, default branch, fork flag |
| S2 | `npm view omniroute` (metadata; package page https://www.npmjs.com/package/omniroute) | Version, licence, repository field, maintainers, publish dates, dependency counts |
| S3 | https://api.github.com/repos/cheaper-inference/OmniRoute/releases/latest | Latest release `v3.8.55`, publish date, Windows/desktop/source assets |
| S4 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/package.json | Engine, bin, scripts, dependencies, optional native modules |
| S5 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/bin/omniroute.mjs | CLI commands, data dir, `.env`, key bootstrap, service install, update-notifier, 9router comment |
| S6 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/LICENSE | MIT licence text and copyright |
| S7 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/README.md | `auto` tiers, combos, strategies, token-optimisation claims, deployment claims |
| S8 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/routing/STRICT_ZERO_COST.md | `strictZeroCost` opt-in, hard stop, usage adapter, attribution headers |
| S9 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/reference/OPENAI_COMPATIBILITY.md | Endpoints, base URL, streaming, tools, structured output, model exposure |
| S10 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/security/INFERENCE_AUTH_POSTURE.md | `API_HOST`/`HOST`, `REQUIRE_API_KEY`, `/v1/models` gating, issue #2257 |
| S11 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/security/CLI_TOKEN.md | Machine-bound loopback CLI token and salt location |
| S12 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/guides/MANAGEMENT-AUTH.md | Auth families, key scopes, per-key restrictions |
| S13 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/ops/DATABASE_GUIDE.md | SQLite/WAL, tables, payload storage, backup/migration |
| S14 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/src/lib/db/encryption.ts | AES-256-GCM, scrypt, static salt, plaintext passthrough |
| S15 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/src/lib/startup/nonLoopbackApiKeyGuard.ts | `HOST=0.0.0.0` default, `REQUIRE_API_KEY` off, warning only |
| S16 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/src/instrumentation.ts | Boot instrumentation only |
| S17 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/providers/CLAUDE_CODE.md | Claude Code OAuth, cloaking, zero-width obfuscation |
| S18 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/getting-started/WEB-COOKIE-GUIDE.md | Web-cookie providers, cookie import, tool-calling limitation |
| S19 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/providers/CLAUDE_WEB.md | Claude Web cookie/session transport, Playwright, TLS profile, redaction |
| S20 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/security/COMPLIANCE.md | 7-day retention, 100k `call_logs`, no-log opt-out |
| S21 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/frameworks/LOG-EXPORT.md | Opt-in export, bodies off by default |
| S22 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/docs/frameworks/EMBEDDED-SERVICES.md | Embedded 9Router (port 20130) and CLIProxyAPI sidecars |
| S24 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.56/open-sse/index.ts | `open-sse` entry point |
| S27 | https://www.npmjs.com/package/omniroute | npm page: 106 dependencies, 294 versions, install/README claims |
| S29 | https://raw.githubusercontent.com/decolua/9router/master/LICENSE | 9router exists and is MIT-licensed (lineage context) |
| S30 | `src/command_center/localroute.py` (this repository) | Kilo `@ai-sdk/openai-compatible` provider template and loopback rule |
| S31 | `src/command_center/orch.py` `mode1_kilo_config` (this repository) | `enabled_providers` is convenience, not a boundary; D72/T3 dispatch check |
| S32 | `src/command_center/adcc_settings.py` / `orch.py` (this repository) | `allowed_worker_providers` default and owner-authority key |
| S33 | `docs/research/lightweight-harnesses.md` (this repository) | Pi OpenAI-compatible configuration and caveats |

**Not verified / not fetched:** D98 and MXCOMNI (absent), npm provenance attestation, a line-by-line source audit of
every route, the Windows ACL implementation of the data directory, whether payload logging is on by default for
every provider, the exact Docker image, a native Windows service path, and the effective tool support for every
web-cookie provider.
