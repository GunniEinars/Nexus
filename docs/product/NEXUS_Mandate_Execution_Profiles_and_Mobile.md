# Owner mandate (verbatim, received 2026-12-04): Mobile Command Center, reasoning effort and advanced AI execution profiles

> Recorded verbatim. Never edit; record interpretations and decisions in docs/DECISIONS.md. The "Universal AI
> Engineering Platform mandate" this text refers to was not present in the principal's working context when this
> was recorded; it is requested from the owner.

# NEXUS — Supplementary Product Mandate
## Mobile Command Center, reasoning effort and advanced AI execution profiles

This instruction supplements the existing NEXUS development mission, Universal AI Engineering Platform mandate and Comprehensive Competitive Research addendum already supplied.

It does not replace those instructions.

All previously established product requirements, architectural objectives, security restrictions, provider authorization boundaries, competitive research requirements and autonomous development methodology remain in force.

Do not interrupt active qualified development operations.

Incorporate the following requirements into the canonical product specification, architecture, development roadmap and acceptance matrix.

Two additional capabilities are now committed product requirements:

1. Configurable model reasoning effort and advanced agent execution profiles.
2. NEXUS Mobile with secure remote development management.

# PART A — MODEL REASONING EFFORT AND EXECUTION PROFILES

## A1. Core requirement

Model selection alone is insufficient.

NEXUS must allow the owner to configure how each AI agent operates, including its actual reasoning effort, thinking configuration and other supported execution parameters.

This is a first-class architectural requirement for all applicable principal, advisor, worker and reviewer roles.

Do not treat reasoning effort as a cosmetic frontend selection.

The selected effort must be applied through an actual supported harness or provider interface and accurately attributed in retained operational evidence.

## A2. Research actual supported capabilities

Investigate the current official documentation and installed runtime capabilities for:

- Claude Code.
- Claude Opus and other available Claude models.
- Kilo CLI.
- DeepSeek.
- Google Antigravity.
- OpenAI Codex.
- OpenCode.
- Agent Client Protocol.
- LM Studio.
- Ollama.
- Bionic.
- Other qualified harnesses and providers.

Distinguish:

- Reasoning effort.
- Thinking mode.
- Extended thinking.
- Adaptive thinking.
- Thinking-token budgets.
- Reasoning variants.
- Inference parameters.
- Context-window limits.
- Maximum output limits.
- Provider usage limits.
- Session-level configuration.
- Request-level configuration.

These concepts are related but are not necessarily equivalent.

Current Claude Code documentation exposes effort selection through supported mechanisms including `--effort`, `/effort`, configuration and environment settings.

Supported Claude models may expose:

- Low.
- Medium.
- High.
- Extra High (`xhigh`).
- Max.
- Model default.

Current Kilo documentation exposes model-specific reasoning variants.

OpenAI documentation distinguishes reasoning effort and, on supported models, reasoning mode.

Use these as research starting points, not immutable provider contracts.

Verify the exact installed versions, supported invocation mechanisms, model restrictions and authentication arrangements.

Official research references include:

https://platform.claude.com/docs/en/build-with-claude/effort

https://academy.claude.com/tutorials/choosing-the-right-effort-level-in-claude-code

https://kilo.ai/docs/code-with-ai/agents/model-selection

https://developers.openai.com/api/docs/guides/reasoning

Research relevant official documentation for all other providers.

## A3. Capability-driven architecture

Extend the harness and model adapter contracts to describe supported execution configuration.

Investigate appropriate versioned capability declarations for:

- Available reasoning effort values.
- Model defaults.
- Supported thinking modes.
- Supported inference parameters.
- Parameter value constraints.
- Whether configuration can change within an existing session.
- Whether configuration requires a new turn.
- Whether configuration requires restarting a session.
- Whether a provider explicitly confirms the effective value.
- Whether configuration can only be inferred from the invocation.
- Whether configuration is unsupported or unknown.

The architecture must support model-specific provider extensions without requiring a supervisor redesign for every new parameter.

Avoid imposing a misleading universal reasoning scale.

Where a normalized user-facing label is useful, retain the exact corresponding provider-specific value.

Never silently translate an unsupported effort selection into a different value.

Never display an unsupported setting as though it were available.

## A4. Agent execution profiles

