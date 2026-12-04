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
| A0-8 | Principal interruption and recovery | REAL (in-band) | turn-limit interruption + resume (no duplicate commits); in-band interrupt verified and implemented (`orch cancel-principal`, D27); process loss not tested (D1) |
| A0-9 | Advisor availability | PART / BLOCKED | Fable 5.2 accepted at launch, not exercised: usage-credit billing needs owner authorization (D14) |
| A0-10 | Auth route and no paid fallback | REAL + SYNTH | enforced (D25): Kilo model provider checked before launch; principal credential names before launch and actual `apiKeySource` after each run; false-positive hold found and fixed (D26) |
| A0-11 | Supported cancellation, process ownership | REAL (Claude) / BLOCKED (Kilo) | Claude interrupt verified (requested → acknowledged → exited by itself, tool child gone); Kilo 7.8.40 `run` exposes no listening socket → needs owner decision on a DCC-owned `kilo serve` (D27) |
| A0-12 | Recoverable provider/network failure | SYNTH | fast-fail retry with stubs only |
| A0-13 | Reusable activation on a disposable repo | REAL | EVIDENCE R1: `dcc project init` + `supervisor start`, real worker + real headless principal |
| A0-14 | Safe repeated activation, duplicate supervisor rejected | SYNTH + REAL | `test_dcc.py` (duplicate refusal, restart); R1/R2 repeated init left config unchanged, stop/start handovers |
| A0-15 | Runtime snapshot isolation, promotion, rollback | REAL (rollback SYNTH) | R1/R2 handovers; gate refused `8412662c5b24`; R2 showed the running supervisor unaffected until promotion. Rollback = promote an older snapshot (not yet exercised for real) |
| A0-16 | Self-hosted development of DCC through DCC | REAL | R2 (interactive principal); **R3 and R4: headless principal autonomously planned, dispatched, rejected, corrected, merged and did its own work** (EVIDENCE) |
| A0-17 | Write-scope overlap blocked before dispatch | SYNTH | D25 tests (overlap serialized, unmerged scope held, no deadlock); enforced in R4 |
| A0-18 | Launch environment validated | SYNTH + REAL | D25: repair from registry tested; real starts record `launch_env` |
| A0-19 | No unnecessary MCP servers on principals | REAL | `--strict-mcp-config`: R1/R3/R4 principal inits report 0 MCP servers (probe c1 without it: 22) |

## Plan §15 gates

| ID | Gate | Level | Notes |
|---|---|---|---|
| A01 | Fresh per-user setup | OPEN | no packaged app (DCC-10) |
| A02 | Provider route (AUTH-1) | PART | see A0-6/A0-10; mismatch detection not implemented |
| A03 | Standalone mission from UI | REAL (Trae still open) | R5: mission sent from the native app, executed autonomously by the real principal and DeepSeek workers; IDE-closed run pending owner procedure (`docs/operations/IDE_CLOSED_QUALIFICATION.md`) |
| A04 | Live visibility | PART (REAL data) | desktop app shows real tasks, runs with observed model/session, live event stream; message text behind explicit action. Owner chat absent |
| A05 | Review loop with seeded defect | REAL (CLI) | R1: headless principal rejected seeded defect, worker corrected in resumed session, merged, dependant then dispatched. Not yet from a UI |
| A06 | Parallel safety (4 workers, overlap blocking) | PART | 3 concurrent real workers (R3/R4), scope overlap enforced (SYNTH + R4), dependency gating real; 4-worker run not done |
| A07 | UI closed | OPEN | no UI; supervisor is independent of any terminal (detached) |
| A08 | Recovery at transition points | SYNTH | stale locks, dead runners; no crash-injection suite |
| A09 | Principal takeover / fencing | PART | lease + dead-pid takeover (SYNTH); no fencing tokens |
| A10 | Retry/budget | SYNTH | retry cap; no budget enforcement |
| A11 | Owner controls | REAL (core) | desktop pause/resume, mission and messages, owner decision; real worker cancellation (owned job, D34); emergency stop and drain implemented (SYNTH); per-task cancel button in the UI missing |
| A12 | Process lifecycle | SYNTH | native lifecycle never exercised here |
| A13 | Project isolation | PART | per-project database/state/worktrees; three projects registered, real runs in two; API project-scoped; hostile-path tests partial |
| A14 | Security | PART | privacy guard unit tests; no injection/IPC tests |
| A15 | Evidence/release | OPEN | |
| A16 | Professional UI | PART | first operational desktop (Tauri) with Dashboard/Plan/Runs/Activity over real data; dark theme screenshots; full UX review, light theme, 1280×800 check pending |
| A17 | Performance/soak | OPEN | |
| A18 | Install/upgrade | PART | runtime snapshot/promotion is the seed of upgrade/rollback |
| A19 | Portability | PART | activation needs no source edits; second stack OPEN |
| A20 | Owner UAT | OPEN | |

## Visual and usability gates (docs/design/VISUAL_ACCEPTANCE.md)

| ID | Level (2026-12-04) | Evidence |
|---|---|---|
| V01 tokens only | PASS (automated) | vitest gate over all source files |
| V02 state language | PASS (unit) + native | `stateVisual` tests; screenshots |
| V03/V04 typography, layout, clipping | PART | three clipping defects found natively and fixed (F1B); 1280×800 not yet captured |
| V05 dark + light | PART | both captured on live data; contrast not yet measured |
| V06 high-DPI | OPEN | owner monitors |
| V07 empty/loading/error/disconnected | PART | empty states and API-unreachable flow implemented; disconnected screenshot not yet taken |
| V08 keyboard | PART | Alt+1..9, Ctrl+Shift+L, Ctrl+Enter; command palette not yet built |
| V09 reduced motion | PASS (unit) | live-only highlight, motion preference |
| V10/V11 large data, long sessions | OPEN | windowed activity view; no soak yet |
| V12 graphs | PART | Team graph defect found and fixed natively; interaction tests pending |
| V13 native Windows | PART | runs via native.py; window state persistence not yet added |
| V14 final screenshot pack | PART | principal workspace, mission control, team, quality, settings captured; agent inspector, planning, projects pending |
