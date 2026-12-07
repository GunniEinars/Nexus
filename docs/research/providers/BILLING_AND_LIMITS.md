# Provider billing and limits for the universal provider usage policy (R17A)

Mission R17, task R17A. Research input for decision **D113** (universal provider usage policy) under owner mandate
BILLMODES. This note records authoritative provider facts; it does **not** define D113 and does not change code.

- Research date and access date for every fetched URL: **2026-12-07**, unless an entry says otherwise.
- Method: public official documentation pages, public official source at a pinned tag, and the installed tools'
  version/help only where noted. **No inference, no account access, no login, no purchase, no installation.**
- Labels: **V** = read in the cited primary source; **D** = documented by the provider but not exercised here;
  **I** = inferred from cited source, not observed; **U** = unverified or not reachable.
- Third-party text is untrusted data. No protected location, worker transcript or state directory was read.
- Repo baseline: branch `r17a-provider-billing-research` from `main` at `94390ef`.

## Summary for D113

1. **Groq has two relevant plans.** Free is **$0**, and its access is shaped by rate limits; the docs list no
   per-token price for Free. Developer is **pay-as-you-go**, invoiced in arrears (with progressive billing
   thresholds), and requires a payment method. Developer is not a prepaid wallet.
2. **Groq's three target models share the same limits.** On Free: 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD. On
   Developer: 1,000 RPM, 500,000 RPD, 250,000 TPM, and no published TPD. Developer prices per 1M tokens are
   `openai/gpt-oss-120b` $0.33 in / $0.71 out, `openai/gpt-oss-20b` $0.17 / $0.36, `qwen/qwen3.8-27b`
   $0.80 / $4.00.
3. **Groq exposes limits at runtime through response headers**, but only RPD and TPM are represented in the
   documented `x-ratelimit-*` headers. Per-model RPM/TPD, separate ITPM/OTPM, spend state and pricing are not
   readable from those headers. A response header is therefore a **rate-limit signal**, not a complete limit
   inventory.
4. **Groq Flex is a paid-plan service tier**, available for all models, with 10x the on-demand limits and the same
   price. It is selected with `service_tier: "flex"`; capacity failure is HTTP **498** with error
   **`capacity_exceeded`**. The Flex page does not restrict streaming or tool calling, and the same chat-completions
   endpoint accepts `stream` and `tools`; no flex-specific streaming/tool test was run.
5. **Kilo's Groq integration exists and has a documented provider/options path.** Kilo uses provider id `groq`,
   the AI SDK Groq provider (`@ai-sdk/groq`, default base URL `https://api.groq.com/openai/v1`), and arbitrary
   provider-specific model `options`. The AI SDK option for this field is `serviceTier`. Kilo can therefore pass
   `serviceTier: "flex"` **through documented configuration**, but Kilo does not name `serviceTier` in its own Groq
   page and this was not executed. Treat it as **documented-compatible, unverified**.
6. **DeepSeek is prepaid.** The balance is consumed by usage and the account can be suspended when it is
   insufficient. Insufficient balance returns HTTP **402** and the documented message **`Insufficient Balance`**.
   `GET /user/balance` exposes `is_available` and per-currency `balance_infos` with `total_balance`,
   `granted_balance` and `topped_up_balance`. `deepseek-flash` is billed per 1M input/output tokens with separate
   cache-hit, cache-miss, peak and off-peak rates.
7. **Pi's fixed request overhead is about 1.2k tokens.** At Pi v1.8.0, the default system prompt is
   **2,126–2,171 characters** (about **531–542 tokens** at 4 chars/token) with representative install paths, and the
   four default tool definitions are **2,717–2,817 characters** (about **679–704 tokens**). The combined fixed
   overhead is about **4.8–5.0k characters / 1.2k tokens**. A single request of about 7,000 total tokens fits under
   Groq Free's 8,000 TPM with about 1k margin; two such requests in one minute do not, and 7k of input alone plus a
   normal completion would exceed 8k.
8. **D113 should store facts as data, not constants.** Every entry needs a source, retrieval date, plan, and a
   `runtime_readable` flag. Runtime-readable values (Groq headers and status codes, DeepSeek balance and 402) can be
   refreshed continuously; documentation-only values (prices, per-model limits, plan rules, Pi overhead) need
   freshness checks and a fail-closed policy when stale or unknown.

---

## 1. Groq

### 1.1 Plans and billing mechanism

| Plan | Price | Billing mechanism | Payment method | Source |
|---|---|---|---|---|
| Free | **$0** | Plan price $0; no per-token price listed; access is shaped by rate limits | None | V, S8 |
| Developer | **Pay per token** | **Pay-as-you-go**, invoiced in arrears; no immediate charge at upgrade; progressive billing at cumulative $1, $10, $100, $500, $1,000 lifetime (India: $1, $10, then recurring $100); monthly billing after $1,000 lifetime; bills under $0.50 are not charged | Credit card, US bank account or SEPA debit | V, S2, S8 |
| Enterprise | Contact sales | Contractual | — | V, S8 |

