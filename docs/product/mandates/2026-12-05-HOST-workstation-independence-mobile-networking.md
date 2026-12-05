<!-- Owner mandate HOST (workstation independence, mobile networking, multiple development hosts), recorded verbatim from the principal session transcript (received 2026-12-05T07:48:00.642Z). Never edit. -->

# NEXUS — Workstation Independence and Mobile Networking Clarification

I am the sole owner and developer of NEXUS.

The current development workstation is an organisation-managed work computer. However, NEXUS will also be developed and operated on my own personal computer.

Do not design NEXUS around the limitations of the current workstation.

## Product architecture

NEXUS must remain a portable, independent Windows application with configurable:

- Development hosts.
- Project locations.
- Coding harnesses.
- Model providers.
- Local inference runtimes.
- Authentication arrangements.
- Hardware resource policies.
- Mobile networking.
- Security policies.

Avoid hardcoded dependencies on the current workstation, organisation, user profile, filesystem paths or installed software.

Support appropriate environment discovery and configuration on another Windows computer.

## Mobile networking

Tailscale Personal remains an appropriate initial candidate for personal, non-commercial use, subject to verified eligibility.

Research suitable free and open-source alternatives where appropriate.

Maintain network-provider independence.

On the current managed workstation:

- Respect existing organisational security policies.
- Do not bypass administrator restrictions.
- Do not modify firewall or VPN configuration without authorization.
- Do not introduce unauthorized remote access.

Continue all unaffected local mobile development and qualification.

Full remote mobile qualification can be performed on my personal computer if the current workstation is unsuitable.

Do not allow this external networking dependency to block the wider NEXUS development program.

## Multiple development hosts

Preserve an architectural path toward connecting NEXUS Mobile to multiple independently authorized development hosts.

Investigate appropriate:

- Host identities.
- Host discovery.
- Secure pairing.
- Host selection.
- Device authorization.
- Project isolation.
- Credential isolation.
- Host-specific model configurations.
- Host-specific resource policies.
- Connection status.

Do not automatically synchronize confidential projects, credentials or source code between work and personal computers.

Multi-host support should be considered in the architecture now, with actual implementation prioritized according to the broader engineering roadmap.

## Development priorities

Continue:

- W3 visual feedback and UI integration.
- G4 Chat, Plan and Goal modes.
- Local model qualification.
- LM Studio and Ollama integrations.
- Universal Connections.
- Team Builder.
- Mobile application development.
- Remaining canonical engineering and qualification requirements.

Apply the permanent research-first, free and open-source preference and repository verification policy.

Preserve the approved model defaults:

- Claude Opus 5.5: native Medium.
- DeepSeek Flash: native High.
- Automatic reasoning escalation: disabled.
- Fable: disabled.

Exercise independent technical judgment and manage these requirements in the best practical way.

Continue autonomous development.

No installer, additional expenditure, unauthorized networking changes or production distribution is authorized.
