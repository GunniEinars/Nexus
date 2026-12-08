Delegated mission R23 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates PORTABLE and APPCTL, both permanent): the evidence base for a self-sufficient, multi-device NEXUS.

Tracked by goal **G-R23-portability** (level mission, mandate PORTABLE). Its criterion is the merge of R23A.

**Context.**
- NEXUS must install on any Windows computer and set itself up from the app:
  - runtime, data root, linked tools (Kilo, Claude Code, Trae, Codex, Antigravity, local models);
  - service keys (D123), projects, services and the start at sign-in (D123);
  - the user's own preferences.
- A phone must install the mobile app and pair with the desktop as a user flow.
- Today parts of it assume this one computer.

**Rules.**
- **Read-only audit** of this repository's code, templates, tests and docs. No installation, no network, no inference.
- Never read the user profile, OneDrive, Documents, Desktop, Downloads, any `state/logs` folder or credential folders.
- Cite `file:line` for every finding, and mark each one **verified** or **inferred**.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R23A** | Portability and first-run audit | new `docs/research/PORTABILITY_AUDIT.md` | — |

## R23A

1. **Machine-specific assumptions.**
   - Find every hard-coded or this-machine-only value in `src/`, `apps/desktop/src`, `apps/desktop/src-tauri/src`, `templates/` and `config/`. This includes:
     - user names;
     - absolute paths (`C:/Users/...`, `.nexus-tools`, a Trae extension path for `kilo.exe`, Store Python aliases);
     - fixed ports;
     - assumed tool locations;
     - assumptions that a tool is on PATH.
   - For each, give where the value comes from today, what happens on a fresh computer, and the self-setup replacement (discovery, a setting with a default, or a guided step).
2. **First run on a fresh computer.** Trace what a new user must do today, step by step, from nothing to a working project with workers. For each step, record whether it is a terminal command, a manual file edit or already an app action:
   - the Python runtime: how `~/.nexus-tools/python` gets installed (D99/D83);
   - `dcc runtime snapshot/promote`;
   - project registration (D42);
   - harness discovery (`dcc host discover`, D59);
   - Kilo sign-in or keys (D123);
   - `service use-dedicated`;
   - keeper and API;
   - the desktop app finding the API.

   Then propose an ordered **first-run wizard**: each step's detection, the user action, the app control, and the failure messages.
3. **Linking tools.** For each harness and tool:
   - how NEXUS can detect it on any computer (registry-free: PATH, known per-user install folders, VS Code/Trae/Cursor extension folders found by enumeration of those specific folders only, never a profile-wide search);
   - its version and sign-in status;
   - what "link" means: the binary path stored per host, plus the key or sign-in status (D123 keys).

   Use existing code: `host.py`, `profiles.py`, `adcc_settings.py`, the Connections view.
4. **Phone pairing and sync.**
   - From the existing gateway and mobile code and docs (D52, D84, R3–R5, `docs/research/mobile/`), describe today's pairing flow and what blocks a real phone on another network.
   - Lay out the options for the network path (loopback plus tunnel, Tailscale Serve, LAN), each with security properties and the owner decisions it needs.
   - Propose the user flow: install the mobile app, scan a QR code in the desktop app, confirm the code, sync.
5. **Gap list**, ranked by user impact, each with a proposed mission split: protected modules go to the principal, the UI goes to workers.

## Checks and report

- Write scope (D102): only your file plus `reports/R23A.md`.
- Check: `python -m pytest tests/test_docs_integrity.py`.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
