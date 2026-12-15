# PP1 — DeepSeek off-peak pricing in cost estimates

## What changed and why

- `src/command_center/usage_report.py`
  - Added pure helper `deepseek_offpeak(observed_utc: str, holidays: frozenset[str] = frozenset()) -> bool`.
    Peak is 01:00–04:00 and 06:00–10:00 UTC, Monday–Friday, excluding listed holidays; every other time is
    off-peak. Listed `"YYYY-MM-DD"` UTC dates are off-peak all day. Malformed, naive (no timezone) or non-string
    input returns `False` (full price charged, never under-report).
  - Added `COST_LABEL_KILO_OFFPEAK = "estimated (Kilo price table, DeepSeek off-peak half price applied)"` and
    `DEEPSEEK_PRICING_NOTE` (one line: windows come from DeepSeek's published pricing page; Chinese public
    holidays are not known to NEXUS unless listed).
  - `summarize` now selects `observed_at_utc` (appended as the last column so existing row indices used by
    `_claude_cost_deltas` are unchanged) and passes it to `_Accumulator.add`.
  - A costed row is halved when it is not Claude, has `cost_basis == "provider_reported"` (the Kilo price-table
    basis), is DeepSeek (`model` starts with `deepseek/` or `provider == "deepseek"`, case-insensitive) and
    `deepseek_offpeak(observed_at_utc)` is true. Such rows are labelled with `COST_LABEL_KILO_OFFPEAK`; other
    provider-reported rows (other providers, Claude, other bases) are unchanged. Mixed groups still get
    `"estimated (mixed sources)"`.
  - Every group (totals, `by_role`, `by_model`, `by_task`) keeps all existing keys and adds `offpeak_steps`
    (number of DeepSeek Kilo-price-table costed rows that received the half price).
  - Updated the module docstring to describe the off-peak label and `offpeak_steps`.
- `tests/test_usage_offpeak.py` — new tests for window edges (00:59/01:00/03:59/04:00/05:59/06:00/09:59/10:00),
  weekend, listed holiday, malformed timestamp → full price, pricing note, `summarize` halving only off-peak
  DeepSeek Kilo-table rows, peak rows unchanged, other providers/Claude/unknown basis unchanged (D26 positive
  path), off-peak-only group label, and every group carrying `offpeak_steps`.

## Decisions made alone

- **What "cost came from the Kilo price table" means:** `cost_basis == "provider_reported"` on a non-Claude row,
  matching the existing `COST_LABEL_KILO` rule in `_cost_label` (DCC-01 documents Kilo per-step cost with
  `cost_basis: provider_reported`). DeepSeek rows with another basis are left as "estimated (basis not reported)".
- **Naive timestamps:** treated as malformed (`False` → full price), since the helper contract asks for ISO-8601
  UTC input and an unstated timezone could silently under-report. Timezone-aware offsets are converted to UTC.
- **`offpeak_steps` counting:** incremented only when the half price is actually applied to a numeric cost, so a
  row with no cost is not counted as discounted.
- **`summarize` holidays:** the assignment adds the `holidays` parameter only to `deepseek_offpeak`, not to
  `summarize`, so `summarize` calls the helper with the default empty set (no holiday list configured). The
  `DEEPSEEK_PRICING_NOTE` states holidays are unknown unless listed.
- **No `docs/DECISIONS.md` entry:** repository rules ask for one for behaviour changes, but this assignment
  explicitly restricts commits to the three listed files; noted here as a follow-up for the principal.

## Commands run and results

- `python -m pytest -q tests/test_usage_offpeak.py` → 20 passed, 0 failed, exit code 0.
- `python -m pytest -q tests/test_usage_report.py tests/test_usage_timeline.py tests/test_agy_usage_edges.py` →
  30 passed, 0 failed, exit code 0.
- `python -m pytest -q tests/test_morning_report.py` → 22 passed, 0 failed, exit code 0.

## Limitations / open questions

- Chinese public holidays are not built in; callers of `deepseek_offpeak` can pass a `holidays` set, and
  `summarize` has no holiday input (no new config was requested).
- Off-peak rows are counted and labelled per step; a group mixing peak and off-peak DeepSeek rows reports
  `"estimated (mixed sources)"` rather than a separate split.
- Full repository test suite was not run (assignment asked for the new and existing usage report tests).