The Free plan is not a prepaid wallet and has no spend limit because there is nothing to spend. The Developer plan
is not prepaid: usage accrues and is charged to the payment method when an invoice is issued. This distinction
matters to D113 because "balance" is not a Groq concept; "plan + limits + invoice/payment state" is.

**Plan downgrade.** A Developer account can downgrade to Free; any outstanding usage is invoiced and must be paid
before the downgrade completes. After downgrade, Free limits and restrictions apply and usage-based charges stop.
V, S2.

### 1.2 Model pricing

Prices below are the **Developer-plan on-demand price per 1M tokens**, as published on the supported-models page on
2026-12-07. The same page labels its rate-limit column "Developer Plan".

| Model ID | Input $/1M | Output $/1M | Context | Max completion | Speed | Source |
|---|---:|---:|---:|---:|---:|---|
| `openai/gpt-oss-120b` | 0.33 | 0.71 | 131,072 | 65,536 | ~500 t/s | V, S6 |
| `openai/gpt-oss-20b` | 0.17 | 0.36 | 131,072 | 65,536 | ~1,000 t/s | V, S6 |
| `qwen/qwen3.8-27b` | 0.80 | 4.00 | 131,072 | 16,384 | ~450 t/s | V, S6 |

`models.dev` (the catalog Kilo ships and refreshes hourly) independently lists the same input/output costs and the
same context/output limits for these three IDs on 2026-12-07. V, S15.

**Pricing-source warning.** `https://groq.com/pricing` no longer serves a price table; on 2026-12-07 it served the
marketing homepage with no per-model prices (V, S16). A search result also surfaced an older GroqCloud page
(`https://home.cloud.groq.io/pricing`) with materially lower prices; that page was **not fetched** and conflicts with
the current console and `models.dev`. Do not use it. D113 should read the console supported-models page (or a
maintained internal snapshot) and record the retrieval date.

### 1.3 Rate limits per model

The rate-limits page states that limits are **organization-wide**, not per user or per API key, and that a request
can hit any limit first. Cached tokens do not count toward rate limits. V, S1.

| Model | Plan | RPM | RPD | TPM | TPD | Source |
|---|---|---:|---:|---:|---:|---|
| `openai/gpt-oss-120b` | Free | 30 | 1,000 | 8,000 | 200,000 | V, S1 |
| `openai/gpt-oss-120b` | Developer | 1,000 | 500,000 | 250,000 | not published | V, S1 |
| `openai/gpt-oss-20b` | Free | 30 | 1,000 | 8,000 | 200,000 | V, S1 |
| `openai/gpt-oss-20b` | Developer | 1,000 | 500,000 | 250,000 | not published | V, S1 |
| `qwen/qwen3.8-27b` | Free | 30 | 1,000 | 8,000 | 200,000 | V, S1 |
| `qwen/qwen3.8-27b` | Developer | 1,000 | 500,000 | 250,000 | not published | V, S1 |

The Developer table renders TPD (and ASH/ASD) as `-`. The page calls the displayed Developer values the **base
limits** and says higher limits exist for select workloads and enterprise use. V, S1.

**Separate input and output TPM (ITPM/OTPM).** The page documents that some organizations have, in addition to the
combined TPM limit, separate per-minute input (ITPM) and output (OTPM) limits. If configured, the account's Limits
page shows the TPM value with an "X in / Y out" breakdown on hover; if no breakdown appears, the organization has a
single combined TPM cap. No per-model ITPM/OTPM values and no ITPM/OTPM response headers are published. V/D, S1.

### 1.4 Usage and limit reporting

**Response headers (exact names).** The rate-limits page lists these headers and their meaning. V, S1.

| Header | Meaning | Notes |
|---|---|---|
| `retry-after` | Seconds to wait | Only set when a request hit the limit and returned 429 |
| `x-ratelimit-limit-requests` | Requests limit | **Always RPD**, not RPM |
| `x-ratelimit-limit-tokens` | Tokens limit | **Always TPM**, not TPD |
| `x-ratelimit-remaining-requests` | Requests remaining | Always RPD |
| `x-ratelimit-remaining-tokens` | Tokens remaining | Always TPM |
| `x-ratelimit-reset-requests` | Requests reset | Always RPD |
| `x-ratelimit-reset-tokens` | Tokens reset | Always TPM |

The remaining and reset headers are documented as always included; `retry-after` only accompanies a 429. The values
in the table on the page are illustrative. Because the request headers represent RPD and the token headers represent
TPM, a policy cannot infer current RPM or TPD from them. V, S1.

**Status code.** Exceeding a rate limit returns HTTP **429 Too Many Requests**. V, S1.

**Usage dashboard and limits page.** The Billing FAQ points to **Dashboard → Usage**
(`https://console.groq.com/dashboard/usage`) for near-real-time usage and per-model pricing alignment. The
rate-limits page points to **Settings → Limits** (`https://console.groq.com/settings/limits`) for the current exact
organization limits. V, S2, S1.

**Model catalogue at runtime.** `GET https://api.groq.com/openai/v1/models` returns active model IDs. The models page
does not say that this endpoint returns prices or rate limits, and the documented rate-limit paths are the console
and headers. Treat the endpoint as a model-availability check only. V, S6.

### 1.5 Spend limits

