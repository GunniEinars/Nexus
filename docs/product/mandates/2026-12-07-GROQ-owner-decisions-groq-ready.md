<!-- Owner mandate GROQ, recorded verbatim from the principal session transcript (received 2026-12-07T13:47:03.256Z). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — MORN / ACT100 / SETUI Owner Decisions, Groq Account Ready and Continued Engineering

The morning checkpoint is accepted for continued development.

The reported resilience, ACP qualification, conversation checkpoint implementation, runtime independence and activation controls represent meaningful progress.

Continue according to the following owner decisions.

## 1. GroqCloud — owner account is now ready

I have personally created a GroqCloud account and authenticated using my Google account.

The GroqCloud console is currently open in my Chrome browser.

My account displays Personal / Default Project.

I have not:

- Added a payment card.
- Enabled paid services.
- Purchased credits.
- Created an API key.
- Configured an external inference gateway.

The console is ready for API-key creation.

You no longer need to wait for me to create the Groq account.

Prepare the appropriate secure credential configuration and then guide me through the remaining API-key creation and connection procedure.

I will personally create and enter the API key.

Do not ask me to paste the API key into an AI conversation.

Do not expose the key through terminal history, task prompts, logs, screenshots, environment diagnostics or worker-accessible configuration.

Do not access my Chrome authentication cookies or Google credentials.

Do not enable billing or accept additional paid services.

My current GroqCloud interface advertises the following models:

- GPT-OSS 120B.
- GPT-OSS 20B.
- Qwen 3.8 27B.

The interface identifies these models as supporting reasoning and function calling/tool use.

Investigate their actual availability, official model identifiers, free-tier limits, coding capabilities and compatibility with our engineering harnesses.

Do not assume that every advertised model is available under my current account entitlement.

## 2. Morning recovery

Accept the reported real-world interruption evidence.

The infrastructure survived Modern Standby with unchanged process identities, no lost work and no duplicate execution.

Preserve the evidence.

Do not classify recovery of active engineering tasks during actual network interruption as operationally qualified solely from this event, because no tasks were running.

Retain the simulated outage evidence and distinguish it from actual native operational qualification.

Continue remaining proportionate qualification of D105.

Do not deliberately interrupt my live workstation connectivity while I am working.

## 3. Principal activation controls

Preserve today's temporary 100-activation allowance.

The permanent default remains 40 unless I explicitly change it.

Accept the reported desktop implementation.

Continue implementing the remaining owner-facing controls.

The owner must be able to manage operational settings directly through NEXUS rather than relying on manual configuration edits or coding-agent assistance.

Ensure that the activation control architecture supports:

- Global defaults.
- Project-specific overrides.
- Temporary overrides.
- Permanent defaults.
- Activation history.
- Activation reasons.
- Consumed and remaining allowance.
- Reset time and timezone.
- Pause and resume.
- Appropriate mobile controls.

Preserve the D105 infrastructure circuit breaker.

Verify that the breaker prevents repeated infrastructure-related activation waste without incorrectly blocking legitimate engineering correction cycles.

Do not conceal actual provider consumption.

## 4. SETUI — complete operational settings

Review the existing SETUI audit.

Continue R15B and address the remaining file-only operational controls.

Prioritize:

- Provider permissions.
- Retry policies.
- Recovery policies.
- Quota reserves.
- Global worker capacity.
- Project-specific worker capacity.
- Model selection.
- Reasoning profiles.
- Execution profiles.
- Autonomous engineering permissions.
- Temporary resource overrides.

All ordinary owner-adjustable operational settings must be accessible through the native application.

Use appropriate global defaults and project-specific overrides.

Expose relevant controls through the mobile interface.

Settings changes must be validated, persisted, audited and applied without unnecessary service restarts.

Clearly distinguish settings that genuinely require a controlled restart.

Security-sensitive settings must retain appropriate owner authorization and validation mechanisms.

The interface must not allow unsafe or unsupported configuration combinations.

Do not duplicate existing functionality.

Apply this principle to future provider connections, including Groq and OmniRoute.

## 5. ACP qualification

Accept the reported real Kilo ACP mode0 operational qualification.

Preserve the actual QACP1 evidence.

Continue R15A message coalescing.

Ensure the event architecture provides sufficient engineering visibility without excessive database growth.

Preserve important structured events and session identity.

Do not discard security-relevant or acceptance-relevant evidence merely to reduce event volume.

