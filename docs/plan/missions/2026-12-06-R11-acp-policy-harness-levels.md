Delegated mission R11 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates DEC9 §4 and CODEXSEC §3–§4): the ACP worker permission policy and event log lines (D95 §2, §5), and explicit harness status levels (D97).

Tracked by goal **G-R11-acp-levels** (level mission, mandate CODEXSEC). Its criteria are the merges of R11A–R11D. **These task ids were verified unused in this project before the goal was created.**

The rules of mission R4 apply:
- AGENTS.md and the protected files (`orch.py`, `normalize.py`, `host.py`, `contracts.py`, `lowil.py`, … see R4);
- no dependency changes; Python stdlib only;
- D26 (test the legitimate path as well as every refusal);
- **never read any `state/logs/` folder** (raw transcripts);
- no provider is called, nothing is installed, no credential file is read.

The principal engineer wires the new modules into the protected files (`normalize.py` registration, `host.py`, the
ACP dispatch branch in `orch.py`).

Tests: `python -m pytest`, plus `npx vitest run` and `npx tsc --noEmit` in `apps/desktop` for desktop work.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R11A** | ACP worker permission policy (D95 §2) | new `src/command_center/acp_policy.py`, new `tests/test_acp_policy.py` | — |
| **R11B** | ACP run-log lines and `acp` normalizer (D95 §5) | `src/command_center/acp_runner.py`, `tests/test_acp_runner.py`, new `src/command_center/normalize_acp.py`, new `tests/test_normalize_acp.py` | — |
| **R11C** | Harness status levels (D97) | new `src/command_center/harness_levels.py`, new `tests/test_harness_levels.py` | — |
| **R11D** | Connections shows the status levels | `apps/desktop/src/connections/harnessStatus.ts`, `apps/desktop/src/connections/harnessStatus.test.ts`, `apps/desktop/src/views/ConnectionsView.tsx`, `apps/desktop/src/views/ConnectionsView.test.tsx` | — |

## R11A — ACP permission policy

Read `src/command_center/acp.py` (the `deny_all` policy and how a permission request and its options arrive) and
D95 §2 in `docs/DECISIONS.md`.

Write `acp_policy.workspace_policy(workspace: str, audit: Callable[[dict], None]) -> policy`, a policy with the same
call signature as `acp.deny_all`. Rules:
- **Allow** a file read or write only when every path in the request resolves (after `os.path.realpath`, case-folded
  on Windows) inside `workspace`. Relative paths resolve against `workspace`.
- **Deny** paths outside it, including `..` traversal, absolute paths elsewhere, UNC paths (`\\server\share`), device
  paths (`\\.\`, `\\?\` unless they resolve inside), alternate data streams (`file.txt:stream`), reserved device
  names (`CON`, `NUL`, `COM1`, …) and symlinks or junctions whose target leaves the workspace.
- **Allow** a command only when its working directory resolves inside `workspace`. Deny commands whose working
  directory is missing or outside it.
- **Deny** everything else, including fetch/web/network tool kinds and unknown kinds.
- Selecting an option: choose the agent's own allow-once option for an allow, and its reject option for a deny. Never
  choose an "always" option. If the needed option is missing, deny.
- Every decision calls `audit` with a content-free record: `{"kind": "acp.permission", "decision": "allow"|"deny",
  "tool_kind": ..., "reason": <short token>, "paths": <count>}`. No path text, command text or file content.

Tests: every allow case and every deny case above, using a temporary workspace and a real junction or symlink where
the test can create one (skip with a reason when the OS refuses).

## R11B — ACP run-log lines and normalizer

- In `acp_runner.run_acp_worker`, write every event the ACP client yields to the run log as one JSON line
  `{"nexus_acp": <event>}`, flushed per line. Existing behaviour and tests stay green.
- New `normalize_acp.py` with the same interface as the other normalizers (see `normalize_codex.py` and
  `normalize_agy.py`). It reads `nexus_acp` lines, re-binds each event to the run context it is given (task id,
  attempt, run id) and ignores other lines. Unknown event shapes are counted and skipped, never raised. Content stays
  in content and never enters payloads.
- Tests use synthetic fixtures only. Do not edit `normalize.py`: report the one line the principal must add to
  register it.

## R11C — Harness status levels (D97)

New pure module `harness_levels.py`. Read D97.

`levels(harness: str, facts: dict) -> list[dict]` returns, in this order, the seven levels: `installed`,
`authenticated`, `entitlement_verified`, `execution_compatible`, `security_profile_compatible`,
`operationally_qualified`, `host_blocked`. Each level is `{"key", "label", "state", "detail"}`, where `state` is one
of `yes`, `no`, `unverified` or `blocked`.

`facts` keys (each may be missing, and a missing fact is `unverified`, never `yes`):
- `installed` (bool), `version` (str);
- `auth_route` (`chatgpt`, `consumer`, `api_key`, `none`, `unknown`);
- `entitlement` (`route_only`, `quota_verified`, `exhausted`, `unknown`);
- `sandbox_backend` (`disabled`, `mxc`, `elevated`, `unelevated`, `unknown`; Codex only);
- `security_profile` (`mode0` or `restricted-workers`) and `qualified_profiles` (list);
- `qualified` (bool).

Rules:
- An `api_key` route is `no` for `authenticated`, with the detail "API-key route is not authorized".
- Codex with `sandbox_backend == "disabled"` is `blocked` for `execution_compatible` and `yes` for `host_blocked`,
  with the detail "Codex sandbox backend disabled on this host".
- `security_profile_compatible` is `yes` only when `security_profile` is in `qualified_profiles`.
- `operationally_qualified` is `yes` only when `qualified` is true **and** every earlier level is `yes`.

There is no "ready" summary field. Tests cover each rule and the missing-fact case.

## R11D — Connections shows the levels

When a harness status entry contains `levels` (the R11C shape), the harness card lists all seven in order, each with
a state badge: yes uses the emerald tone, no the slate tone, unverified the amber tone and blocked the violet tone,
all Signal 2 tokens. Each badge has its detail as accessible text.
- If `levels` is absent, the card renders exactly as today.
- Never collapse the levels into a single "ready" label.
- `CODEX_SECURITY_PROFILE` becomes "Not security-profile compatible under mode0; Codex sandbox backend unavailable
  on this host (D97)".

Tests: one with levels (all four states shown), and one without levels (unchanged output).

## Stop conditions

- All merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
