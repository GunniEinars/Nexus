# Architecture

Platform: **Windows** (process liveness via kernel32 `OpenProcess`/`GetProcessTimes`, Toolhelp snapshots,
detached process creation flags, user32 window enumeration). Python 3.12, standard library only.

## Components

| Component | File | Role |
|---|---|---|
| Supervisor / CLI | `src/command_center/orch.py` | task registry, dispatch, detached runners, events, lease, lanes, pause/stop, headless architect activation |
| Settings | `src/command_center/adcc_settings.py` | the single configuration interface (installation JSON + runtime knobs) |
| Task builder | `src/command_center/make_task.py` | `orch.py new`: render worker prompt from the preamble, build the task record |
| Janitor | `src/command_center/janitor.py` | orphan detection in the build output (never terminates) |
| Native lifecycle | `src/command_center/native.py` | isolated launch, verification, graceful WM_CLOSE, instance registry |
| Orphan list | `src/command_center/orphans.py` | owner-facing list of janitor-verified orphans |
| Activation | `src/command_center/dcc.py` | project registration, runtime snapshots/promotion, per-project supervisor start/stop (D16, D17) |
| Privacy guard | `privacy/content_free.py`, `privacy/privacy_rules.py` | refuses tool calls touching protected locations; sanitizes wrapped output |
| Hook templates | `templates/hooks/` | Claude Code PreToolUse hook snippet, Kilo plugin |
| Prompt templates | `templates/prompts/` | worker preamble, architect prompts |

Actors: the **owner** (human; commands in README), the **architect** (an interactive Claude Code session, or a
headless `claude -p` activation started by the supervisor), **workers** (Kilo CLI runs, one per task, each in its
own git worktree). Workers never touch the registry; the architect changes state only through the CLI.

## Files (state directory)

```
<state>/
  tasks.json            registry: one record per task; written only by orch.py under state.lock
  state.lock            exclusive-create lock: "<pid> <creation time>"; stale when that process is gone
  config.json           runtime knobs (re-read every tick); architect_session written by the architect runner
  supervisor.pid        "<pid> <creation time>" of the running supervisor (duplicate refusal)
  supervisor.json       last tick: pid, time, running count, paused
  PAUSE / STOP          owner/architect switches (no new dispatch / supervisor exits)
  architect.lease       architect authority: holder, pid, pid_start, mode (interactive|headless), heartbeat
  architect-activations.json   headless activations (per-day cap)
  events/<id>.json      events, exclusive create, "acked" flag
  done/<task>.json      completion file written by the worker
  runs/<task>-<n>.json  run record: start/end, exit code, worker pid, session id, guard-marker advance
  logs/<task>-<n>.jsonl raw worker transcript (PROTECTED: never read in an agent session)
  arch-logs/            headless architect output
  prompts/              _preamble.md, <task>.md, continue prompts
  native/               native instance registry
  janitor.json          janitor observations, reported keys, poisoned build dirs
<root>/<lock_dir>/HEAVY.lock, NATIVE.lock, <lane>.queue/   lane locks and FIFO tickets
<worktree_parent>/<worktree_prefix><branch>                task worktrees
```

## Task state machine

```
          add/new
            |
          READY ----------------------------(deps all MERGED, not PAUSED, < max_workers)----+
            ^                                                                              v
   architect|set READY                                                                  RUNNING
            |                                                                              |
   CONTINUE <---- RETRY_WAIT <--- fast failure (exit != 0, < fast_fail_seconds,            |
   (dispatchable)   (backoff)      auto_retries < max_auto_retries)  <---------------------+
            ^                                                                              |
            |                            done file present  ------------------------> WORKER_DONE
            |                            no done file, exit 0 ------------------------> WORKER_STOPPED
            |                            no done file, exit != 0 (or retries used up) -> WORKER_FAILED
            |                            worktree/launch error -----------------------> DISPATCH_FAILED
            |
   architect: set <ID> CONTINUE --continue-prompt F   (from WORKER_*, NEEDS_FIX, ...)
   architect: REVIEWING / NEEDS_FIX / ACCEPTED / MERGED / PARKED / HOLD (any non-dispatchable state)
```

