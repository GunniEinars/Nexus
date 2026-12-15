# DC1 — weekday/date checker

## Files
- `src/command_center/date_check.py` — new, standard library only.
- `tests/test_date_check.py` — new tests.
- `reports/dc1.md` — this report.

## What changed and why
Added `find_mismatches(text, year_hint=None)` which scans English text for weekday + date pairs in the
recognised formats (case-insensitive full or 3-letter weekday, optional comma after the weekday, day, full or
3-letter month, optional 4-digit year, optional `HH:MM` time) and returns every pair whose weekday disagrees
with the calendar. `check_files(paths, year_hint=None)` reads the given files and adds `"file": str(path)` to
each result. A nonexistent date (e.g. 31 Feb) is reported with `reason: "no such date"`. Bare weekday names
without an adjacent date are ignored.

## Decisions made alone
- Weekday names in `claimed`/`actual` are normalised to their canonical 3-letter title-case form (`Mon`,
  `Tue`, ...), matching the example in the specification.
- For a nonexistent date, `actual` is `None` (there is no calendar weekday to report) and `reason` is
  `"no such date"`; `claimed` is still the canonical claimed weekday.
- `check_files` defaults `year_hint` to `None` so it can be called with either one or two arguments.
- Files are decoded as UTF-8 with `errors="replace"` so unrelated undecodable bytes cannot abort a scan.

## Commands and tests run
- `python -m pytest -q tests/test_date_check.py` -> 8 passed, exit code 0.

## Limitations
- Only the specified weekday + day + month (+ optional year/time) ordering is recognised; other orderings
  (e.g. "14 December 2026, Monday") and non-English month/weekday names are not matched.
- The checker was not run over repository docs (as instructed) and no docs were edited.