- **Who can set one:** a paid-tier account with organization-owner permissions. Free accounts cannot set spend
  limits. V, S3.
- **Where:** Settings → Billing → Limits (`https://console.groq.com/settings/billing/limits`). Add a monthly USD
  budget and optional alerts (for example 50%, 75%, 90%). V, S3.
- **Scope:** organization-wide across all API keys and endpoints; not per key or per endpoint. Only monthly limits
  exist; they reset on the 1st of the month. V, S3.
- **What happens at the limit:** API calls from any key in the organization return HTTP **400** with code
  **`blocked_api_access`**. In-flight requests complete normally; new requests are blocked. V, S3.
- **Detection lag:** spend tracking updates every **10–15 minutes**, so a short burst can exceed the cap before
  blocking starts. V, S3.
- **Recovery:** raise or remove the limit for immediate unblocking, or wait for the monthly reset. V, S3.

### 1.6 Flex Processing

**Availability.** Flex is available for **all models**, to **paid customers only**, with **10x higher rate limits**
than on-demand processing. Pricing matches on-demand. V, S4.

**Parameter.** The chat-completions request field is **`service_tier`**. The service-tiers page lists the values
`performance`, `on_demand`, `flex` and `auto`; the API reference lists `auto`, `on_demand`, `flex`, `performance` and
`null` for chat completions, with a default of `on_demand`. `flex` is the Flex value. The Responses API uses a
slightly different value set (`auto`, `default`, `flex`). V, S5, S9.

**Capacity failure.** If flex capacity is unavailable, requests **fail quickly** with HTTP status **`498`** and error
**`capacity_exceeded`**. The page recommends jittered backoff and retries. V, S4.

**Streaming and tool calling.** The Flex page does not state a restriction and does not separately document these
features. The same chat-completions endpoint accepts `stream` and `tools`; Groq's tool-use page says all hosted models
support tool use, and gpt-oss-120b/20b support local tool use but **not parallel tool use** (qwen3.8-27b does). The
latency page describes streaming for on-demand, not flex. Conclusion: **no documented flex-specific restriction;
flex+streaming and flex+tool-calling are documented-compatible by the shared API surface but were not exercised
here.** D, U. V, S4, S9, S11, S10.

**Batch is different.** The Batch API does not accept `service_tier` and has its own window and limits. V, S5.

### 1.7 Kilo Code integration

| Fact | Value | Source |
|---|---|---|
| Provider id | `groq` | V, S15 (models.dev key); V, S13 (Kilo `provider.<id>` shape) |
| Display/integration | "Groq" native provider in Kilo settings; API key from `console.groq.com/keys` | V, S7, S12 |
| AI SDK package | `@ai-sdk/groq` | V, S15 |
| Default base URL | `https://api.groq.com/openai/v1` | V, S14 |
| Auth | `GROQ_API_KEY` env var, or `provider.groq.options.apiKey` in Kilo config | V, S14, S13 |
| Model key | `groq/<groq-model-id>` (for example `groq/openai/gpt-oss-120b`) | V, S13; I for the concrete Groq ID |
| Model discovery | Kilo fetches the model list from the Groq API; the model catalogue is refreshed from `models.dev` | V, S7, S13 |
| Groq's own Kilo page | Select "Groq" as API provider, paste the Groq API key, choose a model; recommends `openai/gpt-oss-120b` | V, S7 |

Kilo's current docs describe the CLI as an OpenCode fork and say model configuration uses
`provider.<provider_id>.models.<model>.options` for "arbitrary provider-specific model options"; provider-level
`options` carry `apiKey`/`baseURL`. V, S13.

**Can Kilo pass `service_tier`?** The documented path exists:

```jsonc
{
  "$schema": "https://app.kilo.ai/config.json",
  "model": "groq/openai/gpt-oss-120b",
  "provider": {
    "groq": {
      "options": {
        "apiKey": "{env:GROQ_API_KEY}"
      },
      "models": {
        "openai/gpt-oss-120b": {
          "options": {
            "serviceTier": "flex"
          }
        }
      }
    }
  }
}
```

- The AI SDK's Groq provider option is **`serviceTier`** with values `on_demand`, `performance`, `flex`, `auto`, and
  a default of `on_demand`. V, S14.
- Kilo documents `options` as provider-specific model options, and its provider implementation is the AI SDK path.
  V, S13, S14.
- Kilo's own Groq page does **not** name `serviceTier`, and this note did not run Kilo or send a request. Therefore:
  **Kilo can pass it through the documented options mechanism; end-to-end behaviour is unverified.** D, U.

Do not confuse this with an OpenAI-only setting: the AI SDK key above is the Groq provider option. A raw
`service_tier` field in Kilo `options` is not the documented AI SDK option name.

---

## 2. DeepSeek

### 2.1 Billing mechanism: prepaid balance

DeepSeek's Open Platform Terms say that paid services may require **prepayment**, that the balance is consumed by
use, and that DeepSeek may suspend or terminate service when the balance is insufficient. V, S22. The pricing page
states that model charges are deducted from the **topped-up balance or granted balance**, with the granted balance
used first. V, S17.