Establish a reusable, versioned execution profile for each engineering agent.

Include applicable configuration for:

- Engineering role.
- Agent harness.
- Provider.
- Model.
- Model variant.
- Authentication route.
- Reasoning effort.
- Thinking mode.
- Context-window configuration.
- Maximum output.
- Tool capabilities.
- Approved MCP integrations.
- Permission policy.
- Network policy.
- Execution timeout.
- Inactivity timeout.
- Retry policy.
- Resource requirements.
- Concurrency limits.
- Usage restrictions.
- Expenditure restrictions.
- Fallback policy.
- Task eligibility.

Additional inference parameters may be exposed where supported and useful, particularly for local models:

- Temperature.
- Top-p.
- Sampling configuration.
- Seed.
- Context length.
- Other model-specific parameters.

Keep ordinary configuration understandable.

Place advanced parameters in appropriate expandable settings.

Do not expose irrelevant parameters for models that do not support them.

## A5. Configuration hierarchy

Support appropriate reasoning and execution configuration at the following levels:

1. Global NEXUS defaults.
2. Project defaults.
3. Engineering team presets.
4. Engineering role.
5. Individual agent.
6. Development mission.
7. Individual task.
8. Individual conversation turn.

Establish explicit precedence and inheritance rules.

Display the effective configuration and explain where inherited values originate.

Do not unexpectedly modify global settings when an owner changes an individual agent or conversation turn.

Persist exact effective execution configuration for each actual run.

Queued work must have predictable configuration semantics.

Running work must not silently change configuration mid-execution.

## A6. Principal workspace controls

The owner must be able to configure the principal directly from the conversation workspace.

Provide an elegant, accessible control near the composer for:

- Principal harness.
- AI model.
- Reasoning effort.
- Thinking configuration where supported.
- Current session.
- Applicable execution profile.

Make changing reasoning effort as convenient as changing the model.

Clearly indicate:

- Current effective configuration.
- Pending configuration changes.
- Whether the next message will use the new configuration.
- Whether the current session can be preserved.
- Whether a new session is required.

Preserve durable conversation history.

Do not silently discard session context or change providers.

When switching harnesses or incompatible models, distinguish exact native session continuation from an explicitly transferred conversation context.

## A7. Team Builder integration

Extend the previously requested Engineering Team Builder.

The owner must be able to configure separate reasoning and execution profiles for every principal, worker, advisor and reviewer.

For example:

Principal:
- Claude Opus.
- Claude Code.
- High or Extra High reasoning for demanding engineering.

Implementation worker:
- DeepSeek.
- Kilo CLI.
- Supported model-specific reasoning variant.

Local worker:
- Selected LM Studio model.
- Compatible coding harness.
- Appropriate thinking mode and local resource limits.

Reviewer:
- Qualified Antigravity model.
- Supported reasoning configuration.
- Independent review permissions.

These are illustrative examples.

Discover and display the actual supported configurations.

Allow reusable engineering team presets.

Preserve the existing qualified Opus and DeepSeek configuration as the initial default.

Do not change its current effective effort until that configuration has been inspected and the owner has authorized any material change.

## A8. Intelligent effort allocation

Investigate optional adaptive reasoning allocation within explicitly approved limits.

The principal should be capable of recommending an appropriate model, harness and reasoning profile for delegated work.

Potential initial policies:

- Routine conversation: lower or balanced effort.
- Routine coordination: balanced effort.
- Standard implementation: balanced effort.
- Difficult implementation: high effort.
- Architectural decisions: high or extended effort.
- Difficult debugging: high or extended effort.
- Security and correctness-critical review: high or maximum effort where authorized.
- Documentation: lower or balanced effort.
- Final integration: thorough qualified effort.

These are initial policy candidates, not fixed model-independent rules.

Use actual qualification and benchmark evidence to improve recommendations.

Support distinct owner-configurable policies such as:

- Manual selection.
- Fixed agent profile.
- Role-based defaults.
- Adaptive allocation within approved limits.
- Quality-prioritized operation.
- Usage-conscious operation.

Do not treat adaptive allocation as permission to use arbitrary expenditure or stronger billing routes.

Automatic effort selection must operate within explicit owner-approved constraints.

The owner must be able to disable it.

## A9. Usage and expenditure

