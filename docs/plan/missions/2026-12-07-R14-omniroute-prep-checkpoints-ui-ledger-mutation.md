Delegated mission R14 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate MORN §14–§20, §22, §24): OmniRoute trial preparation, the checkpoints panel, evidence ledger slice 2, the refreshed gallery driver, and a mutation-testing pilot.

Tracked by goal **G-R14-morning** (level mission, mandate MORN). Its criteria are the merges of R14A–R14F. **These task ids were verified unused in this project before the goal was created.**

The rules of mission R4 apply:
- AGENTS.md and the protected files;
- no dependency changes; Python stdlib only;
- D26 (the legitimate path and every refusal are tested);
- **never read any `state/logs/` folder**;
- no provider is called and nothing is installed;
- no credential or transcript content is read.

Integration goes through `dcc integrate` (D102). Your changes must stay inside your write scope, plus
`reports/<task>.md`.

Tests: `python -m pytest` (the dedicated Python is first on PATH, D104); for desktop work also `npx vitest run` and
`npx tsc --noEmit` in `apps/desktop`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R14A** | OmniRoute controlled-trial preparation (research) | `docs/research/omniroute/TRIAL_PREP.md` | — |
| **R14B** | Checkpoints panel in the desktop | new `apps/desktop/src/checkpoints/*`, `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`, `apps/desktop/src/views/RunsView.tsx` (mount only) | — |
| **R14C** | Evidence ledger, slice 2 | `src/command_center/evidence_ledger.py`, `tests/test_evidence_ledger.py`, `config/evidence_dependencies.json` | — |
| **R14D** | Gallery driver refresh (health panel, recovery states) | `docs/operations/probes/gallery_drive.mjs`, `tests/test_drivers_syntax.py` | — |
| **R14E** | Mutation-testing pilot on isolated copies | new `tools/mutation_pilot.py`, new `tests/test_mutation_pilot.py` | — |
| **R14F** | Principal activity controls (desktop and mobile) and the SETUI settings audit | new `apps/desktop/src/settings/PrincipalActivity.tsx` with its test; `apps/desktop/src/views/SettingsView.tsx` (mount only); `apps/desktop/src/api/bridge.ts`, `apps/desktop/src/api/types.ts`; new `apps/desktop/src/mobile/ActivityScreen.tsx` with its test, `apps/desktop/src/mobile/main.tsx` (registration only); new `docs/product/SETTINGS_AUDIT.md` | R14B (bridge.ts/types.ts) |

## R14A — OmniRoute trial preparation

**Research only.** Never install, clone, `npx`, `npm pack` or `npm install`; never create accounts; never call any
inference API. Allowed sources:
- public web pages;
- GitHub source files read through the web;
- `npm view omniroute --json` (metadata only).

Cite every URL you fetch with its access date, and mark anything you did not fetch as **unverified**. Build on
`docs/research/omniroute/OMNIROUTE.md` and `FREE_PROVIDERS.md`; do not repeat them.

Cover:
1. **Release identity.** The npm `latest` version and its `dist.integrity` (SHA-512) and `dist.tarball`; the GitHub
   release and tag for the same version, with its commit; whether npm provenance or a sigstore attestation exists;
   the exact verification steps the owner can run before installing.
2. **User-local installation without global npm**, in exact commands. For example, a dedicated folder under
   `%USERPROFILE%\.nexus-tools\omniroute\<version>` with `npm install --prefix` and an exact version pin. Cover
   the Node version requirement, native modules (and whether they need build tools), first-run files and their
   locations, how to bind to `127.0.0.1` only, how to disable telemetry, how to stop it, and clean removal.
   Mark every step that the **owner** must perform.
3. **STRICT_ZERO_COST.** Read `docs/routing/STRICT_ZERO_COST.md` at `release/v3.8.55` and the source that
   implements it. Answer, with file and line citations, whether it applies to:
   - automatic routing;
   - explicit provider/model requests;
   - custom combos;
   - fallback paths;
   - retry paths;
   - other endpoints (Anthropic-style, responses, embeddings);
   - multiple connections of one provider;
   - model discovery;
   - management or admin APIs.

   List the gaps where a paid route could still be reached, and the negative controls the trial must run to prove
   each boundary.
4. **OpenRouter and Groq**, from their official pages:
   - the free entitlement and whether it is recurring;
   - account and card requirements;
   - whether usage stops or becomes billable at the limit;
   - Iceland and EEA eligibility;
   - terms on third-party gateways;
   - data and training policies;
   - request, token and context limits;
   - free coding-capable models with tool calling;
   - quota reset.
5. **Security configuration for the trial:**
   - loopback bind;
   - admin password and API-key scope;
   - keeping the management API away from restricted workers (they are Low integrity: what does that block, and
     what does it not?);
   - where credentials are stored and encrypted;
   - request and prompt logging off;
   - telemetry off.
6. **A bounded qualification proposal:**
   - one Kilo custom-provider configuration pointing at the gateway with **one pinned free model**;
   - one synthetic task;
   - the measurements;
   - stop conditions;
   - the negative controls from item 3.

   Mark it **not authorized until the owner completes the accounts**.

## R14B — checkpoints panel

The principal engineer adds these API routes; use them through the Bridge and FakeBridge, as other views do:

- `GET /v1/projects/{id}/checkpoints?task=<tid>` returns
  `{"checkpoints": [{"checkpoint_id", "task_id", "harness", "session_id", "state", "label", "created_utc", "git": {"head", "branch"}, "transcript": {"support", "kind"}}], "support": {"<harness>": "supported"|"partial"|"unsupported"}}`
  or 404 on an old API.
