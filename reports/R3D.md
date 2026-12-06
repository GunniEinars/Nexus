# R3D — Harness availability in Connections and Team Builder

Mission R3, task D. Desktop only: no Python, API, command-kind, dependency or `package.json` change.

## What changed

- `apps/desktop/src/views/ConnectionsView.tsx`
  - Added a fixed, documented `KNOWN_HARNESSES` table: Kilo, Claude Code, Codex, Antigravity, Pi, Gemini, OpenCode.
    It is intentionally static because `config/discovery.json` has no `antigravity` or `pi` entries.
  - Added the exported pure function `harnessAvailability(host: HostInfo | null): HarnessAvailabilityRow[]` (the one
    shared status implementation) and the exported row type.
  - Added the **Coding harnesses** card. It lists every static row, shows versions from the selected/found candidate,
    the Kilo ACP line (`ACP: client implemented (R1D), integration pending` + `kilo acp` as monospace text), Codex /
    Antigravity / Pi research-note paths as monospace text (never links), "Not installed — owner action required",
    "Found, no adapter yet", "Found — no adapter", "Not found — no adapter", "Research only (D71)", "Integrated",
    "Not found on this computer", and `unknown` for a missing/null profile.
  - The card is rendered both in the normal view and in the existing "not discovered yet" branch, where it states that
    discovery has not run and shows `dcc host discover` as code.
- `apps/desktop/src/views/ConnectionsView.css` — token-only styles for the new card.
- `apps/desktop/src/views/TeamBuilder.tsx`
  - Reuses the existing `bridge.host()` read (previously used only for local-model suggestions) and stores the
    `HostInfo`.
  - Imports `harnessAvailability` from `ConnectionsView` and renders one shared **Harness availability** section with
    a read-only radio group per role. Kilo and Claude Code are enabled choices; Codex, Antigravity, Pi, Gemini and
    OpenCode are disabled with the same status phrase Connections shows. The role's current harness is checked and
    marked "current". The section says switching is not yet supported and never calls `submit`.
- `apps/desktop/src/views/TeamBuilder.css` — token-only styles for the section.
- Tests: `ConnectionsView.test.tsx` and `TeamBuilder.test.tsx` gained coverage for every required state.

## Decisions made alone and why

1. **Function name.** The task suggested `harnessRows(host)`, but `connections/model.ts` already exports
   `harnessRows(profile)` with a different contract (it returns no rows for a null profile). I used the distinct name
   `harnessAvailability` so the two functions cannot be confused; it lives in `ConnectionsView.tsx` as required and
   `TeamBuilder` imports it.
2. **What "found" means.** A harness is `found` when discovery reported at least one candidate (`found[]` non-empty,
   including a script shim), matching the task's wording "discovery reports Codex found" and "Other discovered
   harnesses". The version comes from the selected candidate, else the first found candidate with a version. Whether
   NEXUS can auto-launch the selected executable remains the existing raw **Harnesses** table's job (the shim path is
   still listed there), so an integrated harness with a shim-only discovery shows `Integrated` here and a shim/not
   found in the raw table. This is documented in the function comment.
3. **Antigravity and Pi.** Discovery does not look for them. With a profile they never claim "found": Antigravity is
   always "Not installed — owner action required" and Pi is always "Research only (D71)" (D71). Without a profile both
   are `unknown`. No discovery/config entry was added.
4. **Team Builder controls.** The radio groups are the "read-only" option the task allows: Kilo/Claude inputs are
   enabled but have a no-op `onChange` and `readOnly`; the other rows are `disabled`. Every row displays its status as
   the reason. Two explicit notes say switching a role's harness is not yet supported. No new command is submitted and
   the existing model/effort/capacity controls are untouched.
5. **Card placement.** The new Connections card sits beside the existing raw **Harnesses** table; the raw table and its
   tests were kept rather than removed, because it retains launchability/shim information the new picture does not
   replace.
6. **Missing-profile branch only.** The card is added to the `profile === null` branch and the normal view. It is not
   added to the `host()` failure branch, which is "host information unavailable", not "discovery has not run".
7. **No links.** Research paths are fixed repo-relative strings rendered inside `<code>`; the card creates no anchors
   and never opens a path. Provider/owner versions remain React text.

## Commands and results

Run in `apps/desktop`:

- `npx tsc --noEmit` — exit code 0.
- `npx vitest run src/views/ConnectionsView.test.tsx src/views/TeamBuilder.test.tsx` — 2 files passed, 45 tests passed.
- `npx vitest run` — 56 files passed, 684 tests passed, 1 skipped (685 total), exit code 0.

No Python file changed, so `pytest` is not required and was not run. `package.json` and lock files are untouched.

## Limitations and open questions

- No native/desktop screenshot review was performed; verification is jsdom behaviour tests plus token-only CSS.
- `found` treats a shim-only discovery as found for the integration picture (decision 2). If the owner prefers
  "Integrated" to require a selected executable, only the `found` expression in `harnessAvailability` needs to change.
- Harness switching remains impossible by design; the controls are informational until a command exists.
- The research-note paths are relative to this repository and are display text only; nothing resolves or opens them.
