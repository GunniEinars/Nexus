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
