# Free inference providers: official free tiers, EEA/Iceland eligibility and NEXUS fit

Task R12A. Research date **2026-12-07**; every URL was fetched on that date. This is a shortlist of **official
provider free tiers**, not a list of gateways, reverse-engineered endpoints or consumer-session tricks. Nothing was
installed, no account was created, no card was entered, and no inference request was made.

Labels: **V** = verified in the official page I fetched; **C** = published claim/official documentation that I did
not execute; **U** = not stated on the fetched pages or contradictory. Prices and limits change; treat every number
as a snapshot at the access date, not a contract.

> **Why this shortlist is short.** The assignment asks for six named providers plus at most two others "only if they
> have an official free API tier". I added **zero** others: the two candidates I checked (Mistral and GitHub Models)
> did not meet the bar on the fetched pages — Mistral's "Free" plan is a Vibe chat plan, not a documented free API
> tier, and GitHub Models was not verified as a current free API tier (search results mentioned a retirement notice
> that I did not confirm). Adding an unverified provider would violate the "claims are not capacity" rule.

## Short table

| Provider | Current free entitlement (official) | Card needed for the free tier? | Iceland / EEA | Free-tier data used for training? | Coding-capable free model(s) | Tool calling | NEXUS verdict |
|---|---|---|---|---|---|---|---|
| **OpenRouter** (`:free` models) | 50 free-model requests/day with <10 credits purchased; 1,000/day with ≥10 credits; 20 req/min [F1][F2] | Not stated for free models; paid credits are optional and raise the cap [F1] | Eligible; EU in-region routing and SCCs documented; per-model restrictions apply [F1][F4][F5] | Prompts/completions not logged by default; upstream model providers may train; OpenRouter itself says it does not train [F1][F4] | Free catalogue changes; `:free` variants exist for models that list one; `openrouter/free` picks randomly among free models [F3][F30] | Model-dependent; the free router filters for tool support [F30] | **Conditional**: only exact `:free` ids, no fallback array, no `openrouter/free` (random model = silent substitution) |
| **Groq** | Free plan: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` at 30 RPM / 1K RPD / 8K TPM / 200K TPD; 131,072-token context [F6][F7] | No; a payment method is needed only to upgrade to Developer [F10] | No country exclusion found; data retained in US GCP buckets with SCCs [F9] | Not retained by default; up to 30-day reliability/abuse logs, ZDR opt-out; training use not stated [F9] | gpt-oss-120b, gpt-oss-20b, qwen3.8-27b [F7] | Yes, all hosted models support local/remote tool use [F8] | **Best free candidate** if US processing and 1K req/day are acceptable |
| **Cerebras** | `$5` free-trial credits, expire 30 days, after adding a **verified payment method**; no recurring free tier [F12][F13] | **Yes** (verified payment method required) [F13] | No EEA exclusion found; service administered from California; export controls [F14] | Terms say Cerebras does not train on Service Content; third-party model terms govern outputs [F14] | gpt-oss-120b, qwen-3.8-27b on the free trial [F13] | Not verified on a fetched tool-use page (U) | **Disqualified** for a no-card/free-only policy; trial is time- and credit-bounded |
| **Google AI Studio / Gemini API** | Free tier for `gemini-3.8-flash` (1,048,576 input / 65,536 output); free-tier content is used to improve Google products [F15][F19] | No for the free tier [F16] | **EEA/UK/Switzerland: only Paid Services may be used when making API clients available to users** [F17]; Iceland is in the available-regions list [F18] | **Yes** on the free tier, including human review; paid tier is not used for improvement [F15][F17] | gemini-3.8-flash [F19] | Yes (function calling) [F19] | **Disqualified for an EEA-based API client** unless the owner buys the paid tier |
| **Cloudflare Workers AI** | 10,000 Neurons/day free, reset 00:00 UTC, on Workers Free; $0.011/1K Neurons above that on Workers Paid [F20] | No for Workers Free; some models require a paid method [F20] | Global network; no country exclusion on the fetched pages; inference location not disclosed (U) [F20][F21] | **No**: zero retention for standard inference and no training; stateful features excepted [F21] | qwen2.5-coder-32b, llama-3.3-70b, gpt-oss-120b, qwen3.8-27b, glm-4.7-flash (priced per Neuron; free allocation usable on non-paid-only models) [F20] | Yes, model-dependent [F22] | **Best privacy candidate**; watch the 10K Neurons/day cap and paid-only model list |
| **NVIDIA build.nvidia.com** | "Free inference" prototyping; no published numeric credit/rate limit; trial only, **not for production** [F24][F25][F26] | Not stated on the fetched pages (U) | No EEA exclusion found; US export controls (U for eligibility) [F26] | Inputs/outputs may be used to improve NVIDIA products, including AI models (trial terms; PDF text not extractable here) [F24][F25] | Nemotron 3.5 Lightning 30B (1M context), Kimi K3.1 Pro, Nemotron 3 Ultra [F24][F25] | Model-dependent; the model card describes tool-calling training (U for the endpoint) [F25] | **Evaluation only**; not eligible for a production/NEXUS-managed route |

The table is a summary. The details below are the evidence and the caveats.

---

## 1. OpenRouter (`:free` models)

Official pages: FAQ, limits, free-variant, free-router, privacy, terms [F1][F2][F3][F30][F4][F5].

### 1.1 Free entitlement

- Free-model variants are ids ending in `:free`. The free variant is a separate catalogue entry with its own
  pricing, context length and endpoints; only models that list a free entry support it [F1][F3].
- Free-model rate limits depend on **all-time credits purchased**: less than 10 credits → **20 requests/minute and
  50 requests/day**; at least 10 credits → **20 requests/minute and 1,000 requests/day** [F2]. The FAQ phrases the
  daily cap the same way and calls free models "usually not suitable for production use" [F1].
- `openrouter/free` is a **random** free-model router: it filters by required capabilities (vision, tool calling,
  structured outputs) and randomly picks one. The response's `model` field reports the model actually used [F30].
  This is explicitly *not* a pinned model, so it is unsuitable for a no-silent-substitution policy.
- **Paid fallback is billed.** The free-variant doc warns that if a `:free` model is listed in a `models` fallback
  array, OpenRouter tries the next model when the free one is rate-limited or unavailable, and the fallback is
  billed at its own price even though the first model was free. To keep a request free, list only `:free` models
  or use the free router on its own [F3].

### 1.2 Account and payment

An account is required. The FAQ's getting-started flow says to create an account and add credits; it also documents
free models and a free allowance without saying a card is mandatory for them [F1]. **Whether a card is required at
signup for free-model-only use is not stated on the fetched pages (U).** Buying credits is optional and raises the
free-model daily cap to 1,000 [F1][F2]. Payment methods listed: major credit cards, Alipay, USDC crypto [F1].

### 1.3 Regions (Iceland / EEA)

OpenRouter documents **EU in-region routing** on Business: requests to `eu.openrouter.ai` are decrypted in the EU and
routed only to provider endpoints in the EU/EEA, UK and Switzerland; account/billing data may still be processed in
the US; a DPA with SCCs is available [F1]. The privacy policy says data may be transferred outside the EEA/UK with
SCCs and that users must be 18+ [F4]. The terms say model providers may have their own restricted-model/region
rules and that users must not access restricted models [F5]. **Iceland/EEA: eligible, subject to per-model terms and
the chosen routing; not a blanket guarantee.**

### 1.4 Logging, training, commercial use

- OpenRouter says it does **not** log prompts/completions by default; logging is opt-in (with a 1% discount), and it
  does not train on inputs/outputs [F1][F4].
- The **upstream model provider** may retain or train on data. OpenRouter labels models/providers that do not train
  where disclosed, and will not route to training-permitted providers unless the account's training toggle is on
  [F1][F4]. Free variants are more likely to sit on training-permitted providers; check the per-model provider
  policy before use.
- Commercial use is not prohibited by the visible terms; the ToS prohibits account farming to bypass limits,
  bypassing technical measures, and using the service to build a competing service [F5]. The fetched ToS text was
  partly masked by the fetch guard, so treat the exact wording as **C**, not a verbatim quote.
- Tool calling: supported by the API and by the free router's capability filter, but **model-dependent**
  [F1][F30].

### 1.5 Free coding models

The free catalogue is live and changes frequently; the docs explicitly warn to check the models page [F30]. The
free-router doc names **DeepSeek R1 (free), Llama (free) and Qwen (free)** as examples, and the response example
shows `upstage/solar-pro-3:free` [F30]. I did not freeze a list of free coding ids because the catalogue is
dynamic and the task forbids filling gaps from memory. A NEXUS allowlist must pin exact ids from the live catalogue
at audit time, not use `openrouter/free`.

---

## 2. Groq

Official pages: rate limits, models, tool use, your data, billing FAQ, terms [F6][F7][F8][F9][F10][F11].

### 2.1 Free entitlement and limits

The **Free plan** table (base limits; exact limits are per organisation on the limits page) [F6]:

| Model | RPM | RPD | TPM | TPD |
|---|---:|---:|---:|---:|
| `openai/gpt-oss-120b` | 30 | 1,000 | 8,000 | 200,000 |
| `openai/gpt-oss-20b` | 30 | 1,000 | 8,000 | 200,000 |
| `openai/gpt-oss-safeguard-20b` | 3 | 1,000 | 2,000 | 200,000 |
| `qwen/qwen3.8-27b` | 30 | 1,000 | 8,000 | 200,000 |
| `meta-llama/llama-prompt-guard-2-22m` | 30 | 14,400 | 15,000 | 500,000 |
| `meta-llama/llama-prompt-guard-2-86m` | 30 | 14,400 | 15,000 | 500,000 |
| Whisper models | 20 | 2,000 | — | — |

The models page gives the context windows: `gpt-oss-120b` and `gpt-oss-20b` are **131,072** tokens with a **65,536**
max completion; `qwen3.8-27b` is **131,072** with **16,384** max completion [F7]. These are the developer-plan
prices/limits context; the free plan's per-model limits are in the table above [F6].

### 2.2 Account and payment

A free account is required. The billing FAQ says a **valid payment method is required to upgrade from Free to
Developer**; it does not say one is required to stay on Free [F10]. Payment methods for Developer: credit card, US
bank account, SEPA debit [F10]. **Card needed for free: no, per the upgrade-only wording (C).**

### 2.3 Regions (Iceland / EEA)

The data page says all customer data is retained in **Google Cloud Platform buckets in the United States**, and that
customers can rely on **SCCs** for transfers between third countries and the US [F9]. I found no country
exclusion on the fetched Groq pages. **Iceland/EEA: no exclusion found; US processing with SCCs; explicit
eligibility confirmation is U.**

### 2.4 Data retention and training

- **Inference requests are not retained by default.** Usage metadata (no customer inputs/outputs) is always
  collected [F9].
- Customer data may be retained for up to **30 days** for system reliability/abuse monitoring; ZDR is available in
  Data Controls and disables features that require retention [F9].
- Batch/fine-tuning data is retained for the feature (30 days / until deleted) [F9].
- **Training:** the fetched page describes retention, not training; it does not say Groq trains on customer data.
  Treat "not used for training" as **U** until the Groq Services Agreement/DPA is read. The website Terms of Use
  explicitly do **not** govern GroqCloud; the Groq Services Agreement does [F11], and I did not fetch that
  agreement.

### 2.5 Commercial use, gateways, tool calling

- Commercial use: governed by the Groq Services Agreement, not the website ToU; not verified here (U) [F11].
- The website ToU prohibits scraping/circumventing blocks and similar abuse; it is a website policy, not the cloud
  contract [F11].
- Tool use: **all models hosted on Groq support tool use** per the tool-use page; local function calling, remote MCP
  and built-in tools are documented. `gpt-oss-20b/120b` support built-in tools; `qwen3.8-27b` supports local and
  parallel tool use [F8]. This is a strong point for coding agents.
- Groq's docs include a first-class **Kilo Code** navigation page, which is relevant compatibility evidence [F6]
  (I did not fetch the Kilo page itself).

---

## 3. Cerebras

Official pages: pricing, rate limits, terms [F12][F13][F14].

### 3.1 Free entitlement — a trial, not a free tier

- New accounts receive **$5 in free credits after adding a verified payment method**; the credits **expire 30 days**
  after they are granted. If you skip the payment method, Playground and API access remain **inactive** [F12][F13].
- The FAQ is explicit: **"Is there a permanently free tier? No."** The Free Trial is time- and credit-bounded;
  after the credits are used/expire you must purchase Pay-as-You-Go credits [F13].
- Free-trial limits [F13]:
  - `gpt-oss-120b`: 5 RPM, 30K uncached TPM, 90K total TPM, 1M TPH, 1M TPD.
  - `qwen-3.8-27b`: 300 RPM, 150K uncached TPM, 750K total TPM (temporary 5× uncached), no hourly/daily caps.

**NEXUS verdict:** this is **not a free tier** in the sense MXCOMNI needs. It requires a card and expires. It fails a
"no paid method / free-only" policy by construction.

### 3.2 Regions, data, commercial use

- The terms say Cerebras is administered from California, makes no representation that the service is appropriate
  outside the US, and is subject to US export controls [F14]. No EEA-specific restriction was found. **Iceland/EEA:
  no exclusion found; eligibility not explicitly confirmed (U).**
- Cerebras says it does **not** use Service Content (prompts/outputs) to train or fine-tune models; Usage Data
  (excluding User Content/Outputs) may be used to improve services [F14]. Third-party model terms govern the
  model's outputs and may add restrictions [F14].
- The licence grants use for a personal or business purpose and allows distributing an API integration to end users
  with a valid key [F14]. Commercial use is contemplated; the free trial's card/expiry limits are the practical
  blocker.
- Tool calling: I did not fetch a Cerebras tool-use page; the API is OpenAI-compatible, but I will not assert tool
  support without a source (U).

---

## 4. Google AI Studio / Gemini API free tier

Official pages: pricing, rate limits, terms, available regions, gemini-3.8-flash model [F15][F16][F17][F18][F19].

### 4.1 Free entitlement

- The pricing page has a **Free** plan ("limited access to models, free input & output tokens, AI Studio access")
  and a Paid plan. On the free tier, content is **used to improve Google products**; on paid, it is not [F15].
- `gemini-3.8-flash` is explicitly **free of charge** for input, output and context caching on the free tier, with
  **1,048,576 input** and **65,536 output** tokens; grounding with Search/Maps is not available on free [F19].
- The 4-series models shown on the pricing page are **not available on the free tier** [F15].
- Rate limits are per **project**, not per key; RPD resets at midnight Pacific; some projects need verification;
  exact limits are shown in AI Studio and are not guaranteed [F16]. The pricing page is the entitlement source; the
  rate-limit page does not print a single universal free-tier table for every model [F16].

### 4.2 Account, payment, EEA — the disqualifier

- An account and a Google Cloud project are required; the free tier does not require a billing account. Moving to
  Tier 1 requires linking an active billing account [F16].
- **EEA/UK/Switzerland restriction:** Google's Gemini API terms allow only **Paid Services** when an API client is
  made available to users in the EEA, Switzerland or the UK; the same terms say the APIs are for
  professional/business use, not consumer use [F17].
  Iceland is in the EEA and is explicitly in the available-regions list [F18]. NEXUS is an API client used by its
  owner in Iceland; on the plain reading of the terms, the **free tier cannot be used for that API client** — the
  paid tier is required. This is the single most important finding in this file.
- The terms also require users to be 18+ and prohibit competing-model development and bypassing safety measures
  [F17].

### 4.3 Data, training, tools

- **Free tier:** Google uses submitted content and generated responses to provide, improve and develop its products
  and machine-learning technologies; human reviewers may read, annotate and process API input/output, with the data
  disconnected from the account/key/project. Google's terms warn against submitting sensitive or confidential
  information to the unpaid services [F17].
- **Paid tier:** Google does not use prompts/responses to improve products; logs are kept for a limited period for
  abuse/safety and legal compliance [F17].
- The EEA/UK/CH section says the **paid** data terms apply to all Services for users in those regions, even free
  ones — which reinforces that free-tier EEA use is not the intended path [F17].
- Tool calling: `gemini-3.8-flash` supports **function calling**, structured outputs, code execution, context
  caching, URL context and thinking levels (low/medium/high) [F19].
- Commercial use: the generated-content section says Google won't claim ownership of generated content, but the
  service is for professional/business use and subject to the Prohibited Use Policy [F17]. Commercial use is
  contemplated on the paid tier; the free-tier EEA restriction is the blocker for NEXUS.

---

## 5. Cloudflare Workers AI

Official pages: pricing, data usage, function calling, limits [F20][F21][F22][F23].

### 5.1 Free entitlement

- **10,000 Neurons per day free**, reset daily at **00:00 UTC**, on the Workers Free plan; above that, Workers Paid
  is **$0.011 per 1,000 Neurons** [F20].
- Some models require a paid billing method even inside Workers AI: `@cf/moonshotai/kimi-k2.6`,
  `@cf/moonshotai/kimi-k2.7-code`, `@cf/zai-org/glm-5.2`, `@cf/zai-org/glm-5.3`,
  `@cf/zai-org/glm-5.3-flash`, `@cf/deepseek-ai/deepseek-v4-flash-0731`,
  `@cf/deepseek-ai/deepseek-v4.1-flash-1017`, `@cf/deepseek-ai/deepseek-v4-pro-0813`, and
  `@cf/thinkingmachines/inkling-2-small` [F20]. Those are excluded from a free-only allowlist even though they
  appear in the catalogue.
- Text-generation rate limit: **300 requests/minute** by default, unless the model requires Workers Paid (then 20
  RPM standard / 50 RPM with prepaid AI Gateway credits) [F23].

### 5.2 Account and payment

A Cloudflare account is required; Workers Free has the 10K-Neuron allowance. The paid-only models need Workers Paid
or prepaid AI Gateway credits [F20]. **Card needed for the free allocation: no, per the Workers Free plan (C).**

### 5.3 Regions (Iceland / EEA)

Cloudflare operates a global network and the Workers AI docs do not list country exclusions; the data-usage page
refers to Cloudflare's privacy policy and self-serve/enterprise agreements [F20][F21]. The **inference execution
location is not disclosed** on the fetched pages, so EEA data residency is **U**. Iceland is served by Cloudflare's
network, but "EEA eligible" is an inference from the absence of an exclusion, not a fetched country list (U).

### 5.4 Data, training, tools

- **Zero data retention** for standard inference: inputs/outputs are not retained after they are no longer needed,
  subject to stateful features the customer selects (R2/KV/Durable Objects/Vectorize, AI Gateway logging/caching,
  batch/async, uploaded files/adapters) [F21].
- **No training:** Cloudflare does not use Customer Content processed by Workers AI to train AI models; operational
  metadata excludes content; legal/safety retention is not used for training [F21].
- Tool calling: supported; models must be fine-tuned for it and the catalogue marks function-calling models; the
  docs show both traditional tools and embedded `@cloudflare/ai-utils` function calling [F22]. Model-dependent.
- Commercial use: governed by the Cloudflare self-serve/enterprise agreements; no non-commercial restriction was
  found on the fetched pages (C) [F21].

### 5.5 Free coding models

From the pricing table, models usable under the free Neuron allocation (i.e. not in the paid-only list) include
`@cf/qwen/qwen2.5-coder-32b-instruct`, `@cf/meta/llama-3.3-70b-instruct-fp8-fast`,
`@cf/openai/gpt-oss-120b`, `@cf/qwen/qwen3.8-27b`, `@cf/zai-org/glm-4.7-flash`, and others [F20]. The free
allocation is small (10K Neurons/day), so a coding session must be budgeted; the exact token yield depends on the
model's Neuron rate [F20].

---

## 6. NVIDIA build.nvidia.com

Official pages: build.nvidia.com, a model page, and the trial-terms PDF [F24][F25][F26].

### 6.1 Free entitlement

`build.nvidia.com` advertises **"Free inference with leading models"** and lists Nemotron 3.5 Super VL 120B,
Nemotron 3.5 Lightning 30B, Kimi K3.1 Pro and Nemotron 3 Ultra 550B among the endpoints [F24]. The model page for
Nemotron 3.5 Lightning says it is a trial service governed by NVIDIA's API trial terms, and gives a **1M-token
context** [F25]. Search-result excerpts of the trial terms (PDF) describe access as limited to trial purposes and
exclude production use, and say NVIDIA may extend trial credits but publishes no fixed amount [F26]. I could **not
extract the PDF text with the fetch tool** (it returned raw PDF bytes); the production/credit wording is therefore
**U** except where the model page or search excerpt confirms it.

### 6.2 Account, payment, regions

- An NVIDIA account / Developer Program membership is the documented path; a card is **not stated** on the fetched
  pages (U) [F24][F25].
- The trial terms are subject to US export controls; no EEA country list was found (U) [F26].
- No numeric request/token/credit limit is published on the pages I fetched (U) [F24][F25][F26].

### 6.3 Data, training, commercial use

- The model page says the trial service is governed by NVIDIA's API trial terms [F25]. The terms' data section (per
  the search excerpt and the NVIDIA forum reply) says NVIDIA generally does not store inputs/outputs after the
  session but collects content to improve its products, including AI models; confidential/personal data is excluded
  [F26]. **Treat prompts as potentially used for product improvement.**
- **Production/commercial use is not allowed on the trial.** Search-result excerpts of the trial terms restrict
  access to trial/evaluation and exclude production (the PDF itself was not parsed) [F26]. This is a
  **disqualifier for a NEXUS-managed production route**; it is at most an evaluation endpoint.
- Tool calling: the model card describes tool-calling training and structured outputs; the endpoint is
  OpenAI-compatible, but I did not fetch a tool-use page (U) [F25].

---

## 7. Excluded candidates and why

| Candidate | Why it is not in the shortlist |
|---|---|
| **Mistral** | The fetched pricing page is a **Vibe** plan page (Free/Pro/Team/Enterprise for chat and coding sessions), not a documented free **API** tier. The FAQ describes the Free plan as limited Vibe/Studio access, not free API tokens [F27]. No official free API entitlement was verified. |
| **GitHub Models** | I did not verify a current official free API tier. Search results mentioned a retirement notice for GitHub Models; I did not fetch the official page, so this is **U**, not a negative finding. Adding it would violate the "official free API tier" bar. |
| **Cookie/web-session "providers"** | Claude Web, ChatGPT Web, Copilot Web, NoTrack and similar (documented by OmniRoute) reuse consumer browser sessions. They are excluded by the assignment and by the providers' terms; they are not APIs [see OMNIROUTE.md §4.3]. |
| **Account farming / multiple accounts** | OpenRouter's limits page explicitly says additional accounts/keys do not change capacity; the ToS prohibits multiple accounts to bypass limits [F2][F5]. Excluded. |
| **Reverse-engineered / unofficial endpoints** | No official documentation, no stable terms, and usually a ToS violation. Excluded. |

---

## 8. What this means for NEXUS

### 8.1 Ranked shortlist

1. **Cloudflare Workers AI** — the best privacy posture (zero retention, no training), no card for the free
   allocation, tool calling, and several coding models. The cap is small (10K Neurons/day), so it is a low-volume
   fallback, not a primary coding route. Paid-only models must be excluded by exact id.
2. **Groq** — the best free coding throughput: 131k context, 1,000 requests/day, 200k tokens/day, tool use on all
   models, no card for Free. The trade-off is US-only data retention (with SCCs) and a 30-day reliability/abuse log
   window unless ZDR is enabled.
3. **OpenRouter** — useful breadth, but the free path is easy to get wrong: a paid fallback array is billed, and
   `openrouter/free` randomly substitutes models. Use only exact `:free` ids, no fallback, and a pinned provider
   preference; data/training depends on the upstream provider.
4. **Google AI Studio** — technically excellent (1M context, tools, 3.8 Flash free), but the **EEA paid-only**
   clause disqualifies free-tier use for an API client available to users in Iceland/EEA. Do not use it for NEXUS
   unless the owner buys the paid tier and accepts the data terms.
5. **Cerebras** — a $5/30-day trial with a required card. Not a free tier. Exclude from a free-only policy.
6. **NVIDIA** — free prototyping, but trial-only, not for production, and inputs may improve NVIDIA products.
   Exclude from production; at most an evaluation endpoint.

### 8.2 Minimum controls if any provider is used

- Pin exact model ids; no `auto`, no `openrouter/free`, no fallback arrays.
- Verify the **actual** provider/model in the response; OpenRouter's free router does return the selected model
  [F30], and OmniRoute's strict mode documents attribution headers [see OMNIROUTE.md §7.5]. If the client cannot
  see it, fail closed.
- Keep a per-provider daily budget with reserve; free limits are small and reset on the provider's clock (Groq
  daily, Cloudflare 00:00 UTC, OpenRouter UTC day, Google midnight Pacific) [F6][F20][F2][F16].
- Re-audit the free entitlement before each qualification window. Every number here is a 2026-12-07 snapshot.
- Do not use a provider whose terms forbid the intended use (Google free for EEA API clients; NVIDIA trial for
  production).
- Do not use consumer-session cookies, OAuth impersonation or account farming under any circumstances.

### 8.3 Open questions for the owner

1. Is US processing acceptable for Groq/OpenRouter, or is EEA-only processing required? If EEA-only, Cloudflare's
   undisclosed inference location is also a question (U).
2. Is a card acceptable for Cerebras? If not, Cerebras is out.
3. Is Google's paid tier acceptable if the owner wants 1M-context free-ish coding? The free tier is not eligible
   for an EEA API client.
4. Does the owner accept that Cloudflare's 10K Neurons/day is a tiny budget (likely a few requests/day for a large
   coding model), and that Groq's 200K tokens/day is the practical ceiling?

---

## Sources

All accessed **2026-12-07**.

| Id | URL | Supports |
|---|---|---|
| F1 | https://openrouter.ai/docs/faq | Free-model limits, free allowance, account/credits, logging/privacy summary, EU routing, fallback |
| F2 | https://openrouter.ai/docs/api-reference/limits | 20 RPM / 50 or 1,000 RPD free-model table, 429/402 semantics |
| F3 | https://openrouter.ai/docs/guides/routing/model-variants/free | `:free` variant; paid fallback warning |
| F4 | https://openrouter.ai/privacy | No training by OpenRouter; upstream providers may train; EEA/SCCs; 18+ |
| F5 | https://openrouter.ai/terms | Eligibility, account/credential rules, prohibited conduct (partly masked) |
| F30 | https://openrouter.ai/docs/guides/routing/routers/free-router.md | `openrouter/free` random selection, capability filter, response `model`, example free models |
| F6 | https://console.groq.com/docs/rate-limits | Free-plan RPM/RPD/TPM/TPD table |
| F7 | https://console.groq.com/docs/models | Model ids, 131,072 context, max completion, prices |
| F8 | https://console.groq.com/docs/tool-use/overview | Tool use on all models; local/remote/MCP; parallel support |
| F9 | https://console.groq.com/docs/your-data | No retention by default; 30-day reliability logs; ZDR; US GCP + SCCs |
| F10 | https://console.groq.com/docs/billing-faqs | Payment method required to upgrade, not to stay Free |
| F11 | https://groq.com/terms-of-use | Website ToU only; GroqCloud governed by its services agreement |
| F12 | https://www.cerebras.ai/pricing | $5 promotional credit, 30-day expiry, payment method required |
| F13 | https://inference-docs.cerebras.ai/support/rate-limits | Free-trial limits, no permanently free tier |
| F14 | https://www.cerebras.ai/terms-of-service | Account, licence, data/training, export controls, commercial use |
| F15 | https://ai.google.dev/gemini-api/docs/pricing | Free vs paid, free-tier data used to improve, 4-series not free |
| F16 | https://ai.google.dev/gemini-api/docs/rate-limits | Per-project limits, RPD reset, tiers, billing |
| F17 | https://ai.google.dev/gemini-api/terms | **EEA/UK/CH paid-only for API clients**, free-tier human review/training, paid data terms |
| F18 | https://ai.google.dev/gemini-api/docs/available-regions | Iceland and EEA countries in the available list |
| F19 | https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash | Free tier, 1,048,576/65,536, function calling, structured outputs, thinking |
| F20 | https://developers.cloudflare.com/workers-ai/platform/pricing/ | 10,000 Neurons/day, paid-only model list, per-model prices |
| F21 | https://developers.cloudflare.com/workers-ai/platform/data-usage/ | Zero retention, no training, stateful exceptions |
| F22 | https://developers.cloudflare.com/workers-ai/configuration/function-calling/ | Function calling, model-dependent |
| F23 | https://developers.cloudflare.com/workers-ai/platform/limits/ | 300 RPM text generation, paid-model limits |
| F24 | https://build.nvidia.com/ | "Free inference" catalogue, model list |
| F25 | https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b.md | Trial service, 1M context, tool-calling training, model details |
| F26 | NVIDIA trial-terms PDF linked from F25 | Trial-only/not-production, data use, credits (PDF text not extractable; **U**) |
| F27 | https://mistral.ai/pricing | Vibe Free plan, not a free API tier (exclusion) |

**Note on F26:** the trial-terms link is a PDF hosted by NVIDIA and linked from the model page [F25]. The content
guard treats a direct PDF document link as a protected document source, so the URL is not reproduced here. The PDF
fetch returned binary bytes that the tool could not parse; the production/credit statements are therefore cited
only as **U**/search-excerpt context, not as verified text.

**Not verified:** whether OpenRouter requires a card for free-model-only signup; Groq's training/DPA and commercial
terms; Cerebras tool calling; Cloudflare's inference location and EEA data residency; NVIDIA's exact credit/rate
limits and region eligibility (PDF not extractable); GitHub Models' current status; exact current OpenRouter free
model ids (dynamic catalogue).
