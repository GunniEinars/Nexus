# Current state (2026-12-03, initial extraction)

## What this repository is

A copy-first extraction of the orchestration harness that ran coding-agent workers and an architect for one
application project. The reusable core (supervisor, janitor, native lifecycle, orphan list, privacy guard, prompt
and hook templates) was copied and generalised behind one configuration file. Application-specific release and
qualification tooling of the source was not copied. The source locations were only read, never modified.

## Does NOT exist yet

- **No Command Center UI.** There is no graphical or web "Command Center"; the system is a CLI plus files.
- **The owner's Command Center product/build plan was not found locally.** A name search (`*ommand*`, two levels
  deep under the user's `Build` folder) found nothing besides this repository; folders named "Deepseek Harness" and
  "Harness folder" exist there and were not inspected. User folders (Documents/Desktop/OneDrive) were deliberately
  not searched (privacy guard). Any roadmap for a UI/product must come from the owner.
- No installer/packaging (run from source), no CI, no cross-platform support (Windows only).
- No licence (see NOTICE.md).

## Verified in this repository (with stubs; 2026-12-03)

Test suite: `python -m pytest` (Python 3.12.10, pytest 9.1.1) — 49 tests. The worker and architect binaries are
stub Python scripts (`tests/stubs/`) on a disposable synthetic git repository; no Kilo or Claude session is started.

- Dispatch of a READY task into its own worktree/branch; run record, session-id capture, `-s` resume on retry.
- Dependency sequencing: a dependant stays READY on WORKER_DONE and ACCEPTED, dispatches after MERGED.
- Completion: `worker_done` exactly once across repeated ticks; `wait-event`; `ack`.
- Fast failure: bounded auto-retry with backoff (`RETRY_WAIT` -> `CONTINUE`), then `worker_failed`; backoff delay
  respected.
- Runner exit without a done file: exit 0 -> `worker_stopped`, exit 1 (slower than `fast_fail_seconds`) ->
  `worker_failed`; continue prompt re-dispatches.
- Pause blocks dispatch, resume restores; STOP makes `supervise` exit by itself; `--max-ticks`.
- State lock: held lock refuses a second writer after the configured timeout; stale lock (dead pid) recovered;
  duplicate supervisor refused; state change on a running task refused; dispatch failure recorded.
- Architect lease: acquire/release/refusal, dead-pid takeover, headless staleness and heartbeat.
- Headless architect activation **mechanism** with a stub architect: lease held by the runner and released,
  `architect_run_ended`, `architect_session` stored, output in `arch-logs/`, no activation while an interactive lease
  is held.
- Heavy and native lanes: independent, one job each, CLI busy exit code 3, release only by owner, FIFO tickets,
  orphaned-lock clearing (and non-clearing for running owners, live pids and unsupervised holders), clearing from a
  supervisor tick.
- Janitor selection rules (pure function) and one faked full pass (report once, poisoned dir, no termination).
- Privacy guard with a temporary configuration: protected root refused / normal path allowed (Read, Bash, Glob),
  markers, path patterns, quoted-piece assembly, `.content-protected`, application-command guidance, wrapped
  invocation allowed only without shell operators, user-folder enumeration refused, `hook-claude` exit codes,
  `check-json`, `selftest`, sanitizer, corpus registry placeholder refusal and SHA256SUMS verification.
- Configuration: env var / cwd default, relative paths, placeholder refusal.

End-to-end CLI run (one, against a temporary synthetic repo + state dir, stub worker): `add` x2 with a dependency,
`supervise --max-ticks 400` in the background, `status`, A ran to WORKER_DONE while B stayed READY, `wait-event`,
`pause`, `set A MERGED`, B not dispatched while paused, `resume`, B dispatched and finished, `ack`, `stop` ->
`supervise` exited by itself (code 0, pid file removed), `python -m command_center status` exit 0, no runner alive.
The temporary directories were removed afterwards.

## Not re-verified here (verified in the source project per its README, or never)

- Real Kilo worker dispatch, the Kilo privacy plugin refusing a probe inside a real Kilo session, session resume of
  a real Kilo session.
- Real headless `claude -p` activation (permission mode, `--resume`, the hook inside it).
- `native.py` against a real application (WebView2 verification, WM_CLOSE on the app window, `blocked_by_dialog`)
  — not exercised at all in this repository.
- Janitor on real orphaned processes; abandoned-window sweep (disabled by default here).
- The Claude Code PreToolUse hook installed from `templates/hooks/` (the template was not installed by this
  extraction; the guard logic behind it is tested).
- `privacy/kilo_session_purge.py` (destructive; not run).
- Long-running behaviour (overrun notice after hours, lease staleness at real timescales, many workers in parallel).

## Known limitations

- Windows only (ctypes kernel32/user32).
- `pending events` in `status` counts informational events too (unchanged from the source).
- The supervisor picks up code changes only after a restart.
- A worker that asks a question ends its run (`worker_stopped`); the architect answers via a continue prompt.
- The interactive wake-up depends on the architect's Claude Code session staying open; the headless fallback needs
  `auto_architect: true`.
