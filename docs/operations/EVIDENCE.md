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

## R3 — Autonomous development of DCC-01 wave 1 (headless principal + DeepSeek workers), 13:38–14:17 UTC

Integration clone `~/.dcc/work/dcc-auto` (project `dcc-auto`), supervisor on runtime `49376dc57a64`. Mission
`R3-wave1` delivered with `orch mission` (durable owner instruction); no message was relayed by the owner or the
interactive principal afterwards.

- Principal (`claude-opus-5-5`, session `92eae73a-…`, 2 activations): planned six tasks with disjoint scopes,
  wrote specs and hidden acceptance files, dispatched them (3 concurrent DeepSeek workers).
- Reviews: L1, W1, A1, C1 accepted and merged after reproducing tests; **N1 and N2 rejected** by the principal's own
  adversarial probe (oversized strings made the normalizers raise), corrected in the same worker sessions,
  re-verified, merged. Principal's own work: `normalize.py` + cross-fixture tests (`2716d2c`); 287 passed on its main.
- Interactive principal audit before integration (merge `c50e21a`): 5,116 fuzzed events valid, no exceptions;
  tool input/output never copied; finding: raw provider type strings in `provider.unknown` → token rule (D25).
- Ingestion of R3's real logs after handover to `8b8ea49eef21`: 10 runs, 1,046 events, no drift; Kilo cost
  0.2354 (provider-reported, 209 steps), Claude 5.1575 (estimated, subscription, 2 activations); only unknown type:
  Claude `tool_progress` (37) → contract kind `tool.progress` (R4 P5).

## R4 — Autonomous DCC-06 views (14:26–16:42 UTC, interrupted by two incidents)

