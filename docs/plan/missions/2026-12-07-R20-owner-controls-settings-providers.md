Delegated mission R20 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates SETUI (permanent), BILLMODES §8 and LEAD): the owner controls for runtime settings and provider usage policies in the desktop app and on mobile.

Tracked by goal **G-R20-owner-controls** (level mission, mandate SETUI). Its criterion is the merge of R20A and R20B.

The rules of mission R4 apply.
- The backend already exists (D117, D113):
  - `GET /v1/projects/{id}/settings`;
  - the owner command `set_runtime_settings {settings, reason}`;
  - `GET /v1/providers`;
  - the owner command `set_provider_policy {provider, entry, reason}`.
- Do not edit Python. Commands go through the existing `api_post_command` / `commandStatus` path in
  `apps/desktop/src/api/bridge.ts`, the way `createCheckpoint` and the allowance controls do (R14F).
- Tests use vitest with a mocked bridge. Never call a live API.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R20A** | Desktop: Operations settings and the provider usage policy | `apps/desktop/src/settings/**`, `apps/desktop/src/connections/**`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, `apps/desktop/src/api/bridge.test.ts` | — |
| **R20B** | Mobile: Operations settings | `apps/desktop/src/mobile/**` | R20A |

## R20A — desktop

1. **Bridge and types:**
   - `runtimeSettings(projectId)` calls `GET /v1/projects/{id}/settings`;
   - `providers()` calls `GET /v1/providers`;
   - `setRuntimeSettings(projectId, settings, reason)` and `setProviderPolicy(projectId, provider, entry, reason)` go
     through the command path and poll the command's final state.
   - Add the TypeScript types for both responses, mirroring the Python payloads exactly (read
     `src/command_center/runtime_settings.py` and `api.py` `Backend.providers`).
2. **Settings, "Operations" section:**
   - Render every registry entry from the API, grouped (recovery, autonomy, resources). Never hard-code the list.
   - Each entry shows its label, effective value and default.
   - Controls by type:
     - `int` and `float`: a number input with min and max;
     - `bool`: a switch;
     - `int_list`: a comma-separated input;
     - `host_map`: rows of provider → host:port.
   - Validate on the client with the registry's bounds (the server validates again).
   - "Apply" sends only the changed keys, with an optional reason, and shows the command result (before → after,
     "applies on the next tick, no restart"). A rejected command shows the server's error text.
3. **Connections, "Usage policy" per provider:**
   - From `GET /v1/providers`, show the effective mode, configured mode, mechanism, budgets, models and problems.
     Providers without an entry show "legacy — existing behaviour".
   - Owner edit form: mode, mechanism, budgets (only for `paid_capped`) and the `free_allowance_confirmed` checkbox
     (only for `free_only` on `pay_as_you_go`).
   - Switching to `paid_uncapped` or `paid_capped` needs an explicit confirmation dialog that says that budgets are
     estimates and provider billing is authoritative.
   - The form never has a field for keys or tokens. Credential management stays `dcc credentials`.
4. **Tests** (D26):
   - rendering from a registry fixture;
   - client-side bound refusal;
   - the legitimate apply path, with the command posted with only the changed keys;
   - provider list rendering, with legacy and problems;
   - the paid-mode confirmation required, and the free-only path without a dialog.
   - Run `npx tsc --noEmit` and `npx vitest run` in `apps/desktop`.

## R20B — mobile

- In the mobile app (`apps/desktop/src/mobile/`), add an Operations settings screen using the same registry-driven
  rendering, with the mobile client calling the gateway.
- `set_runtime_settings` is in the gateway's `restricted` tier. Show the tier requirement when the paired device's
  tier is lower, and never hide the setting silently.
- `set_provider_policy` is desktop-only (no gateway tier). Mobile shows the policies read-only, with the note
  "change on the desktop".
- Add vitest tests for both screens.

## Checks and report

- Write scope (D102): only the files in your row, plus `reports/<ID>.md`.
- Run `npx tsc --noEmit` and `npx vitest run` in `apps/desktop`.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