Accurately disclose that ACP qualification currently applies to mode0.

Do not present unqualified restricted execution profiles as supported.

## 6. Conversation checkpoints

Accept the reported successful real-session checkpoint creation.

Continue completing the existing checkpoint roadmap.

Investigate and implement appropriate restore, resume and fork capabilities where actually supported by each harness.

Preserve:

- Session identity.
- Project identity.
- Task identity.
- Associated source state.
- Relevant worktree.
- Provider and model attribution.
- Security profile.
- Owner-visible history.
- Recovery semantics.

Do not imply that restoring conversation state automatically restores source files or worktree state.

Distinguish these operations clearly.

Require appropriate owner confirmation for destructive restoration.

Unsupported harness capabilities must remain clearly identified.

## 7. Test isolation — permanent engineering requirement

The D110 incident demonstrates that automated test execution could affect live NEXUS operational state.

Accept the reported correction, but establish a permanent test isolation requirement.

All automated tests must be isolated from live NEXUS operational resources by design.

Audit relevant test execution paths for accidental inheritance of:

- Live data roots.
- Live databases.
- Live scheduler state.
- Live slot files.
- Live supervisor state.
- Live process ownership information.
- Live API endpoints.
- Real provider credentials.
- Live project worktrees.
- Other sensitive operational resources.

Use appropriate temporary or synthetic test environments.

Tests must not mutate live operational resources unless they are explicitly designated controlled native operational qualification procedures with appropriate safeguards.

Add regression coverage proving that test execution cannot accidentally modify live scheduler state.

Include meaningful negative controls.

Investigate whether protected live-state markers or explicit test-environment validation would provide additional protection.

Apply the evidence ledger and targeted mutation testing where useful.

Ensure that this class of defect cannot recur through ordinary test execution.

## 8. Scope enforcement and integration discipline

Accept D102 and the reported 7-of-7 mutation result.

Maintain the pre-integration scope gate.

The reported process mistakes involving integration before the gate and modification of files during an active gate must be addressed systematically.

Require that integration and promotion evidence applies to the exact candidate being reviewed.

Investigate whether the integration gate should bind its evidence to an immutable candidate tree or equivalent source identity.

If relevant candidate files change while a gate is executing, invalidate or rerun the affected gate.

Do not integrate or promote a candidate on the basis of tests run against a different source state.

Use the evidence-ledger architecture where appropriate.

Do not rely solely on principal discipline when a practical enforceable mechanism is available.

## 9. Privacy guard decision

I approve investigating and implementing a more precise privacy guard to resolve the reported false positive that prevents workers from using the heavy test lane.

This authorization is limited to correcting inaccurate detection.

It does not authorize disabling the privacy guard or weakening its intended security guarantees.

The proposed statement-level matching approach may be suitable, but verify it against actual source and realistic negative controls.

Demonstrate that:

- The identified harmless comment no longer blocks legitimate testing.
- Actual prohibited behavior remains detectable.
- Relevant multi-statement cases are not accidentally permitted.
- Alternative representations of prohibited behavior remain appropriately covered.
- Existing privacy protections are preserved.
- Legitimate restricted-worker test execution succeeds.

Preserve honest disclosure of any cooperative or heuristic limitations.

If the proposed narrower matching rule introduces unacceptable false negatives, revise the approach or retain the existing protection until a sound correction is available.

Record the actual security-policy change and qualification evidence.

---

# PART B — GROQ AND OMNIROUTE INTEGRATION

## 10. Groq — investigate direct and gateway connectivity

Now that my Groq account exists, investigate two complementary architectures.

### Architecture A — Direct Groq connection

NEXUS uses the existing Kilo custom-provider architecture or another appropriately qualified compatible harness to connect directly to Groq's official inference API.

### Architecture B — OmniRoute connection

NEXUS connects to an optional OmniRoute gateway, which provides authorized inference connectivity to Groq and potentially additional legitimate free providers.

Compare these approaches against our actual architecture.

Evaluate:

- Implementation complexity.
- Security.
- Credential protection.
- Billing enforcement.
- Tool-calling compatibility.
- Model attribution.
- Quota visibility.
- Request limits.
- Context management.
- Reliability.
- Maintenance.
- Owner experience.
- Resource consumption.

If direct Groq connectivity provides the simplest secure initial qualification, do not unnecessarily make OmniRoute a prerequisite for using Groq.

