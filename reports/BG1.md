# BG1 — When has an Autopilot run spent its budget? (plan §7.2; D188)

## What changed and why

- Added `src/command_center/autopilot_budget.py` (standard library only, no I/O): `should_end(run, spent, limits) -> dict`
  returning `{"end": bool, "reason": str}`.
  - Only an active run with `kind == "budget"` is considered (`active` must be literal `True`); any other run returns
    `{"end": False, "reason": ""}` before reading `spent` or `limits`, so other run kinds are unaffected even with
    malformed inputs (D26 legitimate path).
  - `limits` accepts `deepseek_usd` (int/float or `None`) and `principal_activations` (int or `None`); `None` or a
    missing key means no limit. Both unset → `{"end": False, "reason": "no budget is set for this run"}`.
  - A limit is reached at the limit itself (`spent >= limit`). Reasons are plain words with the exact required wording:
    `"the DeepSeek budget of $5.00 is spent"`, `"the 20 principal activations are used"` (singular
    `"the 1 principal activation is used"`). When both limits are reached the reason names `deepseek_usd` first.
  - Malformed numbers in a present limit, or in a spent counter a configured limit needs (bool, NaN/infinity, negative,
    wrong type, non-dict `limits`/`spent`, explicit `None` spent value) fail closed with
    `{"end": True, "reason": "the run's budget could not be read"}`. A spent counter that is absent from `spent` for a
    configured limit also fails closed: an unmeasured counter must never let a run spend without limit.
- Added `tests/test_autopilot_budget.py`: 15 tests covering the active budget run under and at both limits, each limit
  alone, reason order, zero limits, no-limit reason, non-budget/inactive/malformed runs, fail-closed limits and spent
  values, malformed or missing spent counters ignored for an unconfigured limit, a missing spent counter for a
  configured limit failing closed, and result shape.
- Added `reports/BG1.md`.

## Decisions made alone

- **Reason order:** `deepseek_usd` before `principal_activations`, matching the order the task lists in both `spent`
  and `limits` and its reason examples. This is documented in the module as the fixed order.
- **Missing spent counter (changed in fix 1):** originally a key absent from the `spent` dict counted as `0` following
  `budget.py`; review 1 of `4e6253a` noted this was fail-open for a stop guard (an unmeasured counter would let a run
  spend without limit). Now an absent counter for a configured limit fails closed with
  `{"end": True, "reason": "the run's budget could not be read"}`, while an absent counter for an unconfigured limit is
  still ignored and the other configured limit decides (D26 legitimate path). A present non-number or explicit `None`
  remains malformed and fails closed.
- **`principal_activations` type:** strictly `int` (not bool, not float such as `2.0`), since activations are a count;
  `deepseek_usd` accepts int or float.
- **Non-dict `spent`/`limits`:** fail closed as malformed (including `None`), rather than being treated as empty.
- **`docs/DECISIONS.md` not edited:** the assignment restricts the commit to the three named files; the principal can
  append the decision entry during integration.

## Commands and tests run

All commands ran in the worktree on the final head unless noted.

- `python -m pytest -q tests/test_autopilot_budget.py` — repeated attempts while the gate run held the host heavy lane
  were refused with exit 4 and no tests run: "the host heavy lane is held by gate run AI Development Command Center
  (pid 72112); ad-hoc tests wait for it (D144)". The guard was not bypassed; the command was retried after waiting.
- First successful run on the pre-fix head: 1 failed, 13 passed in 0.30s, exit code 1 (the test expected non-dict
  `spent=None` to fail closed while the module still treated it as empty; fixed the module).
- First review head: `python -m pytest -q tests/test_autopilot_budget.py` — **14 passed in 0.16s**, exit code 0 (the tool
  printed no failed, skipped or error counts).
- Fix 1 head: `python -m pytest -q tests/test_autopilot_budget.py` — **15 passed in 0.20s**, exit code 0 (the tool
  printed no failed, skipped or error counts).

## Limitations and open questions

- The module is not wired into the supervisor or `AUTOPILOT.json` handling; the assignment only asked for the pure
  decision function and its tests.
- The full repository suite was not run (out of scope for this assignment).
