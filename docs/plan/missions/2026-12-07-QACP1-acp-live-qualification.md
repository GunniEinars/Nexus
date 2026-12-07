## Package QACP1 — bounded live ACP qualification (owner mandate MORN §21; D108)

A deliberately small, real engineering task. It runs over **ACP** (`transport: acp`) on the default DeepSeek route
(`deepseek/deepseek-flash`, the authorized worker route). Its purpose is to qualify NEXUS's ACP dispatch end to end:
- the pinned model;
- permission requests answered by the NEXUS workspace policy;
- structured events;
- the session;
- the done file;
- review and integration.

**Goal:** add edge-case tests for the principal activation allowance.

**Write scope:** create exactly one new file, `tests/test_allowance_edges.py`, plus your report `reports/QACP1.md`.
Do not modify any other file.

**What to test:** `allowance.effective` and `allowance.report` in `src/command_center/allowance.py`. Import them the
way `tests/test_allowance.py` does. Write these tests:
1. A temporary limit for a different date is ignored, and the permanent default applies.
2. A temporary limit whose `limit` is a bool or a string is ignored.
3. A missing `architect_max_activations_per_day` falls back to `allowance.DEFAULT_DAILY`.
4. `report` on an empty state folder returns 0 consumed, the full allowance remaining, and an empty history.
5. `report` counts only activations whose time starts with the effective date.

Pass `now_local=` explicitly; never depend on the wall clock.

**Verification:** run `python -m pytest -q tests/test_allowance_edges.py` and confirm that every test passes. If a
behaviour differs from the list above, do not change the source: mark that test `xfail(strict=True, reason=...)` and
explain it in the report.

**Finish:** commit both files on your branch, then write the done file as described in the preamble.
