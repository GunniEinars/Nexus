<!-- Owner mandate SECDEC, recorded verbatim from the principal session (received 2026-12-05 ~21:55 UTC). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — Owner Security Architecture Decisions

The latest security checkpoint at commit `5a33d7d` and promoted runtime `a56b10732e8d` is accepted for continued development.

The live supervisor state protection and successful restricted-worker capability broker operation are important achievements.

The following owner decisions are authorized.

## 1. Principal execution decision

I approve Option B as the practical intermediate configuration for the current workstation.

The Claude Code principal may remain at Medium integrity using the existing authorized Claude account.

Route execution of agent-written code, test commands, build commands and other untrusted execution to appropriately restricted Low-integrity processes.

Continue implementing the principal's narrowly scoped capability broker operations, including task registration, task-state operations and safe integration.

However, this configuration must not be represented as fully qualified Mode 1.

The Medium-integrity principal remains a trusted component with potential access to owner authority and authoritative supervisor state.

Its compliance with owner-only authorization boundaries remains cooperative rather than fully enforced.

Explicitly document this limitation.

N1 must remain open against Medium-integrity agents until an enforceable boundary is established.

Maintain accurate distinctions between:

- Mode 0 trusted development.
- Restricted workers with a trusted Medium-integrity principal.
- Fully restricted Mode 1.
- Future hardened Mode 2.

Use appropriate naming for the intermediate configuration.

Do not silently downgrade a requested security profile.

## 2. Future principal isolation

Preserve the architectural objective of genuinely isolated principal execution.

NEXUS is intended to operate on different development hosts, including powerful personal computers and appropriately provisioned enterprise environments.

Continue investigating appropriate approaches for:

- Separate execution identities.
- Virtualized execution.
- Isolated credentials.
- Brokered provider access.
- Enforced principal and worker authority separation.
- Controlled network access.

Do not require the current managed workstation to support every hardened deployment capability.

Do not undertake administrator actions or bypass host restrictions.

## 3. Git for Windows authorization

I authorize creating an agent-specific copy of the existing Git for Windows installation, approximately 430 MB, within an appropriate user-accessible NEXUS-managed location.

This authorization is for copying existing installed software, not installing unrelated software.

Verify:

- Source installation authenticity.
- Exact version.
- Licence and applicable copying conditions.
- File integrity.
- Destination permissions.
- Host-independent path discovery.
- Update and maintenance procedures.

Ensure the shared executable installation cannot be modified by restricted agents.

Avoid unnecessary duplicate executable copies per worker where a protected shared installation is appropriate.

Preserve the original owner Git installation.

Maintain the existing protections against Git Bash shared namespace interference.

## 4. DeepSeek credentials

Do not introduce a new dedicated paid or spend-capped DeepSeek key at this stage.

Preserve the existing authorized direct DeepSeek route.

Investigate credential brokering and stronger execution identity separation as future architectural improvements.

Document the remaining credential exposure between Low-integrity agents.

Do not claim individual credential isolation where it does not exist.

No additional expenditure or billing arrangements are authorized.

## 5. Escaped process finding N6

Continue investigating the remaining process-ownership gap.

The current parent-chain and creation-time mitigation is useful, but an escaped process whose launching shell has exited may remain undetected.

Investigate whether process escape can be prevented reliably.

Evaluate appropriate interpreter discovery, supported executable alternatives, process creation mechanisms, job-object behavior and ownership tracking.

Use authoritative documentation and existing proven implementations where appropriate.

Do not indiscriminately terminate unrelated user processes.

Qualify cancellation, emergency stop and supervisor recovery against the actual supported process architectures.

Preserve honest residual-risk classifications if complete prevention is not currently feasible.

## 6. Complete security remediation

Continue the outstanding security work, including:

- Principal capability broker operations.
- Restricted execution of agent-written code.
- Safe integration.
- Remaining gateway findings G6e–h.
- Provider and billing authorization.
- Owner authority protection.
- Process ownership and recovery.
- Security profile enforcement.
- Adversarial operational qualification.

Review all applicable execution paths.

Do not rely exclusively on cooperative principal instructions for capabilities claimed to be enforced.

Use DeepSeek workers for appropriate parallel implementation, research and testing.

Personally retain responsibility for security architecture, integration and final qualification.

## 7. Runtime service independence

The detached API service is an encouraging improvement.

Qualify whether the API and supervisor services remain operational when the development coding session ends.

Establish reliable application-owned runtime startup, discovery, health checking, restart and recovery.

The finished NEXUS application must not require the owner to manually restart its API from a development terminal during normal operation.

## 8. Independent re-review

Prepare the updated independent security and architecture review package when the current remediation work is complete.

For every original and newly discovered finding, document:

- Original finding.
- Current classification.
- Remediation.
- Relevant source and commits.
- Unit-test evidence.
- Operational evidence.
- Remaining limitations.
- Applicable security profiles.

Do not classify a finding as globally resolved when it is resolved only against restricted workers.

Require independent review before production security claims.

## 9. Continue the broader NEXUS roadmap

Once the immediate security remediation and re-review preparation are sufficiently advanced, resume eligible outstanding development and operational qualification.

Maintain focus on:

- Real Plan-mode approval.
- Real autonomous Goal completion.
- Supervisor and API recovery.
- Multi-project concurrency.
- Global worker limits.
- Universal harness integrations.
- Lightweight coding harness research.
- Engineering workspace completion.
- Native desktop and mobile visual acceptance.
- Remaining operational audit requirements.

Use the operational audit and expanded security acceptance requirements as the primary development scoreboard.

Preserve our established cloud-first configuration on this workstation:

- Claude Opus 5.5: native Medium.
- DeepSeek Flash: native High.
- Automatic reasoning escalation disabled.
- Fable disabled.

Continue developing scalable local AI support for stronger machines.

Record these owner decisions in the permanent mandate registry.

Continue autonomous development using independent technical judgment.

No NEXUS installer, push, distribution, administrator elevation, unauthorized workstation configuration change, new networking arrangement or additional expenditure is authorized.