- `POST /v1/projects/{id}/checkpoints` with `{"task": tid, "label": str}` returns `{"checkpoint_id"}` or
  `{"error", "code"}`. The codes are the `checkpoints.py` refusal codes, for example `dirty_worktree` and
  `transcript_unavailable`.

Build a `CheckpointsPanel` for a selected task in the Runs inspector. It shows:
- the list, newest first, with state, label, head and transcript support;
- a "Create checkpoint" button with a label input;
- refusal codes as human text;
- per-harness support, so an unsupported harness shows why the button is disabled.

Restore and fork are **not** offered yet: show "Restore and fork are not available yet". Never render HTML from data.

Tests (vitest, FakeBridge): the list, creation success, each refusal code, an unsupported harness, and the old-API 404
("checkpoints not available").

## R14C — evidence ledger slice 2

Read `docs/research/100x/VERIFICATION.md` §6 and your R13B code.
- Add config and environment identity to the fingerprint: optional `config` globs per requirement, the Python
  runtime version, and the promoted runtime id when known (an argument, never read from live state).
- Add `historical` versus `current`: `record(repo, req, evidence_ref) -> entry` and
  `status(...) -> "current"|"stale"|"never_qualified"`. A stale entry keeps its historical record and is never
  deleted.
- Extend `config/evidence_dependencies.json` with:
  - `SD37` and `SD39` → `src/command_center/orch.py` and `src/command_center/adcc_settings.py`;
  - `SD38` → `src/command_center/integrate.py`;
  - `SD36` → `src/command_center/checkpoints.py` and `src/command_center/transcripts.py`;
  - `SD33` → `src/command_center/dcc.py` and `src/command_center/agentpython.py`.
- Tests:
  - a change to a mapped config file makes the requirement stale;
  - an unrelated change does not;
  - historical entries survive staleness.
- In the report, propose how `dcc evidence status` would present current versus historical evidence.

## R14D — gallery driver refresh

Extend `gallery_drive.mjs` (keep the existing screens and names) with:
- **Settings → Runtime & resources:** the service health panel (`ServiceHealth`), waiting for its content;
- **the Runs inspector** of the most recent task, with the Files tab and, if present, the Checkpoints panel;
- **Connections:** the Codex card, showing its status levels.

Screens are waited for by content, never by a fixed sleep. The driver never starts or stops services, previews or
tasks. Add `node --check` coverage in `tests/test_drivers_syntax.py`.

## R14E — mutation-testing pilot

Write `tools/mutation_pilot.py`, stdlib only. It:
1. copies `src/command_center/` and `tests/` into a temporary folder, **never** touching the repository or any
   runtime snapshot;
2. applies one mutation at a time to a named function (operators: flip a comparison, negate a condition, replace a
   boolean return, delete a guard `if ...: raise`);
3. runs a named test file against the copy with the same interpreter;
4. reports killed or survived per mutant as JSON.

Targets for the pilot:
- `integrate.check` with `tests/test_integrate.py`;
- `orch.principal_breaker` with `tests/test_network_resilience.py`.

Bound it to about 40 mutants and 10 minutes. `tests/test_mutation_pilot.py` checks the isolation (the repository
is unchanged after a run, verified with git status), that a known-killed mutant is reported killed, and that the
runner refuses a target path outside the temporary copy. Put the kill rates and surviving mutants in the report;
do not "fix" tests.

## R14F — principal activity controls and the SETUI audit

The routes exist (D106):
- `GET /v1/projects/{id}/activations` returns
  `{allowance: {date, limit, default, temporary, reason}, consumed, remaining, reset, timezone, utc_offset, paused, breaker_open, network_wait, history: [{time, events, reasons}]}`.
- The owner command `set_activation_allowance` takes `{daily?, today?, paused?, reason?}` (1..500), submitted through
  the existing project command path, as other owner commands are.

**Desktop.** Add Settings → **Principal activity** for the selected project:
- the allowance and whether it is temporary for today, consumed and remaining, and the reset time with its
  timezone;
- the breaker and network-wait states, explained in plain words;
- the activation history with its reasons;
- controls for "Allow N more today" (sets `today`), the permanent daily default (`daily`), and "Pause principal" /
  "Resume principal" (`paused`). The controls confirm before submitting and show the command's result.

**Mobile.** Add a read-only **Activity** screen (allowance, consumed, remaining, paused, breaker). Its Pause/Resume
button is enabled only when the remote API reports that the command is allowed. Otherwise it explains that pausing
needs the desktop. The principal engineer adds the gateway tier.

**Audit.** In `docs/product/SETTINGS_AUDIT.md`, take every operational setting named in owner mandate SETUI:
- activation limits;
- worker concurrency;
- model selection;
- reasoning levels;
- provider permissions;
- quota reserves;
- execution profiles;
- retry and recovery policies;
- autonomous engineering permissions.

For each, record:
- where it lives (config key, file, owner-authority or not, per-project or global);
- whether the desktop and the mobile app show it and can change it, and through which command;
- whether a change applies without a restart.

Read `adcc_settings.py`, `orch.OWNER_AUTHORITY_KEYS`, `commands.KINDS`, `SettingsView.tsx`, `ProjectsView.tsx` and
`TeamBuilder.tsx`. Classify each as **available**, **view-only**, **file-only** or **missing**, and propose the
smallest command and UI addition for each gap, without duplicating existing controls. Write no code for the gaps:
the principal engineer adds the commands for protected settings.

Tests (vitest, FakeBridge):
- the panel renders every state;
- each control submits exactly one command with the right arguments after confirmation;
- an old API without the route shows "not available";
- mobile renders read-only, and the button is disabled when it is not allowed.

## Stop conditions

- All merged, so the goal completes.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
- A security boundary would be crossed.
