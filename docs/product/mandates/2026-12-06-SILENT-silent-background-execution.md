<!-- Owner mandate SILENT, recorded verbatim from the principal session transcript (received 2026-12-06T19:00:33.785Z). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — Silent Background Execution Requirement

I am currently observing PowerShell windows opening and remaining visible during development.

The finished NEXUS application must provide a seamless background engineering experience without opening unnecessary external console windows or interrupting my normal desktop activities.

Establish this as a permanent product and operational acceptance requirement.

All NEXUS-managed autonomous processes must run without visible external console windows, including:

- Claude Code.
- Kilo and DeepSeek.
- Codex.
- Antigravity.
- ACP and Pi.
- PowerShell, CMD and Git Bash.
- Python processes.
- Supervisors and API services.
- Local inference processes.
- Git operations.
- Automated builds and tests.
- Background monitoring and recovery processes.

Investigate the appropriate native Windows process creation mechanisms for each execution path.

Preserve process ownership, Job Objects, integrity restrictions, cancellation, emergency stop, output capture and recovery.

Do not weaken security or process lifecycle management merely to hide console windows.

All relevant output, logs, errors and engineering activity must remain accessible within NEXUS.

External application windows should appear only when intentionally required, such as owner authentication, explicit application previews or owner-requested external tools.

Ensure background processes do not steal keyboard focus.

Audit existing process launch paths and identify whether the currently visible PowerShell windows originate from development tooling or NEXUS-managed execution.

Perform native operational qualification demonstrating that a real multi-agent engineering mission runs without unwanted console windows or desktop interruptions.

Record this requirement in the permanent mandate registry and operational acceptance audit.

Integrate the work into the existing roadmap without unnecessarily interrupting active engineering assignments.
