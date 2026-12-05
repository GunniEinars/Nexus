# T6B — Mobile client must not un-pair on unsigned responses (G7)

Mission T6, task 2 of 3. Branch `t6b-mobile-no-unpair`, from `main` (`c005abe`).

## What changed

| File | Change |
|---|---|
| `apps/desktop/src/mobile/client.ts` | Added `needs_repair` to `MobileErrorKind`. The 401 path no longer calls `storage.clear()`; after the D63 confirmation request is also a non-clock 401 it persists a `needsRepair` flag on the credential record and returns `MobileError("needs_repair", "This device is no longer accepted by the workstation — pair again")`. Added `needsRepair(): Promise<boolean>` and `NEEDS_REPAIR_MESSAGE`. A successful signed response now clears the flag (`markActive`); a successful new pairing replaces the credential (and therefore the flag). |
| `apps/desktop/src/mobile/client.test.ts` | Rewrote the two tests that asserted automatic un-pairing; added tests for the impostor double-401, confirmation-200, confirmation-clock, 429/clock, cross-instance persistence, successful re-pair (D26), failed-pair retention, and flag-clearing on a later signed 200. |
| `apps/desktop/src/mobile/shared.tsx` | `MobileClientLike` exposes optional `needsRepair()`. `describeError` maps `needs_repair` to a notice titled with the exact text and a "Re-pair" action; `ErrorView.rePairLabel`/`ErrorNotice` render that label (existing notices keep "Pair again"). Added `NeedsRepairNotice`, which reads the persisted flag on mount and shows the same notice. |
| `apps/desktop/src/mobile/shared.test.tsx` | Added the `needs_repair` mapping, the rendered notice + Re-pair action triggering the pairing callback, unchanged clock/rate notices, and the persisted-on-load notice. |

No other file was touched. `storage.ts`, the pairing protocol, signature/replay/clock checks, host-key pinning and the gateway were not modified.

## Finding addressed (G7 → control → tests)

**G7 — unsigned 401s can un-pair the phone (availability).**

- **Control 1 — never delete automatically.** `client.ts` `errorFor` keeps the credential on every 401. When the D63 confirmation is again a non-clock 401 it calls `setNeedsRepair` (a `storage.save` of the same credential object plus `needsRepair: true`) instead of `storage.clear()`.
  - `client.test.ts` › *MobileClient error mapping* › "keeps the credential and flags needs_repair on an active double 401 (G7: an impostor cannot un-pair)" — two unsigned 401s; storage still holds the same `deviceId`; `needsRepair()` is true; kind/text exact.
  - `client.test.ts` › *refusals that are not revocations* › "keeps the credential and sets needs_repair when the confirming request is refused again".
- **Control 2 — the flag is persisted with the credential and survives a reload.** Stored as an extra optional property on the same credential record; an older record without it reads as `false`. `needsRepair()` is the read method.
  - `client.test.ts` › *refusals that are not revocations* › "persists the needs_repair flag across a new client on the same storage".
- **Control 3 — replace only by a successful new pairing (D26 legitimate path).** `pair()` saves the new credential (no flag) only on success; a failed/abandoned pairing leaves the old credential and flag. The confirmation-200 path sets no flag.
  - `client.test.ts` › *refusals that are not revocations* › "replaces the credential and clears the flag only on a successful new pairing (D26)" and "keeps the old credential and the flag when a new pairing fails".
  - `client.test.ts` › *refusals that are not revocations* › "keeps the pairing on a single transient 401 that a fresh request does not confirm" (confirmation 200 → credential kept, no flag).
- **Control 4 — a later successful signed response clears the flag, credential untouched.** `markActive` clears `needsRepair` when a verified signed response is accepted.
  - `client.test.ts` › *refusals that are not revocations* › "clears the flag on a later successful signed response without replacing the credential".
- **Control 5 — unchanged 429 / clock / pending behaviour.**
  - `client.test.ts` › *refusals that are not revocations* › "keeps the pairing and sets no flag on 429 and on a clock refusal"; "sets no flag when the confirmation returns a clock refusal".
  - Existing pending-401 test remains and passes.
