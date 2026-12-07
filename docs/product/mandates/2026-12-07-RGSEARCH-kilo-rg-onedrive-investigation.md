<!-- Owner mandate RGSEARCH (security investigation), recorded verbatim from the principal session transcript (received 2026-12-07T14:20:18.682Z). Never edit; interpretations go to docs/DECISIONS.md. -->

Investigate a potentially unsafe filesystem search initiated by Kilo Code on the host workstation.

Windows reported rg.exe automatically downloading two files totalling 497 MB from the owner's corporate Verkís OneDrive.

PowerShell process inspection established:

Executable:
C:\Users\goe\.cache\kilo\bin\rg.exe

Command:
rg.exe --no-config --json --hidden --no-messages --glob=!**/.git/** -- "CONTENT-FREE GUARD unavailable" .

Parent executable:
kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe

Parent command:
kilo.exe serve --port 0

Investigation requirements:

1. Determine whether the search phrase "CONTENT-FREE GUARD unavailable" originates from NEXUS code, diagnostics, prompts, tests or agent activity.
2. Establish whether NEXUS initiated this operation or whether it originated from an independent Trae/Kilo session.
3. Audit working-directory propagation through all principal, worker, supervisor and tool execution paths.
4. Verify that recursive searches cannot unintentionally start from the user profile, drive root, corporate OneDrive or other unauthorized directories.
5. Investigate whether any unauthorized file contents were read, returned to an agent or transmitted to an external model provider. Distinguish verified evidence from assumptions.
6. Audit existing filesystem isolation and identify any bypasses through direct tool calls, subprocesses, absolute paths, symlinks, junctions or path traversal.
7. Where NEXUS is responsible, implement robust, enforceable project filesystem boundaries with explicit owner authorization for external paths.
8. Add regression tests covering incorrect working directories and unauthorized external directory access.
9. Preserve legitimate coding functionality and all existing execution profiles.

Important constraints:

- Do not recursively search the Windows user profile or corporate OneDrive during this investigation.
- Do not hydrate or download cloud-only files.
- Do not inspect unrelated corporate documents.
- Do not transmit corporate information to model providers.
- Do not assume NEXUS is responsible without evidence.
- Do not treat ignore files or prompt instructions alone as enforceable security boundaries.
- Preserve the existing host-independence requirements.
- Use DeepSeek workers for independent, strictly scoped audit and test work where appropriate.

Provide an evidence-based report covering root cause, security implications, corrective measures, test results and any remaining uncertainty.
