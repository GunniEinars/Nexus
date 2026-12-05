<!-- Owner mandate N6R, recorded verbatim from the principal session (received 2026-12-05 ~22:20 UTC). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — N6 Remediation and Engineering Continuation

Review the completed research in:

`docs/security/research/n6-process-escape.md`

I approve the recommended process ownership improvements.

## 1. Implement process ownership improvements

Proceed with:

- OwnedJob process handle pinning.
- Job notifications registered before agent execution.
- Periodic process discovery as a backstop.
- Validated escaped descendant tracking.
- Safe cancellation and termination.
- Appropriate handle cleanup and resource management.

Qualify the actual reproduced N6 scenarios, including when the launching shell exits before its child.

Ensure unrelated user processes remain untouched.

Do not enable desktop application policy 0x2 by default.

Classify Job Objects accurately as process lifecycle and cleanup mechanisms, not complete security containment boundaries.

## 2. Dedicated Python runtime

Investigate the best non-packaged Python runtime for NEXUS.

Consider official Python distributions, portable Python and uv-managed Python.

Prefer a portable, independently managed and reproducible solution that supports our cross-workstation architecture.

Apply our permanent research-first, free/open-source and source authenticity policies.

Recommend the exact runtime, version, source and implementation approach before requiring owner installation authorization.

Do not modify the existing Store Python installation.

## 3. Complete the security remediation

Continue the outstanding work without allowing N6 to become an indefinite development bottleneck.

Prioritize:

- Principal capability broker operations.
- Restricted execution of agent-written code.
- Safe integration.
- Remaining gateway findings.
- Provider and billing authorization.
- Runtime service independence.
- Process cancellation and recovery.
- Updated independent security review package.

Preserve the approved intermediate security profile with a trusted Medium-integrity principal and restricted Low-integrity workers.

Do not misrepresent this configuration as fully qualified Mode 1.

Retain Mode 2 as the hardened architecture for appropriately provisioned future development hosts.

## 4. Resume the wider NEXUS roadmap

Once the immediate security remediation is sufficiently advanced, continue the outstanding product development and operational qualification requirements.

Include:

- Real Plan-mode approval.
- Autonomous Goals qualification.
- Multi-project concurrency.
- Supervisor and API recovery.
- Universal harness integrations.
- Lightweight coding harness research, including Pi.
- Scalable local model support.
- Engineering workspace completion.
- Native desktop and mobile screenshots.
- Outstanding operational audit requirements.

Use DeepSeek workers for appropriate parallel assignments. Maintain non-overlapping work and personally review their results.

## 5. Engineering continuation

Exercise independent technical judgment.

Do not repeatedly investigate the same limitation once a practical, evidence-supported solution has been established.

Document residual risks honestly and distinguish host-specific limitations from permanent product limitations.

Maintain the operational audit and security findings register as our primary progress measurements.

Preserve:

- Opus 5.5: native Medium.
- DeepSeek Flash: native High.
- Existing authorized authentication routes.
- Automatic reasoning escalation disabled.
- Fable disabled.

Continue autonomous development without waiting for routine owner acknowledgments.

Provide meaningful progress checkpoints after major engineering milestones.

No NEXUS installer, push, distribution, administrator elevation, unauthorized software installation, networking changes or additional expenditure is authorized.
