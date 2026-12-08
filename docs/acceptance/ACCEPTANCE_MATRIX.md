# Acceptance matrix (live)

> **Refreshed 2026-12-08 by R24A; RC-blocking markers corrected against D126/D127/D130 by R24B (worker); principal review pending.**
> Rows A01–A20 and V01–V14 were re-derived from `docs/operations/EVIDENCE.md`,
> `docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md` (including its dated updates) and `docs/DECISIONS.md` up to D130.
> The DCC-A0 table is unchanged by this refresh.
> **RC-blocking** marks the rows that block the release candidate under D127's PORTABLE numbering: #1 no
> machine-specific paths; #2 a first-run checklist (minimal form); #3 tool detection only; #4 keys/billing owner-only
> (done); #5 services operable from the app (open: the Service keys panel is not mounted yet); #6 cross-network phone
> pairing. D130 freezes adapter work, so no adapter/link item is an RC blocker.

Status of the plan's acceptance gates (§15) and the DCC-A0 operational-bootstrap gates. Levels:
**REAL** = passed with real providers on the stated version (evidence linked) · **SYNTH** = passed with stub
workers/architect only · **PART** = partly shown · **OPEN** = not executed · **PASS** = automated/unit gate passed ·
**BLOCKED** = needs an owner decision. Synthetic evidence never counts as provider qualification.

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

