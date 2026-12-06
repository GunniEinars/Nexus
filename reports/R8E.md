# R8E — Connections: per-harness detail for Antigravity and Codex (AUTH8 §3)

## What changed

- **`apps/desktop/src/connections/harnessStatus.ts` (new).** Pure, defensive summariser
  `summarizeHarness(key, entry: unknown) -> HarnessView` for one `profile.tools[<key>]` entry. It reports the name,
  harness id, installed version (selected candidate first, else the first reported version), found/not-found and the
  selected path, auth state and route, billing (`authorized`, `enforced[]`), models (id + label), quota pools (pool,
  limit, remaining %, reset in local time **and** UTC), reasoning profiles, qualification, the fixed security-profile
  line, and owner actions derived only from installation and `status.state`.
  - Missing fields, and fields of the wrong type, become `"not reported"`; nothing is guessed.
  - Empty arrays that were actually reported become `"none reported"` (distinct from absent data).
  - Codex with `quota: null` / `models: null` becomes `"not reported without a session"`.
  - Exported constants `ANTIGRAVITY_SECURITY_PROFILE`, `CODEX_SECURITY_PROFILE`, `HARNESS_SECURITY_PROFILES`, with a
    comment citing `docs/operations/EVIDENCE.md`.
- **`apps/desktop/src/connections/harnessStatus.test.ts` (new).** 20 tests: signed in; not signed in; refused;
  unknown; not found; missing entry; draft vs qualified; Codex null quota/models; non-Codex null quota; wrong-typed
  fields (entry, candidates, status, quota, models, reasoning, billing, qualification); multiple quota pools with
  local + UTC resets; empty vs absent lists; unparseable reset timestamp.
- **`apps/desktop/src/views/ConnectionsView.tsx`.** New `HarnessDetailCard` (after the coding-harness table) with an
  `Antigravity` and a `Codex` block: installation, version, selected path, auth state/route, billing, qualification,
  reasoning profiles, security profile, a quota table (pool/limit/remaining/reset local/reset UTC), a wrapping model
  list, and owner-action text. It also shows the login document path as plain text. It reuses `RediscoverButton`
  and the existing `rediscover` handler; no install or sign-in control exists. `RediscoverButton` gained an optional
  `secondary` style.
- **`apps/desktop/src/views/ConnectionsView.css`.** Token-only styles (`cv-detail-*`, `cv-quota-table`); long model
  ids/labels and billing rules wrap (`flex-wrap`, `overflow-wrap: anywhere`).
- **`apps/desktop/src/views/ConnectionsView.test.tsx`.** Three new tests (fixture render, one `host_discover` per
  double-click from the detail control, missing/hostile fields). Three existing assertions were adjusted because the
  page now has a second `Rediscover` control using the same handler; the This-computer header still has exactly one.

## Decisions made alone (and why)

1. **Accept the entry as `unknown`.** `apps/desktop/src/api/types.ts` is out of scope, so `harnessStatus.ts` does not
   trust any field and narrows each one. A wrong type is "not reported".
2. **Codex-specific no-session wording.** Only `key === "codex"` uses "not reported without a session" for null
   quota/models; other harnesses use "not reported". This follows the assignment's explicit Codex wording.
3. **Harness id fallback.** The `harness` field when present, else the profile tool key. The key is authoritative
   data from the profile, not a guess; `harness` is optional in `HostTool`.
4. **Local reset formatting.** Built from local `Date` getters (`YYYY-MM-DD HH:mm`) and UTC from `getUTC*`; no locale
   or timezone library. The UTC value is exact and asserted; the local value is naturally host-dependent, so the test
   asserts its shape and that it is shown (`<stamp> local`).
5. **Empty vs absent.** A reported `[]` shows "none reported"; a missing/wrong-typed field shows "not reported".
6. **Detail is a separate card after the coding-harness table**, reusing the card header and the existing
   Rediscover handler. Making a second control required updating the page-wide "exactly one Rediscover" assertion;
   the header still has one, and both controls share the `rediscover` callback and its burst guard.
7. **No control for install or sign-in.** Owner actions are plain text; the login document path is `<code>` text, no
   link, no button.
8. **The static coding-harness table was not changed.** `harnessAvailability()` describes adapter selectability
   (shared with Team Builder), not measured host state. See limitations.
9. **`python -m pytest` was not run.** The change is TypeScript/CSS only; the assignment's check list is the desktop
   `tsc` and `vitest` commands. No Python, Tauri or API file changed.

## Commands and results (on the final worktree)

From `apps/desktop`:

1. `node node_modules/typescript/bin/tsc --noEmit -p .` — exit **0** (no output).
2. `node node_modules/vitest/vitest.mjs run src/connections/harnessStatus.test.ts src/views/ConnectionsView.test.tsx`
   — exit **0**; **2** test files passed; **58** tests passed.
3. `node node_modules/vitest/vitest.mjs run` — exit **0**; **68** test files passed; **882** tests passed, **1**
   skipped (883 total), **0** failed.

## Wiring request (outside this task's scope)

`apps/desktop/src/api/types.ts` should declare the fields the API now reports. `HostTool.selected` already exists in
this worktree (line 132); only `status` and `qualified` are missing:

```ts
export interface HostToolStatusQuota {
  pool: string;
  limit: string;
  remaining_pct: number;
  resets_utc: string;
}

export interface HostToolStatus {
  state?: "signed_in" | "not_signed_in" | "refused" | "unknown";
  auth_route?: string;
  quota?: HostToolStatusQuota[] | null;
  models?: { id: string; label: string }[] | null;
  reasoning_profiles?: string[];
  billing?: { authorized?: string | boolean; enforced?: string[] };
  notes?: string;
}

// on HostTool:
status?: HostToolStatus | null;
qualified?: boolean;
```

Once added, `summarizeHarness` can keep its `unknown` signature (no change needed), and the ConnectionsView fixtures
can drop their `as HostTool` assertions.

## Limitations and open questions

- **Source of the data.** This worktree's `src/command_center/host.py` does not yet emit `status` for
  `antigravity`/`codex`; the UI was implemented and verified against the mission fixture only. The principal stated
  the API returns it; integration depends on the runtime branch that adds it.
- **Local time** depends on the host time zone; UTC is asserted exactly, the local stamp only by shape.
- **Malformed quota/model items** are skipped; if every item in a non-empty array is malformed the pool/model list is
  reported as "not reported". This is unit-tested, not view-tested.
- **Security-profile text discrepancy.** The assignment mandates the Antigravity line "Runs at Low integrity under
  restricted-workers (verified 2026-12-06)" and it is implemented verbatim. `docs/operations/EVIDENCE.md`
  (Antigravity `agy` 1.5.25 entry) currently says the binary is "labelled Medium no-write-up" and records only
  `--version`/`--help`; it does not record a restricted-workers run for `agy`. The line should be reconciled in
  EVIDENCE by the principal (the constant cites EVIDENCE as requested).
- **Static table vs detail.** `harnessAvailability()` still reports Antigravity as a fixed "Not installed — owner
  action required" row even when the detail shows it installed and signed in. That table drives role-harness
  selectability (and Team Builder), so changing it needs an owner decision; the detail card is the measured view.
- **Reset granularity** is minutes (matching the existing Usage view), not seconds.
