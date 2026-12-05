<!-- Owner mandate ISO (security deployment profiles Mode 0/1/2; Mode 1 blockers; protected state; capability broker; safe integration; honest guarantees), recorded verbatim from the principal session transcript (received 2026-12-05T18:16:17.535Z). Never edit. -->

# NEXUS — Windows Isolation Architecture and Security Remediation Continuation

The Windows agent-isolation research provides a strong basis for the next architectural decisions.

Preserve the research evidence and experiments.

Proceed with a scalable, host-independent security architecture rather than restricting the entire product to the capabilities of the current managed workstation.

## 1. Security deployment modes

Establish three explicitly differentiated security deployment profiles.

Mode 0 — Trusted development:

- Existing compatible user-level execution.
- Authenticated command authorization.
- Provider and billing restrictions.
- Process ownership.
- Scope verification.
- Explicit disclosure that there is no enforced OS-level security boundary against unrestricted same-user processes.

Mode 1 — Restricted execution:

- Low-integrity principal and worker processes.
- Protected Medium-integrity supervisor state.
- No-read-up and no-write-up protections.
- Authenticated capability broker.
- Dedicated agent clones, TEMP and harness-state directories.
- Environment allowlists.
- Supervisor-owned job objects.
- Restricted verification and application execution.
- No unauthorized administrator requirement.

Mode 2 — Hardened isolation:

- Separate execution identities, virtual machines or another independently verified security boundary.
- Enforced individual agent isolation.
- Protected credentials.
- Appropriate filesystem restrictions.
- Controlled network egress.
- Host-specific administrative or IT provisioning where required.

Mode 2 should be an architectural target for powerful personal workstations, dedicated development hosts and enterprise environments.

Do not require immediate implementation of administrative provisioning on this managed workstation.

## 2. Resolve the Mode 1 compatibility blockers first

Investigate the exact cause of Git Bash failing under Low integrity.

Research authoritative Claude Code documentation, supported shell mechanisms, Windows process behavior and Git Bash dependencies.

Investigate supported alternatives where appropriate.

Do not use a Medium-integrity shell broker to execute unrestricted agent-generated commands.

Do not weaken the proposed security boundary merely to make Claude Code operate.

Establish whether Claude Code can complete a genuine engineering session under Low integrity, including:

- Repository investigation.
- File editing.
- Shell execution.
- Git operations.
- Session persistence.
- Owner communication through the authorized broker.
- Task completion.
- Cancellation.
- Recovery.

Investigate Kilo's writable configuration and state requirements.

Redirect appropriate configuration, cache, state and temporary directories into dedicated agent-specific writable locations.

Preserve existing authorized provider authentication.

Do not expose unrestricted supervisor or owner credentials to agent processes.

Qualify a real DeepSeek engineering assignment using the restricted configuration.

Use isolated scratch projects.

## 3. Protected supervisor state

Prototype the Medium-integrity no-read-up and no-write-up protection for authoritative supervisor state.

Correct the inaccurate DPAPI assumption in finding N2.

Document that DPAPI alone does not establish an effective boundary between processes operating under the same user identity when they can read the encrypted blobs.

Protect:

- API credentials.
- Owner authorization credentials.
- Host signing keys.
- Mobile pairing state.
- SQLite scheduler state.
- Provider authorization policies.
- Verification configuration.
- Plan approvals.
- Runtime configuration.
- Security policies.
- Authoritative acceptance records.

Test directory creation, inherited labels, newly created files, file replacement, migration, updates, backups and restart behavior.

Do not apply experimental integrity labels to live production state without a verified migration and recovery procedure.

## 4. Authenticated capability broker

Design and implement a narrowly scoped authenticated broker suitable for restricted agents.

An agent must not obtain owner authority merely by executing a CLI command.

Bind agent identity to authorized capabilities, project, task and session.

Investigate protection against credential theft, impersonation and replay between Low-integrity agents.

Do not claim individual agent isolation if agents can access each other's credentials or writable files.

Owner-only operations must remain inaccessible to principal and worker processes.

The broker must not become a general-purpose privilege-escalation mechanism.

Do not execute arbitrary agent-provided shell commands, scripts or verification commands at Medium integrity.

Validate all broker operations and treat all agent-generated content as untrusted.

## 5. Safe integration and verification

Review the proposed dedicated clone architecture.

Treat all agent-writable repositories as untrusted.

Investigate safe integration procedures covering:

- Git hooks.
- Git configuration.
- Filters.
- Submodules.
- External commands.
- Repository-controlled scripts.
- Symbolic links and Windows reparse points.
- Path traversal.
- Unexpected file changes.
- Task scope violations.
- Build and verification commands.

Git hooks being disabled is not sufficient by itself to establish safe integration.

Run untrusted verification, build and application execution under the appropriate restricted execution policy.

Preserve independent principal review and supervisor verification.

## 6. Honest security guarantees

Explicitly document that Low-integrity execution does not automatically provide:

- Read protection for all user files.
- Network isolation.
- Localhost isolation.
- Individual agent isolation.
- Complete protection of all user credentials.
- Protection against every Windows privilege-escalation mechanism.

Investigate the actual security boundaries relevant to our threat model.

Do not describe Mode 1 as a complete sandbox unless the claimed properties have been independently demonstrated.

Security profiles must clearly identify their supported and unsupported guarantees.

Do not silently downgrade execution security when a coding harness is incompatible with the selected profile.

## 7. Continue independent security remediation

The Windows isolation investigation must not block remediation of confirmed independent defects.

Continue eligible work in parallel, including:

- Explicit owner command authorization.
- Provider and billing enforcement.
- Loopback endpoint validation.
- Mobile gateway request limits.
- Persistent replay protection.
- Host-key creation concurrency.
- Mobile pairing and authentication handling.
- Verification timeout behavior.
- Process ownership.
- Workstation-independent paths.
- Adversarial regression tests.

Use DeepSeek workers for appropriate independent research, implementation and testing assignments.

Personally retain responsibility for the central security architecture.

## 8. Protect existing functionality

Preserve the existing qualified engineering routes:

- Claude Code with Opus 5.5 at native Medium.
- Kilo with DeepSeek Flash at native High.
- Existing authorized authentication arrangements.
- Automatic reasoning escalation disabled.
- Fable disabled.

Do not replace working cloud integrations simply to accommodate one isolation mechanism.

Local inference and future coding harnesses must integrate through the same clearly defined security profiles and capability interfaces.

## 9. Qualification and acceptance

Establish adversarial tests for the actual operating-system boundary and authenticated broker.

Include real attempts by restricted agent processes to access or modify protected supervisor state, impersonate owner authority and execute unauthorized operations.

Distinguish implementation evidence from operational qualification.

If Mode 1 remains incompatible with a required coding harness, document the blocker and propose an appropriate supported alternative rather than weakening its security guarantees.

Continue the security remediation mission and update the findings register and operational audit.

Preserve the independent review package unchanged.

Record the security profile architecture in the permanent owner mandate registry.

Continue autonomous development using independent technical judgment.

No installer, administrator elevation, separate account provisioning, firewall modification, registry modification, unapproved software installation, additional expenditure, push or distribution is authorized.
