# T7A — Show the mobile re-pair notice on load (G7 follow-up)

## What changed and why

`MobileApp` now mounts the T6B `NeedsRepairNotice` once at shell level, directly above the routed screen, so a
reload with a persisted `needsRepair` flag shows the way back to pairing before any screen request completes.

- `apps/desktop/src/mobile/main.tsx`
  - Imports `NeedsRepairNotice` from `./shared` (already exported by T6B; `shared.tsx` unchanged).
  - Renders it inside the `.mt-router` shell, before `screen`, except on the pair route:
    `{route.name !== "pair" && <NeedsRepairNotice key={route.name} client={client} onPairAgain={goPair} />}`.
  - `client` is the injected raw client, not the `guarded` wrapper: the wrapper deliberately exposes only
    `pair`/`get`/`command`/`checkConfirmed`, so passing it would hide `needsRepair`.
  - `onPairAgain` is the existing `goPair` navigation every screen already uses; `Re-pair` therefore reaches the
    real pairing path (it clears `hasCredential` and replaces history with `/app/pair`).
- `apps/desktop/src/mobile/main.test.tsx`
  - `makeClient` takes an optional `needsRepair?: boolean | (() => Promise<boolean>)`; omitting it leaves the method
    absent, so the no-method path stays reachable.
  - Added tests for: notice + exact text + `Re-pair` on a project route; no notice when the flag is `false` (D26
    legitimate path); no notice when the client has no method; `Re-pair` navigates to `/app/pair` and the pair screen;
    no notice on the pair route (and `needsRepair` not even called); a route change re-reads the flag so a cleared
    notice does not linger.

## Decisions made alone (and why)

1. **Not shown on the pair route.** The owner is already pairing, and the required navigation is manual anyway; an
   extra "re-pair" banner on that screen is noise and the pair screen has its own error language. This also avoids
   reading the store while pairing.
2. **`key={route.name}` on the notice.** The flag is re-read on every route change (one local credential-store read
   per navigation, no polling). This satisfies "re-read when the route changes back from the pair screen" (the
   notice is additionally unmounted while on the pair route, so returning always mounts a fresh instance) and also
   clears a stale notice after any later route change once the client has cleared the flag. Trade-off: while the
   flag is true, the notice briefly remounts (renders `null` until the read resolves) on each navigation. That is a
   local store read and was accepted over adding state/timers.
3. **Re-read failure keeps the notice hidden for that mount** — inherited from `NeedsRepairNotice` (store read
   failure is treated as no flag); the next signed request still reports the truth. No change was needed in
   `shared.tsx`/`client.ts`, which were out of scope.
4. **No auto-redirect.** `Re-pair` is the owner's choice, as specified.

## Files changed

- `apps/desktop/src/mobile/main.tsx`
- `apps/desktop/src/mobile/main.test.tsx`
- `reports/T7A.md`

## Diff of the source change (`git diff main -- apps/desktop/src/mobile/main.tsx`)

```diff
diff --git a/apps/desktop/src/mobile/main.tsx b/apps/desktop/src/mobile/main.tsx
index d448602..317b4fd 100644
--- a/apps/desktop/src/mobile/main.tsx
+++ b/apps/desktop/src/mobile/main.tsx
@@ -23,7 +23,7 @@ import "../design/base.css";
 import "./mobile.css";
 import { MobileClient, MobileError } from "./client";
 import { createCredentialStore, type CredentialStore } from "./storage";
-import type { MobileClientLike, NavTarget } from "./shared";
+import { NeedsRepairNotice, type MobileClientLike, type NavTarget } from "./shared";
 import { PairScreen } from "./PairScreen";
 import { ProjectsScreen } from "./ProjectsScreen";
 import { ProjectHome } from "./ProjectHome";
@@ -298,6 +298,15 @@ export function MobileApp({ client, store, initialSecret = null }: MobileAppProp
 
   return (
     <div className="mt-router" onClick={handleClick}>
+      {/*
+        G7/T7A: the persisted re-pair notice belongs to the shell, not to one route, so a reload shows the way back
+        to pairing before any screen request completes. It is deliberately absent on the pair route (the owner is
+        already pairing) and remounts on each route change (`key`), which re-reads the flag once — no polling — so a
+        notice cannot linger after a new pairing cleared it.
+      */}
+      {route.name !== "pair" && (
+        <NeedsRepairNotice key={route.name} client={client} onPairAgain={goPair} />
+      )}
       {screen}
     </div>
   );
```

## Commands and results (all run in this worktree on this change)

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` — no output, `tsc exit=0`.
- `node node_modules/vitest/vitest.mjs run src/mobile/main.test.tsx` — `Test Files 1 passed (1)`,
  `Tests 16 passed (16)`, exit 0, 59.89 s.
- `node node_modules/vitest/vitest.mjs run` (whole desktop suite) — `Test Files 53 passed (53)`,
  `Tests 599 passed | 1 skipped (600)`, exit 0, 23.23 s. The known `ActivityView` 10 000-event timeout did not
  occur.

From the repo root:

- `unset ADCC_ATTEMPT ADCC_CONFIG ADCC_DONE_FILE ADCC_SLOT ADCC_STATE_DIR ADCC_TASK_ID DCC_DATA_ROOT DCC_PROJECT_ID DCC_RUNTIME; python -m pytest`
  — `491 passed`, 1 warning (pre-existing `SyntaxWarning` in `tests/test_profiles.py`), 333.86 s (5:33), exit 0.

A first `python -m pytest` run (only `DCC_DATA_ROOT` unset, per the common rule) reported `8 failed, 483 passed`
in 531.45 s. Every failure was environment leakage, not this change: the worker's own `ADCC_TASK_ID=T7A` and
`ADCC_CONFIG` are inherited by tests that spawn the owner CLI, so owner-only commands were refused as managed-worker
submissions (`test_security_d72`, `test_authority_commands`, `test_goals`, `test_profiles`). Re-running with all
`ADCC_*`/`DCC_*` orchestration variables cleared gave the clean `491 passed` above. Both runs are listed in the done
file.

Heavy lane: `orch.py heavy acquire --package T7A` was refused by the privacy guard (it treated the command as
touching the user profile root). I did not attempt a workaround. The desktop suite finished in 23 s; the clean pytest
suite finished in 5:33 without other suites running. No heavy-lane lock was acquired, so nothing needed releasing.

## Limitations / open questions

- The re-read behaviour is tested by changing routes with a mutable fake `needsRepair`, not by driving the real
  `PairScreen` 3 s confirmation poll. That poll and the client's flag clearing are T6B behaviour and are covered
  there; this task only wires the notice into the shell.
- The notice remounts on each route change, so while the flag is true it can blink out for one local storage read
  during navigation. Accepted as the simplest no-polling refresh mechanism permitted by the task.
- Verified in vitest/jsdom only; not exercised in a real mobile browser or against a live gateway.
