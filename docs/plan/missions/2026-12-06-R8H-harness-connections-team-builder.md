Delegated mission R8H (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate AUTH8 §3 and §5): Antigravity and Codex in Connections and Team Builder.

Tracked by goal **G-R8H-harnesses** (level mission, mandate AUTH8). Its criteria are the merges of R8E and R8F. **These task ids were verified unused in this project before the goal was created.**

**Data source (no new API).** `GET /v1/host` returns the host profile written by `dcc host discover`. Since D92 each
harness entry in `tools` may carry these fields:
- `harness`: `"kilo"`, `"claude-code"`, `"antigravity"`, `"codex"`, …;
- `found`: a list of `{path, version?, auto_select}`;
- `selected`;
- `adapter_manifest`;
- `qualified`: `false` for draft adapters;
- `status`, for `antigravity` and `codex`, **measured at discovery** with read-only commands and no inference.

Real example of `status`, from this host on 2026-12-06:

```json
"status": {"state": "signed_in", "auth_route": "personal_google_oauth",
  "quota": [{"pool": "Gemini Models", "limit": "Weekly Limit Remaining", "remaining_pct": 100.0, "resets_utc": "2026-12-13T18:23:41Z"}],
  "models": [{"id": "gemini-4-hydrogen-high", "label": "Gemini 4 Hydrogen (High)"}, ...],
  "reasoning_profiles": ["high", "low", "medium", "xhigh"],
  "billing": {"authorized": "...", "enforced": ["useG1Credits:false per session", ...]}}
```

For Codex, before login: `{"state": "not_signed_in", "auth_route": "none", "quota": null, "models": null, "notes": "...", "billing": {...}}`.
`state` is one of `signed_in`, `not_signed_in`, `refused` or `unknown`.

The rules of mission R4 apply: AGENTS.md, protected files, no dependency changes, D26, untrusted text as text, Signal 2
tokens, never read `state/logs/`. **No change to Python, Rust or the API.** Tests: `npx vitest run` and
`npx tsc --noEmit`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R8E** | Connections: per-harness detail for Antigravity and Codex, alongside the existing Kilo and Claude Code | `apps/desktop/src/views/ConnectionsView.tsx`, `ConnectionsView.css`, `ConnectionsView.test.tsx`, plus a new `apps/desktop/src/connections/harnessStatus.ts` and its test | — |
| **R8F** | Team Builder: only compatible and authorized harness and model combinations | `apps/desktop/src/views/TeamBuilder.tsx`, `TeamBuilder.css`, `TeamBuilder.test.tsx` | R8E (to reuse `harnessStatus.ts`) |

## R8E

Per harness, show only what the data contains:
- identity (name and harness id) and installed version (from `found[].version`);
- installation status (found or not found, with the selected path);
- authentication status (`status.state`) and authorized billing route (`status.auth_route`, `status.billing`);
- available models and their labels;
- quota pools, with remaining percentage and **reset time in local time and UTC**;
- reasoning profiles;
- adapter qualification (`qualified`: "qualified" or "draft, not yet qualified");
- required owner actions, derived **only** from the state:
  - not found: "install (owner decision)";
  - `not_signed_in`: "sign in: see docs/operations/OWNER_LOGIN_HARNESSES.md";
  - `refused`: "route refused: <auth_route>".

Missing fields show "not reported", never a guess. Codex quota and models are `null`, so the card shows "not
reported without a session".

Security-profile compatibility: show a fixed, documented line. For Antigravity: "Runs at Low integrity under
restricted-workers (verified 2026-12-06)". For Codex: "Not yet qualified". Put these strings in `harnessStatus.ts`
with a comment citing EVIDENCE.

Add a "Rediscover" link to the existing host-discover action. Do not install or sign in from the UI. The entry points
are the documented steps, shown as text with the path to the instructions.

`harnessStatus.ts` holds pure functions (`summarizeHarness(entry) -> view model`) with full tests:
- signed in;
- not signed in;
- refused;
- unknown;
- not found;
- draft;
- null quota;
- multiple pools.

## R8F

Team Builder offers a harness and model combination only when it is all of the following:
1. Kilo with the project's authorized DeepSeek route, or Claude Code (existing, qualified), or Antigravity with
   `status.state == "signed_in"`, `status.auth_route == "personal_google_oauth"` and a model from
   `status.models[].id`.
2. Not Codex until its adapter is qualified. Show it disabled with the reason.
3. Not a model the harness does not list.

Disabled options show their reason. The existing qualified Kilo/DeepSeek and Claude Code defaults stay the default
selection; Antigravity is never pre-selected.

Tests for each rule, including that the defaults are unchanged.

## Stop conditions

- Both merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