However, retain OmniRoute as a potentially valuable multi-provider gateway.

The architecture should support both approaches if their respective engineering value justifies them.

Do not duplicate existing provider or harness functionality.

NEXUS remains the authoritative engineering orchestrator.

## 11. Groq account entitlement and model selection

Verify the actual current free-tier offering using Groq's authoritative documentation and my account information where appropriate.

Investigate the models displayed in my GroqCloud console:

- GPT-OSS 120B.
- GPT-OSS 20B.
- Qwen 3.8 27B.

For each, establish:

- Official model identifier.
- Actual free-tier availability.
- Account-specific entitlement.
- Requests per minute.
- Requests per day.
- Tokens per minute.
- Tokens per day.
- Context window.
- Maximum output.
- Reasoning controls.
- Tool-calling support.
- Structured response support.
- Streaming support.
- Coding suitability.
- Compatibility with Kilo.
- Compatibility with Pi.
- Actual billing behavior.

Do not assume all three models share the same limits.

Recommend one model for the initial synthetic engineering qualification.

Consider whether a stronger model with a lower request allowance or a smaller model with a higher allowance offers greater practical engineering value.

Do not select a model based solely on parameter count or marketing claims.

## 12. Secure Groq API-key creation

Prepare the required credential configuration before asking me to create the API key.

Provide exact owner-facing steps.

Prefer an appropriately secured NEXUS Connections interface or the official gateway credential interface where technically appropriate.

The API key must not be:

- Pasted into an AI conversation.
- Stored in source control.
- Included in task prompts.
- Included in worker handbacks.
- Printed in terminal output.
- Written to ordinary logs.
- Exposed through screenshots.
- Accessible to unauthorized workers.

Respect G21.

Investigate how a restricted worker can perform authorized inference without receiving unnecessary access to the underlying provider credential.

If the existing NEXUS credential architecture cannot securely support the proposed connection, identify that limitation and recommend the smallest appropriate correction.

Do not silently weaken credential protection merely to complete the Groq trial.

Notify me when the secure input interface or exact owner setup procedure is ready.

My browser is already open to GroqCloud.

## 13. OmniRoute — controlled external gateway trial

I approve proceeding toward the proposed controlled external OmniRoute trial.

Groq is the initial provider.

OpenRouter remains a secondary candidate.

Do not begin with multiple providers or broad automatic routing.

Initial qualification should use:

- One provider.
- One explicitly approved free account.
- One pinned coding-capable model.
- One compatible Kilo execution configuration.
- One bounded synthetic engineering assignment.

The trial must not consume additional paid resources.

Prepare the exact verified user-local installation procedure for OmniRoute 3.8.55 or an appropriately justified verified release.

Original upstream:

https://github.com/cheaper-inference/OmniRoute

Official npm listing:

https://www.npmjs.com/package/omniroute

Preserve the existing upstream provenance findings.

Explicitly disclose that the tag itself is unsigned while the npm package provenance and integrity were verified.

Use a dedicated user-local installation location.

No global npm installation, administrator elevation, system PATH modification or unrelated dependency installation is authorized.

Establish:

- Loopback-only binding.
- Protected administrative credentials.
- Encrypted credential storage.
- Appropriate encryption-key protection.
- Separate worker-facing credentials.
- Silent operation.
- Controlled startup and shutdown.
- Clear health status.
- Clean removal and rollback.

Present the exact owner installation steps and any genuine additional authorization requirements.

Do not proceed with live inference merely because the gateway is installed.

## 14. NEXUS free-only request guard

Accept the finding that OmniRoute STRICT_ZERO_COST does not cover every execution path.

NEXUS must enforce its own free-only authorization policy.

Implement or prepare the smallest technically sound request guard suitable for the trial.

The guard must enforce:

- Approved provider identity.
- Approved account or connection.
- Pinned model identity.
- Approved inference endpoint.
- Approved request type.
- Verified free-only entitlement.
- No paid fallback.
- No unauthorized model substitution.
- No unauthorized provider substitution.
- Controlled retries.
- Appropriate quota limits.
- Actual request attribution.

Reject unauthorized explicit model routes, custom combinations, fallback behavior and alternate endpoints.

Do not rely solely on upstream route labels or gateway configuration.

Do not allow workers to bypass the guard through another available gateway endpoint.

Verify that management credentials and upstream API keys remain unavailable to unauthorized workers.

Use synthetic test requests and mock provider endpoints for negative controls before enabling live inference.

