# T6A — Gateway resource limits and replay across restarts (G6b, G6c, G6d)

Mission T6, task 1 of 3. Write scope: `src/command_center/gateway.py`, `tests/test_gateway.py`,
`reports/T6A.md`. No other file was changed. `docs/DECISIONS.md` was not edited because it is outside this task's
write scope (the behaviours are described here for the principal to record during integration).

## Files changed

- `src/command_center/gateway.py`
  - New constants `EMERGENCY_RATE_PER_MIN = 20`, `UNAUTH_RATE_PER_MIN = 30`, `UNAUTH_TABLE_MAX = 4096`.
  - New `UnauthenticatedLimiter` (G6b): a per-client-address token bucket, consulted before any state read.
  - `RemoteState`: persisted single-use nonces (G6c) in `remote/nonces.json` next to `state.json`; bounded and
    pruned; atomic write under `self.lock`; fail-closed handling of a corrupt/unreadable file; revoke drops a
    device's nonces.
  - `RemoteState.verify(..., budget="general")` (G6d): a second per-device budget for emergency-tier commands. The
    ordering of checks is unchanged: format → clock → (fail-closed replay window) → device → DPAPI/HMAC → nonce →
    budget. No check was removed or relaxed.
  - `Handler._handle`: G6b bucket check at the very top (before `self.remote.load()`), charging of every
    unauthenticated outcome, and G6d budget selection from the already-read body for `POST .../commands`.
  - `GatewayServer`: owns one `request_limiter` per server instance (created before serving starts).
- `tests/test_gateway.py`: 15 new tests (28 total in the file; the 13 existing tests are unchanged and still pass).
- `reports/T6A.md`: this report.

## Fix 1 (principal review): G6b key behind the Tailscale proxy

The gateway binds `127.0.0.1` and remote phones reach it through **Tailscale Serve**, a reverse proxy on the same
machine, so `client_address[0]` is `127.0.0.1` for every remote device. Keying the G6b bucket on the direct peer
would therefore put an attacker and the owner's phone in one bucket: 30 junk requests per minute from any tailnet
peer would 429 the owner's paired phone, including `emergency_stop`, defeating G6d.

Fix: `Handler._client_key()` keys the bucket (identically for `check` and `charge`) by the **last** comma-separated
`X-Forwarded-For` entry when the direct peer is a loopback address and that entry parses as an IP. Serve's Go reverse
proxy appends the real peer, so the last entry is the proxy-added address while earlier entries are client-supplied
and ignored. Without the header, with an unparsable last entry, or with a non-loopback direct peer, it falls back to
the direct peer as before. Commented in the code; tests cover independent buckets per forwarded peer, no owner
lockout (signed GET + signed `emergency_stop`), spoofed first entry, unparsable fallback, and the unchanged no-header
path.


## Findings → control → tests

