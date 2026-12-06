# Owner mandate registry

**Canonical record of every substantive owner instruction**, required by owner mandate REC §7. A fresh principal
session must be able to rebuild the product requirements from this file, the verbatim texts in
[`mandates/`](mandates/) and [`REQUIREMENTS.md`](REQUIREMENTS.md), without any earlier conversation.

**Owner and authority (REC §1).** The owner is the sole owner, developer and decision-maker of NEXUS, an independent
personal product. Product decisions need only the owner. Workstation, network and third-party service policies are
separate constraints (for example, admin rights on this Windows workstation), not product authority.

## Retention rule (permanent)

1. **Record on receipt.** Every substantive owner instruction is saved verbatim in `mandates/<date>-<ID>-<slug>.md`
   in the same working session that receives it. It is extracted from the session record, not retyped, and recorded
   before work on it begins.
2. **Register it here.** Add a row to this table and add the instruction's requirements to `REQUIREMENTS.md`, with
   status.
3. **Interpret elsewhere.** Interpretations, conflicts and supersessions go to `docs/DECISIONS.md`. Mandate texts are
   never edited.
4. **Admit gaps.** If a text cannot be recovered, it is listed as **missing**, never claimed as preserved.
5. **Handover check.** Before work continues after a context compaction or principal handover, the new session
   re-reads this file and `REQUIREMENTS.md`.

## Registry

