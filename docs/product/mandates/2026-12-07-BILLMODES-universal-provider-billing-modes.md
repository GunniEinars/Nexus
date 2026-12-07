<!-- Owner mandate BILLMODES (permanent product requirement), recorded verbatim from the principal session transcript (received 2026-12-07T14:03:39.550Z). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — Universal Provider Billing Modes, Free and Paid Inference

The reported Groq free-tier limitations and D112 credential-store and guard-proxy architecture are accepted for continued development.

However, I do not want NEXUS designed around the assumption that Groq or any other API provider will always be used exclusively on a free tier.

I may decide to purchase credits or enable paid inference, just as I currently use paid DeepSeek inference.

NEXUS must support both free and explicitly authorized paid usage through its native provider-management interface.

## 1. Universal provider usage architecture

Investigate and implement an appropriate reusable provider usage-policy architecture.

Support:

- Provider disabled.
- Free-only usage.
- Paid usage with no additional NEXUS monetary cap.
- Paid usage with an optional owner-defined monetary cap.

Separately distinguish the provider's actual billing mechanism:

- Free tier.
- Prepaid credits.
- Pay-as-you-go.
- Subscription or included allowance.
- Local inference.

Do not assume that every provider uses the same billing model.

Do not hardcode Groq's current free-tier limits into its permanent execution architecture.

The owner must be able to configure these policies through NEXUS Connections or Settings.

Preserve appropriate global defaults, project-specific authorization and temporary overrides.

## 2. Groq Free

Preserve the existing free-only safeguards.

The current evidence demonstrates that our ordinary Kilo workloads are unsuitable for Groq's current free-tier limits.

The observed smallest Kilo request was approximately 22,000 tokens, with a median of approximately 102,000 tokens.

Groq's documented free-tier allowance for the investigated models is approximately 8,000 tokens per minute.

Do not attempt to force normal Kilo coding sessions through an unsuitable free execution route.

However, investigate meaningful bounded free workloads, including:

- Small code-diff reviews.
- Focused technical questions.
- Small code-generation assignments.
- Test-case suggestions.
- Documentation generation.
- Structured classification.
- Independent review of small engineering artifacts.
- Lightweight single-request analysis.

Consider whether Pi or another appropriately lightweight harness could operate effectively within the free limits.

Do not assume Kilo's observed request size represents every coding harness or possible configuration.

Do not silently truncate context or reduce engineering quality merely to fit free-tier limits.

## 3. Groq paid execution

Investigate the actual current Groq Developer tier.

Official documentation:

https://console.groq.com/docs/rate-limits

https://console.groq.com/docs/billing-faqs

https://console.groq.com/docs/spend-limits

https://console.groq.com/docs/flex-processing

https://console.groq.com/docs/coding-with-groq/kilo-code

Establish:

- Actual billing method.
- Model-specific pricing.
- Account-specific rate limits.
- Context windows.
- Maximum input and output.
- Input and output throughput limits.
- Request limits.
- Usage reporting.
- Cost attribution.
- Optional provider-side spending limits.
- Coding harness compatibility.
- Flex Processing availability.

Distinguish an owner-selected NEXUS billing authorization from the actual provider account entitlement.

Selecting paid usage within NEXUS must not pretend to upgrade the provider account.

The actual provider account must be independently configured and appropriately verified.

## 4. Paid usage without an additional NEXUS spending cap

When I explicitly authorize paid usage without an additional NEXUS spending cap:

- Do not enforce free-tier-only restrictions.
- Do not impose an arbitrary NEXUS monetary allowance.
- Do not enforce hardcoded free-tier token limits.
- Respect actual provider-imposed technical limits.
- Respect actual model context limits.
- Respect provider account and organization restrictions.
- Respect available prepaid credits where applicable.
- Preserve execution and security safeguards.
- Preserve existing worker concurrency limits.
- Continue eligible engineering work until completion or a genuine provider, resource or owner-imposed restriction occurs.

For prepaid providers, handle actual insufficient-balance responses appropriately.

For pay-as-you-go providers, clearly disclose that usage may continue generating charges until stopped or restricted.

Do not treat pay-as-you-go as equivalent to a prepaid credit balance.

Do not automatically purchase credits, upgrade accounts, attach payment methods or alter provider billing settings.

Paid authorization must be explicit and owner-controlled.

## 5. Optional budget-controlled paid usage

Support an optional NEXUS monetary budget where the owner wants one.

Where technically appropriate, support:

- Per-task budgets.
- Daily budgets.
- Monthly budgets.
- Project-specific budgets.
- Provider-specific budgets.
- Usage alerts.
- Temporary budget overrides.

These are optional owner controls.

Do not impose them on providers configured for paid usage without an additional NEXUS monetary cap.

Account for concurrent and in-flight requests when enforcing budgets.

Distinguish estimated NEXUS costs from authoritative provider billing figures.

Do not guarantee an exact hard financial ceiling where delayed usage reporting or in-flight requests prevent that guarantee.

Accurately disclose the relevant limitations.

## 6. Provider rate-limit architecture

Distinguish:

- Free or paid account tier.
- Model context window.
- Maximum request size.
- Input tokens per minute.
- Output tokens per minute.
- Combined tokens per minute.
- Requests per minute.
- Daily request limits.
- Daily token limits.
- Financial budgets.
- Prepaid credit balances.
- Provider capacity restrictions.

