Delegated mission T8 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements part of owner mandate SECDEC §6 (gateway findings G6e, G6g) and §7 (application-owned API lifecycle); findings register docs/security/FINDINGS_REGISTER.md): gateway audit integrity and device-session expiry; desktop-owned API lifecycle.

Context: read `AGENTS.md`, `docs/security/THREAT_MODEL.md`, the register rows G6e and G6g, and `docs/DECISIONS.md` D52, D59, D63, D72 and D75 first. No new dependency. Tests: `python -m pytest` at the repo root and `npx vitest run` in `apps/desktop`; for Rust, `cargo check` in `apps/desktop/src-tauri`. Every control needs a test that the legitimate path still works (D26).

Hard rules:
- Never weaken authentication, signatures, the replay, clock or rate checks, or the pairing protocol.
- Do not touch `orch.py`, `commands.py`, `store.py`, `dcc.py`, `lowil.py`, `safeint.py`, `statelabels.py`, `broker.py`, `ownedjob.py` or `docs/security/`.
- Never read any `state/logs/` folder.

Plan: two worker tasks with these exact, non-overlapping write scopes.

## T8A (no dependencies) — gateway: tamper-evident audit (G6g) and expiring device sessions (G6e)

Scope: `src/command_center/gateway.py`, `tests/test_gateway.py`.

1. **G6g — hash-chained audit.** Every audit record gets `prev` (the SHA-256 hex of the previous record's exact line
   bytes; the first record uses 64 zeros) and `seq`.
   - Add `verify_audit()`, returning `{"ok": bool, "records": n, "first_bad": seq or None}`.
   - Existing unchained lines at the start of an old file are accepted as a legacy prefix and reported (`legacy: n`).
   - Appends stay atomic per line and safe under the existing lock.
   - Document in a docstring that a writer able to rewrite the whole file can recompute the chain. It detects partial
     edits and truncation in the middle, not a complete rewrite by a same-identity writer.
   - Tests: a clean chain verifies; an edited, deleted or reordered middle line is detected at the right `seq`; a
     legacy prefix is accepted.
2. **G6e — device session expiry.**
   - Each active device record gets `expires_utc`, set at owner confirmation. The default is
     `REMOTE_DEVICE_DAYS = 30`, overridable by `device_days` in the remote state (owner-set; 1–365).
   - `verify` refuses an expired device exactly like an unknown one: the same 401, no detail to the client, and an
     audit line `device_expired`.
   - Devices confirmed before this change, which have no `expires_utc`, get it set lazily to confirmation time +
     default, or now + default if unknown. They are never immediately locked out.
   - The owner re-confirms or re-pairs to renew; add `renew(device_id)` on the owner side, with a test.
   - Tests: a fresh device works; an expired one is refused; a legacy device gets an expiry and keeps working; renew
     extends it; revocation is unchanged.

## T8B (no dependencies) — desktop-owned local API lifecycle (SECDEC §7)

Scope: `apps/desktop/src-tauri/src/main.rs`, `apps/desktop/src/App.tsx`, `apps/desktop/src/App.test.tsx`,
`apps/desktop/src/components/HealthBar.tsx`, `apps/desktop/src/components/HealthBar.test.tsx`, and
`apps/desktop/src/bridge/*` only where a new control action must be declared.

The finished app must not need a terminal to keep its API running.

1. **Start detached from the app's own process tree.** The Tauri `api_start` control must start the API with
   `CREATE_BREAKAWAY_FROM_JOB` in addition to its current flags, falling back to the current flags when breakaway is
   refused, so the API survives the desktop app closing.
2. **New control `api_restart`.** It runs the launcher's `api stop`, waits up to 5 s for the endpoint to stop
   answering health, then starts as above. Wire it to:
   - the T7C stale-runtime warning in the HealthBar, as a "Restart API" button;
   - the command palette.
3. **Startup check.** At app start, when the API health is unreachable, the app starts the API once automatically.
   - This is controlled by a setting with default on, stored where the existing UI settings are stored.
   - It shows "Starting local API…", and it never loops: one automatic attempt per app launch, then the existing
     manual button.
4. Tests: FakeBridge tests for the automatic single attempt, no repeat after failure, the restart button only when
   stale, and the palette entry. Rust: `cargo check` clean.

## Acceptance

- Full `python -m pytest`, `npx vitest run` and `cargo check` pass on the integrated main.
- The principal engineer reviews every diff before integration into canonical.