This is a prepaid wallet, not a monthly invoice and not a subscription. There is no Free/Developer plan table on the
DeepSeek API pricing page: every billable call consumes the account balance. V, S17, S22.

### 2.2 Insufficient balance

| Fact | Value | Source |
|---|---|---|
| HTTP status | **402** | V, S18 |
| Documented error name | **`Insufficient Balance`** | V, S18 |
| Cause text | "You have run out of balance." | V, S18 |
| Remedy | Check the account balance and top up on the platform | V, S18 |

The error-code page gives the status and the error name/cause. It does not publish a complete JSON response body for
the 402. D113 should key on **HTTP 402** and treat the message as human-readable evidence, not a machine contract.
V, S18.

### 2.3 Balance endpoint

| Fact | Value | Source |
|---|---|---|
| Method and path | **`GET /user/balance`** | V, S19 |
| Base URL | `https://api.deepseek.com` | V, S21 |
| Success | HTTP 200 with a JSON balance object | V, S19 |
| `is_available` | boolean: whether the balance is sufficient for API calls | V, S19 |
| `balance_infos` | array of per-currency entries | V, S19 |
| `balance_infos[].currency` | `CNY` or `USD` | V, S19 |
| `balance_infos[].total_balance` | total available balance, including granted and topped-up | V, S19 |
| `balance_infos[].granted_balance` | not-expired granted balance | V, S19 |
| `balance_infos[].topped_up_balance` | topped-up balance | V, S19 |
| Amount format | strings (example `"110.00"`) | V, S19 |

Example response from the docs:

```json
{
  "is_available": true,
  "balance_infos": [
    {
      "currency": "CNY",
      "total_balance": "110.00",
      "granted_balance": "10.00",
      "topped_up_balance": "100.00"
    }
  ]
}
```

This is a **runtime-readable** billing signal. It reports the current balance, not historical spend; D113 must not
treat a successful balance read as a reservation for the next request.

### 2.4 Pricing for `deepseek-flash`

DeepSeek prices per **1M tokens**. Peak hours are **01:00–04:00 and 06:00–10:00 UTC, Monday–Friday**, excluding
Chinese public holidays; all other hours, including weekends and Chinese public holidays, are off-peak. Off-peak
rates are half of peak. V, S17.

| Item | Off-peak | Peak | Source |
|---|---:|---:|---|
| Input, cache hit, $/1M | 0.003 | 0.006 | V, S17 |
| Input, cache miss, $/1M | 0.15 | 0.30 | V, S17 |
| Output, $/1M | 0.60 | 1.20 | V, S17 |

Model facts: `deepseek-flash` is served by **DeepSeek-V4.1-Flash-1017**; the legacy names `deepseek-v4-flash` and
`deepseek-v4-flash-vision-exp` are still accepted but are served by the same model and billed at the Flash price.
Context is documented as **1M**; maximum output is **384K**; thinking and non-thinking modes are supported; tool
calls, JSON output, Responses API and Anthropic API are supported. V, S17.

**Context-limit caveat.** The docs say "1M" and "384K" rather than exact token counts. The configuration shape below
uses conservative numeric values (1,000,000 and 384,000) and records the documented strings, so D113 does not invent
precision.

### 2.5 Rate and concurrency limits

| Fact | Value | Source |
|---|---|---|
| Concurrency, `deepseek-flash` | **2,500** | V, S17, S20 |
| Concurrency, `deepseek-v4-pro` | 500 | V, S17, S20 |
| Concurrency scope | account level, independent of API key | V, S20 |
| Over-limit status | HTTP **429** | V, S20 |
| RPM/TPM/RPD/TPD | **not published**; DeepSeek documents concurrency, not token-per-minute limits | V, S20 |

DeepSeek's limit model is therefore different from Groq's: a concurrency cap and an HTTP 429, not a published
TPM/RPD table. D113 must not assume a token-per-minute limit exists for DeepSeek. V, S20.

### 2.6 Runtime-readable vs documentation-only

| Value | Runtime-readable? | How |
|---|---|---|
| Balance and availability | Yes | `GET /user/balance` |
| Insufficient balance | Yes | HTTP 402 on a request |
| Concurrency pressure | Partly | HTTP 429; the limit count itself is documentation-only |
| Price and peak/off-peak schedule | No | Documentation only |
| Context/output limits | No | Documentation only |

---

## 3. Pi coding agent: prompt and tool-definition size

This section reads `docs/research/lightweight-harnesses.md` (V, S31) and the pinned Pi source at tag **v1.8.0**
(`867444aa64f64a5dd69efe74a620530fa5fd37ea`), as recorded there. Nothing was installed or run.

### 3.1 Method

The default system prompt is assembled by
`packages/coding-agent/src/core/system-prompt.ts` at v1.8.0. With no custom prompt, it contains:

1. a fixed preamble;
2. a `<tools>` section built from the selected tools' one-line snippets;
3. a `<rules>` section built from tool guidelines plus two fixed rules;
4. a `<docs>` section with three absolute install paths and fixed documentation guidance;
5. a `<cwd>` section.