| Register | Control implemented | Tests |
|---|---|---|
| **G6b** | Per-client-address token bucket (`UNAUTH_RATE_PER_MIN` 30/min, capacity 30, refills 0.5 token/s, table capped at 4096 addresses with idle/LRU eviction). Checked first in `_handle`, before `RemoteState.load()`/DPAPI. Charged by: every `POST /r/v1/pair` attempt; every `verify` failure except `rate`; every pre-auth 400/404/413/503 (and the static-app 503). A request that passes `verify` never charges. Empty bucket → `429 {"error":"too many requests"}` + `Retry-After` whole seconds. The key is `Handler._client_key()`: behind Tailscale Serve the direct peer is always loopback, so the **last** `X-Forwarded-For` entry (the one the proxy appends) is used when the direct peer is loopback and the entry parses as an IP; otherwise the direct peer is used. | `test_g6b_unauthenticated_bucket_refuses_the_31st_without_a_state_read` (31st is 429, `Retry-After` present, `RemoteState.load` not called for the refused request); `test_g6b_bucket_is_address_scoped_bounded_and_refills` (address isolation, bounded table, refill/`Retry-After`); `test_g6b_authenticated_traffic_neither_consumes_nor_is_limited` (35 authenticated GETs all 200, bucket not consumed, owner pairing still works — D26); `test_g6b_forwarded_for_keys_independent_buckets` (two forwarded peers have independent buckets); `test_g6b_forwarded_for_does_not_lock_out_the_owner` (attacker key exhausted; paired device on another forwarded address gets 200 on a signed GET and its signed `emergency_stop` is accepted — D26); `test_g6b_spoofed_forwarded_first_entry_does_not_escape` (a client-supplied first entry cannot move to a fresh bucket); `test_g6b_unparsable_forwarded_for_falls_back_to_the_direct_peer` |
| **G6c** | Persisted nonces in `remote/nonces.json` (`{device_id: {nonce: seen_epoch}}`), loaded once at `RemoteState` construction. Pruned on every accepted nonce: per device ≤ `RATE_PER_MIN*3` entries and only entries younger than `NONCE_TTL_S` (oldest dropped). Written with a temp file + `os.replace` under `self.lock`. A corrupt/unreadable file is treated as unknown history: requests with `ts < start_ms + CLOCK_WINDOW_MS` are refused with the existing `clock` reason for one clock window, and one `nonce_history_unreadable` audit line is written (no secrets). Revoke drops the device's persisted nonces. | `test_g6c_nonce_replay_is_refused_across_a_restart_and_a_fresh_request_is_accepted` (captured signed command replayed against a new `GatewayServer` on the same data root → 401; fresh command → 202; replay submitted no new command); `test_g6c_nonce_file_is_bounded` (age + per-device cap ≤ `RATE_PER_MIN*3`, bounded file); `test_g6c_corrupt_nonce_file_fails_closed_then_recovers_after_the_window` (fail closed during the window, accepted after `start + window`, audit line); `test_g6c_revoke_drops_the_devices_nonces` |
| **G6d** | `EMERGENCY_RATE_PER_MIN` (20/min) as a separate per-device counter. For `POST /r/v1/projects/<pid>/commands`, `kind ∈ TIERS["emergency"]` selects the emergency counter; everything else uses the general `RATE_PER_MIN` (120). The kind is read from the already-read body only to choose the budget; the request is still fully authenticated (format, clock, device, DPAPI/HMAC signature, nonce) before the budget is checked, then routed exactly as before (tiers, `command_id` prefix, `submit`). Exhausting the emergency budget → 429. Non-emergency and GET stay on the general limit. | `test_g6d_emergency_command_bypasses_an_exhausted_general_limit` (general 429, `emergency_stop` 202, general still 429); `test_g6d_emergency_commands_still_require_full_authentication` (bad signature / skewed clock / replayed nonce all refused); `test_g6d_emergency_budget_exhaustion_returns_429_and_general_is_unaffected`; `test_g6d_standard_commands_stay_on_the_general_limit` (`resume` confirmed is general-limited; emergency still accepted) |

Audit lines added: `unauthenticated_rate_limited` (no fields) and `nonce_history_unreadable` (no fields). Neither
contains a device secret, DPAPI blob, token or message text.

## G6c decision: persisted nonces (not the start-time rule)

**Confirmed the principal's analysis.** The start-time rule does close the restart replay window, but the mission's
stronger form (`refuse ts < start + CLOCK_WINDOW_MS`) refuses *every* honest request for the first 60 s after a
restart, because an honest timestamp is always `< start + window` until a minute has elapsed (the client sees
`clock` repeatedly). The weaker form (`ts < start`) leaves a request accepted before the restart replayable for up to
`send_time + CLOCK_WINDOW_MS`. For a loopback gateway that can restart often, that is a self-inflicted availability
hit for a correctness gain that persisted nonces achieve without a new refusal window.

**Chosen: persisted nonces.** They preserve the existing single-use semantics exactly (same `replay` refusal, same
`CLOCK_WINDOW_MS`/`NONCE_TTL_S`) and add only a bounded file. The file is per-device bounded and pruned by age so it
cannot grow without limit.

**Fail-closed path.** A corrupt/unreadable `nonces.json` means the replay history is unknown, so for one clock
window the gateway refuses requests whose timestamp could predate the process (`ts < start_ms + CLOCK_WINDOW_MS`),
using the existing `clock` reason, and logs `nonce_history_unreadable` once. Honest requests are accepted normally
after the window (tested by moving the recorded start back, equivalent to 60 s passing).

## Decisions made alone