Reasoning effort may materially affect token consumption, latency, provider usage limits and local resource consumption.

Establish accurate reporting of:

- Requested effort.
- Effective or observed effort where available.
- Reasoning-token usage where legitimately provided.
- Input and output tokens.
- Execution duration.
- Actual provider expenditure where available.
- Estimated expenditure.
- Subscription usage information where available.
- Local resource consumption.

Clearly distinguish actual costs, provider estimates and unknown values.

Do not fabricate reasoning-token counts or infer an exact effective effort from response length.

Do not equate reasoning effort with a hard token budget.

Keep expenditure controls independent from reasoning configuration.

No new separately billed service, Fable consultation or Gateway billing is authorized.

## A10. Local model configuration

LM Studio and Ollama models may expose different thinking behavior and inference settings.

Investigate:

- Thinking-enabled and non-thinking models.
- Supported thinking toggles.
- Reasoning budgets where actually supported.
- Model-specific prompt templates.
- Tool-calling reliability.
- Context length.
- Quantization.
- Resource requirements.
- Inference concurrency.
- Model loading and unloading.
- Supported configuration through the selected coding harness.

A model advertised as supporting reasoning does not automatically qualify as a reliable coding agent.

Test actual engineering behavior.

Do not inject unofficial prompt modifications or parameters merely to simulate unsupported reasoning controls.

Do not silently route local tasks to cloud inference.

## A11. Model and effort benchmarking

Investigate a future NEXUS engineering model qualification workspace.

The owner should be able to compare suitable model and reasoning profiles using reproducible engineering tasks.

Potential measurements:

- Implementation correctness.
- Acceptance-test success.
- Regression failures.
- Review rejection rate.
- Correction cycles.
- Tool-use reliability.
- Completion rate.
- Execution time.
- Token usage.
- Expenditure where available.
- Local resource consumption.
- Principal intervention required.

Use representative controlled engineering tasks.

Do not rank models using invented benchmark results.

Avoid automatically initiating expensive benchmarking operations without authorization.

Use evidence to recommend suitable roles and execution profiles.

## A12. Operational evidence and transparency

Every agent run should retain its effective execution profile.

Where available, record:

- Configured model.
- Observed model.
- Requested reasoning effort.
- Provider-specific effort value.
- Observed effective effort.
- Evidence supporting attribution.
- Thinking mode.
- Relevant configuration.
- Session identity.
- Provider and harness versions.
- Authentication route.
- Usage information.

Distinguish requested, applied, confirmed, unsupported and unknown states.

Do not claim access to hidden private model reasoning.

Expose only legitimate observable model activity, tool events, responses, summaries and usage data.

## A13. Qualification

Establish meaningful acceptance criteria for model execution configuration.

Verify:

- Supported effort options are discovered correctly.
- Unsupported options are unavailable or explicitly rejected.
- Selected effort reaches the actual harness invocation.
- Existing authentication arrangements remain intact.
- Model switching does not silently change billing routes.
- Effort changes apply to the intended session or turn.
- Existing conversations remain recoverable.
- Agent-level overrides do not contaminate other agents.
- Project-level configuration remains isolated.
- Adaptive routing respects approved limits.
- Requested and observed configuration are accurately presented.
- Real provider execution is exercised where authorized.
- Local model configuration is actually applied.
- Invalid or unavailable configuration fails safely.

Do not count a working dropdown or mocked adapter as complete qualification.

# PART B — NEXUS MOBILE AND SECURE REMOTE COMMAND CENTER

## B1. Product objective

The owner has confirmed that mobile and remote development management is a core finished-product requirement.

The owner needs to leave the Windows development workstation running while attending meetings, travelling or otherwise being away from the computer.

NEXUS must enable continued interaction with the autonomous engineering team from a mobile device.

The mobile experience must provide genuine operational control rather than passive monitoring alone.

Development must continue independently of the desktop interface, mobile interface and IDE.

Closing the mobile application or losing mobile connectivity must not interrupt healthy development operations.

## B2. Competitive research

Extend the existing competitive research mandate to investigate actual remote and mobile implementations in:

- T3 Code.
- Orca.
- Moshi.
- atrium.
- Other relevant products identified during research.

Study their:

