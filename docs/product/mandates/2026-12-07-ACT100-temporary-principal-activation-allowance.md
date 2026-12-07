<!-- Owner mandate ACT100, recorded verbatim from the principal session transcript (received 2026-12-07T08:03:10.710Z). Never edit; interpretations go to docs/DECISIONS.md. -->

# Additional Owner Authorization — Principal Activation Allowance

This is an addendum to the comprehensive morning engineering mandate already provided. All previous instructions remain in force except for the specific activation allowance decision below.

## 1. Immediate authorization

I do not want productive autonomous engineering blocked until midnight because of the previous Python infrastructure failure.

I authorize increasing today's dcc-auto principal activation limit from 40 to 100.

Before applying this change:

- Verify the actual current activation count.
- Verify the reset time and timezone.
- Confirm that the underlying infrastructure failure has been resolved.
- Confirm that both supervisors and the relevant services are healthy.

Apply the allowance adjustment without unnecessarily restarting healthy services or interrupting active engineering work.

Resume eligible autonomous principal activity immediately.

This is a temporary owner-authorized allowance for today's development.

Do not permanently increase the default allowance or automatically extend today's authorization into subsequent days.

## 2. Permanent owner-configurable activation controls

Implement an appropriate owner-configurable principal activation allowance within NEXUS Settings or the relevant project configuration.

The owner should be able to:

- View the daily activation allowance.
- View activations consumed and remaining.
- View the reset time and timezone.
- Inspect activation history.
- Understand the reason for each activation.
- Identify infrastructure-related failed activations.
- Temporarily increase or decrease the allowance.
- Configure an appropriate permanent default.
- Pause further autonomous principal activations.

Consider exposing these controls through the mobile interface as well.

## 3. Infrastructure circuit breaker

Repeated identical infrastructure failures must not unnecessarily exhaust the principal activation allowance.

Implement an appropriate circuit breaker that distinguishes:

- Productive engineering activity.
- Legitimate engineering correction cycles.
- Failed infrastructure startup attempts.
- Temporary network unavailability.
- Authentication failures.
- Provider outages.
- Quota exhaustion.

Repeated infrastructure failures should trigger a recoverable blocked condition rather than uncontrolled principal activation.

Preserve accurate accounting of actual provider usage.

Do not conceal or discard real inference consumption.

## 4. Preserve existing restrictions

The temporary activation allowance increase does not authorize:

- Additional expenditure.
- Paid inference fallback.
- Subscription upgrades.
- Provider substitutions.
- Reasoning escalation.
- Increased concurrency beyond existing controls.
- Security-profile changes.
- Unlimited autonomous execution.

All actual provider subscription limits remain in force.

Preserve Opus 5.5 at native Medium and DeepSeek Flash at native High.

## 5. Continue engineering

Record this temporary owner authorization in the permanent mandate registry.

Do not interrupt existing productive engineering assignments unnecessarily.

Continue the comprehensive morning roadmap, including the infrastructure recovery assessment, ACP integration, checkpoints, operational qualification, visual acceptance, independent review and OmniRoute trial preparation.

Proceed.
