Delegated mission R17 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate BILLMODES §2, §3, §6, §7, §10): authoritative facts on provider billing and limits for the universal provider usage policy.

Tracked by goal **G-R17-billing** (level mission, mandate BILLMODES). Its criterion is the merge of R17A.

The rules of mission R4 apply.
- **Research only:** no inference, no account access, no installation.
- Reading public pages and the installed CLIs' `--help` is allowed.
- Cite every URL fetched, with the access date; mark anything you did not fetch as unverified.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R17A** | Provider billing and limits research | new `docs/research/providers/BILLING_AND_LIMITS.md` | — |

## R17A

Facts that NEXUS's provider usage policy (D113) must represent without hardcoding them.

1. **Groq** (official pages: `console.groq.com/docs/rate-limits`, `/billing-faqs`, `/spend-limits`, `/flex-processing`,
   `/coding-with-groq/kilo-code`, `/models`, and the pricing page):
   - **Free and Developer tiers:** how each is billed (pay-as-you-go or prepaid?), and the model-specific pricing,
     input and output per million tokens, for `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and
     `qwen/qwen3.8-27b`.
   - **Developer limits per model:** RPM, RPD, TPM, TPD, and the separate input and output TPM if documented.
   - **Usage and limit reporting:** the `x-ratelimit-*` response headers with their exact names, and the usage
     dashboard.
   - **Spend limits:** how a provider-side spend limit is set and what happens when it is reached.
   - **Flex Processing:**
     - its availability per model and plan, and the exact parameter (`service_tier`) and its values;
     - capacity-failure behaviour (status code and error type);
     - streaming and tool-calling support.
   - **Kilo:** the official Kilo Code integration (provider id, base URL, configuration), and whether Kilo can pass
     `service_tier`.
2. **DeepSeek** (official pages): how the API is billed (prepaid balance?), what happens on insufficient balance
   (status code and message), whether a balance endpoint exists (path, fields), and the pricing for the model NEXUS
   uses (`deepseek-flash`, or the current id).
3. **Pi and lightweight harnesses.** Read `docs/research/lightweight-harnesses.md`. From the Pi coding agent's official
   source or documentation, establish:
   - its system prompt and tool-definition size, in characters or tokens;
   - whether a single bounded task fits about 7,000 tokens per request at Groq Free's 8,000 TPM.
   No installation.
4. **A configuration shape** for D113: per provider, the billing mechanism, plans, per-model limits with their
   sources and dates, and pricing with its source and date. Mark which values can be read at runtime (headers,
   endpoints) and which must come from the documentation.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