- Host architectures.
- Mobile interfaces.
- Connection management.
- Session persistence.
- Authentication.
- Device authorization.
- Notifications.
- Recovery behavior.
- Remote operational controls.

Determine which architectural patterns are appropriate for our local-first product.

Do not reproduce another application's implementation without evaluating its security and suitability.

## B3. Architecture investigation

Evaluate appropriate implementation approaches, including:

- Installable progressive web application.
- Responsive web application.
- Shared React desktop and mobile components.
- Tauri mobile where appropriate.
- Dedicated native mobile applications if justified.
- Secure private networking.
- Tailscale Serve and access policies.
- WireGuard or suitable alternatives.
- Authenticated remote gateways.
- Secure device pairing.

A private-network-connected PWA is a preferred initial research candidate, not a mandatory implementation decision.

Research and select the optimal architecture based on:

- Security.
- Reliability.
- Development effort.
- Maintainability.
- User experience.
- iPhone and Android compatibility.
- Existing NEXUS architecture.
- Notification capabilities.
- Operational limitations.

Avoid unnecessary hosted infrastructure.

The Windows workstation remains the authoritative development host.

The mobile client must communicate through authorized supervisor interfaces and must not become a separate orchestrator.

Do not expose the existing local execution API directly to the public internet.

Preserve secure architectural boundaries early so mobile support does not require unnecessary later redesign.

## B4. Mobile functionality

Provide appropriate mobile-optimized interfaces for:

- Workstation selection where supported.
- Project selection.
- Mission Control.
- Principal conversations.
- New development missions.
- Additional owner instructions.
- Engineering team activity.
- Worker assignments.
- Development progress.
- Task dependencies.
- Recent achievements.
- Pending owner decisions.
- Approval and rejection workflows.
- Pause.
- Resume.
- Drain.
- Safe stop.
- Individual agent cancellation.
- Emergency stop.
- Test results.
- Engineering evidence.
- Git changes and diffs.
- Application screenshots.
- Workstation resources.
- Provider status.
- Connection health.

Prioritize the workflows that allow the owner to keep development moving while away from the workstation.

A full mobile IDE or unrestricted remote terminal is not an immediate requirement.

## B5. Mobile principal workspace

Create a premium conversational experience.

Support:

- Durable project-specific conversations.
- Real streaming where supported.
- Markdown and code rendering.
- Message delivery status.
- Mission submission.
- Image and file attachments within authorized boundaries.
- Mobile keyboard behavior.
- Appropriate voice dictation.
- Contextual engineering information.
- References to tasks, agents, tests and evidence.
- Model selection.
- Reasoning effort selection.
- Supported execution profile overrides.

Allow the owner to communicate with the same authoritative principal session from desktop and mobile.

Prevent duplicate messages, duplicate commands or duplicate mission execution when reconnecting or switching devices.

Do not unexpectedly interrupt an active principal when changing configuration for a subsequent turn.

## B6. Mobile engineering team management

Allow appropriate remote inspection and modification of authorized engineering team configurations.

Support:

- Principal selection.
- Worker selection.
- Qualified cloud and local models.
- Supported reasoning effort configuration.
- Worker concurrency.
- Agent status.
- Task assignments.
- Approved resource limits.
- Pending approvals.

Clearly distinguish configuration changes that take effect immediately from changes affecting future work.

Consequential changes must have appropriate authorization and confirmation.

Do not remotely grant unrestricted agent permissions.

## B7. Visual development from mobile

Integrate the previously requested visual development workspace with the mobile experience.

Allow the owner to:

- Review screenshots of authorized development builds.
- Inspect before-and-after visual evidence.
- Zoom into screenshots.
- Annotate specific visual defects.
- Add arrows, highlights and comments.
- Send structured correction instructions to the principal.
- Create appropriate development assignments.
- Review corrected application screenshots.
- Accept or reject visual work.

Preserve:

- Screenshot provenance.
- Project identity.
- Task identity.
- Application identity.
- Associated source revision.
- Capture time.
- Relevant qualification evidence.

Do not expose unrelated application windows or confidential information.

## B8. Notifications and attention management

Investigate supported mobile notification mechanisms.

Provide configurable notifications for meaningful events:

- Owner decisions required.
- Development blockers.
- Failed qualification gates.
- Significant regression failures.
- Worker stalls.
- Provider limits.
- Resource exhaustion.
- Principal completion reports.
- Integrated milestones.
- Visual acceptance requests.
- Runtime disconnection.
- Recovery events.

