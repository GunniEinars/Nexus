# R4B — ACP worker transport (U1)

Scope: `src/command_center/acp.py`, new `src/command_center/acp_runner.py`, `config/adapters/kilo.json`
(transport metadata only), `tests/test_acp.py`, new `tests/test_acp_runner.py`, and the existing
`tests/stubs/stub_acp_agent.py`. No protected module was changed and no dependency was added.

## What changed and why

### `AcpClient.load_session` (`acp.py`)

- New `load_session(session_id, cwd=None, *, timeout=None)` sends `session/load` with
  `{"sessionId", "cwd", "mcpServers": []}` and returns the resumed id.
- It refuses locally before writing anything when `initialize` did not advertise
  `agentCapabilities.loadSession: true` (`AcpError`), and when `initialize` was never called.
- The id is validated first as a bounded token: non-empty string, at most 256 characters,
  `^[A-Za-z0-9][A-Za-z0-9_.:+/=-]{0,255}$`. A malformed id raises `ValueError` before the call.
  This keeps an attacker-supplied/opaque value from reaching the agent or the JSON-RPC writer unchecked.
- Module docstring updated for the new method and its capability gate. No other R1D behaviour changed:
  permissions still default to `deny_all`, `fs/*`/`terminal/*` are still refused, and the launcher is still
  injected.

### `acp_runner.run_acp_worker` (new)

Signature matches the task:
`run_acp_worker(launcher, argv, cwd, prompt, on_event, cancel, timeout_s, resume_session=None)`.

Flow:

1. `AcpClient` is created through the injected launcher (this module never imports `subprocess`).
2. `initialize`; then `session/load` when `resume_session` is supplied **and** the agent advertised
   `loadSession`, otherwise `session/new`. A not-advertised resume falls back to a fresh session and returns
   `resumed: false`; nothing is sent to `session/load` in that case.
3. `session/prompt`, with the client's existing normalized contracts events forwarded to `on_event`.
4. A daemon watcher observes the `threading.Event`. When set, it sends `session/cancel` and waits at most
   `_CANCEL_GRACE_S` (5 s) for the prompt result; if the agent does not report a stop reason in that window,
   the watcher closes the transport through the client handle, and the runner returns `cancelled: true` with an
   error instead of hanging.
5. The whole turn is bounded by `timeout_s`; each request receives the remaining budget. A timeout closes the
   transport through `client.close()` and returns an error. No pid is ever targeted.

Returned dict always has `{session_id, stop_reason, cancelled, error, resumed}`. Agent misbehaviour
(`AcpError`, closed agent, oversize line, malformed response), launcher failure and timeouts are returned as
`error` strings; only `BaseException` (e.g. interrupt) can escape. Permission requests are not answered by the
runner, so the client's default `deny_all` policy applies unchanged.

### `config/adapters/kilo.json`

Additive only; every pre-existing key/value is unchanged. Added:

```json
"transports": {
  "headless": {
    "argv": ["run", "--format", "json"],
    "per_run": ["--dir", "<worktree>", "-m", "<model>"],
    "source": "orch.py worker launch",
    "qualified": "2026-12-04 (EVIDENCE: Kilo 7.8.40 run/resume probes)"
  },
  "acp": {"argv": ["acp"], "qualified": false}
}
```

`headless` describes Kilo's real non-interactive worker invocation as `runworker()` builds it in
`src/command_center/orch.py` (`[*worker_command, "run", "--format", "json", "--dir", <worktree>, "-m", <model>, ...]`);
`per_run` lists the values NEXUS supplies for each run. The qualification reference is the
`docs/operations/EVIDENCE.md` "Probes 2026-12-04 (provider qualification)" entry (Kilo 7.8.40 run/resume).
`transports.acp` is unchanged. The file now ends with a newline.

### Test stub (`tests/stubs/stub_acp_agent.py`)

Extended the existing R1D stub (it lives in this worktree, so it is the one named by the task):

