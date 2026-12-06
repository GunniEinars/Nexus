# R7B — Usage view from existing data (EP6)

## Outcome

Added a **Usage** section in the OPERATE nav group. It is built only from the events the desktop already
receives: no API, Python, Rust or type change. The view reads `usage.observed` events, which the existing
normalizers already emit, and reports token totals and only the cost the provider reported.

Files changed (all in `apps/desktop/src/`):

- `usage/model.ts` — new pure parsing/aggregation model.
- `usage/model.test.ts` — new model tests.
- `usage/UsageView.tsx` — new view.
- `usage/UsageView.css` — new styles (tokens only; no colour literals).
- `usage/UsageView.test.tsx` — new render tests, plus nav-registration/App-render test.
- `App.tsx` — **registration only**: one icon import, one `UsageView` import, one `SECTIONS` entry
  (`group: "Operate"`), one render line. The diff contains nothing else.

`reports/R7B.md` — this report.

## Event fields used (verified against the normalizers and `api/types.ts`)

Per `DccEvent`:

- `kind` (only `usage.observed` is used), `seq`
- `observed_at_utc` — evidence window and the **local** calendar day for "today"
- `run_id`, `task_id` — per-run and per-task grouping
- `provider` (falling back to `source`) — per provider/harness grouping
- `model` — secondary row detail
- `payload.input_tokens`, `payload.output_tokens`, `payload.reasoning_tokens`,
  `payload.cache_read_tokens`, `payload.cache_write_tokens`
- `payload.cost`, `payload.cost_basis` (contract set `provider_reported` | `estimated_subscription` |
  `unknown`), `payload.currency` (present for Claude; Kilo emits none)

`RunView` carries no usage, so no snapshot field is used. The view takes the same retained event buffer
(`project.events`, up to 10 000) that Quality receives.

## Decisions made alone, and why

1. **Strict "unknown", never a partial sum.** A token total is shown only when every contributing
   `usage.observed` event carries a finite, non-negative value for that field; if any observation lacks it,
   the group total is `unknown`. Summing the present values and calling it a total would silently treat the
   missing ones as 0, which requirement 4 forbids. A reported `0` is a real value and is shown as 0.
2. **Invalid numbers are absent.** Only `typeof === "number"`, finite and `>= 0` is usable for tokens and cost.
   Numeric strings (not coerced), booleans, `NaN`, `Infinity` and negatives are ignored. An invalid
   `cost_basis` is treated as `unknown` (its label is "cost basis unknown"), never as a valid provider claim.
3. **Cost is never mixed across bases or currencies.** The visible cost summary sums the bare reported
   numbers per `(cost_basis, currency)`. Claude's `USD` amounts and Kilo's currency-less amounts are therefore
   separate lines; different bases are never added. No token-to-price arithmetic exists anywhere.
4. **Exact wording.** When a group has no reported cost it shows exactly
   `cost not reported by this provider`. Labels: `provider reported`,
   `provider estimate (subscription, not billed)`, and `cost basis unknown` for the contract's third basis.
5. **Nav placement preserves existing shortcuts.** The entry is appended to `SECTIONS` with
   `group: "Operate"`, the same approach the existing Terminal entry documents. The sidebar renders it last
   in the Operate group, and Alt+1…9 keep pointing at the same sections.
6. **Deterministic "today".** `usageReport(events, now?)` and `UsageView` accept an optional `now` (default
   `Date.now()`), so tests can pin the local day without a wall-clock race. The App passes no `now`.

## Tests and commands actually run (on the final tree)

All commands from `apps/desktop`:

1. `node node_modules/typescript/bin/tsc --noEmit -p .`
   - exit code **0**, no output.
2. `node node_modules/vitest/vitest.mjs run src/usage`
   - printed `Test Files 2 passed (2)` and `Tests 12 passed (12)`; exit code **0**.
3. `node node_modules/vitest/vitest.mjs run` (whole desktop suite)
   - printed `Test Files 67 passed (67)` and `Tests 856 passed | 1 skipped (857)`; exit code **0**;
     duration 48.70 s.

Coverage added:

- Model: per-run, per-task, per-provider aggregation; today vs project totals across two local days; cost per
  basis/currency with each label; cost absent; missing token fields → unknown (not 0); garbage numbers ignored
  (string, negative, `NaN`, `Infinity`); invalid basis → unknown; unknown run/task/provider labels; empty
  report; non-usage events ignored.
- View: evidence window; today vs project totals; per-group tables; cost labels and exact
  `cost not reported by this provider` wording; missing tokens rendered `unknown`; empty state.
- Registration: `SECTIONS` contains `{id: "usage", label: "Usage", group: "Operate"}`, and rendering `App`
  with a fake bridge and clicking the nav entry shows the Usage view.

## Heavy lane note (honesty)

I attempted the prescribed heavy-lane acquire before the full suite. The privacy guard (CONTENT-FREE GUARD,
WORKFLOW 4.2) refused the call as touching the user profile root. Per the rules I did not retry or work
around it. The full suite then completed in **48.70 s**, under the 5-minute heavy-lane threshold, so the lane
was not required.

## Limitations / open items

- Token totals are deliberately all-or-nothing per field (decision 1); with mixed-provider groups a field one
  provider does not report makes that group's total unknown. This is the conservative reading of requirement 4.
- Cost rows are only as good as the provider payload: Kilo states no currency, so its numbers are shown without
  one and are kept apart from any USD totals.
- No hourly timeline or per-model split was requested; the model keeps grouping keys localized (`run_id`,
  `task_id`, provider) so a future split would be additive.
- No wiring request: no protected file needed a change.
