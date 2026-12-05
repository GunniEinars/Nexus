<!-- Owner mandate SEC (security and authority boundary remediation), recorded verbatim from the principal session transcript (attachment record, received 2026-12-05T17:41:14.255Z; the complete version — an earlier delivery was truncated mid-section 7). Never edit. -->

# NEXUS — Security and Authority Boundary Remediation Mission

The independent review has identified potentially fundamental weaknesses in the NEXUS authority and security architecture.

Review:

docs/acceptance/SECURITY_ARCHITECTURE_REVIEW_PACKAGE.md

The package reportedly references commit 7502668 and contains source-level findings and supporting test references.

Preserve the original review package unchanged as historical independent review evidence.

Establish a separate remediation plan, findings register and evidence record.

Security and authority boundary remediation is now the immediate engineering priority.

Do not treat the findings merely as ordinary bug fixes.

## 1. Validate the independent findings

Personally review every finding in the independent review package.

Verify each against the current source and runtime architecture.

Classify each as:

- Confirmed.
- Partially confirmed.
- Incorrect.
- Already resolved.
- Requires further investigation.

Establish severity, affected components, trust assumptions, practical consequences, remediation strategy and qualification requirements.

Do not dismiss a finding merely because an existing unit test passes.

Identify weaknesses not already included in the review.

Preserve the independent reviewer's findings and your response separately.

## 2. Establish the permanent NEXUS threat model

Define the intended trust boundaries for:

- Owner.
- Desktop interface.
- Mobile owner devices.
- Supervisor.
- API.
- Gateway.
- Principal.
- Workers.
- Coding harnesses.
- Local model runtimes.
- Cloud model providers.
- Project repositories.
- Untrusted repository content.
- External tools and command execution.

Explicitly consider misbehaving AI agents, prompt injection, malicious repository instructions, unauthorized command execution and accidental privilege escalation.

An AI agent must not be trusted to enforce its own permission boundaries.

Distinguish genuine enforced isolation from cooperative agent instructions.

Document the limitations of running multiple processes under the same Windows user identity.

Do not claim a security boundary exists unless it is genuinely enforceable against the relevant threat.

## 3. Owner authority and supervisor state protection

Investigate and remediate the principal and workers' ability to modify authoritative supervisor state.

Review access to:

- config.json.
- dcc.sqlite3.
- AUTH_HOLD.
- plan_holds.json.
- Verification records.
- Provider and billing policies.
- Command authorization records.
- Mobile pairing records.
- Host identities.
- Runtime configuration.
- Audit evidence.

The principal and workers must not be able to modify these authoritative records directly or indirectly outside their authorized capabilities.

Separate agent working directories and project worktrees from protected supervisor state.

Investigate genuine enforceable Windows process and filesystem isolation mechanisms.

Apply the research-first policy.

Consider appropriate restricted process identities, token restrictions, filesystem access controls, sandboxing mechanisms, brokered operations and established open-source implementations where suitable.

Understand their actual Windows security guarantees and limitations.

Do not merely hide paths or rely on agent instructions.

Do not assume file ACLs protect state from another process running with the same unrestricted identity.

Do not bypass managed workstation security restrictions or require unauthorized administrator actions.

If a stronger boundary requires host capabilities not available on the current workstation, document the limitation and design the appropriate deployment security modes.

## 4. Explicit command authorization

Implement or strengthen explicit capability-based command authorization.

Every command must have a verified actor, authorized capability and validated scope.

A command submitted through the CLI must not automatically be considered an owner command.

Distinguish:

- Authenticated owner actions.
- Authenticated mobile owner actions.
- Supervisor-internal operations.
- Principal requests.
- Worker requests.
- Untrusted callers.

Enforce authorization at the authoritative execution boundary, not solely in the desktop interface or CLI.

The principal and workers must not be able to:

- Approve their own plans.
- Release owner-only holds.
- Authorize themselves for additional providers.
- Change billing authorization.
- Change security policies.
- Enable remote access.
- Pair or approve remote devices.
- Revoke owner devices.
- Impersonate owner authority.

Review all existing command entry points and alternative execution paths.

Investigate whether agent-accessible credentials, tokens or IPC endpoints could undermine the proposed architecture.

## 5. Provider and billing enforcement

Review and remediate provider authorization at every model execution and dispatch boundary.

Enforce a deny-by-default policy for unauthorized provider routes.

Check actual model identity, provider, authentication route and billing authorization.

Cover:

- Global configuration.
- Project configuration.
- Team configuration.
- Per-task configuration.
- Model changes.
- New tasks.
- Resumed sessions.
- Retries.
- Direct CLI execution paths.
- Alternate harnesses.
- Local model routes.
- Missing configuration.
- Invalid configuration.

The absence of an auth_route configuration must not implicitly authorize unrestricted provider execution.

Preserve the approved defaults:

- Claude Opus 5.5, native Medium, existing authorized Claude account.
- DeepSeek Flash, native High, existing authorized direct route.
- Automatic reasoning escalation disabled.
- Fable disabled.

No separately billed routes or new expenditure are authorized.

## 6. Worker isolation

Review the actual guarantees provided by Git worktrees and write scopes.

Git worktrees are not operating-system security boundaries.

Implement appropriate controls for:

