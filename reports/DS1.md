# DS1 — guards under parallel tool calls

## What changed and why

DeepSeek V4.1-Flash-1214 can issue several tool calls in one turn; every guard must give the same verdict when
many calls arrive at once as when they arrive one by one, without shared state leaking between calls.

- `tests/test_parallel_tool_calls.py` (new) proves, with 8-worker `ThreadPoolExecutor` runs compared to sequential
  baselines, that:
  1. `path_boundary.py` (Python side) yields the same allowed/refused verdicts for 50 mixed paths (25 allowed:
     done file, done-file sibling, lock file, lock queue child, module/privacy/python/temp children; 25 refused:
     the done folder itself, an unlisted lock, a sibling of the module folder and arbitrary outside files) and
     that `with_boundary` leaves its input configs unchanged and never leaks plugins between 50 concurrent configs;
  2. `content_free.references_protected` yields identical results sequentially and concurrently for 50 mixed
     protected/harmless texts and cwds under a temporary `ADCC_PRIVACY_CONFIG` protected-roots file (never the
     real one); every protected case stays refused, every harmless case stays allowed;
  3. `integrate.in_scope` yields identical in/out-of-scope verdicts for 50 paths concurrently and sequentially;
  4. `budget.check` yields identical results for 32 concurrent calls on copies of two goal/usage pairs (an ok
     case and an exceeded case) and leaves the goal, nested budget and usage dicts unchanged;
  5. `stall_watch.blockers` yields identical results for 32 concurrent calls on the same task table and leaves
     the tasks, running list, principal and limit inputs unchanged.
- `tests/js/path_boundary_parallel.mjs` (new) runs 43 mixed path-boundary cases (24 refused, 19 allowed) once
  sequentially and once concurrently with `Promise.all` against the plugin and requires identical verdicts with
  every refusal refused and every legitimate call allowed.
- `tests/mutations.json` gains `budget-check-mutates-inputs`: in `src/command_center/budget.py` the line
  `        raw = usage.get(usage_key, 0)` (occurs exactly once) becomes
  `        raw = usage.setdefault(usage_key, 0)`, which inserts missing usage counters into the caller's usage
  dict. The budget concurrency/immutability test kills it.

No production module was modified.

## Decisions made alone

- **Python-side path boundary has no per-path judge.** `path_boundary.py` exposes only config/allowlist builders
  (`with_boundary`, `external_allowlist`, overlay writers); there is no Python function that classifies one path
  as allowed or refused. I therefore exercised the Python side through `external_allowlist`'s generated rules over
  50 mixed allowed/refused paths plus concurrent `with_boundary` calls. The per-path verdict rules themselves are
  tested in the JavaScript plugin (the plugin is the actual path judge).
- **JavaScript plugin has no exported pure decision function.** The file says only the plugin may be exported;
  `decide` is module-private and `NexusPathBoundary` is the sole export. Rather than skipping the JS part, the
  Node runner imports `NexusPathBoundary` and drives its `tool.execute.before` hook (the plugin's real decision
  path, the same way the existing path-boundary tests call it) under `Promise.all`.
- **Mutation choice.** `usage.get` -> `usage.setdefault` is the smallest single-line change that mutates the
  supplied usage dict on a legitimate code path; both test scenarios omit at least one configured usage counter,
  so the mutation inserts a key and the unchanged-input assertions fail.

## Commands and results

- `python -m pytest -q tests/test_parallel_tool_calls.py` -> **6 passed** (0 failed, 0 skipped, 0 errors), exit 0.
- `node tests/js/path_boundary_parallel.mjs src/command_center/kilo_plugins/nexus-path-boundary.js` ->
  `{"ok":true,"total":43,"refused":24,"allowed":19,"mismatches":0,"wrong":0,"failures":[]}`, exit 0.
  Node ran (node v24.22.3 at `C:\Users\goe\nodejs\node.exe`); the pytest JS test was not skipped.
- Mutation kill check (in-memory replaced `budget.check` source, no repo edit) ->
  test raised `AssertionError` (`KILLED`).
- `python -m pytest -q tests/test_mutation_catalogue.py tests/test_budget.py tests/test_stall_watch.py tests/test_integrate.py tests/test_path_boundary.py tests/test_privacy.py`
  -> **4 failed, 101 passed, 1 skipped** (49.40s), exit 1. The catalogue exact-once test passed. The 4 failures
  are environment/launcher failures in untouched code: `tests/test_mutation_catalogue.py` two mutation.run tests
  and `tests/test_privacy.py::test_hook_claude_exit_codes` / `::test_selftest_passes` raised
  `FileNotFoundError [WinError 2]` when spawning `sys.executable` under this restricted profile's redirected home
  (WindowsApps python alias path does not exist there). None is caused by the DS1 change.
- The exact-once catalogue check is also covered by
  `tests/test_mutation_catalogue.py::test_every_catalogued_mutation_applies_exactly_once_and_names_its_tests`,
  which passed in the run above.

## Limitations / notes

- `python -m pytest` initially refused to run because the host heavy lane was held by a gate run; I waited for
  the gate to finish rather than bypassing the lane.
- The full `mutation.run` harness could not complete in this restricted environment because its child
  `sys.executable` path fails with `FileNotFoundError`; the kill was verified against the same source replacement
  in memory instead. The principal's environment can re-run `dcc gate mutate` normally.
- The JS plugin `tool.execute.before` hook is synchronous inside an async wrapper, so JavaScript's single-threaded
  event loop still serializes individual `decide` bodies; `Promise.all` proves no shared-state/ordering anomaly
  between interleaved hook invocations, not OS-level parallelism.
- Python's GIL still applies to the 8 threads; the tests target shared state and determinism, which is what could
  leak across parallel tool calls.