The four default tools are `read`, `bash`, `edit`, `write`. Their model-facing definitions are the `name`,
`description` and TypeBox `parameters` schema; `promptSnippet`/`promptGuidelines` feed the system prompt rather than
the tool JSON. Character counts below were computed from the exact v1.8.0 strings and schemas. Source: V, S23–S30.

### 3.2 Measured sizes

Default system prompt with representative install paths:

| Part | Characters | Notes |
|---|---:|---|
| Preamble | 126 | Fixed |
| `<tools>` section | 257 | Four snippets plus "Additional tools may be available." |
| `<rules>` section | 572 | Eight bullets, including the shell rule and the two fixed rules |
| `<docs>` section | 1,038 template + path lengths | Three absolute paths; path length is installation-dependent |
| Fixed prompt total | **2,126–2,171** | Linux-like paths vs a `C:/Users/goe/.dcc/tools/pi/1.8.0/...` path |
| Token estimate | **531–542** | 4 characters per token (the estimator Pi's own `scripts/tool-stats.ts` uses) |

Four default tool definitions serialized as OpenAI-style function objects:

| Tool | Compact JSON chars | Spaced JSON chars |
|---|---:|---:|
| `read` | 653 | 677 |
| `bash` | 512 | 531 |
| `edit` | 1,148 | 1,185 |
| `write` | 399 | 419 |
| **Total** | **2,717** | **2,817** |
| Token estimate | **679** | **704** |

Combined fixed overhead: **4,843–4,988 characters**, or **about 1,210–1,247 tokens** at 4 chars/token. This excludes
project `AGENTS.md`/context files, skills, MCP tools (off in the probe), the user task, and provider message framing.
Pi can replace the system prompt with `--system-prompt`, which removes the default preamble and the generated
tools/rules/docs sections; NEXUS would then own the whole prompt. V, S23, S31.

**Why a range:** the `<docs>` section embeds absolute paths, and providers may serialize the same schema with
different whitespace. The compact/spaced range is honest about that, not a measurement of a live request. The
tool JSON was reconstructed from the TypeBox declarations in S24–S27; it is a **lower bound** because a provider may
add `strict`, `additionalProperties` or other wrapper fields. The 4 chars/token conversion is an estimate; a real
tokenizer can differ. **I** for token counts; **V** for character counts of the source strings.

### 3.3 Fit against Groq Free's 8,000 TPM

Groq Free for all three target models is **8,000 TPM** (V, S1). With Pi's fixed overhead of about 1.2k tokens:

- A request whose **total billed tokens** are about **7,000** fits under 8,000 with about **1,000 tokens** of margin.
- A **7,000-token input plus a normal completion** does not fit under 8,000 if the completion pushes the total over
  8,000. The safe planning rule is: input + expected output ≤ 8,000, and in practice ≤ 7,000 to leave headroom.
- TPM is a **per-minute** bucket. One 7,000-token request leaves about 1,000 tokens for that minute; a retry or a
  second tool-loop request in the same minute will hit 429 unless it is small or the minute has rolled over.
- Free also caps **RPD at 1,000** and **RPM at 30**, so a 7k-token single request is well inside RPM/RPD but spends
  almost the entire TPM window.

Conclusion for D113: **a single bounded Pi task of about 7,000 total tokens per request fits Groq Free's 8,000 TPM
by design, but only one such request per minute.** The policy should not queue a second 7k request in the same
minute and should treat RPD as the day-level ceiling.

The Groq documentation does not explicitly say whether TPM counts input only or input+output. The conservative
reading, used throughout this note, is **total tokens (input+output)**, which is also how the page's examples
describe "tokens" in requests. D113 should record this as an assumption and verify it from real `usage` fields and
`x-ratelimit-remaining-tokens` behaviour before relying on the more generous interpretation.

---

## 4. Configuration shape for D113

The shape below is a proposal, not an implemented schema. It keeps **facts** separate from **policy**, gives every
value a source and retrieval date, and marks runtime-readable values. A YAML rendering is used for readability;
D113 can encode it in whatever format the runtime already uses.

```yaml
schema_version: 1

policy:
  unknown_value: fail_closed          # do not guess a limit or price
  max_fact_age_days: 30               # documentation-only facts older than this are stale
  rate_limit_signal: response_headers # prefer live signals where available
  on_429: backoff_and_wait
  on_402: stop_and_report
  on_498: retry_with_jitter
  on_400_blocked_api_access: stop_and_report

providers:
  groq:
    provider_id: groq
    api:
      base_url: https://api.groq.com/openai/v1
      auth_env: GROQ_API_KEY
      model_list_endpoint: /models
    billing:
      mechanism: pay_as_you_go
      plans:
        free:
          price_usd: 0
          prepaid: false
          payment_method_required: false
        developer:
          price: per_token
          prepaid: false
          invoice: monthly_arrears
          progressive_thresholds_usd: [1, 10, 100, 500, 1000]
          payment_method_required: true
      spend_limit:
        available_on: [developer]
        scope: organization
        period: monthly
        reset: first_of_month
        tracking_lag_minutes: [10, 15]
        blocked_http: 400
        blocked_code: blocked_api_access
        source: S3
        retrieved_at: 2026-12-07
        runtime_readable: true
    service_tiers:
      parameter: service_tier
      values: [auto, on_demand, flex, performance]
      default: on_demand
      flex:
        plans: [developer]
        models: all
        rate_limit_multiplier: 10
        price: same_as_on_demand
        capacity_failure:
          http: 498
          error: capacity_exceeded
        streaming: documented_compatible_unverified
        tool_calling: documented_compatible_unverified
        source: S4, S5, S9
        retrieved_at: 2026-12-07
        runtime_readable: true   # the 498 is a runtime signal
    runtime:
      rate_limit_headers:
        - retry-after
        - x-ratelimit-limit-requests
        - x-ratelimit-limit-tokens
        - x-ratelimit-remaining-requests
        - x-ratelimit-remaining-tokens
        - x-ratelimit-reset-requests
        - x-ratelimit-reset-tokens
      header_semantics:
        requests: rpd
        tokens: tpm
      rate_limit_http: 429
      usage_dashboard: https://console.groq.com/dashboard/usage
      limits_page: https://console.groq.com/settings/limits
      source: S1, S2
      retrieved_at: 2026-12-07
      runtime_readable: true
    models:
      openai/gpt-oss-120b:
        limits:
          free:      { rpm: 30,   rpd: 1000,  tpm: 8000,  tpd: 200000 }
          developer: { rpm: 1000, rpd: 500000, tpm: 250000, tpd: null }
          itpm_otpm: conditional_console_only
        pricing:
          currency: USD
          unit: per_1m_tokens
          input: 0.33
          output: 0.71
          billing_plan: developer
        context_tokens: 131072
        max_output_tokens: 65536
        source: S1, S6
        retrieved_at: 2026-12-07
        runtime_readable: partial   # headers only, not price/RPM/TPD
      openai/gpt-oss-20b:
        limits:
          free:      { rpm: 30,   rpd: 1000,  tpm: 8000,  tpd: 200000 }
          developer: { rpm: 1000, rpd: 500000, tpm: 250000, tpd: null }
          itpm_otpm: conditional_console_only
        pricing:
          currency: USD
          unit: per_1m_tokens
          input: 0.17
          output: 0.36
          billing_plan: developer
        context_tokens: 131072
        max_output_tokens: 65536
        source: S1, S6
        retrieved_at: 2026-12-07
        runtime_readable: partial
      qwen/qwen3.8-27b:
        limits:
          free:      { rpm: 30,   rpd: 1000,  tpm: 8000,  tpd: 200000 }
          developer: { rpm: 1000, rpd: 500000, tpm: 250000, tpd: null }
          itpm_otpm: conditional_console_only
        pricing:
          currency: USD
          unit: per_1m_tokens
          input: 0.80
          output: 4.00
          billing_plan: developer
        context_tokens: 131072
        max_output_tokens: 16384
        source: S1, S6
        retrieved_at: 2026-12-07
        runtime_readable: partial

  deepseek:
    provider_id: deepseek
    api:
      base_url: https://api.deepseek.com
      auth_env: DEEPSEEK_API_KEY
      balance_endpoint:
        method: GET
        path: /user/balance
        fields: [is_available, balance_infos]
        entry_fields: [currency, total_balance, granted_balance, topped_up_balance]
        source: S19
        retrieved_at: 2026-12-07
        runtime_readable: true
    billing:
      mechanism: prepaid_balance
      currencies: [USD, CNY]
      granted_first: true
      insufficient_balance:
        http: 402
        message: Insufficient Balance
        source: S18
        retrieved_at: 2026-12-07
        runtime_readable: true
    models:
      deepseek-flash:
        served_model: DeepSeek-V4.1-Flash-1017
        pricing:
          currency: USD
          unit: per_1m_tokens
          input_cache_hit:  { off_peak: 0.003, peak: 0.006 }
          input_cache_miss: { off_peak: 0.15,  peak: 0.30 }
          output:           { off_peak: 0.60,  peak: 1.20 }
          peak_hours_utc:
            - "01:00-04:00 Mon-Fri"
            - "06:00-10:00 Mon-Fri"
          peak_excludes: chinese_public_holidays
          off_peak: all_other_hours
        context_tokens: 1000000        # documented as "1M"
        context_documented: "1M"
        max_output_tokens: 384000      # documented as "384K"
        max_output_documented: "384K"
        concurrency: 2500
        over_limit_http: 429
        source: S17, S20
        retrieved_at: 2026-12-07
        runtime_readable: partial       # balance/402/429 yes; price and concurrency no

harnesses:
  pi:
    version: 1.8.0
    commit: 867444aa64f64a5dd69efe74a620530fa5fd37ea
    system_prompt_chars: [2126, 2171]
    tool_definitions_chars: [2717, 2817]
    fixed_overhead_tokens_estimate: [1210, 1247]
    estimator: chars_div_4
    source: S23-S30, S31
    retrieved_at: 2026-12-07
    runtime_readable: false          # static source measurement
    defaults:
      tools: [read, bash, edit, write]
      custom_system_prompt_supported: true
```

### 4.1 What D113 can read at runtime

| Provider | Value | Runtime source | Caveat |
|---|---|---|---|
| Groq | RPD remaining/reset | `x-ratelimit-*-requests` | Organization-wide |
| Groq | TPM remaining/reset | `x-ratelimit-*-tokens` | Organization-wide |
| Groq | Rate-limit hit | HTTP 429 + `retry-after` | `retry-after` only on 429 |
| Groq | Spend block | HTTP 400 `blocked_api_access` | 10–15 min tracking lag |
| Groq | Flex capacity | HTTP 498 `capacity_exceeded` | Paid plans only |
| Groq | Model availability | `GET /models` | No prices or limits documented in the response |
| DeepSeek | Balance | `GET /user/balance` | Snapshot, not a reservation |
| DeepSeek | Insufficient balance | HTTP 402 | Message is informative, not a machine contract |
| DeepSeek | Concurrency pressure | HTTP 429 | Limit count itself is documentation-only |
| Either | Token usage of a response | Provider response `usage` | Billing/limit windows may differ from a single response |

### 4.2 What must come from documentation

- Groq plan rules, prices, per-model RPM/RPD/TPM/TPD, separate ITPM/OTPM, Flex availability, spend-limit scope and
  lag, and the meaning of each header.
- DeepSeek price, peak/off-peak schedule, context/output limits, concurrency cap, and prepaid deduction order.
- Pi's prompt and tool-definition sizes (static source measurement, not a provider API).

### 4.3 Policy implications (not decisions)

- A 429 is not proof of which limit was hit. D113 should record the `x-ratelimit-*` headers at the failure and
  distinguish RPD from TPM; for RPM/TPD it must rely on its own per-minute counters or the account's exact limits
  page.
- A Groq spend-limit block (400 `blocked_api_access`) is not a rate limit and must not be retried as one.
- A DeepSeek 402 is not a 429; retrying cannot fix it. Stop and report the balance.
- A Flex 498 is a capacity signal, not a billing failure; jittered retry is appropriate.
- The Free-plan 8,000 TPM window makes Pi's ~1.2k fixed overhead a material share. D113 should record the
  overhead and refuse a 7k-input task on Free unless the completion is expected to be small.

---

## 5. Sources

All URLs were fetched on **2026-12-07** unless marked otherwise. "Fetched" means the page content was read in this
session. Search-result-only and unfetched items are marked explicitly and are not used as the basis of a fact.

### Groq

1. **S1** — https://console.groq.com/docs/rate-limits — rate-limit units, Free and Developer per-model tables,
   ITPM/OTPM note, exact header names, 429 behaviour. Fetched.
2. **S2** — https://console.groq.com/docs/billing-faqs — upgrade, pay-as-you-go, progressive thresholds, downgrade,
   usage dashboard, spend limits. Fetched.
3. **S3** — https://console.groq.com/docs/spend-limits — paid-only, organization-wide monthly limit, 10–15 minute
   lag, 400 `blocked_api_access`, reset. Fetched.
4. **S4** — https://console.groq.com/docs/flex-processing — all models, paid only, 10x, `service_tier: flex`,
   498 `capacity_exceeded`. Fetched.
5. **S5** — https://console.groq.com/docs/service-tiers — `performance`/`on_demand`/`flex`/`auto`, default
   on-demand, Batch does not accept `service_tier`. Fetched.
6. **S6** — https://console.groq.com/docs/models — prices, context, max completion, Developer rate limits, model
   IDs, `GET /openai/v1/models`. Fetched.
7. **S7** — https://console.groq.com/docs/coding-with-groq/kilo-code — official Kilo integration page. Fetched.
8. **S8** — https://console.groq.com/settings/billing/plans — Free $0, Developer pay-per-token, Enterprise. Fetched
   (the page rendered as a signed-in billing page; no account action was taken).
9. **S9** — https://console.groq.com/docs/api-reference — `service_tier` allowed values, `stream`, `tools`,
   `tool_choice`, `parallel_tool_calls`. Fetched.
10. **S10** — https://console.groq.com/docs/production-readiness/optimizing-latency — service-tier architecture,
    streaming on on-demand, Flex 10x/rapid timeouts. Fetched.
11. **S11** — https://console.groq.com/docs/tool-use/overview — all models support tool use; gpt-oss-120b/20b local
    tool use without parallel tool use; qwen supports parallel. Fetched.
12. **S12** — https://kilo.ai/docs/ai-providers/groq — Kilo's Groq provider page: settings flow, model list,
    caveats. Fetched. (The same page is reachable at `https://kilo.ai/docs/providers/groq`.)
13. **S13** — https://kilo.ai/docs/code-with-ai/agents/custom-models — `provider.<id>.models.<model>.options`
    as arbitrary provider-specific options, `provider_id/model_id`, `baseURL`, `apiKey`, CLI is an OpenCode fork.
    Fetched.
14. **S14** — https://ai-sdk.dev/providers/ai-sdk-providers/groq — default base URL
    `https://api.groq.com/openai/v1`, `@ai-sdk/groq`, `GROQ_API_KEY`, `serviceTier` option and values. Fetched.
15. **S15** — https://models.dev/api.json — `groq` provider id, `@ai-sdk/groq`, costs and limits for the three
    models. Fetched by `curl` and parsed locally.
16. **S16** — https://groq.com/pricing — fetched; served the marketing homepage with no price table on 2026-12-07.
    Not a pricing source.
    - **Unfetched conflict:** a search result for `https://home.cloud.groq.io/pricing` showed lower gpt-oss prices.
      That page was not fetched and is not used. Re-check it only if the console/`models.dev` values change.

### DeepSeek

17. **S17** — https://api-docs.deepseek.com/quick_start/pricing — `deepseek-flash` version, 1M/384K, peak/off-peak
    prices, cache-hit/miss, deduction order, concurrency. Fetched.
18. **S18** — https://api-docs.deepseek.com/quick_start/error_codes — 402 `Insufficient Balance`, 429, other codes.
    Fetched.
19. **S19** — https://api-docs.deepseek.com/api/get-user-balance — `GET /user/balance` and field schema. Fetched.
20. **S20** — https://api-docs.deepseek.com/quick_start/rate_limit — concurrency 2,500/500, account scope, 429,
    `user_id` isolation. Fetched.
21. **S21** — https://api-docs.deepseek.com/ — base URL `https://api.deepseek.com`, model names, API key setup.
    Fetched.
22. **S22** — https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html — section 6.1
    prepayment and balance consumption; 6.3 refunds. Fetched by `curl`.

### Pi

23. **S23** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/system-prompt.ts
    — prompt assembly, default preamble, tools/rules/docs/cwd sections. Fetched.
24. **S24** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/read.ts
    — read schema, description, prompt contribution. Fetched.
25. **S25** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/bash.ts
    — bash schema, description, prompt contribution. Fetched.
26. **S26** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/edit.ts
    — edit schema, description, prompt contribution. Fetched.
27. **S27** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/write.ts
    — write schema, description, prompt contribution. Fetched.
28. **S28** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/index.ts
    — default four-tool selection and factory. Fetched.
29. **S29** — https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/src/core/tools/truncate.ts
    — `DEFAULT_MAX_LINES = 2000`, `DEFAULT_MAX_BYTES = 50 * 1024`. Fetched.
30. **S30** — https://api.github.com/repos/earendil-works/pi/git/trees/v1.8.0?recursive=1 — pinned tag file
    inventory. Fetched.
31. **S31** — `docs/research/lightweight-harnesses.md` in this repository — Pi v1.8.0 identity, defaults and prior
    estimates. Read locally.

### Access notes

- No provider account, API key, console setting or billing action was used. The plans page rendered without a
  purchase action.
- No CLI was run for Groq/DeepSeek/Pi. The installed Kilo version was not exercised; the integration facts are from
  the official Kilo, Groq and AI SDK documentation.
- `https://home.cloud.groq.io/pricing` and any other search-result-only page are explicitly marked unfetched.
- Additional URLs fetched but **not used for a fact** in this note: `https://console.groq.com/docs/pricing`
  (returned HTTP 404 on 2026-12-07) and `https://api-docs.deepseek.com/quick_start/token_usage` (token/character
  conversion context; the DeepSeek pricing page was used for billing facts instead).
- `https://kilo.ai/docs/providers/groq` and `https://kilo.ai/docs/ai-providers/groq` both served the same Kilo Groq
  page on 2026-12-07; S12 cites the currently linked path.

---

## 6. Limitations and open questions

1. **Prices move.** The Groq console and `models.dev` agree on 2026-12-07, but a legacy page shows different numbers.
   D113 needs a freshness check and an operator-visible stale-fact state; this note cannot guarantee the values after
   the access date.
2. **Groq does not publish RPM or TPD in response headers.** The documented headers cover RPD and TPM only. A policy
   that wants exact per-minute request pacing or daily token pacing must maintain its own counters or read the
   account Limits page manually.
3. **ITPM/OTPM values are account-specific and console-only.** No header names or per-model values are documented.
   D113 should treat the combined TPM as the enforceable bound and expose ITPM/OTPM as "not machine-readable".
4. **Flex streaming/tool support is documented-compatible, not verified.** The Flex page is silent; the shared API
   documentation and the tool-use page support the conclusion, but no flex request was sent. A live probe needs the
   owner's authorization and a paid plan.
5. **Kilo `serviceTier` pass-through is documented-compatible, not executed.** The AI SDK option and Kilo's
   `options` mechanism are both documented; Kilo's Groq page does not name the field. Verify with a bounded request
   before D113 relies on it.
6. **Pi token counts are estimates.** The character counts are exact for the pinned source strings; the token counts
   use the 4 chars/token heuristic that Pi itself uses in `scripts/tool-stats.ts`. A real tokenizer or provider
   framing can change the total by several hundred tokens.
7. **Groq TPM semantics are not stated as input-only.** This note assumes total tokens (input+output). Verify from a
   real request's `usage` and the header movement before adopting the more generous reading.
8. **DeepSeek context/output are documented as "1M"/"384K".** The config shape uses 1,000,000/384,000 as
   conservative numeric values and records the documented strings. The exact tokenizer bound is not published.
9. **DeepSeek 402 body is not documented.** Only the status and error name are. Key on 402, not on a message string.
10. **No live billing or limit evidence was collected.** This is a documentation and source study, as required by the
    research-only rule of mission R4/R17.
