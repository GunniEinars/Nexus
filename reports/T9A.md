# T9A — Desktop: confirm pending mobile devices (G6h UI)

Branch `t9a-desktop-pending-devices`, from `main` at `6b50405`. Scope: the desktop bridge, API types, the
Connections view and their tests. No Python, `src-tauri`, `mobile/client.ts` or `docs/security/` changes.

## What changed

- `apps/desktop/src/api/types.ts`
  - `PendingDevice` (mirror of `GET /v1/remote/pending`, every string untrusted) and
    `RemoteConfirmResult` = `{outcome: "confirmed", device_id}` or `{outcome: "mismatch" | "invalid" |
    "rate_limited" | "failed", detail}`.
- `apps/desktop/src/api/bridge.ts`
  - `Bridge.remotePending()` and `Bridge.remoteConfirm(deviceId, code)`, both documented.
  - `TauriBridge.remotePending()` reads `GET /v1/remote/pending` through `getOrNull`; a 404 (older API) is `[]`,
    any other error propagates.
  - `TauriBridge.remoteConfirm()` validates `/^dev-[0-9a-f]{10}$/` and `/^[0-9]{6}$/` locally first (invalid resolves
    without invoking), then `invoke<string>("api_remote_confirm", { deviceId, confirmationCode })`. Rejections map by
    prefix: `HTTP 409:` → mismatch, `HTTP 400:` → invalid, `HTTP 429:` → rate_limited, anything else → failed; the
    detail is the message cut to 300 characters; it never throws. A 2xx body is parsed for `device_id` (the requested
    id is the fallback for an unexpected body).
  - `FakeBridge`: `data.remotePending` seeds a mutable `pendingDevices` list; `remoteConfirms` records every attempt;
    a matching code removes the device and resolves confirmed, a wrong code resolves mismatch; `remoteConfirmError`
    forces any outcome for a test.
- `apps/desktop/src/views/ConnectionsView.tsx` / `.css`
  - New `PendingDevicesCard` rendered first among the cards. Hidden entirely while the list is empty or not yet
    loaded. Per device: name (fallback "Unnamed device"), redeem time (`<time>` with the raw UTC string), projects when
    present, device id, and the 6-digit code in large monospace (`var(--font-mono)`, `var(--t-hero)`).
  - Guidance exactly `Confirm only if the phone shows the same code`.
  - Two-step confirm: `Confirm…` opens an inline `Confirm <name> with code <code>?` with `Yes, confirm` / `Cancel`;
    only `Yes, confirm` calls `remoteConfirm`, and every button is disabled while a request runs.
  - Outcomes: success `role="status"` "`<name> is confirmed`"; mismatch `role="alert"` exactly "The code does not
    match this device"; invalid/rate_limited/failed `role="alert"` "Could not confirm: `<detail>`" plus the hint
    "You can also confirm on this computer with `dcc remote confirm`.".
  - The list refreshes on mount, after every confirm attempt and every 10 s; the interval is cleared on unmount and a
    re-entrancy guard prevents overlapping requests (a refresh requested during a poll is folded into one more fetch).
    A failed refresh keeps the last list and shows no error.
  - All device strings (name, projects, code, id) are React text only; no HTML injection path.
- `apps/desktop/src/api/bridge.test.ts` (new) and `apps/desktop/src/views/ConnectionsView.test.tsx` (extended).

## Decisions made alone

- **Success message placement.** The success `role="status"` line is a sibling of the card, so it stays visible after
  the confirmed device leaves the list and the card hides (the spec allowed this choice). Problem outcomes stay
  inside the card, where the device remains pending.
- **Card only in the discovered-profile view.** The card lives in the card column, so the view's existing loading,
  host-error and not-discovered states are unchanged; mobile confirmation is shown once host information is present.
- **Raw UTC redeem time.** The raw string is shown in a `<time dateTime>` element, which the spec accepts and keeps
  tests locale-independent.
- **FakeBridge failure injection.** `remoteConfirmError` is a mutable field rather than seeded data, matching the
  existing `controlErrors` test-helper style.
- **Confirmed device id.** Taken from the response body when it is a string, otherwise the requested id.
- **No docs/DECISIONS edit.** The scheduler's write scope forbids it; D84 already records the behaviour.

## Commands run (final source head)

From `apps/desktop`:

1. `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no diagnostics.
2. `node node_modules/vitest/vitest.mjs run src/views/ConnectionsView.test.tsx src/api/bridge.test.ts` — 2 files
   passed, 31 tests passed, exit 0.
3. `node node_modules/vitest/vitest.mjs run` — 54 files passed, 639 passed, 1 skipped (640), exit 0, 21.86 s.

The heavy-lane helper (`orch.py heavy acquire --package T9A`) was refused by the privacy/content-free guard (a script
under the user profile touched a protected path); per the rules I did not work around it. The whole suite completed
in 21.86 s, well under the 5-minute heavy-lane threshold, so no lane was held.

## Limitations

- `src-tauri` is out of scope, so the Tauri command `api_remote_confirm` does not exist yet. Until the principal adds
  it, a real confirm rejects with Tauri's unknown-command string and the view shows "Could not confirm: …" plus the
  CLI hint; the pending list still works through `api_get`. No fallback route was attempted.
- No GUI/Tauri integration check was possible here; the view and bridge were verified only under jsdom with
  FakeBridge and a mocked `@tauri-apps/api/core`.
- The API's 415/413 responses are mapped to `failed` (only 409/400/429 have dedicated outcomes, per the contract).

## Open questions

- The principal's `api_remote_confirm` should keep the documented error convention (`HTTP <code>: <body>`) so the
  prefix mapping holds.
