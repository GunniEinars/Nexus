# AH1 — Alert severity, project scope and expiry (plan item 5, alert hygiene)

## Changed files
- `src/command_center/alerts.py`
  - `raise_alert(root, alert_id, message, severity="action", project=None, expires_s=None)`: validates `severity` against `info`, `warning`, `action`, `stopped` (`ValueError` otherwise); stores `severity`, `project` and `expires_at` (epoch seconds, or `null`) in the alert file. Re-raising keeps `since`, increments `count` and updates message, last, severity, project and expiry.
  - `active(root, project=None, now=None)`: returns the existing fields plus `severity`, `project` and `expires_at`. With `project` given, returns global alerts (`project` null) plus that project's alerts. Excludes expired `info`/`warning` alerts (`expires_at < now`) without deleting any file; `action`/`stopped` alerts never expire.
  - `dismiss(root, alert_id)`: returns `False` for a missing/unreadable alert or any severity other than `info`, changing nothing; for an `info` alert moves `<root>/alerts/<id>.json` to `<root>/alerts/dismissed/<id>.json` (never deletes) and returns `True`.
  - Old alert files without the new fields read as `severity="action"`, `project=None`, `expires_at=None`. Existing `clear`, `_id` validation and `root is None` behaviour are preserved.
- `tests/test_alerts_hygiene.py`: 14 tests covering each severity, invalid severity refusal, re-raise merge, project filter, expiry of info/warning only (with no deletion), legacy files, info dismissal move, refusal to dismiss warning/action/stopped, and safe None-root/unknown-id paths.
- `tests/mutations.json`: added `alert-dismiss-any-severity`, which removes the `_severity(alert) != "info"` guard in `dismiss`, killed by `tests/test_alerts_hygiene.py::test_dismiss_action_is_refused_and_changes_nothing`.
- `reports/AH1.md`: this report.

## Decisions made alone
- **`expires_s` on action/stopped:** `expires_at` is stored as `null` for `action`/`stopped` even when `expires_s` is supplied, because those severities never expire; info/warning get `time.time() + expires_s`. `active` additionally refuses to hide action/stopped regardless of a stored `expires_at`.
- **Severity validation before the `root is None` early return:** an invalid severity always raises `ValueError`; a valid call with `root=None` still returns `None` as before.
- **Unrecognised stored severity:** an alert file with a missing or unknown severity is read as `action` (matches the A2 banner's defensive fallback and keeps old files action-level).
- **Project stored as given:** `project=None` (or any falsy value in an old/malformed file) is treated as global; no extra project-id syntax validation was added because the specification only distinguishes a project id from `None`.
- **Dismiss of a missing alert file or invalid id:** missing/unreadable returns `False`; an invalid id raises `ValueError` through the existing `_id` validator, consistent with `clear`.

## Commands and results (final head)
- `python -m pytest -q tests/test_alerts_hygiene.py` -> **14 passed**, exit code 0.
- `python -m pytest -q tests/test_mutation_catalogue.py -k "catalogued"` -> **1 passed, 3 deselected**, exit code 0 (new mutation applies exactly once and names an existing test).
- `python -m pytest -q tests/test_ready_scenarios.py -k "r12"` -> **1 passed, 14 deselected**, exit code 0.
- `python -m pytest -q tests/test_hostlabels.py tests/test_principal_resume.py` -> **5 passed, 3 skipped**, exit code 0.

## Limitations / not verified
- `tests/test_mutation_catalogue.py`'s two subprocess-based tests (`test_a_check_that_notices_the_breakage_is_killed`, `test_a_vacuous_check_survives_and_fails_the_run`) fail in this restricted run environment because `sys.executable` resolves to the per-run Windows Store alias under the redirected home, which does not exist as a file for `CreateProcess`; this is unrelated to AH1. The catalogue-applicability test passed, and `alert-dismiss-any-severity` is expected to be killed by the named refusal test (the mutated `dismiss` returns True and moves the action alert, violating the assertions).
- `dismiss` was not wired to an API/owner route (out of scope per assignment: the principal wires the module). The full `python -m pytest` suite was not run; only the alert tests and directly related existing alert tests listed above were run.
- No `docs/DECISIONS.md` entry was added because the assignment limits commits to the four listed files; the principal should record AH1's rule there if required.
