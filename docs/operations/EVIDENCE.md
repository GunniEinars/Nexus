# Operational evidence index

Each entry: what ran, on which exact commits/runtimes, with which real providers, and the observed result.
"Estimated" costs are the Claude CLI's own computation under the Team subscription (not observed charges);
Kilo costs are provider-reported per message. Raw worker transcripts (`<state>/logs/`) were not read; worker
facts come from run records, done files, git and `kilo export` numeric fields.

## Probes 2026-12-04 (provider qualification)

See `PROVIDER_CAPABILITIES.md`. Kilo 7.8.40 / `deepseek/deepseek-flash`: run (21.7 s), resume, two concurrent
runs. Claude Code 2.1.336 / `claude-opus-5-5`: headless run, resume, turn-limit interruption + recovery,
advisor availability (`Fable 5.2`, not consulted). All on disposable repositories in the session scratchpad.

## R1 — Reusable activation on a disposable repository, real providers (2026-12-04, 11:29–11:38 UTC)

| Item | Value |
|---|---|
| DCC source / runtime | commit `5ad3ded` → snapshot `5ad3ded109a5`, promoted after its own suite (53 passed) |
| Project | `toy-calc` (synthetic calculator, 1 commit `7e8e5d9`), registered with `dcc project init`; repeated init left the configuration unchanged |
| Supervisor | `dcc supervisor start toy-calc` → pid 4904 (runtime `5ad3ded109a5`); auto-architect on, `--strict-mcp-config`, `acceptEdits` + explicit `--allowedTools` |
| Worker | Kilo 7.8.40, `deepseek/deepseek-flash` (session export: provider `deepseek`, model `deepseek-flash`) |
| Principal | headless Claude Code 2.1.336, `claude-opus-5-5`, one session `4963224b-b021-42b8-af60-fb3d2cc30673` across three activations (`--resume`) |
| Seeded defect | T1's prompt said "no zero-divisor handling"; the hidden acceptance file (state dir, not visible to the worker) required `ValueError("division by zero")` |

Timeline (supervisor events/run records):

1. 11:29:26 T1 dispatched (attempt 1, worker session `ses_dbf2efb3…`); T2 held (depends on T1).
2. 11:30:09 worker exit 0, done file `AWAITING_REVIEW`, head `721345b`; 11:30:12 `worker_done`, principal activation 1.
3. Activation 1 (27 turns, est. 0.513): re-ran tests in a temporary review worktree (2 passed), found `divide(1, 0)`
   raised `ZeroDivisionError` → **rejected**, wrote `T1-fix1.md` quoting acceptance #2, `set T1 CONTINUE`.
   9 permission denials: Bash/`git -C` into the state dir and worktrees outside its cwd → fix D19.
4. 11:31:12 T1 attempt 2 **resumed the same worker session**; 11:31:48 exit 0, head `3dee6cf`.
5. Activation 2 (11 turns, est. 0.722): verified acceptance 1–3, merged → `98fcd87`, `set T1 MERGED`.
6. 11:32:44 T2 dispatched only after the merge (session `ses_dbf2bf6f…`); 11:33:38 exit 0, head `dcbe24b`.
7. Activation 3 (9 turns, est. 0.900): verified, merged → `ee46687`, `set T2 MERGED`.
8. 11:37–11:38 **handover**: `supervisor stop` (STOP, pid 4904 exited by itself) → `supervisor start` on the newly
   promoted runtime `f9b48f4f4f65` → pid 29352, task state intact; then stopped.

Independent verification by the interactive principal: `git log --graph` shows both merges; `python -m pytest`
on toy-calc `main` → 6 passed; `divide(1, 0)` → `ValueError: division by zero`. Worker cost (Kilo-reported,
assistant messages): T1 session 0.008944, T2 session 0.005126. Principal: estimated 2.135 total (subscription).
Every runner exited by itself; guard plugin load marker advanced on every worker run.

Findings fed back: D19 (`--add-dir`); `orch status` does not show dependencies (principal filed an owner
question about T2's ordering) → task S1 in R2; promotion log only kept the summary line → fixed in `f9b48f4`.

## Promotion gate refusal (2026-12-04 11:35)

`runtime promote 8412662c5b24` was refused: its suite reported `1 failed, 52 passed` while the toy-calc
supervisor and a principal activation were running. The same snapshot passed 53/53 in a copy afterwards; the
failing test was not identified because only the summary line was kept (fixed: full log under
`runtime/promotion-logs/`). Treated as an intermittent, load-sensitive test; open item.

## R2 — Self-hosted development of DCC through DCC (2026-12-04, from 11:39 UTC)

| Item | Value |
|---|---|
| Development repository | this repository, base `main` at `f9b48f4` |
| Runtime controlling the run | snapshot `f9b48f4f4f65` (promoted: 53 passed) — worker changes to the source cannot alter it (D16) |
| Principal | this interactive Claude Code session (lease `interactive-principal`, pid of the session); headless auto-architect off, so one principal for the repository |
| Workers | two concurrent Kilo/DeepSeek workers, worktrees under `%USERPROFILE%\.dcc\projects\dcc\worktrees` |
| Tasks | S1: dependencies in `orch status` (`orch.py status()` + new `tests/test_status.py`); S2: unit tests for `child_env`/`stream_session_id` (new `tests/test_orch_helpers.py`). Non-overlapping write scopes |

R2 timeline and result:

1. 11:39:28/11:39:30 S1 and S2 dispatched concurrently (supervisor pid 28896, runtime `f9b48f4f4f65`).
2. S2: worker exit 0 after 179 s, head `81c7c2c` (14 tests). Principal read the diff (scope respected) and
   re-ran the full suite on the branch: **67 passed**. Merged `--no-ff` → `3122349` (after `pause`); merged main
   67 passed; `set S2 MERGED`; `resume`.
3. S1: worker head `f27db49`; principal re-ran the suite: 57 passed, but **rejected** a latent defect — a test
   stored `runner_pid=4242` without `runner_start`, so the fixture teardown would hang/fail whenever an unrelated
   process has pid 4242. Correction `S1-fix1.md` → attempt 2 **resumed the same worker session**
   (`ses_dbf25c321ffeGENwMRCLyeoAtQ`), head `7e0d3fb` (`runner_start=1`). Merged → `3ec3bc0`; merged main
   **71 passed**; `set S1 MERGED`.
4. Deployment of the self-developed change: snapshot `3ec3bc0c0f3e`, promoted after its own suite (**71 passed**),
   `supervisor stop dcc` (pid 28896 exited by itself) → `supervisor start dcc` → pid 26484 on `3ec3bc0c0f3e`.
   `orch status` now prints `deps: S1(MERGED), NOPE(missing)` (probe task S3, parked, never dispatched).
   Before promotion the same command, running the old runtime, did not — the running supervisor was not
   altered by the integrated source change until the explicit promotion.
5. Supervisor stopped; interactive lease released; no kilo/python process started during R1/R2 remained.
