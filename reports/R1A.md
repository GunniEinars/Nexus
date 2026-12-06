# R1A — WS4 per-task previews: backend module

Date: 2026-12-06
Branch: `r1a-previews-backend` (from `main` @ `5a63d83`)
Status: complete, awaiting review.

## What changed

- `src/command_center/previews.py` (new) — `parse_previews()`, `PreviewSpec`, the launcher/handle
  protocols, the loopback `default_http_get()`, and `PreviewManager`.
- `tests/test_previews.py` (new) — 52 tests, including a legitimate end-to-end path with a real
  stdlib `http.server` on loopback (D26).
- `reports/R1A.md` (this report).

Nothing else was touched. The module is not imported by any existing module, so the rest of the
harness is unaffected.

## API and behaviour

### Configuration

`parse_previews(cfg) -> dict[str, PreviewSpec]` validates the owner's `previews` object strictly and
raises `ValueError` naming the preview and the field:

- name `^[a-z0-9][a-z0-9_-]{0,31}$` (`fullmatch`, so a trailing newline is refused);
- `argv` a **list** of non-empty strings, 1..64 items, each at most 1024 chars, no NUL; a shell
  string is refused and the list is never joined;
- `port_env` `^[A-Z_][A-Z0-9_]{0,63}$`;
- `ready_path` starts with `/`, at most 512 chars, no `//`, no scheme/host, no whitespace or control
  characters (including CR/LF, so it cannot inject a request header);
- `timeout_s` a finite number in 1..300, default 30;
- at most 16 previews.

`PreviewSpec` is a frozen dataclass: `argv: tuple[str, ...]`, `port_env`, `ready_path`,
`timeout_s: float`.

### Launcher and loopback

`PreviewManager(launcher, *, host="127.0.0.1", port_range=(41000, 41999),
clock=time.monotonic, http_get=None, base_env=None, max_records=200)` calls the injected
`launcher(argv_list, cwd, env)` and receives a handle with `pid`, `poll()` and `terminate()`
(typed protocols are provided; duck typing also works). It passes exactly `base_env` plus
`{port_env: str(port)}`; the module never imports or reads `os.environ`. Only `127.0.0.1` is
accepted and the default `http_get` re-parses every URL and refuses anything that is not plain
`http` on `127.0.0.1` (userinfo, other hosts, `https`, trailing-dot tricks). Redirects are never
followed: a 3xx only counts as ready.

No process management lives here (D81): the module never starts, polls outside the injected handle,
or kills a PID. The principal binds the launcher to the owned-job / Low-integrity path.

### Lifecycle

- `start(task_id, name, spec, cwd)` refuses a second live `(task_id, name)` with `ValueError`,
  allocates a free loopback port by bind-probe (no `SO_REUSEADDR`), skipping every port held by a
  live preview, launches, and waits for a 2xx/3xx from
  `http://127.0.0.1:<port><ready_path>` in 0.1 s polls with a 0.5 s per-attempt timeout. Results:
  `ready`, `timeout` (handle terminated), `exited` (process ended before ready), `failed` (launcher
  raised or the handle misbehaved; detail bounded to 300 chars). The deadline is checked before
  each attempt and again after it, so a response observed after `timeout_s` does not count.
- `status(task_id=None)` returns copies of `{task_id, name, state, port, url, pid, started_at,
  ready_at, ended_at, detail}`. `url` is `http://127.0.0.1:<port>/` only while the preview is live.
- `stop(task_id, name)` marks `stopped`, clears the URL and releases the port, then terminates
  through the handle; no live preview (unknown or already ended) raises `KeyError`.
- `teardown_task(task_id)` stops every live preview of the task and returns the count.
- `reap()` marks any live preview whose process ended (`poll()` returned a code) as `exited` and
  releases its port.
- One `threading.Lock` guards the records and port reservations. It is held across the launcher
  call (short; makes the handle visible to a concurrent `stop` atomically) and **never** across the
  readiness wait or `terminate()`.
- Records are bounded by `max_records`: on each start, the oldest ended records are evicted first.
  Live previews are never evicted, so the bound can be exceeded only while more than
  `max_records` previews are live.

Transient state `starting` is visible to concurrent `status()` readers; it is live for duplicate
and port purposes.

## Decisions made alone, with reasons

1. **`PreviewSpec.argv` is a tuple.** It is immutable configuration and cannot be accidentally
   joined or mutated; `start()` passes a fresh `list(...)` to the launcher, so the documented
   `argv: list[str]` contract holds at the boundary.
2. **Unknown config fields are refused.** "Validates strictly" plus the risk of a typo silently
   dropping a bound; the error names the field.
3. **`started_at`/`ready_at`/`ended_at` are wall-clock ISO-8601 strings.** The injected `clock` is
   the monotonic source for readiness deadlines only; exposing monotonic seconds in a UI record
   would be meaningless.
4. **`status()` is a pure snapshot; callers call `reap()` first for a fresh view.** The contract
   defines `reap()` separately, so `status()` does not poll processes or mutate state. R1E should
   call `reap()` before serving `GET`.
5. **`stop()` raises `KeyError` when there is no live preview**, including a pair whose previous
   record is `stopped`/`exited`/`failed`. This matches "unknown → KeyError" and gives the API a
   natural 404 for a double stop.