Support:

- Notification grouping.
- Severity levels.
- Quiet hours.
- Duplicate suppression.
- Configurable notification preferences.
- Concise periodic development summaries.
- Deep links to the relevant authorized project or decision.

Avoid overwhelming the owner with ordinary tool activity.

Provide meaningful summaries based on actual retained evidence.

Confidential project details should be excluded from lock-screen previews by default.

Do not transmit source code, credentials or confidential project information through notification payloads unnecessarily.

Investigate external push infrastructure, connectivity and privacy requirements before enabling notifications.

Do not introduce separately billed infrastructure without authorization.

## B9. Secure remote access

Remote control materially increases the importance of security.

Establish a documented threat model before enabling remote commands.

Requirements include:

- Explicit owner opt-in.
- Secure device pairing.
- Device authorization.
- Device revocation.
- Encrypted transport.
- Application-level authentication.
- Application-level authorization.
- Expiring sessions.
- Replay protection.
- Idempotent command execution.
- Project-scoped access.
- Protection against unauthorized remote commands.
- Auditable remote actions.
- Rate limits.
- Secure handling of attachments.
- Appropriate confirmation for consequential actions.
- Safe handling of disconnected clients.
- No credential exposure.
- No unrestricted remote shell.
- No unauthorized workstation access.
- No public API exposure by default.

Do not treat private-network membership alone as sufficient authorization for consequential NEXUS commands.

Apply additional protection to:

- Expenditure approvals.
- Security changes.
- Provider authentication changes.
- Destructive operations.
- Changes to authorized project boundaries.

Emergency stop must remain promptly accessible to the authorized owner.

Do not allow unnecessary security friction to defeat legitimate emergency intervention.

Do not bypass employer or workstation security policies.

Do not install networking software or change firewall policies without explicit owner approval.

## B10. Independent host lifecycle

The development host must remain operational independently of:

- The NEXUS desktop application.
- Trae.
- Other IDEs.
- The mobile client.
- Temporary client connectivity interruptions.

Investigate appropriate user-space background host lifecycle management.

Qualify actual Windows behavior when:

- The workstation is locked.
- The desktop interface is closed.
- Trae is closed.
- The mobile client disconnects.
- The network connection temporarily fails.
- The mobile client reconnects.

Document behavior during:

- Workstation sleep.
- Hibernation.
- Shutdown.
- Reboot.
- Power loss.

Do not claim development can continue while the workstation is powered off or suspended.

Investigate safe restart and recovery behavior.

Do not automatically modify workstation power settings or startup configuration without appropriate authorization.

## B11. Mobile visual identity

Use the approved NEXUS branding and premium electric-green design language.

Develop an intentional mobile interface rather than simply shrinking the desktop dashboard.

Prioritize:

- Clear project and connection status.
- Comfortable conversation rendering.
- Immediate access to important decisions.
- Compact team activity.
- Meaningful development summaries.
- Touch-friendly interactions.
- Accessible contrast.
- Dark and light themes.
- Responsive portrait and landscape behavior.
- Appropriate home-screen icon.
- Branded startup experience.

Maintain coherent visual identity with the desktop application.

Support efficient one-handed operation for ordinary status checks, messaging and approvals where appropriate.

Perform actual mobile rendering and usability qualification.

## B12. Operational acceptance

Establish a real end-to-end mobile qualification milestone.

Demonstrate:

1. An authorized mobile device securely connects to the Windows workstation.
2. The owner selects an authorized project.
3. A real instruction reaches the correct principal session.
4. A supported reasoning profile is selected and applied where appropriate.
5. The principal executes or delegates actual development work.
6. Real worker activity is visible remotely.
7. The owner receives an actual meaningful notification.
8. The owner responds to a genuine approval or decision request.
9. A screenshot or engineering result is reviewed remotely.
10. An appropriate operational command executes through the authoritative supervisor.
11. Mobile disconnection does not interrupt healthy development.
12. Reconnection restores the correct state without duplicate execution.
13. Revoked or unauthorized devices cannot access the operation.
14. Desktop and mobile clients show consistent authoritative state.
15. Project and attachment isolation remain enforced.