- handles `session/load` and counts/records loads;
- `--no-load-session` advertises `agentCapabilities.loadSession: false`;
- `--malformed-prompt` answers `session/prompt` with `{}` (no `stopReason`);
- new scenarios `loads` (reports load count and whether the session was loaded) and `stubborn`
  (ignores `session/cancel`, to prove the runner's cancel grace is bounded).

## Decisions made alone

- **Invalid session ids raise `ValueError`; missing capability raises `AcpError`.** Argument-shape errors follow the
  existing `new_session` cwd convention (`ValueError`), while protocol/capability refusals are `AcpError`.
- **Bounded token shape for session ids.** ACP calls them opaque, but the value is written to the agent. A
  conservative ASCII token regex (UUID-shaped ids match) gives a hard bound without accepting control characters,
  whitespace or newlines.
- **Cancel grace is a module constant (5 s).** The required signature has no grace parameter. The wait is also
  capped by the overall deadline; the constant guarantees cancellation is bounded even when `timeout_s` is large or
  `None`.
- **Malformed wire input vs. malformed response.** Invalid JSON *lines* remain the R1D behaviour: skipped and
  counted, so the turn can continue. A malformed *response* (missing `stopReason`, missing `sessionId`) is reported
  in `error`. This satisfies "no crash, error reported" without turning a recoverable line into a failed turn.
- **`transports.headless` describes Kilo's real headless worker invocation, not `kilo acp`.** The first attempt
  copied `acp.command` because the file had no headless block; principal review corrected the spec. The block now
  mirrors `orch.runworker()` (`run --format json`, plus per-run `--dir <worktree> -m <model>`) and cites the
  2026-12-04 run/resume probes in `docs/operations/EVIDENCE.md`. `transports.acp` is unchanged.
- **No lifecycle events added.** The task says the normalized kinds `acp.py` already maps go to `on_event`; emitting
  extra `session.started`/`session.resumed` events was not required and would change event sequences for callers.

## Tests

`tests/test_acp.py` (added 4 tests, 15 total in the file):

- `load_session` advertised sends exactly one `session/load` and the prompt runs on the loaded session;
- not advertised: `AcpError`, and the stub's load counter stays at zero (nothing sent);
- malformed ids (`""`, whitespace/newline, 257 chars, `int`, `None`) raise `ValueError` and send nothing;
- `load_session` before `initialize` raises `AcpError`.

`tests/test_acp_runner.py` (new, 12 tests):

- legitimate end-to-end turn: ordered normalized events, `end_turn`, valid contracts, and the normal tool path
  (started/progress/completed) alongside the refusal-path tests (D26);
- default permission denial selects the agent's reject option;
- cancel: `session/cancel` reaches the stub, `stopReason: cancelled`, `cancelled: true`, no error;
- stubborn agent that ignores cancel: bounded return below the overall timeout, `cancelled: true`, error set;
- resume with load advertised (`resumed: true`, loaded session id) and without it (fallback new session,
  `resumed: false`, zero loads sent);
- malformed JSON line: turn still completes; malformed prompt response: error returned, no exception;
- oversize line: error returned plus `error.provider`/`oversize_message` event;
- overall timeout: error returned, transport closed, bounded wall time;
- injected launcher failure: `OSError` reported, no exception;
- `kilo.json` keeps the five original top-level keys byte-for-byte (schema, harness, roles, controls, acp), keeps
  `transports.acp` exactly as specified, and describes the real headless invocation in `transports.headless`
  (`argv == ["run", "--format", "json"]`).

## Commands and results

Run from the worktree root with `DCC_DATA_ROOT`, `ADCC_ROLE` and `ADCC_TASK_ID` unset.

- `python -m pytest tests/test_acp_runner.py -q` (after the manifest correction) — **12 passed**, 0 failed,
  0 skipped, 0 errors; exit 0; 1.98 s.
- `python -m pytest -q` (whole suite, after the manifest correction) — **734 passed**, 0 failed, 0 skipped,
  0 errors; **exit 0**; 538.10 s (8:58).

For context, the earlier R4B handback's whole-suite run reported two intermittent failures in untouched modules
(crash injection and the adopted-runtime preview); both passed on isolated reruns, and the corrected run above is
fully green.

The heavy-lane acquire command from the preamble was attempted again, exactly as given, and was refused by the
environment's privacy guard ("recursive enumeration of the user profile root (inside a script the command runs)"); it
was not worked around, so the whole suite ran without the heavy lane and took ~9 minutes.

## Limitations / open questions

- No real Kilo ACP process was launched: all runs use the stdlib stub through the injected launcher, as required.
  Whether Kilo 7.8.40's `session/load` accepts the exact params/`mcpServers: []` beyond the probe evidence remains
  unverified here.
- Cancel is best effort (the adapter already records `remote_stop_confirmed: false`). The runner bounds the wait and
  closes the transport, but it cannot force an agent to honour `session/cancel`.
- `_SESSION_ID` is intentionally ASCII-token-only. If a future harness emits a session id with other characters, the
  regex must be revisited deliberately rather than loosened silently.
- The stub's `session/load` accepts any well-formed id; real "unknown session" handling is an agent concern and was
  not modelled.

## Wiring request for the principal

- Bind the injected `launcher` to the Low execution path (D81/D90) and call `acp_runner.run_acp_worker` from harness
  selection. `acp_runner` deliberately knows nothing about Low, jobs or credentials; it only receives argv and a
  launcher.
- `load_session` is ready to be called when a stored agent session id is resumed; the caller must persist the
  `resumed` flag and the returned `session_id` from the runner result.