Investigate whether this free-only request policy can become a reusable NEXUS capability for direct providers as well as external inference gateways.

Do not claim complete billing enforcement if the chosen architecture permits an uncontrolled alternative request path.

## 15. Groq and OmniRoute qualification

Verify the actual Groq account entitlement and selected model.

Do not assume that all advertised free limits apply universally to every model or account.

Verify:

- Pricing.
- Usage limits.
- Request limits.
- Token limits.
- Context limits.
- Tool calling.
- Data handling.
- Third-party gateway eligibility.
- Billing behavior at quota exhaustion.

Prepare one bounded synthetic Kilo engineering assignment.

Measure:

- Correctness.
- Task completion.
- Tool-calling reliability.
- Structured event compatibility.
- Context handling.
- Actual model identity.
- Inference request consumption.
- Token consumption.
- Wall-clock duration.
- Principal correction effort.
- Free quota consumption.

Where useful, design the qualification so that direct Groq and OmniRoute-backed execution can eventually be compared under equivalent conditions.

Do not run repeated inference experiments merely to collect unnecessary benchmark data.

Before executing live inference, report the verified account and route configuration and remaining owner authorization requirements.

No paid inference is authorized.

## 16. Future Connections and Team Builder experience

Investigate how Groq and OmniRoute should appear within the existing NEXUS interface.

I want the finished application to allow me to manage legitimate free inference resources without manually editing configuration files.

Where supported, expose:

- Provider connection status.
- Gateway availability.
- Available models.
- Qualified coding models.
- Free-tier entitlement.
- Request limits.
- Token limits.
- Remaining quota.
- Reset time.
- Rate-limit status.
- Billing policy.
- Security compatibility.
- Required owner actions.

Consider appropriate owner-facing actions for:

- Connecting a provider.
- Securely entering an API key.
- Verifying a connection.
- Selecting an authorized model.
- Setting quota reserves.
- Enabling or disabling a provider.
- Assigning a provider to an engineering team.
- Revoking a connection.

Sensitive credential values should not be displayed in ordinary settings or mobile views.

Do not classify a discovered model as a qualified engineering worker without actual evidence.

The default Opus and DeepSeek engineering configuration remains unchanged.

## 17. Strategic free-inference direction

The objective is to make NEXUS capable of accessing additional legitimate inference resources economically.

I am particularly interested in the possibility of using capable free cloud models for:

- Repository investigation.
- Research.
- Routine implementation.
- Unit-test generation.
- Documentation.
- Independent code review.
- Straightforward bug fixes.
- Supporting engineering roles.

More demanding engineering continues to use the established Opus and DeepSeek configuration.

Do not assume that a free model is suitable for autonomous engineering simply because it supports reasoning or tool calling.

Require actual qualification evidence.

Do not pursue unofficial account rotation, account farming, unauthorized subscription reuse or provider-policy circumvention.

OmniRoute and Groq remain optional capabilities.

They must not unnecessarily delay completion of the first usable NEXUS release.

---

# PART C — PRODUCT COMPLETION AND OPERATIONAL ACCEPTANCE

## 18. SILENT — finish qualification

Continue observing R15 from its actual start through completion.

The previous observation gaps mean those earlier windows cannot independently establish full-mission qualification.

Fix or improve observation re-arm reliability where necessary.

Once a complete meaningful multi-agent mission has been observed with zero unwanted console windows and no focus interference, close SILENT.

Do not unnecessarily prolong the investigation after sufficient evidence has been established.

Any future Groq or OmniRoute background processes must also follow the existing silent execution requirement.

## 19. Evidence ledger and engineering verification

Continue applying the R13B evidence-ledger pilot and targeted mutation and invariant testing.

Prioritize:

- Scope enforcement.
- Integration gates.
- Test isolation.
- Runtime recovery.
- Duplicate-dispatch prevention.
- Provider authorization.
- Free-only inference enforcement.
- Activation circuit breakers.
- Security-sensitive configuration.

Preserve the distinction between historical qualification and currently valid evidence.

Avoid unnecessary requalification of unrelated functionality.

Do not introduce elaborate verification overhead for straightforward low-risk changes.

## 20. Visual acceptance — prioritize completion

The refreshed visual package remains outstanding.

I want this completed as a high-priority activity.

Run the refreshed native desktop gallery driver against the actual current application.

Capture meaningful active and idle states.

