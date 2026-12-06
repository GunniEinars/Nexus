Delegated mission R7 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates APPR4 §4 and STATUS5 §7, "do not leave the engineering queue empty"): Pi adapter, usage view, hostile-path suite, IDE integration research.

Tracked by goal **G-R7-breadth** (level mission, mandate APPR4). Its criteria are the merges of R7A–R7D. **These task ids were verified unused in this project before the goal was created.**

The rules of mission R4 apply: AGENTS.md, protected files (including `api.py`, `orch.py`, `commands.py`, `store.py`, `contracts.py`, `normalize.py`, `profiles.py`), no dependency changes, D26, never read `state/logs/`, model defaults, untrusted text as text. **No provider is called; nothing is installed.** Tests: `python -m pytest`, plus `npx vitest run` and `npx tsc --noEmit` for desktop work.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R7A** | Pi lightweight harness adapter, without installation (UN harness roadmap; LQC) | new `src/command_center/pi_adapter.py`, new `src/command_center/normalize_pi.py`, new `config/adapters/pi.json`, new `tests/test_pi_adapter.py`, new `tests/test_normalize_pi.py`, new `tests/fixtures/pi/**` | — |
| **R7B** | Usage view from existing data (EP6) | new `apps/desktop/src/usage/**`; `apps/desktop/src/App.tsx` (section registration only) | — |
| **R7C** | Hostile-path test suite (A13) | new `tests/test_hostile_paths.py` only | — |
| **R7D** | IDE integration research (UN5) | new `docs/research/ide-integrations.md` only | — |

## R7A — Pi adapter

Work from `docs/research/lightweight-harnesses.md` and the public Pi documentation or source, at a pinned version
or tag, with the URL recorded in the fixture README.
- `pi_adapter.build_argv(...)`: the headless or JSON mode documented upstream.
- `child_env(base)`: strip every provider-key variable. Pi must use only routes NEXUS authorizes (DeepSeek via the
  existing route, or local models); a missing route is a refusal.
- `detect()`: `pi` on PATH, with its version.
- `normalize_pi.normalize(obj, line_no, ctx)`: maps the documented event stream to contracts kinds, the same way
  `normalize_codex` does. Fixtures are documentation-derived and labelled as such.
- `config/adapters/pi.json`: a draft with `"qualified": false`.
- Do not register the harness in `profiles.py` or `normalize.py`; the principal wires it in.
- Tests for each function, including refusals.

## R7B — usage view (EP6)

- A "Usage" section (OPERATE group) built **only** from data the API already returns. Check the run, event and
  snapshot payloads for token usage (`usage`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cost`) as
  produced by the existing normalizers.
- Show per run, per task and per provider: tokens in and out, and totals for today and for the selected project.
- Show money **only** if a cost field is present. Otherwise show "cost not reported by this provider". Never
  estimate prices.
- If the API returns no usage data at all, stop and hand back with what is missing; do not change the API.
- Tests with fake-bridge fixtures: aggregation, missing-cost wording, empty state.

## R7C — hostile-path suite (A13)

Tests only, against the existing code with `make_env` and stubs, as in `tests/test_security_d72.py`:
- path traversal and odd paths in task ids, write scopes, worktree names, file-API paths, preview names and
  checkpoint locators: `..`, absolute paths, UNC, device names (`CON`, `NUL`), alternate data streams (`file:ads`),
  trailing dots and spaces, very long paths, mixed separators;
- the legitimate path next to each (D26).

If a test exposes a real defect, mark it `xfail(strict=True, reason="<defect>")` and list it in the report. **Do not
change source files.** The principal fixes the defects.

## R7D — IDE integration research (UN5)

- How NEXUS can integrate with VS Code, Visual Studio, JetBrains IDEs and Trae without being tied to any of them:
  - an extension talking to the loopback API through the existing auth;
  - read-only views (tasks, runs, review) versus actions (owner commands);
  - security (token handling, origins, the remote gateway is not used);
  - packaging and licences.
- Each claim needs a source (official docs) with access date.
- End with a recommendation and a minimal first slice, with a list of approvals needed (dependencies,
  marketplaces).

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