- Only `READY` and `CONTINUE` are dispatchable; only `MERGED` satisfies a dependency (new worktrees branch from the
  base branch, so unmerged work must not unblock dependants).
- `set` on a task whose runner is alive is refused.
- A continuation (attempt > 1) resumes the worker session (`-s <session_id>`) when one was recorded.
- Priority: lower `priority` dispatches first (default 50).

## Supervisor tick (`supervise`, every `tick_seconds`)

1. Under `state.lock`: for each RUNNING task whose runner (pid + creation time) is gone, read its run record and
   done file, close its registered native instances, and classify (see state machine) emitting exactly one event.
2. `RETRY_WAIT` tasks whose `retry_at` passed become `CONTINUE` (with the original prompt).
3. Clear orphaned lane locks.
4. Unless PAUSE exists, dispatch dispatchable tasks in priority order up to `max_workers`, re-checking PAUSE before
   each launch (D5). Dispatch: create the worktree if missing (`git worktree add [-b branch] <wt> <base>`), link
   configured dirs, delete a stale done file, spawn the detached runner.
5. Save the registry; maybe activate the headless architect; housekeeping every `housekeeping_every_ticks` ticks
   (janitor, abandoned-window sweep, `worker_overrun` after `worker_overrun_hours`).
6. Write `supervisor.json`.

`supervise` exits when STOP exists (or after `--max-ticks`); running workers keep running; nothing is deleted.
Duplicate supervisors are refused via `supervisor.pid`.

## Runner (`orch.py _runworker`, detached)

Spawned with `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB | CREATE_NO_WINDOW`
(fallback without breakaway), cwd = the worktree. Runs
`<worker_command> run --format json --dir <wt> -m <model> --title "<ID> #<n>" [-s <session>] <prompt text>` with
PATH prefixed by `extra_path`, `CARGO_TARGET_DIR` set to the first non-poisoned build dir, and (addition)
`ADCC_TASK_ID/ADCC_ATTEMPT/ADCC_STATE_DIR/ADCC_DONE_FILE`. Output goes to `logs/<ID>-<n>.jsonl`; the first
`"sessionID"` in it becomes the task's session id. The run record notes whether the Kilo guard plugin's load marker
advanced during the run (`guard_loaded_advanced`), i.e. evidence the privacy plugin was loaded.

No `--auto` and no `--pure` are passed to Kilo, so the global privacy-guard plugin and the Kilo allow-list apply.

## Events

`emit(kind, task, **data)` creates `events/<timestamp>-<task>-<kind>-<seq>.json` with exclusive create, so an id is
written at most once. `wait-event` returns unacknowledged events of the trigger kinds; `ack <ids|all>` marks them.

Trigger kinds (wake the architect): `worker_done`, `worker_stopped`, `worker_failed`, `dispatch_failed`,
`supervisor_error`, `worker_overrun`. Informational: `dispatched`, `worker_fast_fail_retry`,
`architect_run_ended`, `orphan_detected`, `heavy_lock_released`, `native_closed_after_worker`,
`native_abandoned_closed`, `supervisor_started`, `supervisor_stopped`.

## Architect lease and activation

- Interactive architect: `lease acquire --holder interactive --pid <session pid>`; keeps `wait-event` running in the
  background (its exit re-activates the Claude Code session). An interactive lease lasts while its process lives.