- Filesystem scope.
- Protected supervisor state.
- Other project repositories.
- Other workers' worktrees.
- Sensitive user files.
- Environment variables.
- Provider credentials.
- Process creation.
- Network access where applicable.
- Git operations.
- Command execution.

Investigate enforceable Windows isolation approaches appropriate for existing supported coding harnesses.

Introduce environment allowlists where feasible rather than indiscriminately inheriting the supervisor environment.

Review command-line argument exposure and unnecessary inclusion of sensitive material.

Verify worker modifications against their authorized task scope.

A post-execution diff check is useful but must not be misrepresented as preventive isolation.

Establish both preventive controls and independent verification where technically feasible.

## 7. Endpoint and network validation

Remediate all identified loopback endpoint validation issues.

Replace unsafe textual prefix matching with robust URL parsing and destination validation.

Review:

- Scheme.
- Host.
- Port.
- User information.
- IPv4 and IPv6.
- Hostname resolution.
- Redirect behavior.
- Alternative address representations.
- Endpoint discovery.
- Proxy settings.
- Actual connection destination.

Apply consistent security rules across Python, Rust and other relevant components.

Local-only inference must never silently connect to an unauthorized remote host or cloud provider.

Audit other endpoint validation code for similar weaknesses.

## 8. Mobile gateway and pairing security

Review and remediate all identified mobile security findings.

Include:

- Request size limits.
- Negative or malformed Content-Length values.
- Pre-authentication resource exhaustion.
- Authentication parsing.
- Unauthenticated rate limiting.
- Replay protection across restarts.
- Emergency command availability.
- Device credential lifetime and revocation.
- Device-specific pairing confirmation.
- Host-key generation concurrency.
- Protection against forged or unsigned responses.
- Pairing retention during authentication failures.
- Owner-only remote configuration.

Emergency controls must retain appropriate authentication and replay protection.

Do not introduce an unauthenticated emergency command path.

Evaluate the complete mobile threat model rather than patching only individual symptoms.

External network access remains unauthorized until separately approved.

## 9. Process ownership and recovery

Remediate the verification timeout defect.

Ensure a timeout cannot leave the supervisor waiting indefinitely.

Preserve the rule that NEXUS may terminate only processes it legitimately owns and can safely identify.

Review job-object use, child process ownership, cancellation, orphan recovery and qualification probes.

Correct the reported mobile_gallery probe issue.

Remove the hardcoded workstation-specific path from qualify_w3_capture.

Audit for other violations of host-independent operation and process ownership.

## 10. Security qualification

Establish adversarial regression tests and isolated operational qualification.

Include tests attempting unauthorized actions through:

- Principal.
- Worker.
- Direct CLI.
- API.
- Mobile command interface.
- Alternative command submission paths.

Verify that unauthorized actors cannot:

- Modify protected authority state.
- Approve plans.
- Release holds.
- Alter billing authorization.
- Change verification requirements.
- Authorize remote devices.
- Escalate their own capabilities.
- Escape intended worker scope where an enforced sandbox is claimed.
- Route local inference to unauthorized endpoints.
- Bypass restart-sensitive security controls.

Test malformed and oversized input handling.

Test concurrent host-key generation.

Test replay protection after restart.

Test supervisor recovery without weakening authority controls.

Use controlled scratch projects and isolated test state.

Do not perform destructive security testing against live owner data or unrelated processes.

Distinguish unit tests from demonstrated operating-system and end-to-end security guarantees.

## 11. Engineering execution

Act as principal architect and technical lead.

Use DeepSeek workers for suitable parallel assignments, such as:

- Source audit.
- Windows isolation research.
- Authorization path inventory.
- Endpoint validation.
- Mobile gateway hardening.
- Regression testing.
- Documentation.

Assign non-overlapping work.

Personally retain responsibility for the central authority architecture, security decisions, integration and final qualification.

Review actual worker changes.

Do not allow workers to modify authoritative security policy without controlled principal integration.

Use established authorized cloud routes.

Continue eligible independent development only where it does not conflict with the security remediation architecture.

Pause new feature work that would expand the affected security surface before the underlying boundary is resolved.

## 12. Independent re-review

After remediation, prepare a new independent review package.

For every original finding, include:

- Original finding identifier.
- Confirmation or rejection.
- Root cause.
- Remediation.
- Relevant commits.
- Source references.
- Unit-test evidence.
- Operational evidence.
- Residual risk.
- Remaining limitations.

The independent reviewer must verify the actual implementation rather than simply accept your remediation report.

Do not mark a critical finding closed solely because its associated test passes.

## 13. Product acceptance gates

Update the 97-requirement operational audit and master requirements index.

Treat owner authority, provider authorization, protected supervisor state and remote access security as mandatory product acceptance gates.

A security-sensitive capability may be implemented without being security-qualified.

No production-ready claims until the relevant critical findings are resolved or the affected capability is explicitly disabled under a documented, approved security model.

Maintain honest classification of limitations that cannot be enforced on the current managed workstation.

## 14. Documentation and continuation

Record this mission in the permanent owner mandate registry.

Produce a comprehensive remediation plan and execute it using independent engineering judgment.

Maintain traceability to the original independent review package.

Provide meaningful checkpoints as critical findings are addressed.

Do not wait for routine owner acknowledgments.

No NEXUS installer, external distribution, push, additional expenditure, unauthorized software installation, administrator elevation or networking change is authorized.