Test access from a separate network, not only the workstation's local network.

Use real mobile-device qualification with owner participation where necessary.

Do not count a desktop browser emulator as complete mobile acceptance.

Test iPhone and Android compatibility where applicable and feasible.

# PART C — INTEGRATION INTO THE MASTER DEVELOPMENT PROGRAM

## C1. Preserve existing instructions

The previously supplied Universal AI Engineering Platform mandate and Competitive Research addendum remain fully applicable.

Continue researching:

- T3 Code.
- Orca.
- Orca CLI.
- atrium.
- Moshi.
- Boxes.dev.
- bb.
- TasteCode.
- Conductor.
- Other genuinely relevant products.

Continue the requested development of:

- Universal Connections.
- Extensible harness adapters.
- ACP integration where suitable.
- Google Antigravity.
- LM Studio.
- Ollama.
- Bionic capability discovery.
- IDE independence.
- Engineering Team Builder.
- Hybrid cloud and local engineering teams.
- Resource-aware scheduling.
- Integrated engineering workspace.
- Git inspection and inline diffs.
- Visual development workflows.
- Extensible tools and plugins.

This supplementary mandate expands those requirements. It does not replace them.

## C2. Comprehensive engineering plan

Reconcile all current product requirements and research findings into one coherent, prioritized engineering roadmap.

Do not create disconnected feature plans that conflict with one another.

Identify shared architectural dependencies between:

- Model capability discovery.
- Reasoning and execution profiles.
- Harness adapters.
- Provider integrations.
- Engineering team configuration.
- Durable conversation state.
- Project management.
- Independent host operation.
- Desktop workspace.
- Mobile workspace.
- Notifications.
- Remote authorization.
- Resource management.
- Visual development.
- Operational qualification.

Research, reason and establish the optimal actual implementation sequence.

You have authority to challenge our proposed technical approaches and select superior alternatives.

The principal remains responsible for the architecture and implementation decisions.

## C3. Engineering methodology

Continue using the established autonomous engineering methodology:

PLAN → RESEARCH → REASON → DECIDE → IMPLEMENT → TEST → REVIEW → CORRECT → RETEST → INTEGRATE.

Personally own difficult architecture, security, integration and technical decisions.

Use DeepSeek workers for suitable independent research, implementation, testing and documentation.

Establish clear contracts and non-overlapping worktree boundaries.

Review actual worker output and test evidence.

Continue eligible independent development when another task is blocked.

Do not stop unnecessarily at individual work-package boundaries.

Do not require the owner to manually relay routine worker corrections.

## C4. Documentation

Update the canonical NEXUS documentation to include:

- Complete revised product specification.
- Competitive research.
- Model and harness capability matrices.
- Execution profile architecture.
- Reasoning effort support.
- Configuration precedence.
- Provider-specific capability contracts.
- Team Builder requirements.
- Model qualification methodology.
- Mobile architecture.
- Remote access threat model.
- Mobile UX requirements.
- Notification architecture.
- Updated development roadmap.
- Updated acceptance matrix.
- Operational evidence.
- Security and provenance records.

Preserve historical decisions and evidence.

Clearly identify proposed, implemented, synthetically verified and operationally qualified capabilities.

## C5. Execution priorities

Complete the current Mission 04 commitments first.

Do not interrupt R6 or active qualified work.

Consider the architectural dependencies of reasoning configuration and remote access early during the universal integration and competitive research phase.

Reasoning effort must be incorporated into the foundational model and harness adapter contracts rather than added later as an isolated feature.

Mobile control is a committed finished-product capability, but must be implemented in dependency order without compromising existing runtime reliability and security.

Once the comprehensive research and development plan is established, continue eligible authorized implementation autonomously.

A research report or planning checkpoint is not an instruction to stop engineering.

Report genuine authorization blockers and continue unaffected work.

All existing ownership, licensing, provider expenditure, security, process ownership, worktree and runtime promotion restrictions remain in force.

No installer, public internet exposure, new separately billed arrangement, unapproved workstation configuration change or production distribution is authorized.

The ultimate product is NEXUS: a premium, universal, local-first autonomous AI software engineering command center with configurable intelligent engineering teams, genuine model execution control, a comprehensive desktop workspace and secure mobile command capabilities.

Continue autonomous development.
