# RP1 — Handback report names the Autopilot run (plan §7.2, D188)

## Changed
- `src/command_center/morning_report.py`
  - Added optional `autopilot` input to `build(state_dir, since_utc, autopilot=_UNSET)` accepting the
    `orch.autopilot_view` record (`{"active", "kind", "limit", "started_utc", "ended_utc", "end_reason"}`) or `None`.
  - Added `_autopilot_section`: returns `None` for no run; otherwise a section with
    `{"active": bool, "limit": str, "started_utc": str|None, "ended_utc": str|None, "end_reason": str|None,
    "summary": str}`. The summary is one plain-English line:
    - active: `Autopilot is still running until {limit}.` (or `Autopilot is still running (run limit not recorded).`)
    - ended with reason: `Autopilot ran until {reason} ({limit}).` (or `... (run limit not recorded).`)
    - ended without reason: `Autopilot ended (reason not recorded; limit: {limit}).` (or
      `Autopilot ended (reason and run limit not recorded).`)
- `tests/test_morning_report_autopilot.py` — new tests for omitted input (old exact shape), explicit `None`
  (`autopilot: None`, rest unchanged), ended run, active run, missing times/reason/limit, and non-dict input.
- `reports/RP1.md` — this report.

## Decisions taken alone
- **Sentinel for omitted input.** The existing `tests/test_morning_report.py::test_build_covers_every_category_and_the_exact_shape`
  asserts the exact six-key set and the assignment forbids changing that test file. To keep every existing test green
  while supplying the required `"autopilot": None` when no run is given, `build` uses a private sentinel: omitting the
  third argument preserves the exact legacy report shape (the API's existing 2-argument call path), while passing the
  record or `None` explicitly adds the `"autopilot"` section (`None` for `None`).
- A missing/blank `limit` becomes `""`, and missing/non-string times or reason become `None`; malformed non-dict input is
  treated as no run (`None`), so the report never raises.
- `end_reason` wording reuses the recorded reason verbatim (so the assignment's example, "the time limit was reached",
  reproduces the example sentence exactly).

## Verified
- `python -m pytest -q tests/test_morning_report_autopilot.py tests/test_morning_report.py`
  → 29 passed in 0.61s (exit 0).
- `python -m pytest -q tests/test_api.py::test_morning_report_route_lists_the_night_and_defaults_to_twelve_hours`
  → 1 passed in 1.50s (exit 0).

## Limitations / follow-ups
- `src/command_center/api.py` was not changed (outside the allowed commit scope), so the HTTP morning-report route still
  calls `build(state, since)` and does not yet pass the Autopilot run record; a follow-up should wire
  `orch.autopilot_view(state)` into that call and update the app's `MorningReport` type.
- `docs/DECISIONS.md`, `docs/ARCHITECTURE.md` and `docs/CURRENT_STATE.md` were not updated because the commit scope
  limits changes to the three named files; the repository rule to append a DECISIONS entry should be honoured in the
  integration follow-up.
- Open question: if hidden consumers expect `"autopilot": None` on the 2-argument legacy call, that conflicts with the
  existing exact-set test; the sentinel keeps the existing suite green while supporting explicit `None`.