- **Control 6 — UI: notice with the exact text and a Re-pair action that uses the existing pairing navigation (`onPairAgain`, i.e. `goPair`).** The persisted flag is visible on load via `NeedsRepairNotice`/`client.needsRepair()`.
  - `shared.test.tsx` › *needs_repair notice (G7/T6B)*: exact text + "Re-pair" calls `onPairAgain`; clock and rate notices unchanged; persisted flag shows on load and its Re-pair action works.

Unchanged and re-verified by the whole suite: request/response signing (D59), host-key pinning, pending-device 401 handling, network retry, 429 → `rate_limited`, clock 401 → `clock`, `503`/`403`/`428` mapping.

## Decisions taken alone (and why)

1. **Store the flag as an optional field on the same credential record** (`Credential & { needsRepair?: boolean }`) through the existing `CredentialStore.save`, rather than adding methods to `storage.ts`. `storage.ts` is outside the T6B write scope, and the stored shape is backward compatible: a record without the field reads as `false`, and IndexedDB/Memory stores round-trip the extra plain property unchanged.
2. **`needsRepair()` swallows store-read errors and returns `false`.** A read failure is treated like "no flag"; the next request still reports the truth, and the app never crashes on a storage hiccup.
3. **Clearing happens in `markActive`, which all three verified-200 paths reach** (`get`, `command`, `verifyHostKey`). `verifyHostKey` now calls `markActive`; a verified `/r/v1/host` 200 is a successful signed response, so promoting/clearing there is consistent. This avoids a second write path and the re-set bug that clearing inside `verifiedBody` before `markActive` would cause.
4. **The pre-D59 legacy `storage.clear()` in `credential()` is untouched.** It triggers only on locally stored data with no valid `hostId` (never on an attacker-controlled 401) and such a credential cannot verify responses at all. The assignment scoped the change to the 401 path; changing the legacy path was out of scope.
5. **`NeedsRepairNotice` is a new shared building block** because the persisted flag must be visible on load. Screens and `main.tsx` are outside the T6B write scope, so the component is not yet mounted there; the running app already surfaces `needs_repair` on load through each screen's first `client.get()` on mount. Wiring the pre-request banner into `main.tsx`/screens is recorded as follow-up (below).

## Verification (exact commands, this session, on this head)

Run from `apps/desktop`:

```
node node_modules/typescript/bin/tsc --noEmit -p .
```
→ exit 0, no output.

```
node node_modules/vitest/vitest.mjs run
```
→ exit 0; `Test Files 53 passed (53)`; `Tests 593 passed | 1 skipped (594)`.

```
node node_modules/vitest/vitest.mjs run src/mobile/client.test.ts src/mobile/shared.test.tsx
```
→ exit 0; `Test Files 2 passed (2)`; `Tests 45 passed | 1 skipped (46)`.

The 1 skipped test is the pre-existing `IndexedDbCredentialStore` browser round-trip `it.skip`; no test was skipped or weakened to pass.

## Limitations / residual risk

- **IndexedDB persistence of the flag is not executed here.** The Node test environment has no IndexedDB (the existing store test is `it.skip`), so persistence is proven on the in-memory store and structurally on the same record shape. The flag is a plain boolean on the existing credential record, which structured-clone preserves; a real-browser check remains.
- **`NeedsRepairNotice` is not yet mounted by `main.tsx`/the screens** (outside the write scope). The persisted flag still shows on load via the first `get()` returning `needs_repair`; adopting the component would additionally show it before that request completes. Follow-up: mount `NeedsRepairNotice` in the mobile shell.
- **`main.tsx`'s `guarded` wrapper auto-navigates only on `unauthorized`.** `needs_repair` intentionally does not auto-redirect: the screen shows the notice and the owner chooses "Re-pair" (which calls the same `goPair`). This is the intended non-destructive behaviour; it relies on the screens rendering `ErrorNotice`, which the whole-suite screen tests exercise.
- **`python -m pytest` was not run.** T6B is a TypeScript-only mobile change; the mission's mobile check is `tsc` + the whole vitest suite, and the change touches no Python. The Python suite is unaffected and the principal's integration gate re-runs it.
- Real-device/TLS-origin impostor behaviour (the G7 precondition is a valid origin) was simulated by an unsigned-401 fetch stub, not by an actual competing origin.