| ID | Title | Received | Source | Status | Key decisions |
|---|---|---|---|---|---|
| M01 | Principal engineering mission 01: operational bootstrap (DCC-A0) | 2026-12-04 11:10Z | [verbatim](mandates/2026-12-04-M01-mission-01-operational-bootstrap.md) | Done | D1–D19 |
| M02 | Mission 02: autonomous foundation development (DCC-01 events/SQLite, parallel engineering, cancellation, auth route, scopes, DCC-06 desktop) | 2026-12-04 13:31Z | [verbatim](mandates/2026-12-04-M02-mission-02.md) | Done (R3/R4) | D20–D31 |
| M03UX | Supplementary product design and UX mandate | 2026-12-04 17:12Z | [verbatim](mandates/2026-12-04-M03UX-ux-mandate.md) | Done (design system Signal); ongoing standard | D31, D32 |
| M03 | Mission 03: interactive Mission Control, authoritative state, owned cancellation, desktop-driven R5 | 2026-12-04 | [verbatim](mandates/2026-12-04-M03-mission-03.md) | Done, except the owner's IDE-closed procedure | D33–D39 |
| M04 | Mission 04: professional maturation, multi-project, complete principal workspace, R6, Signal visual maturation, security review | 2026-12-04 18:57Z | [verbatim](mandates/2026-12-04-M04-mission-04.md) | In progress (see REQUIREMENTS M04-*) | D40–D46 |
| VR | Independent visual review and premium product refinement (Signal 2) | 2026-12-04 | [verbatim](mandates/2026-12-04-VR-independent-visual-review.md) | Implemented; owner acceptance pending | D42; SIGNAL_2.md |
| REF | Visual reference images (Mission Control, live team, principal workspace, engineering intelligence) | 2026-12-04 | [text verbatim](mandates/2026-12-04-REF-visual-reference-images.md); **12 images not retained** | Implemented in Signal 2 | D42 |
| BRAND | Official product identity: NEXUS (two approved logos) | 2026-12-04 | [verbatim](mandates/2026-12-04-BRAND-nexus-product-identity.md); logos in `docs/design/brand/approved-*` | Implemented | D43; BRAND.md |
| STATUS | Live operational status update request | 2026-12-04 | [verbatim](mandates/2026-12-04-STATUS-status-reporting-request.md) | Superseded by REC §8 (standing reporting rule) | — |
| STATUS2 | Live development and security status check; continue autonomous development afterwards | 2026-12-05 | [verbatim](mandates/2026-12-05-STATUS2-live-development-security-status.md) | Reported 2026-12-05; development continues (security track) | — |
| STATUS3 | Live engineering status check (expanded audit with percentages); continue autonomously afterwards | 2026-12-06 | [verbatim](mandates/2026-12-06-STATUS3-live-engineering-status.md) | Reported 2026-12-06; development continues | — |
| STATUS4 | Live autonomous engineering status (continuation evidence, activations, scoreboard comparison, visual sets); keep durable assignments queued | 2026-12-06 | [verbatim](mandates/2026-12-06-STATUS4-live-autonomous-engineering-status.md) | Reported 2026-12-06; durable execution continues | — |
| STATUS5 | R4 live development and operational status (continuation, product, reliability/security, health, 119-row scoreboard, owner actions); continue engineering and verify execution | 2026-12-06 | [verbatim](mandates/2026-12-06-STATUS5-r4-live-development-status.md) | Reporting 2026-12-06 | — |
| STATUS6 | Owner reports the Antigravity update and Google login; verify agy auth, entitlement, quota and billing restrictions, whether the app can be closed, Codex readiness; concise live update; continue engineering | 2026-12-06 | [verbatim](mandates/2026-12-06-STATUS6-agy-login-live-update.md) | Reporting 2026-12-06 | — |
| AUTH8 | Owner authorizations: Antigravity qualification on the included Starter Quota (no overages available, useG1Credits:false, stop at exhaustion, refuse when unverifiable; app may be closed); **Codex CLI 0.174.0 installation authorized** (standalone exe, user-local, verified; owner logs in); Connections/Team Builder harness integration; integration backlog first; R8 as an integration and qualification mission; guarded continuation qualification; refreshed visual package; review addendum update; permanent configuration preserved | 2026-12-06 17:58Z | [verbatim](mandates/2026-12-06-AUTH8-owner-authorization-harnesses-r8.md) | **Active** | D92 |
| SILENT | **Permanent requirement:** every NEXUS-managed autonomous process runs without visible external console windows and without stealing focus (harnesses, shells, Python, supervisors, API, local inference, git, builds, tests, monitoring), preserving ownership, jobs, integrity, cancellation, emergency stop, output capture and recovery; output stays visible inside NEXUS; external windows only when intentional; audit launch paths and identify the source of the visible PowerShell windows; native qualification with a real multi-agent mission | 2026-12-06 19:00Z | [verbatim](mandates/2026-12-06-SILENT-silent-background-execution.md) | **Active — permanent** | D93 |
| DEC9 | Owner decisions: Codex login now (owner completes; verify route; bounded qualification); Antigravity stays installed and selectable per assignment, **not** routine in dcc-auto, included-quota safeguards kept, investigate per-provider quota reserve and task eligibility in existing usage/Team Builder; SILENT needs a full mission under observation; run the native drivers for the 27 implemented rows; ACP, checkpoints and Codex dispatch; Pi readiness; fix the load intermittent, `orch set` state validation and the dcc-auto sync of the path fixes (security first); refreshed visual package and review addendum | 2026-12-06 21:40Z | [verbatim](mandates/2026-12-06-DEC9-owner-decisions-operational-qualification.md) | **Active** | D94 |
| CODEXSEC | Codex execution: investigate Codex under NEXUS restricted-workers (Low, agent clone, broker, safe integration) from authoritative docs and source; **no** Medium danger-full-access, **no** Windows sandbox setup (research its requirements for other hosts); CXQ1 stays HOLD; host-independent design with explicit status levels and no silent downgrade; continue ACP, checkpoints, SILENT, qualification, visual package, review addendum, intermittent, audit | 2026-12-06 22:56Z | [verbatim](mandates/2026-12-06-CODEXSEC-codex-execution-security-decision.md) | **Active** | D97 |
| RES | Addendum: comprehensive competitive research and product elevation | 2026-12-04 23:28Z | [verbatim](mandates/2026-12-04-RES-competitive-research-addendum.md) | Research done; matrix draft; implementation per roadmap | D45; docs/research/ |
| MOB | Supplementary mandate: reasoning effort, execution profiles, NEXUS Mobile | 2026-12-04 | [verbatim](mandates/2026-12-04-MOB-execution-profiles-and-mobile.md) | F1–F3 implemented (D46); mobile research done | D45, D46 |
| REC | Owner decisions and canonical mandate reconciliation | 2026-12-05 00:20Z | [verbatim](mandates/2026-12-05-REC-owner-decisions-and-reconciliation.md) | Active | D47 |
| GOALS | Persistent goals and autonomous completion engine (Codex Goals research; harness-independent NEXUS Goals) | 2026-12-05 01:10Z | [verbatim](mandates/2026-12-05-GOALS-persistent-goals-autonomous-completion.md) | Research done; design decided (D53); implementation G1–G5 | D53 |
| DEC2 | Owner decisions: Tailscale Personal route, LM Studio Bionic, Codex/Antigravity via existing entitlements, W3/G2b/G4 priority | 2026-12-05 07:00Z | [verbatim](mandates/2026-12-05-DEC2-owner-decisions-mobile-bionic-codex-antigravity.md) | Active | D56 |
| POL1 | Standing engineering and expenditure policy (free and open-source first) | 2026-12-05 07:07Z | [verbatim](mandates/2026-12-05-POL1-standing-engineering-expenditure-policy.md) | **Permanent policy — applies to all work** | D57 |
| POL2 | Permanent research, open-source and supply-chain policy (GitHub authenticity) | 2026-12-05 07:12Z | [verbatim](mandates/2026-12-05-POL2-research-open-source-supply-chain-policy.md) | **Permanent policy — applies to all work** | D57 |
| HOST | Workstation independence, mobile networking clarification, multiple development hosts | 2026-12-05 07:48Z | [verbatim](mandates/2026-12-05-HOST-workstation-independence-mobile-networking.md) | Active (portability audit, multi-host architecture, network-provider independence) | D59 |
| INK | Inkling 2 Mini local coding-agent qualification; dynamic discovery and qualification of local models (LM Studio, Ollama, future runtimes) | 2026-12-05 13:29Z | [verbatim](mandates/2026-12-05-INK-inkling-2-mini-local-model-qualification.md) | Superseded in part by LAI (Inkling qualification cancelled: owner deleted the model for resource reasons; not a coding failure). Discovery, safeguards and research retained | D64 |
| LAI | Scalable local AI architecture; hardware-independent resource management; dynamic model support with fine-grained states; optional bounded local model qualification; continuation of the full roadmap with operational evidence | 2026-12-05 14:43Z | [verbatim](mandates/2026-12-05-LAI-scalable-local-ai-architecture.md) | Active (supersedes INK's pending qualification) | D65 |
| LQC | Local qualification conclusion (Qwen3.5-4B demonstrated with standard Kilo; lean agent opt-in); lightweight harness research (Pi and others) in the universal harness roadmap; continuation priorities 1–9 | 2026-12-05 16:25Z | [verbatim](mandates/2026-12-05-LQC-local-qualification-conclusion.md) | Active | D69 |
| SEC | Security and authority boundary remediation: validate the independent review, permanent threat model, protected supervisor state, capability-based command authorization, deny-by-default provider routes, worker isolation, endpoint validation, mobile hardening, process ownership, adversarial qualification, re-review, acceptance gates | 2026-12-05 17:41Z | [verbatim](mandates/2026-12-05-SEC-security-authority-remediation.md) | **Active — immediate priority** | D72 |
| ISO | Security deployment profiles (Mode 0 trusted development, Mode 1 restricted execution, Mode 2 hardened isolation); resolve Mode 1 blockers (Git Bash at Low, Kilo state); protected Medium NWNR state; authenticated capability broker; safe integration; honest guarantees | 2026-12-05 18:16Z | [verbatim](mandates/2026-12-05-ISO-windows-isolation-security-profiles.md) | **Active — immediate priority (with SEC)** | D73 |
| SECDEC | Owner security architecture decisions: Option B (principal at Medium, untrusted execution at Low, principal broker verbs; never presented as Mode 1); future principal isolation research; agent Git for Windows copy authorized (verified, protected, shared); no new DeepSeek key; N6 prevention research; complete remediation; runtime service independence; re-review package; then roadmap | 2026-12-05 21:55Z | [verbatim](mandates/2026-12-05-SECDEC-owner-security-architecture-decisions.md) | **Active — immediate priority** | D78 |
| N6R | N6 remediation approved (job-member pinning, notifications before execution, discovery backstop, validated escapee tracking; no desktop-app policy 0x2 by default; jobs are lifecycle/cleanup, not containment); research a dedicated non-packaged Python runtime (recommend before install); complete remediation; resume roadmap | 2026-12-05 22:20Z | [verbatim](mandates/2026-12-05-N6R-n6-remediation-engineering-continuation.md) | **Active** | D80 |
| PYRT | Dedicated CPython 3.14.10 runtime authorized (official python.org full x64 zip, manifest/signatures, six hash-pinned pytest dependencies; protected `~\.nexus-tools\python.14.10`); qualify (Medium/Low, jobs, N6 reproduction, cancellation, broker, tests) before adoption, with rollback; portable runtime management; complete security mission (G6f, G6h, renewal CLI, re-review package, register and audit); runtime gaps (desktop-owned API, real session end when opportune, dlltool research); then roadmap | 2026-12-06 | [verbatim](mandates/2026-12-06-PYRT-python-runtime-authorization-security-completion.md) | **Active** | D83 |
| PERSIST | Persistent autonomous development: run NEXUS's own roadmap through its durable supervisor, principal, Goals and workers (mission with objective, requirements, dependencies, criteria, packages, verification, boundaries, stop conditions, owner approvals); start WS4/GL3/WS3 workers and principal G17/G18/A08/GL7/G20; complete WS3–WS6; harness integrations without creds; verify continuation independent of the conversation; audit of 119 rows; reviewer instructions; screenshots; evidence-based checkpoints | 2026-12-06 08:55Z | [verbatim](mandates/2026-12-06-PERSIST-persistent-autonomous-development.md) | **Active — standing** | D86 |
| APPR4 | Owner approvals: #15 terminal dependencies (conpty 0.7.0, @xterm/xterm 6.0.0, @xterm/addon-fit 0.11.0; verified, pinned, project-local) and integrated terminal; #16 Antigravity `agy` 1.5.25 (verified, user-local; auth prepared for the owner; personal OAuth/included entitlements only, refuse otherwise); Codex work without auth plus login instructions; persistent mission R4 with durable tasks and goals; crash-recovery root cause; continuation qualification and promotion-architecture research; visual acceptance index; runtime 22b01bf21d5c accepted | 2026-12-06 14:47Z | [verbatim](mandates/2026-12-06-APPR4-owner-approvals-persistent-mission-r4.md) | **Active** | D90 |
| UNI | "Universal AI Engineering Platform mandate" | **original never received in this session** | Requirements as summarised by the owner in REC §6 (verbatim there) | Governing via REC §6 | D47 |
| T3R | "T3 Code research mandate" | **original never received in this session** | Covered by RES and REC §6 (T3 Code is a research target in both) | Governing via RES and REC §6 | D47 |

Earlier conversational instructions (pause/continue requests, "just in case the images didn't arrive") are
operational and carry no product requirements; they are not registered.

**Reconciliation report (REC §6, §7), 2026-12-05.** All texts in this session's record were searched: every owner
message in the session transcript, and every other transcript for this project. No owner message contains an
original UNI or T3R text. The terms first appear in RES (23:28Z) and MOB, which refer to them as "already
supplied". Their requirements are therefore governed by the owner's summary in REC §6. **Material requirements still
missing:** any detail of UNI or T3R that is not in REC §6 or RES. The owner can re-supply the originals if they
held more.

## Outstanding owner clarifications and authorizations

| Item | Needed for | Status |
|---|---|---|
| Remote network path (Tailscale or another private network needs admin on this workstation; a business/employer tailnet plan for work use; firewall) | Mobile R3+ | Requirements listed in `docs/research/mobile/architecture-options.md`; not yet requested in specific form |
| Bionic identity confirmation (likely LM Studio's GUI agent app; no headless interface found) | U5 | Open |
| Paid benchmarking runs; Antigravity/Codex billing routes | U3, U4 | Not authorized |
| Fable advisor | Advisor | Disabled pending expenditure authorization |
| Installer, push, publish, distribution | Release | Not authorized |

## Delegated missions (principal-authored; not owner mandates)

Missions the principal writes to delegate owner-approved work to a NEXUS-managed team. They serve owner mandates and
are kept for traceability under `docs/plan/missions/`.

| ID | Mission | Serves | Sent | Text | Status |
|---|---|---|---|---|---|
| W1 | Diff inspector with line-level review notes (tasks W1A/W1B/W1C on dcc-auto) | RES §4, REC §6 (WS1) | 2026-12-05 00:43Z | [text](../plan/missions/2026-12-05-W1-diff-inspector-review-notes.md) | Done: merged into canonical main |
| R2 | NEXUS Mobile web app (PWA) on the R1 gateway (tasks R2A/R2B/R2C on dcc-auto) | MOB Part B, REC §5 (MB3) | 2026-12-05 01:18Z | [text](../plan/missions/2026-12-05-R2-nexus-mobile-pwa.md) | Complete (merged 4e9c24c R2A, 99d25de R2B, 28e65e9 R2C; not yet deployed or device-tested) |
| W3 | Visual feedback workspace in the desktop app (tasks W3A/W3B/W3C on dcc-auto) | DEC2 §4, roadmap W3 (D58) | 2026-12-05 07:37Z | [text](../plan/missions/2026-12-05-W3-visual-feedback-workspace.md) | Complete; qualified natively end to end against the real dcc-auto supervisor 2026-12-05 (9/9, EVIDENCE) |
| G4 | Chat/Plan/Goal modes, goal inspector, goal notifications, mobile goal controls (tasks G4A–G4D on dcc-auto) | GOALS, DEC2 §4 (GL6); contract D60 by the principal | 2026-12-05 | [text](../plan/missions/2026-12-05-G4-chat-plan-goal-modes.md) | Complete on dcc-auto (merged 97b5388 G4A, fb08ad6 G4B, 442c2b1 G4C, c248b05 G4D; unit/FakeBridge-tested, no end-to-end run against a live supervisor yet) |
| W5 | Connections workspace and Team Builder (tasks W5A/W5B/W5C on dcc-auto) | UN6, EP5 (first slice); contract D62 by the principal | 2026-12-05 12:36Z | [text](../plan/missions/2026-12-05-W5-connections-team-builder.md) | Complete on dcc-auto (merged 78e3af8 W5A, f76735c W5B, a0a0a97 W5C; unit/FakeBridge-tested, no native run against a live supervisor yet) |
| W6 | File and worktree inspection (Files tab, before/after) and mobile polish from the visual checkpoint (tasks W6A/W6B on dcc-auto) | LQC priority 8 (WS5); contract D70 by the principal | 2026-12-05 | [text](../plan/missions/2026-12-05-W6-file-inspection-mobile-polish.md) | Delivered (M-20261205T172837826
| T6 | Gateway and local API hardening (tasks T6A/T6B/T6C on dcc-auto) | SEC/ISO track T6 (G6b, G6c, G6d, G7, G10a, G10d) | 2026-12-05 | Delivered and integrated (T6A/T6B/T6C merged in dcc-auto, principal-reviewed, merged to canonical; pytest 487, vitest 593) |
| T7 | Operability follow-ups (T7A mobile re-pair notice mounted, T7B API runtime revision, T7C desktop stale-API warning) | STATUS2 follow-ups | 2026-12-05 | [text](../plan/missions/2026-12-05-T7-operability-followups.md) | Delivered and integrated (T7A/T7B/T7C merged in dcc-auto, principal-reviewed, merged to canonical; pytest 512, vitest 604, tsc clean) |
| T8 | Gateway audit chain (G6g) and device-session expiry (G6e) — T8A; desktop-owned API lifecycle — T8B | SECDEC §6/§7 | 2026-12-05 | [text](../plan/missions/2026-12-05-T8-gateway-audit-sessions-and-api-lifecycle.md) | Delivered and integrated (T8A merged in dcc-auto; T8B accepted there, cargo check reproduced by the principal engineer and integrated in canonical; pytest 550, vitest 616, tsc and cargo check clean; HEAD fe128cc) |
| T9 | Desktop pending-device confirmation (T9A) and phone pairing guidance (T9B) for G6f/G6h | PYRT §4 / D84 | 2026-12-06 | [text](../plan/missions/2026-12-06-T9-pairing-confirmation-ui.md) | Delivered and integrated (both merged in dcc-auto; principal-reviewed; `api_remote_confirm` Tauri command added by the principal engineer; vitest 643, cargo test 5) |
M-20261205T182050139) |
M-20261205T172837826) |
