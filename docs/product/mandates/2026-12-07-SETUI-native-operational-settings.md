<!-- Owner mandate SETUI (permanent product design requirement), recorded verbatim from the principal session transcript (received 2026-12-07T08:05:01.499Z). Never edit; interpretations go to docs/DECISIONS.md. -->

One additional permanent NEXUS product requirement:

All operational settings that the owner may reasonably need to change must be accessible through the native application, without requiring manual configuration-file editing, terminal commands or assistance from a coding agent.

Provide appropriate global defaults and project-specific overrides for activation limits, worker concurrency, model selection, reasoning levels, provider permissions, quota reserves, execution profiles, retry policies, recovery policies and autonomous engineering permissions.

Support temporary overrides and permanent defaults.

Make relevant operational controls available through the mobile interface as well.

Settings changes must be validated, persisted, audited and applied without unnecessary service restarts, while preserving security and authorization boundaries.

Audit the existing Settings and Projects interfaces against this principle. Identify and address missing controls without duplicating existing functionality.

Record this as a permanent product design requirement and integrate it into the existing roadmap without interrupting active engineering work.