- Lease free = no lease, holder pid dead, or a headless lease whose heartbeat is older than `lease_stale_seconds`.
- If `auto_architect` is true, the lease is free and trigger events are pending, the supervisor starts
  `orch.py _runarchitect` detached (cwd = `main_checkout`), which runs
  `<architect_command> -p --model <architect_model> --permission-mode <mode> --output-format stream-json --verbose [--advisor A] [extra args] [--resume <session>]`
  with the prompt on stdin (D13)
  and holds the lease (`headless-runner-<pid>`) until it exits; it then releases the lease, stores
  `session_id` as `architect_session` in `<state>/config.json` and emits `architect_run_ended`. Capped at
  `architect_max_activations_per_day`. There is never more than one architect with integration authority.

## Lock lanes

`orch.py heavy acquire|release|show [--lane native] --package ID [--summary T] [--pid P]`. The lock file is created
exclusively and holds `"<package> <time> <summary>\npid=<pid> pid_start=<start>"`; the pid defaults to the
caller's nearest worker/architect session ancestor (`session_process_names`). Exit code 3 = busy. FIFO tickets: D7.
Orphan clearing: D3.

## Janitor

See D1. Ownership = executable path under `root` matching `build_dir_patterns`. Thresholds via runtime `janitor`
(`min_age_s` 3600, `idle_window_s` 600, `idle_cpu_s` 2.0). State in `<state>/janitor.json`.

## Native lifecycle

See D2, D4, D6. `native.py launch --package ID --purpose T [--cdp PORT] [--wait-webview S] -- <cmd...>`,
`native.py close --package ID`, `native.py list`. Close results: `closed`, `already_exited`,
`closed_with_lingering`, `blocked_by_dialog`, `still_running`, `no_window_still_running`.

## Privacy guard

`privacy/content_free.py` is called by the Claude Code PreToolUse hook (`hook-claude`, exit 2 = refuse) and by the
Kilo plugin (`check-json` before a call, `filter` after it). Rules (`privacy_rules.py`): configured roots and
markers; `.content-protected` marker files at any depth above a path; configured path regexes; optional sqlite
source-root rule; application-command patterns; recursive enumeration/copy of user folders always refused; quoted
pieces joined before matching. A protected location may only be touched by ONE wrapped call
`python content_free.py run -- PROGRAM ARGS` with no shell operators; its output is sanitized (numbers, hashes,
booleans, family codes and repository identifiers survive; other words become `<.>`). Configuration:
`privacy/protected_roots.json` (local) or `ADCC_PRIVACY_CONFIG`, else the committed example. Authorised corpora:
`privacy/authorized_corpora.json` (local) — a root is returned only after its `SHA256SUMS` verify.

## Configuration

Installation file: `ADCC_CONFIG` or `./command_center.json` (relative paths resolve against the file's directory;
the resolved path is exported to child processes). Keys (defaults in `adcc_settings.DEFAULT_INSTALL`):

| Key | Default | Meaning |
|---|---|---|
| `root` | `.` | workspace root (locks, build dirs, worktrees) |
| `state_dir` | `state` | state directory |
| `repo` | — | git repository worktrees are created from (required to dispatch) |
| `base_branch` | `main` | base when a task has no `base` |
| `worktree_parent` / `worktree_prefix` | root / `wt-` | worktree naming for `new` |
| `worktree_links` | `[]` | relative dirs junctioned from `main_checkout` into new worktrees |
| `main_checkout` | repo | architect cwd |
| `python` | running interpreter | interpreter for runners |
| `worker_command` / `architect_command` | `["kilo"]` / `["claude"]` | argv prefixes |
| `session_process_names` | basenames of the two commands | session-ancestor detection |
| `extra_path` | `[]` | prepended to worker PATH |
| `set_cargo_target_dir`, `cargo_target_prefix` | true, `cargo-target-ws` | worker build dir rotation |
| `build_dir_patterns` | `cargo-target-[^/]+/`, `wt-[^/]+/.*?/target/` | janitor ownership (regex, relative to root) |
| `lock_dir`, `heavy_lock`, `native_lock` | `locks`, `<lock_dir>/HEAVY.lock`, `<lock_dir>/NATIVE.lock` | lanes |
| `lane_queue_stale_seconds` | 600 | FIFO ticket staleness |
| `state_lock_timeout_seconds` | 60 | registry lock wait |
| `wait_event_poll_seconds` | 20 | `wait-event` poll |
| `guard_loaded_marker` | `~/.config/kilo/content-free-guard.loaded` | Kilo plugin load evidence |
| `architect_prompt_file`, `preamble_file` | `<state>/architect_prompt.md`, `<state>/prompts/_preamble.md` | prompts |
| `privacy_guard_script` | `privacy/content_free.py` of this project | `{GUARD}` in prompts |
| `export_task_env` | true | `ADCC_*` variables for workers |
| `native.*` | see example | instances root, isolation env, browser args, window classes, app exe patterns, WebView exe, sweep age |
| `runtime.*` | see below | defaults for runtime knobs |

