# R1D — ACP (Agent Client Protocol) adapter — report

## Outcome

Implemented a standard-library ACP v1 client for NEXUS, a deterministic stdio ACP stub agent, a research note,
and 11 tests. The client speaks JSON-RPC 2.0 over newline-delimited stdio through an injected launcher; it
streams `session/update` notifications as NEXUS contract events, supports `initialize`, `session/new`,
`session/prompt`, `session/cancel` and `session/request_permission`, and refuses all client-side fs/terminal
methods. No real harness (Kilo or Claude) was launched; no login, prompt, provider call or installation was made.

## Files changed

- `docs/research/acp.md` (new) — official spec/repository, v1 transport and method surface, what Kilo 7.8.40 and
  Claude Code 2.1.336 expose on this host from `--help`, local probe evidence, and the implemented/refused split.
- `src/command_center/acp.py` (new) — `AcpClient`, `deny_all`, error types, normalized-event mapping, bounded
  JSON-RPC reader and dispatcher.
- `tests/stubs/stub_acp_agent.py` (new) — deterministic ACP agent over stdio: initialize / session/new /
  session/prompt; streams chunks, a plan, a tool call and updates; permission request; cancel; oversize, invalid
  JSON, crash, hang and client-method scenarios.
- `tests/test_acp.py` (new) — 11 tests covering the legitimate path and each failure/refusal path.
- `reports/R1D.md` (this report).

## Decisions made alone (and why)

1. **`plan` maps to `reasoning.observed`, not a new `plan` kind.** `contracts.KINDS` is frozen and
   `contracts.py` is outside this task's write scope. A plan is agent-produced planning/reasoning output, so the
   client emits `reasoning.observed` with the entry count and total text length; plan text is never copied. The
   mapping is documented in the module docstring and is the one line to change if a contract `plan` kind is added.
2. **`tool_call` → `tool.started`, `tool_call_update` with `completed`/`failed` → `tool.completed`, other
   updates → `tool.progress`.** This matches the existing kinds and field names (`tool`, `call_id`, `status`).
   Tool names are remembered per `toolCallId`; tool output, `rawInput` and `rawOutput` are never copied.
3. **The `tool_call` title goes to `content`, not a payload.** It is agent-authored display text; payloads stay
   content-free (`message.final` carries text in `content`, the same as the existing normalizers).
4. **Default permission policy denies.** `deny_all` returns `None`; the client selects the first offered reject
   option, or answers `cancelled` when none is offered. A policy returning an `optionId` the agent did not offer
   is treated as a denial, so a buggy policy cannot invent approval.
5. **Injected launcher signature is `launcher(argv, cwd) -> handle`.** The handle must expose binary
   `stdin`/`stdout`, `pid`, `poll()` and `terminate()`. `acp.py` never starts a process itself and has no shell
   or environment handling; the caller owns the launch environment.
6. **`close()` ends only the injected process.** It closes stdin, calls the handle's `terminate()` if the process
   is still running, waits a bounded grace period, and joins the reader. This is the object the caller handed in,
   not an arbitrary process lookup.
7. **Oversize handling is an error event plus a clean failure.** Over-long stdout lines are discarded without
   unbounded buffering and counted; when an event sink is active, an `error.provider` event with category
   `oversize_message` is delivered before `AcpMessageTooLargeError` is raised.
8. **Default `provider="kilo"` and `project_id="acp"`.** Events are built through `contracts.RunContext`, whose
   source must be a registered source. Callers can pass another registered source; no real run identity is
   invented beyond a local `acp-<pid>` run id.
9. **Response timeout defaults to 30 s, configurable; test timeouts are short.** The client raises
   `AcpTimeoutError` naming the method and timeout rather than waiting forever.

## Commands run and results

Only `--help` on installed CLIs was used for the host survey (all exit 0):

- `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe --help` — exit 0; banner
  reports `version=7.8.40`; lists `kilo acp   start ACP (Agent Client Protocol) server`.
- `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe acp --help` — exit 0;
  "start ACP (Agent Client Protocol) server"; options include `--port` (default 0), `--hostname` (default
  127.0.0.1), `--mdns`, `--pure`, `--log-level`.