Include:

- Mission Control.
- Principal Chat.
- Plan mode.
- Goal mode.
- Projects.
- Connections.
- Team Builder.
- Settings.
- Activation controls.
- Worker capacity controls.
- Health panel.
- Runtime and recovery status.
- Conversation checkpoints.
- Integrated terminal.
- Previews.
- File and worktree inspection.
- Engineering workspace.
- Quality.
- Usage views.
- Mobile controls.

Clearly identify remaining visual or functional limitations.

Prepare the consolidated screenshot package for my review.

Do not defer visual acceptance indefinitely while adding optional features.

## 21. Independent security review

Update the independent review package and addendum.

Include:

- G21.
- Codex MXC.
- Dedicated runtime.
- Service recovery.
- Network interruption handling.
- Activation circuit breaker.
- Test isolation.
- Scope enforcement.
- Integration-gate integrity.
- ACP.
- Conversation checkpoints.
- Privacy-guard correction.
- Evidence ledger.

Preserve the actual canonical and promoted runtime identities.

Clearly disclose all remaining security limitations.

Groq and OmniRoute may receive a separate review scope after their controlled integration.

Do not make these optional integrations a blocker for reviewing the existing NEXUS architecture.

Prepare the exact independent-review instructions and identify the remaining owner action.

## 22. Main product priorities

Continue meaningful autonomous engineering.

Prioritize:

1. Complete R15 and integrate the delivered work.
2. Correct and qualify the privacy-guard false positive.
3. Complete remaining SETUI operational controls.
4. Strengthen test isolation and integration-gate integrity.
5. Complete SILENT qualification.
6. Complete remaining conversation checkpoint functionality.
7. Run the refreshed visual acceptance package.
8. Update the independent security review package.
9. Convert existing implemented requirements into operationally qualified capabilities.
10. Prepare the controlled Groq and OmniRoute trial in parallel.

Adjust the execution order according to actual dependencies and technical judgment.

Do not unnecessarily serialize independent work.

Use DeepSeek workers for appropriate parallel implementation and testing.

Personally retain responsibility for security-sensitive architecture, protected modules, integration and final technical acceptance.

## 23. Acceptance reporting

Maintain the comparable 119-row scoreboard.

Current reported status:

- Qualified: 50.
- Implemented, awaiting qualification: 23.
- Partial: 28.
- Not started: 6.
- Waiting on owner: 12.

Maintain separately tracked approved requirements.

Identify which of the 12 owner-dependent requirements are genuinely blocked and which can be prepared further without my intervention.

Do not silently change the denominator.

At the next meaningful checkpoint, report actual progress toward the first usable release, not merely new commits or additional test counts.

## 24. Permanent configuration

Preserve:

- Claude Opus 5.5 at native Medium.
- DeepSeek Flash at native High.
- Automatic reasoning escalation disabled.
- Fable disabled.
- Today's temporary 100-activation allowance.
- Permanent 40-activation default.
- Existing concurrency controls.
- Antigravity per-assignment approval and quota reserve.
- Codex optional, per-assignment and MXC-only.
- Existing provider and billing restrictions.
- Existing security profiles.
- Research-first engineering.
- Free and open-source preference.
- Evidence-based acceptance.

Groq and OmniRoute must not silently replace the existing default engineering team.

## 25. Current authorization and required owner interaction

The following are authorized:

- Continued existing NEXUS development.
- The controlled privacy-guard correction.
- Test isolation and integration-gate improvements.
- SETUI completion.
- Existing operational qualification.
- Groq direct-connect architecture assessment.
- OmniRoute trial preparation.
- Free-only request-guard development and synthetic testing.
- Secure owner-facing credential configuration.
- Preparation of a bounded real inference qualification.

My GroqCloud account has already been created.

Notify me when you are ready for me to create and securely enter its API key.

Do not create accounts or authenticate on my behalf.

Do not enable billing.

Do not perform unauthorized live inference.

Do not install additional dependencies without identifying the required owner authorization.

No automatic paid fallback, subscription upgrade, credit purchase or additional expenditure is authorized.

No administrator elevation, system-wide modification, global npm installation, externally reachable gateway, NEXUS installer, repository push or distribution is authorized.

Record these owner decisions.

Continue autonomous engineering.

Do not stop the wider engineering team while preparing the Groq connection.

The priority remains completing a reliable, polished and independently reviewed first usable NEXUS release.

Proceed.
