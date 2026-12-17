# Decisions and incidents

Architectural decisions of the orchestration harness, distilled from the source harness's README and from
this extraction. Numbers are referenced from code and prompts (`DECISIONS Dn`); keep them stable and append new
entries at the end.

## D1 — No part of the system terminates processes

The owner had authorised ending verified, abandoned development processes. When the automation tried, the Claude
Code safety classifier refused process termination (twice). Decision: the system never terminates processes.

- `janitor.py` only *detects* orphans (executable in the configured build output, parent gone with pid-reuse
  check, older than 60 min, idle < 2 s CPU over >= 10 min), reports each once (`orphan_detected`) and marks the
  build directory unusable; the runner then gives workers the next free `<cargo_target_prefix>-N` as
  `CARGO_TARGET_DIR`. The directory becomes usable again once the orphan is gone.
- Workers close everything they start; on a locked-file build failure they use a fresh target directory instead of
  touching the other process. `worker_overrun` makes the architect inspect/continue/redirect/park — never kill.
- The source `orphans.py` had an owner-only `terminate` subcommand behind a narrowly scoped Claude Code permission
  rule. **It was not carried into this project**; `orphans.py` here supports `list` only. Automatic termination
  would require a new, explicit owner decision recorded here.

## D2 — Native app lifecycle (blank-window incident)

Two blank application windows were found on the owner's desktop. Both were dev builds started by a worker whose
session had ended; both used one WebView2 data folder, so neither got a WebView2 process (blank). Decision:
`native.py launch` is the only way to start a native test instance — it requires the native (or heavy) lane lock,
creates a fresh isolated root with every configured isolation variable, registers owner/pid/data dir/purpose, and
verifies the launch (WebView child + window within the wait) or reports `failed_blank_no_webview` and closes the
window. The supervisor closes a package's registered instances when its worker run ends and (when
`native.app_exe_name_patterns` is configured) gracefully closes unregistered app windows from the build output that
are older than 30 min with no live worker/architect ancestor. Installed applications are never launched or closed.

## D3 — Two lock lanes instead of one heavy lock

One heavy lock serialised everything: a ~2 h real-corpus batch blocked three workers' native builds and synthetic
screenshot sessions. Decision: two lanes, each one job at a time — **heavy** (full test suites, benchmark runs,
real-corpus runs, > 5 min jobs) and **native** (native builds/tests and native app sessions; one native session at
a time also prevents two app instances colliding on one WebView2 folder). Orphaned locks of finished packages are
cleared on both lanes (owner task not RUNNING and recorded pid gone; locks of non-supervised holders are never
cleared automatically).

## D4 — Native OS file dialogs are off limits (privacy incident)

A worker's UI-Automation query on an application's Save-As dialog printed file names from the operating system's
last-used (real) folder — the isolated app root does not isolate OS dialogs. Decision: every worker and architect
prompt forbids automating, inspecting or screenshotting Open/Save-As/folder-picker dialogs; reports go through the
application's command layer; `native.graceful_close` returns `blocked_by_dialog` instead of acting on a dialog. The
raw worker transcript folder (`<state>/logs/`) is a protected location in the privacy guard; architect output goes
to `<state>/arch-logs/`.

## D5 — Pause before unblocking

A tick that had already started read PAUSE once; marking a dependency MERGED and pausing a second later let two
dependants dispatch from the older integration head. Decision: dispatch re-checks PAUSE before each launch, and the
architect procedure is `pause` FIRST, then `set <dep> MERGED`, finish the follow-up commits, then `resume`. The
supervisor picks up code changes only after a restart.

## D6 — Close only the app window (close-harness root cause)

Every native instance lingered window-less after `native.py close`: `graceful_close` posted WM_CLOSE to every
visible top-level window, including the event-loop helper window that the Tao/Tauri runtime flags visible
(`Tao Thread Event Target`), which destroyed the event loop's message target. Decision: close only the configured
app window classes (`native.app_window_classes`, default `Tauri Window`), falling back to non-internal windows.
Instances stuck before the fix cannot be closed gracefully.

## D7 — FIFO lane tickets

A benchmark campaign released and re-acquired the heavy lane between runs faster than waiters could poll, starving
qualification for 40+ minutes. Decision: `heavy_acquire` keeps a ticket per waiting package in `<lane>.queue/`
(refreshed on every attempt, stale after `lane_queue_stale_seconds`) and admits a free lane only to the oldest live
ticket; a package that re-requests immediately queues behind everyone already waiting.

## D8 — Worker-reported numbers are verified, never trusted

Reported by the owner for this extraction (the incident is not described in the source README): a worker
reported lane wait/hold times that it had not measured. Decision: the worker preamble requires every number in a
report to come from a command run in that session, and the architect prompt forbids accepting a number (test count,
timing, lane wait) that the architect did not reproduce or trace to a recorded artefact (run records, lock files,
event files). Run records (`<state>/runs/`) and events carry supervisor-measured times for this purpose.

## D9 — Retry `tasks.json` replace/read on Windows sharing violations (found during extraction)

The stub-worker tests exposed a race in the source harness: a detached runner reads `tasks.json` without the state
lock, and Windows refuses `os.replace` onto a file another process has open (`PermissionError`, which aborted the
supervisor tick). With 30 s ticks and slow model workers this is rare; with fast workers it is reproducible.
Decision: `save_tasks` and `load_tasks` retry for up to ~2.5 s on `PermissionError`. This is the only intentional
behaviour change to the supervisor logic.

## D10 — Extraction: one configuration interface, otherwise identical behaviour

All hardcoded constants of the source (`ROOT`, `STATE`, lock paths, worker/architect binaries, the integration
checkout, `EXTRA_PATH`, base branch, worktree parent/prefix, build-dir naming, Python path, model ids,
application-specific names) moved behind one JSON file (`ADCC_CONFIG` or `./command_center.json`; see
ARCHITECTURE "Configuration"). Deviations from the source code, all deliberate:

| Change | Reason |
|---|---|
| run record key `kilo_pid` -> `worker_pid` | worker CLI is configurable |
| architect output in `<state>/arch-logs/` (source code wrote to `logs/`; the source README already said `arch-logs/`) | `logs/` is a protected location the architect cannot read |
| runner exports `ADCC_TASK_ID`, `ADCC_ATTEMPT`, `ADCC_STATE_DIR`, `ADCC_DONE_FILE` (`export_task_env`) | lets non-LLM workers (test stubs) find their done file |
| `supervise --max-ticks N` | bounded mode for tests and the end-to-end check |
| `orch.py new ...` (`make_task.py`) | generic replacement of a per-release task generator |
| configurable `housekeeping_every_ticks`, `state_lock_timeout_seconds`, `wait_event_poll_seconds`, `lane_queue_stale_seconds` | tests; defaults equal the source values |
| placeholder values (`<...>`) refused at load / dispatch | copying the example unedited fails fast instead of burning retries |
| `node_modules` junction -> configurable `worktree_links` (default none) | application-specific |
| abandoned-window sweep matches `native.app_exe_name_patterns` (empty = disabled) | application-specific names |
| `native.py`: isolation variables, browser args, window classes, WebView exe configurable; unused `heavy_owner()` dropped | application-specific |
| `orphans.py terminate` dropped | D1 |
| privacy guard: roots/markers/patterns/app commands/sqlite rule/vocabulary sources are configuration; `markers` subcommand; self-test builds its own temporary configuration; hook fallback reads configured markers | application-specific values out of code |
| Kilo plugin template loads markers from the guard configuration; if that fails every call is checked and refused when the guard is unavailable | keeps the source plugin's fail-closed property without a duplicated marker list |

## D11 — No elevation on the workstation

The owner's workstation is company-managed without administrator rights: no process started by this system may
raise a UAC prompt (no installers, winget, msiexec, RunAs, global npm). User-space installs only. The rule is in
AGENTS.md, the worker preamble (rule 5) and the architect prompt. Workers get configured user-space tool
directories on PATH (`extra_path`).

## D12 — Restarting the supervisor safely

`stop`, then wait until `<state>/supervisor.pid` disappears using a wall-clock deadline, then `resume` and start
`supervise` again; verify with `status` that the PID changed. Never use bash `$SECONDS` for the wait: in a
persistent shell it counts from shell start, which once made the wait skip, `resume` removed STOP early and the new
instance (correctly) refused to start as a duplicate.

## D13 — Children never inherit the parent Claude Code session; architect prompt on stdin (DCC-A0, 2026-12-04)

Found while qualifying providers from inside an IDE Claude Code session: that session exports session-identity
variables (`CLAUDECODE`, `CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_MESSAGING_SOCKET`/`_TOKEN`, ...) to every tool
process. A supervisor started from there passed them to workers and to the headless architect, which would then
look like a nested child of the owner's session and receive its messaging token. Decision: `orch.child_env()`
removes `PARENT_SESSION_VARS` for every process the supervisor or `dcc.py` starts. The architect prompt is
streamed on **stdin** (plan §5.1: no prompts on command lines; also avoids the 32 767-character Windows command
line limit and Git Bash's rewriting of arguments that start with `/` — observed: `/advisor` arrived as a path).
The architect runs with `--output-format stream-json --verbose` (session id in the first event, tool activity
observable); its output file is `arch-logs/architect-<time>.jsonl`. New runtime knobs: `architect_extra_args`
(default `[]`; `dcc project init` writes `["--strict-mcp-config"]` because a headless run otherwise connects
every MCP connector of the user's account — observed: 22 servers) and `architect_advisor` (D14).

## D14 — Advisor: explicit, off by default, an owner gate when it can bill usage credits

Verified 2026-12-04 on Claude Code 2.1.336 (Team subscription, claude.ai OAuth, `apiKeySource: none`):
`--advisor` exists (undocumented in `--help`), `--model opus --advisor fable` passes the launch-time pairing
check and `/advisor` then reports `Fable 5.2`; without the flag the account default is `Advisor: off`. The
official advisor page says a Fable advisor bills to usage credits on plans where Fable usage does. Decision:
`architect_advisor` defaults to none; enabling it is an owner decision (expenditure). Advisor consultation was
**not** exercised. The advisor's activity is not exposed as a dedicated stream-json event in the probes so far;
report it as unknown rather than inferring it.

## D15 — Exclusive creation of `supervisor.pid`

The duplicate check read `supervisor.pid` and then wrote it, so two simultaneous starts could both pass.
Decision: create it with `O_EXCL`; a file whose process is gone is removed and creation retried; an empty or
unreadable file younger than 10 s is treated as another starter in progress (refuse).

## D16 — One central runtime, isolated project state, immutable runtime snapshots (activation)

Copying the harness into each managed project duplicates code and lets a project's edits change its own
supervisor. Decision (`src/command_center/dcc.py`): a per-user data root (`DCC_DATA_ROOT` or
`%USERPROFILE%/.dcc`, D18) holds `projects/<id>/` (identity, generated config, state, worktrees,
supervisor console log) and `runtime/<commit12>/` snapshots created with `git archive` from a **commit** (never
the working tree) plus a SHA-256 manifest. `runtime promote` runs the snapshot's own test suite and records
the result; `supervisor start` runs the promoted snapshot (or an explicit pin / `--runtime dev`) and refuses a
snapshot that no longer matches its manifest. A source change in the development repository therefore never
alters a running supervisor; handover = `supervisor stop` (wall clock, D12) + `start` on the new runtime;
rollback = promote the older snapshot. Registration is idempotent and never overwrites the generated
configuration; the same repository under two ids, or one id for two repositories, is refused. Nothing is
written into the managed repository; worktrees live under the project's data directory.

## D17 — No recursive orchestration

A worker of the DCC project itself could start a supervisor, snapshot or promote a runtime. Decision: `dcc.py`
refuses `project init`, `runtime snapshot|promote` and `supervisor start` when `ADCC_TASK_ID` is set (the
runner exports it for every managed task, `export_task_env`), and the worker preamble forbids starting
orchestration runs.

## D18 — Data root outside %LOCALAPPDATA% (Microsoft Store Python virtualization)

Observed 2026-12-04: with the Microsoft Store Python 3.12 (the interpreter on this workstation), a write to
`%LOCALAPPDATA%\DevelopmentCommandCenter` landed in
`%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.12_...\LocalCache\Local\DevelopmentCommandCenter`
(MSIX file-system virtualization) — invisible to non-Store processes such as a future desktop UI. Decision: the
default data root is `%USERPROFILE%\.dcc`; `DCC_DATA_ROOT` overrides it. Revisit when the desktop application
chooses its storage location (DCC-01/DCC-10).

## D19 — The headless architect gets the state directory and worktree parent as working directories

Observed in the first real activation (run R1, 2026-12-04): Claude Code 2.1.336 confines Bash/Glob/`cd`/`git -C`
to the session's working directories; with the dcc layout the state directory and the task worktrees lie outside
the main checkout, so the headless principal's `git -C <worktree>` and `find <state>` calls were refused (Read
still worked). Decision: the architect argv adds `--add-dir <state>` and `--add-dir <worktree_parent>` whenever
they are not inside `main_checkout`. The raw worker transcripts in `<state>/logs/` stay a protected location
by prompt rule and privacy guard, not by this sandbox.

## D20 — Event contract v1 and the Phase A authority model (DCC-01)

Design record: `docs/architecture/DCC-01_STATE_AND_EVENTS.md`; contract: `src/command_center/contracts.py`
(frozen 2026-12-04). One SQLite database per project; append-only event log with store-assigned `seq`,
idempotency keys and content separated from metadata; pure provider normalizers behind an ingester that owns
cursors and partial lines. Phase A keeps `tasks.json` authoritative for scheduler state and makes SQLite
authoritative for history, with every registry mutation emitting transition events and drift reported, never
repaired silently; Phase B moves scheduling into SQLite. Alternatives rejected: a global database (weakens
project isolation), switching the scheduler to SQLite at once (risks the verified orchestration), Markdown or
JSON files as live history (no ordering/replay guarantees), an external broker (unnecessary infrastructure).
Provider fixtures in `tests/fixtures/providers/` were derived from this session's synthetic probe logs and
sanitized (paths, account fields, connector lists removed).

## D21 — Owner instructions, principal role marker, stable launcher

`orch mission <file> [--id]` stores the instruction under `<state>/missions/` (never overwritten) and emits an
`owner_instruction` trigger event, so a mission reaches an interactive principal (`wait-event`) or wakes a headless
one without relaying. The headless architect runner sets `ADCC_ROLE=principal`; `dcc.py` refuses project
registration, snapshots, promotion and supervisor start/stop for that role (the owner controls the runtime).
`runtime promote` installs `<data root>/bin/dcc.py`, a launcher that runs the promoted runtime's `dcc.py`;
generated architect prompts use it, so a principal never executes development-tree code. Root cause of the
`${PATH}` incident: the IDE setting `claudeCode.environmentVariables` sets `PATH` to `...;${PATH}` and the
extension does not expand `${PATH}`; DCC repairs/validates its own launch environment instead of editing it.

## D22 — Event store integration, Phase A (supervisor)

`store.py` (SQLite, schema v1) and `ingest.py` implement D20; `orch.py` writes to the store when the
installation setting `event_store` is true (default false = previous behaviour; `dcc project init` enables it).
`save_tasks()` reads the registry pre-image under `state.lock` and appends `task.created`/`task.transition`
for every difference (actor `supervisor`, `cli:set`, `cli:add`, `cli:new`, `adopted`), so no mutation path can
bypass the history. Legacy event files are mirrored once as `legacy.<kind>` (worker-written done-file text goes
to content, not payload). Dispatch and run end produce `task.dispatched` and `run.ended`; tasks unknown to the
store are adopted once; remaining projection/registry differences are reported as `integrity.drift` when they
change. Provider logs are ingested every tick when a `normalize` registry module exists in the runtime. Store
failures never stop scheduling: they are written to `<state>/store-errors.log` (tested with a simulated
failure). `configure()` closes a store opened for a previous configuration.

## D23 — Desktop architecture: read-only local API + Tauri 2 / React / TypeScript shell (DCC-06)

Evidence (2026-12-04): Rust 1.97.1 with the GNU host toolchain and MinGW gcc, `tauri-cli` 2.9.6, Node 24 and
npm 11 are installed in user space; no MSVC Build Tools (installing them needs elevation). The harness's own
history (D2, D6) records Tauri applications built and run on this workstation; WebView2 ships with Windows 11.
Decision: the UI is a Tauri 2 application (GNU target) with a React + TypeScript frontend (Vite), consuming
only the local API; the Rust side stays minimal (window, reading the API endpoint file, no shell or broad
filesystem permissions). The local API (`src/command_center/api.py`, `dcc api serve|stop`) is a separate,
read-only, standard-library HTTP server: loopback only, random per-instance bearer token in
`<data root>/api/endpoint.json`, Host header must be loopback (DNS rebinding), Origin allow-list (Tauri
origins by default, no wildcard), GET only, SQLite opened `mode=ro` + `query_only`, provider text only via the
explicit content endpoint and marked untrusted, SSE stream with replay after `seq` and heartbeats. Owner
controls (DCC-07) will add authenticated command endpoints that go through the supervisor's single-writer
path, not direct database writes. Alternatives: a browser-only dashboard (plan: discovery prototype only),
Electron (larger runtime, no advantage here), a Python GUI toolkit (weaker UI quality/accessibility), a
named pipe (harder for the webview; loopback + token + host/origin checks is sufficient for one user).

## D24 — Lock and pid-file release retries Windows sharing violations (intermittent promotion failure)

The promotion refusal of `8412662c5b24` (EVIDENCE) was investigated instead of dismissed. A stress run (6
full suites in parallel, twice, while three real workers also ran tests) reproduced it 2 times in 12:
`test_supervisor_lifecycle_from_snapshot` failed because `orch add` raised `PermissionError [WinError 32]` in
`StateLock.__exit__` → `unlink(state.lock)`. Cause: a contending process was reading `state.lock` (to check the
holder's pid) at the instant of release; Windows refuses to delete a file opened without delete sharing. The
registry had already been saved, so the command reported failure for a mutation that had happened, and the
lock file lingered until the holder exited. Classification: **runtime defect** (not test isolation, not merely
environmental contention — contention only exposes it). Fix: `unlink_retry()` (bounded 5 s) for the state lock,
stale-lock removal, `supervisor.pid` and the headless lease. Deterministic regression test:
`test_state_lock_release_survives_a_concurrent_reader`.

Addendum (validation stress of the fix, 12 loaded runs): 11 passed; the 12th exposed a second, distinct runtime
defect — `dcc supervisor_info` read `supervisor.json` while the supervisor rewrote it in place (truncate, then
write) and raised `JSONDecodeError` on the empty file. Fix: the supervisor writes it atomically
(`write_json_atomic`: temp file + `os.replace` with sharing-violation retry); `dcc` treats an unreadable
status file as unknown. Regression test: `test_supervisor_info_tolerates_files_being_rewritten`.

## D25 — Pre-dispatch safety: write scopes, auth route, launch environment (integration of R3 modules)

- **Write scopes** (`scope.py`, runtime `enforce_write_scopes`, default false; `dcc project init` enables it):
  a task may carry `write_scope` (`orch new --scope GLOB`, normalized; `..`/absolute rejected). A task that was
  never dispatched waits while an overlapping task holds its scope (dispatched, not merged/parked); a task that
  already holds its scope waits only for overlapping RUNNING tasks; READY peers never block each other. A
  missing scope means "everything", so unscoped tasks run one at a time. `scope_wait` events say who blocks.
  The first draft blocked on READY peers (from the R3 mission text written by the principal) and would have
  deadlocked; caught at integration and covered by a test.
- **Auth route** (`authroute.py`, runtime `auth_route`, default none; init writes subscription + the worker
  model's provider): a worker model outside the allowed providers (e.g. a `kilo/...` Gateway id when only
  `deepseek` is allowed) fails dispatch **before** launch (`DISPATCH_FAILED`, zero attempts). Before a headless
  principal launch, credential variable *names* in the child environment (e.g. `ANTHROPIC_API_KEY`) are a
  mismatch; after each run the actual `apiKeySource` of the init event is checked. A mismatch writes
  `<state>/AUTH_HOLD` and an `auth_route_mismatch` trigger; no further activation until the owner removes it.
  Values are never read into events.
- **Launch environment** (`launchenv.py`): `dcc supervisor start` validates the PATH the supervisor and all its
  children inherit, repairs a broken one (literal `${PATH}`, unresolved `%VAR%`, missing System32) from the
  user/machine registry values (read-only), resolves python, git and the configured worker/architect
  executables to real files, refuses to start otherwise, and records the result in `supervisor-launch.json`.
- Principal audit of R3: provider-supplied enum-like payload fields (`provider_type`, `reason`, `category`)
  must be tokens; others become `<non-token len=N>` (`normalize.py`).

## D26 — False auth-route hold in R4 (interface mismatch) and the missing positive-path test

At 14:31 the R4 planning activation was correctly on the subscription route (its init event: `apiKeySource:
none`, `claude-opus-5-5`), but the post-run check wrote `AUTH_HOLD` with status `unknown`:
`authroute.observe_claude_init()` returned `api_key_source` while `authroute.check()` reads
`claude_api_key_source`. The worker's tests exercised the two functions separately, the R3 principal's review did
not compose them, and the D25 integration tests only covered the mismatch path. The hold failed safe (it stopped
further principal activations; no billed route was used) but halted R4's reviews for about two hours. Fix: the
observer returns the key `check()` defines; tests now compose both functions and cover the positive path
(`test_principal_on_expected_subscription_route_is_not_held`). Lesson recorded for reviews: every safety gate
needs a test that the legitimate path passes, not only that the bad path is stopped.

## D27 — Cancellation: verified Claude in-band interrupt; Kilo blocked pending an owner decision

Real probes (2026-12-04, disposable repositories, bounded so every run ends by itself):
- **Claude Code 2.1.336** (`--input-format stream-json`): a `control_request` `interrupt` sent while a foreground
  tool ran was acknowledged (`control_response` success) 40 ms later, the turn ended `error_during_execution` /
  `terminal_reason: aborted_tools`, the CLI exited by itself after stdin was closed (code 1) and the tool's child
  process (`ping`, 75 s) was gone. Claude Code also blocks a standalone foreground `sleep` (observed).
- **Kilo 7.8.40**: `kilo run --port N` did not listen on N; during the run the whole process tree had **no
  listening TCP socket** (`Get-NetTCPConnection`), so `POST /session/<id>/abort` cannot be delivered. The
  remaining documented route (`kilo serve` + `run --attach`) adds a long-lived server DCC could not end without
  terminating a process (D1) → **owner decision**. Side observation: the global Kilo privacy guard refused a shell
  call when Python was not on PATH ("CONTENT-FREE GUARD unavailable") — fail-closed as intended.

Implementation: runtime `architect_stream_input` (default false; `dcc project init` enables it) launches the
principal with stream-json input; `orch cancel-principal` writes `CANCEL_PRINCIPAL`, the runner records
`requested`, sends the interrupt, records `acknowledged` on the control response and `terminated_confirmed` only
when the process has exited (else `unresolved`). `orch cancel <task>`: a not-yet-running task becomes
`CANCELLED`; for a running Kilo worker the request is recorded `requested` + `unresolved` (no supported
mechanism), the run ends by itself, and the task becomes `CANCELLED` with its worktree preserved
(`terminated_confirmed` once the run has exited). Events: legacy `cancel_state` and contract `cancel.state`.

Defects found while stress-testing this (fixed, with regression tests): `emit()` could compute the same event id
for two concurrent emitters (same second, task and kind) and silently dropped the second event; the runner's
watcher recorded `requested` after sending, so `acknowledged` could be recorded first.

## D28 — Worker rule: non-interactive commands only; an unnamed intermittent failure stays open

R4 worker V2 ran `vitest` in watch mode after finishing its files; the run never ended and held its slot for
~2 h (exit 1 after the watcher died). The principal recovered it with a correction in the same session. The
worker preamble now requires one-shot commands (`vitest run`, no watchers, dev servers or REPLs). Open item: a
per-task wall-clock limit (today only the 6 h `worker_overrun` notice exists).

Commit `e1290f2` was made while the full suite reported `1 failed, 319 passed`: my command chain tested `tail`'s
exit status instead of pytest's. The failing test was not captured; it did not recur in 11 further loaded full
runs (3 + 8 in parallel, 320–328 tests each). Recorded as open and unidentified rather than dismissed; commands
now gate on pytest's own exit code.

## D29 — Attribution and time are what the provider reported

Found in desktop smoke test 3 (R4 views over real R3/R4 history): principal events tailed after the first ingest
pass carried the configured alias `opus` instead of the observed `claude-opus-5-5`, and principal runs ingested
after the fact showed the ingestion time as their start. Fixes: the ingester starts Claude runs with an unknown
model and restores the model the provider reported in the run's `session.started` event (`Store.observed_model`);
the Claude normalizer uses each line's `written_at` (provider write time) for `observed_at_utc`. Worker events
keep the model DCC passed to `kilo run -m` (the exact launch argument; Kilo's run events do not report it — the
session export does). The event log is append-only: events already stored keep their values; a versioned
re-derivation of history from raw logs is an open item (also for the 40 historical `tool_progress` lines stored as
`provider.unknown` before P5).

## D30 — Runtime snapshot rename retries transient Windows access denials (the open D28 failure, named)

With the gated commit procedure from D28 the next full run caught and named the intermittent failure:
`test_principal_role_refused_and_launcher_runs_promoted_runtime` → `dcc runtime snapshot` → `os.replace(<tmp
dir>, <runtime/id>)` raised `PermissionError [WinError 5] Access is denied` on a directory written milliseconds
earlier. Classification: environmental contention (a scanner briefly holding handles on new files) exposing a
runtime robustness gap — a real snapshot could fail the same way. Fix: `rename_dir_retry()` (backoff, 30 s bound).
Regression test injects two access denials. The D28 failure was most likely this one (it also occurred in a
snapshot-creating test); that link is an inference, not proven.

## D31 — Frontend technology selection (UX mandate §2)

Registry check 2026-12-04 (versions, licences, React 19 peer support). Selected, each added only when the screen
that needs it is built: **react-aria-components** 1.23 (Apache-2.0; keyboard/focus/screen-reader behaviour,
collections, tables, menus, dialogs) over Radix (many packages, less complete collections); **@xyflow/react** 13 +
**@dagrejs/dagre** 3 (MIT) for team and dependency graphs — **elkjs rejected** (EPL-2.0/GPL-3.0 while the
repository's licence is unresolved); **@tanstack/react-virtual** 3 (large lists); **react-resizable-panels** 4
(split panes, persisted layouts; detachable panels as extra Tauri windows); **cmdk** 1.1 (command palette);
**lucide-react** (ISC icons); **@fontsource-variable/inter** and **jetbrains-mono** (OFL, bundled — no CDN, works
offline); **react-markdown** 10 + **remark-gfm** + **rehype-sanitize** (no raw HTML) for principal responses;
**shiki** 4 (lazy, fine-grained languages) + **parse-diff** for code and diffs; **uPlot** for time series; Tauri
plugins **window-state** (and later notification, narrow permissions). **No motion library**: CSS transitions on
tokens until a measured need exists. Visual regression: native screenshots through `native.py` are authoritative;
Playwright may drive the Vite build with the installed Edge (`channel: msedge`, no browser download) for component
states with clearly labelled fixture data only.

## D32 — Design system "Signal" (UX mandate §3, §4, §11, §12)

`docs/design/DESIGN_SYSTEM.md`, `UX_SPEC.md`, `VISUAL_ACCEPTANCE.md`; code in `apps/desktop/src/design/`. Colour is
reserved for meaning (agent identity, work state); eleven UI states mapped from harness states by one tested function;
motion only from live events, never on replay; tokens are the only source of colours, sizes, spacing, shadows and
durations; dark default plus a designed light theme. Visual acceptance gates V01–V14 are part of the acceptance matrix.

## D33 — Owner decisions of Mission 03 (2026-12-04)

- **Termination authorized (amends D1):** DCC may terminate worker processes **whose ownership it has positively
  established**, when supported graceful cancellation is unavailable or ineffective, with bounded escalation,
  explicit unresolved states, PID-reuse protection and preservation of worktrees, logs and session evidence. It
  must never terminate unrelated Kilo, Claude, Trae or workstation processes, and must not claim that remote
  execution or billing stopped because a local process exited. Agents still never terminate processes by hand
  (`taskkill`, `Stop-Process`); only the supervisor's ownership-checked mechanism may (D34).
- **npm/npx:** frontend operations may be pursued through supported, narrowly scoped approvals with pinned
  versions and lockfiles; no bypass of the classifier or workstation controls; blocked operations are documented.
- Unchanged: direct DeepSeek route only; no Kilo Gateway or other new billing; Fable advisor disabled; no push,
  publish, distribution, installer or history rewrite; ownership/licence unresolved (`docs/product/PROVENANCE.md`).

## D35 — Schema v2: SQLite scheduling authority and the durable owner-command inbox (DCC-01 Phase B, DCC-07)

Decided together (`docs/plan/MISSION_03_PLAN.md` §2) so commands never mutate two authorities. Installation key
`scheduler_authority` (`json` default = previous behaviour; `dcc project init` writes `sqlite`). With `sqlite`:
`tasks.record_json` holds the full task record and is the authority; `save_tasks()` commits changed records and their
`task.*` events in one `BEGIN IMMEDIATE` transaction (`Store.commit_registry`); `tasks.json` is rewritten afterwards as
a read-only export (hand edits are ignored and overwritten). Migration happens once, only while holding
`state.lock` (at supervisor start or the first locked mutation): online backup → import → verify equality → set
`meta.scheduler_authority`; event `registry_migrated`. Rollback = restore the backup and the previous runtime.

Commands (`commands.py`, table `commands`): kinds pause, resume, drain, stop, emergency_stop, set_priority,
set_task_state (HOLD/READY/PARKED/CANCELLED, never on a running task), cancel_task, cancel_principal, owner_message
(message or mission), approve. Submitters insert (`orch command`, API v1 POST next) with a client `command_id`;
same id + same payload = duplicate (no second execution), same id + different payload = refused. The supervisor
executes in its tick under `state.lock` before dispatch: `accepted → executing → succeeded|failed|rejected` with
`command.state` events and a stored result; `executing` found at start = interrupted, marked `failed` (outcome
unknown), never re-executed. Owner messages: stored text, `owner_instruction` trigger, `owner_messages` row
`queued` linked to the command. In Phase A mode a store failure still never stops scheduling; with the SQLite
authority a store failure is a real failure of the state and surfaces as `supervisor_error`.

## D36 — Command API v1 and the principal conversation pipeline

- `POST /v1/projects/{id}/commands` (`{command_id, kind, args}`): bearer token, Host/Origin checks, JSON content
  type, ≤ 64 KiB body, contract validation (`commands.validate`), then an idempotent inbox insert through a
  non-migrating store connection (`Store(migrate=False)`; the API never changes the schema). Returns **202
  accepted** with whether a supervisor is running — never "executed". Reads: `/commands`, `/commands/{id}`,
  `/conversation?after=` (owner and principal events with text inline marked untrusted, plus owner-message states).
  The body is always consumed before any response: an intermittent `ConnectionAbortedError` showed early
  rejections (401/403/415) could reach the client as a reset connection instead of the status.
- Conversation: an activation woken by `owner_instruction` events composes its prompt with the messages' text
  (`arch-logs/<activation>.prompt.md`) and records them `delivered`; the principal runner ingests its own stream
  every 0.5 s (shared cursor with the supervisor's pass: no duplicates); at run end the messages become `answered`
  (a result was produced) or `failed`, with the session id; each step is a `message.delivery` event. Streaming is
  at the granularity of provider events (each assistant message and tool call as written); token-level deltas
  (`--include-partial-messages`) are not used yet.

## D34 — Owned-process cancellation, wall-clock limit and stall detection (authorized by D33)

Research outcome: Kilo 7.8.40 offers no reachable graceful cancel for `kilo run` (D27); a DCC-owned `kilo serve`
would add a long-lived server whose lifecycle DCC would again have to end, with no gain for workers. Chosen
mechanism (`ownedjob.py`): each worker run is created **suspended**, assigned to a Windows **Job Object** created by
its runner, then resumed (`NtResumeProcess`) — the worker and every descendant belong to the job from their first
instruction. Ownership is the runner's job handle: termination (`TerminateJobObject`) cannot reach a process
outside the job and is immune to PID reuse. If assignment fails (`job_owned: false`) nothing is ever terminated and
cancellation is recorded `unresolved`.

Runner policy (`monitor_owned_run`): owner cancel (`CANCEL-<task>` written by the supervisor's cancel command),
wall-clock limit `task_timeout_seconds`, inactivity `stall_seconds` = no log growth **and** less than
`stall_cpu_seconds` of job CPU in the window (a silent but busy build/test is not a stall). On a reason: terminate the
owned job, wait ≤ 30 s, record `cancel.state` `locally_terminated` with the exit code, the job's remaining active
processes and `remote: unknown` (a local exit does not prove the provider stopped work or billing) — or
`unresolved`. Classification: cancelled → `CANCELLED`; timeout/stalled → `WORKER_FAILED` with `ended_by`, a trigger
for the principal. Worktrees, uncommitted files, logs and session ids are never touched. Defaults: none (previous
behaviour); `dcc project init` writes 4 h and 20 min. Tests: tree termination with a child process, preserved
uncommitted work, bystander untouched, stall vs busy, timeout.

## D37 — The supervisor acknowledges an owner message's wake-up when it delivers the message

Found in the first real desktop conversation (2026-12-04 17:59): asked a question "without changing any files", the
real principal (correctly) did not acknowledge the `owner_instruction` event, so it stayed pending and the same
message was delivered to three consecutive activations; the principal itself diagnosed this and proposed the fix.
Delivery is tracked durably in `owner_messages` (D36), so the trigger event has done its job once the message is
in an activation: the supervisor now acknowledges it at delivery. Regression test (fails without the fix): a stub
principal that never acknowledges events gets exactly one activation per message.

## D38 — A cancelled task wakes the principal

Found in R5 (2026-12-04 18:09): after the owner cancelled worker F1 (D34, real Kilo tree terminated), the principal —
told to re-plan around cancelled work — was not informed until its next unrelated activation. `task_cancelled` is
now a trigger event. Deployed mid-run by promotion + supervisor handover while two real workers were running
(qualification of handover during active development).

## D39 — Re-derivation of provider events without rewriting history (schema v3)

When a normalizer improves, older provider-derived events may be wrong or `provider.unknown`. `dcc store reprocess
<project>` re-reads the raw logs (inside DCC, never in an agent session) with the current normalizer
(`normalize.NORMALIZER_VERSION`, now kilo 2, claude 3). Per raw log line, if the new output differs, the new events
are **appended** (idempotency key suffix `:nv<version>`, `raw_ref.nv`), and every current original of that line is
linked in `event_supersessions` (original id → first replacement seq, reason, normalizer version). Originals are never
modified or deleted; readers (store, API, desktop) hide superseded events by default and `include_superseded` shows
the full history. Lines with identical output are untouched, a repeated reprocess at the same version adds nothing,
an incomplete last line is not reprocessed, and normalizer faults leave the original in place. `dcc store check`
runs the integrity check.

## D40 — Multi-project operation: isolation, archive, authorized roots, cross-project worker cap

Each project keeps its own supervisor, database, principal session (`architect_session` in its own state),
worktrees and prompts; only the promoted runtime code is shared. Several supervisors may run concurrently. A global
cap on concurrent workers across projects (`<data root>/config.json` `global_max_workers`, 0 = unlimited) is
enforced with numbered slot files created exclusively by the dispatching supervisor and released by the run's
runner; a slot whose runner died (pid + creation time) or was never filled within 60 s is reclaimed; a task that
finds no slot stays dispatchable (`global_cap_wait`). `dcc project archive|restore` changes only the registry entry
(archived projects disappear from the active list and the API); repositories, branches, worktrees, state and
evidence are never deleted by DCC. Optional `authorized_roots` (same file) refuses registration of repositories
outside them; a repository inside the DCC data root is always refused.

## D41 — Inspection contracts: task diff/spec endpoints, worker test receipts, new principal session

`GET /v1/projects/{id}/tasks/{task}/diff` returns files (numstat), commits and a unified patch (≤ 400 kB, untrusted)
of `base...branch` computed in the integration checkout with refs taken from the registry only (validated; never
from the request). `.../spec` returns the task prompt. A worker's done file may carry `tests: [{command, passed,
failed, skipped, errors, exit_code}]`; the supervisor records them as `test.result` events with provenance
`provider_reported` (a worker claim, re-verified by the principal per D8). Command `new_principal_session` clears the
project's stored session so the next activation starts a new one; the previous id is returned.

## D42 — Signal 2 shell, project onboarding from the desktop

The independent visual review (SIGNAL_2.md §1) and the owner's reference images drive a substantial visual
transformation with unchanged behaviour. Shell: labelled, grouped, collapsible sidebar (state is a per-viewer
convenience in localStorage) with brand mark and project switcher; per-page header (one h1); an operational status
pill derived only from API reachability and the snapshot (`shell/status.ts`) that opens the **Operations drawer**
holding the unchanged owner controls (pause/resume/drain/stop/emergency stop, confirmation preserved), recent commands
(accepted ≠ executed) and diagnostics (the former health bar); command toasts; a Ctrl+K command palette in which every
consequential command (stop, emergency stop, cancel task, stop principal, new session) needs a second activation.
Mission Control adapts between active and idle layouts; every figure stays computed from the snapshot or retained
events. Project onboarding: `dcc project validate --repo PATH [--id ID]` runs every registration precondition as
named checks, prints JSON, exits 3 when a check fails and writes nothing; the desktop reaches validate, init,
archive, restore and list only through the Tauri command `dcc_project`, which validates every value (absolute
drive-letter path, project-id pattern, model pattern, name length, 1..8 workers) and passes each as a single
`--option=value` argument so no value can become an option. The wizard re-validates with the chosen id immediately
before registering; archive is offered only for stopped supervisors and needs confirmation (registry only, D40).

## D43 — Product identity NEXUS (visible), DCC (internal)

The owner named the product **NEXUS** with the subtitle "AI Development Command Center" and approved two logo designs
(full wordmark, standalone symbol) on 2026-12-04. Visible names change: the window title, the Tauri `productName`,
`document.title`, the sidebar, the splash and the About dialog. Internal identifiers keep the DCC name: runtime, CLI,
data root, database, API, command kinds, crate/binary and the Tauri identifier. This avoids compatibility risk, and
no repository migration is done. The approved artwork is used unchanged. The only derived assets are a dark-surface
wordmark (light letters), trimmed transparent masters and a seven-size Windows ICO; the 16–32 px frames get a
contrast/sharpening treatment for recognition. The NEXUS green becomes the brand layer of Signal 2: primary actions,
focus, selection and brand moments. Semantic colours for agents, work states and operational states are unchanged,
so brand green never stands for success. The splash is non-blocking and shows only real connection progress. The
canonical record is docs/design/BRAND.md. No installer.

## D44 — Principal activations end on the supervisor-measured process exit (found in R6)

A `runs` row ended only on `run.ended`, which only the worker path emitted. In R5 and R6, every principal activation
(10 and 3 runs) therefore had no `ended_utc`/`exit_code`, even though `session.ended` was recorded. Fix: after a
principal activation the supervisor records `run.ended` for `arch-<stamp>`, with the process exit code and duration
it measured, provenance `supervisor_measured`. That mirrors the worker path. The provider's `session.ended`
remains its own statement and never closes a run. Existing rows are not rewritten; they stay "no end recorded".
Learning: a contract rejection inside `record()` is intentionally silent for scheduling (D22). Every new event type
needs a store-level assertion in a test, as `test_owner_message_reaches_principal_prompt_and_is_answered` now has.

## D45 — Post–Mission 04 architecture order and principles (research-based)

Order: foundations first (F1 adapter capability manifests, F2 execution-profile resolver, F3 applied configuration
per run, F4 command provenance, F5 supervisor hardening). Then the daily workflow (diff inspector with line notes,
composer controls, native-first visual feedback, previews, Team Builder). Then NEXUS Mobile (loopback gateway + PWA
now; network, push and passkeys after owner/IT approval). Then universal harnesses (ACP, local models) and visual v2.
Full plan: docs/plan/NEXUS_ROADMAP.md.

Principles:
1. Reasoning effort is a field of the adapter contract, not a UI feature.
2. Values keep their exact provider tokens; unsupported values are refused, never translated.
3. Requested / applied / harness-reported / confirmed are separate states.
4. The current effective configuration (principal: Claude Code model default, no `--effort`, no override env or
   setting found; workers: Kilo/DeepSeek default, no `--variant`) is preserved until the owner chooses otherwise
   (mandate A7).
5. The mobile client is a presentation of the authoritative supervisor behind a separate loopback gateway. It never
   gets the local API token. Network membership never authorizes a command.
6. No admin, hosted relay, billed service or public exposure without explicit owner (and IT) approval.

## D46 — Execution profiles: capability manifests, layered resolution, applied configuration per run

Roadmap F1–F3 (D45) and owner mandate Part A.
- **Manifests.** `config/adapters/{claude-code,kilo}.json` (schema `nexus.exec-capabilities/1`) declare the
  reasoning-effort control with exact tokens, taken from the installed CLIs' help and cited research:
  - Claude Code 2.1.336: `--effort` low/medium/high/xhigh/max, session scope; `CLAUDE_CODE_EFFORT_LEVEL` outranks
    the flag.
  - Kilo 7.8.40: `--variant` low/medium/high for `deepseek/deepseek-flash`; DeepSeek maps medium to high; Kilo
    silently ignores invalid variants, so NEXUS validates.
- **Resolver.** `src/command_center/profiles.py` resolves explicit overrides global → project → task today, with the
  remaining levels (preset, role, agent, mission, turn) reserved, and keeps each value's origin.
- **Applying values.** A value that is not declared for the harness and model is refused before launch; the task
  goes `DISPATCH_FAILED` with the reason. It is never mapped to another value.
- **Out-of-band overrides.** When NEXUS applies a value, an out-of-band variable that would outrank it is removed
  from the child environment. When NEXUS applies nothing, such a variable is left alone (not NEXUS's to change)
  and recorded, because it then decides the effective value.
- **Recording.** Worker configuration is frozen at dispatch. `run.ended` carries per-control records with
  requested / applied / confirmed kept separate. Confirmed stays `unknown` for both harnesses: neither reports an
  effective effort.
- **Default.** `execution: {}` passes nothing, so the current effective configuration is unchanged (mandate A7).
  The Opus principal therefore stays on Claude Code's own default (documented `medium` for Opus 5.5) until the
  owner chooses.
- **Still open.** Turn-level application to a running principal session (stream-json `apply_flag_settings`) and
  ACP `session/set_config_option` need owner-authorized qualification probes (capability-matrix §7) before use.

## D47 — Owner decisions of 2026-12-05 and the mandate registry

**Ownership.** The owner is the sole owner and decision-maker of NEXUS, an independent personal product. Workstation,
network and third-party policies are separate constraints, not product authority. Earlier wording that tied
remote-access approval to the employer is corrected accordingly: only *workstation/network* policy can require more
than the owner.

**Defaults (approved).**
- The principal keeps Claude Opus 5.5's native **Medium**; the workers keep DeepSeek Flash's native **High**.
- Both are reached by passing no flag. `execution` {} (D46) is the approved configuration, not an accident.
- No automatic escalation. Adaptive allocation only as an opt-in.
- Options to expose: for Claude Code, "Model default" plus low/medium/high/xhigh/max; for Kilo + DeepSeek Flash,
  "Model default" plus low/medium/high. Both come from the D46 manifests and are never hard-coded per UI.

**Authorized.**
- One bounded real Kilo cancellation qualification.
- NEXUS Mobile development and local qualification. External network or firewall changes are presented for
  approval first.

**Registry.** `docs/product/MANDATES.md` plus verbatim texts in `docs/product/mandates/`, extracted from the session
record, and `docs/product/REQUIREMENTS.md` (master index with statuses). The "Universal AI Engineering Platform" and
"T3 Code research" originals were never received in this session's record. The owner's REC §6 summary governs
them; any further detail is listed as missing. The retention rule is permanent; CLAUDE.md points to it.

## D48 — Kilo ACP qualified for in-band cancellation and session recovery; adoption rules

The real, owner-authorized qualification (EVIDENCE 2026-12-05) shows:
- `kilo acp` `session/cancel` ends a turn in 0.3–0.4 s with `stopReason: cancelled`, during thinking and during a
  tool call.
- The session remains usable, and `session/load` in a new process resumes it with model, effort and history
  retained.
- The process exits by itself when stdin closes, and no partial files were left.

This resolves the open part of D27: Kilo has a reachable, graceful abort, over ACP.

Adoption, as roadmap U1, with rules:
1. An ACP worker adapter becomes the preferred Kilo path once it is implemented and passes the conformance tests.
   The Job Object stays as the bounded fallback when a cancel gets no `cancelled` reply or the process does not
   exit.
2. **ACP sessions start at effort `low`.** `kilo run` with no `--variant` uses DeepSeek's native `high`. The ACP
   adapter must therefore always set the resolved effort explicitly, `high` by default per REC §2. A session must
   never start at `low` silently.
3. ACP effort tokens are `low/high/max`, not `--variant`'s `low/medium/high`. The manifest keeps both sets per
   mechanism; no translation.
4. Cancellation states keep separate the local end (harness `stopReason`) and the unconfirmed remote stop or
   billing.

## D49 — Command provenance (roadmap F4; NEXUS Mobile prerequisite)

Every owner command carries an issuer: `desktop` (the loopback API, whose token only the desktop holds), `cli`
(`orch command`), or `device:<id>`. The last is reserved for the future remote gateway, which sets it server-side
from the authenticated device. The issuer is never read from a request body.
- A command id is bound to its issuer. Resubmitting it from the same issuer with the same payload is idempotent.
  Resubmitting it from a different issuer is a conflict (409/StoreError), like a different payload (D35), so no
  device can claim or replay another issuer's command.
- `command.state` audit events carry `issued_by` in the payload and as `actor_id`.
- Payload equality stays exact (canonical JSON), which is stronger than a hash.

## D50 — Owner execution controls: set_execution command and execution read endpoint (roadmap W2 backend)

- **Command.** `set_execution {role: principal|worker, control: reasoning_effort, value?}` stores a project-level
  override in `<state>/config.json` `execution.<role>`.
  - **Validation:** a value is checked against the role's harness manifest for its configured model before anything
    is stored. An undeclared value is `rejected` with the supported list, never translated.
  - **Model default:** an omitted value removes the override, so no flag is passed and the harness default
    applies. That is the owner-approved default (REC §2).
  - **When it takes effect:** for the principal, from its next activation, with the session preserved (`--resume`
    plus `--effort` each activation). For workers, at the next dispatch; running work keeps the configuration frozen
    at its dispatch (D46).
- **Endpoint.** `GET /v1/projects/{id}/execution` returns per role:
  - the harness and its tested version, and the configured model
  - the declared options as exact tokens, the documented model default, and per-value warnings
  - the current override with its origin
  - scope, mid-session rule and confirmation level
  - the last applied record from a real `run.ended`

  It never presents a confirmed effective value; neither harness reports one.

## D51 — Measured contrast gate; CSS is now actually scanned by tests

- **Found.** Vitest stubs CSS by default, so every `*.css?raw` import was an empty string in tests (verified: 14 CSS
  files, 0 bytes each). V01 ("no colour literals outside tokens.css") had therefore only ever checked TS/TSX.
  Fixed with `test.css: true` in `vite.config.ts`. V01 now scans all CSS files, and still passes.
- **New gate** `src/design/contrast.test.ts`. WCAG contrast is computed from `tokens.css` for both themes, on
  canvas, panel, raised, overlay and sidebar surfaces:
  - body text (strong, normal, muted): at least 4.5:1
  - accent/state colours and the brand ink: at least 3:1
  - the faint tier: at least 3:1
  - text on brand fills: at least 4.5:1
- **Result.** Everything passed except the faint tier, at 2.82–2.94. Adjusted the faint tier only, keeping it below
  the muted tier: dark `#5c677b` → `#66718a` (minimum 3.29), light `#8a93a3` → `#7f8898` (minimum 3.30).

## D52 — NEXUS Mobile remote gateway R1 (loopback; threat model applied)

`src/command_center/gateway.py` is a separate process, `dcc remote serve`, bound to 127.0.0.1. It has its own route
table over the API read model, used in-process. It never proxies the local API, and the local API token never leaves
the Rust shell. It is **off by default**: `enabled: false` returns 503 everywhere, so the kill switch is the same
flag.

- **Pairing.**
  - The owner runs `dcc remote pair --name --project …`, which creates a one-time secret (5 minutes, single use,
    stored only as SHA-256) and a 6-digit confirmation code.
  - The device redeems the secret and receives its own 256-bit device key, plus the code to show.
  - The device stays **pending** until the owner confirms the matching code on the workstation
    (`dcc remote confirm`).
  - Revocation destroys the key.
- **Device keys at rest** are encrypted with Windows DPAPI for the current user.
- **Every request is signed** with HMAC-SHA256 over method, path and query, timestamp, nonce and the body's SHA-256.
  - Clock window 60 s, single-use nonces, 120 requests per minute per device.
  - Unexpected Host → 421. Refusals never say which check failed.
- **Scope.**
  - A device sees and acts on only its paired projects.
  - Command ids must be prefixed with the device id, and every command is issued as `device:<id>` (D49), never
    chosen by the client.
- **Tiers.**
  - *Emergency* (emergency stop, pause, drain, stop, cancel task/principal): a valid device only, with no added
    friction (mandate B9).
  - *Standard* (resume, messages and missions, priority, task state, `set_execution`): needs `confirmed: true` from
    the client's confirmation sheet, otherwise 428.
  - *Restricted* (approve/expenditure, new session): refused remotely until passkey step-up exists (R5).
  - Anything else → 400.
- **Audit.** `<data root>/remote/audit.jsonl` records every decision, with no secrets and no message text.

R1 uses symmetric HMAC device keys (stdlib) where the research proposed asymmetric device keys. That is accepted for
the loopback phase; passkey/asymmetric step-up is revisited in R5, before any restricted-tier command is allowed.
The network path (R3: Tailscale or equivalent; admin and plan decisions) stays out of scope until the owner approves
it. Tests: `tests/test_gateway.py` (positive path plus disabled, pending, wrong code, reused and expired secret,
forged signature, replay, stale clock, wrong key, wrong host, scope, tiers, command-id/issuer spoofing, revocation,
audit hygiene).

## D53 — NEXUS Goals: a goal tree over the existing lifecycle (mandate GOALS; research docs/research/goals/)

**Decision: Option B.** No second orchestrator.
- **Data model.** Schema v4 adds:
  - `goals`: hierarchy project → mission → worker → task, with outcome, scope, constraints, iteration policy,
    blocked-stop condition, responsible agent, limits and version.
  - `goal_criteria`, `goal_dependencies`, `goal_continuations`.
  - Tasks carry `goal_id`; `events.mission_id` is finally populated.
- **Continuation.**
  - Missions no longer stop silently: a `goal_continue` trigger wakes the principal through the existing lease and
    tick, only when nothing is in flight, no other trigger is pending, a cooldown has passed, limits remain and
    there is store evidence of progress since the last continuation.
  - A goal goes `blocked`, and the owner is notified, after 3 continuations without progress, on repeated failure
    signatures or repeated task specs, or when the NEEDS_FIX cycles exceed their cap.
- **Completion** is decided by the supervisor from evidence, never from a claim:
  - task MERGED plus ancestry on the base;
  - allow-listed verification commands run in a Job Object;
  - artifact hashes;
  - owner review where required.

  Evidence goes stale when the base moves. A native Codex "complete" counts as a worker claim (WORKER_DONE) only.
- **Limits.** Continuations, activations, worker runs, tokens, wall hours and deadline are measured from store
  events. At a limit, continuation and dispatch stop and running work is not cancelled. Only the owner raises a
  limit.
- **Never.** Goals never change effort, model, provider or billing (REC §2, GL8).
- **Codex adapter (later, needs billing authorization).** Codex's native goal owns turn continuation inside one
  NEXUS run. NEXUS keeps cross-run continuation, criteria, limits and completion.
- **Delivery in slices.**
  - B-1: store v4, goal commands and API, evidence gate for MERGED criteria.
  - B-2: the continuation trigger and its guards.
  - B-3: desktop/mobile Goal mode, plus notifications through the attention model.

### D53 G1 delivered (2026-12-05)

- **Store schema v4:** `goals`, `goal_criteria`, `goal_dependencies`, `goal_continuations`, with an explicit
  transition table (`active ⇄ paused`, `active → blocked → active`, `→ complete` only by the gate,
  `complete → active` when evidence fails, `cancelled` final). Edits carry optimistic versions.
- **Commands:** `goal_create` (at least one criterion is required; criterion specs validated, unknown limits
  refused), `goal_pause|resume|cancel|edit|review`. There is no command that completes a goal.
- **Evidence gate:** `orch.evaluate_goals`, every tick, single writer.
  - `task_merged` requires registry MERGED **and** `git merge-base --is-ancestor` in the integration checkout.
  - It goes `stale` when that stops holding, and the goal reopens.
  - `owner_review` is satisfied only by the owner's review command.
  - `verify_command` and `artifact` stay pending until G2.
  - A parent completes only when its own criteria are satisfied and every child is complete or cancelled.
  - Every criterion change and completion is a contract event with its evidence.
- **Read API:** `GET /v1/projects/{id}/goals`; the gateway route matches.
- **Remote tiers:** `goal_pause|resume|review` are *standard* (confirmed). `goal_create|edit|cancel` are
  *restricted* until passkey step-up (R5), because they commit future work and potential expenditure.
- **Rollout constraint:** a v4 API refuses command submission for a project whose store is still v3 ("start the
  supervisor"). After promotion, each project's supervisor must be restarted (it migrates) before the desktop sends
  commands to it.

## D54 — Harness attribution by executable file name, never by path (found while reviewing R2A)

`profiles.harness_id` (D46) and `orch.worker_provider` matched "claude"/"kilo" anywhere in the command line. A
checkout under `...\Temp\claude\...` therefore made the stub worker look like Claude Code: the unsupported-profile
test passed for a value that should have been refused. The dcc-auto principal correctly paused dispatch on the
resulting test failures while merging R2A. Both now use the executable's file name; for an interpreter (`python`,
`node`, …) they use the script's file name. Directory names never affect attribution. The test covers paths
containing both words.

## D55 — Integrated tasks stay reviewable (found in the W1 native pass)

The W1 diff inspector showed "No changes against base" for every merged task, which is correct for
`base...branch`, but it made integrated work unreviewable afterwards. When that range is empty,
`GET /tasks/{task}/diff` now locates the merge commit that brought the branch in
(`rev-list --merges --ancestry-path --reverse branch..base`). It returns that merge's diff (`merge^1..merge`) and the
branch commits it brought in, with `integrated: {merge, subject}`. The view labels the diff "Integrated in <merge>".
Refs still come from the registry only, and the merge id is checked as a 40-hex sha before use.

### D53 G2a delivered — artifact criteria (2026-12-05)

An `artifact` criterion is satisfied only when the file exists on the base branch head (read with `git show`;
uncommitted files are not evidence), with the expected SHA-256 when one is given. It goes stale, and the goal
reopens, when the committed content changes. **G2b (`verify_command`) is deliberately deferred:** running a test
command inside the supervisor tick would block scheduling, so it needs an asynchronous runner in the task's Job
Object. Until then such criteria stay `pending`, never satisfied.

### D53 G3 delivered — guarded continuation (2026-12-05; off by default)

`goal_continuation` (default **false**), `goal_continue_cooldown_s` 900, `goal_max_continuations` 10 and
`goal_no_progress_limit` 3. When enabled, the supervisor's `maybe_continue_goals` emits a `goal_continue` trigger for
at most one active project/mission goal per tick. All of these must hold:
- the goal has unmet criteria, and its dependencies are complete;
- auto-activation is on, the lease is free, and nothing is paused or on auth hold;
- no other trigger is pending, and no task is RUNNING, READY, RETRY_WAIT, WORKER_DONE or CONTINUE;
- the cooldown has passed and the limit is not reached.

The trigger wakes the existing principal through the normal path, so there is no second orchestrator. The "progress
marker" is the newest task transition, dispatch, criterion, merge or test receipt. Once the configured number of
consecutive continuations sees no new marker, or the limit is reached, the goal is marked `blocked` with the reason
and a `goal_blocked` event is emitted for the owner.

**Found by test before release:** `goal_continue` must be acknowledged at delivery, like `owner_instruction` (D37).
Otherwise the principal is re-activated on every tick, bounded only by the daily activation limit. Tests assert
exactly one activation per continuation.

### D53 G2b delivered — scoped, authorized, cancellable, bounded verification commands (2026-12-05)

- **Authorized scope.** `goal_verifications` (default `{}`) is the **owner's** allow-list:
  `{name: {argv: [...], timeout_s: 1..14400, max_output_kb}}`. Each entry is an argument list with no shell. A goal
  criterion can only *name* an entry; anything else in its spec, such as a smuggled `argv`, is ignored. An unlisted
  name fails with the reason.
- **Execution.** A detached runner (`orch _runverify`) runs the command in the integration checkout, inside a
  NEXUS-owned Job Object (the D34 mechanism), with stdin closed and output captured to `<state>/verify/`. It never
  runs inside the scheduling tick. One verification runs at a time per project.
- **Bounds and cancellation.**
  - The timeout terminates the owned job.
  - `goal_pause` and `goal_cancel` write `verify/CANCEL-<criterion>`, and the runner terminates its owned job.
  - A lost runner (pid and start time no longer alive) is recorded, never assumed successful.
  - Only the owned job is ever terminated.
- **Evidence.**
  - Satisfied only on exit 0 *and* an unchanged base head during the run, which must also be the current head.
  - The base head moving during a run invalidates the result.
  - The base head moving afterwards makes the criterion stale, reopens the goal, and re-runs the check.
  - The output tail (at most 4,000 characters) is stored as untrusted evidence.

## D56 — Gateway robustness and the Tailscale Serve host (DEC2 §1)

- **Read race.** `RemoteState.load()` treated any read error as "no state". On Windows, a read concurrent with
  `os.replace` can fail briefly, so a paired device looked unknown and got 401: an intermittent full-suite failure.
- **Fix.** A missing file means defaults (remote access off). Transient read errors and `PermissionError` on replace
  are retried, and persistent unreadability fails closed with an error. Temporary files are per thread.
- **Tailscale Serve.** It forwards the original Host (`<device>.<tailnet>.ts.net`). `dcc remote serve --host <name>`
  (repeatable, validated) adds it to the allowed hosts. Without it such requests stay 421. Serve also needs a fixed
  `--port`.
- **Research.** docs/research/mobile/tailscale-personal-setup.md: Personal plan facts, the owner action list, the
  access-policy JSON, and rollback.

## D57 — Permanent policies POL1 and POL2 (free/open-source first; research-first; supply-chain verification)

These apply to all NEXUS work, current and future:

1. **Research first.** Before any substantial capability, research existing solutions: libraries, protocols,
   open-source projects and standards. Use DeepSeek workers or research agents in parallel, verify their findings
   independently, and let decisions follow from the research.
2. **Free and open-source first.** In order of preference: FOSS, open standards, existing entitlements, free tiers,
   local-first and self-hosted. Paid options only with a demonstrated material advantage, and only with existing
   authorization or explicit owner approval. Trials, restricted free tiers and hidden infrastructure costs are
   distinguished from genuinely free solutions. No expenditure is presented to the owner before this research.
3. **Repository authenticity.** Verify the authoritative project, its official site and maintainer, its history and
   forks, releases and tags, maintenance, advisories, dependencies and install scripts, licence, quality and tests.
   Stars, forks and downloads are never proof. Third-party content is untrusted, and install scripts are never run
   blindly.
4. **Reuse decision.** For each candidate: use directly / adapt licensed code / adopt pattern / implement
   independently / reject. Prefer minimal integrations, pin versions or revisions, keep provenance and notices
   (docs/product/PROVENANCE.md), and review supply-chain risk.

How this is applied in practice:
- New dependencies require a provenance entry with the verified upstream, the revision and the licence.
- Research briefs require exact revisions and verified-source/claim labels, as since RESEARCH_BRIEF.md.
- Owner action lists separate free paths from billed ones.

## D58 — Native visual feedback, W3 (capture scope, image store, structured feedback to the principal)

Mandates DEC2 §4 ("native Windows visual feedback workflow … genuinely operational") and REF/RES (W3 in the roadmap).

- **Capture scope.** The rule lives in `capture.scoped_windows`, not in the callers. A window can be captured only if:
  - it is a visible top-level window of an allowed app class (`native.app_window_classes`);
  - it belongs to a process in the PID tree of a live instance launched by this project's native lane
    (`<state>/native/*.json`, pid and process start time both matching, D34).
  Never the desktop, another application, a window found by title, or a closed instance. Captures run in the
  supervisor, the single writer (D35), through the owner command `visual_capture {instance?, task?, label?}`.
- **Grab.** `PrintWindow(PW_RENDERFULLCONTENT)` with a thread-only per-monitor-v2 DPI context, so pixels are
  physical. The image is cropped to the DWM extended frame. Minimized windows and blank results (locked workstation,
  secure desktop) are refused, and nothing is stored. Stdlib PNG only; no new dependency (POL1/POL2).
- **Store.** `<state>/visual/<V-id>.png` and `.json` metadata:
  - package, instance pid, task, size, sha256 and label;
  - the window title, labelled untrusted;
  - the source revision, only when attributable: the HEAD of the launching task's worktree, otherwise `null`. The
    native qualification showed that using the main checkout's HEAD would be a guess.
  Bounded by `visual_max_mb` (default 2048). The local API reads it: `GET /visual` and
  `GET /visual/{id}/image?file=`, which serves only the original and the annotated files recorded in that capture's
  metadata, as a data URL.
- **Feedback.** `visual_feedback {capture, annotations[1..30], note?, task?, compare_to?}`:
  - annotations are box, arrow or note, normalized 0..1, with text up to 1000 characters; anything else is refused;
  - the supervisor renders a numbered annotated PNG next to the original, which is never modified;
  - it delivers one structured owner message through the normal path (D35/D36) containing the image paths, the
    provenance, a before image when `compare_to` is given, a numbered list in original-pixel coordinates, and the
    statement that this is pixels only with no element identity claimed.
  The principal opens the PNGs with its file tool; the state directory is already one of its `--add-dir` entries
  (D19).
- **Acceptance.** `visual_review {capture, decision accept|reject, note?}` is recorded on the capture, with the
  event `visual.review`. New event kinds: `visual.captured`, `visual.feedback`, `visual.review` (additive).
- **Not in v1.**
  - Importing screenshots from outside NEXUS: needs a file the owner picks in the desktop app; planned as a Tauri
    command that copies only that file.
  - The gateway/mobile route for images (R2 follow-up). Visual commands stay off the remote tiers until then.
  - Element inspection (WS6/V1).
- **Split.** Owned by the principal: capture, scope, store, API, commands, and the frontend contract
  (`VisualCapture`, `VisualImage`, `VisualAnnotation`, `Bridge.visualCaptures` / `visualImage`). Delegated to
  DeepSeek workers: the annotation canvas and the visual workspace.

## D59 — Workstation independence, network-provider independence, multi-host path (mandate HOST)

The owner develops and operates NEXUS on more than one Windows computer. The current one is organisation-managed.
NEXUS is therefore designed for any Windows computer. The managed workstation's limits are respected but never built
into the product.

1. **Portability audit (2026-12-05).**
   - No user name, organisation or absolute path in product code.
   - The data root is already `DCC_DATA_ROOT`, else `%USERPROFILE%\.dcc`, in both Python and Rust.
   - Gaps found: harness discovery was hardcoded to two editor-extension folders (Kilo) and one folder (Claude); local
     runtimes were not discovered at all; there was no host identity or resource profile.
2. **Data-driven discovery** (`config/discovery.json`, `host.py`).
   - Tools are found from `PATH` plus `%VAR%`-relative patterns expanded on the current computer. Covered:
     - Kilo in the VS Code, Insiders, Cursor, Windsurf, VSCodium and Trae extension folders;
     - Claude, Codex, Gemini, opencode, Ollama, LM Studio `lms` and git.
   - The owner's `<data root>/config.json` `"discovery"` entries are searched first.
   - Only real `.exe` files are auto-selected. Script shims are reported, never launched, because of `.cmd` argument
     quoting hazards.
   - `dcc project init` uses the same rules.
   - Shipped patterns must start with an environment variable (enforced by a test).
3. **Host identity.**
   - `<data root>/host.json` holds `host_id` (`h-` + 20 random hex, created once and never derived from the machine,
     user or hardware), an owner-editable display name and a resource policy (worker cap, local-inference RAM/VRAM
     caps, local inference allowed).
   - An invalid id stops with an error; it is never silently regenerated, because that would orphan every pairing.
   - `dcc host show|discover` writes `host-profile.json` (hardware, tools found, versions, loopback runtime status).
   - The probes are read-only: `--version`, and GET to loopback runtime endpoints only. A non-loopback URL is refused
     by code and by tests.
   - The API health check and the gateway pairing and projects responses carry `{host_id, name}`, so a device knows
     which host it paired with.
   - Host files are never synchronized (C12); a second computer creates its own.
4. **Network-provider independence.**
   - The gateway's contract with any network front is a loopback port plus an allow-list of Host names (D56).
   - Any front that terminates TLS on a private network and forwards to that port can be used, so the provider is a
     per-host configuration, not a dependency: Tailscale Serve (the first candidate, for personal non-commercial use
     subject to verified eligibility), or NetBird or WireGuard with a local reverse proxy (FOSS alternatives in
     network-options-comparison.md).
   - On the managed workstation: no networking software, firewall or VPN change, and no remote access without the
     owner's and the organisation's authorization.
   - Remote mobile qualification (R3–R5, B12) may run on the owner's personal computer. It no longer blocks other
     work. Local mobile development and loopback qualification continue here.
5. **Multi-host.** Designed now and implemented by roadmap priority. Stage 1 is shipped: host identity and its
   exposure to paired devices. The full design (identity keys and pinning, PWA origin strategy, host selection,
   per-host credentials and policies) follows the prior-art research in
   docs/research/mobile/multi-host-prior-art.md. These hard rules apply already:
   - each host authorizes its devices independently;
   - project, credential and source isolation per host;
   - no cross-host synchronization.

### D59 §5 — multi-host design (decided from docs/research/mobile/multi-host-prior-art.md)

- **One installed app per host origin.** The research's central finding: browser storage is per origin. Each host
  serves NEXUS Mobile at its own origin. The served manifest gets a per-host `id` (`/app/?host=<host_id>`) and the
  host's display name, so a phone can install the work host's app and the personal host's app side by side. Each
  app keeps its own non-extractable device key. A single "hub" origin is rejected: it would need CORS on every
  gateway, run into browser local-network permissions, and give one origin authority over every host's keys.
  Implemented.
- **Host identity, stage 1: proven possession.**
  - Pairing returns `host_id` plus `host_proof = HMAC(pairing secret, "nexus-host-proof/1
host
device")`. Only
    the host that displayed the one-time secret can compute it. Without a valid proof the phone stores nothing.
  - Every authenticated response carries `X-Nexus-Host` and
    `X-Nexus-Response-Signature = HMAC(device key, "nexus-response/1
host
request nonce
status
sha256(body)")`.
    The phone uses a successful response only if it verifies: the right host, signed for this request (no replayed
    answers), with an untouched body. A failed check never un-pairs the device, so an impostor cannot force
    re-pairing.
  - Pairings made before this change re-pair once.
  - Shared Python/TypeScript test vectors pin the byte format.
  - Implemented.
- **Stage 2 (planned).** A per-host asymmetric identity key (DPAPI-protected) whose hash is the host id, pinned by
  the phone, Syncthing/SSH style. A changed identity is a hard failure that requires re-pairing from that host's
  desktop. Open: P-256 vs Ed25519 (iOS support to verify on a real device).
- **Discovery stays manual** (QR code or typed address per host). Tailnet listing would need provider credentials
  and break provider independence; announcement leaks host ids.
- **Never crosses hosts:** device keys, pairing secrets, projects, source, conversations, provider credentials,
  model and resource configuration, audit logs, push subscriptions, command state. Hosts never talk to or vouch for
  each other. No relay, no account.
- **Open (owner, real devices):** whether a phone can reach the work and personal hosts at the same time over two
  different private networks; iOS behaviour when one host's app opens the other's link.

## D60 — G4: Chat, Plan and Goal modes; goal inspector; mobile goal controls; goal notifications

Mandates GOALS and DEC2 §4 ("evidence-backed Goals mode … genuinely operational").

- **Chat** sends `owner_message` with mode `message`: the principal answers directly.
- **Plan** sends `owner_message` with mode `plan` (new). The principal receives an explicit plan-only instruction:
  - it returns tasks with write scopes, dependencies, risks, verification and the goal criteria it would use;
  - it must not add, dispatch or modify tasks or change code.
  The owner approves with one action that sends a `mission` referencing the plan's message id.
  Honest limit: plan-only is an instruction to the principal. The supervisor does not block a principal that
  dispatches anyway. If that is ever observed it is a defect to report, and enforcing it (a supervisor-side hold on
  task additions during a plan activation) is the follow-up.
- **Goal**:
  - `goal_create` with evidence criteria (task_merged / artifact / verify_command / owner_review); completion stays
    with the supervisor's evidence gate (D53);
  - then a `mission` asking the principal to work toward the goal id;
  - continuation (G3) stays off unless the owner enables `goal_continuation`;
  - no effort, model, provider or spending change.
- **Contract (principal-owned):** `Goal`, `GoalCriterion`, `CriterionSpec`, `GoalsInfo`, `OwnerMessageMode`, the
  goal command kinds, and `Bridge.goals` (Tauri + Fake). Gateway tiers are unchanged: pause/resume/review are
  standard (confirmation required); create/edit/cancel are restricted (desktop only).
- **Delegated:** the mode switcher, goal inspector and notifications on the desktop; goal controls on mobile.

## D61 — Local-model workers (U2): verified local route, NEXUS-owned Kilo config, resource guard

Mandates DEC2 §2 and HOST ("local model qualification; LM Studio and Ollama integrations").

- **Worker model ids.** `ollama/<model>` or `lmstudio/<model>` (per project, or per task via `model`). The same Kilo
  harness, Job Object, normalizer and ACP cancel are used as for cloud workers.
- **No silent cloud fallback.**
  - At dispatch the supervisor writes `<state>/kilo/<provider>-<hash>.json`, which defines only that provider (loopback
    OpenAI-compatible base URL, the model with `tool_call` and `limit.context`/`limit.output`) and sets
    `enabled_providers` to it.
  - The worker gets the file as `KILO_CONFIG`. Verified on 2026-12-05 with `kilo debug config` (Kilo 7.8.40): the
    variable is honoured (`OPENCODE_CONFIG` is not), and the user's global Kilo configuration is untouched.
- **Route check before dispatch** (`localroute.gate`). The task waits in READY with a recorded reason
  (`local_route_wait`, task history) unless all of these hold:
  - local inference is allowed by the host policy (`host.json`, D59);
  - fewer than `local_max_workers` (default 1) local runs are active;
  - at least `local_min_free_ram_gb` (default 4) of RAM is free;
  - the runtime answers on loopback and lists the model.
  Endpoints must be loopback (code and tests). NEXUS never starts, pulls or installs anything here.
- **Context honesty.** `limit.context` (default 32768) is what Kilo is told. Ollama's served context is decided by
  the server (`OLLAMA_CONTEXT_LENGTH`; the default is 4k below 24 GiB VRAM), so it is recorded as configured, not
  confirmed. Running a real local qualification needs the server started with an adequate context.


## D62 — Team Builder (W5) and Connections (UN6): authorized-route model choice, capacity, host view

- **`set_model {role, model}`** (owner command; restricted remotely).
  - The principal stays on the Claude subscription route: Claude aliases or `claude-*` ids only (D25).
  - A worker model must use a provider in `allowed_worker_providers`, which defaults to deepseek, ollama and
    lmstudio. Local providers never bill. Adding a billed provider to that list is itself the owner's billing
    authorization (D14).
  - An existing effort override must stay valid for the new model; it is never translated (D46).
  - Effort is not changed, so the REC §2 defaults hold.
  - The new model applies to work dispatched from now on. A local worker model still waits for its verified route
    (D61).
- **`set_capacity {max_workers 1..16, local_max_workers 0..4}`** (restricted remotely).
- **`GET /v1/host`** returns identity plus the last discovered profile. The desktop's "Rediscover" runs
  `dcc host discover` through the launcher (Tauri `dcc_control host_discover`): read-only probes.
- **Contract (principal-owned):** `HostInfo`/`HostProfile`/`HostTool`, `Bridge.host`, `ControlAction`
  (+`host_discover`), and the `set_model`/`set_capacity` kinds.
- **Delegated:** the Connections and Team Builder views (mission W5).
- **Not in v1:**
  - editing the host resource policy from the UI (needs a host-level write path);
  - a usage view of tokens and cost, which waits until runs report tokens consistently.

### D59 §5 stage 2 — host identity key (implemented 2026-12-05)

- **Key.** Each host has an ES256 (P-256) identity key generated with Windows CNG through ctypes (`hostkey.py`; no
  new dependency, POL1/POL2). The private key blob is stored only DPAPI-protected (user scope) in `host.json`. The
  public key is published as a raw uncompressed point, with `key_id = "hk-" + sha256[:20]`. Signatures are IEEE P1363
  (r‖s), which is what WebCrypto verifies natively; there is no library on the phone either.
- **Pairing.** The reply adds `host_key` and `host_key_signature` over
  `nexus-host-key/1
host
device
host_proof
key_id`. This binds the key to the proof that this host issued the
  one-time secret. The phone verifies the key id and the signature, then pins the key.
- **Changed identity.** If a later pairing at the same origin presents a different key, the phone refuses it
  (`host_changed`) and stores nothing. Because the secret is single-use, the verified new pairing travels with the
  error and is saved only through an explicit "Forget the old host and use this one".
- **On demand.** `GET /r/v1/host` adds `key_check`, a signature over a fresh request nonce. The phone checks it on
  confirmation (`verifyHostKey`).
- **Tests.** Gateway 12 (legitimate verification, tampered message, foreign key, private material never sent) and
  mobile 95, including a cross-language vector: a CNG signature verified by WebCrypto.
- **Still open (real devices):** P-256 verify in iOS WebKit is a long-standing WebCrypto feature, but it has not yet
  been observed on the owner's phone.

## D63 — Answers to the dcc-auto principal's open engineering questions (owner-decisions #7, #8, #9)

Decided by the NEXUS principal under the owner's delegation of technical judgment (HOST mandate: "Exercise
independent technical judgment").

- **#7 — a phone must not drop its pairing over a refusal that is not a revocation.**
  - The transient-read cause was already fixed (D56: retries, fail closed).
  - Gateway: rate limiting now answers `429` with `Retry-After: 30`, and clock skew answers `401 {"error": "clock",
    "server_time_ms"}`. Device, signature and replay failures stay an undisclosed `401 not authorized`.
  - Client: `rate_limited` and `clock` keep the pairing. Any other 401 for an active device is confirmed with one
    fresh signed request, and the pairing is cleared only if that request is also refused for the credential.
  - Tests: gateway 13 (clock body, 429, the device stays active and recovers), mobile 98 (transient 401 kept, real
    revocation cleared, 429 and clock kept).
- **#8 — section shortcuts beyond nine.** Alt+1…9 stays for the first nine sections. Settings gets Ctrl+, (the
  common convention). The shortcut list shows only shortcuts that work. Implemented after W5C merges, because W5C
  edits App.tsx.
- **#9 — load-sensitive desktop tests.** Approved and done by the NEXUS principal (test-only): both tests have an
  explicit 30 s budget. One of them had slipped a failure into commit c1e0e89; fixed in 6bcacd5.

## D64 — Dynamic local model discovery and controlled qualification (owner mandate INK)

- **Discovery** (`localmodels.py`, part of `dcc host discover` and `GET /v1/host` as `local_models`). Every runtime is
  asked what it has on this computer; no model list is hardcoded.
  - LM Studio through `lms ls/ps --json`: architecture, parameters, quantization, size, vision, tool-use training,
    maximum context, loaded or not.
  - Ollama through its manifests and config on disk, or its API: family, size, quantization, and a `.Tools` template
    meaning it can tool-call. Embedding models are excluded.
  - Each record has a memory estimate (labelled as an estimate), `fits_now` against the RAM free now, and the
    host-specific qualification (`<data root>/models/qualifications.json`: qualified / not_qualified / untested,
    with evidence).
  - Future runtimes add one discoverer.
- **Owner protection.**
  - An LM Studio worker model must already be loaded. NEXUS never cold-loads a model on its own: LM Studio would load
    it on demand and could starve a model the owner is using (`local_allow_load` is an owner opt-in).
  - The LM Studio port is discovered with `lms server status --json`; the owner's server runs on 1235, not the
    default 1234.
  - The qualification harness refuses when any model is loaded by anyone else, the candidate included. It loads only
    when the model fits in free RAM, with a TTL so LM Studio unloads it itself if the probe dies. It aborts if another
    model appears mid-run, and it unloads or stops only what it loaded or started.
- **First harness run (found and fixed).** The owner had Inkling 2 Mini loaded and busy in Bionic (77k context). The
  harness accepted that load as usable. It sent nothing — its task waited because LM Studio was not on 1234 — and it
  was stopped at once. No process remained and nothing was loaded or unloaded by NEXUS. The rules above are the fix.
- **Qualification** (`docs/operations/probes/qualify_local_model.py <worker model>`), for any discovered model:
  1. a planted bug to investigate and fix, plus a function and a test; tests run and committed; handback;
  2. a supervisor correction (CONTINUE) leading to a second handback;
  3. cancellation of a running worker through the owned Job Object.
  Plus: the observed model is the local one, tool calls are recorded, only the local provider is enabled, and the
  tests pass when re-run independently. The result is recorded per host.
- **Selectable** in Team Builder through `set_model` with `lmstudio/<key>` or `ollama/<name>` (D62). A model is shown
  as recommended only once it is qualified on this host.
- **Inkling 2 Mini facts** (docs/research/local-models/inkling-2-mini.md, verified):
  - genuine Thinking Machines Lab repository, Apache 2.0;
  - 26.4B mixture-of-experts with 3.4B active; tool calling with a custom template (LM Studio ≥0.4.29 / Bionic 1.2.3
    parse it; the installed LM Studio app is 0.4.21);
  - vision through the mmproj file; reasoning effort none…max through a template variable;
  - up to 1M context; the local Q4_K_M sha256 matches Hugging Face; one shared file serves Bionic and LM Studio, so
    there is no duplicate download.
  - Qwen3 4B is recorded as not_qualified on this host (D61 evidence).

## D65 — Scalable local AI architecture (owner mandate LAI; supersedes INK's pending qualification)

**Committed product position:**
- Powerful local AI is a committed NEXUS capability.
- Local model performance on this workstation is not a release gate. This workstation stays cloud-first: the
  default Claude Code + Opus 5.5 Medium principal and Kilo + DeepSeek Flash High workers are unchanged.
- Stronger hosts may run hybrid or fully local teams.
- Hardware limits are host facts, never product restrictions.

**Inkling.**
- The owner deleted it as too resource-intensive for this workstation. It was never coding-qualified or failed.
- The watcher had already ended at 14:38: an `lms ps` call timed out during the LM Studio update. It never started a
  run. No process remains.
- Research and compatibility evidence are retained. It is not to be re-downloaded here.

**LM Studio verified (2026-12-05):**
- LM Studio 0.4.30 (≥ 0.4.29, the Inkling tool-call parser) and Bionic 1.2.5.
- Selected engine: llama.cpp CPU AVX2 2.86.0. CUDA and Vulkan llama.cpp engines are installed but unverified here
  (no NVIDIA GPU; Intel graphics only).
- Server on port 1235.

**Qwen3 4B root cause (LAI §8): infrastructure, not the model.**
- From the retained Ollama server log, not worker transcripts: Kilo's first request was 21,003 tokens (its system
  prompt plus tool schemas). The CPU prefilled about 8,192 tokens per 5 minutes (~27 tok/s).
- Every request ended at exactly 5 minutes (HTTP 500 at 5m0s). Each retry reused the cache and progressed further:
  8,192 → 13,312 → 17,408 → 20,480 tokens. The run's 25-minute limit ended before the first token was generated.
- Verified locally against a fake OpenAI-compatible server that delays its response: Kilo honours
  `provider.options.timeout` (4 s gave 13 retries and no reply; 30 s gave one request and the reply). So the 5
  minutes was the harness's request timeout.
- **Fix:** NEXUS-owned local Kilo configs set `options.timeout = local_request_timeout_ms` (default 60 min).
- Qwen3 4B is reclassified **resource_constrained** on this host (`untested_resource_limited`); its coding ability
  was never evaluated.

**Architecture:**
1. **Runtimes vs harnesses.**
   - Runtimes: LM Studio, Ollama, and direct llama.cpp (`llamacpp/<model>` provider; `llama-server` standalone or
     the build bundled with LM Studio or Ollama).
   - Bionic: only where an external agent-control interface exists; none is documented.
   - Harnesses are separate adapters (Kilo today). Lighter harnesses are a research item, because Kilo's 21k-token
     first prompt dominates CPU runs.
2. **Hardware discovery.** CPU identity and AVX/AVX2/AVX-512 features; RAM total and free; GPUs with 64-bit driver
   memory from the registry (integrated carve-out labelled as such); live NVIDIA memory and utilisation via
   `nvidia-smi` when present; inference backends each runtime has installed, labelled "installed, not verified"
   until a run on this host uses them.
3. **Host-specific concurrency.** `host.json resources.local_inference.max_concurrent` overrides the project's
   `local_max_workers`. The default of 1 is conservative for an unconfigured host, not a product limit.
4. **Model states and keyed qualification.**
   - Each discovered model carries state flags: installed, loaded, loadable, tool_compatible,
     resource_constrained, untested, untested_resource_limited, qualification_failed, qualified.
   - Qualification statuses: qualified, failed, resource_constrained, untested.
   - Records carry their context (quantization, runtime, harness and version, profile; the host is implicit). A
     result for another quantization does not apply.
   - A resource-constrained model is never globally rejected.
5. **Safety (D64) retained.** Explicit ownership, own instance identifier, no cold loads, discovered endpoints,
   cleanup, TTL, abort on owner activity, no cloud fallback, visible reasons. A waiting qualification never blocks
   other work: it is a separate probe, not supervisor state.

## D66 — Supervisor-enforced Plan approval (LAI LA12; completes D60)

D60's Plan mode was instruction-level only. It is now enforced by the supervisor:
- A `plan` owner message opens a **plan hold** (`<state>/plan_holds.json`, event `plan_hold_opened`).
- While any hold is open, every task added in a dispatchable state is registered **HOLD** with `plan_hold=<message
  id>`, so it cannot be dispatched. Work dispatched earlier is unaffected.
- The principal cannot release held tasks: `orch set <task> READY|CONTINUE` is refused for a plan-held task.
- **Only the owner's `approve {scope: "plan:<message id>"}`** closes the hold and returns exactly that plan's held
  tasks to READY (event `plan_hold_released`). An unknown plan is rejected.
- The desktop's "Approve plan" now sends that approval, then the mission that tells the principal to execute.
- `approve` stays restricted remotely, so a plan cannot be approved from a phone in v1.
- The owner can still change a single task with `set_task_state`, which is an explicit owner override.
- Tests:
  - the hold is applied;
  - the principal's release is refused;
  - a held task is not dispatched over three ticks;
  - an unknown approval is rejected;
  - the owner's approval releases exactly the held task, which then dispatches and completes (the legitimate path,
    D26).

## D67 — Team configurations: cloud-first (default), hybrid, local-first (LAI §10)

Recorded in docs/architecture/TEAM_CONFIGURATIONS.md.
- Teams are roles: harness + model + runtime + execution profile + resource policy. No brand is architectural.
- Presets (cloud-first default; cloud-first plus a light local worker; hybrid with powerful local workers and a local
  reviewer; local-first with a local-only network policy) are sets of owner commands. They are never applied
  automatically and never change effort, provider or billing silently.
- A non-Claude principal needs:
  - exact session resume;
  - in-band interruption;
  - supervisor CLI tool access;
  - owner-message answers normalised to the event contract;
  - a model qualified for planning and review.
  The ACP adapter (U1) is the path, followed by a principal-level qualification recorded per host.
- The default (Claude Code + Opus 5.5 Medium; Kilo + DeepSeek Flash High) is unchanged.

## D68 — Lean Kilo agent for local runs (LAI §4; docs/research/harnesses/lighter-local-harnesses.md)

- **Why.** Kilo's ~21k-token first prompt dominates CPU inference (D65).
- **What.** NEXUS-owned local configs add a primary agent `nexus-worker`, selected by `default_agent` and by an
  explicit `--agent` on the worker command line:
  - a short system prompt;
  - `"*": "deny"`, so future tools stay out;
  - allowed: read, edit, glob, grep, list, bash.
- **Verified with `kilo debug agent` (Kilo 7.8.40):** the tools are exactly bash, read, glob, grep, edit and write;
  task, webfetch, todowrite, skill and the rest are disabled; `config check` reports no warnings.
- **Safety.** Per-agent rules come after the global ones and the last match wins, so the bash rules repeat the
  owner's global denies (winget, choco, msiexec, RunAs, `npm -g`, `.msi`) in object form. Tests cover the legitimate
  path (`python -m pytest`, `git commit`) and the denies.
- **Plugins.** `KILO_DISABLE_DEFAULT_PLUGINS=1` on local runs drops the optional plugins and keeps the
  content-free-guard (verified by research).
- **Opt-out.** `local_lean_agent: false`. Cloud workers are unchanged.
- **Expected effect:** about 3–5k tokens instead of 21k. This is an estimate until measured in a bounded local run.
- **Alternative harness.** Pi (earendil-works/pi, MIT) is the one alternative worth an adapter, and only if the
  measured Kilo prompt stays well above about 5k tokens. It has no permission layer, so the denies would move into
  NEXUS.

## D69 — Local qualification conclusion (owner mandate LQC)

- **Qwen3.5-4B Q4_K_M** (LM Studio, standard Kilo agent) is recorded on this host as **candidate**. This is a new
  qualification status, meaning "demonstrated in a controlled run, not every step passed": the coding assignment
  and cancellation passed; correction is incomplete.
- **The lean Kilo agent (D68) is opt-in** (`local_lean_agent: false` by default). It cut the first prompt by 69%,
  but the small model then failed the assignment.
- **The bounded comparison is closed.** This workstation stays cloud-first, and the defaults are unchanged.
- **Lightweight-harness research (LA13)** joins the universal harness roadmap (U1/U3). Pi and other open-source
  harnesses are to be studied at source level: execution loop, tool schemas, prompt construction, context
  management, permissions, cancellation, Windows. It is not release-blocking and does not replace Kilo or Claude Code.
- **Continuation order (LQC):**
  1. runtime promotion;
  2. Plan mode end to end;
  3. supervisor recovery;
  4. API recovery;
  5. visual checkpoint;
  6. multi-project concurrency and global cap;
  7. a real goal through the evidence gate;
  8. harness and workspace development;
  9. security and architecture review preparation.

## D70 — File and worktree inspection (WS5): read-only, through git

- `GET /v1/projects/{id}/tasks/{task}/tree?path=&ref=branch|base` and `.../file?path=&ref=branch|base`.
- Content is read from the task's **branch** (or its **base**, for before/after) with `git ls-tree` /
  `git show <ref>:<path>`, never from the filesystem. Escaping the repository is therefore impossible by
  construction.
- Refs come from the registry, never the request. Paths are validated: relative, no `..`, no drive or `:`.
- Files are bounded to 256 KiB, detected as binary or text, and returned as untrusted text. Only committed content is
  shown; uncommitted worktree changes are not, and the UI says so.
- Frontend contract: `TaskTree`, `TaskFile`, `TaskRef`, and `Bridge.taskTree` / `taskFile` (Tauri + Fake). The views
  are delegated (mission W6).
- Tests: tree listing, file text and binary handling, a base-ref miss, four escape attempts, and a ref injection
  refused.

## D71 — Lightweight harness: Pi adapter deferred; one bounded probe only with the owner's approval (LA13)

From the source study (docs/research/harnesses/lightweight-harness-source-study.md; Pi `earendil-works/pi` v1.8.0,
commit `867444aa`, MIT):
- **Pi's first prompt is about 1.3–1.6k tokens.** That is an estimate from source; Kilo is 21,054 standard and 6,631
  lean. Its prefix is cache-stable.
- **It suits a supervisor on Windows:** JSONL events, in-band abort, process-tree kill, session resume, and a
  relocatable configuration.
- **Its default prompt carries no testing, verifying or finishing discipline,** which is the D69 failure mode. NEXUS
  would have to supply a short worker prompt that restores it.
- **Gotchas that need adapter work:**
  - JSON mode exits 0 on errors or aborts, so the outcome must be read from `stopReason`;
  - no turn limit;
  - a 300 s HTTP idle default, the same pattern as D65;
  - compaction reserves 16k tokens, too much for 32k-context models;
  - no fallback for models without tool calls;
  - `models.json` can run commands, so NEXUS must write it itself.
- **No permission layer.** The denies would move into a NEXUS-owned extension (a `tool_call` hook) with D26 tests,
  alongside the Job Object, worktree and post-run diff checks.
- mini-swe-agent: patterns worth borrowing, unsuitable on Windows. No third harness was worth studying.

**Decision:** no adapter now.
- The next step is ONE bounded probe: the pinned Pi release binary with its SHA256SUMS verified, a NEXUS-owned config
  and guard, Qwen3.5-4B, and the D69 task.
- The probe installs third-party software, so it runs **only with the owner's explicit approval** (C2/POL2).
- Build the adapter if the probe passes coding and correction, or when a GPU host with a context-limited model is in
  use. Drop it if the probe fails like lean Kilo did and no GPU host is planned.
- Kilo and Claude Code stay the qualified integrations.

## D72 — Security and authority remediation (owner mandate SEC): register, threat model, batch 1

- **Records.** The independent review package (`docs/acceptance/SECURITY_ARCHITECTURE_REVIEW_PACKAGE.md`, `b9c4f9f`)
  is preserved unchanged.
  - The principal's validation of all findings G1–G20, plus new findings N1–N4, is in
    `docs/security/FINDINGS_REGISTER.md`.
  - The permanent threat model, separating enforced from cooperative boundaries and covering same-user Windows
    limits and deployment modes 0/1/2, is in `docs/security/THREAT_MODEL.md`.
  - Security evidence: `docs/security/EVIDENCE_SECURITY.md`.
- **Root cause.** All NEXUS processes and agents run as one Windows user with one unrestricted token. Agent-facing
  controls are therefore cooperative until agents run with a reduced token (track T1, in research) and owner authority
  is held where agents cannot read it (track T2).
- **Critical new finding N1.** The API bearer token is readable by agents, and every API command is recorded as
  `desktop`, so any agent can impersonate the owner.
- **Batch 1 (code), each classified honestly in the register:**
  - a: `<state>/config.json` cannot set owner-authority keys (`OWNER_AUTHORITY_KEYS`). This closes the cheapest G1
    path. **Not a boundary.**
  - b: agent issuers `principal`/`worker`; OWNER_ONLY kinds refused for agents at the CLI; `approve plan:` rejected
    at execution for agent issuers; `dcc remote` administration refused inside agents. The checks are
    environment-based, so they are **cooperative** (N3).
  - e: deny-by-default worker provider check at dispatch (G5).
  - f: gateway Content-Length guard (G6a).
  - g: parsed loopback validation in Python and Rust (G8).
  - h: verification timeout ends our own child when the job is not owned (G9).
  - i: API token compared as bytes (G10c).
- **Tests.** 15 adversarial regression tests (`tests/test_security_d72.py`). Two existing tests were adapted because
  they configured owner-authority keys through state config, which is now intentionally impossible.
- **Product position (SEC §13).** Owner authority, provider authorization, protected supervisor state and remote
  access are acceptance gates. N1, G1 and G2 remain open as boundaries, so **no production-readiness claim**.

## D73 — Security deployment profiles Mode 0/1/2 and their guarantees (owner mandate ISO)

- **Profiles.** A host runs one security profile.
  - **Mode 0, cooperative (default today).** Agents run with the owner's Medium token. Every agent-facing control is
    cooperative (D72). Suitable for owner-supervised development only.
  - **Mode 1, Low-integrity agents (no admin).** Principal and workers are launched by the supervisor at Low
    integrity (`src/command_center/lowil.py`) inside owned Job Objects, with the environment allowlist. They work in
    Low-labelled per-agent clones, TEMP and harness-state folders. Supervisor data is labelled Medium no-write-up and
    no-read-up. Owner authority goes through an authenticated broker (T2). Integration is a supervisor-side fetch of
    an untrusted clone (safe integration procedure).
  - **Mode 2, separate identity or VM.** Stronger, and needs administrator, IT or another machine. Documented only;
    not provisioned on this workstation (ISO forbids account provisioning and elevation).
- **Guarantees (Mode 1, once qualified).** Low agents cannot read or write labelled supervisor state, the API token
  or key blobs. They cannot write the owner's unlabelled Medium files. **Not guaranteed:**
  - reading unlabelled user files;
  - network and localhost access;
  - isolation of agents from each other.
- **No silent downgrade.** When a harness cannot run under the selected profile, the assignment is refused with a
  stated reason. It is never started under a weaker profile.
- **Blockers, status open.**
  - Git Bash (msys2) fails at Low: the runtime cannot create its `\BaseNamedObjects\msys-2.0S5-*` object directory
    (0xC0000022). Pre-creating the directory from Medium does not help.
  - Kilo needs its state folders redirected.
  - No Medium shell broker will be used for agent commands (ISO).
- **Labels on live state** are applied only with a verified migration and recovery procedure. Until then, only scratch
  roots are labelled.
- **Building block delivered:** `lowil.py` (Low spawn, labels, full-path executable resolution) with `tests/test_lowil.py`.
  - Tested: a Low child is denied read and write on an NWNR folder; it can work in a Low folder; it cannot write an
    unlabelled Medium folder. Every test has a positive control proving the command ran.
  - Note: `resolve_exe` searches PATH first, so on a Git-for-Windows PATH a bare `whoami` resolves to msys coreutils.
    Mode 1 launch must pass explicit executable paths.
- **Status:** Mode 1 is implemented as a building block only. Not integrated and not security-qualified.

## D74 — mode1-preview: supervisor-launched workers at Low integrity (owner mandate ISO; D73)

- **Profile `security_profile: "mode1-preview"`.**
  - It is an owner-authority key, together with `agents_root` and `msys_dlls`. None of them can be set from state
    config.
  - An unknown profile value refuses dispatch.
  - The runner derives the profile from owner config itself, never from the task record, and fails closed if the
    agent clone is missing. A race could otherwise run the task weaker.
- **Worker launch:**
  - The agent gets its own clone at `<agents_root>/<project>/<task>/repo`, built at Medium in a staging folder no
    agent can write, then moved into place and labelled Low.
  - Home, AppData, TEMP and XDG folders are per agent (environment from research/mode1-blockers.md C.3). SHELL is
    never inherited.
  - The worker starts at Low in an owned Job Object (`OwnedJob.spawn_low`). If the job assignment fails, the child is
    killed.
  - Each runner holds the msys namespace guard (N5) for the run, so the guard survives a supervisor restart.
  - The done file is in the agent folder and read as untrusted input.
- **Return path (safe integration, SAFE_INTEGRATION.md).**
  - At WORKER_DONE the branch is fetched through a Low `upload-pack` into `refs/nexus/incoming/<task>` and inspected
    from objects.
  - The task's trusted worktree is fast-forwarded only when the change is clean.
  - Problems (scope, symlink, gitlink, control files) become `scope_violation`, so the D72 gate blocks MERGED until
    the owner accepts.
- **Refused, not downgraded:** the Claude Code worker harness is not yet supported under this profile.
- **Verified (stub workers):**
  - the worker really ran at Low (the stub reports `Low Mandatory Level`);
  - its writes to the trusted worktree and to supervisor state were denied;
  - legitimate work is integrated, and out-of-scope work is quarantined and blocks MERGED;
  - an unknown profile is refused;
  - the profile cannot be set from state config.
  - `tests/test_mode1_preview.py`, 7 tests.
- **This is NOT Mode 1:**
  - The principal still runs at Medium and reviews and tests agent code there, which runs agent-written code at
    Medium.
  - `~\.dcc` is not labelled (no migration and recovery procedure yet), so a Low worker can still **read** the API
    token and state.
  - No broker yet.
  - No real-provider run at Low yet.
  - Mode 0 stays the default and is unchanged.

## D75 — Supervisor-state labelling migration (owner mandate ISO §3)

- **Scope.** Targeted no-read-up labels, not the whole tree (docs/security/STATE_LABELLING.md). Unlabelled files are
  already write-protected from Low by the implicit Medium no-write-up label, so the migration adds read protection
  for:
  - the API token, remote and host key blobs, and owner configuration;
  - the slots and every project state folder.
  The label is inheritable, so new and replaced files are covered.
- **Procedure:** `dcc security labels plan | apply --yes | verify | rollback --yes`.
  - It is refused inside agents.
  - A manifest of the previous labels is written before any change, and a failure part-way rolls back.
  - `verify` runs a Low-integrity read probe and exits 4 when anything is exposed.
- **Qualified on scratch roots** (`tests/test_statelabels.py`, both paths):
  - Low reads are denied after apply, and the Medium owner works as before;
  - mode1-preview on a labelled root: the Low worker cannot read the registry or the owner config, and its work is
    still integrated;
  - a Mode 0 supervisor is unaffected;
  - rollback restores access.
- **mode1-preview adjustment:** local-route Kilo configs are copied into the agent folder, because the state copy is
  unreadable at Low.
- **Guarantee boundary:** protects against Low-integrity processes only. Mode 0 agents and the Medium principal are
  unaffected, so N1 stays open for them.

## D76 — Capability broker prototype for Low workers (track T2)

- **`src/command_center/broker.py`.** One named pipe per agent run.
  - DACL: the owner's user SID and SYSTEM only. Mandatory label Low with no policy, so Low clients can connect.
  - **Caller authentication on every connection:** the kernel-reported client pid must belong to *this run's* Job
    Object (`IsProcessInJob`) and run at Low integrity. The pipe name is not a credential, and nothing secret is
    placed in the agent's environment.
  - The issuer is bound at construction (`worker:<task>`) and never taken from the request.
  - A closed verb set: owner-only kinds cannot even be configured.
  - Length-prefixed JSON of at most 64 KB; an oversized request is disconnected.
  - 120 requests per minute per pipe; every decision is audited.
  - Nothing executes commands.
- **mode1-preview wiring.** Each Low worker run gets a broker with the verbs `status`, `report`,
  `heavy_acquire` and `heavy_release`. These restore the heavy lane that labelled state took away.
  - The run record keeps the reports and the broker audit.
  - The lane is released when the run ends.
  - The prompt tells the agent how to call the client.
- **Tests (both paths):** `tests/test_broker.py` (5) and `test_mode1_preview.py::test_low_worker_uses_its_runs_broker`.
  - A Low client in the job is served, and a claimed issuer is ignored.
  - Owner-only verbs and verbs outside the set are refused.
  - A Low client outside the job is refused, and so is a Medium client inside the job.
  - Oversized requests are refused.
  - A real Low stub worker uses status, the heavy lane and report through its broker.
- **Not yet:** principal verbs (register task, set state, integrate, answer), the principal at Low, a real-provider
  run using the broker, and an independent review.

## D77 — Store-Python processes escape owned jobs (finding N6); broker client in PowerShell

- **Found** in the real Q3 run at Low: all 14 broker calls from the real Kilo worker were refused as "not in this
  run's job".
  - Experiments: a Store-Python (packaged) program started by a normal process inside a job (cmd, PowerShell, Kilo)
    lands in its package's job, **not** in ours. This applies in Mode 0 at Medium too.
  - `TerminateJobObject` left such a process running.
  - A packaged parent's children stay in the job, which is why the stub tests passed.
- **Fix 1, ownership (D34):**
  - `OwnedJob.escaped_descendants()` walks parent ids from the current job members. Each child must be created after
    its parent, so a reused pid is never adopted.
  - `terminate()` ends the job, then those escapees, each re-checked by creation time.
  - Tests: an escaped Store-Python grandchild is ended, an unrelated process survives, and a normal job terminates as
    before.
  - **Limit:** an escapee whose launching shell has already exited is not found by the parent walk.
- **Fix 2, broker access:**
  - Agents call `broker.ps1`, a PowerShell client, from their shell. PowerShell is a normal system executable, so it
    stays in the run's job. The mode1-preview prompt says so.
  - The Python client remains for packaged callers.
  - Tested from a PowerShell process in the job (`test_broker.py`).
- **Q3 itself:**
  - The real Kilo/DeepSeek worker at Low on labelled-state runtime `a67831f97f9a` completed the task: exit 0,
    session `ses_db7f62e5affembXfnRltxWheco`, commit `84d9f52` integrated with no scope violation.
  - It reported pytest 9 passed, running tests without the heavy lane after the broker refused it.

## D78 — Security profile names; Option B (trusted Medium principal) per owner mandate SECDEC

- **Names.**
  - `mode0`: trusted development (default).
  - `restricted-workers`: restricted workers with a trusted Medium-integrity principal. The former name
    `mode1-preview` is kept as an alias.
  - `mode1`: fully restricted. Known, **not available**: requesting it refuses dispatch with the reason.
  - `mode2`: hardened. Known, **not available**, same behaviour.
  - Unknown values are refused. No silent downgrade.
- **Option B (SECDEC §1).** On this workstation the principal stays at Medium with the existing authorized Claude
  account. Untrusted execution (agent-written code, tests, builds) is routed to Low-integrity processes. The
  principal gets narrowly scoped broker operations.
  - **Limitation:** the Medium principal is a trusted component. It can read the API token and authoritative state,
    and its compliance with owner-only boundaries is cooperative.
  - **N1 stays open against Medium agents.**
  - The configuration is never presented as Mode 1.
  - Documented in THREAT_MODEL §6a.
- **Credentials (SECDEC §4).** No new DeepSeek key. The existing direct route is kept. The DeepSeek key in a Low
  worker's environment, and any credential given to Low agents, is readable by every Low process. There is no
  individual credential isolation. Brokered provider access is future work (Mode 2 research).

## D79 — Agent Git for Windows copy (owner mandate SECDEC §3)

- **`src/command_center/agentgit.py`; `dcc security agent-git provision | verify [--full] | prune`.**
  - One protected shared copy per Git version at `%USERPROFILE%\.nexus-tools\git\<version>`. It is outside
    `%LOCALAPPDATA%` (D18) and outside the labelled data root, and is not copied per worker.
  - The source is discovered from the git on PATH, so the procedure works on any host.
  - Checks before copying: Authenticode of the key executables (all `Valid`, one signer); the exact version
    (`git --version`); `LICENSE.txt` present.
  - **Licence:** GPLv2 and bundled licences, copied verbatim. A private copy for running is permitted; nothing is
    distributed.
  - A SHA-256 manifest of every source file is taken, and the copy must be byte-identical to it.
  - The copy is labelled Medium no-write-up (OICI): Low agents can read and execute it but not modify it.
  - The manifest is stored in the copy. Every Low launch runs a quick key-file check and refuses on mismatch; `--full`
    re-hashes everything and reports unexpected files.
  - **Updates:** after an owner Git update, `provision` creates the new version folder, `current` follows the owner's
    version, and `prune` removes old copies. The owner's installation is never modified.
- **Wiring (`restricted-workers`).** Low workers get `<copy>\cmd` first on PATH and `CLAUDE_CODE_GIT_BASH_PATH`. Kilo
  keeps PowerShell as its shell. The supervisor and safe integration keep using the owner's git: the agent copy is
  never run at Medium (research A.4.4). The N5 guard on the owner's namespace is unchanged.
- **Residual (unchanged):** the agent copy's msys namespace is shared and writable by every Low agent, so there is no
  cross-agent isolation.
- `msys-2.0.dll` is unsigned upstream. Its integrity rests on byte equality with the owner's installation, whose
  executables are signed.

## D80 — Process ownership improvements for N6 (owner mandate N6R §1; research/n6-process-escape.md)

- **`OwnedJob`:**
  - **Job notifications are registered at creation,** before any process runs: an IO completion port associated with
    the job.
  - **A listener thread pins every member** the moment `JOB_OBJECT_MSG_NEW_PROCESS` arrives. Pinning means an open
    handle (SYNCHRONIZE | QUERY_LIMITED | TERMINATE), so a pinned pid cannot be reused and stays a stable parent
    identity after its process exits.
  - **`track()`,** run by the runner every second and before termination, is the backstop. It pins members from the
    job's process list and pins **validated escapees**: processes outside the job whose parent is pinned and that were
    created after that parent. The search recurses through escapees' children.
  - **`terminate()`** runs `track()`, ends the job, then ends only the pinned escapees. A handle-based termination can
    never hit a reused pid.
  - **`close()`** stops the listener and releases every handle and the port.
  - Escapees still alive at a normal run end are recorded (`escaped_alive_at_end`), not terminated.
  - The desktop-app policy `0x2` is **not** enabled (it redirects writes, SECDEC/N6R).
- **Qualified (tests, both paths):**
  - an escaped Store-Python grandchild is ended with the job;
  - **the escapee of an exited launcher** (`cmd start /b`; the shell exits first) is found through the pinned
    launcher and ended;
  - members are pinned from notifications;
  - a normal job terminates as before;
  - **the real supervisor cancellation path** ends an escaped orphan in `mode0` and in `restricted-workers`, with the
    intermediate shell exiting before the orphan;
  - unrelated processes always survive.
- **Classification.** A Job Object is a **process lifecycle and cleanup mechanism, not a security containment
  boundary.** Residuals:
  - a non-member intermediate that starts and exits within one tracking period without being observed. This happens
    when the parent is a packaged process, because then the intermediate is itself outside the job and never
    reported;
  - escapes through other packaged apps (inferred, untested);
  - a deliberately hostile same-user agent, which can leave the job and hide its lineage through WMI, Task Scheduler,
    COM or parent-pid spoofing.
- **Structural fix (pending owner authorization):** a non-packaged interpreter (research/python-runtime.md), so that
  test runs stay in the job.

## D81 — Untrusted execution at Low: verification commands and the principal sandbox (SECDEC §1/§6)

- **Helpers.** `low_exec_checkout(name, commit)` builds a fresh Low-labelled clone of a trusted-repo commit (in Medium
  staging, then moved and labelled). `run_low()` starts a command at Low in an owned job, with no provider credentials
  (`worker_env` without a model) and with the msys guard held.
- **Goal verification commands (enforced).** Under `restricted-workers`, the supervisor's `runverify` runs the
  owner-approved verification command at Low in a fresh clone of the base head, never in the trusted main checkout.
  The record states `executed_at = {integrity: Low, commit}`. This is supervisor-controlled, so it is enforced, not
  cooperative.
  - Test: the command runs at Low (`whoami /groups`), sees the repository, and its write into the trusted checkout is
    denied. Pass and fail still decide the criterion.
- **Principal sandbox (cooperative under Option B).** `orch sandbox <task|ref> [--timeout N] -- <command>` runs worker
  code (tests, builds) at Low in a fresh clone of the task branch or ref. It prints the output tail and returns the
  exit code (124 on timeout). The principal template instructs its use under `restricted-workers`.
  - **Limitation:** the Medium principal can still execute code itself. Its compliance is cooperative (SECDEC §1,
    THREAT_MODEL §6a).
  - Test: the code runs at Low, sees the task's work, the exit code passes through, and writes into the trusted repo
    are denied.

## D82 — Principal broker operations (SECDEC §1/§6)

- **`principal_broker_handler()`** implements the verbs `status`, `register_task`, `set_state` and `integrate`.
  - **`register_task`** validates the id (`[A-Z][A-Z0-9-]*`), the branch (no `..`), the write scope (normalized and
    refused if it escapes), the dependencies and the prompt size. The supervisor writes the prompt file, so no
    agent-supplied path is used. Duplicates are refused, and plan holds apply as in D66.
  - **`set_state`** allows only READY, HOLD, CONTINUE, ACCEPTED, REJECTED and CANCELLED. It shares
    `set_task_state()` with the CLI, so the same running, D72 and D66 gates apply.
  - **`integrate`** is the only way to reach MERGED. It refuses unaccepted scope violations, inspects the branch from
    objects (`safeint.inspect`) and merges with the hardened procedure.
  - Owner-only kinds are not brokered.
- **Broker:** `require_low` is optional. Workers require Low integrity. The Option-B principal is Medium, so for it
  job membership alone binds the issuer.
- **Tests (both paths):** `tests/test_principal_broker.py`, 4 tests.
- **Limitation (SECDEC §1):** under Option B the Medium principal can bypass this channel. It is narrow, validated
  and audited, but not binding. It becomes binding only with the principal at Low (Mode 1). Wiring the principal's
  launch to a broker is left until Mode 1 work resumes.

## D83 — Dedicated CPython 3.14.10 runtime (owner mandate PYRT; research/python-runtime.md)

- **`src/command_center/agentpython.py`** provisions, verifies and adopts the runtime, mirroring D79 agentgit. It
  provides `fetch_and_verify`, `provision`, `make_testenv`, `verify`, `current`, `interpreter` and `runtime_env`.
- **`src/command_center/sigstore_min.py`** is an offline Sigstore bundle verifier using the standard library plus the
  already present `cryptography`. It checks the digest, the signature, the identity and issuer, the Fulcio chain, the
  time window, the Rekor body binding, the RFC 6962 inclusion proof and the signed checkpoint.
  - Limits: the trusted root is fetched over HTTPS from sigstore/root-signing, not through TUF, and its hash is
    recorded. The signed entry timestamp is not checked; it is redundant with the proof plus the checkpoint.
- **Provenance chain** (checked at provision time, no transcribed values):
  1. the python.org release page lists the SHA-256 of `windows-3.14.10.json`;
  2. that manifest is Sigstore-verified for `hugo@python.org` / `https://github.com/login/oauth` (python.org's 3.14 entry),
     integrated `2026-10-26T04:27:56+00:00`, Rekor log index 3479236403;
  3. the manifest and `index-windows.json` (whose catalogue is Authenticode-valid, signed by the PSF) both list
     `python-3.14.10-amd64.zip` SHA-256 `cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091`;
  4. extracted binaries: {'Valid CN=Python Software Foundation': 37, 'Valid CN=Microsoft Windows': 2, 'NotSigned': 6}. The 6 unsigned files are pip's vendored distlib launcher stubs,
     covered by the zip hash.
- **Layout:**
  - `~\.nexus-tools\python\3.14.10` holds 3334 files with the manifest, pre-compiled, labelled Medium
    no-write-up.
  - `~\.nexus-tools\python\3.14.10-test` is a protected site directory holding the hash-pinned test dependencies,
    installed offline with `--require-hashes`: pytest 9.1.1 `37a86b45efb9a47a…`; pluggy 1.6.0 `e920276dd6813095…`; iniconfig 2.3.1 `9121e2c1fdb35523…`; packaging 25.0 `29572ef2b1f17581…`; pygments 2.21.0 `2363c69b61c4a97c…`; colorama 0.4.6 `4f1d9991f5acc0ca…`.
  - It is **not a venv**: a Windows venv's `python.exe` is a redirector that starts the base interpreter as a child,
    which broke pid-based ownership in qualification.
- **Adoption** is an owner-authority key, `agent_python` (version or path). With it set, Low agents' `python`,
  `python3` and `py` shims run the dedicated runtime with `PYTHONPATH` (test site), `PYTHONNOUSERSITE=1` and
  `PYTHONDONTWRITEBYTECODE=1`. A key-file integrity check runs before every launch.
  - A configured but missing or modified runtime refuses to start.
  - **Rollback:** unset `agent_python`; tested.
  - No automatic updates. The store Python is untouched; there is no registry or PATH change.
- **Qualification (scratch, D80 sweep disabled):**
  - The dedicated runtime stays **in our job in 8 of 8 N6 scenarios**: Medium and Low; cmd, `cmd start /b` with the
    launcher exiting first, PowerShell, and nested chains. Every one was ended by `TerminateJobObject`.
  - **Store Python control:** 8 of 8 escape and survive.
  - The non-packaged interpreter therefore prevents the observed packaged-app escape mechanism. It is not
    containment against hostile escapes (WMI, Task Scheduler, COM, parent spoofing), so the D80 pinning sweep stays.
  - Runtime protection: Low writes to the runtime and the test site were denied, and the runtime still verifies.
  - **Compatibility:** NEXUS's full suite on the base 3.14.10 interpreter plus the test site gave 549 of 550. The
    one failure was the expected behaviour change (an "escapee" is now a job member); the test is now
    interpreter-aware.
- **Scope of adoption:** Low agents (workers, the sandbox, verification) when `agent_python` is configured. The
  supervisor, API and CLI stay on their current interpreter (phase 2, after operational qualification).

## D84 — Device-bound pairing confirmation (G6f), desktop confirmation API (G6h), device renewal CLI (G6e)

- **G6f.** The confirmation code is computed at redeem as HMAC-SHA256, keyed by the pairing secret, over
  `nexus-confirm/1`, the device id and a fresh 128-bit nonce (`device_confirmation_code`).
  - `start_pairing` no longer returns a code. A second redeemer of a leaked link gets a different device and code,
    and the secret stays single use.
  - The owner compares the code the phone shows with `dcc remote pending` (`pending_devices()`), then confirms.
  - Tests: codes are device-bound, another device's code is refused, pending lists exactly the waiting devices, and
    every existing pairing test passes through the new flow.
- **G6h.** The local API offers `GET /v1/remote/pending` and `POST /v1/remote/confirm {device_id, confirmation_code}`.
  - Both are token-authenticated and rate-limited; the device id and the 6-digit code are validated; a wrong code
    gets 409.
  - Only confirmation is offered: enable, pair and revoke stay in the CLI.
  - The token is unreadable to Low processes (D75) and readable by Medium processes (N1).
  - The desktop UI is delegated (T9).
- **G6e CLI.** `dcc remote renew <device>` and `dcc remote device-days <1..365>` (`set_device_days`, audited).
  Both are refused inside agents.

## D85 — G17 version probes at Low; G18 creation-time-validated native process tree

- **G17.** `host.version()` runs a discovered executable's `--version` **at Low integrity inside an owned Job
  Object**, with a timeout and a minimal environment: no credentials, no user PATH, a Low-labelled scratch folder for
  output. The legitimate path is unchanged (git 2.52.0 and Kilo 7.8.40 probed live in 0.1 s). Test:
  `test_g17_version_probes_run_at_low_in_an_owned_job`.
- **G18.** `native.descendants(pid, pid_start)` includes a child only if it was created at or after its parent, and
  only when the root's start time matches the recorded one; otherwise it returns just the root. `graceful_close`,
  `tree_windows` and the visual capture pass the recorded start, so a recycled parent id can never direct WM_CLOSE
  at an unrelated process. Tests: `tests/test_native_tree.py` (3).
- **Flake note:** `test_low_worker_uses_its_runs_broker` failed once while two real workers were running (the stub
  exited 1 after 1 s). It passed 3 of 3 alone and in the next full run. It is load-sensitive and stays under
  observation.

## D86 — A08 crash-injection suite and three crash-consistency fixes; Store-Python alias failure at Low

- **`tests/test_crash_injection.py`.** The supervisor runs as a real separate process and is killed with
  TerminateProcess six times at varied points, while six workers run and an owner command is pending; it restarts
  each time. Invariants:
  - each task finishes exactly once;
  - dispatches equal the recorded attempts;
  - the command is never reported successful with its effect lost;
  - no runners are left behind;
  - a stale `supervisor.pid` never blocks the restart, and a live one does.
- **Three real crash windows were found and fixed:**
  1. **Duplicate dispatch.** The runner was spawned before the RUNNING state was saved, so a crash in between started
     a second runner for the same work. Now the dispatch intent (`dispatch_pending`, attempt, run record) is
     persisted **before** the spawn. After a restart the live runner is **adopted** from its run record (`pid`,
     `pid_start`), or the task is requeued if no runner appeared within 60 s.
  2. **Duplicate completion events.** `worker_done` and the other completion events were written before the state
     was saved, so a crash in between re-emitted them. They are now **exactly-once**: a deterministic id (the run's
     end time, task, kind and attempt) is created exclusively.
  3. **Lost command effect reported as success.** The command state was committed while the registry save came at
     the end of the tick. Now the registry is saved **before** success is recorded. A crash in between is recovered as
     "interrupted; outcome unknown" (existing D35 recovery), never as a success whose effect was lost.
  - The suite passed 5 of 5 consecutive runs after the fixes.
- **Finding: the Store-Python alias fails intermittently at Low.** Under load, `CreateProcess` on the Store-Python
  App Execution Alias from a Low-integrity process sometimes fails with `WinError 1920` (reproduced in 2 of 8 parallel
  runs; the stub's crash note is the evidence).
  - This is a reliability reason, besides N6, to run Low workers on the dedicated runtime (`agent_python`, D83),
    which uses no alias.
  - The test stub retries this specific error up to 6 times; 12 of 12 parallel stress runs pass.

## D87 — GL7 goal durability across session renewal, compaction, client closure and recovery

- Goals already live in SQLite, so they survive client closure and supervisor or runtime restarts.
- The missing piece was the principal. A renewed or compacted principal session knew goals only if an event happened
  to carry them.
- **`goal_brief()`** composes the durable goal state from the store: active, blocked and paused goals; criteria
  progress; unmet criteria; blocked reason; linked mandate. **`compose_principal_prompt` adds it to every principal
  activation,** including activations without owner messages.
- **Mandate link:** `goal_create` accepts an optional `mandate` id (validated against the mandate-id format), stored
  in the goal's `spec`. Goals stay distinct from enduring mandates; they are linked, not merged.
- Test `test_gl7_goals_survive_restart_and_reach_every_activation_brief`: the goal persists across reconfiguration,
  appears in the brief and in an event-less activation prompt, and an invalid mandate id is refused.

## D88 — Persistent development mission through NEXUS's own durable execution (owner mandate PERSIST)

- **Mechanism (existing, no new orchestrator):**
  - the dcc-auto supervisor;
  - the headless principal, auto-activated on events (at most 40 activations a day);
  - worker dispatch (3 slots, global cap);
  - goals with the evidence gate (D53);
  - **guarded goal continuation**, now enabled for dcc-auto in owner config: `goal_continuation: true`, cooldown
    900 s, at most 20 continuations per goal, blocked after 3 continuations without progress. The supervisor wakes the
    principal for an active goal with unmet criteria only when nothing is in flight. Model, effort, provider and
    spending are never changed.
- **Missions:**
  - R1 (workspace previews, goal hierarchy, visual regression, ACP) tracked by goal `G-R1-roadmap`;
  - R2 (terminal, checkpoints, element inspection, Codex, Antigravity, lightweight harnesses) tracked by goal
    `G-R2-workspace-v2`.
  - Both are delivered as mission files with objective, packages, write scopes, dependencies, verification, security
    boundaries, stop conditions and owner approvals.
- **Evidence it is active (2026-12-06):**
  - principal activations at 08:55 and later;
  - R1A–R1F registered, dispatched, reviewed and merged on dcc-auto (R1A–R1D and R1F integrated into canonical
    after review; pytest 652, vitest 654, tsc clean);
  - R2 tasks registered and dispatched from 10:08.
- **Live finding and fix:** goal `G-R2-workspace` named task ids R2A–R2C that already existed as merged tasks from
  2026-12-04, so three criteria were satisfied by old evidence. The goal was cancelled and replaced
  (`G-R2-workspace-v2`, actual ids R2WA–R2WC).
  - **Guard:** `goal_create` now refuses `task_merged` criteria naming tasks merged before the goal existed. A task
    still in progress is allowed. Test `test_goal_refuses_task_merged_criteria_on_already_merged_tasks`.
- **Limits, stated honestly:**
  - Continuation across the end of a development conversation is not yet observed. The mechanism runs in the
    detached supervisor and needs no conversation, but it has not been seen spanning one.
  - Promotion, integration into canonical, and the binding of previews and ACP to Low execution remain principal-
    engineer actions, done when this conversation is active.

## D89 — Previews run at Low integrity from a committed clone (WS4; R1A/R1E)

- `src/command_center/lowpreview.py` provides the launcher that the API binds at startup (`api.serve`, Windows).
  For each start it:
  - clones the task worktree's **committed HEAD** at Medium into a staging folder under the labelled data root;
  - moves the clone into `~\.nexus-agents\_previews\<id>\repo` and labels the folder Low;
  - starts argv **at Low** inside an owned job, with a minimal environment: no credentials (variables containing
    KEY, TOKEN, SECRET or PASSWORD are dropped), and a per-preview home, AppData and TEMP;
  - holds the msys guard.
  - `terminate()` ends the whole job, escapees included (D80).
- The trusted worktree is never executed in or written to, and uncommitted changes are not previewed.
- Test `tests/test_lowpreview.py`, legitimate and denied paths together:
  - the preview serves on loopback, reports Low integrity, and sees the committed file;
  - its write into the trusted worktree is denied, and the uncommitted file is absent;
  - termination closes the port.
- The desktop's Start and Stop need a Tauri command (dcc-auto open question #13), which follows separately.

## D90 — Owner approvals APPR4: terminal architecture, harness work without credentials, mission R4

Interpretation of owner mandate APPR4 (2026-12-06), recorded verbatim under the mandate id **APPR4**. The id is not
"R4", because "R4" names the delegated mission.

### Integrated terminal (decision #15; WS5)

The dependencies are verified and pinned: `docs/security/SUPPLY_CHAIN_TERMINAL_2026-12-06.md`. The architecture
follows `docs/research/terminal.md`: the PTY is in the Tauri Rust process; there is no listener, socket or API route.
That design is extended as follows.

- **Two session profiles, both owner-initiated:**
  - **`owner`:** an interactive PowerShell at **Medium**, in the project's main checkout or a task worktree.
    - The banner says "OWNER TERMINAL · MEDIUM · NOT A SANDBOX".
    - This is the owner's own workstation authority. NEXUS does not create it for agents.
  - **`task-low`:** an interactive PowerShell at **Low** integrity, in a fresh clone of the task's committed HEAD.
    - It is the same mechanism as previews (D89): labelled Low, minimal environment without credentials, owned job,
      msys guard.
    - It is the workflow for inspecting or reproducing a worker's work without trusting it.
    - It is started inside the ConPTY by a Medium helper (`dcc.py terminal-host`). The helper creates the Low process
      with the inherited console and only waits for it.
- **No agent path to a terminal:**
  - The commands are Tauri IPC from the `main` window only.
  - They are never exposed through the local API, the remote gateway, MCP or any principal broker verb.
  - Low processes cannot drive the Medium desktop window (UIPI).
  - The principal (trusted Medium component, D82) and workers keep their own run paths. The workers' path is Low
    and enforced.
  - **Interactive terminal sessions are distinct from captured agent output.** Captured output stays in Runs as
    normalized events. Terminal bytes are never written to the store, logs, events or remote.
- **Ownership and lifecycle:**
  - Each session's root process is assigned to a NEXUS-owned Job Object (`KILL_ON_JOB_CLOSE`) right after spawn.
    The pid cannot be reused, because conpty holds the handle (supply-chain finding 3).
  - Close follows terminal.md §6.10: drop the writer, keep draining, and run `ClosePseudoConsole` (via `Drop`) on a
    teardown thread.
    - `ClosePseudoConsole` is authorized as the console-teardown primitive for sessions NEXUS itself created. This is
      a narrow exception to AGENTS rule 1, which concerns killing processes by name or pid.
    - Descendants left after the console closes are ended by closing the session's own job: owned processes only,
      as D34 requires.
    - `Process::exit` and `TerminateProcess` on the shell are never called.
- **Emergency stop and project scope:**
  - A project's emergency stop also closes that project's `task-low` sessions.
  - `owner` sessions are the owner's own and are listed but not closed by agents' controls.
  - Desktop exit closes every session; the job ensures nothing survives.
  - **Recovery** is honest: sessions do not survive a desktop restart. They are shown as ended, and the owner
    reopens them. There is no hidden reattachment.
- **Controls:**
  - session ids are random 128-bit and bound to the `main` window; there is no attach from another window or
    process;
  - no clipboard, image, serialize or web-links addons, so OSC 52 clipboard writes are not honoured;
  - OSC 8 links are inert; copy and paste happen only by explicit owner action, and multi-line paste needs
    confirmation;
  - title changes are ignored;
  - backpressure without data loss, a 5,000-line in-memory scrollback, and nothing persisted;
  - sensitive output is never stored or transmitted (in-memory only);
  - writes of at most 64 KiB and at most 4 sessions.
- **Fixed command line.** The shell command line is built by NEXUS only: `conpty` does not quote arguments (supply-
  chain finding 1).
- **Qualification is native:** real ConPTY sessions driven from the built desktop (open, I/O, resize, close
  without force-kill, job cleanup of descendants, Low integrity verified by `whoami /groups`, denial of writes to the
  trusted worktree, emergency stop). Mocked tests are not sufficient (APPR4 §1).

### Harness work without credentials (decision #16; APPR4 §2–§3)

- **Antigravity `agy` 1.5.25:**
  - It is verified (publisher, source, SHA-512 from the official manifest, Authenticode, licence and terms) and
    installed user-local by the principal engineer, by downloading the exact binary. The `irm | iex` installer is
    not used.
  - There is no PATH change and no `agy install`. Auto-update is disabled for NEXUS runs
    (`AGY_CLI_DISABLE_AUTO_UPDATE=true`).
  - **The NEXUS adapter refuses to run** unless all of these hold:
    - personal Google OAuth is the auth route;
    - `GEMINI_API_KEY` and `AGY_ADC_AUTH` are absent from the child environment;
    - settings do not select `modelProvider: gemini`;
    - `useG1Credits` is not true and AI-credit overages are not "Always";
    - `--dangerously-skip-permissions` is never passed.
  - Exhausted or unverifiable entitlements refuse with a reason. No inference runs until the owner has logged in.
- **Codex:**
  - adapter, normalizer registration and harness detection without login;
  - auth is detected by `codex login status` or file existence only, never by reading credential contents;
  - ChatGPT sign-in only: `OPENAI_API_KEY` and `CODEX_API_KEY` are stripped, and no API route or paid fallback is
    used.

### Conversation checkpoints (WS5; APPR4 §4)

- APPR4 §4 orders implementation. The principal engineer takes this as approval of the **anchor** design in
  `docs/research/conversation-checkpoints.md`: metadata only, no transcript content.
- **Snapshots** stay off and need a separate owner decision.
- The store schema v5 migration and the three owner-only command kinds are wired by the principal engineer, since
  `store.py` and `commands.py` are protected.

### Mission R4

- `docs/plan/missions/2026-12-06-R4-terminal-harnesses-workspace.md`, goal **G-R4-engineering** (mandate APPR4).
- The ids R4A–R4H were verified unused before the goal was created.
- Principal-engineer items, outside the goal criteria:
  - terminal backend and the Low helper;
  - integration of ACP and checkpoints into protected modules;
  - agy installation;
  - crash-recovery root cause;
  - continuation qualification;
  - visual acceptance index;
  - native baselines and inspector qualification runs.

## D91 — Supervisor single-instance record is created complete (A08 root cause, 2026-12-06)

- **Before:** `supervise` created `supervisor.pid` with `O_EXCL` and then wrote it. A kill between the two left an
  empty file. The "unreadable/empty and younger than 10 s" branch treated that as a contender still writing and
  refused, so every restart within 10 s exited. Separately, a stale record was removed with a plain `unlink`, so a
  transient sharing violation crashed startup.
- **Now:**
  - the record (`pid start`) is written to `supervisor.pid.<pid>` and **hard-linked** to `supervisor.pid`. `os.link`
    fails if the name exists, so exclusivity is kept (D15) and the record is never visible incomplete;
  - an empty or unparseable record is therefore a remnant and treated as stale;
  - reads retry `PermissionError` for up to about 2 s; deletes use `unlink_retry` (D24);
  - a live record (pid plus creation time) still refuses a second supervisor.
- **Tests** (`tests/test_crash_injection.py`; both reproduced the failures before the fix, D26):
  - `test_pid_file_left_empty_by_a_kill_does_not_block_restart`;
  - `test_stale_pid_file_held_open_by_another_reader_does_not_crash_startup`;
  - the existing `test_stale_pid_file_never_blocks_restart_but_a_live_supervisor_does`.

### D91 addendum — every exclusive lock or record file is created complete

The root cause of the observed A08 failure was an **empty `state.lock`**: a kill between `O_EXCL` create and write.
`StateLock` treated it as held forever, and every later supervisor timed out (EVIDENCE, 2026-12-06 ~15:50).

- `orch.create_exclusive(path, text)` is the single primitive for exclusive files: write a private
  `.<name>.<pid>-<thread>-<n>.tmp`, `os.link` it to the name (which fails if the name exists), then delete the
  private file. Used by `StateLock`, `supervisor.pid`, `emit` (both paths) and `heavy_acquire`.
- Empty or unparseable lock or record files older than 2 s are remnants of older runtimes and are stale.
- `pending_events` skips unparseable event files instead of failing the tick.
- `api.pid` already recovers from an empty file (ValueError path), and the host.json lock expires by age. Both are
  left unchanged.

## D92 — Owner authorizations AUTH8: harness dispatch, Codex installation, R8 as integration and qualification

Interpretation of owner mandate AUTH8 (2026-12-06, recorded verbatim).

- **Per-task harness.**
  - A task may set `harness` (today `agy`). Absent means the project's worker command: Kilo with DeepSeek, the
    proven default team, which stays the default. An unknown or unintegrated harness is refused at dispatch.
  - Provider attribution, ingest normalizer, route check and launch all follow the task's harness
    (`worker_provider(task)`, `task_harness`).
- **Antigravity route (AUTH8 §1).**
  - A project may dispatch agy only when its owner-controlled `allowed_worker_providers` names `antigravity`. It was
    added to dcc-auto together with the existing defaults; removing the defaults would have revoked DeepSeek, which
    was caught before any reload.
  - Before **every attempt**, `agy_gate` runs `agy --log-file <private> usage` (no inference). It requires:
    - remaining included quota, in the verified output shape;
    - agy's own auth record showing `authMethod=consumer` (personal Google OAuth);
    - an **empty `quotaProject`** (no Google Cloud project, so no Cloud billing).
  - The private log is deleted at once, because it names the account; only those two fields are read. Any doubt
    refuses the dispatch with the reason, and nothing billed starts.
  - At exhaustion the gate refuses (`entitlement_exhausted`).
  - Every run also passes `--settings {"useG1Credits": false}` and a child environment without Gemini, Google API or
    ADC variables. Remote, update and install flags are refused.
- **Workspace confinement for agy.** The done file lives inside the agy workspace (`.nexus-done.json`). The prompt's
  supervisor done path is rewritten to it (`agy_prompt`), and the runner moves it to the supervisor's done location
  after the run and removes it from the worktree (`collect_workspace_done`).
- **Codex (AUTH8 §2).**
  - The official standalone Windows executable 0.174.0 is installed user-local and verified
    (`docs/security/SUPPLY_CHAIN_CODEX_2026-12-06.md`).
  - Dispatch stays refused until the owner's ChatGPT login is verified and a bounded run qualifies it. `codex` is not
    yet in `TASK_HARNESSES`.
- **Connections and Team Builder (AUTH8 §3).** Host discovery measures harness status with read-only commands at Low
  and no inference: Antigravity usage, route, models and reasoning profiles; Codex login status. It never stores the
  account e-mail. The UI (mission R8H) shows only measured fields and marks everything else "not reported".
- **R8 (AUTH8 §5).** R8 is integration and qualification work. Workers write native qualification drivers (R8A–R8C),
  mobile parity (R8D) and the harness UI (R8E/R8F). The principal engineer wires protected modules, runs the native
  qualifications and keeps canonical, dcc-auto and the promoted runtime close: dcc-auto is synced from canonical
  after each principal integration.
- **Guarded continuation (AUTH8 §6)** was qualified in a controlled run on nexus-r6-units (EVIDENCE 2026-12-06
  17:49–18:17).

## D93 — Silent background execution: a hidden console at every root (owner mandate SILENT)

- **Requirement (permanent):** no NEXUS-managed background process may show a console window or take focus.
  Ownership, jobs, integrity, cancellation, emergency stop, output capture and recovery are preserved, and output
  stays inside NEXUS.
- **Root cause found:**
  - The supervisor (`dcc supervisor start`), the worker and principal runners (`orch.spawn_detached`) and the API
    (the desktop's `api_spawn_flags`, and the principal engineer's own start script) were created with
    `DETACHED_PROCESS`, so they had **no console**. Windows ignores `CREATE_NO_WINDOW` when combined with it.
  - Every console program such a process starts without flags (git, cmd, PowerShell, probes, and the DCC launcher's
    runtime child) then gets a new console. Windows Terminal, the default terminal, shows it as a visible window.
  - Kilo and Low workers were not affected: `OwnedJob.spawn` and `lowil.spawn_low` already pass `CREATE_NO_WINDOW`,
    and their children inherit that hidden console.
- **Rule now:**
  - Background roots are created with `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` (plus breakaway where it was
    used): **a hidden console of their own**, never `DETACHED_PROCESS`. All descendants inherit it.
  - Independence from the parent's console is kept: a new console and a new process group, so Ctrl+C and console
    close do not propagate.
  - The DCC launcher passes `CREATE_NO_WINDOW` to its runtime child when it has no console itself.
- **Intentional windows remain allowed:** owner sign-in (agy, codex), previews the owner starts, the owner's own
  tools, and the integrated terminal, which is ConPTY inside NEXUS and windowless.
- **Tests:** `tests/test_silent_spawn.py`, native.
  - A background process has a console that is not visible.
  - A grandchild started **without any flags** inherits it and is invisible.
  - No new visible console window appears.
  - On the previous flags both tests fail: the grandchild was visible, and a Windows Terminal window appeared, seen
    by the window watcher.
- **Watcher:** `docs/operations/probes/console_window_watch.ps1` logs every new visible console window with its
  process ancestry; used for attribution and for the native mission qualification.

## D94 — Owner decisions DEC9: Antigravity per assignment with a quota reserve; operational qualification first

- **Antigravity stays installed, signed in and selectable, but is not routine.** dcc-auto's
  `allowed_worker_providers` does not list `antigravity` (restored after AGQ2). The owner authorizes it per
  assignment.
- **Controls, as two owner-authority configuration keys** (`OWNER_AUTHORITY_KEYS`; a principal or worker can never
  set them through state config), checked by the existing `agy_gate` before every attempt:
  - `agy_task_allowlist`: the task ids the owner has authorized for Antigravity. Any other agy task is refused
    (`not_authorized_for_task`) even where the project allows the provider. The principal can still propose an agy
    task, but it does not run until the owner adds its id.
  - `agy_min_remaining_pct` (default **50**): the run is refused (`quota_reserve`) when the included weekly quota
    would fall below this reserve. The real usage shows about 4–12% per short task.
  - The existing `entitlement_exhausted` refusal at 0% stays.
- **Why not more:** the existing per-task `harness`, the project allow-list and the measured quota in host discovery
  (Connections and Team Builder) already carry the rest. No new API or UI is needed. Team Builder already offers agy
  only when it is signed in on the personal route.
- **Codex** follows the same pattern once its dispatch is integrated: `codex_task_allowlist`, and no quota reserve,
  because Codex reports no quota without a session.
- **Order of work (DEC9 §4–§5):**
  1. security-relevant path fixes into dcc-auto;
  2. `orch set` validation;
  3. the native drivers for the 27 implemented rows;
  4. ACP, checkpoints and Codex dispatch;
  5. the SILENT full-mission observation;
  6. the visual package and review addendum.

## D95 — ACP worker dispatch: design constraints found before wiring (DEC9 §4)

Reading R4B (`acp_runner.run_acp_worker`, `acp.AcpClient`) against the installed Kilo 7.8.40 (`kilo acp --help`):

1. **Model pinning.** `kilo acp` has no `-m`. In headless mode NEXUS passes the model explicitly; over ACP an unpinned
   Kilo would choose its own default route, which may be the billed Kilo Gateway (D14). ACP dispatch therefore runs
   **only** with a NEXUS-owned `KILO_CONFIG` that enables exactly the task's authorized provider and model. This is
   the same mechanism as the local route (D61) and restricted workers (`mode1_kilo_config`). Without it, ACP
   dispatch is refused.
2. **Permissions.** Over ACP, Kilo asks the client for permission for edits and commands. R4B answers with
   `deny_all` (no edits). A worker transport needs a NEXUS policy:
   - allow file reads and writes inside the task's workspace;
   - allow commands with that working directory;
   - deny paths outside the workspace and network-sensitive tools.
   Every decision goes to the audit. This is a security boundary at Medium (mode0), so it needs its own tests,
   including the denied paths (D26), before use.
3. **Low workers.** The ACP client needs stdin and stdout **pipes**; `lowil.spawn_low` takes file handles. Until
   `spawn_low` supports anonymous pipes (inheritable handles in STARTUPINFO), ACP is refused under
   restricted-workers. It is **not** silently downgraded to headless.
4. **Listener.** `kilo acp` also offers `--port`/`--hostname`/`--mdns` (an HTTP listener). NEXUS passes nothing that
   enables mDNS and never sets a non-loopback hostname. The default port 0 is checked in qualification, so that no
   listener remains reachable beyond loopback.
5. **Events.** The ACP client already yields contracts-shaped events. The runner writes them to the run log as
   `{"nexus_acp": event}` lines, and an `acp` normalizer re-binds them to the run context, so ingest stays uniform.

**Order:** (1) and (5) first, with mode0 qualification against the real Kilo ACP. Then (2), with policy tests. Then
(3) and (4). Until then a task requesting `transport: "acp"` is refused with the reason, and headless Kilo remains the
default team.

## D96 — Codex dispatch on the owner's ChatGPT sign-in (DEC9 §1)

- **Harness `codex`** joins `TASK_HARNESSES`. Dispatch needs all three:
  - `codex` in the project's `allowed_worker_providers`;
  - the task id in the owner's `codex_task_allowlist` (per assignment, as for agy, D94);
  - a **ChatGPT** route from `codex login status`, checked before every attempt (`codex_gate`, no inference).
  An API-key login, no login or an unknown state refuses; there is no paid fallback.
- **Run:** `codex exec --json --sandbox workspace-write -c model_reasoning_effort=medium --cd <workspace> -`.
  - The prompt goes to **stdin** from a file in the run folder, never into argv.
  - The model is the **account default**: `-m` is omitted unless the task names a plain id. NEXUS never guesses a
    model id.
  - `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL` are stripped.
  - The done file lives in the workspace and is collected after the run (as for agy).
- **Verified after the owner's login (22:16 UTC):** `codex login status` = "Logged in using ChatGPT". NEXUS
  classification: route `chatgpt`. `codex doctor`: stored auth mode chatgpt, stored API key false, provider openai,
  model default, sandbox restricted for file system and network.
- **Not done yet:** the bounded real qualification task (next).

## D97 — Codex execution security (CODEXSEC): no unrestricted Medium Codex; explicit status levels

- **Finding (CXQ1, attempts 1–3):** on this host `codex doctor` reports `sandbox backend: disabled`. Under
  `--sandbox workspace-write` Codex could not run commands (approval request failed), and with
  `approval_policy=never` it treated the file system as read-only. Codex's Windows sandbox needs
  `codex-windows-sandbox-setup`, which is not installed and is not authorized.
- **Owner decision (mandate CODEXSEC):** no unrestricted Medium-integrity `danger-full-access`; the sandbox setup
  program is not run; CXQ1 stays on HOLD; the Codex sign-in is preserved; a profile is never silently downgraded.
- **Enforced in code:**
  - `codex_sandbox` is an owner-authority key with only these values: `workspace-write` (the default),
    `read-only` and `danger-full-access`. Any other value refuses the run.
  - `danger-full-access` is refused before dispatch (`worker_route_refusal`) and again in `runworker` unless the
    project's security profile is `restricted-workers`. The task becomes DISPATCH_FAILED with a `CODEXSEC` reason,
    and Codex never starts. Test: `test_unrestricted_codex_is_refused_at_medium`.
  - Even under restricted-workers, `danger-full-access` is **not yet authorized**. It needs completed research
    (`docs/research/codex-restricted-execution.md`) and a separate owner authorization.
  - `approval_policy=never` is passed by the code, so no approval prompt can block a headless run.
- **Codex status levels**, reported separately and never merged into one "ready":
  1. Installed;
  2. Authenticated (ChatGPT);
  3. Entitlement verified;
  4. Execution compatible;
  5. Security-profile compatible;
  6. Operationally qualified;
  7. Blocked by host limitation.
- **Current state on this host:**
  - Installed (0.174.0, verified);
  - Authenticated (ChatGPT);
  - Entitlement: verified only as the route; no usage meter is available without inference;
  - **Blocked by host limitation**: no Codex sandbox backend, so workspace-write cannot execute commands;
  - Not security-profile compatible under mode0;
  - Not operationally qualified.

## D98 — Owner mandate MXCOMNI: bounded Codex MXC qualification, runtime independence, OmniRoute research

1. **Codex: bounded, in order, stopping at the first failure.**
   1. G21 credential-folder protection: plan, apply, verify, rollback, with a compatibility check for every authorized
      harness route.
   2. One non-inference MXC availability test.
   3. Confinement tests using synthetic secrets only.
   4. One real CXQ1.

   If MXC is incompatible, unreliable or needs substantial engineering, the investigation stops. Codex then stays
   *installed, authenticated, blocked by host limitation*, and its adapter stays for another computer. The split
   executor is not pursued. Medium `danger-full-access` and the administrative sandbox setup remain refused (D97).
2. **G21 scope rule.** A folder is labelled no-read-up only if every authorized route that reads it runs at Medium.
   A route that must read credentials at Low (if any) is either moved to Medium for that read or left unlabelled
   with the exposure disclosed. It is never silently broken.
3. **Runtime independence.**
   - NEXUS services (supervisors, API, runners) move to the verified dedicated Python
     (`~/.nexus-tools/python/<version>`) where it is compatible. Store Python and PATH aliases become fallbacks,
     never incidental dependencies.
   - A health monitor gives bounded automatic recovery, with backoff and a restart budget. It never restarts after
     an intentional owner stop, a pause or an emergency stop.
   - Qualification is a real unexpected termination recovered without manual action.
4. **OmniRoute.** Research only: no installation, accounts, inference or package downloads.
   - Public web pages, source files and registry metadata may be read; `npm view` is metadata only. Nothing is
     cloned, packed or installed.
   - Advertised model counts and free-token totals are claims, not capacity.
   - Any later integration must be free-only and fail closed: an owner allowlist of providers and pinned models, no
     paid fallback, no silent substitution, and actual provider and model attribution.
   - It does not block the roadmap.

## D99 — G21 credential-folder protection; service runtime selection; the keeper (MXCOMNI §1–§2, CONSOL §3, §5–§6)

1. **G21.** `credlabels.py` (`plan | apply | verify | rollback`, refused inside agents) labels the harness
   credential and config folders Medium no-write-up plus **no-read-up** (inheritable). The folders are
   `~/.codex`, `~/.claude`, `~/.local/share/kilo`, `~/.config/kilo`, `~/.gemini`, `~/.antigravity` and
   `%APPDATA%/Antigravity`.
   - A manifest of the previous labels is written before any change, and a failure part-way rolls back.
   - The verify probe only **opens** handles at Low; it never reads content.
   - Explicitly labelled children (which do not inherit) are reported by `plan`.
   - Tests run on scratch homes with synthetic secrets. They cover Low denied, the Medium owner able to read and to
     refresh by file replacement (the replacement inherits the label), rollback restoring access, and refusal inside
     agents.
   - **Dependency found:** the only Low readers of the owner's profile were NEXUS's own harness status probes
     (`agy usage` and `models`, `codex login status`, D92). They now run at **Medium** inside an owned job, and only
     for binaries NEXUS installed and verified under `~/.nexus-tools/<tool>/<version>/`. Every other binary is
     refused before it starts. Discovery `--version` probes stay at Low (G17).
   - Restricted workers already use a per-agent home and receive their provider key through the environment
     (D72), so they do not depend on the owner's folders. G21 does **not** close the environment-variable exposure
     between Low processes (THREAT_MODEL), and it does nothing against Medium agents (N1, G4).
2. **Service runtime.** `dcc service use-dedicated` verifies the dedicated NEXUS Python (full manifest check, plus a
   test that it can import `sqlite3`, `ctypes` and `ssl`) and records it in `<data root>/service.json`.
   - Supervisors, the API (`dcc api start`), the keeper and `launcher.json` then run on it. Runners and the
     principal inherit it from the supervisor.
   - A recorded interpreter that has disappeared is refused, never silently replaced.
   - Projects keep their own configured `python` for their work (CONSOL §5).
3. **The keeper** (`keeper.py`, `dcc keeper run | enable | disable | status`):
   - **Restarts** a project supervisor only if it was started before, is not running, has no `STOP` file and is not
     archived. Owner stop, emergency stop and `dcc supervisor stop` all leave `STOP`; pause and drain keep it
     running.
   - **Restarts** the API only while `<data root>/api/keep` exists. `dcc api start` writes it and `dcc api stop`
     removes it.
   - **Budget:** at most three restarts in 30 minutes, with a backoff of 0, 30 and 120 s.
   - **Blocked:** a spent budget makes the service `blocked`. That is reported once in `keeper.log` and
     `status.json`, and it is not retried until the service is healthy again.
   - **Mutual recovery:** supervisors start an enabled keeper about once a minute, and the keeper restarts
     supervisors, so either recovers the other.
   - **Ownership and scheduling:** a restart goes through `dcc supervisor start`, so runner adoption (A08) and the
     single-instance `supervisor.pid` apply. No second scheduler is created.

## D100 — Codex under MXC with the NEXUS deny profile (MXCOMNI §1, CONSOL §2, §4)

- **Mode.** `codex_sandbox: "mxc"` is an owner-authority value. It passes three settings:
  - `-c windows.sandbox="mxc"`: strict, with no backend fallback (the Codex README);
  - the `nexus` permissions profile: `:root` read, `:workspace_roots` write, and **deny** on every folder in
    `CODEX_MXC_DENY`;
  - `-c default_permissions="nexus"`.

  No `--sandbox` value is passed. If Codex ignored the profile, its built-in default is read-only, which fails
  closed. `danger-full-access` stays refused (D97).
- **Deny list** (`CODEX_MXC_DENY`):
  - the seven G21 folders;
  - `~/.dcc`, `~/.nexus-agents` and `~/.nexus-tools`;
  - Documents, Desktop, Downloads and OneDrive;
  - `.ssh`, `.aws`, `.azure` and `.git-credentials`.
- **Why explicit denies.** MXC enforces its own policy. Commands inside it run at Low integrity, yet they could read
  a synthetic file in the G21-labelled `~/.codex` until the profile denied it. Integrity labels are therefore not a
  boundary for MXC, and the profile is.
- **Qualified controls (2026-12-07, synthetic secrets, scratch workspaces):**
  - workspace read and write allowed (positive control);
  - write outside the workspace denied;
  - `.git` write denied;
  - reads in all seven G21 folders denied;
  - `~/.dcc` read and write denied;
  - internet and loopback (the NEXUS API) unreachable;
  - commands run at Low integrity, inside the NEXUS Job Object, with no escaped descendants;
  - a detached child is cleaned up when its command ends;
  - cancellation by job termination ends the tree.
- **Limitations, disclosed:**
  - every other readable user file stays readable;
  - names in denied folders may still be listed (contents are denied);
  - startup is slow (6–16 s for PowerShell);
  - PING cannot run (no IP driver);
  - the Codex agent process itself runs at Medium.

## D101 — Runners on the service interpreter; orphaned workers are ended (CONSOL §5–§6)

- **Found 2026-12-07, during the first full mission after the migration.** The supervisors ran on the dedicated
  Python. Their runners, however, were launched with `PY = S.python`: the project's configured interpreter, here the
  Store package alias. At about 01:35 a Store servicing ended every Store-Python process, a pytest gate run
  included. The R13A–R13C runners died with it, and their Kilo workers kept running as orphans.

  The supervisor recorded the attempts as WORKER_FAILED but left the workers editing the worktrees. Requeueing would
  have put two workers on one worktree.
- **Fix 1.** `PY = sys.executable`: NEXUS runners (`_runworker`, `_runverify`, `_runarchitect`) always use the
  supervisor's own interpreter, which is the service interpreter (D99). `S.python` remains the project's interpreter
  for project work.
- **Fix 2.** When a runner is found dead and its recorded worker (pid plus creation time) is still alive, the
  supervisor ends the worker's tree before it finishes the attempt. History records "orphaned worker pid N
  terminated", and the event `orphan_worker_terminated` is emitted.
  - Tests (`tests/test_orphan_worker.py`): the orphan is ended, and the test fails on the previous code; a worker
    that is already gone is not touched; runners use the supervisor's interpreter.
- **Live remediation.** The two orphaned trees (R13A pid 58784, R13C pid 114732; 14 processes in total) were ended
  by the principal engineer after their worktrees were confirmed from their command lines. The owner's Trae Kilo
  process was not touched.

## D102 — The scope gate runs before integration (MORN §6)

- **Cause.** On 2026-12-07 the principal integrated R13D into canonical with a plain `git merge`. The supervisor's
  D72 gate (an unaccepted scope violation refuses `set MERGED`) only guards the task state, not that merge.
- **Fix.** `integrate.py` and `dcc integrate <project> <task> [--into] [--dry-run]` are now the normal path for
  task branches. Before any merge they check that:
  - the task is done (WORKER_DONE, ACCEPTED or MERGED);
  - every file changed relative to the target HEAD, recomputed from git, is inside `write_scope`, or is
    `reports/<task>.md`, or is a file the owner accepted with `approve scope:<task>`;
  - the target has no uncommitted changes to the touched files.

  Otherwise nothing is fetched into HEAD. Tests (`tests/test_integrate.py`) cover:
  - refusal before any merge, with HEAD unchanged;
  - a recorded but unaccepted violation, and an accepted violation that does not cover a new file, both refused;
  - an accepted violation merging;
  - in-scope work merging;
  - unfinished tasks and uncommitted target changes refused.
- **Applied.** R13A and R13C were integrated through it.
- **R13D.** The owner approved the one-line `App.tsx` change (MORN §6), executed as
  `approve scope:R13D` (owner channel). The line was re-applied, and the exact diff is the prop `bridge={bridge}`.
- **Boundary, disclosed.** The principal can still run git by hand. The gate removes the gap from the normal path;
  it does not make the principal an enforced boundary (N1).

## D103 — R13C defects fixed

1. The owner `resume` command now clears `STOP`, as the CLI `orch resume` does. Emergency stop authority is
   unchanged: the keeper never restarts a supervisor while `STOP` exists, and a resume needs a running supervisor or
   an owner start.
2. `orch.read_done_file` tolerates a partly written done file. A fresh unreadable file is retried on a later tick.
   One that is still malformed after 10 s finishes the attempt as "no done file". Before this, one bad file aborted
   every tick.

The former strict-xfail tests in `tests/test_state_invariants.py` now pass; they failed on the previous code.

## D104 — Workers of NEXUS's own project use the dedicated Python (MORN §9)

- A project with `agent_python` (D83) gives every worker that runtime first on PATH, plus its test site
  (`PYTHONPATH`, no user site, no bytecode). Codex under MXC is no longer a special case.
- The run record names the worker interpreter (`worker_python`).
- Projects without `agent_python` keep their own interpreter setup unchanged.
- dcc-auto (NEXUS itself) adopts 3.14.10. The full suite passes on it.

## D105 — Network-aware failures and the principal circuit breaker (MORN §3–§5, §12)

- **The overnight event.** The machine was in Modern Standby from 03:26 to 06:57 UTC and from 07:03 to 07:32. Every
  service kept its pid, and the keeper made no restarts. No worker was running, so task recovery under network loss
  was not exercised by it. Qualification uses simulated outages instead; no workstation setting is touched.
- **Workers.** After a fast worker failure, the supervisor makes **one** TCP probe of the provider's host (through
  `HTTPS_PROXY` when one is set). The hosts are in `network_probe_hosts`: deepseek, anthropic, codex, openrouter.
  - **Unreachable:** the task goes to `RETRY_WAIT` with `retry_reason: network`. Backoff is 60 s doubling up to
    10 min, the wait does not consume `max_auto_retries`, and the worktree and session are kept.
  - **Before redispatch,** the host is probed again. While it is still unreachable, the task keeps waiting.
  - **Bound:** `network_wait_max_seconds` (2 h) caps a false negative, for example an undeclared proxy. After it,
    the normal failure path applies.
  - **Never:** a change of provider or model, or a paid or local fallback.
- **Principal.**
  - While any task waits for the network, the supervisor probes the principal's host before activating. If it is
    unreachable, the activation is deferred without being counted (`PRINCIPAL_NETWORK_WAIT`, one event).
  - **Circuit breaker:** when the last `principal_breaker_repeats` (3) activations were given exactly the
    currently pending events, nothing was processed. The breaker opens (`PRINCIPAL_BREAKER`, one event) and stays
    open until the pending set changes.
  - The owner's daily cap (40) is unchanged. On 2026-12-07 this would have stopped the waste after 3 activations
    instead of 40.
- **No continuous checks.** Probes happen only after a failure, or while something already waits for the network.
- **Tests** (`tests/test_network_resilience.py`):
  - offline wait, not counted, and no redispatch while still offline;
  - resume once reachable;
  - the normal path when the host is reachable;
  - the bound;
  - the breaker opening, staying open with one event, and closing on a new event.

## D106 — Owner-controlled principal activation allowance (ACT100, SETUI)

- **Command.** The owner-only command `set_activation_allowance` (`daily`, `today`, `paused`, `reason`):
  - `daily` is the project's permanent default, 1–500;
  - `today` is a temporary limit bound to the current local date (`principal_allowance_today`), which expires by
    itself and never carries into the next day;
  - `paused` stops autonomous principal activations;
  - it is validated, persisted in `<state>/config.json` and re-read every tick, so no restart is needed;
  - it is audited in the command store, emits `activation_allowance_changed`, and is refused from a principal or a
    worker.
- **Supervisor.** It uses the effective allowance (`allowance.effective`) and skips activation while paused. The
  breaker (D105) and network deferral are unchanged.
- **Read-only view.** `GET /v1/projects/{id}/activations` (`allowance.report`) returns:
  - the allowance (limit, default, whether temporary, reason), consumed and remaining;
  - the reset (local midnight), timezone and UTC offset;
  - pause, breaker and network-wait flags;
  - the last 50 activations with their trigger event kinds.

  It is content-free and needs no orch reconfiguration in the API process.
- **ACT100 applied.** On 2026-12-07 at 08:05 the running supervisor took a state override of 100 without a restart.
  The deploy replaces it with the dated form (`today=100`, reason ACT100), which expires at 00:00 local time (UTC,
  Greenwich Standard Time, no daylight saving). The permanent default stays 40.
- **Disclosed.** `architect_max_activations_per_day` is not an owner-authority key. A cooperative principal could
  still write `<state>/config.json` directly (N1).
- **Still to build:** desktop and mobile controls (Settings → Principal activity), and the SETUI audit of all
  operational settings.

## D107 — Conversation checkpoints wired to store, supervisor and API (MORN §22)

- **Store v5** adds `checkpoints.SCHEMA_V5_DDL` and the D35 idempotency table. A backup is taken before the
  migration. A runtime older than v5 refuses to open a v5 database (disclosed: rolling back past D107 needs the
  backup).
- **Owner command `checkpoint_create {task, label?}`.** It is owner-only and executed by the supervisor. The anchor
  records:
  - the task's recorded provider session;
  - its worktree HEAD (the worktree must be clean);
  - the event high-water mark;
  - the transcript locator from `transcripts.locate` (R13A), which is only `stat`ed, never read. For Kilo,
    `kilo.db` in its store folder.

  Refusals carry the `checkpoints` codes: `dirty_worktree`, `transcript_unavailable`, `run_active`, and
  `harness_unsupported` for harnesses other than Kilo and Claude Code. Restore and fork are not offered yet.
- **API.**
  - `GET /v1/projects/{id}/checkpoints[?task=]` lists metadata, plus per-harness support: Kilo partial, Claude Code
    supported, the others unsupported.
  - `POST /v1/projects/{id}/checkpoints {task, label}` goes through the same owner-command path (rate limit,
    validation, inbox, audit). It waits up to 15 s and returns the checkpoint id or the refusal code, or `202 queued`
    when no supervisor runs.
- **Tests** (`tests/test_checkpoint_wiring.py`): the migration; creation with a fake home; each refusal with its
  code and nothing created; the API list and queued creation.

## D108 — ACP worker dispatch, mode0 (MORN §21; D95 §1, §2, §5)

- **Opt-in.** A task opts in with `transport: "acp"`. Dispatch is refused before launch, every attempt, when the
  model is not `provider/model` of an authorized provider, or when the project runs restricted-workers. ACP under
  restricted-workers needs Low pipes (D95 §3) and is never downgraded to headless.
- **Model pinning** (D95 §1). `kilo acp` has no `-m`, so each run gets a NEXUS-owned `KILO_CONFIG`
  (`acp_kilo_config`), derived from `mode1_kilo_config`:
  - only the task's provider is enabled;
  - model and small model are the task's;
  - no MCP;
  - edit and bash `ask`, `external_directory` and `task` `deny`;
  - autoupdate off.
- **Execution.** The agent (`<worker_command> acp`) starts inside the task's owned job with pipes. The turn runs in
  a thread (`acp_runner.run_acp_worker`). The runner thread applies the usual D34 monitor to the agent process:
  owner cancel, wall clock, stall, job termination.
- **Permissions** (D95 §2). Requests go to `acp_policy.workspace_policy` (R11A). The run record keeps up to 200
  content-free audit records.
- **Events** (D95 §5). The run log holds `{"nexus_acp": event}` lines. Provider attribution is `acp`, so the R11B
  normalizer ingests them.
- **Run record:** session id, stop reason, error and cancelled flag. Exit code 0 only for a completed turn.
- **Tests** (`tests/test_acp_dispatch.py`, stub ACP agent): pinned config and ingest; policy audit; owner
  cancellation; refusals with the legitimate path.
- **Not yet done:** live qualification against the real `kilo acp`, with model attribution verified on a real
  DeepSeek turn (next).

## D109 — Torn-read fixes found by promotion and gate runs (MORN §23 intermittent work)

- **Verification records.** Promotion `4098fdf26a1d` failed with `test_goals::test_verification_is_bounded...`: a
  `PermissionError` reading `verify/<criterion>.json` while its runner replaced it aborted the tick. This is a
  product defect of the D24 class, and very likely the "intermittent goals failure" R13C recorded.
  - `_verification` now reads through `read_done_file`. A fresh unreadable record means "look again next tick"; one
    still malformed after 10 s counts as absent and is rescheduled.
  - Regression: `tests/test_verify_record_race.py`, with a simulated sharing violation and the legitimate collection
    path.
- **Run records** are now written atomically (`write_json_atomic`, four places in `runworker`). Before this a reader
  could see an empty file mid-write; the D108 ACP cancel test hit exactly that in its own polling.
- **Classification.** These are fixed defects. The rerun passing is not used as evidence.

## D110 — Test runs are hermetic against live NEXUS state

- **Found 2026-12-07 10:33.** While R14C, R14E and R14F were running, the live `~/.dcc/slots` became empty, and the
  cross-project cap of 2 stopped holding (three workers ran).
- **Cause.** The supervisor exports `DCC_DATA_ROOT` and other runtime variables to its runners and to the principal.
  When the dcc-auto principal ran the full suite, which it does on review, the tests inherited the live data root.
  Every dispatching test then acquired and released slots in the live `slots` folder.
- **Fix.** `tests/conftest.py` has an autouse fixture that clears `DCC_DATA_ROOT`, `DCC_PROJECT_ID`, `DCC_RUNTIME`,
  `ADCC_SLOT`, `ADCC_TASK_ID`, `ADCC_ROLE`, `ADCC_ATTEMPT`, `ADCC_DONE_FILE`, `ADCC_STATE_DIR`, `ADCC_BROKER_PIPE` and
  `ADCC_BROKER_CLIENT` for every test. Tests that need a data root set their own, as they already did.
  - Regression: `tests/test_hermetic_env.py`. It passes even with `DCC_DATA_ROOT` pointing at the live root.
- **Live remediation.** The slot records of the two live runners (R14E pid 98384, R14F pid 119352) were restored
  with pid and creation time. QACP1 then waited for a free slot as the cap requires.
- **Disclosed.** R14C's second attempt ran over the owner's cap (three workers) until it ended. Worker prompts
  already said to unset these variables. Prompts are not enforcement; the fixture is.

## D111 — ACP fixes from the first live run (QACP1)

- **Live run.** QACP1, attempt 1, 10:44:37–10:49:18 UTC, on the real `kilo acp` 7.8.40 and the authorized
  `deepseek/deepseek-flash` route.
  - The turn completed (`end_turn`), session `ses_dafe4c56…`, inside the owned job, with the dedicated Python on
    PATH.
  - Events are attributed to provider `acp` and model `deepseek/deepseek-flash`, from the NEXUS-pinned config.
  - Five edits were allowed inside the workspace (the test file and the report).
  - **Fourteen command requests were denied as `missing_cwd`:** Kilo sends execute requests without a working
    directory. The worker therefore could not run pytest, commit, or write the done file outside its workspace, and
    the attempt ended WORKER_STOPPED (exit 0, no done file).
  - **19,741 events** were stored for the 5-minute turn, 18,766 of them `reasoning.observed` (one per streamed
    chunk).
- **Fixes.**
  1. `workspace_policy(..., session_cwd_default=True)` (ACP dispatch only) allows a cwd-less command as running in
     the session cwd, which NEXUS sets to the workspace in `session/new`. The reason is recorded as
     `cwd_session_workspace`. An explicit cwd outside the workspace is still denied, and the strict default is
     unchanged.
     - **Disclosed:** in mode0 a command at Medium can still change directory itself. The cwd rule was never a
       confinement boundary (D95).
  2. ACP uses the workspace done file (`.nexus-done.json`), collected after the run, as agy and Codex do.
  3. The `acp` normalizer coalesces consecutive `reasoning.observed` chunks into one event (`ctx.acp_coalesced`
     counts them).
- **Tests:** a policy test with the explicit-outside refusal kept, and normalizer coalescing.
- **Status.** ACP is *execution compatible with gaps fixed*. It is not operationally qualified until QACP1 completes
  end to end.

## D112 — Groq: the free tier does not fit agent workers; owner credential store and NEXUS free-only guard (GROQ §10–§15)

- **Verified facts** (`console.groq.com/docs/models` and `/rate-limits`, 2026-12-07):
  - `openai/gpt-oss-120b` and `openai/gpt-oss-20b` are production models: 131,072 context, 65,536 max output.
  - `qwen/qwen3.8-27b` is a **preview** model ("evaluation purposes only"): 16,384 max output.
  - Free plan, all three: **30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD**. At the limit the API returns 429. The Free
    plan has no payment method, so it cannot bill.
- **Measured fit.** Kilo agent requests in NEXUS's own R14 and R15 runs (507 steps, usage events): smallest about
  22,000 input tokens, median about 102,000, p90 about 210,000. Every Kilo request would exceed the 8,000 TPM limit on
  its own, so **Groq Free cannot run Kilo coding workers**, direct or through OmniRoute (same account limits).
  It suits only single bounded requests under about 7,000 tokens: a review of a small diff, a docstring, a focused
  question.
- **Owner credential store** (`credstore.py`, `dcc credentials set|status|remove`):
  - the owner pastes the key into a `getpass` prompt in their own terminal (no echo, no history);
  - it is refused inside workers and principals;
  - it is stored DPAPI-encrypted in `<data root>/credentials/` (Medium NWNR, closed to Low);
  - status shows names only.
  - **Disclosed:** DPAPI does not protect against same-user Medium processes (N1).
- **Free-only inference guard** (`inference_guard.py`, loopback):
  - **Caller:** a per-run token bound to one provider and one pinned model; workers get the token, never the key.
  - **Endpoint:** only `POST /v1/chat/completions`. An exact model match is required, and the routing and fallback
    fields `models`, `route`, `fallbacks`, `provider`, `transforms` and `extra_body` are refused.
  - **Local limits:** a per-request token budget, and per-minute and per-day request and token counters with a 10%
    reserve. Refusals spend no provider quota.
  - **Upstream:** one upstream, no retry, never another provider.
  - **Attribution:** the response's model is checked, and a mismatch is withheld.
  - **Audit:** content-free.
  - **Disclosed:** responses are forced non-streaming (needed to verify model and usage).
  - Usable for direct providers and, later, in front of an OmniRoute endpoint.
  - **Tests:** 16, against a mock upstream; no live inference.
- **Not done:** the guard service command and a bounded live qualification. Both wait for the owner's key and the
  owner's authorization of one synthetic request-sized task.


## D113 — Universal provider usage policy: groundwork (BILLMODES)

**Owner mandate BILLMODES (permanent).** Every provider is governed by two independent facts:

- the owner's **usage mode**: `disabled`, `free_only`, `paid_uncapped` or `paid_capped` (with optional per-task,
  daily and monthly budgets);
- the provider's **billing mechanism**: `free_tier`, `prepaid`, `pay_as_you_go`, `subscription` or `local`.

**Decision (this step).** `src/command_center/provider_policy.py` holds the policy model and admission.

- **Limits are data, never code.** Each model's limits carry their `source` and `as_of`, and may be refreshed from
  `x-ratelimit-limit-*` response headers.
- **Admission outcomes:**
  - `never_fits`: the request exceeds the context window, the maximum request size, the maximum output, or (in
    free-only) the tokens-per-minute limit on its own. It fails at once, with no retry, truncation or substitution.
  - `wait`: a minute limit would be crossed.
  - `disabled`: in free-only, the daily free reserve is reached; there is no paid fallback.
  - `budget`: a paid_capped estimate, counting in-flight requests, would cross a budget. A capped route without
    configured pricing is refused.
- **Validation** refuses unsafe combinations:
  - a paid mode on a free tier;
  - free-only on pay-as-you-go without a confirmed free allowance;
  - budgets outside paid_capped.
- A dated **temporary override** applies on its own date only.
- **Legacy routes:** a provider with no policy entry is admitted unchanged, so DeepSeek on prepaid credits through
  Kilo keeps its behaviour.
- **Budgets are estimates;** provider billing is authoritative.

**Tests:** `tests/test_provider_policy.py` (8).

**Not yet done:**
- wiring it into `inference_guard.py` (the draft replaces the guard's own counters);
- the owner-only `set_provider_policy` command with audit;
- the providers API and settings UI (SETUI);
- R17A's researched facts for Groq paid and Flex, and DeepSeek.

No paid inference, account change or billing change is made or authorized by this step.

## D114 — Filesystem boundary for Kilo workers after the profile-root search (RGSEARCH)

**Incident (2026-12-07, about 14:01–14:15 UTC; evidence in EVIDENCE.md, "RGSEARCH").** A Kilo session launched by
**Trae** (`kilo.exe serve --port 0`, a child of `Trae.exe`, working directory the owner's Formatting project; not a
NEXUS process: NEXUS starts only `kilo run --dir <worktree>` and never `kilo serve`) called the grep tool with
`path` set to the Windows profile root. It was searching for the text of the content-free guard's own refusal
("CONTENT-FREE GUARD unavailable"). ripgrep walked the profile and hydrated cloud-only files from the corporate
OneDrive.

**Causes (verified):**

1. The guard plugin starts bare `python`. That resolved to the Microsoft Store alias, broken since the 23:31 UTC Store
   update (D99), so the guard was "unavailable".
2. In that state the guard refused only shell calls and marker-named calls. grep, glob and list with a plain path were
   never checked.
3. The owner's global Kilo config has `external_directory: allow`, so Kilo's own external-path prompt did not stop
   the call.
4. The refusal text invited the agent to search for it.

The stored tool result shows that the model received only `[content_free: output withheld - sanitizer unavailable]`:
no matched lines or file contents reached the provider. The hydration was local reading by ripgrep.

**Decision.**

- **`src/command_center/kilo_plugins/nexus-path-boundary.js`** is pure JavaScript (no Python, no network, no
  enumeration) and fails closed. Before a tool runs, it refuses:
  - any filesystem or shell tool when the session directory is a broad root (an incorrect working directory);
  - recursive tools (grep, glob, list, codesearch) and recursive shell commands (rg, grep -r, findstr /s,
    Get-ChildItem -Recurse, dir /s, tree, find, robocopy, xcopy) aimed at a broad root;
  - any tool or command naming a path inside a protected user tree.

  **Broad roots:** a drive root, a UNC share root, `X:/Users`, any profile root, and the protected trees.
  **Protected trees:** `OneDrive*` of any profile, the environment's OneDrive roots, and Documents, Desktop,
  Downloads, Pictures, Videos and Music.

  Targets are judged lexically first, so a protected name is never touched on disk. Then the real path of the deepest
  existing ancestor is judged, which covers junctions, links, `..`, 8.3 names, `\\?\` and Git Bash forms.

  **Owner authorization:** an external path is allowed when listed in `nexus-path-boundary.allow.json` next to the
  plugin. Drive roots, `X:/Users` and profile roots can never be authorized. Only the plugin is exported, because
  Kilo calls every export as a plugin.
- **Every NEXUS-launched Kilo worker loads it** (`path_boundary.py`):
  - mode0 cloud workers, through a per-run `KILO_CONFIG` overlay that adds only the plugin (Kilo merges it over the
    owner's global config, verified with `kilo debug config` 7.8.40);
  - restricted workers and ACP runs, through `mode1_kilo_config` / `acp_kilo_config`;
  - local routes, through `localroute.kilo_config`.

  The plugin is served from the immutable runtime snapshot, so a worker cannot edit it. The run record carries
  `path_boundary`. The plugin was verified to import and refuse under Kilo's own Bun runtime (1.4.4).
- **Content-free guard template** (`templates/hooks/content-free-guard.js`):
  - it prefers `ADCC_GUARD_PYTHON`, then the dedicated runtime, then `python`;
  - listing tools always go to the shared check, and are refused when that check is unavailable;
  - the refusal tells the agent not to search for the message.
- **Shared privacy rules** (`privacy/privacy_rules.py`):
  - recursive content searches (rg, grep -r, findstr /s, Select-String -Recurse) count as enumeration;
  - a drive root, `X:/Users` and a profile root are user targets.
- **Not changed (the owner's, recommended in the report):**
  - the global `~/.config/kilo/kilo.jsonc` (`external_directory: allow`);
  - the installed global guard plugin, which comes from the Formatting project and uses bare `python` and a
    hardcoded marker list;
  - the Formatting project's own privacy-rules copy.

  NEXUS worker configs keep `external_directory: allow` until R18A names the exact external paths that workers
  need (done file, broker, dedicated Python). A pattern allowlist without that list would break workers mid-run.
- **Limits (disclosed):**
  - The plugin is an in-process guard of the agent harness. A shell command can hide a path (variables, encoding)
    from any text check.
  - OS-level containment remains restricted-workers (Low integrity). Low can still **read** unlabeled user folders:
    G21 labels cover only credential folders.
  - Sessions started outside NEXUS (Trae, the Kilo extension) get the boundary only if the owner installs the plugin
    globally.

**Tests:**

- `tests/test_path_boundary.py` (6):
  - 20 refusals, including the incident, an incorrect working directory, traversal, Git Bash, `\\?\`, `~`, OneDrive,
    Documents, rg, Get-ChildItem -Recurse, `$env:USERPROFILE`, `dir /s C:`, a shell working directory, and
    `rg ..\..\..`;
  - a junction to `C:\Users`;
  - 16 legitimate project calls that must pass, including the done file outside the worktree and one named file
    under the profile (D26);
  - owner-authorized and unauthorizable allow entries;
  - wiring for all four config paths.
- `tests/test_privacy.py`: recursive-search refusals and legitimate project searches.


## D115 — Principal-led delivery (LEAD) and the supervisor-owned merge gate (SD43)

**Owner mandate LEAD (2026-12-07 18:30Z).** The principal takes charge as lead engineer and architect and drives
NEXUS to an end-to-end build, through NEXUS missions and DeepSeek workers wherever possible. Every earlier constraint
stays in force: no billed routes without authorization (D14), security profiles, no push, and owner-only decisions.

**Finding on taking charge (corrected after the Windows event log was read).**
- dcc-auto had been paused since 16:53 UTC. Its principal merged R16A into main (`d6db904`) and paused dispatch, as
  D5 requires. It then started the full suite as a background task inside its own activation, kept the session open
  (keep-alives until 16:55:29) and waited.
- At 16:55:50 the owner restarted the computer from the Start menu (System log: User32 1074, Kernel-Power 109; the OS
  started again at 16:56:47). The suite died at 16 %, together with the activation, both supervisors and the keeper.
- **NEXUS does not start at logon:** MORN forbids startup-policy changes without authorization. The services were
  therefore down until the principal restarted them at 19:08 (about 2 h 13 min), and the pause stayed.
- The "re-run the tests on the merged result" step was owned only by an activation. That activation holds the lease,
  keeps a costly session open while waiting, and dies with the session (crash, timeout, reboot).

**Decision: the supervisor owns the merge gate.**
- **Request.** `ORCH gate --task <ID> [--note]` records a request for the current base head under `<state>/verify/`
  and returns at once.
- **Run.** On its next tick the supervisor runs the gate through the existing verification runner, which has a
  detached owned job, a timeout and a CANCEL flag, and runs at Low in a fresh clone under restricted-workers. One
  verification runs at a time per project.
- **What it runs.** The owner's `merge_gate` (`argv`, `timeout_s`), validated like `goal_verifications`; otherwise
  `<service python> -m pytest -q -p no:cacheprovider` with a 90-minute bound. The principal's request never supplies
  the command.
- **Environment.** Hermetic: `DCC_DATA_ROOT`, `ADCC_ROLE` and `ADCC_TASK_ID` are removed (D110), and the service
  interpreter's test site is added.
- **Binding to the candidate (SD43).** The base head and the integration checkout's tracked-file state are recorded
  when the gate starts and when it ends. The verdict is:
  - `passed` only when the exit code is 0, the head is unchanged and the checkout is clean both times;
  - `invalidated` when the head moved (before or during the run) or there were uncommitted tracked changes;
  - `failed` otherwise.
- **Reporting.** `gate_finished` is emitted exactly once, carrying verdict, reason, exit code, heads, tree states,
  duration and the suite's last line. It is a principal trigger (`TRIGGER_KINDS`), so the principal wakes even
  while dispatch is paused, sets MERGED or reverts, and resumes.
- **Prompt.** The principal prompt (template and the dcc-auto rendering) now says: commit the merge, run
  `ORCH gate`, end the activation, and never background a long suite.
- **Also (R16A finding):** the principal's session-id write to `<state>/config.json` is now atomic. A concurrent
  reader saw an empty file, which caused the `test_goals` flake.

**Tests:** `tests/test_merge_gate.py` (4):
- a passing gate requested by a process that exits at once, bound to the head with a clean tree, reported exactly
  once and triggering the principal;
- a failing suite;
- uncommitted changes, and a head moved before the start, each invalidating the gate;
- a hermetic environment, and a command that never comes from the request.


## D116 — Workers reach only the lane locks, through an entry point the privacy guard can judge (SD44)

**Finding (R16A, R16B; reproduced).**
- Workers were told to run `<python> <runtime>/orch.py heavy acquire ...`.
- The content-free guard judges a command by the script it runs and scans that script's whole text.
- `orch.py` legitimately contains housekeeping code that walks folders near home references, so every lane request
  was refused as "recursive enumeration of the user profile root (inside a script the command runs)".
- Reproduced against the guard that mode0 workers actually load: the owner's global plugin, which uses the Formatting
  project's `content_free.py`.
- Workers correctly did not work around the refusal, so long suites ran without the heavy lane.

**Decision.**
- `src/command_center/worker_cli.py` is a 20-line entry point that accepts only `heavy acquire|release|show
  [--lane native]` and delegates to `orch.main`. Anything else exits 2.
- `make_task` renders `{ORCH}` in worker prompts as this file. The guard now judges exactly what runs, and its verdict
  is `allow` (verified with the owner's guard).
- Workers lose access to the rest of the supervisor CLI (least privilege).
- The guard itself is not changed or weakened (GROQ §9).
- Project configs `dcc-auto` and `nexus-r6-units` now name the dedicated runtime as `python`: prompts still named the
  Store alias. Backups were kept.

**Tests:** `tests/test_worker_cli.py` (3):
- lane acquire, show and release work, and every other command is refused;
- the entry point contains no folder-walking code;
- prompts name the entry point.

## D117 — Owner-adjustable runtime settings from the apps (SETUI, permanent)

**Decision.**
- **Registry.** `src/command_center/runtime_settings.py` holds a typed registry of the project runtime settings the
  owner may change: type, bounds, group (recovery, autonomy, resources) and label. It covers the SETTINGS_AUDIT gaps
  #8, #9 and the resource keys:
  - retries, backoff, network wait and probe hosts;
  - timeouts, stall detection, lease staleness and overrun;
  - the principal breaker and housekeeping;
  - `auto_architect`, goal continuation and its limits, write-scope enforcement;
  - local RAM floor and visual storage.

  Owner-authority keys (provider permissions, security profile, allow-lists) are excluded by test and keep their own
  flows (D72).
- **Command.** The owner-only command `set_runtime_settings {settings, reason}` is validated on submission and again
  at execution. It writes `<state>/config.json` atomically and applies on the next tick, without a restart. It is
  audited by the command store and a `runtime_settings_changed` event; the result carries the previous and new
  values. Mobile may send it at the gateway's `restricted` tier.
- **API.** `GET /v1/projects/{id}/settings` returns the registry with effective values and defaults, so the desktop and
  mobile controls are built from data.

**Tests:** `tests/test_runtime_settings.py` (4):
- the owner path, applied without a restart and audited;
- invalid and unregistered settings refused, including owner-authority keys;
- a principal is refused;
- the API reports effective values.

### Addendum to D113 — provider policy wired (recorded with D117)

- **Guard.** `inference_guard.py` now admits every upstream call through `provider_policy.admit`:
  - `never_fits` returns 413;
  - `wait` returns 429 with `Retry-After`;
  - `budget` returns 402;
  - `disabled` returns 403.

  In-flight estimates are reserved, and released on every error path. Limits are refreshed from response headers.
  Usage windows count the larger of the actual tokens and the requested budget (conservative on free tiers).
- **Command.** The owner-only, desktop-only command `set_provider_policy {provider, entry, reason}`:
  - writes `<data root>/providers.json`;
  - refuses any entry that `provider_policy.validate` rejects, and any credential-shaped field;
  - is audited by `provider_policy_changed`.

  It has no gateway tier: enabling paid inference from a phone waits for the passkey step-up (MB4).
- **API.** `GET /v1/providers` returns each policy's effective mode, mechanism, budgets, models and problems
  (credential names only).
- **Tests:** guard 16 (policy in the providers.json shape), policy 8, command 3.
- **Not done:** the guard service command and the bounded live Groq qualification, which still wait for the owner's
  key and authorization.


## D118 — Worker working directories are validated at creation, launch and in the runner (R18A R1, R4)

**Finding (R18A, DeepSeek audit merged in dcc-auto).**
- A task's `worktree` was never validated. `ensure_worktree` accepted any existing path, and a relative value such as
  `"."` became the supervisor's own directory for mode0 Kilo, agy, Codex, ACP and local routes (F1, F2).
- For ACP the same value is also the confinement root of the permission policy (F4).

**Decision.**
- `orch.worktree_refusal(path)` requires an absolute path that is none of the following:
  - a drive or share root;
  - `X:/Users`;
  - a profile root;
  - inside a `OneDrive*` or personal folder (Documents, Desktop, Downloads, Pictures, Videos, Music) of any profile.
- **Where it is called:**
  - `add_task`: refused at creation, before any worktree, runner or record exists;
  - `ensure_worktree`, at launch: dispatch fails with `worktree_not_confined`;
  - `runworker`: a tampered `tasks.json` is caught before the agent starts;
  - `run_acp_task`, which also requires an existing directory before the policy is built (R18A R4).
- Containment inside `worktree_parent` is **not** required: an owner's explicit `--worktree` elsewhere stays
  possible.

**Tests:** `tests/test_worktree_validation.py` (16):
- 13 unconfined forms refused;
- the profile root refused, and normal absolute worktrees on C: and D: accepted;
- `add_task` refusing before anything exists, with a normal task completing;
- a tampered record refused at launch.

**Next from R18A (ranked):**
1. R2: an `external_directory` pattern allowlist per run. It needs a qualification run first, because a missing
   pattern breaks a worker mid-run. It ships behind a project setting, qualified on `nexus-r6-units`.
2. R3: plugin hardening for non-protected external paths and environment-variable reads in non-recursive commands.
3. R5: an agy boundary, or agy confined to restricted-workers (an owner decision).
4. R6: narrower principal `--add-dir`.


## D119 — Kilo `external_directory` as a per-run allowlist, owner opt-in after a live qualification (R18A R2)

**Decision.**
- `path_boundary.external_allowlist` builds the per-run rule set. Everything is denied (`"*": "deny"`) except:
  - the task's done file;
  - the heavy and native lane locks and their queue folders;
  - the NEXUS module folder (`worker_cli.py`, `native.py`);
  - the privacy guard folder;
  - the dedicated Python;
  - `%TEMP%`.
- The mode0 overlay carries it under `permission.external_directory` when the project's owner setting
  `kilo_external_allowlist` is on (registry group `security`, D117). It is off by default.
- Run records carry `external_allowlist: true|false`.
- Verified with `kilo debug config` 7.8.40: the overlay's rules replace the owner's global `allow` for that run.
- **Live qualification** on nexus-r6-units, DeepSeek mode0 Kilo, with the principal's auto-activation off through
  D117 for the run:
  - **QEXT1** (`a1a8609`):
    - a worktree read succeeded;
    - `read C:/Windows/win.ini` was **refused** (`{"permission":"external_directory","pattern":"*","action":"deny"}`);
    - heavy acquire and release through `worker_cli` returned exit 0;
    - **defect:** the exact-file rule for the done file did not match, because Kilo evaluates the file's folder, and
      the `write` tool was denied. The worker wrote the done file through a shell `python -c` and disclosed it, which
      demonstrates the known shell residual.
  - **Fix:** the done folder's glob (`<state>/done/*`) is allowed. That folder holds only done files, and the
    supervisor accepts one only for the task and attempt it dispatched.
  - **QEXT2** (source tree, `--runtime dev`): the external read was refused, and the done file was written with the
    `write` tool. **Qualified.**
  - Both qualification tasks were cancelled; their branches are unmerged and their evidence is in EVIDENCE.md.
- The path-boundary plugin stays the independent second control. ACP keeps `deny`, and restricted workers keep
  their own config.

**Tests:** `tests/test_path_boundary.py`:
- deny by default, with exactly NEXUS's paths allowed;
- the overlay carries the rules;
- with the setting off, the overlay has no permission block.

## D120 — `dispatched` is exactly-once and survives a supervisor kill mid-dispatch (A08)

**Finding (gate run of D119, crash-injection test).**
- After six hard kills, task C5 had `attempts = 1` but no `dispatched` event.
- A kill between the runner spawn and the emit was recovered as "runner adopted", which emits only
  `runner_adopted`, so the dispatch record was lost.

**Decision.**
- `emit_dispatched` derives the event id from the dispatch intent persisted before the spawn (attempt and
  `started_epoch`, in the normal event-id time format, so ordering is unchanged) with `once=`.
- It is called on the normal path and on both recovery paths where the runner did start (adopted, or record present).
- A dispatch that never started is still requeued without an event.

**Tests:** the crash-injection test passed 5 of 5 repeated runs after the fix; state invariants pass.


## D121 — Checkpoint resume and worktree restore wired (R19A; GROQ §11)

**Context.**
- R19A (DeepSeek, merged in dcc-auto and integrated as `3197289`) delivered:
  - the operation plans and validators;
  - `SCHEMA_V6_DDL`;
  - the refusal codes `discard_unconfirmed` and `rescue_ref_failed`;
  - an idempotent `record_operation`.
- The protected wiring is the principal's.

**Decision.**
- **Store v6.** `MIGRATIONS[6] = checkpoints.SCHEMA_V6_DDL` widens the `checkpoint_operations.kind` values; the legacy
  `restore` rows stay readable.
- **Owner-only commands** (`commands.OWNER_ONLY`), executed by the supervisor (`orch.execute_checkpoint_op_command`).
  Every outcome is recorded once per command id.
  - `checkpoint_resume {checkpoint, prompt}` is non-destructive. When `validate_resume` passes, the task becomes
    CONTINUE on the checkpoint's session (`resume_session`), with the owner's instruction as the continue prompt. The
    next attempt runs `kilo run -s <session>` in the unchanged worktree.
  - `checkpoint_worktree_restore {checkpoint, confirm, discard_worktree_changes, reason}` is destructive.
    `plan_worktree_restore` first creates and verifies `refs/nexus/rescue/<checkpoint>-<stamp>` (a `git stash create`
    commit when the tree is dirty). Only then does `git reset --hard <checkpoint head>` run. The task state is
    unchanged, and a failed reset reports the rescue ref.
- **Live state for the gates (caller-assembled, as R19A requires).**
  - `current_event_seq` is the last NEXUS-recorded event **of this task's session**. The checkpoint stores the
    project-wide mark at capture; a project-wide live mark would refuse every resume in an active project.
  - Transcripts are observed with `os.stat` only.
  - Kilo keeps every session in one shared `kilo.db`, whose size and time change with any session. There the
    session-event proof is the authority, and the recorded metadata is passed through.
  - **Disclosed limit:** a session continued outside NEXUS (an IDE) is not visible to that proof.
- **Not yet:**
  - fork, which needs a new task, branch and worktree plus a provider fork (next);
  - the desktop UI (CheckpointsPanel still says that restore and fork are unavailable): a worker mission after fork.

**Tests:** `tests/test_checkpoint_wiring.py` (10), including:
- store v6;
- an owner resume becoming a new attempt on the recorded session, with the operation recorded;
- resume refused without an instruction (`prompt_required`) and after the worktree moved (`worktree_moved`);
- restore refused without the discard acknowledgement, with nothing changed;
- restore with the acknowledgement resetting to the anchor, with the dirty state recoverable from the rescue ref.


## D122 — Owner decisions carried out under PERMIT: logon start, owner-wide Kilo boundary, Antigravity confinement

> **Correction (D151, 2026-12-09):** item 2 below (the global NEXUS plugin and the global `external_directory: ask`)
> interfered with the owner's other projects and was reverted. NEXUS never writes to the global Kilo config.

**Owner mandate PERMIT (2026-12-07 22:33Z):** permission for everything the principal can do on the "Waiting on you"
list.

**Carried out.**
1. **NEXUS starts at Windows sign-in.**
   - A per-user Startup-folder shortcut, `NEXUS keeper.lnk`, runs `pythonw.exe ~/.dcc/bin/dcc.py keeper run`. It is
     windowless (SILENT), and the keeper refuses a second instance (tested against the running keeper:
     "keeper already running", exit 0).
   - The keeper restarts every supervisor that was running without a stop request, and the API while its keep
     marker exists (D99).
   - No administrator rights, no registry, no scheduled task, no service. Removal: delete the shortcut.
   - Not yet observed across a real reboot; verified at the next owner sign-in.
2. **The owner's own Kilo sessions** (Trae, the Kilo extension):
   - `~/.config/kilo/plugin/nexus-path-boundary.js` is installed: a copy of the qualified NEXUS plugin, loaded first
     (`kilo debug config`). Under Kilo's Bun it refused a profile-root grep and allowed a project grep.
   - The global `~/.config/kilo/kilo.jsonc` `external_directory` changed from `allow` to `ask` (backup
     `kilo.jsonc.bak-20261207-permit`). Interactive sessions now ask before leaving their project.
   - Running Trae Kilo servers apply both after a Trae restart. The global copy does not update itself; the
     principal refreshes it when the plugin changes.
   - Because headless workers cannot answer `ask`, `kilo_external_allowlist` (D119) was first enabled for every
     NEXUS project:
     - dcc-auto and nexus-r6-units through the owner command;
     - the idle dcc, toy-calc and nexus-m1-qual through their state config (backups kept), effective when they next
       run on a current runtime.
3. **The Formatting guard's interpreter** needed no change. The Formatting project had already reworked its guard
   at 17:18 for the incident: an absolute `.venv-ocr` interpreter first (present), search and list tools always
   checked, and broad roots refused in JavaScript.
4. **Antigravity is confined.** An authorized agy task is refused at Medium (`agy_requires_restricted_workers`).
   It runs only under restricted-workers, unless the owner sets the new owner-authority key `agy_mode0_allowed: true`
   in the installation file (R18A R5, option B). Codex stays MXC-only (D100).

**Still the owner's.**
- **Groq:** no key is stored (`dcc credentials status`: none). The owner enters it with `dcc credentials set groq`.
  The first bounded free request follows, with the D113 free-only policy.
- **Visual sign-off:** after R21A.

**Tests:** `tests/test_agy_dispatch.py` (11), including the Medium refusal, and the existing dispatch tests with the
explicit opt-in.


## D123 — Service keys and the NEXUS services are managed from the app, on any installation (APPCTL)

**Owner mandate APPCTL (permanent, 2026-12-07 23:17Z):**
- every API key for a service NEXUS uses is entered and saved in the app;
- everything NEXUS needs to run (keeper, API, supervisors, start at sign-in) can be started, stopped and configured
  from the app, on any computer.

**Groq check, same message.**
- The key is present (`groq`, saved 23:12:13Z by the owner).
- The policy was set through the owner command `set_provider_policy`: `free_only` on `free_tier`, model
  `openai/gpt-oss-20b`, documented limits.
- The single authorized request first returned **403** in 0.08 s with no tokens spent. Groq's Cloudflare front
  refuses the default `Python-urllib` agent (error 1010, verified without a key: the default agent gets 403, a named
  agent gets 401). The guard now sends `User-Agent: NEXUS-inference-guard/1.0` (test added).
- The retried request: **200**, 0.39 s, attributed model `openai/gpt-oss-20b`, 81 + 40 tokens on the free tier,
  audit content-free.
- The reply text was empty because the reasoning model used 34 of the 40 output tokens. Callers must budget output
  for reasoning.

**Decision.**
- **Keys.**
  - The desktop's `credential_set(name, key)` passes the key only to the launcher's **standard input**
    (`dcc credentials set <name> --stdin`): never in argv, never through the HTTP API (which the mobile gateway
    fronts), never in a command record or a log.
  - The launcher encrypts it with DPAPI in the Medium, no-read-up `credentials/` folder (D112).
  - `credential_services` lists the known services (`credstore.SERVICES`: DeepSeek, Groq, OpenRouter) with
    presence; `credential_remove` removes one. Desktop only.
- **Keys reach workers per route.** `orch.route_credentials`: a key saved in the app for the worker's provider route
  is set in that run's environment (overriding an inherited value) and recorded by variable name only
  (`credentials_injected`). Without a saved key, the existing behaviour (an inherited variable or the harness's own
  sign-in) is unchanged. A key never reaches another route.
- **Services.**
  - `dcc service autostart on|off|status` writes or removes the per-user Startup shortcut. It runs the windowless
    twin of the service interpreter with this installation's launcher, `keeper run`, and enables the keeper.
  - All paths are derived from the installation: the Startup folder from `SHGetFolderPath(CSIDL_STARTUP)`,
    PowerShell by its absolute system path.
  - The desktop's `dcc_control` gains `keeper_enable|disable|status` and `autostart_on|off|status`, beside the
    existing supervisor and API actions.
  - On a new computer the owner starts the desktop app, which can start the API, and turns on "Start NEXUS at
    sign-in" in Settings.
- **The screens** (Settings: keys form, keeper and sign-in controls) are delegated as mission R22.

**Tests:** `tests/test_appctl.py` (3):
- a piped key is stored encrypted and never echoed, empty input is refused, and remove works;
- a saved key reaches only its route and wins over an inherited value, with no injection without an installation;
- the sign-in shortcut is created and removed with installation paths, in a temporary Startup folder with the keeper
  start stubbed.

Also the guard user-agent test. The Rust code compiles (`cargo check`).


## D124 — Architecture direction for a self-sufficient, multi-device NEXUS (PORTABLE)

**Owner mandate PORTABLE (permanent, 2026-12-07 23:40Z).** NEXUS is for many computers, not this one:
- it sets itself up after installation;
- the user configures it their way, enters keys in the app, and links or syncs with their tools (Kilo, Trae, others);
- a phone with the mobile app pairs and syncs with the desktop;
- all of it is user-friendly.

**Principles. Every new or changed feature must satisfy them; review rejects work that does not.**
1. **Nothing machine-specific in code or committed config.** User names, absolute paths, tool install locations,
   ports and interpreter aliases come from:
   - discovery (D59 host profile);
   - a setting with a safe default;
   - or a guided step.

   Paths are derived from the installation, as with the D123 sign-in start. R23A inventories every current
   violation.
2. **A first-run wizard in the desktop app.**
   - The steps: runtime check, data root, tool discovery and linking, service keys (D123), first project, services
     and the start at sign-in, phone pairing.
   - Each step detects state first, offers one action, and explains a failure in plain words.
   - Every step is re-runnable from Settings. No terminal step remains for a normal user.
3. **Linking, not assuming.**
   - Harnesses (Kilo, Claude Code, Codex, Antigravity, local runtimes) are found by bounded discovery of known
     per-user locations and PATH, never a profile-wide search (RGSEARCH).
   - The chosen binary, version and sign-in or key status are stored per host.
   - Projects refer to a linked harness, not a path. The Kilo path inside a Trae extension, for example, becomes a
     discovered link.
4. **Keys and spending stay owner-only.**
   - Keys are entered in the app, travel on stdin, and are stored with DPAPI (D123).
   - Billing modes (D113) need the owner's explicit choice on each installation. A fresh installation starts with
     every billed route disabled (D14).
5. **Every service is operable from the app:** keeper, API, supervisors, sign-in start (D123), runtime updates
   (snapshot and promote as an app action), and diagnostics.
6. **Phone pairing as a user flow.**
   - Install the mobile app, scan a QR code shown by the desktop, compare the device code (D84), sync.
   - The network path (LAN, Tailscale Serve, or another tunnel) is a choice the owner makes once in the app, with
     its security trade-offs shown. Remote access stays off until chosen (D52).
7. **The runtime travels with the product.** Today the dedicated Python under `~/.nexus-tools` was set up on this
   computer (D99). A distributable NEXUS bundles or provisions its runtime itself. The **installer and distribution
   remain unauthorized (C1)** until the owner decides; this design keeps them a packaging step, not a rewrite.

**Plan.**
1. R23A (DeepSeek, read-only): portability and first-run audit, with a gap list ranked by user impact.
2. The principal designs the wizard and the link model from it, then splits the work: the protected backend
   (host links, project→link, runtime provisioning) to the principal, the wizard and pairing UI to workers.
3. A qualification on a clean Windows user account or a second computer (HO2, owner action) proves the result.


## D125 — The sign-in start stays on; one real sign-in qualifies it (DECIDE8 §1)

- The owner keeps the D122/D123 sign-in start on: the Startup-folder shortcut running the keeper windowless.
- The owner performs one real Windows sign-in. EVIDENCE records the result:
  - no console window and no focus stealing (SILENT);
  - the keeper running;
  - the supervisors and the API restored.
- Until then, the sign-in start is implemented and verified only against a running keeper.

## D126 — Phone sync across networks is in scope (DECIDE8 §2; reverses the earlier v1 exclusion)

**Decision.** The phone must stay in sync with the desktop when they are on different networks. This reverses the
earlier position that internet remote access was out of version 1. The owner's hard requirements:
- **Connections:** outbound-only from the desktop. No inbound port, no port forwarding, no UPnP. The local API stays
  loopback-only.
- **Encryption:** end to end. A relay or coordination service never sees content or credentials.
- **Existing protections on top:** signed device requests, host proof, ES256 host-key pinning, rate limits.
- **Phone scope unchanged:** owner verbs only. No key entry or secret reading on the phone.
- **Free and open source first (POL1):** authenticity verified on GitHub; free tier only.
- **No agent elevation:** an administrator install is the owner's, from written steps.
- **Failure:** a lost connection is visible on both devices and queued safely, with no silent loss.

**Process.**
- Research comes first; then the owner approves the route; then NEXUS builds it.
- The recommendation is `docs/research/mobile/CROSS_NETWORK_RECOMMENDATION.md`: primary route Tailscale Personal with
  tailnet lock, Serve inside the tailnet only and port mapping off; fallback NetBird.
- **No transport work starts before the owner's approval.**
- The acceptance matrix gets a row for cross-network mobile sync.

## D127 — PORTABLE items that block the release candidate (DECIDE8 §3)

**Blocking:**
- #1: no machine-specific paths;
- #4: keys and billing owner-only (done: D113, D123);
- #5: every service operable from the app (D123, with R22A finishing the screens);
- #2: in minimal form, a first-run **checklist** screen;
- #3: **detection only**, finding each tool and showing its status;
- #6: phone pairing by QR code plus confirmation code, working across networks (D126).

**Not blocking:** the full wizard, auto-configuring tools, the bundled runtime, the installer (still not authorized,
C1).

## D128 — Delivery order to the release candidate (DECIDE8 §4)

1. R23 audit (done in dcc-auto as R23A; its gate is pending there).
2. **dcc-auto workers default to Low (restricted-workers, mode1).**
3. **DeepSeek through the inference guard**, so workers get a per-run token, never the key.
4. The cross-network mobile route: research (done), owner approval, build.
5. First-run checklist and tool detection.
6. RC qualification.

**Reason (owner).** Medium workers can decrypt the whole credential store (N1). Close that before keys and access
spread across machines and networks. LIVE_PLAN carries this order.

## D129 — Recorded write-scope acceptance; the principal has its own channel (DECIDE8 §5, owner-adopted proposal)

**Rule.**
- Any file outside a task's write scope is flagged (D72).
- An acceptance counts at the canonical merge gate (`dcc integrate`) only when it:
  - lists **exactly** the flagged files;
  - names a numbered **DECISIONS entry (D###)** that exists in the target repository.
- The owner accepts with `approve {scope: "scope:<task>", files, record}`.
- The principal accepts with the separate command `accept_scope_principal {task, files, record, detail}`. It is refused
  for any issuer except the principal and is stored with `role: "principal"`.
- **The principal no longer uses owner-only commands under a general permission.**

**Finding while adopting it.**
- After the project merged a task, R19B's base (`merge-base(base, branch)`) equals the branch tip. The task's own
  changes vanished, so every canonical integration after a dcc-auto merge was checked **vacuously** (R19C, R20A and
  R20B showed 0 files).
- `integrate.task_fork` now takes the fork from the project's merge commit (its first parent). The re-run dry runs
  show 4, 10 and 10 files, all in scope.

**Retroactive record: R21A.**
- On 2026-12-07 the canonical principal accepted R21A's one out-of-scope file,
  `apps/desktop/src/views/ConnectionsView.test.tsx`, through the owner command path (`approve scope:R21A`, command
  `r21a-scope-ok`, issued by the CLI under PERMIT).
- Reason: it is the existing test of the view R21A was assigned to change, and the brief omitted it.
- Review: two assertions of the old behaviour (no level rows) were replaced by five assertions of the required
  explicit "unknown" row; the unrelated measured-detail assertion was kept. No assertion was weakened beyond the
  required behaviour change.
- R21A entered canonical through the dcc-auto merge commit `3aca526`. After deployment, the principal re-records the
  acceptance as `accept_scope_principal {task: R21A, record: D129}` so the task record names this entry.

**Tests:**
- `tests/test_integrate.py`: a record is required, a record missing from DECISIONS is refused, exact files are
  required, the principal's recorded acceptance merges, and an already-merged task is checked against its own
  changes;
- `tests/test_security_d72.py`: the principal channel refuses wrong files, a missing record and the owner issuer, and
  stores the role.

## D130 — Adapter freeze for 1.0 (DECIDE8 §6)

**Frozen for 1.0** (changes are only fixes, with tests and a DECISIONS entry):
- **Kilo with DeepSeek**: `kilo run` JSON, and Kilo's ACP transport qualified in QACP1, normalizer `acp` v2;
- **Claude Code** (the principal);
- **Groq through the NEXUS inference guard** (D112, D113, D123).

**Research-only until after 1.0:**
- Codex (MXC, D100);
- Antigravity (confined, D122);
- local models (D61);
- OmniRoute and other gateways;
- Pi and other lightweight harnesses.

**Also (DECIDE8 §7).** Inference-guard `allow` lines now carry the usage `mode` (test
`test_allow_lines_record_the_policy_mode`).


## D131 — Merge-check audit after the vacuous-pass bug, and its regression test (DECIDE9 §1–§2)

**Audit.**
- The scope check was re-run with the fixed fork logic (D129) over **every task merged into canonical** since the
  principal took charge: R15A–R21A, which covers both canonical merges made after R19B introduced the bug.
- Per task: files, out-of-scope files, flagged files, acceptance.
- Result: **no unaccepted out-of-scope file.** The only out-of-scope file is R21A's
  `apps/desktop/src/views/ConnectionsView.test.tsx`, accepted by the **principal** with record D129.
- The full table is in EVIDENCE.md ("DECIDE9: merge-check audit").

**Regression.**
- `tests/test_integrate.py::test_d131_a_project_merged_task_with_an_out_of_scope_file_is_flagged_and_an_in_scope_one_passes`:
  - bad path: a task merged in the project with `README.md` outside its scope is refused at canonical integration;
  - legitimate path: an in-scope merged task merges with 1 file.
- **Mutation check:** with the old fork logic (`merge-base(base, branch)`) swapped back in, the test fails
  ("DID NOT RAISE Refused"), so it would have caught the bug.

## D132 — Cross-network route approved: Tailscale Personal, free plan (DECIDE9 §5)

**Decision.**
- The owner approved the route in `docs/research/mobile/CROSS_NETWORK_RECOMMENDATION.md`: Tailscale Personal, free
  plan.
- **Non-commercial use confirmed by the owner:** NEXUS is the owner's personal project. **If that ever changes, this
  route must be re-decided before continued use.**
- No paid plan, no payment method.
- The owner performs the one-time administrator install from `docs/operations/TAILSCALE_OWNER_SETUP.md`, which
  includes the Authenticode publisher check `O=Tailscale Inc.` with status `Valid`.
- Agents never elevate and never run the tailscale CLI (D133).

**Still to build** (RC-blocking per D127 #6):
- the fixed gateway port;
- connectivity shown on both devices;
- the phone outbox with safe queueing;
- the QR pairing screen;
- a real-phone qualification across networks;
- review question 26.

## D133 — Required hardening of the Tailscale route (DECIDE9 §6–§7)

**Owner-side** (the setup steps):
- tailnet lock on, with the desktop as signing node;
- **key expiry on**;
- port mapping off (`TS_DISABLE_PORTMAPPER=true`);
- **Funnel never**, with **no `funnel` nodeAttr** in the policy; only the owner edits the policy;
- ACL: the owner's devices → desktop:443 only;
- Serve forwards **only** to the mobile gateway port (`dcc remote tailnet-expect --port N`; the local API port is
  refused).

**NEXUS-side** (`src/command_center/tailnet.py`):
- `check` reads `tailscale serve status`, `lock status` and `status` (JSON, read-only). It flags:
  - Funnel anywhere;
  - any exposed port but 443;
  - raw TCP forwards;
  - non-proxy handlers or paths other than `/`;
  - Serve to the local API port or to any port other than the approved gateway port;
  - tailnet lock off;
  - key expiry off.
- `enforce` writes an owner alert and **disables the mobile path**; `dcc remote enable` is refused while the alert is
  open; the owner acknowledges with `dcc remote tailnet-ack`.
- The keeper runs the check **at start and every 5 minutes**. `dcc remote tailnet-check` runs it on demand.
- Not installed means remote is unavailable, with no alert.
- Port mapping and the policy cannot be read by the CLI. They are listed as owner-verified, not assumed.

**Agents may not run the tailscale CLI:**
- `privacy_rules.TAILSCALE_CLI`, applied by `content_free.guard`; it cannot be wrapped;
- the path-boundary plugin shell rule, in every NEXUS Kilo worker and the owner's global copy;
- `LOW_BASH_DENY` and `LEAN_BASH_DENY`.

NEXUS's own check runs in the owner's keeper and CLI, outside any agent guard, and keeps working (test with a stub
CLI). The mobile protections stay unchanged on top.

**Threat model:** `docs/security/THREAT_MODEL.md` §7. **Re-review:** addendum in
`SECURITY_REREVIEW_PACKAGE_2026-12-06.md`.

**Tests:**
- `tests/test_tailnet.py` (4): approved configuration ok; every drift named; not installed; disable, alert, refused
  enable, acknowledge and the legitimate enable; agents refused while the keeper's check works with a stub;
- `tests/test_path_boundary.py::test_d133_agents_may_not_run_the_tailscale_cli`.

## D134 — The Principal conversation opens on the latest page (DECIDE9 §3–§4)

**Finding.**
- The desktop loaded the whole conversation, 9,000+ items in 1,000-item pages, before the first render: about 20 s in
  the real build.
- The visual driver reported "did not render" for Chat, Plan and Goal because its waits were not awaited.

**Decision.**
- `GET /v1/projects/{id}/conversation?before=<seq>&limit=N` returns the **latest** N items with seq < before, in
  ascending order, plus `earlier` and `first_seq` for backward paging. `after` polling is unchanged.
- The desktop opens on `before=<large>` and pages backwards on "Show earlier". That UI change is delegated as
  mission R25A.
- The driver gains a documented self-test switch, `NEXUS_DRIVER_SELFTEST=break-principal`, which removes the
  composer and the goal form in the page.

**Proof** (EVIDENCE):
- with the broken fixture, the three principal-mode checks **fail**;
- on the real screen, they **pass** (64 of 64).

**Tests:** `tests/test_api.py::test_conversation_opens_on_the_latest_page_and_pages_backwards`.


## D135 — Runtime ids are validated (finding during DECIDE9 deployment)

**Finding.**
- `dcc runtime promote cc6d0ac2077c/` was accepted. The id came with a trailing slash from a directory listing in the
  principal's shell.
- `resolve_runtime_id` only checked that `<runtime>/<id>/MANIFEST.json` resolves, so the promotion succeeded and wrote
  `"runtime": "cc6d0ac2077c/"` into `current.json`.
- The snapshot was correct (1773 passed, 16 skipped).

**Decision.**
- A runtime id or prefix must be lowercase hex (`[0-9a-f]{4,40}`); anything else is refused before any path is used.
- `current.json` was repaired in place to the same snapshot id, with an evidence note `repaired`.
- Principal practice: snapshot ids are read from the snapshot command's output, never typed. Two earlier wrong-id
  attempts today failed safely with "unknown runtime".

**Test:** `tests/test_appctl.py::test_d135_a_path_like_runtime_id_is_refused`. It refuses a trailing slash, a
backslash, `..` and uppercase; a proper id passes the check.


## D136 — H1 (owner daily use) before H2; order of H1 (owner mandate H1DIR)

**Decision.**
- H1 comes before the 1.0-RC work (H2).
- The phone route, Tailscale and PORTABLE work are **deferred until H1 is qualified**. Exception: the THREAT_MODEL §7
  wording fix (D140), documents only.
- **H1 order:**
  - **H1.1:** integrate R23A, R24A, R24B and R25A (gated). R22A waits for the owner's review package.
  - **H1.0:** the "Pause all autonomy" switch (D139).
  - **H1.2:** workers at Low by default (D138), after a read-only toolchain inspection of the owner project.
  - **H1.3:** project setup entirely in the app, including Git (D137).
  - **H1.4:** the owner approval step.
  - **H1.5 + H1.7:** a stable built desktop app with a Start-menu shortcut, and updates from the app (no hand-typed
    ids; the built app is part of the update).
  - **H1.6:** qualification on a **clone** of the owner's AndroidControl project
    (`C:\Users\goe\Build\AndroidControl-nexus`; the original is never modified). The owner runs it from the app; the
    principal watches and intervenes only when asked.
- **H1.6 missions:**
  - Mission 1 (qualification) is a test-verifiable change, proposed after the toolchain inspection and approved by the
    owner.
  - Mission 2 is the Bluetooth audio stutter: research first, then small changes **the owner tests in the truck**. No
    fix is claimed without that test.
- **Reporting:** after each H1 step, report what was done, the evidence, the repository, the test counts, and which
  principal (canonical or dcc-auto) did what. STATUS_AUDIT is updated after H1.6.

## D137 — Git is first-class; NEXUS merges only into an integration branch and never pushes (H1DIR §2, §5)

**Decision.**
- **Integration branch.** For owner projects NEXUS merges only into a per-project integration branch, default
  `nexus/integration`.
- **Approval.** The owner's approval in the app merges it into `main` **locally**. A rejection goes back to the
  principal with the owner's note.
- **No push by NEXUS.** Pushing is an explicit owner action: the owner Push button shows exactly which commits go
  where, asks for confirmation and is audited. It is never triggered by an agent.
- **Git in the app:**
  - register from a local repository or clone from a URL;
  - show branch, uncommitted changes, remote, ahead and behind;
  - fetch and pull, so missions start from an up-to-date base.
- **Dirty checkout.** NEXUS refuses to merge into a checkout with uncommitted owner changes, and says why.
- **Credentials.** Authentication uses the existing Git credential helper (Git Credential Manager). NEXUS stores no
  token of its own.
- **Finding G23** (FINDINGS_REGISTER): same-user Medium agents, including the principal, could use the stored Git
  credentials. It stays open until the principal runs at Low.
- **Scope.** NEXUS's own development (dcc-auto → canonical) keeps its existing procedure. This decision governs owner
  projects.

## D138 — Workers at Low before any owner project; the Low toolchain rules (H1DIR §3, H1.2)

**Decision.**
- **Workers run at Low (restricted-workers) before NEXUS touches any of the owner's personal projects.**
- **Toolchain inspection first.** The owner project's toolchain (language, build system, JDK, Gradle and Android SDK
  versions and locations, existing tests) is inspected read-only and reported first. Low qualification must cover it
  as well as NEXUS's own toolchain.
- **Caches.** `node_modules` is linked **read-only** and never relabelled. Vite and Vitest caches, Gradle
  (`GRADLE_USER_HOME` or a project cache) and Android build caches are redirected to a Low-writable folder inside the
  worktree.
- **PATH.** The Low PATH gets only the specific toolchain folders needed (Node, JDK, Gradle, Android SDK tools),
  never the owner's full PATH. A test checks the Low PATH against an explicit allowlist: no tailscale, and no adb
  unless the owner approves it separately.
- **No device access.** Workers never talk to a physical device: no adb install or shell. Installing on the device is
  the owner's.
- **Qualification before switching over:** one Python task, one desktop (vitest) task, and one build plus unit-test
  task on the owner project, all at Low.

## D139 — "Pause all autonomy": one owner switch that makes a freeze real (H1DIR §4)

**Finding (STATUS_AUDIT §D).** During the audit freeze, dcc-auto's principal created and ran R24B (03:01–03:25 UTC)
on its own.

**Decision.**
- One owner switch, **"Pause all autonomy"**, stops for **every project and every principal**, including
  dcc-auto's:
  - `auto_architect` wake-ups;
  - dispatch;
  - guarded goal continuation.
- It is persisted, audited and shown clearly in the app.
- Running tasks finish or stop through owned cancellation; nothing new starts.
- **Tests:** paused means no wake-up and no dispatch; unpaused, the legitimate path resumes.

## D140 — Small items from the audit (H1DIR "small items")

- **Keeper status.** Deliberately stopped projects show as **"stopped (by owner)"**, not "ok".
- **THREAT_MODEL §7.**
  - The tailscale CLI block is **defence in depth, not a boundary**: a same-user process can reach tailscaled's
    LocalAPI, run a renamed binary, or script it.
  - The controlling mitigations are the **ACL** and the **drift check**.
  - When Tailscale is not installed, the drift check reports **"remote: not configured, local-only"** as a normal
    state. Code change in H1.0's batch.
- **Reports** say which principal did what: the canonical principal (this session) or dcc-auto's headless principal.


### Implementation of D139 and D140 (2026-12-08, canonical principal)

**D139:**
- **Switch file.** `<data root>/autonomy-paused.json`; changes are appended to `autonomy-audit.jsonl`.
- **Owner control.** `dcc autonomy pause|resume|status`; pause and resume are refused inside agents. The desktop's
  `dcc_control` gains `autonomy_pause` and `autonomy_resume`.
- **What every supervisor checks each tick:**
  - dispatch is skipped (`paused` also covers the global switch);
  - `maybe_activate_architect` returns;
  - `maybe_continue_goals` returns.
  - Running work is untouched. An unreadable switch file counts as paused.
- **API.** `GET /v1/autonomy` is read-only; there is no write route.
- **App.** A rose banner on every screen ("All autonomy paused … Running work finishes") with a two-step Resume; the
  command palette has "Pause all autonomy" with a confirmation.
- **Tests:**
  - `tests/test_autonomy_pause.py` (3): paused means no dispatch and no wake-up, and resuming dispatches; fail
    closed; audited and refused for agents;
  - `tests/test_api.py::test_autonomy_switch_is_reported_read_only`;
  - `apps/desktop/src/shell/AutonomyBanner.test.tsx` (2).

**D140:**
- The keeper status reports `stopped (by owner)`, `archived` or `never started` for a supervisor that is down without
  needing a restart, instead of `ok`.
- The drift check reports `not_configured` with "remote: not configured, local-only" when Tailscale is not installed.
- Tests: `tests/test_keeper.py`, `tests/test_tailnet.py`.


## D141 — R22A conditions met; the AndroidControl clone and its GitHub remote (owner mandates R22GO, GHREMOTE)

**Decision.**
- **R22A** integrates only with the owner's conditions in place. They are the five no-key tests, the Tauri capability
  check (credential commands only from the local main window), the launcher argv and native-log check, and no
  length in `<name>.json`. Evidence is in EVIDENCE "R22GO".
- **AndroidControl-nexus** (`C:\Users\goe\Build\AndroidControl-nexus`) is a copy of the owner's project; the original
  is never modified.
  - It has `git init -b main`, a `.gitignore` (scout reports, `build/`, `.gradle/`, `local.properties`, keystores,
    IDE files), a secrets scan and a file list before the first commit.
  - Its `origin` is `https://github.com/GunniEinars/AndroidControl.git`, added after the first local commit.
  - **NEXUS does not push.** The owner runs the first push, which also confirms Git Credential Manager. Later pushes
    use the owner Push button (D137).

## D142 — Git identity: the owner's machine identity, and distinguishable NEXUS authorship (owner mandate GITID)

**Decision.**
- **Owner identity.** The owner set the global Git identity of this machine to `GunniEinars` /
  `194919830+GunniEinars@users.noreply.github.com` (`git config --global`, owner-authorized).
- **NEXUS authorship in owner projects.**
  - **Author:** a commit made by a NEXUS agent is authored `NEXUS (<role>)`, for example `NEXUS (principal)` or
    `NEXUS (DeepSeek worker)`, with the owner's noreply email.
  - **Trailer:** the commit carries the trailer `NEXUS-Task: <task id>`, for example `NEXUS-Task: M1-A`.
  - **Owner commits:** a commit the owner makes or explicitly claims, such as the first AndroidControl commit, uses
    the owner's identity and has no NEXUS author.
- **Implementation (H1.3/H1.4).** The worker merge and the integration-branch commits for owner projects set the
  author and add the trailer. A test checks that an agent commit cannot carry the owner's plain name. NEXUS's own
  repository (dcc-auto → canonical) keeps its existing procedure.
- **Flakiness.** Tests that fail only under CPU contention (vitest alongside pytest) are recorded as findings and do
  not block a gate that passes when rerun on its own.


## D143 — NEXUS ownership; the private off-site backup and its one scoped push exception (owner mandates BACKUP1, BACKUP2)

**Ownership (owner decision).**
- NEXUS is the owner's own personal tool, conceived and built by the owner for their own use. It is not a Verkís
  project and was not commissioned.
- It is private, all rights reserved, with no licence granted and not for distribution. `NOTICE.md` records this.
- The extraction notice's "do not push before confirmation" condition is satisfied **for a private repository only**.

**Off-site route: Option A.**
- **Remote:** `https://github.com/GunniEinars/Nexus.git` (private, SHA-1), with full history.
- **Pushed:** canonical `main` and the tag `baseline/extraction-cf7f226` only.
- **Never pushed:**
  - dcc-auto;
  - `integ/*` and the other local branches;
  - the `dccauto/*` refs;
  - `~/.dcc`;
  - gitignored files.
- **History stays as it is.** Option B (rewriting the author email) was rejected because it breaks cited commit ids.
  If GitHub refuses a push over the email in history, the principal stops and tells the owner; it never changes
  history.

**Pushes.**
- **First push:** a one-time authorization for the principal, once the gate is green.
- **Standing permission, the only exception to "NEXUS never pushes":** afterwards, the principal may push canonical
  `main` to this one remote, and only after a full green gate.
- It does not cover any other repository, branch or remote, and never a force-push.
- It never applies to the owner's own projects; those stay owner Push only (D137).

**Second copy.** One full-history bundle (`git bundle create … main baseline/extraction-cf7f226`, then `git bundle
verify`), written to a folder the owner names, for the owner's external drive.

**Scan before the first push (BACKUP1, EVIDENCE).**
- No credentials and no never-commit files anywhere in history.
- Disclosed and accepted for a private repository:
  - `goe@verkis.is` as author or committer on about 322 commits;
  - "Verkís" once, in a verbatim mandate;
  - "Teikningayfirferð" in IMPLEMENTATION_BASELINE;
  - local profile paths in reports and screenshots;
  - old session ids in three provider fixtures.

## D144 — Test gates never run concurrently: a host-wide heavy lane (owner mandate BACKUP2, "TEST GATES")

**Finding (FINDINGS G24, EVIDENCE).** On 2026-12-08, vitest run alongside pytest was starved:
- in one run, 13 full-view suites never reported and the run exited 1;
- in a rerun, one `findBy…` lookup (default 1 s) timed out in `App.test.tsx`.

Both passed when run alone. The machine was also running an unrelated heavy test job outside NEXUS.

**Decision.**
- **One host heavy lane.** `<data root>/locks/HOST-HEAVY.lock` is held for the whole of every NEXUS heavy test job:
  - the principal's `dcc gate run` (pytest → tsc → vitest → cargo, serially);
  - a supervisor merge gate (D115);
  - the promotion tests of `dcc runtime promote`.
- **Holder record.** The lock records the holder, its pid and the pid's creation time. A lock left by a process that
  has gone is reclaimed.
- **Waiting, never silently (owner mandate BUNDLE).**
  - A gate does not start while the host lane or any project's heavy lane is held. `dcc gate run` also waits while
    the host CPU is above a threshold (default 60%, `gate_max_cpu`), because jobs outside NEXUS are not seen by the
    lane.
  - **Visible.** A waiting gate writes its status to `<data root>/gates/waiting/`: who it is, lane or CPU, the
    reason, the minutes waited and the limit.
    - `GET /v1/gates` serves it read-only.
    - The app shows "gate waiting: CPU busy, n min" or "gate waiting: heavy lane busy, n min".
    - `dcc gate status` prints it.
  - **Gives up.** A gate gives up after `gate_max_wait_min` (data-root `config.json`, default 30 min) and reports
    why. `dcc gate run` exits 3 with verdict `gave_up`; a merge gate emits `gate_finished` with verdict `gave_up`.
  - **Owner override, "Run anyway".**
    - Available as `dcc gate run-anyway --reason …`, from the app banner in two steps, or as
      `dcc gate run --run-anyway REASON`.
    - It is owner-only (refused inside a worker or principal session) and audited to
      `gates/override-audit.jsonl`.
    - It waives the CPU check for the gates waiting at that moment only. It never lets two NEXUS heavy jobs overlap,
      so a lane wait has no override.
  - A worker's project `heavy_acquire` is refused while the host lane is held.
- **Result binding.** A `dcc gate run` result is bound to the head and a clean tracked tree, before and after. It is
  written to `<data root>/gates/<utc>-<head>/gate.json`.
- **vitest, sized for this host (14 cores):**
  - `pool: "forks"`, `maxWorkers: 6`;
  - `testTimeout` 15 s, `hookTimeout` 30 s;
  - testing-library `asyncUtilTimeout` 5 s (`src/test/setup.ts`).
- **Promotion and pytest.** Promotion now finds the service interpreter's test site itself. Earlier in this session,
  a promotion run without `PYTHONPATH` was refused with "No module named pytest".
- **Tests:**
  - `tests/test_hostlane.py` (7): exclusive, dead-holder reclaim, project-lane block, worker lane, a gate that
    waits for the lane then gives up and later passes;
  - `tests/test_merge_gate.py`: waits for the host heavy lane and then runs; waits visibly, then gives up with the
    reason;
  - `tests/test_hostlane.py`: a CPU wait times out and reports; the owner override lets the waiting gate run, is
    audited and is refused for agents;
  - `tests/test_api.py::test_waiting_gates_are_reported_read_only`;
  - `apps/desktop/src/shell/GateBanner.test.tsx` (4).
- **Promotion fix.** The two R22GO Tauri source checks skip in a runtime snapshot, which carries no desktop sources;
  the repository gate runs them. Promotion of `0323a16bb815` was refused on exactly these two tests
  (1782 passed, 2 failed).

## D145 — Goals, not orders: how the principal reads owner and advisor prompts (owner mandate PRINCIPLE, standing)

**Decision.**
- **Goals are binding; suggestions are not.** Owner and advisor prompts state goals, constraints and acceptance
  criteria. Their implementation suggestions are suggestions, not orders.
- **A better way is taken and reported.** When the principal sees a better way to the same goal, it takes it and says
  in the report what it did differently and why.
- **Fixed, never the principal's to change:**
  - the binding safety rules (AGENTS.md, CLAUDE.md);
  - owner decisions on scope, spending, pushing, ownership and destructive actions;
  - the D8 and D26 evidence standards.
- **Disagreement goes to the owner.** If the principal disagrees with one of those, it argues the case and the owner
  decides. It never works around them.
- **First applications (same batch):**
  - **R22GO checks.** They skip only inside a runtime snapshot: a `MANIFEST.json` with a commit and no
    `apps/desktop/` file. In the repository, a moved or deleted Tauri file fails. A test checks the decision itself.
    (The owner's note asked that the gate tell the difference; the manifest is the existing, exact signal.)
  - **G25.** The owner-only refusals are cooperative at Medium (N1 class). The principal at Low closes it, together
    with G23 (LIVE_PLAN security track item 3).


## D146 — A safety check is evidence only once it has been shown to fail (owner mandates MUTATE, MUTATE2)

**Standard (owner).** No safety check counts as evidence until it has been shown to **fail** against a deliberately
broken input or implementation, as D131 did for the merge check. This applies to the existing safety tests too.

**Mechanism.**
- **The catalogue, `tests/mutations.json`.** For each safety check it records one deliberate breakage (`file`, an
  exact `old` → `new` replacement) and the tests that must then fail.
- **`dcc gate mutate`.** It runs under the host heavy lane, in a throwaway detached worktree of HEAD. For each entry:
  - the listed tests must pass on the unbroken code (the legitimate path);
  - they must fail with the breakage applied, which is a **killed** mutation.
  - A **survivor** means that check is not evidence. The run fails, and the report is written to
    `<data root>/gates/<utc>-mutate-<head>/mutate.json`.
- **Every gate** runs `tests/test_mutation_catalogue.py`, which checks that each `old` still occurs exactly once (a
  stale entry fails) and that the harness tells a killed mutation from a survivor.
- **Cadence.**
  - A catalogue run on every change to a catalogued safety file, and before every release gate.
  - Every catalogued safety area must be killed before the RC.
  - The latest survivor report goes into EVIDENCE.

**Checks found vacuous or never proven (the inventory, each verified by the principal), and fixed:**
- **Path boundary, "fails closed on an internal error":** the input never raised an error (the plugin simply allowed
  it), and the assertion accepted that. Now a session directory that cannot be turned into text really throws, is
  refused, and the same call with a normal directory runs.
- **Path boundary, `tailscale.exe`:** the test's `"...\Tailscale\tailscale.exe"` was not a raw string, so `\t` became
  a TAB and the case passed only on the folder name. It is now a raw string, plus an `.exe` case outside a Tailscale
  folder. `zip()` result truncation is now asserted against.
- **Credentials CLI:** `assert ... is None or True` (always true), and a refusal that accepted any exit. Both now
  assert the outcome and the exact refusal.
- **Owner-only commands:** 13 of 22 refusals had no test. `tests/test_owner_only.py` covers all 23 commands as a
  principal and as a worker: the exact reason and no effect on the data folder. Four safe owner paths are checked.
- **Merge gate, "head moved during the run":** never reached by any test. `_gate_verdict` is now tested for each
  outcome.
- **Gateway request signature:** the tests signed with the same `gw.sign` they tested. An independent
  implementation of the documented format (D52) now pins it, and every field is shown to change the signature.
- **Low workers' tailscale denial:** the test only checked that the word occurs in the deny list. It now matches the
  patterns against real command forms, with legitimate commands not denied.
- **Autonomy pause, "no principal wake-up" (H1.0):** it had only been backed by an unrelated error (no prompt file).
  It is now a real activation path (prompt and stub architect) with a pending `worker_done`: no wake-up while
  paused, a wake-up after resume. It is catalogued.
- **Tampered task record:** it accepted any failure state. It now asserts the `worktree_not_confined` reason.
- **The R22GO "no message is built from the key" regex** held control characters (found earlier, D145 batch). It is
  now a guarded working regex.

**Removed (dead).** `templates/hooks/content-free-guard.js` was never installed by NEXUS: no installer path, no NEXUS
configuration and no hook refers to it.
- The live global Kilo plugin `~/.config/kilo/plugin/content-free-guard.js` is the owner's installation from the
  Formatting project, delegating to that project's `content_free.py`.
- It also loads in NEXUS Medium Kilo workers. NEXUS's own boundary for its workers is `nexus-path-boundary.js`
  (D114), which is tested and catalogued.
- `guard_loaded_marker` still reports the owner's plugin. A backup named `…bak-20261208-guardfix3` shows that plugin
  was changed on 2026-12-08, outside this session.

**Process fix found on the way (G24 follow-up).**
- The `76e20d0` serial gate's vitest failed to start 4 suite workers. During that gate the principal had run ad-hoc
  pytest that did not take the lane.
- Ad-hoc pytest sessions now exit (code 4) while another process holds the host lane (`tests/conftest.py`). Runs
  started by the lane holder carry `NEXUS_IN_HOST_LANE=1`: gate steps, merge gates, promotion and mutation runs.
- `dcc gate run` now requires a fully clean checkout, **untracked files included**, because pytest would collect an
  untracked test file that the commit does not contain.

## D147 — The inference guard's real reach (correction, D8) and what "DeepSeek through the guard" involves (MUTATE2)

**Correction.** Earlier text overstated where the guard is used.
- **No production path goes through `inference_guard.py` today.** No module imports it and no service starts it
  (STATUS_AUDIT §B already noted "the guard service command is not built").
- **The one live Groq request (D123, 2026-12-07 23:19) was the principal calling the guard in-process**, with the
  owner's key and policy. No worker and no NEXUS route was involved.
- **BILLMODES limits and caps (`provider_policy.admit`) are enforced only on direct guard calls, never on worker
  dispatch.**
  - DeepSeek workers receive `DEEPSEEK_API_KEY` in their environment (`orch.route_credentials`, D123) and call
    DeepSeek directly.
  - Their spend is bounded only by task timeouts and DeepSeek's own account balance and limits.
- **Corrected entries:**
  - D130's "Groq through the NEXUS inference guard" freezes a **library** (admission, attribution and audit, tested
    with a mock upstream, plus one live in-process request), not a route.
  - The addendum to D113 ("admits every upstream call") is true of the guard's own calls only.
  - The STATUS_AUDIT rows "Groq via the guard" and "Billing modes" are corrected in place, with a note.

**Step 3, "DeepSeek through the guard": what it really involves.** Size L.
1. **Guard service.** `dcc guard serve` on loopback, kept by the keeper like the API, owner-only to start and stop,
   with a content-free audit.
2. **Per-run tokens.** The supervisor mints a token at dispatch, bound to provider, model, run id and expiry, and
   revokes it at run end. `route_credentials` gives the worker the guard's base URL and that token, never the key.
3. **Kilo pointed at the guard.** An OpenAI-compatible provider entry in the worker's Kilo config with
   `baseURL = http://127.0.0.1:<guard>/v1`. To verify on Kilo 7.8.40: it is honoured for `deepseek/*` model ids, and
   no built-in DeepSeek provider bypasses it.
4. **Streaming.** Kilo streams, but the guard forces `stream: false` to check attribution and usage on the full
   response.
   - Needed: SSE pass-through, with attribution checked on the first chunk and usage taken from the final chunk
     (`stream_options.include_usage`).
   - Reserve-then-reconcile against the caps.
5. **Caps that bind.** DeepSeek is paid, so its `providers.json` entry needs a BILLMODES budget mode with owner-set
   per-day caps, enforced by the guard on every worker request.
6. **Fail closed.** No key injection for guarded routes. If the guard is down, dispatch fails with "inference guard
   not running"; it never falls back to the key.
7. **Evidence.** Tests and catalogued mutations (token scope, caps, no key in the worker environment, fail closed),
   then one bounded live DeepSeek worker task through the guard, recorded.
- **Dependency:** the key-exposure benefit is real only with workers at Low (H1.2). A Medium worker can call DPAPI as
  the owner.
- **The cap benefit (item 5)** stands on its own, independent of Low.


## D148 — The prepaid balance is today's spend cap; "out of credit" is a state, not a failure (owner mandate CREDIT)

**Interim spending control (owner).**
- **The cap.** DeepSeek is prepaid credit. When the balance reaches zero, requests stop until the owner tops up.
  That owner-managed prepaid balance is the hard cap on worker spend until D147 step 3 makes BILLMODES caps bind on
  worker requests.
- **Records.** STATUS_AUDIT (BILLMODES) records it as the current control.
- **Display.** Showing the DeepSeek balance in Connections remains planned.

**Out-of-credit handling.**
- **Detection (`credit.py`).**
  - When a worker run exits with an error, the runner scans its own output for **provider error lines only**: Kilo
    `{"type":"error"}`, or lines carrying an `error` object.
  - An insufficient-balance, payment-required or "402 as status/code" text in such a line marks the run
    `provider_refusal = out_of_credit: …`.
  - The agent's own text (for example code that handles "Insufficient Balance (402)") never counts.
- **Effect.** This is checked before the network-wait and fast-fail retry branches.
  - The task is parked, `HOLD` with `hold_reason = out_of_credit:<provider>`. There is no retry and no backoff,
    because it can never succeed until a top-up.
  - A host-wide hold `<data root>/provider-holds/<provider>.json` pauses dispatch to that provider in every project
    (`provider_hold_wait`); other providers continue.
  - The owner alert event `provider_out_of_credit` is not a principal trigger, so no principal is woken to retry. The
    app banner reads "DeepSeek credit exhausted: top up to continue".
- **Resume, one owner action.**
  - `dcc provider resume <provider>`, or the app's two-step "Resume DeepSeek" (`provider_resume_deepseek`).
  - It is refused for agents and audited (`provider-holds/audit.jsonl`).
  - Each supervisor then returns its parked tasks to READY (`provider_credit_resumed`).
- **Reading the holds.** `GET /v1/provider-holds` and `dcc provider holds`, both read-only.
- **Tests:**
  - `tests/test_credit.py` (3):
    - only provider errors reporting no credit count;
    - the stubbed 402 `Insufficient Balance` parks with no retry, holds DeepSeek while another provider's task runs,
      is refused for an agent, and one owner resume dispatches the parked and waiting work;
    - other failures, even ones mentioning 402, keep auto-retry and set no hold.
  - The API route test, the owner-only case, and `CreditBanner.test.tsx` (3).
  - Catalogued mutations: `credit-refusal-retried`, `credit-hold-ignored-at-dispatch`.

**Also in this batch (DEMO finding).** `supervisor.paused` in the API now includes the global "Pause all autonomy"
switch, with `paused_by`: "owner: all autonomy" or "project". It comes with a test and the catalogued mutation
`api-reports-global-pause`.

## D149 — Gates make progress on a busy machine without hiding real failures (owner mandate LOADGATE)

**Finding.**
- The owner develops on this machine all day, so the host CPU is often above 60%.
- D144's CPU wait gave up after 30 minutes (2026-12-08 15:03Z, while another session ran `cargo build`). Gates could
  not run.

**Decision.**
- **Adapt, do not wait.**
  - A gate waits only for other NEXUS heavy jobs (the host lane, D144), never for the owner's own work.
  - The CPU load at the start picks a profile:

    | Load | Profile | vitest workers | Test / hook timeouts |
    |---|---|---|---|
    | below 60% | normal | 6 | 15 s / 30 s |
    | 60–85% | busy | 3 | 30 s / 60 s |
    | above 85% | heavy | 2 | 45 s / 90 s |

    An unknown load uses the busy profile.
  - Waiting for a quiet CPU is now opt-in (`--max-cpu`, or `gate_max_cpu` in the data-root `config.json`). The
    owner's audited "run anyway" stays as the override for that mode, and is not needed in normal use.
- **Recorded in every gate result:**
  - `load.cpu_percent_at_start` and `load.profile`;
  - each step's `settings` (the vitest flags actually passed);
  - `load`, with samples every 20 s during the step (count, average, peak).
- **Load-related versus real failures.**
  - A pytest or vitest failure is rerun **once in isolation**: only the failing tests (pytest node ids from the short
    summary) or files (vitest's JSON report, including files that never reported), with vitest on one worker.
  - **Passing then:** the step passes. The tests are listed in `load_related`, with the load when they failed, and the
    step records `exit_code_first_run`.
  - **Failing again:** "real failure (failed again in isolation)".
  - **No identifiable failing tests** (a collection error, for example), **or more than 25:** a real failure, with no
    rerun.
  - tsc and cargo are deterministic and are not rerun.
- **Tests (`tests/test_hostlane.py`):**
  - the load profiles;
  - parsing the failing tests;
  - a test that fails once passes after the isolated rerun and is reported load-related, with the load and settings
    recorded;
  - a test that fails again is a real failure.
  - Catalogued mutations: `gate-rerun-failure-counted-as-pass`, `gate-no-isolated-rerun`.


## D150 — H1.2: workers at Low by default, with the owner-project toolchain (D138; mandates H1DIR, R22GO, LOADGATE, QUALDESIGN)

**Decision.**
- **Low by default.**
  - A configuration without `security_profile` resolves to `restricted-workers` and fails closed: dispatch is
    refused if the Low prerequisites are missing, never run at Medium.
  - `dcc project init` writes `restricted-workers` (and the newest provisioned agent Python) unless the owner chooses
    `--security-profile mode0`.
  - The app's project registration (H1.3) uses the same path.
- **Low toolchain (owner authority, `runtime.low_toolchain`).**
  - `java_home`, `gradle_home` (an installed distribution), `gradle_ro_dep_cache`, `android_sdk`, `path_dirs`,
    `ro_links`.
  - **The Low PATH** is an explicit allowlist: `extra_path`, the agent's Python shims, the listed toolchain folders,
    the agents' Git, and the Windows system folders. Never the owner's PATH.
  - A folder holding `adb`, `fastboot`, the emulator or `tailscale` is refused. The SDK is environment only
    (`ANDROID_HOME`), so `platform-tools` is never on the PATH.
  - **Gradle:**
    - `GRADLE_USER_HOME` is in the agent folder;
    - an init script forces offline;
    - `GRADLE_RO_DEP_CACHE` is the owner's cache, read-only to Low.
  - **Android:** `ANDROID_USER_HOME` is in the agent folder. Java's home is the Windows profile, so without it AGP
    reached for the owner's `~/.android`, and was refused.
  - **Vite:** `NEXUS_VITE_CACHE_DIR` is outside `node_modules`.
  - **`ro_links`** (`node_modules`) are junctions made after the clone is labelled, so their targets keep their
    Medium label and are read-only to Low.
  - Kilo's bash denies `adb`, `fastboot` and `tailscale`. `run_low` resolves programs with the Low PATH.
- **Vitest** runs with `--configLoader runner` everywhere: the desktop `test` script and the gate. The default loader
  writes `node_modules/.vite-temp`, which is read-only at Low (found by Q-VT).
- **Sandbox runs** take the host heavy lane, because they can be full builds, and pass the lane marker to the runs
  they start. Their output can no longer crash on a cp1252 console.

**Qualification, real DeepSeek workers at Low, 2026-12-08** (EVIDENCE "H1.2 qualification").
- Q-PY (Python), Q-VT (desktop vitest) and Q-AC (Android: write, offline build and unit test) were all independently
  rerun by the principal at Low.
- They are parked and never merged. `androidcontrol` is a qualification-only CLI registration: base
  `nexus/qualification`, no principal, never pushed. It is not H1.6 evidence.

**Containment (QUALDESIGN 3).**
- From a Low context, these were refused: reading `<data root>/credentials`, writing `~/.gradle`, writing the SDK,
  and `adb`/`tailscale` by name. The toolchain calls succeeded in the same run.
- **Disclosed:** `adb.exe` by its absolute path runs at Low. Low can execute any readable program, so device access
  is blocked only by the PATH and Kilo's bash deny, which is not an OS boundary.
- **Proposal, owner decision:** a Medium no-read-up label on `~/Android/platform-tools` and `~/Android/emulator`.
  Owner tools at Medium are unaffected.

**Not qualified at Low (disclosed).**
- Rust (`src-tauri`) tasks. Cargo needs a writable `CARGO_HOME` registry and `target`; that is a follow-up.
- dcc-auto is switched to Low with Node and the `node_modules` link. A Rust task there will fail at Low until cargo
  is qualified.


## D151 — NEXUS's Kilo settings are scoped to NEXUS; D122 item 2 reverted (owner mandates KILOSCOPE, KILOSCOPE2)

**Finding (owner report, 2026-12-09).**
- The owner's Teikningayfirferð DeepSeek sessions in Trae/Kilo were refused by a NEXUS path-boundary plugin, and
  asked for approvals although auto-approve was on.
- **Cause:** D122 item 2 (2026-12-07, under PERMIT).
  - It installed `~/.config/kilo/plugin/nexus-path-boundary.js` and changed the global
    `permission.external_directory` from `allow` to `ask`.
  - Kilo's global config is per Windows user, so both applied to every project.
  - Kilo's permission rules take precedence over the extension's auto-approve.
  - The change was intended for the owner's own sessions after the RGSEARCH incident. It should not have been
    applied globally.

**Decision.**
- **Reverted** (2026-12-09 13:15 UTC, with backups):
  - The global plugin was moved out of the loaded folder, to `~/.config/kilo/nexus-path-boundary.js.removed-20261209`.
  - `kilo.jsonc` line 10, `external_directory."*"`, changed from `"ask"` back to `"allow"`. The backup is
    `kilo.jsonc.bak-20261209-kiloscope`; the diff is exactly that one line.
  - Not touched, because they are not NEXUS's: the Teikningayfirferð guard (`plugin/content-free-guard.js` and its
    files), the two `_pre_ai_worktrees\wt-perf-pub-1` external-directory allows, and the global bash deny rules
    (which predate NEXUS).
- **Never again.** NEXUS installs nothing in the owner's global Kilo config and changes none of its permissions.
  LIVE_PLAN's owner item that asked for exactly that is replaced by this rule. A test scans every code path and the
  source; it is catalogued (`nexus-writes-global-kilo-config`).
- **Reverse leakage closed.**
  - Medium (mode0) NEXUS Kilo runs (cloud, local-model and ACP) used to inherit the owner's global config, including
    the other project's guard plugin, which refused a NEXUS worker at least once (R14A, `orch.py heavy acquire`).
  - Each run now gets `XDG_CONFIG_HOME` set to an empty NEXUS-owned folder (`<state>/kilo-xdg/<run>`), plus a
    complete NEXUS-owned `KILO_CONFIG`: explicit permissions with the deny list, only the task's provider, no MCP,
    the boundary plugin, and the D119 allowlist when enabled.
  - Verified with `kilo debug config` 7.8.40: with the isolation, only the NEXUS boundary and Kilo's two built-in
    plugins load, and none of the owner's global permissions.
  - Low workers already had their own config home (`low_worker_env`). The provider sign-in store (`XDG_DATA_HOME`) is
    not moved.
  - Catalogued: `kilo-config-home-not-isolated`.
- **If Kilo use in the NEXUS repository itself ever needs the boundary:** Kilo 7.8.40 loads
  `<project>/.kilo/plugin/*.js` and merges `<project>/kilo.jsonc` only for that project (verified on scratch
  folders); `.opencode/plugin` is not honoured. The owner declined installing it for now: it would also load into
  every worker checkout.

**Inventory of user-level state outside the NEXUS repository and data root** (KILOSCOPE2 A; EVIDENCE "KILOSCOPE").

| Item | Origin | Verdict |
|---|---|---|
| `~/.config/kilo/plugin/nexus-path-boundary.js` | NEXUS, D122 | **Leak**: removed |
| `~/.config/kilo/kilo.jsonc` `external_directory."*": "ask"` | NEXUS, D122 | **Leak**: reverted to `"allow"` |
| Inert NEXUS backups in `~/.config/kilo` (`nexus-path-boundary.js.bak-20261208`, `.removed-20261209`, `kilo.jsonc.bak-20261207-permit`, `.bak-20261209-kiloscope`) | NEXUS | Inert, not loaded; kept for rollback; the owner may delete them |
| Integrity labels on `~/.codex`, `~/.claude`, `~/.local/share/kilo`, `~/.config/kilo`, `~/.gemini`, `~/.antigravity`, `%APPDATA%/Antigravity` (Medium no-read-up) | NEXUS, D99/G21, owner-authorized (MXCOMNI) | Intended. It blocks Low processes only; the owner's Medium tools are unaffected. Manifest `~/.dcc/security/credlabels.json` |
| Startup folder `NEXUS keeper.lnk` | NEXUS, D122/D123, owner-authorized | Intended |
| Global git `user.name` / `user.email` | Owner instruction (GITID), set by NEXUS | Intended |
| `~/.nexus-tools`, `~/.nexus-agents`, `~/Backups/nexus` | NEXUS-owned folders | Intended |
| `~/.claude/settings.json` PreToolUse hook | The Formatting project's `content_free.py` | Not NEXUS; NEXUS's privacy hook is not installed globally |
| Global git `core.editor`, `safe.directory` | No NEXUS record | Not NEXUS |
| User environment variables (`DEEPSEEK_API_KEY`, `JAVA_HOME`, PATH entries) | No NEXUS record | Not NEXUS |
| npm global config (`~/.npmrc`) | Absent | None |
| Scheduled tasks | None match nexus, dcc, kilo, claude or keeper | None |
| Trae settings | No NEXUS record of a change | None found |


## D152 — NEXUS workers refuse the locations another project protects, without ever seeing their names (owner mandate PROTLIST)

**Context.**
- Teikningayfirferð is moving its guards to project level. Its global guard will therefore stop protecting its
  client data from other projects' sessions.
- The owner asked NEXUS's own guard to refuse the locations in that project's
  `tools/privacy/protected_roots.json`:
  - `roots`: any path under them;
  - `markers`: lower-case path fragments, including `%VAR%` and `$env:` spellings, anywhere in a path or command.
- The list is to be read at runtime, never copied or printed (folder names may name clients), and re-read
  periodically. That file is the only one in that repository NEXUS may open.

**Decision.**
- **Configuration.** The owner's lists are named in `<data root>/config.json` `protected_lists`, as paths only.
- **The names never reach a worker.**
  - Kilo plugins run inside the agent's own process, so whatever the plugin can read, the agent can read and could
    send to a model.
  - So the supervisor (Medium, outside every worker) reads the lists. For each run it writes only salted SHA-256
    hashes of the normalized roots and markers, plus the marker lengths, to `NEXUS_PROTECTED_FILE`:
    `<runs>/<task>-<attempt>.protected.json`, or `nexus-protected.json` in a Low worker's agent folder.
  - The path-boundary plugin hashes each parent folder of every path a tool touches (the session directory, path
    arguments, paths named in shell commands), and each substring of the call's text with a marker's length.
  - A match is refused with a message that names nothing: "protected by the owner's list … do not search for it or
    work around it". The check runs before every other rule.
- **Re-reading.**
  - The supervisor rewrites a running worker's file, keeping its salt, when a list's modification time is newer.
    The plugin re-reads its file whenever the file changes.
  - So a location the other project adds reaches running workers within a supervisor tick.
- **Fail closed.**
  - A configured list that cannot be read refuses dispatch ("protected-locations list cannot be read; not
    dispatched").
  - A configured hash file that is missing or broken makes the plugin refuse every call.
  - A list that becomes unreadable during a run keeps the last good hashes, so protection never gets weaker.
- **Limits (disclosed).**
  - This is the in-process boundary of D114. A Medium agent can still read files directly through a shell built so
    that no path or marker appears literally (N1 class). For Low workers the OS label still applies only where the
    other project labels its folders.
  - Short markers hashed with a per-run salt could be brute-forced by an agent that holds the file. Names are not
    readable as such.
  - Roots are compared on expanded absolute paths (`~` and `%VAR%` expanded by the supervisor). Unexpanded `%VAR%`
    spellings in commands are caught only through the markers, as the other project's own list intends.
- **Tests** (`tests/test_protected_lists.py`, synthetic names only):
  - hashes only in the worker file;
  - refusals for a root, a command naming it, a marker in any case, a `%USERPROFILE%` marker spelling and a listing
    tool, with nothing named;
  - legitimate paths allowed, including a prefix of a root;
  - a missing hash file fails closed;
  - a dispatched worker receives the file and is refused on a listed path; an extended list reaches it;
  - an unreadable list refuses dispatch.
  - Catalogued mutations: `protected-root-not-checked`, `protected-marker-not-checked`,
    `protected-list-unreadable-dispatched`.

**Additions under RESUME (2026-12-09), built before the batch's tests:**
- **Fail closed** (RESUME 1). A list that is missing, unreadable or malformed (roots or markers not lists) refuses
  dispatch and raises the owner alert `protected-list`. The alert clears itself once the list reads again.
- **The list itself is protected** (RESUME 2). Each list file is added as a root, so no worker can read it.
- **Normalisation before matching** (RESUME 3):
  - slashes and case;
  - `..` (resolved);
  - `\\?\`, `\\.\` and `\\?\UNC\` prefixes, and local administrative shares (`\\localhost\c$`, `\\127.0.0.1\c$`,
    `\\::1\c$`);
  - junctions, symlinks and 8.3 short names, through the real long path (`realpath.native`) as well as the written
    form;
  - markers on the raw text, after `%VAR%` expansion, and on the resolved paths;
  - roots under a known folder variable also yield `%VAR%`, `$env:VAR` and `~` spellings as hashed markers, so no
    plain value is passed.
  - Tested for each form, plus ordinary `C:/` paths that must pass (no repeat of the KILOSCOPE false positives).
    Catalogued: `device-prefix-not-normalized`, `local-unc-not-normalized`, `real-path-not-checked`,
    `var-spellings-missing`, `protected-list-file-not-protected`, `protected-list-malformed-accepted`.

## D153 — A target repository's own project-level guards and rules apply to NEXUS workers (owner mandates GUARDS, RESUME 5)

**Context.**
- NEXUS will work as a coding agent on the owner's other repositories, Teikningayfirferð included.
- Their project-level guards (`.kilo/plugin/`, `kilo.jsonc`, `.claude/settings.json` hooks) and agent rules
  (`AGENTS.md`, `CLAUDE.md`) must apply, and not be bypassed by D151's isolation.
- That project's guard enforces more than blocked paths: content-free output from real sources, and "a refusal means
  stop, never reroute".

**Verified with `kilo debug config` (7.8.40) under the D151 isolation.**
- A repository's `.kilo/plugin/*.js` and its `kilo.jsonc` load, also from a subfolder.
- On a direct conflict the project's rule wins over NEXUS's per-run config; otherwise the rules merge.
- NEXUS can only add restrictions; it never relaxes the project's.

**Decision.**
- **Uncommitted guards are copied.** A worker's checkout or clone holds only committed files. At dispatch the
  supervisor copies each project guard or rule file (`.kilo`, `kilo.jsonc`, `kilo.json`, `AGENTS.md`, `CLAUDE.md`,
  `.claude/settings.json`) that exists in the repository's main checkout but is missing in the worker's checkout.
  - It covers files inside a tracked `.kilo` too, and never overwrites the committed version.
  - A guard that cannot be placed refuses dispatch (`project_guard_not_applied`).
  - The task records the names (`project_guards`, `project_guards_copied`).
- **Never committed by a worker** (RESUME 5).
  - In a Low clone, the copies are listed in its own `.git/info/exclude`.
  - The scope check flags a copied guard that is committed, staged or modified, also for unscoped tasks. An untracked
    copy is expected and is not flagged.
- **Standing rules.** Every worker prompt carries the NEXUS standing rules ("a refusal means stop, never reroute";
  "this repository's own rules apply"), whatever preamble the project was registered with.
- **The owner's general agent rules** (RESUME C). `~/.config/kilo/AGENTS.md` is a general engineering contract with no
  project-specific content. Only that file is copied into each run's isolated Kilo config folder, where Kilo loads it
  as global rules; no global plugin or permission comes with it.
- **Tests:** `tests/test_project_guards.py` (9). Catalogued: `project-guards-not-copied`, `standing-rules-dropped`,
  `copied-guard-not-flagged`, `copied-guard-not-excluded`, `owner-rules-not-copied`.
- **Rust at Low** (RESUME 8). A Low task whose write scope reaches `src-tauri`, `*.rs` or Cargo files is refused at
  dispatch until cargo is qualified at Low; the principal makes Rust changes. Catalogued: `rust-at-low-dispatched`.

## D154 — Hard boundary: no-read-up labels on protected roots and Android device tools; owner alerts (RESUME 4, 7)

**Decision.**
- **What is labelled.** The protected roots of the owner's lists (read at runtime, including roots added later), and
  `~/Android/platform-tools` and `~/Android/emulator`, get the Medium label `S:(ML;OICI;NWNRNX;;;ME)`: no-write-up,
  no-read-up and no-execute-up, inherited by their contents.
  - Low processes can neither read nor run anything there. The owner's Medium processes, and the other project's
    tools, are unaffected.
- **When.** The keeper applies the labels at its start and every 5 minutes (`hostlabels.keeper_pass`), so a root
  added later, or a folder the SDK Manager replaces on an update, is labelled again. A folder that cannot be labelled
  raises an owner alert (`labels-<group>`), which clears itself after a successful pass.
- **Owner CLI:** `dcc security host-labels status|apply|rollback [--group …]`. `status` shows counts only; `apply`
  and `rollback` are owner-only.
- **Paths are never stored or printed.** The rollback manifest (`<data root>/security/hostlabels.json`) is keyed by
  the SHA-256 of the normalized path.
- **Finding during the tests.**
  - A Low child started directly by a Medium parent still ran a labelled program, because the image is opened with
    the creator's rights.
  - A Low shell (how a worker reaches a program) got "Access is denied", with no-read-up alone and with NX.
  - The label keeps NX as a second layer. The test runs adb through a Low `cmd.exe`.
- **Owner alerts.** `<data root>/alerts/<id>.json`, served by `GET /v1/alerts` (read-only), shown by the app's
  `AlertBanner` on every screen. An alert clears itself when its condition is gone. Messages never carry protected
  names.
- **Tests:** `tests/test_hostlabels.py` (3, real Low children), the API route test, and `AlertBanner.test.tsx` (2).
  Catalogued: `host-labels-not-applied`.


## D155 — The product's purpose (VISION), and less paperwork: no verbatim mandate per message

**The purpose, in the owner's words (2026-12-09):**
> NEXUS's purpose: Opus as an autonomous lead engineer, working for hours or all night until a goal is properly met,
> directing DeepSeek workers (and later other models), started and overseen from my app, never from an interactive
> Claude Code session. Depending on Opus is by design.

Every verdict and plan is judged against this. The headline scenario is R16, an overnight goal ending in a morning
review (READY_PLAN §1). The goals engine and guarded continuation are core, and long-run reliability is on the critical
path (CP14, CP15). A model mix per role (CP16) stretches the owner's Claude subscription. A fast path for small
changes is a later nice-to-have.

**Accounts and limits are a core design constraint (owner, ACCOUNTS, as corrected):** the owner has two Claude subscriptions, personal Pro and corporate Team (higher limits). Each has a 5-hour rolling window and a weekly cap shared with normal chat use, and the owner may use either on any project. DeepSeek and OpenRouter are pay-per-use credit; the OpenRouter adapter comes after "ready". So:
- the principal's account is chosen in the app with one click: global, with an optional per-project default, and a per-mission override. The active account is always shown (header, mission, cost record). A switch applies to new activations only. There is no automatic jumping between accounts at a limit (CP17);
- reaching a Claude limit is a normal state in a long run: the principal parks cleanly, the reset time is recorded, and it resumes automatically, with no lost work and no retry loops (R15, CP15);
- the model mix is Opus only for planning and hard decisions, Sonnet for routine reviews and Haiku for triage and small checks, configurable per project; as much work as is safe goes to DeepSeek, which keeps building while the principal waits (CP16);
- the app shows Claude usage against both limits and, before an overnight goal starts, estimates whether it is realistic (CP12);
- each account's usage is shown against both limits;
- R16 must pass on a Pro account: an overnight run that pauses for the limits and resumes by itself.

**Less paperwork (the owner's decision; it supersedes D47 for new instructions):**
- Owner instructions are no longer each saved verbatim. `docs/product/MANDATES.md` and `docs/product/mandates/` are
  kept as history and no longer grow.
- An owner instruction that changes real behaviour or a safety rule gets a DECISIONS entry. One that changes the plan
  is recorded in READY_PLAN.
- Evidence, the acceptance matrix and the gates are unchanged.

**Why.** Both the lead engineer's verdict and the independent review (`docs/plan/PRODUCT_VERDICT.md`) found the
recording overhead far beyond what a one-person tool needs.


## D156 — Standing principle: don't reinvent the wheel (owner, with PRINCIPLE)

**The principle, in the owner's words (2026-12-09):** "don't reinvent the wheel. Before building any remaining piece,
research the best existing open-source solutions (GitHub repos, libraries, the tools' own features) and build on them
where they're genuinely better. NEXUS should combine the best available options into something more effective, and
only build its own where nothing fits."

- It sharpens D57 (POL1/POL2: research first, open-source first, repository authenticity, a reuse decision) into a
  gate on every remaining critical-path item: no CP item is built before its research note names the candidates, their
  licence, maintenance and authenticity, and the decision (adopt / borrow ideas / build our own) with the reason.
- **Research targets what is still to be built.** Working parts are not replaced before "ready" unless the gain is
  large and argued.
- **No new paid service without the owner's approval** (D14).
- The first research round covers: Claude usage against the limits, per-mission cost and model routing, long runs,
  stall detection and limit resets, the approve/merge/push and diff-review flow, Claude Code's own features, and
  multi-agent tools for ideas (`docs/research/CRITICAL_PATH_REUSE.md`).


## D157 — Run it the way the owner will before calling it done; the installed app's start check (owner, APPSMOKE)

**What happened.** CP4 was reported done at 21:06 UTC on 2026-12-09 after the update had installed the app and its
shortcuts. Nobody had opened the installed app. The owner's first click on the desktop shortcut failed with "The code
execution cannot proceed because WebView2Loader.dll was not found."
- **Cause.** With the GNU Rust toolchain, the WebView2 loader is a DLL that the build places beside the exe. The
  installer copied `NEXUS.exe` alone.
- **Whose failure.** Mine: the evidence entry even listed "opening the app from a shortcut" as not yet observed, and
  CP4 was still marked done.

**Decision.**
1. **The general rule (the owner's words):** "nothing is reported 'done' until it has been run the way I will run it.
   I must never be the first to try something." This applies to every checkpoint, mission and handover, not only
   updates.
2. **Every file the program needs is installed, and checked.**
   - `install` reads the exe's import table and copies each imported DLL that the build put beside it.
   - It refuses a version before it becomes current if an imported DLL is neither beside it nor part of Windows.
   - Rollback refuses an incomplete version.
   - The frontend, icons and resources are embedded in the exe; WebView2 itself is part of Windows.
3. **An update is done only when the installed app passes its start check** (the new last step, "Check that the
   installed app starts").
   - The updater launches the current version's `NEXUS.exe` in its own folder, as the shortcut does.
   - It waits for the app's heartbeat: a main-window command that the frontend calls once the window, the webview
     and the code have loaded and the local API answered with the project list.
   - It then closes the app gracefully (WM_CLOSE) and requires a clean exit.
4. **If the check fails, the update rolls back by itself:** the previous app (if complete) and the previous runtime,
   then a restart of the services. The owner's message says, in plain words, what failed and what was rolled back.
   A rollback ends with the same check.
5. **Tests and mutations.**
   - A stand-in app with a real window covers each case: it loads and closes, never loads, cannot reach the API,
     or exits at start.
   - Two more cases: an install missing a DLL is refused, and a failed check rolls back.
   - Mutations: `update-app-start-check-skipped`, `install-ignores-missing-dlls`.

## D158 — Medium-only tests in a Low verification suite (dcc-auto's merge gate)

**Found 2026-12-09.**
- Since D150, dcc-auto's merge gate runs the worker's code, and so the test suite, at Low integrity.
- 41 tests need Medium: they set integrity labels (Windows error 1299 at Low), or prove a Low boundary from Medium.
- They failed in every merge gate (GATE-88313843802e, C4B), so the autonomous NEXUS-on-NEXUS pipeline could not merge
  anything.

**Decision.**
- Those tests carry `@pytest.mark.needs_medium`. The conftest skips them only when the test process itself runs below
  Medium, and gives the reason.
- The canonical gate (and promotion) runs at Medium and runs them all.
- Guarded by tests: the canonical suite is Medium and skips nothing; a real Low process is recognised as Low.
- Guarded by the mutation `needs-medium-skipped-everywhere`.
- A Low merge gate in dcc-auto therefore checks everything a Low process can check. The Medium-only checks happen
  before anything reaches `main`.

## D159 — A Claude usage limit is a normal parked state for the principal (R15, CP15; owner ACCOUNTS)

- **Detection.** After each principal run, the supervisor reads the run's own stream (arch-logs, never worker logs)
  for Claude Code's statement that a limit stopped it:
  - a `rate_limit_event` with status `rejected`, which carries the limit type and `resetsAt`;
  - or a `result` flagged `is_error` that mentions a limit, even when its subtype says success (a known Claude Code
    bug).
- **Park.**
  - It writes `<state>/PRINCIPAL_LIMIT` with the type, the reset time and since when.
  - It emits `principal_limit_parked` and raises an owner alert: "the principal is parked and resumes by itself at
    HH:MM; workers keep going".
  - While parked, the principal is not woken. Pending work stays queued, so nothing loops and nothing is lost.
- **Resume.**
  - At the reset plus a margin (`principal_limit_jitter_s`, default 120 s), the file is removed, the alert cleared, and
    `principal_limit_resumed` (a trigger) wakes the principal on its existing session.
  - With no reset time reported, it re-checks every 30 minutes; one activation parks again if the limit still holds.
- **The account.** The account the project uses is the one it waits for; there is no automatic switch (CP17).
- **Tests.** Park, then resume, with a stub principal that reports a limit once; not woken before the reset, with the
  work kept; a normal run does not park; parsing of Claude Code's own events.
- **Mutation.** `principal-woken-during-limit`.

## D160 — The WebView2 debugging port is off unless the owner explicitly enables it

**How it came to be open (2026-12-09 22:55).** For the app audit, the principal launched one extra instance of the
installed app with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333`. Normal installs and the
shortcuts never set it, and it was not set in the owner's user or machine environment. But WebView2 honours that
variable for any launch, so any process able to start NEXUS with it set (a Low worker included) could open a port
that drives the app.

**Decision.**
- At start, before any webview exists, the app removes `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`,
  `WEBVIEW2_BROWSER_EXECUTABLE_FOLDER` and `WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER`.
- Only the explicit owner/test flag `NEXUS_ALLOW_WEBVIEW_DEBUG=1` keeps them.
- Every update's start check launches the installed app with a debugging port requested, and fails (then rolls back)
  if that port opens.
- Tests: a Rust unit test (run through pytest), and the start check against a stand-in app that opens the port.
- Mutations: `webview-debug-overrides-kept`, `start-check-ignores-debug-port`.

## D161 — One source for a project's base branch

The supervisor's own configuration (`command_center.json`) is the only source. The registry copy (`project.json`) must
agree. A disagreement is reported in the project list (`base_branch_problem`), and the diff and file views refuse,
never silently using a possibly wrong base.
- Found by the app audit: androidcontrol's registry still said `nexus/qualification` after the principal had moved
  the supervisor to `nexus/integration`. The registry value was corrected (backup kept).
- Mutation: `base-branch-mismatch-ignored`.

## D162 — The app records a clean exit; the keeper reports an unexpected end

- On a normal exit the app marks its heartbeat "exited".
- The keeper's 5-minute pass looks at the heartbeats of instances that are no longer running. One without the mark
  raises the owner alert "The NEXUS app ended unexpectedly"; the alert clears when the app runs again.
- The audit instance's end at about 23:5x (2026-12-09): Windows recorded no crash or error report. The likely cause
  is the inspection tool closing the page after its stuck click; unconfirmed.
- Mutation: `app-exit-watch-blind`.

## D163 — NEXUS workers: no continue-after-refusal, no web search, no indexing, no telemetry (owner, KILOSETTINGS)

**Found (2026-12-10).** A real worker folder's effective Kilo configuration (`kilo debug config`, read-only):
- `experimental.continue_loop_on_deny` was **true**, set by NEXUS's own `mode1_kilo_config`, not inherited;
- `@kilocode/kilo-indexing` was loaded as one of Kilo's **default plugins**, but with no indexing configuration or
  key, so it could not embed anything;
- web search had no setting in NEXUS's config, so Kilo's default applied;
- `experimental.openTelemetry` was on by default.

**Decision.**
- Every NEXUS Kilo config (Low, Medium, ACP and local) sets `continue_loop_on_deny: false`, `web_search: false` and
  `openTelemetry: false`.
- Every NEXUS Kilo run sets `KILO_DISABLE_DEFAULT_PLUGINS=1`, which leaves only NEXUS's boundary plugin.
- This matches the D152/D153 stop-on-refusal standing rule: a refusal ends that line of work.
- The owner's global Kilo config and Teikningayfirferð's settings are untouched (D151).
- Tests check NEXUS's configs and worker environments, and the real Kilo's effective configuration.
- Mutations: `worker-continues-after-refusal`, `worker-loads-kilo-indexing`.

**History.**
- Low workers (since D150) had their own data folder, and a config without indexing.
- Medium workers before D151 used the owner's global config. Its indexing block names Gemini but holds no key, and no
  Gemini key is set in the environment. Whether Kilo's sign-in store held one is unverified (not opened).
- Kilo's retained logs (16 files) show **no successful indexing line in any NEXUS location**. They do show indexing
  activity in the owner's own, non-NEXUS Kilo sessions.

## D164 — The agents' root label is applied once, not on every dispatch

**Found 2026-12-10.**
- A dispatch took 10 minutes (10:03:41 → 10:13:24) with no other supervisor tick. A sandbox and a Low merge gate
  would wait the same way.
- The cause: `ensure_agent_clone` and `low_exec_checkout` re-applied the inheritable Low label to the whole agents'
  root on every call. Windows then rewalked the tree: 4.9 GB, tens of thousands of files after one night.

**Decision.**
- `ensure_low_root` reads the root's label and sets it only when it is missing. New folders inherit it at creation
  (verified live: the root `S:AI(ML;OICI;NW;;;LW)`, a new agent folder `OICIID;NW;;;LW`).
- Test: set once, not re-applied when present.
- Mutation: `agent-root-relabelled-every-dispatch`.
- Later list: prune the agent folders of merged tasks (disk and walk time).

## D165 — A push to the backup requires a recorded passing gate (incident 2026-12-10)

**What happened.**
- The D164 gate (11:09) ended abnormally at 11:47 with exit code 1, partway through a passing pytest run and with no
  result file written. The machine was under heavy load; later that day pytest took 47 minutes instead of about 12.
  The cause of the abnormal end is not established.
- The principal's chained command then checked a pipe's exit code rather than the gate's own (the D28 hazard), so it
  went on to fast-forward `main` to `e88e020` and push it to the backup **without a passing gate**, against BACKUP2.
- Update NEXUS, which followed, found no gate evidence and ran a full gate of `e88e020` itself. It passed (pytest
  2145 plus 8 expected failures, vitest 1105, cargo 16). The commit on `main` and in the backup is therefore gated
  after the fact. Nothing ungated reached the running runtime.

**Decision.**
- A `pre-push` hook in the canonical repository refuses any push to `backup` unless `nexusupdate.gate_evidence`
  finds a full, clean, passing gate of that exact commit. This is the same evidence Update NEXUS uses.
- Tested both ways: it refused `e88e020` before its gate and allowed it afterwards.
- The hook lives in `.git/hooks` (not tracked); the principal's procedure is to check it is present.
- The principal no longer chains a push after a gate through pipes; the push depends on the gate's own exit code,
  and the hook enforces it regardless.

## D166 — The principal's own Claude config folder (owner A1: keep Orca's hooks; ACCOUNTS)

- **Folder.** `dcc principal-account prepare --name <name>` creates `<data root>\claude\<name>`. It writes a
  `settings.json` that is the owner's global settings without third-party (Orca) hooks and without Orca's status line.
  The owner's own guards are kept, including Teikningayfirferð's privacy hook.
- **Protection.** The folder is labelled no-read-up for Low (it will hold the account's sign-in).
- **Wiring.** The folder is named in `<data root>\config.json` `principal_claude_config_dir`. The supervisor passes it
  to every principal activation as `CLAUDE_CONFIG_DIR`.
- **Sign-in.** The owner signs in once, interactively, with that variable set.
- **Sessions.** A session is resumed only in the folder it began in, so switching accounts starts a fresh principal
  session instead of failing on resume.
- **Orca.** Orca's hooks stay in the owner's global config for the owner's own sessions.
- **Tests and mutation.** Tests cover the folder, the hook filtering and the wiring. Mutation:
  `principal-config-keeps-third-party-hooks`.
- **What remains of CP17.** This is its foundation: the one-click account switch in the app and the per-account usage
  are still to come.

## D167 — Known-flaky tests get one tracked retry (owner A7, D149)

- A test labelled `known_flaky(reason)` gets exactly one retry after a failure (pytest plugin `tests/flaky_plugin.py`),
  in every suite, including dcc-auto's Low merge gates. The retry is recorded in the report.
- Unlabelled tests are never retried.
- First label: `test_merge_gate::test_a_passing_gate_is_bound_to_the_head_and_wakes_the_principal`, which reverted the
  H1 and H3 merges under load. It is on the must-fix-before-"ready" list.
- Mutation: `known-flaky-retry-removed`.

## D168 — The owner's decisions of 2026-12-10 (from the night report's parked list)

1. Orca's global hooks are kept; the principal gets its own config instead (D166).
2. Orca: borrow its ideas now (the usage view from Claude's status-line figures, inline diff comments, a mobile thin
   viewer, ordered model fallback). Trial Orca as a cockpit after "ready".
3. The qualification projects toy-calc, nexus-low-qual and nexus-m1-qual are archived. Archived projects are hidden
   from the app's lists; files are kept, and archiving is reversible.
4. The 90 % weekly reserve stays, now an owner setting in Runtime settings (`principal_weekly_reserve`, 0.5–1.0).
5. The global worker cap stays at 3 until gate throughput improves (FINISH_PLAN, faster gating), then rises.
6. **GitHub repository creation through Git Credential Manager is approved**, under these conditions:
   - started only by the owner from the app;
   - minimal scope (create one private repository in the owner's account);
   - a short-lived token obtained from GCM for the one call, never stored or logged;
   - audited;
   - a mutation entry.
   Built by the principal (security path), as part of CP2/R1c.
7. Known-flaky tests are labelled and tracked (D167) and fixed before "ready".

## D169 — Stronger principal review for merge, data and safety paths; the wiring check (G1)

- **Why.** On 2026-12-10 the headless principal accepted C3A with a data-loss path (`git read-tree --reset -u` over the
  owner's worktree) and C12B with a panel no screen mounted. Both were caught later by the canonical principal.
- **What.** `review_guard` inspects a finished task's diff mechanically (read-only):
  - merge, git, update, protected and security modules (by path) and added lines that overwrite a worktree or the
    index, delete files, push or rewrite refs, merge, or touch labels, privileges or secrets get a **stronger review
    checklist**: name the test that fails without the change and see it fail; refusal and legitimate-path tests
    (D26); a mutation entry for each guard; no secret in prompts or logs; no weakened guard;
  - a new non-test `.tsx` under `apps/desktop/src` that no import chain from `main.tsx`/`App.tsx` reaches is a
    **blocking wiring finding** (imports made by tests never count as mounting).
- **Wiring.** The supervisor appends the findings for every `worker_done` task to the principal's activation prompt
  (`review_findings`, through `compose_principal_prompt`). Until the next NEXUS update reaches the runtime, the
  principal prompt files of dcc-auto and androidcontrol tell the principal to run the same check from the command line
  (`review_guard.py <ID> <worktree> <base>`). A UI task whose write scope excludes the app shell is accepted on its
  other criteria and listed in `<state>/wiring-todo.md` for the canonical principal to mount.
- **Replays.** Tests replay both misses (C3A: the worktree overwrite gets the checklist; C12B: an unmounted panel is
  blocking) and the legitimate path (a mounted UI change gets no finding).
- **Mutations.** `review-guard-ignores-worktree-overwrite`, `review-guard-test-imports-mount`,
  `review-findings-not-in-principal-prompt`.

## D170 — Targeted merge gates (G2)

- **Why.** Merge gates ran the whole suite (13–20 min) and held the host heavy lane, so worker sandboxes, principal
  reproductions and the next merge all waited (night of 2026-12-10/11: the gate was the bottleneck).
- **What.** `targeted_gate.py` runs in the gate's fresh Low clone of the merged head: the files the merge brought in
  (`HEAD^1..HEAD`) go to `test_select` (N09); it runs the selected pytest files plus the smoke set
  (`test_docs_integrity`, `test_mutation_catalogue`), and for desktop changes the selected vitest files and
  `tsc --noEmit`. A core file (`orch`, `api`, `store`, `commands`, `dcc`, `contracts`, `conftest`, the bridge), a
  package file or more than 25 changed files runs the complete suite. Any failing step fails the gate.
- **Wiring.** A project opts in through its `merge_gate` setting (`<state>/config.json`, argv
  `[<service python>, "src/command_center/targeted_gate.py"]`); without it the full suite runs as before.
- **The full gate stays.** Update NEXUS still requires (or runs) a full clean passing gate of the exact commit
  (pytest, tsc, vitest, cargo; `nexusupdate.FULL_GATE`), and the pre-push guard still demands one (D165).
- **Mutation.** `targeted-gate-hides-failures`.

## D171 — Owner actions from the app: merge to main, push main, switch the principal's account (G3/G5)

- **Path.** The app's `ownerAction` calls the Tauri command `owner_action` (declared in `build.rs`, granted only to
  the local main window). It checks the action name and project id and that the arguments are a JSON object, then
  hands `{"action", "project_id", "args"}` to `dcc owner-action` on standard input only. `owner_action.py` validates
  again, runs the action and appends an audit line to `<data root>/owner-actions.jsonl` (no secrets). Managed agents
  are refused (D17/D21).
- **merge_integration** merges the integration branch into `main` with `integrate_flow` (refuses conflicts, a dirty
  checked-out `main`, and a `main` that moved since the owner looked).
- **push_main** runs `git push <remote> refs/heads/main:refs/heads/main` to main's own upstream only: never forced,
  never another branch, refused when `main` is behind or has nothing new. Sign-in is Git Credential Manager's; NEXUS
  sees no token. NEXUS's agents still never push owner projects; this is the owner's button.
- **switch_claude_account** points `principal_claude_config_dir` at `<data root>\claude\<name>` only when that folder
  exists and holds a sign-in (file existence only; never read).
- **create_project** is refused with a plain reason until its security review (GitHub repository creation, D168-6).
  The setup wizard and the accounts panel stay unmounted until their routes and this action are complete (honest UI).
- **Mutations.** `owner-push-ignores-behind`, `owner-switch-unsigned-account`.

## D172 — Project setup from the app (R1, R1c; G4)

- The owner action `create_project` (D171 path) registers an existing Git repository, clones an `https://` or `git@`
  URL (Git Credential Manager signs in; no other scheme), or creates a brand-new project (`newproject`), always into
  a folder the owner names.
- It creates the integration branch (default `nexus/integration`) from the current branch when missing and registers
  the project with the launcher's own `project_init` (owner-authorized roots, Low workers by default, DeepSeek
  workers, Opus principal, two workers). The owner's build and test commands are stored; the automatic principal is
  turned on only when asked.
- GitHub repository creation (D168-6) is refused before anything is created until its own security work is done
  (token from GCM for one call, never stored).
- Mutation: `owner-create-github-not-refused`.

## D173 — A park always ends visibly: the owner's Resume command, the reserve re-check, alerts cleared by any route (plan item 1)

- **Why.** On 11 Dec (11:31–12:25) the principal parked on a weekly-reserve limit recorded under the 90 % reserve. The
  owner raised the reserve to 99 %; the park stayed, nothing told the owner, and the canonical principal lifted it by
  deleting the park file, which left its alert behind.
- **What.** `orch.lift_principal_limit(reason, by)` is the one way a park ends: it removes the park, records
  `principal_limit_resumed` with who and why, and clears the alert. It serves the reset-time route, the new owner
  command **`resume_principal`** (owner-only, audited, a calm no-op when nothing is parked), and the reserve
  re-check: after `set_runtime_settings`, a `weekly_reserve` park whose recorded usage is below the new reserve is
  lifted at once (`park_lifted` in the command result). A reserve still below the usage keeps the park.
- **Tests and mutations.** `tests/test_principal_resume.py` (raise lifts and clears; a low reserve keeps the park;
  Resume lifts and clears and is a no-op when not parked; managed agents are refused; the reset route clears).
  Mutations: `reserve-raise-does-not-recheck-park`, `reserve-park-lifted-below-usage`, `lifted-park-keeps-its-alert`.
- **Session decisions (canonical principal, 14 Dec, logged per the owner's charter).** The before/after replay of the
  slimmed instructions ran in scratch clones with planted defects (a destructive reset helper; a guard without a
  refusal test) and a clean control, each twice per variant. Both variants caught both defects every time. The
  control was rejected twice for the fixture's own faults (a report without evidence; the spec committed on the task
  branch), so it was fixed and rerun. The global worker cap is 2 while the owner works. R03 was re-dispatched as R03B
  (a fresh worktree after verifying its sources). T50 makes the process-activity test independent of the Store
  python alias. The headless principal accepts images through stream-json input (verified with Haiku), so image
  attach joins the console requirements.

## D174 — "Work is waiting and nobody is acting": the supervisor's stall alert (plan item 1)

- **Why.** Two silent stalls on 11 Dec, both found only because the owner asked: a parked principal with waiting
  reviews (11:31–12:25), and a full gate plus a write-scope wait plus a held task (12:39–12:55).
- **What.** Each supervisor tick runs `stall_check`, using `stall_watch.blockers` (S2, pure) on cheap facts. The facts
  are: the task registry, a live running gate record, whether the principal's lease is held by a live process, the
  park record, and "last progress" from folder and file timestamps (events, gate records, principal output, the task
  registry, the event store; never transcript contents). When work waits, no worker, gate or principal is acting,
  and nothing has moved for `stall_alert_minutes` (owner setting, default 10, range 2–240), it raises one owner alert
  `stuck-<project>`. The alert names up to three blockers with who must act (owner, canonical principal, principal,
  gate, supervisor). It is raised once per stall, so a desktop notification fires once, and cleared as soon as
  something acts. A park with a known resume time still alerts when work waits.
- **Acceptance.** `tests/test_stall_acceptance.py` reproduces both stalls and shows the alert at the default threshold
  (legitimate paths: running work never alerts, movement clears the alert, the threshold is the owner's).
- **Mutations.** `stall-check-never-alerts`, `stuck-alert-never-cleared`, `running-gate-counted-as-stuck`.
- **Not yet.** The desktop notification (S3, then wiring), the "Parked until T" status on Mission Control and Principal
  (S5 + route + UI), and the app banner's Resume button for `resume_principal` (D173).

## D175 — One honest status per project (plan item 2)

- **Why.** On 11 Dec Mission Control said "Idle / Everyone is idle — ready for the next mission" with Start enabled,
  while the principal was parked until Monday and reviews waited; earlier it said idle while the principal reviewed
  and while a 20-minute gate ran.
- **What.** `GET /v1/projects/{id}/status` (contract `HonestStatus`) returns exactly one state: stuck > parked > working
  > waiting > idle (`honest_status`, S5). It also returns a headline that never says "ready" unless nothing waits,
  who is working (the principal's model, kind and account folder; the workers), the blockers with who must act
  (`stall_watch`), and `start_mission`: "ok", "warn" (paused or stuck) or "queue" ("Will start at <time>" when
  parked with a known resume time). The route is read-only and built from the same facts as the supervisor's stall
  check.
- **Tests.** Route tests for a parked project with waiting work (not "ready", queue with a time) and for idle; S5's
  unit tests.

## D176 — Owner alerts on the desktop while the app is closed; the honest status in the app (plan items 1–2)

- **Desktop.** The keeper checks owner alerts once a minute. While the app is closed (the D162 exit watch), each new
  alert occurrence becomes one Windows notification (`desknotify`, S3): the text goes only through an environment
  variable, never argv or the script; at most 3 per pass; each (alert, count) once. Windows PowerShell is called by
  its absolute path: the first real toast failed with WinError 2 from a process without System32 on its PATH. A real
  test toast was shown on the owner's desktop on 14 Dec (exit 0). With the app open, its banners show the alerts.
- **App.** The honest status bar (S6) sits on Mission Control and Principal: one state with a colour, who is working
  (model, kind, account), up to three blockers with who must act, and a confirmed **Resume** that sends the owner
  command `resume_principal` (D173). Mission Control uses the honest headline (never "ready" while work waits), and
  Start a mission queues ("Will start at …") or asks first.
- **Tests.** `tests/test_keeper_notify.py`; desknotify's tests; the whole-app wiring test. Mutation:
  `desktop-alerts-never-sent`.

## D177 — NEXUS may develop work projects; provider data use is accepted (owner, 14 Dec)

- **Decision (owner).** NEXUS will also develop the owner's work projects. Their code may go to the providers the owner
  uses (DeepSeek, Claude and others). The owner accepts that providers may use submitted data; it is not a blocker
  for development. This replaces the earlier prompt rule "no client project in NEXUS".
- **Unchanged.**
  - AGENTS.md rule 4: no client names, project numbers, real file names, credentials or ids in this repository, its
    logs or reports.
  - NEXUS touches only a repository the owner registers: no recursive search of the profile or the corporate
    OneDrive, no hydration of cloud-only files, no reading of unrelated corporate documents.
  - Teikningayfirferð's privacy guard and its protected roots (counts only, never paths).
  - The owner's own rule for the Google free tier: AndroidControl only until billing.

## D178 — Resume acts on the cause of the state (owner, 14 Dec real check)

- **Found by the real check.** The status bar showed "Paused by you" with a Resume button that only sent
  `resume_principal`, which lifts a limit park, not the pause.
- **What.** The status names its resume target, broadest cause first (`honest_status.resume_action`):

  | Cause | Label | Action |
  |---|---|---|
  | All autonomy paused | "Resume all autonomy" | the owner's `autonomy_resume` control |
  | This project paused | "Resume this project" | the `resume` command |
  | The principal's activations paused | "Resume the principal" | `set_activation_allowance paused=false` |
  | A limit park | "Lift the limit park now" | `resume_principal` |

  No cause, no button. The confirmation repeats the label.
- **Tests.** One per state in `tests/test_honest_status.py`. One whole-app test per state proves the button performs
  its own action and never another cause's. The API test covers the principal-paused cause.
- **Mutations** (one per state): `resume-autonomy-wrong-target`, `resume-project-wrong-target`,
  `resume-principal-paused-wrong-target`, `resume-limit-park-missing`.

## D179 — Alerts read at a glance (owner, 14 Dec)

- An owner alert's first line says what is stopped and until when, in plain words, for example "dcc-auto: Principal
  parked until Mon 09:00, weekly limit" or "dcc-auto: Stuck, nothing has moved for 12 min". The details follow on the
  next line.
- The app banner shows the first line larger. The desktop toast uses it as its title and the details as its body, so
  it makes sense without opening the app.
- Tests: the park alert's first line, the toast title, and the banner headline.

## D180 — No desktop shortcut by default; promotion sets its own environment (owner, 14 Dec)

- **Shortcuts.** The user's Desktop can be a synced corporate OneDrive folder, so NEXUS writes and reads only the
  Start-menu shortcut by default. The Desktop is used only when a caller passes it explicitly. The existing desktop
  shortcut is left as it is; the owner removes it if wanted.
- **Promotion.** The promotion suite drops any inherited `PYTHONPATH` and sets the service interpreter's test site
  itself. An inherited `PYTHONPATH` once made a promotion fail with "No module named pytest".
- **Status bar.** The separator between the account and the worker count is fixed ("team · 0 worker(s)").

## D181 — Toasts after a re-raise; test parks are marked (14 Dec demo findings)

- **Re-raise.** A desktop toast is remembered per alert occurrence (its start time plus its count), so an alert that
  was cleared and raised again always notifies again. In the 14 Dec demo the re-raised park alert was otherwise
  silent: same id, count back at 1. Older records keyed by count are ignored, at worst one extra notification.
  Mutation `toast-occurrence-ignores-since`.
- **Test parks.** A deliberate test park (`test: true` in the park record) says "TEST:" in its alert headline and uses
  the real usage figure. The demo's invented "95% weekly" looked like a real limit to the owner.
- **Seen in the demo (correct behaviour).** Toasts are held while the app is open; the owner's window from 20:26 was
  still running, so the toast came when it was closed (22:27:36). Resume through the owner command lifted the park
  and cleared the alert.

## D182 — Task preconditions are checked before dispatch (plan item 4; the R01/R03 lesson)

- **Why.** On 11 Dec R01 and R03 were dispatched while their staged sources were still being cloned; the workers saw
  empty folders, and the tasks bounced through holds and owner questions.
- **What.** A task may declare `requires`: repository paths (`--requires PATH`) and staged research sources with a
  minimum file count (`--requires-research PATH[:MIN_FILES]`), checked by `preconditions` (P1, read-only; absolute
  paths, `..` and escapes refused). Before dispatch, the supervisor keeps a task with missing inputs READY with a
  recorded "waiting for its inputs: …" reason and a `precondition_missing` event (once per change). It dispatches as
  soon as the inputs exist. Tasks without `requires` are unchanged.
- **Tests and mutation.** `tests/test_dispatch_preconditions.py` (waits, then dispatches; the legitimate path).
  Mutation `dispatch-ignores-preconditions`.

## D183 — The owner can show the principal an image (plan item 3, first piece of the console)

- **Why.** The owner often wants to show a screenshot ("this is what NEXUS shows") rather than describe it. The headless
  principal accepts images (verified 14 Dec).
- **What.** The desktop uploads a PNG or JPEG (at most 5 MB, at most 4 per message) through the new Tauri command
  `api_post_attachment` to `POST /v1/projects/{id}/attachments`. The API checks the type, size and file signature and
  stores it as `<state>/attachments/<sha256[:32]>.<png|jpg>`, answering its id. `owner_message` takes `attachments`
  (those ids only). The principal's next activation gets the images as image blocks next to the prompt text.
  Paths outside `<state>/attachments`, other names and missing files are skipped. Workers never get attachments. A
  message without attachments is unchanged.
- **Not yet.** The message-box attach/paste UI (worker task C1) comes next; until it lands the route is only reachable
  through the API.
- **Tests and mutation.** `tests/test_image_attach.py` (upload accepted and refused, id validation, image blocks and
  the compose sidecar, text-only unchanged). Mutation `principal-image-outside-attachments`.

## D184 — Alerts carry severity and project; the owner dismisses information alerts (plan item 5)

- **Why.** Every alert looked equally urgent, alerts from all projects showed everywhere, and nothing could be put
  away. AH1 (severity, project, expiry, info-only dismissal in `alerts.py`) and A2 (banner by severity, per project,
  Dismiss on info) were built by DeepSeek workers and merged after review.
- **What.** Every place NEXUS raises an alert now says how serious it is: a dispatch stop from an unreadable
  protected list is *stopped*; a stuck project and a read protection that could not be applied need *action*; a
  principal limit park (it resumes by itself) and an unexpected app exit are *warnings*. Per-project alerts name
  their project. The app shows the selected project's alerts and the global ones. Dismiss on an information alert
  sends the owner-only command `dismiss_alert`, which refuses every other severity: those clear when their cause is
  gone. Dismissed alerts are moved to `alerts/dismissed/`, never deleted.
- **Tests and mutation.** `tests/test_alert_wiring.py` (park severity and project, info dismissed and action refused,
  owner-only), the App test for Dismiss and the project filter. Mutation `dismiss-alert-not-owner-only`.

## D185 — Autopilot preflight route (plan item 6, first piece)

- **What.** `GET /v1/projects/{id}/autopilot/preflight?run_until=back|hours|budget|done&hours=N` answers the fixed
  checklist from `autopilot_preflight` (AP1, built by a DeepSeek worker): will the principal wake (pause switches,
  limit park, activations left today), provider keys, toolchain, preconditions, DeepSeek budget, run limit. Read-only.
  The API never loads keys (R22GO), so key presence and the toolchain show as "not reported" for now; the budget
  line uses the launcher's key-free balance file. Bridge contract `autopilotPreflight`. The Autopilot screen (worker
  task AP2) builds on it.
- **Tests and mutation.** `tests/test_autopilot_route.py` (a ready project passes, a paused project and a parked
  principal fail, unknown project 404). Mutation `preflight-ignores-project-pause`.

## D186 — Temporary owner settings revert by themselves (plan §11)

- **Why.** Tonight's temporary changes (a 99% reserve, a Sonnet reviewer, the worker cap) had to be remembered and
  reverted by hand.
- **What.** `set_runtime_settings` accepts `{"value", "expires_utc", "revert_to"?}` for a setting (validated as
  usual; the expiry must be in the future). The supervisor records it in `<state>/settings-expiring.json` and, each
  tick, puts a due setting back (to `revert_to`, or to the default by removing it), with a `runtime_setting_reverted`
  event. A plain change works as before and ends any pending revert. The helpers are ES1 (DeepSeek worker); the
  wiring is the principal's.
- **Tests and mutation.** `tests/test_expiring_settings_wiring.py`. Mutation `expiring-setting-never-reverts`.

## D187 — Autopilot in the app (plan item 6, interim Run until); who is acting as the principal; "Handback"

- **What.** The app gains an **Autopilot** section (AP2, built by a DeepSeek worker): the mission, a run limit (I'm
  back / a number of hours / budget spent / goal done), "Check before starting" (D185's checklist), and Start only
  after a check with no problems and a confirmation. Start sends **one** `owner_message` mission whose text states the
  run limit in plain words and asks the principal to stop dispatching, finish or park in-flight work and write the
  Handback report at that point.
- **Interim, stated honestly.** Until the supervisor enforces Run until itself (next step of item 6), the limit is an
  instruction the principal follows, not a mechanism. The binding budgets (CP15) and the overnight DeepSeek watchdog
  still apply.
- **Also.** The Principal page shows who is acting as the principal (LS1: NEXUS's own headless principal, an
  interactive session, or none) and how many workers run. The overnight report is called the **Handback report**
  everywhere the owner reads it (HB1); the section is "Handback".
- **Tests.** AP2's and LS1's component tests; App tests: Autopilot start sends exactly one mission with the run limit,
  the run-limit wording for each choice, the renamed section.

## D188 — Run until is enforced by the supervisor (plan item 6; supersedes D187's interim Start)

- **What.** Autopilot's Start is the owner-only command `autopilot_start` (mission, run limit, hours for a timed run).
  The supervisor writes the mission text with the limit in plain words, delivers it as one owner mission and records
  the run in `<state>/AUTOPILOT.json`. Each tick, a **timed** run whose time is up is ended by the supervisor: no new
  work is started (the project is paused; Resume continues it), the principal is woken (`autopilot_ended` trigger)
  to finish or park in-flight work and write the Handback report, and the owner gets an information alert. **"I'm
  back"** (owner-only `autopilot_end`, confirmed in the app) ends a run the same way. "Budget spent" ends by the
  binding budgets (CP15) and "goal done" by the principal's judgement, both stated in the mission; neither is ended
  mechanically yet. The honest status carries the run (`autopilot`), and the app shows it with "I'm back".
- **Tests and mutations.** `tests/test_autopilot_run.py` (timed run starts and ends, "back" not ended by time and
  ended by I'm back, validation, owner-only); App tests (Start sends `autopilot_start`; the active run and the
  confirmed I'm back). Mutations `autopilot-time-limit-ignored`, `autopilot-start-not-owner-only`.

## D189 — Process-aware worker stall detection (R11 required; FINAL_PUSH item 3)

- **What.** Each tick the stall check also looks at every RUNNING worker: when it has written no event for
  `worker_stall_minutes` (owner setting, default 30) and its process tree uses no CPU (proc_activity, N10), it is
  **stalled**. The owner gets one action alert ("Worker stalled: ...; open Runs to cancel and retry"), the principal
  is woken by a `worker_stalled` trigger to decide on cancel and retry, and the blocker shows in the honest status. A
  silent but busy worker (a long test run) is not stalled. Nothing is cancelled automatically: D34 keeps the only
  automatic cancellation. Progress comes from the event store's timestamps, never from transcript contents.
- **R11** (a stuck worker is detected, shown and its cancel recommended) is now a required scenario test.
- **Tests and mutations.** `tests/test_worker_stall.py`, R11 in `tests/test_ready_scenarios.py`. Mutations
  `worker-stall-ignores-cpu`, `worker-stall-never-detected`.

## D190 — "While I'm working" switch, a project worker cap as an owner setting, the problem-report channel

- **Decided by the principal (owner's FINAL_PUSH order: "everything else is yours to decide").** `max_workers`
  becomes an owner runtime setting (1–8; the computer-wide cap still applies), so the daytime profile can keep the
  laptop usable.
- **What.** Owner-only `set_work_profile`: "working" for 1–12 hours sets one worker and parks the principal at 70% of
  the weekly allowance, as temporary settings that revert by themselves (D186); "away" puts them back at once. The
  honest status carries the active profile (`work_profile`). Owner-only `report_problem` keeps the owner's problem
  reports in `<data root>/friction/problems.jsonl` for the principal to triage and the Handback report to list (the
  CP9 friction channel). Owner questions carry `owner_only` / `route_why` from OQ1/WR1.
- **Tests and mutations.** `tests/test_work_profile_wiring.py`. Mutations `work-profile-not-owner-only`,
  `work-profile-away-restores-nothing`.

## D191 — "Budget spent" ends an Autopilot run by mechanism; console controls on the Principal page

- **What.** `autopilot_start` with `run_until: "budget"` takes a DeepSeek budget in whole cents (`budget_cents`,
  USD 0.50–15.00) and/or a number of principal wake-ups (`max_activations`, 1–100). About once a minute the supervisor
  measures what the run has used since it started (this project's DeepSeek cost from the event store, the principal's
  activations) and ends the run through BG1's decision (`autopilot_budget.should_end`, fail closed: an unreadable
  budget ends the run) exactly as a timed run ends (D188). Only "goal done" still rests on the principal's judgement.
- **Console (item 3).** The Principal page carries CC1's controls: pause the principal, resume it, stop the current
  activation (each confirmed; existing owner commands). With D183 images, the live feed and the session card, the
  owner no longer needs Trae or the terminal for the principal.
- **Tests and mutation.** `tests/test_autopilot_run.py` (budget end, bounded limits); App test for the controls.
  Mutation `autopilot-budget-never-ends`.

## D192 — CP13: automatic Android signing by NEXUS's trusted code (Mission 2 stage 0)

- **What.** The command `android_sign {apk, label}` (owner or NEXUS's principal; a worker is refused at submit and at
  execution) runs in the supervisor at the owner's integrity level. `apksign` signs the APK (a path inside the
  project's repository) with the owner's debug key through the SDK's `apksigner.jar` and the project's JDK (no
  console window; the debug-key passwords, Android's published defaults, go through the environment, never a command
  line), verifies the signed APK's certificate against the owner's pinned SHA-256
  `d4bcf96fa9964e55bb4eafeb9e817417ded51e36be0c47c52b0b339f88151d4f`, and delivers
  `<repo>-builds/<label>/<name>-signed.apk` only on a match. A mismatch is refused with an owner alert. Each signing
  is logged in `<data root>/signing/signing.jsonl` with input and output hashes and the certificate digest only.
  Workers keep their own `ANDROID_USER_HOME` (D153), so the keystore never enters a worker's folder or environment.
- **Automatic.** The principal requests signing after a build passes (no hand step); installing on the phone and head
  unit stays the owner's (USB, KDE Connect, file manager).
- **Tests and mutations.** `tests/test_apksign.py`. Mutations `apk-delivered-without-owner-cert`, `worker-may-sign`.

## D193 — Which DeepSeek build answers: the launcher's model check, recorded in each worker receipt

- **Finding (15 Dec).** Neither Kilo's events nor DeepSeek's own API name the concrete version: both report the
  alias `deepseek-flash`. What identifies the serving build is DeepSeek's `system_fingerprint`
  (`73542ed2c8053d571c85d712aa4ac397` at 22:59 UTC on 15 Dec, when DeepSeek states the alias is served by
  V4.1-Flash-1214).
- **What.** `dcc provider model deepseek` (launcher only; the API process never loads keys, R22GO) sends one chat
  request (one output token) with the owner's stored key and keeps only the reported alias, the fingerprint and the
  time in `<data root>/providers/deepseek-model.json`; the key never enters the result, the file or an error. Each
  dispatched deepseek worker records that check on its task (`provider_model`), so a later fingerprint change shows
  the build changed.
- **Tests.** `tests/test_model_probe.py` (no key in output, including a failing call; the receipt).

## D194 — OpenRouter and Google AI Studio key slots; the routes stay the owner's to enable

- **What.** Settings → Security → Service keys now offers **OpenRouter** and **Google AI Studio (Gemini)** next to
  DeepSeek. A stored key (the launcher's DPAPI store; never shown, never in the API) is injected per run only into
  the worker of its own route (`OPENROUTER_API_KEY`; `GOOGLE_GENERATIVE_AI_API_KEY`/`GEMINI_API_KEY`). Workers keep
  NEXUS's isolated Kilo config, never the owner's global Kilo (D151).
- **Unchanged.** Both routes stay refused until the owner adds `openrouter` or `google` to `allowed_worker_providers`
  (owner authority): using a billed route is the owner's decision (D14). Model choice per role then follows in Team
  Builder.
- **Tests.** `tests/test_provider_slots.py` (slots offered, key reaches only its route, routes refused until
  enabled), the existing `test_appctl` and R22GO tests.

## D195 — The keeper comes back after an interrupted update/rollback restart

- **Found (16 Dec, 01:15).** The keeper (restarts crashed services, sends the desktop notifications) had been
  disabled since 14 Dec 23:24:58: the restart step turns it off and back on in a `finally`, and the principal's hard
  kill of the mistaken rollback that night skipped the `finally`; every later restart then read it as "off by owner".
  No service crashed in that time (the keeper's last check showed every supervisor ok), but no desktop notification
  could have been sent. Re-enabled at 01:16:50 on 16 Dec (`dcc keeper enable`), restoring the owner's state.
- **Fix.** Before turning the keeper off, the restart step writes `keeper/restore-after-restart`; it is removed only
  after the keeper is enabled again. A later restart that finds the marker restores the keeper. An owner-disabled
  keeper without the marker stays off.
- **Tests and mutation.** `tests/test_keeper_restore.py`. Mutation `keeper-restore-forgets-interrupted-restart`.

## D196 — Hold reasons read in plain words

- **Found (16 Dec, backwards proof of the hold blocker).** The honest status and the stall alert showed a task's raw
  history line as the reason ("2026-12-16T01:19:43+00:00 architect -> HOLD ..."), against the plain-words rule.
- **Fix.** `stall_watch.clean_hold_reason` drops the "<time> <who> -> HOLD" prefix (and a bare "<time> added" becomes
  "on hold"); the API's honest status and the supervisor's stall check both use it.
- **Test.** `tests/test_stall_acceptance.py::test_hold_reasons_read_in_plain_words`.

## D197 — The stuck alert counts real progress only (it could never fire in a running supervisor)

- **Found (16 Dec, 01:32, backwards proof in the installed app).** A held task in an otherwise idle dcc-auto stayed
  12 minutes without the "Stuck" alert (threshold 10). The stall check counted `tasks.json`'s timestamp as progress,
  and the supervisor rewrites that file on every tick even when nothing changed, so a running project never looked
  quiet. The tests had simulated a later clock instead of real file times, so they did not catch it. D174's
  acceptance therefore held only in tests; in the running system the alert did not work.
- **Fix.** Progress is new events, gate records, principal output and the event store; not the task registry (the
  supervisor's check and the API's honest status both). A new test uses real file times with the task file freshly
  rewritten.
- **Until the fix is installed** (update window 2): the stuck alert does not fire in the installed app; the worker
  stall alert (D189) is new in the same update. Overnight on 16 Dec the principal's own monitor covered this.
- **Test and mutation.** `tests/test_stall_acceptance.py::test_a_quiet_project_is_stuck_although_the_supervisor_
  rewrites_its_task_file`. Mutation `stall-counts-task-file-as-progress`.

## D198 — The Handback report names the Autopilot run and the owner's problem reports

- **What.** `GET /v1/projects/{id}/morning-report` (the app's Handback page) now passes the project's Autopilot run to
  the report generator (RP1: one plain-English summary, e.g. "Autopilot ran until the time limit was reached (7
  hours, until Wed 07:12 UTC).") and adds `problems`: the owner's own "Report a problem" entries for the project in
  the report window, newest first (D190's friction channel). Read-only. The panel shows both (worker task HB2).
- **Test.** `tests/test_api.py::test_the_handback_report_names_the_autopilot_run_and_the_owners_problem_reports`.

## D199 — The end of an Autopilot run is the "Handback ready" desktop notification

- **Found (16 Dec, 07:13).** The first real run ended correctly at its time limit with an information alert, but no
  desktop notification: only "action" and "stopped" alerts reach the desktop. The plan (APP_VISION_GAP 7.2) asks for a
  "Handback ready" notification at the end of a run.
- **Fix.** The Autopilot-finished alert (`autopilot-<project>`) reaches the desktop although it is information only;
  other information alerts stay in the app.
- **Test and mutation.** `tests/test_desknotify.py::test_the_end_of_an_autopilot_run_reaches_the_desktop_but_other_
  info_alerts_do_not`. Mutation `handback-ready-never-notified`.

## D200 — Disk retention in the janitor and a host-wide low-disk alert (owner clean-up, 16 Dec)

- **Found (16 Dec, 18:4x).** 2.13 GB free on C:. NEXUS held about 40 GB, almost all regenerable: 233 dcc-auto task
  worktrees (13.3 GB; nothing ever removed a worktree after its merge), five `cargo-target-nexus*` folders and
  `apps/desktop/src-tauri/target*` in the canonical checkout (12.6 GB; manual desktop builds, each in a new target
  folder, none referenced by code), 15 pytest base-temp folders (2.35 GB). Runtime snapshots are ~10 MB each
  (0.28 GB for 28): not a cause. AndroidControl's folders hold 0.06 GB; it is not a disk grower today.
- **Owner authority.** The owner's clean-up instruction of 16 Dec authorizes deleting regenerable data and asks for
  a retention policy in the janitor and a disk alert. This deliberately changes the default of the new setting from
  "current behaviour" (keep every worktree) to retention on: the owner asked for it to stick.
- **Worktree retention (janitor, `retention.py`).** Each supervisor's housekeeping, at most once per
  `retention_every_s` (3600), removes a task worktree only when ALL hold: the task is MERGED or CANCELLED; its head
  is an ancestor of the task's base or the project's base branch; `git status --porcelain` is empty; its last commit
  is older than `worktree_retention_days` (2; 0 = off; owner runtime setting, "resources" group); it is a registered
  worktree of the project's repository inside the project's worktree folder and neither the repository nor the main
  checkout. The task's state is re-read under `state.lock` right before each removal. Junctions and symlinks inside
  are unlinked first (the link only; a worktree junctions `node_modules` from the main checkout), then
  `git worktree remove` runs WITHOUT `--force`, so git itself refuses a worktree that changed since the check. The
  branch stays; `ensure_worktree` recreates a removed worktree from it on demand. Events `worktree_removed`,
  `worktree_remove_failed`. Owner CLI: `dcc orch <project> retention [--apply]` (dry run by default). A retention
  error, including a `state.lock` timeout (SystemExit), never stops the supervisor.
- **Low-disk alert (keeper).** Every 5 minutes the keeper raises the host-wide alert `disk-low`: warning below
  `disk_warn_free_gb` (25), action (and so a desktop notification while the app is closed, D176) below
  `disk_action_free_gb` (10), both in `<data root>/keeper/config.json`. It clears only above the warning level plus
  2 GB, so it cannot flap (the D197 lesson). The keeper, not each supervisor, owns it: one writer per host.
- **Growth causes fixed.** Worktrees: retention above. Repository build folders: CLAUDE.md rule (build through
  `dcc runtime update`, which reuses `~/.dcc/build/cargo-target`). pytest: `tmp_path_retention_policy = "failed"`,
  count 1.
- **Tests and mutations.** `tests/test_retention.py`: the legitimate removal (real git; the branch survives and the
  worktree is recreated), each refusal (unmerged, dirty, running/held/accepted, young, unregistered, outside the
  folder, reopened under the lock, retention off), a junction whose target survives, the owner CLI end to end, and
  the alert's hysteresis. Mutations `retention-removes-unmerged-worktree`, `retention-removes-dirty-worktree`,
  `retention-removes-unfinished-task-worktree`.
- **Left for the owner (not deleted).** See `docs/status/DISK_CLEANUP_2026-12-16.md`.

## D201 — Every NEXUS spawn is windowless by construction; a runaway spawner is stopped (owner incident, 16 Dec)

- **Incident (16 Dec).** During the update's promotion suite (`pythonw -m pytest`, windowless, 21:15–22:17 UTC) 1214
  Windows Terminal console hosts (`OpenConsole.exe`, plus one `WindowsTerminal.exe`) were created 22:09–22:17, about
  150 a minute, and stayed open. explorer.exe hung at 22:50:30 (Application log 1002); the owner restarted the PC at
  22:55:42 (System log 1074, a clean restart). No NEXUS service restarted in a loop (keeper log), no task looped, and
  nothing ran after 22:17 but the leftover windows. State after the restart: keeper, supervisors and API back by
  23:02; all five state DBs pass `quick_check`; no stale locks; repositories pass `fsck`; the failed update had
  changed nothing (runtime `7d8f10a`).
- **Cause.** A console program started without CREATE_NO_WINDOW from a parent with no console becomes a terminal
  window. D93 made the flag a per-call convention: 227 spawn calls in 93 files, about a third flagged. The new
  retention code (`3ebdd96`) called git unflagged; it was flagged in `5658524`. Process creation is not audited on
  this PC (no 4688 events, no Sysmon), so the exact spawning call cannot be proven from Windows logs. A windowless
  re-run with the spawn audit (EVIDENCE) showed the class: one suite run makes 3385 console spawns without a window
  choice (git 3120; the shared test helper 1390, `dcc.py`'s git helper 549, orch's worktree calls), and a second
  route: the suite and the update run Python as `pythonw.exe` (no console at all), so a helper started that way that
  does not install any guard (a test stub, a script) gives every console child a visible window; that re-run, with
  only the entry-point guard, still left 64 visible Windows Terminal windows. A third route: the Low sandbox
  (`lowil.spawn_low`) creates processes itself (CreateProcessAsUserW), outside subprocess; a Low worker started as
  pythonw gave each of its unguarded git calls a window (about four per Low test, measured per test), and
  `inherit_console` from a console-less caller gave the child a new visible console. Each delegated console keeps a conhost
  and an OpenConsole while its terminal window stays open after the program exited. Why this morning's identical
  windowless promotion left none and the evening's left 1214 is not established (Windows Terminal was not updated;
  the Store re-registered Python 19:21–19:33).
- **Class fix (`nowindow.py`).** `install()` wraps `subprocess.Popen.__init__` once per process: every spawn gets
  CREATE_NO_WINDOW unless the caller explicitly chose DETACHED_PROCESS or CREATE_NEW_CONSOLE (no code asks for a
  visible console; a test keeps it so). Every entry point (`if __name__ == "__main__":` in `src/command_center`)
  calls it first; the test suite calls it in conftest. The child gets a hidden console, never none (D93). A
  windowless spawn of `pythonw.exe` becomes its sibling `python.exe`, so even a helper that installs nothing passes
  its hidden console on to its own console children. The Low sandbox applies the same rules to its own
  CreateProcess calls: the pythonw rule, the guard, and "inherit the console" only when the caller has one (the
  desktop terminal's pseudo console); a test keeps lowil the only raw CreateProcess caller.
- **Runaway guard.** Before each spawn the wrapper counts console hosts on the machine (cached 1 s); above
  `NEXUS_CONSOLE_HOST_LIMIT` (150; an idle desktop has about 20) the spawn is refused (`RunawaySpawn`), which ends a
  spawning loop, and the alert `spawn-runaway` (severity "stopped": banner, desktop notification while the app is
  closed) is written once. The keeper checks the count every minute: above the limit it pauses all autonomy
  (`autonomy-paused.json`, `by: keeper (D201)`) and raises the same alert; the alert clears below half the limit;
  autonomy stays paused until the owner resumes it. The keeper's own notification is exempt.
- **Forensics.** `NEXUS_SPAWN_AUDIT=<prefix>` records every spawn that arrived without a window choice by call site,
  program and running test.
- **Tests and mutations.** `tests/test_nowindow.py`: every spawn reaches CreateProcess with the flag (run, Popen,
  check_output, an unrelated flag); a child has a hidden console, not a window; every entry point installs the guard
  first; no code asks for a visible console; the guard lets a normal desktop through, refuses above the limit and
  raises the banner once, the exemption; a REAL runaway (hidden long-lived console children in a loop) stopped by the
  guard; the keeper pauses autonomy and raises the banner above the limit, and does nothing on a normal desktop.
  A pythonw helper without any guard, started normally and started in the Low sandbox: its unflagged console
  child stays invisible; lowil never gives a console-less caller's child a new console. Mutations
  `spawn-without-no-window-flag`, `pythonw-child-stays-console-less`, `low-sandbox-pythonw-stays-console-less`,
  `runaway-guard-never-trips`, `keeper-runaway-does-not-pause`.
- **If it ever happens again (owner).** Safest first action: close the NEXUS app and wait two minutes: the guard
  refuses new spawns and the keeper pauses autonomy. Do not click inside the windows, do not start an update, a gate
  or a supervisor, do not end processes in Task Manager (a supervisor ended mid-write can leave half-written state).
  If the machine stays unusable, a normal Start → Restart is safe (proven 16 Dec: state intact, services back by
  themselves); hold the power button only if Restart does not respond. Then tell the principal before resuming
  autonomy.
- **Numbering.** The handoff's planned D201–D204 take the next free numbers.

## D202 — One stuck alert per episode; never for a paused project or for held work alone (owner report, 17 Dec)

- **Report.** Since about 01:00 on 17 Dec the owner received a Windows notification "androidcontrol: Stuck, nothing
  has moved for 10 min" again and again. Facts: AndroidControl has been paused since 16 Dec 07:12 UTC (its 7-hour
  Autopilot run reached its limit: `PAUSE`, `AUTOPILOT.json` ended by the supervisor); its tasks are four MERGED and
  Q-AC on HOLD since 8 Dec ("H1.2 qualification only: parked, never merged"). The stall check raised 65
  `stall_detected` events between 16 Dec 21:00 and 17 Dec 09:03, five or six an hour, each followed 30 s later by
  `stall_cleared`. The temporary mitigation (`stall_alert_minutes` 240, reverting itself 12 hours after 16 Dec 09:13)
  had expired at about 21:13.
- **Causes.** (1) Flapping: `stall_check` emitted `stall_detected`; the new event file (and the event store's write
  mirroring it) moved the progress time, so the next tick (30 s) found "progress", cleared the alert, and after ten
  quiet minutes raised it again, a new notification each time (the notification key is the alert's start time and
  count, D181). (2) Pause ignored: a paused project with waiting work was "stuck", also in the app's status, where
  stuck ranks above parked. (3) A task on hold, with its history line as the reason, counted as waiting work for
  ever, so a finished mission with a parked task could never stop being stuck.
- **Decision.** Progress ignores the stall check's own events (`stall_detected`, `stall_cleared`, `worker_stalled`)
  and the event-store write that mirrors them (`STALL_WATCH.json` records the time of the check's own last event; the
  store counts only when written after it). One computation (`orch.last_progress_epoch`) serves the supervisor and the
  app's status. A paused project (its PAUSE, the global autonomy pause, the principal paused) is never stuck: the app
  shows it parked and its blockers are still listed. Held work alone is not stuck (it is parked on purpose); holds are
  still listed as blockers. One alert per episode: raised once, cleared when the episode ends, and while the same
  episode lasts re-notified only every `stall_realert_minutes` (new owner setting, default 240, 30–1440), with the
  title "Still stuck".
- **Change to D174.** D174 counted a hold with a reason as waiting work that could make a project stuck; that rule is
  withdrawn. A hold that needs the owner is shown in the app's blockers, not as a stuck alert.
- **Tests.** `tests/test_stall_episode.py` (real file times and a real supervisor state): one notification across
  ticks after its own event; real progress ends an episode and a new quiet spell starts a new one; re-alert at the
  interval and the owner's setting; a paused project never alerts, its alert ends, and the resumed project alerts
  (D26); global pause and paused principal; the AndroidControl shape (merged + parked) is not stuck while movable work
  beside it is; the app shows a paused project parked. Mutations: own event counted, own store write counted, paused
  is stuck, held work alone is stuck, re-alert without interval; the D174/D197 mutations were repointed at the new code.

## D203 — The gate runs pytest in the promotion's mode; a console-less process never passes on a stale stdin (17 Dec)

- **Incident.** The D201 install (owner's go, 17 Dec 08:54 UTC) passed its gate at the normal limit and was refused
  at promotion: 403 failed and 262 errors, 661 of them `OSError: [WinError 6] The handle is invalid` from
  `subprocess._make_inheritable` duplicating the test process's standard input. Nothing changed (runtime `7d8f10a`).
- **Cause (established by reproduction, EVIDENCE).** The installed updater (`7d8f10a`, before D201) runs the
  promotion suite as `pythonw -m pytest`, a GUI-subsystem process without a console. pytest's stdin capture `dup2`s a
  file onto fd 0; that closes the original standard input handle, and a GUI-subsystem C runtime does not update
  GetStdHandle (a console one does). Every later spawn that names no stdin duplicates the closed handle and fails, or,
  when the number has been reused, passes some unrelated object on as the child's stdin. Reproduced with pytest
  alone (no NEXUS code): under pythonw a 60-test spawn suite fails 51–60 tests per run; with `-s` (no capture) it
  passes; a NUL stdin from the parent does not help. The old and the new suite both lose the handle within their first
  test file under pythonw. The 16 Dec promotions passed with the same hazard; D201 most likely made it fatal by
  opening and closing a snapshot handle before nearly every spawn, which keeps the stale number free (hypothesis,
  not measured). The gate never saw it: it ran pytest as `python.exe` with a console.
- **Decision.** (1) `nowindow` (every spawn of a NEXUS process and of the suite): a spawn that names no stdin gets NUL
  when the process has no console or its standard input handle is invalid. (2) The gate's pytest step (and its isolated
  rerun) and the promotion suite launch pytest through one definition (`dcc.suite_argv`, `SUITE_FLAGS`): the service
  interpreter's `pythonw`, DETACHED_PROCESS (no console; D201 keeps an explicit choice and never rewrites it), stdin
  NUL, output captured, the mode of the installed updater's promotion. A green gate now runs the suite as the
  install will.
- **Tests.** `tests/test_suite_stdin.py`: a real console-less pythonw process that swaps fd 0 as pytest does still
  spawns; a named stdin and a usable inherited stdin are left alone (D26); gate and promotion share the launch mode.
  Mutations: `stale-stdin-passed-on`, `gate-pytest-not-in-promotion-mode`.

## D204 — The gateway audit lock file's first byte is written race-free (17 Dec promotion)

- **Incident.** The second D201+D202+D203 install (`826b98b`, owner's go, 17 Dec 10:08 UTC) was refused at promotion
  by one test: `tests/test_gateway.py::test_g6g_concurrent_appends_from_two_states_keep_a_contiguous_chain`,
  `PermissionError(13)` (3096 passed). Nothing changed. The same test had failed once under load before (EVIDENCE,
  "Load-sensitive test (G24 class)") and was recorded, not fixed.
- **Cause (reproduced deterministically).** `RemoteState._audit_os_lock` writes one byte into an empty `audit.lock`
  before locking that byte (msvcrt locks byte ranges). Two writers that both find the file empty race: the first
  writes and locks byte 0, the second's write into the locked byte is refused. A real defect, not load: load only
  widens the window.
- **Decision.** The lock file is opened unbuffered and a refused first-byte write is ignored (another writer holds
  the byte); the writer then waits for the lock as before and, at worst, appends after the bounded wait (a decision
  is never dropped). Test: another handle holds byte 0 of the empty lock file; the append succeeds and the chain
  verifies; the normal path still chains (D26). Mutation `audit-lock-init-race-raises`.

## D205 — Update evidence is only a gate run in the promotion's mode that passed pytest on its first run (17 Dec)

- **Why.** The owner asked that a green gate predict a green install. D203 makes the gate run pytest as the promotion
  does; two differences remained: a gate run by older code (pytest under python.exe) still counted as update
  evidence, and the gate passes a step after an isolated rerun of a few failing tests (load-related, D149) while
  the promotion never reruns.
- **Decision.** Every gate record carries `suite_mode` ("promotion" when its pytest ran through `dcc.suite_argv`).
  `nexusupdate.gate_evidence` accepts only a record with that mode whose pytest step passed on its first run (no
  `exit_code_first_run`). A gate green only after a rerun stays valid for other uses (merges), not for an update; the
  update then runs its own gate. Test: the evidence test's refusal list; mutation
  `update-accepts-gate-not-in-promotion-mode`.

## D206 — Known load flakes fixed before the next install attempt; D203 covers all three standard handles (17 Dec)

- **Owner request (17 Dec).** Before the next install, sweep EVIDENCE and the gate history for tests that failed
  once under load and were only recorded, and fix or list them, so an install attempt is not lost to a known flake.
- **Sweep.** EVIDENCE, 57 gate records (`~/.dcc/gates/*/gate.json`: isolated reruns) and 110 promotion logs. Already
  fixed: crash-injection restart (6 Dec), the lifecycle test's `tasks.json` read, the `test_goals` cancel window,
  `architect.lease` sharing, the update status write (retry since 15 Dec), the gateway audit lock (D204); the five
  16 Dec evening failures came from the console-window storm (D201). Real failures, fixed at the time: the
  credentials route lists. Open and fixed now: (1) `orch.config()` read `config.json` without retry (the 11 Dec
  `test_goals` continuation failure, PermissionError 13): a product defect, now a bounded retry (`read_text_retry`);
  (2) `test_r15` checked the limit alert the moment `PRINCIPAL_LIMIT` appeared, but the park writes the file first
  (test race): it now waits for the alert; (3) the mutation pilot's 180 s mutant timeout under a loaded gate
  (13 Dec): 600 s. Listed, not fixable: `test_mode1_preview ... rollback_restores` (6 Dec, unreproduced 20/20, prints
  its cause on recurrence) and an unnamed 4 Dec promotion failure (only the summary line was kept then).
- **D203 extended.** The `b0a0361` gate (promotion mode) failed one test on its first run: a D203 test spawned with
  the rule forced off and hit the stale handle. A console-less run of the changed tests then showed the same for
  stdout/stderr: pytest's capture closes fds 1 and 2 as it does fd 0. The rule now covers all three: a spawn that
  names no stdin gets NUL when there is no console or the handle is invalid; one that names no stdout/stderr gets NUL
  only when that handle is invalid (a valid redirected log, as the updater's, is still passed on). The decision test
  no longer spawns with the rule forced off.
- **Rule for new tests.** Changed tests are run in both modes before a gate: `python -m pytest` (console) and
  detached `pythonw -m pytest` with stdin NUL (the promotion's mode).
- **Tests.** `tests/test_config_read.py` (a real exclusive handle holds config.json 0.3 s; the tick read waits and
  returns the owner's value). Mutations `config-read-no-retry`; `stale-stdin-passed-on` repointed.

## D207 — NEXUS runs its own pinned, hash-checked Kilo; a missing or changed worker program alerts; child output is passed explicitly (17 Dec)

- **Incident.** The `369376d` install promoted (3099 passed) and installed the app, then failed at "Restart NEXUS
  services": "launch environment invalid: cannot resolve ['worker_command']" for androidcontrol and dcc-auto. Trae had
  auto-updated its Kilo extension to 7.9.0 at 16 Dec 23:02 UTC and deleted the 7.8.40 folder that every project's
  `worker_command` named. The supervisors that ran until then had resolved it at their start; workers could not have
  started since 23:02. The keeper blocked both supervisors after three failed restarts (12:04:35).
- **Owner decision (17 Dec).** NEXUS gets its own pinned, hash-verified copy of Kilo (7.9.0 for now), upgraded only by
  the owner's or the principal's choice; a plain alert when the worker binary is missing or changed; the owner's
  personal Kilo configuration is never read, only the binary.
- **Pinned copy (done, configuration).** `~/.nexus-tools/kilo/7.9.0/` (D98 layout: a managed tool): the extension's
  `bin` folder (40 files), each file's SHA-256 identical to the source; manifest `nexus-kilo.json` (source, time, signer,
  hashes). `kilo.exe` Authenticode Valid, signer Anaconda, Inc. (DigiCert, valid to Dec 2027); Anaconda acquired Kilo
  Code in July 2026, so the signer is consistent with the publisher (Kilo-Org, extension `kilocode.kilo-code` 7.9.0).
  `worker_command` of androidcontrol, dcc-auto and dcc points there (backups `command_center.json.bak-*-kilo`);
  archived projects are unchanged.
- **Alert (code, `workerbin.py`).** Every five minutes the keeper checks each non-archived project's worker program:
  missing, or SHA-256 different from the pinned manifest (or, for a program NEXUS did not pin, from the hash first
  seen), raises `worker-binary-<project>` (action, plain words); otherwise it clears. Hashes are recomputed only when
  size or modification time change.
- **Regression found while proving the install (D201).** A child started without named streams gets, under D201's
  CREATE_NO_WINDOW, a hidden console of its own and writes into it: every `dcc orch <project> ...` printed nothing,
  from any caller (verified from a console and from pipes). The wrapper now passes the caller's own C-runtime streams
  explicitly (fd 0/1/2) when it gives a child a hidden console; NUL remains the fallback for a console-less stdin and
  for a stale handle with no open fd (D203).
- **Tests.** `tests/test_workerbin.py` (intact pinned program; missing alerts and clears; changed pinned program;
  unpinned program compared with its first hash); `test_a_child_that_names_no_stream_writes_where_its_caller_does`
  (capfd, real child); the D203 decision test covers fd-first ordering. Mutations: `worker-binary-missing-not-alerted`,
  `worker-binary-change-not-alerted`, `child-output-swallowed-by-hidden-console`; `stale-stdin-passed-on` repointed.
