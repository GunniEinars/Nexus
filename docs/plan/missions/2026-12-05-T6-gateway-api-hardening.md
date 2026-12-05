Delegated mission T6 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements remediation track T6 of owner mandates SEC/ISO; findings register docs/security/FINDINGS_REGISTER.md): gateway and local API hardening.

Context: read `AGENTS.md`, `docs/security/THREAT_MODEL.md`, `docs/security/FINDINGS_REGISTER.md` (rows G6b, G6c, G6d, G7, G10a, G10d) and `docs/DECISIONS.md` D52, D59, D63, D72 first. Python stdlib only, plus TypeScript for the mobile client. No new dependency. Tests: `python -m pytest` (repo root) and `npx vitest run` (apps/desktop). Every control needs a test that the legitimate path still works, not only that the bad path is refused (D26).

Hard rules:
- Never add an unauthenticated command path.
- Never weaken signature, replay or clock checks.
- Do not change the pairing protocol, the request or response signature formats, or the host key (principal-owned).
- Do not touch `orch.py`, `commands.py`, `store.py`, `dcc.py` or `localroute.py`.

Plan: three worker tasks with these exact, non-overlapping write scopes.

## T6A (no dependencies) — gateway resource limits and replay across restarts

Scope: `src/command_center/gateway.py`, `tests/test_gateway.py`.

1. **G6b — unauthenticated request limit.** A small per-client-address token bucket (for example 30 requests per
   minute) applied **before** any state-file read or DPAPI work, for requests without a valid device header
   (pairing, unknown device, malformed). Exceeding it returns 429 with `Retry-After`.
2. **G6c — replay protection that survives a restart.** At start the gateway records its start time. A signed
   request whose timestamp is older than the gateway start time **plus** the clock window is refused as
   `{"error": "clock"}`. This closes the replay window after a restart without persisting nonces. Alternatively,
   persist recent nonces per device in a bounded file next to `state.json`. Choose one, document why, and test both a
   captured request replayed after a restart (refused) and a fresh request after the restart (accepted).
3. **G6d — emergency budget.** Emergency-tier commands (`emergency_stop`, `pause`, `stop`, `cancel_task`,
   `cancel_principal`, `drain`) get their own small per-device budget, so a device that hit the general 120/min limit
   can still send them. They must still be fully authenticated: signature, nonce and clock all apply.

## T6B (no dependencies) — mobile client must not un-pair on unsigned responses

Scope: `apps/desktop/src/mobile/client.ts`, `apps/desktop/src/mobile/client.test.ts`,
`apps/desktop/src/mobile/shared.tsx`, `apps/desktop/src/mobile/shared.test.tsx`.

**G7.** Today two unsigned 401 responses clear the stored pairing. Change this so the client **never deletes the
credential automatically**:
- after the D63 confirmation request also returns a non-clock 401, it sets a persisted `needsRepair` flag and shows
  "This device is no longer accepted by the workstation — pair again" with a Re-pair action;
- the credential is replaced only by a successful new pairing.

Tests:
- an impostor's 401s cannot erase the credential;
- the owner can still re-pair;
- the existing 429 and clock behaviour is unchanged.

## T6C (no dependencies) — local API limits and error hygiene

Scope: `src/command_center/api.py`, `tests/test_api.py`.

1. **G10a.** A cap on concurrent SSE streams per server (for example 8), with 429 beyond it. A simple per-connection
   request rate limit on POST `/commands` (for example 60 per minute), with 429.
2. **G10d.** 409 responses must not echo exception text. Return a stable message plus an error id, and log the detail
   server-side without secrets.

Do not change authentication or the token. Token handling is principal-owned (track T2).

## Acceptance

- Full `python -m pytest` and `npx vitest run` pass on the integrated main.
- Each task is merged by the normal review lifecycle.
- The principal engineer reviews every diff against the findings register before integration.
