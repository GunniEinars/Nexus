# AGENTS.md — instructions for coding agents working on this repository

This repository is the orchestration harness itself (supervisor, janitor, native lifecycle, privacy guard). Read
`README.md`, then `docs/ARCHITECTURE.md` before changing behaviour; consult `docs/DECISIONS.md` (append-only, very
long) by D-number: the newest entries and every Dn the change touches (every rule cites its Dn).

## Permanent safety rules

1. **Never terminate processes by hand.** No `taskkill`, `Stop-Process`, `kill` or ad-hoc termination code — not in
   tests, not in helper scripts, not interactively (DECISIONS D1). The **only** exception, authorized by the owner
   (D33), is the supervisor's ownership-verified cancellation mechanism (D34): it may end the process tree of a
   worker run that DCC itself started and still owns (job object handle, no PID-based targeting), after graceful
   cancellation is unavailable or failed, with bounded escalation and recorded states. Never terminate unrelated
   Kilo, Claude, Trae or workstation processes. Every process a test starts must exit by itself or through that
   mechanism on a process the test started. If something hangs, report it.
2. **No elevation.** The workstation has no administrator rights: never run anything that can raise a UAC prompt
   (installers, `winget`, `choco`, `msiexec`, `RunAs`, `npm install -g`, machine PATH/HKLM/service changes).
   User-space installs only (D11).
3. **Privacy guard.** Tool output goes to the model provider. Never read, list, search or print protected
   locations (configured in `privacy/protected_roots.json`), raw worker transcripts (`<state>/logs/`), user
   Documents/Desktop/Downloads/OneDrive, or real source material. If the guard refuses a call, do not work around
   it (no alternative spellings, other tools or copies). Never commit `privacy/protected_roots.json`,
   `privacy/authorized_corpora.json`, `privacy/identifier_vocab.json`, a real `command_center.json` or any state
   directory. Never put client names, project numbers, real file names, credentials, API keys, tokens or session ids
   into this repository.
4. **No paid sessions in tests.** Tests must never launch the real worker (Kilo) or architect (Claude): point
   `worker_command`/`architect_command` at `tests/stubs/` and keep `auto_architect` false unless the stub
   architect is configured. No network access in tests.
5. **Native apps** only through `native.py` (isolated root, lane lock, verified start, graceful close). Never
   automate or inspect OS Open/Save-As/folder dialogs (D4).
6. **Destructive tools.** `privacy/kilo_session_purge.py --apply` deletes data from the Kilo session store; agents
   never run it with `--apply`.
7. **Honesty.** Report exactly what you ran and what passed or failed, with counts. Never state a number you did not
   measure in the session (D8). Distinguish "verified here" from "verified in the source project".

## Engineering rules

- Behaviour changes are documented in `docs/DECISIONS.md` (append a numbered entry; numbers are referenced from
  code) and, where relevant, `docs/ARCHITECTURE.md` and `docs/CURRENT_STATE.md`.
- Keep the runtime standard-library only. Keep Windows specifics explicit.
- `tasks.json` has one writer: `orch.py` under `state.lock`. Workers signal completion only through the done file.
- New configuration goes through `adcc_settings.py` with a default equal to current behaviour and an entry in the
  example config and ARCHITECTURE "Configuration".
- Run `python -m pytest` before committing. Commit locally; never push unless the owner says so.
