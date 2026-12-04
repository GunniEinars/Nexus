# Acceptance matrix (live)

Status of the plan's acceptance gates (§15) and the DCC-A0 operational-bootstrap gates. Levels:
**REAL** = passed with real providers on the stated version (evidence linked) · **SYNTH** = passed with stub
workers/architect only · **PART** = partly shown · **OPEN** = not executed · **BLOCKED** = needs an owner
decision. Synthetic evidence never counts as provider qualification.

Evidence index: `docs/operations/EVIDENCE.md`. Provider facts: `docs/operations/PROVIDER_CAPABILITIES.md`.

## DCC-A0 — operational bootstrap

| Gate | Requirement | Level | Evidence |
|---|---|---|---|
| A0-1 | Baseline reproduced and preserved | REAL (local) | 49 passed at `cf7f226`; tag `baseline/extraction-cf7f226` |
| A0-2 | Real Kilo worker run, structured events, completion | REAL | PROVIDER_CAPABILITIES (probe k1) |
| A0-3 | Real DeepSeek model identity | REAL (alias level) | `deepseek/deepseek-flash` via session export; concrete version not exposed |
| A0-4 | Worker session continuation | REAL | probe k2 |
| A0-5 | Concurrent independent workers | REAL | probes k2+k3 |
| A0-6 | Real headless principal, model identity, session id | REAL | probe c1 (`claude-opus-5-5`, `apiKeySource: none`) |
| A0-7 | Exact principal continuation | REAL | probes c2/c3 |
| A0-8 | Principal interruption and recovery | PART | turn-limit interruption + resume reconciled without duplicate commits; process loss not tested (D1) |
| A0-9 | Advisor availability | PART / BLOCKED | Fable 5.2 accepted at launch, not exercised: usage-credit billing needs owner authorization (D14) |
| A0-10 | Auth route and no paid fallback | REAL (principal) / PART (worker) | Claude: subscription OAuth, no API key present. Kilo: direct DeepSeek API route is configured; other routes exist and are not used |
| A0-11 | Supported cancellation, process ownership | OPEN | documented mechanisms only (`claude stop`, `kilo serve`); D1 forbids termination |
| A0-12 | Recoverable provider/network failure | SYNTH | fast-fail retry with stubs only |
| A0-13 | Reusable activation on a disposable repo | REAL | EVIDENCE R1: `dcc project init` + `supervisor start`, real worker + real headless principal |
| A0-14 | Safe repeated activation, duplicate supervisor rejected | SYNTH + REAL | `test_dcc.py` (duplicate refusal, restart); R1/R2 repeated init left config unchanged, stop/start handovers |
| A0-15 | Runtime snapshot isolation, promotion, rollback | REAL (rollback SYNTH) | R1/R2 handovers; gate refused `8412662c5b24`; R2 showed the running supervisor unaffected until promotion. Rollback = promote an older snapshot (not yet exercised for real) |
| A0-16 | Self-hosted development of DCC through DCC | REAL | EVIDENCE R2: 2 concurrent DeepSeek workers, principal review, 1 correction, 2 merges, promotion + handover |

## Plan §15 gates

| ID | Gate | Level | Notes |
|---|---|---|---|
| A01 | Fresh per-user setup | OPEN | no packaged app (DCC-10) |
| A02 | Provider route (AUTH-1) | PART | see A0-6/A0-10; mismatch detection not implemented |
| A03 | Standalone mission from UI | OPEN | no UI; CLI-driven runs only |
| A04 | Live visibility | PART | structured events captured to files; no live view (DCC-06) |
| A05 | Review loop with seeded defect | REAL (CLI) | R1: headless principal rejected seeded defect, worker corrected in resumed session, merged, dependant then dispatched. Not yet from a UI |
| A06 | Parallel safety (4 workers, overlap blocking) | PART | worktree isolation and dependency gating shown; overlap detection absent; 2 concurrent real workers max so far |
| A07 | UI closed | OPEN | no UI; supervisor is independent of any terminal (detached) |
| A08 | Recovery at transition points | SYNTH | stale locks, dead runners; no crash-injection suite |
| A09 | Principal takeover / fencing | PART | lease + dead-pid takeover (SYNTH); no fencing tokens |
| A10 | Retry/budget | SYNTH | retry cap; no budget enforcement |
| A11 | Owner controls | PART | pause/resume/stop (SYNTH); cancel worker absent |
| A12 | Process lifecycle | SYNTH | native lifecycle never exercised here |
| A13 | Project isolation | PART | separate state/worktrees per project id (SYNTH); two-project real run OPEN |
| A14 | Security | PART | privacy guard unit tests; no injection/IPC tests |
| A15 | Evidence/release | OPEN | |
| A16 | Professional UI | OPEN | |
| A17 | Performance/soak | OPEN | |
| A18 | Install/upgrade | PART | runtime snapshot/promotion is the seed of upgrade/rollback |
| A19 | Portability | PART | activation needs no source edits; second stack OPEN |
| A20 | Owner UAT | OPEN | |
