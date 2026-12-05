# T6C — Local API limits and error hygiene (G10a, G10d)

Mission T6, task 3 of 3. Write scope: `src/command_center/api.py`, `tests/test_api.py`, this report. No other file
was changed. Authentication, the token, routes and response shapes other than the 409 body and the new 429s are
unchanged.

## Files changed

- `src/command_center/api.py`
  - G10a: concurrent SSE cap (8, configurable on `ApiServer`), slot taken under `server.lock` before the 200/headers
    and released in a `finally`; 429 `{"error": "too many open streams"}` + `Retry-After` beyond the cap.
  - G10a: POST `/commands` rate limit (60 per fixed minute window per client host), counted only after the existing
    token check; 429 `{"error": "too many commands"}` + `Retry-After`. Bounded `command_windows` map (capped at
    `MAX_RATE_KEYS`, oldest evicted).
  - G10a: prompt client-disconnect detection (`select`/`MSG_PEEK`) so a slot is freed without waiting up to a
    heartbeat.
  - G10d: `Backend.submit` and both 409 paths in `do_POST` return a stable message + `error_id` (12 hex) and never
    `str(exc)`; the exception type and a 300-char-truncated message are logged with the same id via
    `logging.getLogger(__name__)`, never the request headers or token.
  - `_send` gained an optional `headers` mapping (internal) to emit `Retry-After`; module docstring documents the
    limits and the 409 contract.
- `tests/test_api.py` — five new tests covering both the legitimate and refused paths (D26) and the log hygiene.
- `reports/T6C.md` — this report.

## Findings addressed (register id → control → tests)

| Register | Control | Tests |
|---|---|---|
| **G10a** SSE | `ApiServer.max_streams=8` (constant `MAX_STREAMS`, overridable for tests); slot acquired under `server.lock` before `200`/headers; released in `finally` for disconnect/stop/error; beyond cap → `429 {"error": "too many open streams"}` with `Retry-After`. | `test_sse_stream_cap_and_slot_release` (8 legitimate streams, 9th 429, freed slot reused), `test_sse_slot_released_after_client_disconnect` (slot freed on disconnect) |
| **G10a** POST limit | Fixed 60-per-minute window per client host (`MAX_COMMANDS_PER_MIN`/`COMMAND_WINDOW_S`, injectable clock) applied after `_guard()`; over limit → `429 {"error": "too many commands"}` with `Retry-After`. Reads unaffected. | `test_post_commands_rate_limit_and_recovery` (60 accepted, 61st 429 + `Retry-After`, GET 200, unauthenticated POST still 401, accepted again after the window) |
| **G10d** 409 | Stable message + `error_id`; detail logged server-side only, truncated, no headers/token. `Backend.submit` generic → `command could not be accepted`; `do_POST` generic → same; `do_POST` `LookupError` → `project has no event store`. | `test_conflict_does_not_echo_exception_text`, `test_conflict_lookup_error_path_does_not_echo_exception_text` (marker absent from body, `error_id` present, marker + `error_id` in the log, `tok-123` absent from the log) |

## Decisions made alone

1. **Rate-limit key is the client host (`client_address[0]`), fixed 60 s window.** On loopback every client is
   `127.0.0.1`; keying by `host:port` would make each ephemeral connection a fresh bucket and defeat a per-client
   limit, and would grow unbounded. The key choice is documented in the code. The bucket map is capped at
   `MAX_RATE_KEYS = 1024` (oldest window evicted) so memory stays bounded. A fixed window (not sliding) was chosen
   because it is small, bounded and matches "after the window a POST is accepted again"; a boundary burst of up to
   ~2x the per-minute rate is possible and is acceptable for a Low local-DoS guard.
2. **The limit is applied after `_guard()` and after confirming the POST `/commands` route, before content-type/body
   validation.** So every authenticated POST to the route counts (including 400/413/415/409/404-route); a missing or
   wrong token is still 401 and is never counted, preserving the token check unchanged.
