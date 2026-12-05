# T7C — Desktop warning for a stale local API

Scope: `apps/desktop/src/components/HealthBar.tsx`, `apps/desktop/src/components/HealthBar.test.tsx`,
`apps/desktop/src/api/types.ts` (one optional `Snapshot` field) and this report.

## What changed and why

### 1. `Snapshot.api_runtime` (types only)

`apps/desktop/src/api/types.ts` gains exactly the T7B contract, optional and nullable so an older API still type-checks:

```ts
api_runtime?: { serving: string | null; promoted: string | null; stale: boolean } | null;
```

No other type changed.

### 2. HealthBar warning

When `snapshot?.api_runtime?.stale === true`, `HealthBar` renders:

- the exact text **"Local API serves an older runtime — restart the API"**;
- a `role="status"` live region (not `alert`);
- the ids as secondary text when known: **"serving `<serving>` · promoted `<promoted>`"**, inside
  `<span className="muted mono">` (mono font, muted colour);
- the warning item itself carries `warn`, the existing Signal 2 utility class that colours with `var(--amber)`.

The warning is a **sibling** of the existing `role="status" aria-label="Health"` section, inside the same
`.health-bar` container, and uses the existing `.health` / `.health-item` layout classes. This keeps the component's
existing rule that live regions are not nested (the same reason the auth-hold alert is a sibling), while still using
`role="status"` as the task requires. No CSS file was changed (not in scope); only existing token-based classes are
used, so there are no colour literals.

Nothing is rendered when `api_runtime` is absent, null, or `stale` is false. `serving`/`promoted` are untrusted
strings and are rendered as React text only. The ids line is omitted unless both are non-null, non-empty strings
(T7B only sets `stale: true` for two known, differing ids); the warning itself still renders if a malformed producer
sent `stale: true` without ids.

Decision made alone: the assignment allows a possible restart link only if such a control existed inside `HealthBar`;
it does not, "Start local API" lives in out-of-scope `App.tsx`, so the warning is text only as the brief says.

Decision made alone: the id line is shown only when both ids are known. The brief says "when known" and the T7B
contract guarantees both are present for `stale: true`; partial/malformed data degrades to the text-only warning
rather than printing a misleading blank or "unknown".

## Tests added (`HealthBar.test.tsx`)

Five tests, all using the existing `snapshot()` helper:

1. `stale: true` with ids: exact warning text, exact "serving … · promoted …" text, two `status` roles (Health +
   warning), no `alert`.
2. `stale: false`: no warning text, no ids text, only the Health `status` region. This is the D26 legitimate path.
3. `api_runtime` absent (older API): no warning.
4. `api_runtime: null`: no warning.
5. untrusted ids (`"<b>serving</b>"`, `"<script>alert(1)</script>"`): the ids text is literal text and creates no
   `b`/`script` elements.

The pre-existing HealthBar tests (including the `dangerouslySetInnerHTML`/`innerHTML` source check) are unchanged.

## Commands and results

Run on the final tree (the only commit after these test runs adds this report; no source changed).

From `apps/desktop`:

- `node node_modules/typescript/bin/tsc --noEmit -p .` — exit 0, no output.
- `node node_modules/vitest/vitest.mjs run` — exit 0; **53 test files passed**, **598 tests passed, 1 skipped,
  0 failed, 0 errors** (599 total); duration 25.80 s. The known `ActivityView` 10000-event timeout did not occur, so
  no isolated re-run was needed.

From the repository root:

- `unset DCC_DATA_ROOT DCC_PROJECT_ID DCC_RUNTIME ADCC_TASK_ID ADCC_ROLE ADCC_ATTEMPT ADCC_SLOT ADCC_STATE_DIR
  ADCC_DONE_FILE ADCC_CONFIG; python -m pytest` — exit 0; **491 passed, 0 failed, 0 skipped, 0 errors**,
  1 warning (an existing `SyntaxWarning` in `tests/test_profiles.py`); duration 355.06 s.

Environment note (honesty): the first pytest run, with only `DCC_DATA_ROOT` unset, produced **483 passed,
8 failed**. All eight failures were the D72 owner-decision guard refusing owner commands because this worker's shell
exports `ADCC_TASK_ID` (the tests' owner CLI subprocesses inherit it); the same tests pass once the orchestrator's
worker-identity variables are cleared, which is how the suite is meant to run (as the principal/owner). This is the
same class of environment leak as the documented `DCC_DATA_ROOT` one, not a code failure: no test was edited or
skipped.

Heavy-lane note: the Python suite takes over 5 minutes. I attempted the documented
`orch.py heavy acquire --package T7C ...` call; the privacy guard refused the command
(`CONTENT-FREE GUARD (WORKFLOW 4.2): this call touches a protected location ...`), and I did not work around the
guard. The suite therefore ran on the ordinary lane (355 s after environment normalization; the first, failing run
took 522 s). No heavy lease was acquired, so none needed releasing.

## Limitations / open questions

- The warning is text only; there is no restart control in `HealthBar`, and `App.tsx` was out of scope.
- Visual appearance of the second `.health` row (amber text, muted mono ids) is asserted structurally through class
  names; it was not inspected in a browser in this run.
- The desktop only shows the warning once T7B's `api_runtime` appears in snapshots; this task codes against the
  documented contract with fixtures, as instructed.
