# T8B — Desktop-owned local API lifecycle (SECDEC §7)

Worktree `wt-t8b-api-lifecycle`, branch `t8b-api-lifecycle`, base `main` at `3647c93`.
Mission text: `docs/plan/missions/2026-12-05-T8-gateway-audit-sessions-and-api-lifecycle.md` (T8B).

## Outcome

The desktop app can now keep its local API running without a terminal:

- `api_start` spawns the API with `CREATE_BREAKAWAY_FROM_JOB`, falling back to the previous flags if the job
  forbids breakaway.
- A new `api_restart` control stops the API, waits up to 5 s for `/v1/health` to stop answering, then starts it
  again. If it is still answering after 5 s it returns an error instead of starting a second instance.
- The stale-runtime warning in `HealthBar` has a **Restart API** button when the parent passes a handler.
- The command palette has **Restart local API** when the API is reachable and an autostart toggle.
- At launch, the app makes exactly one automatic `api_start` when the API is first seen unreachable and the
  setting is on (default). A ref latches on the first known health answer, so it never repeats in that launch.

## Files changed

- `apps/desktop/src-tauri/src/main.rs`
  - `api_spawn_flags(breakaway)` and `spawn_api_detached()` factor the spawn used by `api_start` and `api_restart`.
  - `api_health_answers()` performs the authenticated `GET /v1/health` with a 1 s timeout.
  - `api_restart` runs `dcc api stop` synchronously, polls every 250 ms for at most 5 s, refuses to start a second
    instance on timeout, then starts through the same helper.
  - Unit test `api_spawn_flags_add_breakaway_only_when_asked`.
- `apps/desktop/src/api/bridge.ts`
  - `"api_restart"` added to `ControlAction`.
  - `FakeBridge.controlErrors` lets tests make a control reject; existing behaviour is unchanged when empty.
- `apps/desktop/src/shell/preferences.ts` / `.test.ts`
  - `API_AUTOSTART_KEY = "dcc-api-autostart"`, `loadApiAutostart()` (default on; only stored `"off"` disables)
    and `saveApiAutostart()`, guarded like the existing theme/motion helpers.
- `apps/desktop/src/components/HealthBar.tsx` / `.test.tsx`
  - Optional `onRestartApi` / `restarting`; the button renders only when `api_runtime.stale === true` **and** a
    handler is given. Nothing new renders otherwise. Tokens/classes only (`btn ghost`).
- `apps/desktop/src/App.tsx` / `.test.tsx`
  - One-shot auto-start effect with a launch-scoped ref; "Starting local API…" in the offline card as a
    `role="status"` while the automatic attempt is in flight.
  - `restartApi()` wired to the palette and to `HealthBar`; errors go to `apiError` like `startApi`.
  - Palette: "Restart local API" (`api-restart`, Operate) when reachable, existing "Start local API" when
    unreachable, and "Turn off/on automatic API start" (View) persisting through `saveApiAutostart`.
  - The existing manual-start test now sets the setting to `"off"` first so it tests the manual path only.

## Decisions made alone

- **Autostart latch point.** The ref latches on the first non-null `apiReachable` value, including `true`. That is
  what implements "reachable at first sight → never auto-start in this launch"; a later outage does not auto-start.
- **Palette group for the autostart toggle.** The spec allowed View or Operate; I used **View** because it is an
  app preference like theme/sidebar, while start/restart stay in **Operate**.
- **Feedback duration.** The automatic status uses the same 4 s feedback window as the existing manual
  "Starting…" button. The Tauri spawn returns immediately, so a promise-scoped flag would be invisible in tests
  and in practice; 4 s matches existing behaviour and clears on its own.
- **Health probe auth.** `/v1/health` is behind `_guard()` in `api.py`, so the restart poll sends the bearer token
  and uses a 1 s timeout, matching `api_get`'s pattern.
- **Fallback text.** On a refused breakaway, `api_start` returns `"API starting (the job forbids breakaway;
  started with the fallback flags)"`; the unchanged text is returned on the normal path.
- **Test helper.** `FakeBridge.controlErrors` is the smallest way to test the failed-start/no-loop path without
  subclassing or changing the `Bridge` interface.

## Commands and results

All runs in this worktree, base `3647c93` plus the changes above. `CARGO_TARGET_DIR` was **empty**, so the default
`apps/desktop/src-tauri/target` (gitignored) was used. Tauri's `generate_context!` needs `../dist`, so the frontend
was built first with `node node_modules/vite/bin/vite.js build` (gitignored output).

Authoritative final runs:

| Command | Result |
|---|---|
| `node node_modules/typescript/bin/tsc --noEmit -p .` (`apps/desktop`) | exit 0, no diagnostics |
| `node node_modules/vitest/vitest.mjs run` (`apps/desktop`) | 53 files, **616 passed, 1 skipped, 0 failed**, exit 0 |
| `cargo check` (`apps/desktop/src-tauri`) | exit 0, no errors |
| `cargo test` (`apps/desktop/src-tauri`) | **4 passed, 0 failed**, exit 0 |
| `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q` (repo root) | **512 passed, 0 failed**, exit 0 (298.36 s) |

The Python run had to unset `ADCC_TASK_ID` in addition to the two variables named in the assignment. This worker is
itself a managed task, and `orch.py command` derives the issuer from `ADCC_TASK_ID`; with it set, owner-only tests
such as `new_principal_session`, `set_model`, `set_execution`, `goal_*` and the scope-violation test are refused by
design. Diagnostics (for transparency):

- `env -u DCC_DATA_ROOT -u ADCC_ROLE python -m pytest -q` → **9 failed, 503 passed**, exit 1. All 9 failures were
  owner-only CLI paths refused because `ADCC_TASK_ID=T8B` was inherited; none is desktop code.
- Re-running those 9 with `ADCC_TASK_ID` still set → 8 failed, 1 passed.
- One representative test (`test_new_principal_session_command`) with `ADCC_TASK_ID` included in the unset list →
  1 passed, confirming the environment cause.
- Targeted desktop run (earlier iteration): 3 files, 49 passed, exit 0.

## Cargo environment note

Plain `cargo check` first failed because the default GNU toolchain could not find `dlltool.exe`, then because the
toolchain's bundled `dlltool.exe` could not start its assembler. Both are environment gaps, not code: this machine
has MSYS2 binutils at `C:/msys64/mingw64/bin`. The successful commands prepended that directory:

```
export PATH="/c/msys64/mingw64/bin:$PATH"
cargo check
cargo test
```

No dependency was added and nothing was installed.

## Heavy lane

The instructed heavy-lane `orch.py heavy acquire --package T8B …` call was refused by the content-free privacy
guard ("recursive enumeration of the user profile root"). I did not bypass it; the long Python suite ran directly.
This is reported so the principal knows concurrency was not coordinated through the heavy lane.

## Limitations / unverified

- `api_restart` and breakaway are verified by `cargo check` plus a unit test of the flag composition only. No real
  API was stopped/started in this worker session, and Windows Job Object breakaway behaviour was not observed at
  runtime. A native smoke test is still owed.
- The 5 s stop window and 1 s health timeout are the spec values; no runtime timing measurement was made.
- No manual desktop/GUI check was performed.
- `docs/DECISIONS.md` was not updated because the write scope excludes it; the principal may want a D-entry for the
  new control and the autostart setting.
- Open question for the principal: whether the 4 s "starting" feedback window should instead follow actual spawn
  completion for faster UX.