1. **Bucket semantics.** `check()` does not consume a token and `charge()` is called explicitly only on
   unauthenticated outcomes. This makes "a request that passes `verify` never consumes it" exact and keeps a
   normally working paired device off the bucket (D26). The bucket is consulted for every request before auth, as
   the mission requires; a successful authentication cannot charge it.
2. **What counts as an unauthenticated outcome to charge.** Pair attempts; `verify` failures except `rate`; pre-auth
   400 (bad `Content-Length`), 404 (bad route), 413, and 503 (disabled, including the static-app path). Static
   `/app` asset successes are not charged (they are not authentication attempts), but they are still subject to the
   check. A 421 (unexpected Host) returns before the bucket and is not charged; it performs no state read or DPAPI
   work, so it does not create the pre-auth cost G6b targets.
3. **`Retry-After` is whole seconds until the next token** (`ceil((1 - tokens) / rate)`, minimum 1), not a fixed 30;
   the existing device-rate 429 keeps its `Retry-After: 30`.
4. **Revoke re-reads the nonce file** before dropping the device's entries. The gateway and the CLI are separate
   `RemoteState` instances, so reading the on-disk set under the lock avoids the CLI clobbering nonces the gateway
   wrote for other devices. This is the one place the persisted set is re-read after construction.
5. **Missing `nonces.json` = no history (ok).** Only a present-but-corrupt/unreadable file fails closed. A missing
   file on first ever start (or before the first authenticated request) is normal. See residual risk.

## Commands and results (all run in this session, in this worktree)

- `python -m pytest tests/test_gateway.py -q` → **28 passed**, 0 failed, exit 0 (32.40 s).
- `env -u ADCC_TASK_ID python -m pytest -q` (whole suite, heavy lane) → **447 passed**, 0 failed, 0 skipped,
  0 errors, exit 0 (251.61 s). This is the authoritative whole-suite result for the final head.
- `python -m pytest -q` with the worker environment's `ADCC_TASK_ID=T6A` set (whole suite) → 434 passed,
  9 failed, exit 1 (493.55 s). Eight of those failures are the D72 agent-issuer behaviour: the worker env makes
  owner-only CLI commands look like agent issuers, so `test_authority_commands`, `test_goals`, `test_profiles` and
  `test_security_d72` are refused. They are unrelated to this task (none imports `gateway`), and they pass with
  `ADCC_TASK_ID` unset (confirmed: `env -u ADCC_TASK_ID python -m pytest ...` → 2 passed; and the whole suite above
  is green). The ninth, `tests/test_supervisor.py::test_write_scopes_serialize_overlap_without_deadlock`, is a known
  load-sensitive timing test: it passed in an isolated re-run (`8 failed, 45 passed` for the re-run set, where it was
  the only one that passed).
- The full suite exceeds 5 minutes in the worker environment, so the authoritative run above was taken while holding
  the heavy lane (`orch.py heavy acquire --package T6A`, released afterwards).

## Residual risk / limitations

- **Shared loopback peer behind a proxy.** The gateway binds `127.0.0.1` and remote phones arrive through Tailscale
  Serve, so every remote request has the same direct peer and the bucket is keyed by the **proxy-appended** last
  `X-Forwarded-For` entry instead (see `_client_key`). Residual: a same-machine process can forge the header and
  evict/refill another key, but such a process can already read and write the state and DPAPI blobs; and an attacker
  who controls many tailnet addresses gets one bucket per address, not a shared one.
- **Missing nonce file after restart.** If `nonces.json` is *deleted* (not corrupted) and the gateway restarts, the
  restart has no history and a replay captured before the restart could be accepted within the 60 s clock window.
  Deleting the file requires write access to the data root, which already implies control of `state.json` and the
  DPAPI blobs; the clock window bounds the exposure to 60 s. A corrupt (present) file is fail-closed.
- **Writes per accepted nonce.** Persisting on every accepted nonce is a small disk write per authenticated request
  (≤ ~120/min/device general, 20/min emergency). This is bounded and required for the restart guarantee; it is not
  batched.
- The tests exercise the gateway over loopback with DPAPI in-process; no real device, TLS origin or Tailscale path
  was used (out of scope for this task and for the test environment).
