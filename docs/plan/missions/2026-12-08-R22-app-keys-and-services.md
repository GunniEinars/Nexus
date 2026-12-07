Delegated mission R22 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate APPCTL, permanent): the screens for service keys and NEXUS service control in the desktop app.

Tracked by goal **G-R22-app-controls** (level mission, mandate APPCTL). Its criterion is the merge of R22A.

The rules of mission R4 apply.
- The backend and the Tauri commands exist (D123). Do not edit Rust or Python.
- Tests use vitest with a mocked `invoke`. Never call a real command.

**Tauri commands available** (in `apps/desktop/src-tauri/src/main.rs`):
- `credential_services()`: JSON `{services: [{name, label, used_by, env, url, present, set_utc}]}`.
- `credential_set({name, secret})`: stores a key; resolves to `{"name","stored":true}`.
- `credential_remove({name})`.
- `dcc_control({action})`, with the actions `keeper_enable`, `keeper_disable`, `keeper_status`, `autostart_on`, `autostart_off`, `autostart_status`. These sit beside the existing `api_start`, `api_restart` and `supervisor_*`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R22A** | Settings: Service keys and NEXUS services | `apps/desktop/src/settings/**`, `apps/desktop/src/health/**`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, `apps/desktop/src/api/bridge.test.ts` | — |

## R22A

1. **Bridge and types.** Add `credentialServices()`, `setCredential(name, secret)`, `removeCredential(name)` and `serviceControl(action)` through `invoke`, with types for the outputs.
2. **Settings → "Service keys".** One row per service from `credential_services`, showing:
   - the label;
   - what it is used for;
   - "Saved <time>" or "Not set";
   - a link to where the key is created (`url`; open it with the existing external-link helper, or show it as text).

   Each row has a **password** input (`type=password`, `autocomplete=off`, never echoed, never logged, never put in component state longer than the submit) with **Save** and **Remove** buttons.
   - After Save, clear the input and refresh the list.
   - Show the launcher's error text on failure.
   - Never render, log or keep the key after the call.
   - Test that the input is cleared and that the key never appears in the rendered DOM after saving.
3. **Settings → "NEXUS services"** (extend the existing Service health panel, `health/ServiceHealth.tsx`):
   - **Keeper:** state (enabled or running, from `keeper_status`), with Enable and Disable buttons.
   - **"Start NEXUS when I sign in to Windows":** a switch backed by `autostart_status`, `autostart_on` and `autostart_off`, with the explanation "Starts the NEXUS keeper at sign-in; it restarts the local API and the project supervisors. No administrator rights."
   - **Local API:** the existing start and restart controls, if not already shown there.
   - Disable each button while its action runs, and show the result or the error.
4. **Tests** (D26): rendering of the rows, the legitimate save path with the input cleared, a failed save showing the error, the remove path, and the switch toggling through the right actions.
5. Run `npx tsc --noEmit` and `npx vitest run` in `apps/desktop`.

## Checks and report

- Write scope (D102): only the files in your row, plus `reports/R22A.md`.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
