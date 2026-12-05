Delegated mission T7 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements follow-ups listed in the owner-requested status report STATUS2 and LIVE_PLAN): operability follow-ups.

Context: read `AGENTS.md` and `docs/DECISIONS.md` D52, D63, D70, D74 and D75 first. No new dependency. Tests: `python -m pytest` at the repo root and `npx vitest run` in `apps/desktop`. Every new check needs a test that the legitimate path passes, not only the failure path (D26).

Hard rules:
- Do not touch `orch.py`, `commands.py`, `store.py`, `dcc.py`, `gateway.py`, `lowil.py`, `safeint.py`, `statelabels.py`, `localroute.py` or anything under `docs/security/`.
- Never weaken authentication, signatures or the existing mobile security behaviour.
- Never read files under any `state/logs/` folder.

Plan: three worker tasks with these exact, non-overlapping write scopes.

## T7A (no dependencies) — show the mobile re-pair notice on load

Scope: `apps/desktop/src/mobile/main.tsx`, `apps/desktop/src/mobile/main.test.tsx`.

`NeedsRepairNotice` (in `shared.tsx`, from T6B, G7) reads the persisted `needsRepair` flag so that a reload shows the
way back to pairing. It is not mounted anywhere yet. Mount it once at app level:
- above the routed screens;
- with the app's existing pairing navigation as `onPairAgain`.

Tests:
- the notice shows when the client reports `needsRepair() === true`;
- it does not show when the flag is false;
- the pairing navigation is triggered by the button;
- existing routes are unaffected.

Do not change `client.ts` or `shared.tsx`.

## T7B (no dependencies) — the local API states which runtime it serves

Scope: `src/command_center/api.py`, `tests/test_api.py`.

Problem: after a runtime promotion, an API process left running still serves the old code. New routes then return
404 and nothing says why.

Change: `GET /v1/health` adds `"runtime": {"serving": <id or null>, "promoted": <id or null>, "stale": <bool>}`.
- `serving`: the runtime id when the API module runs from `<data root>/runtime/<id>/...`, else null (a development
  checkout).
- `promoted`: read from `<data root>/runtime/current.json` (`runtime` key).
- `stale`: true only when both are known and differ.

The read must not fail health. Any error gives null values and `stale: false`.

Tests:
- running from a fake runtime path that matches current gives `stale: false`;
- a mismatch gives `true`;
- a dev checkout gives nulls;
- an unreadable `current.json` gives nulls and health is still 200.

## T7C (no dependencies) — desktop warning for a stale API

Scope: `apps/desktop/src/shell/HealthBar.tsx` (or the existing health/status bar component; find it first and use
that file and its test only), its test file, and `apps/desktop/src/bridge/types.ts` only if a type must be extended.

When the health response carries `runtime.stale === true`, show a compact warning: "Local API serves an older
runtime — restart the API". It links to the existing "Start local API" or restart control if one exists; otherwise
it is text only.
- Colours from Signal 2 tokens only (V01).
- Nothing is shown when the field is absent (older API) or false.
- Tests cover stale, not stale and absent.

## Acceptance

- Full `python -m pytest` and `npx vitest run` pass on the integrated main.
- Each task is merged by the normal review lifecycle.
- The principal engineer reviews every diff before integration into canonical.