| ID | Gate | Level | Evidence (EVIDENCE heading or D###) and one-line rationale | RC-blocking |
|---|---|---|---|---|
| A01 | Fresh per-user setup | OPEN | D127 #1–#3; R23A / `PORTABILITY_AUDIT`: a fresh computer still needs a terminal to bootstrap. Under D127 the block is minimal — #1 no machine-specific paths; #2, in minimal form, a first-run "checklist" screen; #3 detection only, finding each tool and showing its status. The full wizard, auto-configuring tools, the bundled runtime and the installer are not blocking (D127). | **yes** (#1–#3) |
| A02 | Provider route (AUTH-1) | PART | EVIDENCE "Probes 2026-12-04" + A0-10; D25/D26/D105/D113: route is enforced and `apiKeySource` is checked on real runs, but an explicit requested-vs-applied mismatch check for workers is still not demonstrated; live network policy is D105. | — |
| A03 | Standalone mission from UI | REAL (IDE-closed open) | EVIDENCE "Mission 03" (R5 sent from the desktop) and "R6" (independent project via the app); D42: a real mission was planned, dispatched and merged by the real principal and DeepSeek workers; the Trae-closed run is still the owner procedure (OP6). | — |
| A04 | Live visibility | PART (REAL data) | EVIDENCE desktop smoke tests 2–3, "W3 UI native end-to-end", "Visual checkpoint, active/idle state, 2026-12-06"; audit Area 1: real tasks, runs, events and observed attribution are shown, but a recorded incremental principal-output stream in the workspace is missing. | — |
| A05 | Review loop with seeded defect | REAL (CLI; UI open) | EVIDENCE R1 (seeded defect), R2 (S1 rejected), R3 (N1/N2 rejected), R5 (Q3 rejected); D55: rejection → correction in the same worker session → merge is repeatedly shown; a diff-note correction driven from the UI is not recorded (WS1/A05-UI). | — |
| A06 | Parallel safety (4 workers, overlap blocking) | PART | EVIDENCE R3/R4 (3 concurrent DeepSeek workers) and "Multi-project concurrency and the global worker cap" (peak 2, cap enforced); D25/D40: a 4-worker run and a recorded real overlapping-pair refusal are missing (global cap stays 2 on this workstation). | — |
| A07 | UI closed | OPEN | Audit Area 3 (A07 `IMPLEMENTED-NEEDS-EVIDENCE`); D2/D16: the supervisor is detached, but closing and reopening the desktop mid-mission with state restored is not recorded (no owner action needed). | — |
| A08 | Recovery at transition points | PART | D86 (crash-injection, exactly-once dispatch/completion), D91 and D120; EVIDENCE 2026-12-06 crash-recovery (20/20 loaded runs, promotion 680 passed): real supervisor kills now recover exactly-once; principal process-loss remains untested (A0-8). | — |
| A09 | Principal takeover / fencing | PART | D12/D93/D105; audit Area 4: lease, dead-pid takeover and keeper restart exist, but there are no fencing tokens and a second-principal takeover is not recorded. | — |
| A10 | Retry/budget | PART | D105 (network retry/backoff) and D106 (owner activation allowance); EVIDENCE 2026-12-07 (the headless principal exhausted all 40 activations): a real daily budget is enforced; the retry cap itself remains stub-tested. | — |
| A11 | Owner controls | REAL (core) | EVIDENCE "Mission 03" (desktop pause/resume, mission/messages, owner decision, D34 owned cancellation) and D117 (settings from the apps): core controls are real; a per-task cancel from the UI and emergency stop/drain remain partial. D127 #5: the Settings → Service keys panel is built but not mounted in the app yet, so #5 stays open. | **yes** (#5) |
| A12 | Process lifecycle | PART | D2/D34/D80/D93 (owned jobs, keeper, hidden consoles); audit update 2026-12-07 ("A12 native lifecycle not exercised"): owned-job and keeper lifecycle are shown, but the A12 native desktop process-lifecycle run is not recorded. | — |
| A13 | Project isolation | REAL | EVIDENCE "R6" isolation negative controls (separate stores, API 404s, `../` 404, per-project worktrees) and "Multi-project concurrency…" (two projects concurrent); D40: data separation is verified with positive and negative controls. | — |
| A14 | Security | PART | D99 (G21: 287/287 paths readable before, 0 after), D114/D116/D118 (boundary, lane locks, cwd validation); audit Area 9: many controls are implemented and tested, but the independent security/architecture review (OP8) is still owner-action. | — |
| A15 | Evidence/release | OPEN | D8 (worker numbers verified, never trusted) and the EVIDENCE index: receipts and evidence exist, but no freeze candidate, artifact manifest or release gate is recorded. | — |
| A16 | Professional UI | PART | EVIDENCE "Visual checkpoint, active state/idle state, 2026-12-06" (14 desktop screens each) and D32 (Signal 2): the NEXUS desktop runs on real data in dark and light; owner visual acceptance and some UX passes are open. | — |
| A17 | Performance/soak | OPEN | Audit Areas 1/15 (V10/V11 `NOT-STARTED`); a windowed activity view exists but no long-history or soak run is recorded. | — |
| A18 | Install/upgrade | PART | EVIDENCE "Attribution on real runs (D54) and a real runtime rollback (A0-15)" (promote older, restart, re-promote, workers uninterrupted); R23A / `PORTABILITY_AUDIT`: snapshot/promotion and rollback are real, but there is no installer or bundled interpreter. D127 excludes the installer and the bundled runtime from RC scope, and no D127 item maps to install/upgrade, so this row is not RC-blocking. | — |
| A19 | Portability | PART | EVIDENCE R1 (disposable repo), R6 (independent project) and "Multi-project concurrency…"; D59; R23A / `PORTABILITY_AUDIT`: activation and a second project need no source edits, but a second Windows computer and per-tool detection are not qualified. D127 #1 no machine-specific paths; #3 detection only, finding each tool and showing its status (auto-configuring tools and per-tool linking are not blocking); D130 freezes adapter work. | **yes** (#1, #3) |
| A20 | Owner UAT | OPEN | Audit Area 15 (UX9/A20 `OWNER-ACTION`) and EVIDENCE visual checkpoints ("owner visual acceptance remains open"): the screenshot pack exists but the owner has not accepted it or returned findings. | — |
| A21 | Cross-network mobile sync | OPEN | D126; EVIDENCE "NEXUS Mobile path" (14/14), "Mobile path re-qualification with host identity" (17/17) and "…gateway re-qualification…" (18/18): loopback gateway, pairing and controls are qualified; a real phone on another network is not. | **yes** (#6) |

**A21 criteria (D126):** outbound-only from the desktop (no inbound port, port forwarding or UPnP; the local API
stays loopback-only); end-to-end encrypted (a relay or coordination service never sees content or credentials); the
existing protections on top (signed device requests, host proof, ES256 host-key pinning, rate limits); phone scope
unchanged (owner verbs only; no key entry or secret reading on the phone); free and open source first (POL1:
authenticity verified on GitHub, free tier only); no agent elevation (an administrator install is the owner's, from
written steps); a lost connection visible on both devices and queued safely with no silent loss; a real phone on
another network.

**RC-blocking map (D127):**
- **#1 no machine-specific paths** → A01 and A19 (RC-blocking).
- **#2 in minimal form, a first-run checklist screen** → A01 (RC-blocking). The full wizard is not blocking.
- **#3 detection only, finding each tool and showing its status** → A01 and A19 (RC-blocking). Auto-configuring
  tools and per-tool linking are not blocking.
- **#4 keys and billing owner-only** → A11 (owner controls; the credential boundary is A14). Done (D113, D123), so
  not a blocker.
- **#5 every service operable from the app** → A11. RC-blocking until the Settings → Service keys panel
  (`apps/desktop/src/settings/ServiceKeys.tsx`) is mounted; the other D123 controls (keeper, sign-in start, local API)
  are live in Service health.
- **#6 phone pairing by QR code plus confirmation code, working across networks** → A21 (RC-blocking; D126).

A18 is not RC-blocking: D127 excludes the installer and the bundled runtime. The full wizard, auto-configuring tools
and the bundled runtime are also not blocking. D130 freezes adapter work: **Kilo with DeepSeek**, **Claude Code** (the
principal) and **Groq through the NEXUS inference guard** are frozen; Codex, Antigravity, local models, OmniRoute and
other gateways, and Pi and other lightweight harnesses are research-only until after 1.0. No new harness adapter is in
RC scope, so adapter-dependent portability/link work is frozen rather than blocking, and A21 uses the existing gateway
contract.

## Visual and usability gates (docs/design/VISUAL_ACCEPTANCE.md)

| ID | Level (2026-12-08) | Evidence | RC-blocking |
|---|---|---|---|
| V01 tokens only | PASS (automated) | vitest gate over all source files; D51 measured contrast gate | — |
| V02 state language | PASS (unit) + native | `stateVisual` tests; EVIDENCE 2026-12-06 active/idle screenshots | — |
| V03/V04 typography, layout, clipping | PART | three clipping defects found natively and fixed (F1B, EVIDENCE "R5 outcome"); 1280×800 captured for three views only (audit Area 1) | — |
| V05 dark + light | PART | both captured on live data (EVIDENCE "Mission 03", visual checkpoints); native-pixel contrast is not measured (D51 is a token gate) | — |
| V06 high-DPI | OPEN | owner monitors (audit Area 1, V06 `OWNER-ACTION`) | — |
| V07 empty/loading/error/disconnected | PART | API-unreachable → "Start local API" → recovered 5/5 (EVIDENCE "Operational qualifications, 2026-12-05 (LQC priorities 1–4)" §3); empty/loading/error states are implemented but not all captured | — |
| V08 keyboard | PART | Alt+1..9, Ctrl+Shift+L, Ctrl+Enter; command palette and Ctrl+, (D42/D63); no native keyboard pass recorded | — |
| V09 reduced motion | PASS (unit) | live-only highlight and motion-preference tests | — |
| V10/V11 large data, long sessions | OPEN | windowed activity view; no soak (audit Areas 1/15) | — |
| V12 graphs | PART | Team graph defect found and fixed natively (EVIDENCE "R5 outcome"); Team Builder native 8/8 (W5); interaction tests pending | — |
| V13 native Windows | PART | runs via `native.py` (EVIDENCE W3/G4/terminal native); window state persistence not yet added | — |
| V14 final screenshot pack | PART | 14-screen active and idle desktop sets + 7 mobile screens (EVIDENCE 2026-12-06); owner acceptance open (A20) | — |