3. **`Retry-After` values:** commands = whole seconds remaining in the current window (≥ 1); streams = a constant
   `STREAM_RETRY_AFTER_S = 5`.
4. **Two stable 409 messages rather than one.** Checked callers first: the desktop's Rust `api_post_command` turns a
   non-2xx into `Err("HTTP <code>: <body>")` and the UI displays that string; no desktop code parses the text. No
   existing test asserted the old 409 text (the only 409 assertion checks the status code). Therefore no caller
   relies on it, but a distinct, stable `project has no event store` for the `LookupError` path is friendlier than a
   single catch-all, and the generic case uses the example message `command could not be accepted`.
5. **`error_id = secrets.token_hex(6)`** (12 lowercase hex), generated per occurrence. The log line is
   `api 409 error_id=<id> detail=<TypeName>: <message[:300]>`; request headers and the token are never passed to it.
6. **Prompt disconnect detection.** Without it an idle stream only notices a closed peer on the next write (up to
   `HEARTBEAT_S = 15 s`), holding a slot. A non-blocking `select` + `recv(..., MSG_PEEK)` check each poll frees the
   slot within ~`POLL_S`. Any read error is treated as gone (fail-closed toward releasing the slot).
7. **Limits are per `ApiServer` process.** The API is one instance per data root (`serve`), so this is effectively
   per local API; a second process on another port would have its own counters. No cross-process state was added.

## Tests changed/adapted

None of the existing API tests were changed. The only existing 409 assertion
(`test_commands_are_accepted_not_executed_and_idempotent`, duplicate `command_id` with a different payload) checks
the status code, not the message, so it still passes with the new body. No test anywhere asserted the old 409 text.

## Commands and results (all run in this session, in this worktree)

- `python -m pytest tests/test_api.py -q` → **15 passed**, 0 failed, exit 0 (14.01 s), on the final content.
- `env -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q` → **437 passed**, 0 failed, 0 skipped, 0 errors,
  `PYTEST_EXIT=0` (213.79 s). This is the whole-suite gate, run on the final code commit `77ba919` (this report-only
  follow-up does not change code): the worker harness sets `ADCC_ROLE`/`ADCC_TASK_ID`, which the non-hermetic tests
  below leak into subprocesses.
- Plain `python -m pytest` (with the worker env still set) → **429 passed, 8 failed** (427.22 s). The 8 failures are
  pre-existing test-hermeticity gaps, not this change: the managed-worker variables leak into subprocess CLI calls
  so owner commands are refused (`refusing: … is an owner decision and cannot be submitted from a managed worker`).
  They are in `test_authority_commands.py` (3), `test_goals.py` (2), `test_profiles.py` (1) and
  `test_security_d72.py` (2); none import or exercise `api.py`. Re-running exactly those 8 with the two variables
  unset gave **8 passed** (13.97 s). The `served` fixture in `tests/test_api.py` already clears them for its own
  hermeticity.

No number above is estimated; each comes from the run shown.

## Limitations / residual risk

- A fixed window permits a burst across the window boundary; a sliding window/token bucket would be stricter. Low
  severity (local DoS only).
- On loopback all clients share the `127.0.0.1` POST bucket by design; this caps aggregate local command submission
  rather than isolating concurrent local clients. Chosen to avoid unbounded per-port buckets.
- Rate-limit and stream counters are in memory and reset on API restart; no persistence was required.
- `_client_gone` treats a half-closed (send-shut) socket as disconnected; standard `EventSource` clients do not
  half-close.
- The 409 log records the exception type and a truncated message. If a future exception message embedded a secret it
  would be logged (truncated); today's paths do not, and headers/token are never logged.
- `docs/DECISIONS.md` was not edited because it is outside this task's write scope. The principal should append an
  entry recording the 8-stream cap, the 60/min per-host command limit, the fixed-window key choice, and the
  409 `error_id` contract.

## Open questions

- Whether a sliding window is wanted later. Not required by the task and not implemented.
