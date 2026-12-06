Delegated mission T9 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements the UI part of G6f/G6h from owner mandate PYRT §4; DECISIONS D84): pairing confirmation in the desktop and clearer pairing guidance on the phone.

Context: read `AGENTS.md` and `docs/DECISIONS.md` D52, D63 and D84 first.

**API contract (already implemented, D84; do not change Python):**
- `GET /v1/remote/pending` returns `{"pending": [{"device_id", "name", "projects", "redeemed_utc", "confirmation_code"}]}`.
- `POST /v1/remote/confirm` with body `{"device_id", "confirmation_code"}` returns:
  - 200 `{"device_id", "status": "active", "confirmed_by": "desktop"}`;
  - 409 when the device and code do not match;
  - 400 when the request is malformed.
- Both use the same token authentication as every other API call.

Tests: `npx vitest run` and `npx tsc --noEmit` in `apps/desktop`. No new dependency. Colours come from Signal 2 tokens only (V01). Every check needs a test of the legitimate path (D26). Never read any `state/logs/` folder.

Hard rules:
- Do not touch any Python file, `src-tauri`, `apps/desktop/src/mobile/client.ts`, or `docs/security/`.
- Untrusted strings (device names) are rendered as text only.

Plan: two worker tasks with these exact, non-overlapping write scopes.

## T9A (no dependencies) — desktop: confirm pending mobile devices

Scope: `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, `apps/desktop/src/api/bridge.test.ts` (create
it if absent), `apps/desktop/src/views/ConnectionsView.tsx`, `apps/desktop/src/views/ConnectionsView.css`,
`apps/desktop/src/views/ConnectionsView.test.tsx`.

- Add bridge methods `remotePending()` and `remoteConfirm(deviceId, code)` following the existing GET/POST patterns
  in `bridge.ts`. Add the matching types, and FakeBridge support where FakeBridge is defined.
- In the Connections view, add a "Mobile devices awaiting confirmation" card:
  - each pending device shows its name, redeem time and the 6-digit code in large monospace;
  - the text reads: "Confirm only if the phone shows the same code";
  - the Confirm button sits behind an explicit confirmation step;
  - outcomes: success, wrong code (409, "The code does not match this device"), or failure;
  - the list refreshes after an action and every 10 s while the view is open;
  - when there are no pending devices the card is hidden.
- Tests (FakeBridge): list shown, confirm success, 409 message, hidden when empty, names rendered as text.

## T9B (no dependencies) — phone: pairing guidance

Scope: `apps/desktop/src/mobile/PairScreen.tsx`, `apps/desktop/src/mobile/PairScreen.test.tsx`.

After a successful redeem (status pending), show the confirmation code prominently with this text: "Ask the
workstation owner to confirm this code in NEXUS (Connections → Mobile devices) or with `dcc remote pending`. The code
belongs to this phone only." Keep the existing waiting and polling behaviour unchanged. Tests: the code and the
guidance are shown after pairing; the existing behaviour is unchanged.

## Acceptance

- `npx vitest run` and `npx tsc --noEmit` pass on the integrated main.
- The principal engineer reviews both diffs before integration into canonical.