- `C:/Users/goe/.local/bin/claude.exe --help` — exit 0; 312 lines; no `acp` / ACP entry point. `--help` does not
  print a version; the 2.1.336 figure is the project record, not re-measured here.

Web documentation was reachable and read on 2026-12-06 (agentclientprotocol.com v1 pages and the
agentclientprotocol/agent-client-protocol repository); no provider was called.

Tests (from the repo root, with `DCC_DATA_ROOT`, `ADCC_ROLE` and `ADCC_TASK_ID` unset; pytest's own exit code
captured with `echo "PYTEST_EXIT=$?"`):

- `python -m pytest tests/test_acp.py -q` → **11 passed** (exit 0).
- `python -m pytest tests/test_acp.py tests/test_contracts.py tests/test_normalize_all.py
  tests/test_docs_integrity.py -q` → **38 passed** (exit 0).
- `python -m pytest tests/test_acp.py tests/test_docs_integrity.py -q` on the final code → **14 passed**
  (exit 0).
- `python -m pytest -q` (whole suite) ran three times on the final code: **570 passed** (exit 0), then
  **570 passed** (exit 0), then **1 failed, 569 passed in 459.58s** (exit 1). The failure was
  `tests/test_ownedjob_escape.py::test_supervisor_cancel_ends_an_escaped_orphan[restricted-workers]`, which
  timed out waiting for the stub worker's escapee pid file while the task was still `RUNNING`; it is unrelated
  to ACP. Re-run alone it passed: `python -m pytest
  "tests/test_ownedjob_escape.py::test_supervisor_cancel_ends_an_escaped_orphan[restricted-workers]" -q` →
  **1 passed in 13.92s** (exit 0). The loaded full-suite run therefore has an intermittent, unrelated
  `ownedjob` timing failure; the ACP tests passed in every run.

Heavy lane: the suite takes 6:46–7:39, above the 5-minute threshold. I attempted the prescribed acquisition
command
`C:/Users/goe/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0/python.exe
C:/Users/goe/.dcc/runtime/e191d8cf1869/src/command_center/orch.py heavy acquire --package R1D --summary "..."`
and the privacy guard refused it ("recursive enumeration of the user profile root"). Per the privacy rule I did
not work around the refusal, so the whole-suite runs above were not under the heavy lane.

## Limitations and open questions

- **Kilo ACP conformance is not re-verified live.** The note relies on the versioned local probe and the
  2026-12-05 qualification in `config/adapters/kilo.json`; this task did not start a Kilo ACP server or a
  provider session. Whether every v1 update variant is emitted and how multiple concurrent sessions behave
  remain unverified.
- **No session resume/load or configuration methods.** `session/load`, `session/resume`, `session/set_config_option`
  and `session/set_model` are out of scope for R1D; the client only does the baseline turn lifecycle.
- **Client fs/terminal capabilities are permanently off in this client.** That is the requested boundary; a
  future policy would need its own D26 tests and a security decision.
- **`plan` is represented as `reasoning.observed`** because `contracts.py` is not writable here. A follow-up
  could add a `plan` kind to the contract and switch the mapping.
- **The whole suite exceeds 5 minutes and has an unrelated intermittent failure.** Two full runs passed 570;
  one loaded run had 1 failed / 569 passed in `test_ownedjob_escape.py` (the escapee pid-file wait timed out),
  and that test passes alone. The heavy-lane acquisition command was refused by the privacy guard, so this run
  was not lane-serialized; see above.
- **No `docs/DECISIONS.md` entry** was added because that file is outside the R1D write scope. The plan mapping
  and permission-default decisions are recorded here and in the `acp.py` docstring for the principal to promote
  if accepted.

## D26 note

The legitimate path is tested end to end (initialize → session → prompt → ordered events → `end_turn`), and the
permission tests cover both the allowed and denied/refused outcomes, not only the bad path. Refusals (fs/terminal),
bounds (oversize/invalid JSON), crash, timeout and cancel are covered separately.
