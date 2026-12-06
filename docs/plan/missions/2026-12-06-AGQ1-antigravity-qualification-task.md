## Package AGQ1 — bounded Antigravity qualification task (owner mandate AUTH8 §1; D92)

This is a deliberately small, real engineering task. It qualifies NEXUS's Antigravity dispatch end to end on the
owner's included Starter Quota.

**Goal:** add edge-case tests for the agy usage parser.

**Write scope:** create exactly one new file, `tests/test_agy_usage_edges.py`. Do not modify any other file.

**What to test:** `agy_adapter._usage_remaining` and `agy_adapter.entitlement_check` in
`src/command_center/agy_adapter.py`. Import them the way `tests/test_agy_adapter.py` does. Write these tests:
1. Several pools on separate rows: the lowest remaining percentage decides.
2. A decimal percentage (`37.5%`) is parsed.
3. Trailing spaces and blank lines around the rows are tolerated.
4. A row whose percentage column is missing makes the whole output unverified (`entitlement_unverified`).
5. A row with an extra fifth column is unverified.
6. A non-zero exit code whose output mentions "not logged in" yields `not_logged_in`.

Use `entitlement_check(lambda argv: (code, text))` with literal strings; never run the real `agy`.

**Verification:** run `python -m pytest -q tests/test_agy_usage_edges.py` and confirm that every test passes. If a
behaviour differs from the list above, do not change the source: mark that test `xfail(strict=True, reason=...)`
and explain it in your report.

**Finish:** commit the file on your branch with a clear message, then write the done file as described in the
preamble.

Keep the work small. Do not explore unrelated parts of the repository.