Mission `R4-views` delivered to the running supervisor (`8b8ea49eef21`). Principal planned V1–V4 (views) and P5
(`tool_progress`) with enforced write scopes.
- **Incident 1 (D26):** after the planning activation the post-run auth check wrote `AUTH_HOLD` although the run was
  on the subscription route (`apiKeySource: none` in all three inits) — key mismatch inside `authroute`. Held ~2 h
  (also spanning the owner's break, when dispatch was paused). Fixed in `870623b`; hold cleared with the evidence
  recorded in the project's decision log; file kept as `AUTH_HOLD.cleared-D26`.
- **Incident 2 (D28):** worker V2 left `vitest` in watch mode; the run ended only after ~2 h (exit 1). The principal
  inspected the uncommitted files, re-ran the tests, and dispatched a correction in the same Kilo session (done
  in 58 s).
- Principal reviews: V1, V3, V4, P5, V2 merged (`ed389a3`, `9eb9afd`, `cd947bf`, `9851f06`, `f220fb1`); own App
  integration `4dfcf02`/`0457d69` (WAI-ARIA tabs, health bar on every screen). It recorded that `npm`/`npx`
  require interactive approval in its headless session and did not route around the prompts; it verified the
  frontend with the already installed toolchain.
- Interactive principal verification of merged R4 (`bfe20d8`): scope audit (only `styles.css` outside the listed
  view files, part of the integration package), `tsc` clean, **53 vitest passed**, build OK, no HTML sinks,
  328 pytest passed.

## Cancellation probes (2026-12-04, bounded, nothing terminated)

- Claude 2.1.336 stream-json interrupt: requested 7.10 s → `control_response` success 7.14 s → `result`
  `error_during_execution` / `aborted_tools` 7.20 s → process exited by itself 7.96 s (code 1); tool child
  (`ping`, 75 s) gone. (A first attempt with `sleep 75` was blocked by Claude Code itself.)
- Kilo 7.8.40: `run --port N` refused connections on N in three runs; with listener discovery, the run's process
  tree had no listening socket → abort not deliverable. Each run completed by itself (~89 s). One probe without
  Python on PATH showed the Kilo privacy guard refusing shell calls (fail-closed).

## Desktop smoke tests (via `native.py`: native lane, isolated data dir, verified start, graceful close)

1. Release exe loaded the dev URL (missing `custom-protocol`); `native.py` still reported a verified start → fixed.
2. App consumed `v1/projects`, snapshot, events and a stream subscription (API counters); real registry state shown.
3. After R4 (API from the promoted runtime via the launcher): health bar (API reachable, stream live, seq 1894,
   supervisor running, no drift, configured models labelled), all 11 R3/R4 tasks, live principal activity, Runs
   view with observed attribution. Found D29 (alias `opus` on tailed events; ingestion time as start time).
All three instances closed `closed`; lane released.

## Stress testing (loaded parallel full suites)

- Before D24: 2 failures / 12 runs (lock release race) → fixed; 1 / 12 (torn read of `supervisor.json`) → fixed.
- D27 work: 4/4 runs of the lock/supervisor tests failed the new cancel test (ordering + `emit` id collision) →
  fixed; 4/4 passed after.
- D28/D30: one unnamed failure at `e1290f2` (my command chain hid it); named on the next gated run (snapshot
  directory rename, WinError 5) → fixed. Final: **6/6 loaded runs, 331 passed each** at `84d7c61`; promotion of
  `84d7c61ed1eb` 331 passed.

## Mission 03 (2026-12-04, from 17:00 UTC)

- **Schema v2 migration on real data** (`dcc-auto`, 17:56): v1 backup + pre-authority backup taken; 11 tasks imported;
  registry == pre-migration `tasks.json`; export == registry; integrity OK; `registry_migrated` event (D35).
- **Desktop shell** (Signal design system) built `7923ef9`; native smoke test 4 via `native.py`: Mission Control,
  principal workspace with real history (R4 report rendered as markdown), light theme on live data.
- **First real desktop conversation** (17:59): a message typed in the native app → command `succeeded` → delivered
  → the real principal (`claude-opus-5-5`, session `92eae73a…`, same session as R3/R4) answered in ≈ 35 s, rendered
  in the workspace. Finding: the same message reached three activations (trigger not acknowledged when the principal
  made no changes) → fixed by D37 (regression test fails without the fix).
- **R5 started from the desktop** (18:02): a 2,579-character mission submitted through the composer (verified
  complete in the inbox), planned by the real principal into F1 (visual defects), T2 (team graph), Q3 (quality),
  S4 (settings) with enforced scopes; three real DeepSeek workers dispatched from the SQLite authority.
- **Owner control during R5**: Pause from the desktop → `succeeded` (`still_running: F1, Q3, T2`), dispatch held;
  Resume from the desktop → `succeeded`.
- **Real cancellation (D34)** of worker F1 (18:09:26): owned job terminated, Kilo pid 29884 gone, job active
  processes 0, exit 3532, `requested → locally_terminated`, remote `unknown`; workers Q3 (16864) and T2 (25500)
  continued; the IDE's own Kilo processes (22304, 18208) untouched; worktree preserved. The principal accepted the
  cancellation, recorded it, and asked the owner (decision #6) whether to re-issue → D38 (cancellation wakes the
  principal). Owner answered from the desktop (18:17, re-issue + critical-path defect).
- **Promotion + handover during active development** (≈18:12): runtime `d17f9bd114da` (gate 342 passed); the set of
  running worker processes was identical before and after the supervisor handover.
- Principal review during R5: Q3 rejected for a real data defect (legacy events carry no attempt number, so run
  outcomes would mis-attribute) and corrected in the same worker session.

### R5 outcome (2026-12-04 18:02–18:35 UTC) and follow-ups

- Planned and executed by the real principal (session `92eae73a…`): T2 Team graph, Q3 Quality (rejected once for
  attempt attribution, corrected), S4 Settings, F1B (re-issue of the cancelled F1, on the owner's desktop decision,
  plus the critical-path defect), and its own integration (`150eb97`/`6703ed4`, Alt+7..9, preferences hook).
  Merged into `main` as `9616073` after the interactive principal's audit (scope: `apps/desktop/src`, `reports/`
  only; no dependency changes; no HTML sinks or colour literals). Verification on merged `main`: tsc clean, vitest
  131 passed, build OK, pytest 343 passed.
- Native visual review of R5 (screenshots in `docs/design/screenshots/2026-12-04/`): Quality and Settings accepted;
  **Team graph rejected** (17 single-rank nodes unreadable after fit) → fixed by the interactive principal
  (`3d5eb05`, outstanding work by default, pruned edges, minimum zoom), re-verified natively.
- **Schema v3 migration on real data** (`dcc-auto`, 18:48): backup `dcc-v2-…`, integrity OK. **Reprocessing**
  (`dcc store reprocess dcc-auto`, D39): 9 of 30 real logs changed; current view 0 `provider.unknown` (the 40
  originals kept in history), 59 `tool.progress`; 205 supersession links at normalizer v3; a second run changed 0.