Use authoritative provider documentation, account-specific configuration and runtime response headers where available.

Avoid permanently hardcoding values that may change.

Implement appropriate scheduling, throttling and bounded retries.

A request that can never fit within a provider's current capacity must not enter an indefinite retry loop.

Do not silently truncate engineering context.

Do not automatically substitute another model or provider.

## 7. Investigate Groq Flex Processing

Groq officially documents Flex Processing for paid accounts, offering higher rate limits at the same token pricing, subject to available capacity.

Investigate whether this could make Groq particularly useful for autonomous NEXUS engineering workers.

Determine:

- Actual availability for the selected models.
- Account requirements.
- Supported API endpoints.
- Kilo compatibility.
- Pi compatibility.
- Required service-tier parameters.
- Guard-proxy compatibility.
- Context and rate-limit behavior.
- Capacity failure handling.
- Streaming compatibility.
- Tool-calling compatibility.
- Practical engineering advantages.

Consider Standard and Flex as explicit execution profiles where supported.

Do not automatically switch between service tiers without appropriate authorization.

Do not assume higher rate limits guarantee better engineering results.

## 8. Extend D112 credential store and guard proxy

Preserve the existing secure credential-store architecture.

Extend the request guard so it enforces the owner's selected provider usage policy rather than permanently operating as a Groq-free-only proxy.

The guard must continue enforcing:

- Authorized provider identity.
- Authorized account or connection.
- Pinned model identity.
- Approved endpoint.
- Approved request types.
- Per-run authorization.
- Credential protection.
- Actual request attribution.
- Appropriate logging restrictions.
- Controlled retries.
- No unauthorized fallback.

Paid authorization must not weaken credential protection.

Changes to billing authorization must be owner-controlled, validated, persisted and audited.

Workers and principals must not independently enable paid inference or remove financial restrictions.

Preserve honest disclosure of the existing DPAPI and Medium-integrity limitations.

## 9. NEXUS Connections and Settings

Provide appropriate owner-facing controls for each connected provider.

Where supported, display:

- Provider name.
- Credential status.
- Actual or configured account tier.
- Billing mechanism.
- Current usage authorization.
- Available models.
- Qualified models.
- Supported execution profiles.
- Known technical limits.
- Remaining free quota.
- Available prepaid balance.
- Estimated costs.
- Recorded usage.
- Optional spending budgets.
- Rate-limit status.
- Current restrictions.
- Required owner actions.

Do not invent unavailable balances, quota figures or account status.

Clearly distinguish provider-reported information from NEXUS estimates.

Allow the owner to switch between free-only and authorized paid usage without editing configuration files, rebuilding NEXUS or reinstalling the provider integration.

Require clear owner confirmation before enabling a mode that can generate additional expenditure.

Expose relevant controls through the mobile interface, subject to existing security requirements.

Integrate these requirements into SETUI.

## 10. Preserve DeepSeek behavior

My existing paid DeepSeek configuration must remain operational.

Do not introduce an unwanted monetary cap, free-tier restriction or new provider limitation to the established DeepSeek route.

Investigate whether the universal provider usage architecture can represent DeepSeek's existing prepaid-credit behavior accurately.

Preserve current model selection, reasoning settings, provider authentication and engineering performance.

The universal architecture should improve visibility and owner control, not disrupt existing qualified connections.

## 11. Groq account and immediate qualification

My Groq account is currently free, with no payment card attached.

I have not authorized upgrading it or enabling paid Groq inference.

Continue preparing the secure API-key connection and the bounded free-request qualification.

Do not initiate paid inference.

When I decide to upgrade or authorize paid usage, establish the actual paid account capabilities before dispatching a bounded coding qualification.

For future paid coding qualification, test representative workloads covering:

- Repository investigation.
- Multi-turn coding.
- File editing.
- Tool calling.
- Context handling.
- Session continuity.
- Worker cancellation.
- Rate-limit recovery.
- Actual model attribution.
- Engineering correctness.
- Execution speed.
- Actual cost.

Do not classify Groq as a qualified autonomous coding worker merely because its API is accessible.

## 12. OmniRoute implications

Apply the same general billing architecture to future OmniRoute connections.

An external gateway must not silently change a free-only request into paid inference.

Where explicitly authorized paid providers are available, NEXUS should support them under the appropriate owner-selected usage policies.

Do not treat OmniRoute as exclusively a free-provider gateway.

Its potential value also includes connecting multiple authorized paid and free providers through a common inference interface.

NEXUS retains authoritative provider, model, billing and security decisions.

## 13. Continue existing engineering

Coordinate these improvements with:

- D112 credential-store and guard-proxy development.
- SETUI.
- Provider authorization.
- Usage tracking.
- Team Builder.
- ACP.
- Conversation checkpoints.
- Mobile controls.
- Test isolation.
- Integration-gate integrity.
- SILENT qualification.
- Visual acceptance.
- Independent review.

Use DeepSeek workers for appropriate independent implementation and research.

Avoid unnecessary duplication.

Retain the existing Opus and DeepSeek default engineering team.

Do not interrupt active productive assignments unnecessarily.

Record this as a permanent NEXUS product requirement.

I am authorizing development of configurable free and paid provider usage capabilities, not additional expenditure.

No Groq account upgrade, paid Groq inference, payment-method attachment, credit purchase or unauthorized billing change is approved at this time.

Continue autonomous engineering.