6. **History is kept per start.** Repeated starts of the same `(task_id, name)` after the previous
   one ended append a new record (only live duplicates are refused). This is what makes "oldest
   ended records evicted first" meaningful and keeps a bounded audit of recent starts.
7. **Port scan starts at the low end each time**, skipping live-held ports and bind-probe failures.
   Deterministic for tests; a probe race with another process is possible and surfaces as the
   launcher's bind failure (`failed`), not as a silent binding error.
8. **`timeout` marks the record ended before calling `terminate()`**, so a concurrent `stop()` sees
   an ended record and cannot double-terminate. The trade-off is that a `timeout` record may appear
   for the few milliseconds before termination completes; the contract's state is still correct.
9. **`failed` also covers a malformed launcher handle** (missing/invalid `pid`, a failing `poll()`),
   because those are launcher-contract violations; the handle is terminated best-effort and the
   detail is bounded.
10. **No `docs/DECISIONS.md` entry was added** because the enforced write scope lists only the two
    source files and this report. The principal should record the WS4/R1A decision (and the R1E
    wiring point) when integrating.

## Security notes (THREAT_MODEL §6a, D78–D85, D81)

- The module contains no process creation, termination by PID, shell use, network client to a
  non-loopback host, or redirect following.
- `argv` is always a list; a shell string is refused in config.
- `ready_path` is validated for scheme/host (`//`), whitespace and control characters; the default
  HTTP client separately refuses any non-loopback URL, so a malformed readiness URL cannot escape
  the machine. Both are tested.
- The manager does not read the ambient environment; only the explicit `base_env` plus the port
  variable reach the launcher. Tested with a poisoned `os.environ`.
- Previews of project code are started only through the injected launcher; R1E/principal must wire
  that launcher to the owned-job / Low-integrity mechanism (D81). This module deliberately cannot
  do that itself.

## Tests run and results (exact commands, this worktree)

Environment: `unset DCC_DATA_ROOT ADCC_ROLE ADCC_TASK_ID` before each pytest command.

1. `python -m pytest tests/test_previews.py -q`
   → `52 passed in 0.70s`, exit `0`.

2. `python -m pytest`
   (whole suite on the final code; counts printed by pytest)
   → collected 611: `2 failed, 609 passed`, 1 warning, `400.18s`, exit `1`.
   Failures:
   - `tests/test_mode1_preview.py::test_low_worker_uses_its_runs_broker` — the stub Low worker
     exited 1 after 1 s (`fast failure`), leaving the task `RETRY_WAIT`.
   - `tests/test_mode1_preview.py::test_adopted_runtime_is_what_low_agents_run_and_rollback_restores`
     — `cmd /c python <probe>` at Low exited with "The system cannot execute the specified
     program." (the dedicated D83 runtime path).

3. `python -m pytest tests/test_mode1_preview.py::test_low_worker_uses_its_runs_broker -q`
   → `1 passed in 10.55s`, exit `0`.

4. `python -m pytest tests/test_mode1_preview.py::test_adopted_runtime_is_what_low_agents_run_and_rollback_restores -q`
   → `1 passed in 2.59s`, exit `0`.

5. `python -m pytest tests/test_mode1_preview.py -q` (diagnostic, file alone)
   → `1 failed, 18 passed in 37.27s`, exit `1`; the failure was a **different** Low-process test,
   `test_low_agent_finds_python_through_its_own_shims` (`cmd /c python -c print(6*7)` exited 1).

Why these are not R1A regressions: R1A adds only new files and nothing imports `previews.py`; the
failing tests do not reference it. The specific failing Low-process test changes between runs and
passes when run alone, which is the signature of the host's Low-integrity process/runtime
flakiness, not of this change. The first full-suite run (before two small internal refactors of the
new module) likewise had only the broker test failing (`1 failed, 610 passed`, `387.00s`, exit 1).
The principal should re-run the whole suite (D8); the R1A tests themselves are deterministic and
hermetic.

## Heavy lane

The prescribed acquire command
`.../orch.py heavy acquire --package R1A --summary "..."` was refused by the privacy guard
("recursive enumeration of the user profile root (inside a script the command runs)"). I did not
work around the guard, so the whole-suite runs above were made without the heavy lane. I did not
run anything else concurrently and used only this worktree.

## Limitations and follow-ups for R1E / the principal

- **Bind R1E's launcher to the owned-job / Low-integrity path (D81).** This module intentionally
  starts nothing itself.
- **Call `reap()` before `status()`** in the preview status route, or the view can show `ready` for
  a process that exited on its own. (Alternatively R1E can call it on a timer.)
- **Record the WS4/R1A decision in `docs/DECISIONS.md`** at integration; the write scope here did
  not allow it.
- The readiness client closes the connection without draining the response body; sufficient for a
  readiness answer, not a general-purpose HTTP client.
- `default_http_get` uses no proxy and no TLS because the host is fixed to loopback plain HTTP.
- Port allocation is a probe followed by the app's own bind (unavoidable with an injected
  launcher); a lost race is reported as `failed` by the launcher, never silently accepted.
- No real preview application was started; the only end-to-end test uses a stub HTTP server, as
  required. Real-application qualification belongs to R1E / the principal's D81 wiring.
