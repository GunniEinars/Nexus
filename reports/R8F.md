# R8F — Team Builder: only compatible and authorized harness/model combinations (AUTH8 §5)

## What changed

- `apps/desktop/src/views/TeamBuilder.tsx`
  - Team Builder now builds its own harness picture from `harnessAvailability(host)` plus `summarizeHarness()`
    (`connections/harnessStatus.ts`, reused from R8E) instead of treating every integrated adapter as always
    offered.
  - Kilo is offered only when the project's worker route is a DeepSeek route. Claude Code stays offered as the
    existing qualified integration. Antigravity is offered only when `harnessStatus.ts` reports an installed
    harness, `status.state === "signed_in"`, `status.auth_route === "personal_google_oauth"`, and at least one
    valid `status.models[].id`. Codex stays disabled with the exact reason `adapter not yet qualified` until the
    profile entry reports `qualified === true`.
  - Every disabled option shows its reason as text (`not signed in`, `route refused`, `not found`,
    `model not listed`, `adapter not yet qualified`, or the existing discovery phrase for Pi/Gemini/OpenCode).
  - Offered harnesses show the model ids they may be used with. For an Antigravity role, the free-text model input
    is validated against `status.models[].id`; an unlisted id is refused with
    `model not listed for Antigravity on this computer`.
  - The harness radios remain read-only and still submit nothing: no harness-change command exists, so switching a
    role's harness stays informational. `set_model`, `set_execution` and `set_capacity` flows are untouched and no
    submit carries a `harness` field.
- `apps/desktop/src/views/TeamBuilder.css`
  - Added token-only styles for the disabled reason line and the offered model ids.
- `apps/desktop/src/views/TeamBuilder.test.tsx`
  - Added the R8F suite: Antigravity offered on the full legitimate path; each failing Antigravity condition
    (not signed in, route refused, no listed model, not installed) disabled with its reason; Codex disabled with
    the exact reason and enabled once `qualified` is true; Kilo disabled without a DeepSeek route; an unlisted
    Antigravity model refused while a listed one is submitted; defaults unchanged and Antigravity never
    pre-selected; no submit carries a `harness` field.

## Decisions made alone (and why)

1. **Kilo route source.** The existing API responses have no separate "authorized route" field. I treat the
   project's configured worker model (`snapshot.configured.worker_model`, falling back to the worker role's
   configured model) with a `deepseek/` prefix as the authorized DeepSeek route. This is the same set the client
   already enforces in `connections/model.ts` (allowed providers `deepseek, ollama, lmstudio, llamacpp`) and the
   qualified default in this project is `deepseek/deepseek-flash`. If the project has no DeepSeek route, Kilo is
   disabled with `route refused` rather than offered with an unknown model.
2. **Codex after qualification.** The requirement names `qualified === true` as the only transition, so Codex is
   offered when the profile entry reports `qualified: true` (and its listed models are shown when present).
3. **Antigravity does not additionally require `qualified`.** The condition list in the requirement (state, route,
   listed model) is implemented exactly; installation is also required because "not found" is a required reason.
   Since harness switching is not supported, this remains an informational availability picture.
4. **Existing discovery phrases preserved.** When the host profile has no measured Antigravity entry, its existing
   discovery status is kept and `not found` is shown as the reason. This keeps the R3D contract (and its tests)
   intact while R8F adds the measured gating on top.
5. **Antigravity model validation replaces the generic role validation** only when the role's current harness is
   Antigravity (`antigravity` / reported harness id); all other roles keep `validateModelId` unchanged.

## Commands and results

From `apps/desktop`:

| Command | Result |
| --- | --- |
| `node node_modules/typescript/bin/tsc --noEmit -p .` | exit 0 |
| `node node_modules/vitest/vitest.mjs run src/views/TeamBuilder.test.tsx` | exit 0 — 1 file passed, 25 tests passed |
| `node node_modules/vitest/vitest.mjs run` | exit 0 — 68 files passed, 891 passed, 1 skipped (892 total) |

## Wiring request (handed back)

- A harness switching control still needs an owner-only command (for example `set_harness { role, harness, model }`,
  validating the harness against `config/adapters/` and the model against that harness's reported list) in the
  protected `commands.py`/`orch.py`. Only then can the Team Builder radios become an actual switch. R8F does not
  invent the command and does not submit an unknown command kind.

## Limitations / open questions

- `HostTool` in `api/types.ts` still does not declare `status`/`qualified`; R8F consumes them through
  `summarizeHarness()`, which narrows `unknown` (same as R8E). A later API-type change would make this explicit.
- The Antigravity/Antigravity-role model path is exercised with fixtures only; no harness was launched (per the
  rules, no provider or agent CLI runs).
- Behaviour changes should be recorded in `docs/DECISIONS.md` by the principal; that file is outside this task's
  write scope.
