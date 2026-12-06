<!-- Owner mandate CODEXSEC, recorded verbatim from the principal session transcript (received 2026-12-06T22:56:08.670Z). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — Codex Execution Security Decision

The Codex authentication and installation results are accepted.

However, before selecting one of the three proposed options, investigate a fourth approach.

## 1. Codex under NEXUS-managed restricted execution

We have already developed a restricted worker architecture providing:

- Low-integrity execution.
- Dedicated agent clones.
- Protected supervisor state.
- Supervisor-owned Job Objects.
- Restricted environments.
- Capability broker.
- Safe integration.
- Scope verification.
- Restricted test execution.
- Cancellation and emergency stop.

Investigate whether Codex can operate within this architecture without relying on its own unavailable Windows sandbox backend.

Determine whether Codex's internal sandbox configuration can be made compatible with an independently enforced NEXUS execution profile.

Review authoritative OpenAI documentation and original source code.

Investigate:

- Low-integrity executable compatibility.
- Required writable configuration directories.
- ChatGPT authentication and credential exposure.
- Session persistence.
- Helper executable behavior.
- Child process ownership.
- Filesystem restrictions.
- Command execution.
- Cancellation.
- Network behavior.
- Existing provider and billing safeguards.

Do not assume that disabling Codex's internal sandbox creates an acceptable security configuration by itself.

Do not expose owner or supervisor credentials unnecessarily.

Any proposed configuration must accurately disclose its actual security guarantees and limitations.

## 2. Existing proposed options

Do not enable unrestricted Medium-integrity danger-full-access at this stage.

Do not run the Windows sandbox setup program.

Research the official Windows sandbox setup requirements and precisely identify what system changes, account provisioning, firewall configuration and administrative permissions would be required.

Preserve this information for potential qualification on my personal computer or another appropriately provisioned development host.

Keep CXQ1 on HOLD until an acceptable execution configuration is established and authorized.

Preserve the existing Codex authentication.

## 3. Host-independent architecture

Codex support remains an important NEXUS capability.

However, successful Codex execution on this particular managed workstation is not a prerequisite for completing the wider product.

Design the integration so Codex can use an appropriately supported native or externally enforced security profile on different development hosts.

Never silently downgrade a selected security profile.

Clearly distinguish:

- Installed.
- Authenticated.
- Entitlement verified.
- Execution compatible.
- Security-profile compatible.
- Operationally qualified.
- Blocked by host limitations.

## 4. Continue operational qualification

Do not allow the Codex sandbox issue to delay unrelated development.

Continue:

- ACP dispatch integration.
- Conversation checkpoint wiring.
- SILENT full-mission qualification.
- Remaining native operational qualification.
- Refreshed visual acceptance package.
- Independent security review addendum.
- Investigation of the outstanding intermittent test failure.
- Remaining operational audit requirements.

Maintain actual persistent engineering assignments through NEXUS's supervisor, principal, Goals and DeepSeek workers.

Preserve the existing Opus and DeepSeek default configuration.

Antigravity remains available only for explicitly authorized assignments with its existing quota reserve.

Report the Codex research findings and recommended execution architecture at the next appropriate checkpoint.

No administrator elevation, system sandbox setup, unrestricted Codex execution, additional expenditure or unauthorized workstation modification is approved.

Continue autonomous development.
