Delegated mission R13 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate CONSOL §6, §20–§21 and §30): transcript discovery for conversation checkpoints, a first slice of the evidence-validity ledger, state-machine invariant tests, and service health in the desktop.

Tracked by goal **G-R13-quality** (level mission, mandate CONSOL). Its criteria are the merges of R13A–R13D. **These task ids were verified unused in this project before the goal was created.**

The rules of mission R4 apply:
- AGENTS.md and the protected files (`orch.py`, `commands.py`, `store.py`, `api.py`, `host.py`, `contracts.py`, `normalize.py`, `lowil.py`, …);
- no dependency changes; Python stdlib only;
- D26 (the legitimate path and every refusal are tested);
- **never read any `state/logs/` folder**;
- no provider is called, nothing is installed, **no credential or transcript content is read**.

The principal engineer wires the new modules into the protected files.

Tests: `python -m pytest`; for desktop work also `npx vitest run` and `npx tsc --noEmit` in `apps/desktop`.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R13A** | Per-harness session and transcript discovery (CONSOL §30) | new `src/command_center/transcripts.py`, new `tests/test_transcripts.py` | — |
| **R13B** | Evidence-validity ledger, slice 1: staleness from source hashes (CONSOL §20) | new `src/command_center/evidence_ledger.py`, new `tests/test_evidence_ledger.py`, new `config/evidence_dependencies.json` | — |
| **R13C** | Task state-machine invariant and model-based tests (CONSOL §21) | new `tests/test_state_invariants.py` | — |
| **R13D** | Service health view in the desktop (CONSOL §6, §33) | new `apps/desktop/src/health/ServiceHealth.tsx` with its test; `apps/desktop/src/views/` registration only where the existing health or settings view mounts panels | — |

## R13A — transcript discovery

Read `src/command_center/checkpoints.py` (the module docstring, `create_anchor` and `_validate_transcript_locator`)
and `docs/research/conversation-checkpoints.md`.

Write `transcripts.locate(harness, session_id, *, cwd=None, home=None) -> dict`. It returns
`{"harness", "session_id", "support": "supported"|"partial"|"unsupported", "locator": <path or None>,
"kind": "jsonl"|"sqlite"|None, "reason"}`.

Cover these harnesses:
- **Claude Code:** `~/.claude/projects/<cwd encoded>/<session_id>.jsonl`. Derive the encoding rule from the research
  note, and the path layout from an existing directory listing if you need one (names only).
- **Kilo:** the SQLite database under `~/.local/share/kilo/`, as `kind: "sqlite"`, `support: "partial"`. The
  session id is a row; never open the database.
- **Antigravity (agy)** and **Codex:** report `unsupported` or `partial` with the reason (Codex keeps rollouts under
  `~/.codex/sessions/`, so give the date-based layout when it can be derived without reading content). Pi and ACP are
  `unsupported` for now.

Rules:
- **Never** open, read or hash transcript content. Only path construction and `os.stat`/`os.path.exists` are
  allowed.
- Reject session ids that are not plain tokens; reuse the `checkpoints` validators.
- Tests use a fake home in `tmp_path`.

## R13B — evidence ledger, slice 1

Read `docs/research/100x/VERIFICATION.md` §6. Build its first slice only.
- `config/evidence_dependencies.json` maps requirement ids to repository globs. Start with these entries:
  - `SD35` → `src/command_center/keeper.py`, `src/command_center/dcc.py`;
  - `SD31` → `src/command_center/credlabels.py`, `src/command_center/host.py`;
  - `A08` → `src/command_center/orch.py`;
  - `G21` → `src/command_center/credlabels.py`.
- `evidence_ledger.fingerprint(repo, req) -> {"files": {path: sha256}, "digest": ...}` hashes repository files
  only.
- `evidence_ledger.status(repo, req, recorded_digest) -> "qualified"|"evidence_stale"|"unknown_requirement"`.
- `evidence_ledger.impacted(repo, changed_paths) -> sorted requirement ids`, for dependency-aware impact.
- Tests use a temporary git-free folder: a change to a mapped file makes that requirement stale, and an unrelated
  change does not.
- Report what slice 2 would need: config hashes, runtime versions, security profile, and storage in the store.

## R13C — state-machine invariants

Add tests only; production code is not changed. Use the orch state constants (`orch.DISPATCHABLE`,
`orch.TASK_SETTABLE`, `orch.PRINCIPAL_SETTABLE` and the transition helpers you find) and the existing test fixtures
in `tests/conftest.py`.
- Write a stdlib **model-based** test: random but seeded sequences of owner commands (`set_task_state`,
  `cancel_task`, `pause`, `resume`, `emergency_stop`) against a stub-worker supervisor, bounded to about 60 s in
  total.
- Assert these invariants after every step:
  - no task is RUNNING twice (one runner per task);
  - MERGED is never left except by an owner set;
  - after an emergency stop, nothing dispatches until resume;
  - every state is in the known set.
- Write a separate exhaustive check of `orch.set_task_state` validation over all states, legal and illegal.

If you find a real defect, do not fix production code: write a test marked `xfail(strict=True)` with the reason, and
describe the defect in your report.

## R13D — service health view

The API will expose `GET /api/v1/services` (the principal engineer adds the route). Its shape:

`{"keeper": {"enabled": bool, "running": bool, "utc": str|null, "services": {"supervisor:<id>": "ok"|"wait"|"restart"|"blocked", "api": ...}}, "python": {"path": str, "selected": "dedicated"|"current"}}`

Build a `ServiceHealth` panel that shows:
- the keeper's state;
- each service with a status badge using Signal 2 tokens: ok in emerald, wait or restart in amber, blocked in
  rose/violet;
- the service interpreter, and whether it is the dedicated one.

A `blocked` service shows "Restart budget spent: start it manually after fixing the cause" as text. The panel is
read-only and never starts, stops or restarts anything.

Add it to the existing Bridge or fake bridge in the same way other read-only views fetch data. Tests:
- a FakeBridge response with every state;
- a missing route (old API): the panel shows "service health not available", with no crash.

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.
