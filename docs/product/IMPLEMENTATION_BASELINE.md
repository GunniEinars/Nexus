# Implementation baseline (updated 2026-12-04, DCC-A0)

**Product plan:** `docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md` (version 1.0, 3 December 2026,
SHA-256 `3294fef154da2b9af3bfd3b0604bddd0af3ae3835447bf8a1f168e1879e484a1`). It is the product baseline. Keep it
verbatim and record changes as decisions.

**Status:** the desktop product (DCC-01…10) has not started. The repository holds the harness extracted on
2026-12-03/04 from the owner's earlier engineering project (generalised behind one configuration file), plus the
DCC-A0 operational bootstrap: provider qualification, reusable project activation (`dcc.py`), immutable runtime
snapshots and the first real self-hosted runs. Baseline commit `cf7f226` is tagged
`baseline/extraction-cf7f226` (49 tests passed, reproduced 2026-12-04).

## Capability classification

Levels: **OPV** implemented and operationally verified with real providers here · **SYN** implemented and
synthetically verified (stubs) · **UNV** implemented but unverified here · **PART** partially implemented ·
**ABS** absent · **BLK** blocked/unavailable. Evidence: `docs/operations/EVIDENCE.md`.

| Capability | Level | Notes |
|---|---|---|
| Task registry, dispatch into own worktree/branch | OPV | R1, R2 |
| Dependency gating (dispatch only after MERGED) | OPV | R1 (T2 after T1's merge) |
| Worker completion (done file) and exactly-once events | OPV | R1, R2 |
| Worker session capture and exact resume on continuation | OPV | R1 (T1 attempt 2, same Kilo session) |
| Concurrent independent workers | OPV | probes k2+k3; R2 (2 workers) |
| Headless principal activation, lease, session continuation | OPV | R1 (3 activations, one session) |
| Review → correction → re-review → merge loop | OPV | R1 (seeded defect rejected, fixed, merged) |
| Fast-failure retry with backoff | SYN | stubs only |
| Pause / resume / stop | SYN (+ stop OPV) | `supervisor stop` used in R1/R2 |
| State lock, duplicate-supervisor refusal | SYN + OPV | exclusive pid file (D15); duplicate refusal tested |
| Architect lease, dead-pid takeover, staleness | SYN | no fencing tokens (PART vs plan §6.3) |
| Heavy/native lanes, FIFO, orphan-lock clearing | SYN | |
| Janitor (orphan detection only) | SYN | pure function + one faked pass |
| Native app lifecycle (`native.py`) | OPV (partial) | 3 real launches + graceful closes of the DCC desktop app (lane lock, isolated data dir); limitation: the WebView check passed for an error page (smoke test 1) |
| Privacy guard (Claude hook / Kilo plugin) | SYN + PART | rules unit-tested; the Kilo plugin's load marker advanced in every real worker run; Claude PreToolUse hook in `-p` mode not verified |
| `kilo_session_purge.py` | UNV | destructive; not run |
| Project activation, isolated per-project state | OPV | R1, R2 (`dcc.py`) |
| Immutable runtime snapshots, test-gated promotion, handover | OPV | R1 handover; one promotion refused by the gate |
| Recursion prevention | SYN | `ADCC_TASK_ID` refusal tested |
| Advisor | BLK | available (Fable 5.2 accepted at launch) but not consulted: billing gate (D14) |
| Supported cancellation of provider runs | OPV (Claude) / BLK (Kilo) | D27 |
| Auth-route mismatch detection at launch | SYN + OPV | D25/D26 (a real false positive found and fixed) |
| Versioned contracts, SQLite store, event normalization | OPV | D20–D22, D29; real R3/R4 logs ingested |
| Write-scope overlap control | SYN (+ used in R4) | D25 |
| Launch-environment validation | SYN + OPV | D25 |
| Autonomous headless principal development loop | OPV | R3, R4 |
| Local API, event replay, read-only desktop dashboard | OPV (first level) | D23; smoke tests |
| Owner controls in UI, owner chat | ABS | DCC-07 |
| Budget enforcement, usage observation records | ABS | costs collected manually in EVIDENCE |
| Packaging/installer | ABS | DCC-10 (owner gate for distribution) |

## Mapping to the plan's packages

| Plan item | State |
|---|---|
| DCC-00 | Mostly done: harness preserved and tagged, inventory/decisions, provider/auth spike (PROVIDER_CAPABILITIES). Open: licence/ownership (NOTICE.md, owner), cancellation research |
| DCC-A0 (inserted) | Done to the levels above; see `docs/plan/LIVE_PLAN.md` |
| DCC-02 | Extracted scheduler operational on real providers; not yet on the versioned core/adapter split |
| DCC-05 | Existing guard; not integrated as product policy |
| DCC-01, 03, 04, 06–10 | Not started; critical path in LIVE_PLAN |