Runtime knobs (`runtime` block, overridden by `<state>/config.json`, re-read every tick): `max_workers` 3,
`model`, `tick_seconds` 30, `fast_fail_seconds` 120, `max_auto_retries` 3, `retry_backoff_seconds`
[120, 600, 1800], `auto_architect` false, `architect_model`, `architect_permission_mode` auto,
`architect_max_activations_per_day` 12, `architect_advisor` none (D14), `architect_extra_args` [] (D13),
`lease_stale_seconds` 5400, `worker_overrun_hours` 6,
`housekeeping_every_ticks` 10, `janitor` {}, `architect_prompt_file`, `worktree_retention_days` 2,
`retention_every_s` 3600 (D200: the janitor removes finished, merged, clean worktrees; `orch retention [--apply]`
shows or applies it now). The keeper raises the host-wide `disk-low` alert (warning below `disk_warn_free_gb` 25,
action and a desktop notification below `disk_action_free_gb` 10; both in `<data root>/keeper/config.json`).

**Execution profiles (D46).** `execution` {} — explicit overrides per role, e.g.
`{"principal": {"reasoning_effort": "high"}, "worker": {"reasoning_effort": "medium"}}`. Also read from
`<data root>/config.json` `execution` (global) and from a task record's `execution` (task level). Resolution order:
global → project → task, with team preset, role, agent, mission and turn levels reserved in `profiles.LEVELS`.
Values are exact harness tokens validated against `config/adapters/<harness>.json`. An unsupported value marks the
task `DISPATCH_FAILED` (or refuses the principal activation) and is never translated. With `{}` no flag is passed,
which is identical to the behaviour before D46. The worker configuration is resolved and frozen at dispatch
(`execution_applied` on the task). Every `run.ended` carries `execution` records (requested / applied /
confirmed state), and a principal activation also writes `arch-logs/<run>.execution.json`.

## Activation and runtime snapshots (`dcc.py`, D16)

```
<DCC_DATA_ROOT or %USERPROFILE%/.dcc>/ (D18)
  projects/<id>/project.json          identity: id, canonical repo root, root commit, base branch, runtime pin
  projects/<id>/command_center.json   generated once by `project init`, then owner-edited (never overwritten)
  projects/<id>/state/                the orch state directory of this project (layout above)
  projects/<id>/worktrees/            task worktrees (outside the managed repository)
  projects/<id>/supervisor-console.log
  runtime/<commit12>/                 immutable snapshot (git archive of a commit) + MANIFEST.json (SHA-256 per file)
  runtime/current.json, promotions.jsonl   promoted snapshot and promotion evidence (test result)
```

`supervisor start <id>`: refuses a live supervisor, resolves the runtime (`--runtime COMMIT|current|dev`, else
the project pin, else current), verifies the manifest, clears a leftover STOP, starts `orch.py supervise`
detached with `ADCC_CONFIG` and a scrubbed environment (D13), and reports ready only when its own pid owns
`supervisor.pid` and has written a tick. `supervisor stop <id>` writes STOP and waits (wall clock) — it never
terminates. `dcc orch <id> ...` runs `orch.py` of the runtime the supervisor runs with the project config.
