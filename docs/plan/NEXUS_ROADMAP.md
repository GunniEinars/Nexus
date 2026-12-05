# NEXUS engineering roadmap (post–Mission 04), 2026-12-04

Owner inputs reconciled:
- the Mission 04 commitments
- the competitive research addendum (`docs/product/NEXUS_Competitive_Research_Addendum.md`)
- the execution profiles + NEXUS Mobile mandate (`docs/product/NEXUS_Mandate_Execution_Profiles_and_Mobile.md`)

Research:
- `docs/research/competitive/*.md`
- `docs/research/COMPARISON.md`, a draft whose recommendations are accepted below except where noted
- `docs/research/execution-profiles/capability-matrix.md`
- `docs/research/mobile/*.md`

Decision record: D45. Not yet received: the referenced "T3 Code research mandate" and "Universal AI Engineering
Platform mandate". This plan uses the requirements quoted in the two received mandates and will be reconciled when
those arrive.

Status vocabulary (C4): **proposed** · **implemented** (code + unit tests) · **synthetically verified**
(stubs/fixtures) · **operationally qualified** (real providers/devices, recorded in EVIDENCE.md).

## Why this order

Every requested capability (reasoning effort, Team Builder, principal composer controls, local models, ACP, mobile
team management, benchmarking) needs the same two things:
- an **adapter capability contract**: what this harness and model accept and how;
- an **execution profile resolver**: which value applies to this run, and where it came from.

Remote control needs one more cross-cutting contract: **command provenance and authorization**. Who issued a
command, from which device, under which scope.

These three contracts come first. Features that only consume them come after. The daily-workflow capabilities the
owner uses most (diff review, visual feedback, previews) are independent of remote access. Remote access is gated on
owner/IT approvals (admin rights, tailnet plan), so its approval-free local parts run in parallel.

## Phase F — foundations (contracts; start now)

| ID | Work | Done when |
|---|---|---|
| F1 | **Adapter capability manifests** (`config/adapters/<harness>.json`, versioned): models, effort/variant values with exact provider tokens, mechanism (flag/env/in-session), scope (session/turn), mid-session change rule, confirmation level, supported inference parameters, tested harness version. Claude Code and Kilo first. Conformance tests per adapter (bb pattern). | Synthetically verified; the manifests' facts are cited to capability-matrix.md. |
| F2 | **Execution profile resolver**: global → project → team preset → role → agent → mission → task → turn. Each effective field carries its origin. Rules: an unsupported value is refused, never translated; queued work resolves at dispatch; running work never changes. Default: nothing set, so behaviour is identical to today (A7). | Implemented + unit tests incl. isolation (agent/project overrides don't leak). |
| F3 | **Applied configuration on every run**: run events carry `execution` = `{requested, applied (exact argv tokens), harness_reported, confirmed, state}`. States: requested / applied / confirmed / unsupported / unknown. Today's truthful value is "not set → model default, unconfirmed". | Visible in the run inspector; no fabricated values. |
| F4 | **Command provenance**: `issued_by` = desktop / cli / device:<id>, payload hash in idempotency, explicit `scope` on the API. Prerequisite for mobile and audit. (Today `api.py` records every command as desktop.) | Implemented + tests. |
| F5 | **Supervisor hardening from research**: a transition table enforced at store write (Orca CLI pattern, enforced, unlike there); dispatch fencing with the attempt id in done files (Orca); a lint/test banning process-kill calls outside the owned-cancellation module (Orca). | Implemented + tests. |

## Phase W — daily engineering workflow (parallel with F3–F5)

| ID | Work | Notes |
|---|---|---|
| W1 | **Diff inspector** in Runs & review over the D41 endpoints: file list, coloured hunks, **line-anchored notes** stored in SQLite and sent as one correction (NEEDS_FIX/continue) through the command inbox. | COMPARISON gap #2; Orca "Annotate AI Diff" pattern. |
| W2 | **Principal composer controls**: harness/model/effort/session pill near the composer. Shows effective vs pending, whether the next turn uses it, and whether a new session is needed. Uses F1–F3. Changing effort needs no restart where the manifest says so. | Mandate A6. The current effective effort stays unchanged until the owner chooses (A7). |
| W3 | **Visual feedback v1 (native-first)**: attach existing screenshots; capture only the windows of builds NEXUS launched (native.py lane, PID-tree scoped); annotation canvas (arrows, boxes, numbered notes); structured visual feedback message to the principal with provenance (project, task, app, source revision, capture time); task linking; before/after compare; owner acceptance. | No competitor covers native Windows apps; this is where NEXUS leads. Never claims element inspection from pixels. |
| W4 | **Per-task previews**: supervisor-allocated port blocks (exclusive files, like D40 slots) passed as env; setup/teardown commands with hard timeouts inside the task's Job Object; "Open preview" on loopback; allowlisted commands only. | Boxes/Conductor patterns, implemented locally. |
| W5 | **Team Builder + usage**: role profiles and presets over F2, discovered options only, plus a usage view (requested/observed effort, tokens, duration, cost where the provider reports it; estimates labelled). | Mandate A7, A9. |

## Phase R — NEXUS Mobile (threat model first; `docs/research/mobile/threat-model.md`)

| ID | Work | Approval |
|---|---|---|
| R1 | **Remote gateway** (separate process, loopback only, own route table; never proxies the raw API): pairing via QR one-time secret, per-device keys, signed requests, 15-minute sessions, revocation, kill switch, risk tiers (emergency stop low-friction), audit. | None; local only. |
| R2 | **Mobile PWA** from shared Signal 2 components: projects, Mission Control, conversation, approvals, controls, team, screenshots/annotation (W3), evidence. Tested over loopback and a desktop browser first, labelled as such. | None for local testing. |
| R3 | **Private network**, provider-independent (D59): Tailscale Serve first candidate (never Funnel), FOSS alternatives; grants, HTTPS name. May be qualified on the owner's personal computer. | **Owner**: per host; on the managed workstation only with organisational authorization. |
| R4 | **Web Push** (VAPID, content-free lock screen by default). | Owner: outbound push, preview policy. |
| R5 | Passkey step-up for expenditure/security/destructive actions; full **B12 acceptance** on real iPhone/Android from a separate network. | Owner participation. |
| R6h | **Independent host lifecycle**: qualify locked workstation, desktop closed, IDE closed, client disconnects; document sleep/hibernate/reboot; recovery. | Startup entries and power settings only with owner approval. |

## Phase H — portability and multiple hosts (mandate HOST, D59)

| ID | Work | Notes |
|---|---|---|
| H1 | Data-driven discovery, host identity, host profile (`dcc host discover`) | Done (stage 1) |
| H2 | Desktop: host panel (identity, discovered tools/runtimes, resource policy editor); first-run discovery on a new computer | Next |
| H3 | Multi-host: one app per host origin, host proof, signed responses (stage 1 done, D59 §5); stage 2 asymmetric host identity key + pinning | Stage 2 done (ES256 host key pinned by the phone) |
| H4 | Mobile host list, host switcher, connection status per host | After H3 and R3 |

## Phase G — persistent goals (mandate GOALS, D53)

| ID | Work | Notes |
|---|---|---|
| G1 | Store v4 goal tree + criteria + dependencies; `goal_create/edit/pause/resume/cancel/prioritize` commands; read API; tasks/missions linked | Extends D35/D36; single writer unchanged |
| G2 | Evidence gate: criteria satisfied only by supervisor-verified facts (MERGED + ancestry, allow-listed verify command in a Job Object, artifacts, owner review) | Never a claim; stale when the base moves |
| G3 | Continuation trigger with progress, failure-signature, NEEDS_FIX-cap, cooldown and limit guards; `blocked` with reason | No prompting without progress; no competing loop |
| G4 | Principal workspace Chat / Plan / Goal modes; goal inspector; mobile goal control; completion and blocker notifications | Uses R1/R2 for mobile |
| G5 | Codex adapter with native goals (owner billing authorization required) | Native continuation inside one run only |

## Phase U — universal harnesses and models

| ID | Work | Approval |
|---|---|---|
| U1 | **ACP adapter**: probe `kilo acp` (in-band `session/cancel` could replace process termination for Kilo, D27; Job Object stays the fallback), then opencode/Gemini via ACP. `session/set_config_option` `thought_level` maps to F1. | A short real Kilo session needs owner authorization. |
| U2 | **Local models** (LM Studio, Ollama): discovery (`/api/show`, LM Studio reasoning field), resource-aware scheduling, never silent cloud fallback; qualify real coding behaviour before any "qualified" label. | Local only; no billing. |
| U3 | **Antigravity, Codex, other harnesses**: by manifest. Billing routes need authorization before any use. | Owner per billed route. |
| U4 | **Model/effort qualification workspace**: reproducible tasks; correctness, corrections, time, tokens. No invented rankings. | Owner authorizes each paid benchmark. |
| U5 | **Bionic**: identity to be confirmed by the owner (likely LM Studio's GUI agent app; no headless interface found). | Owner input. |

## Phase V — visual development v2

- **V1 — element facts:**
  - Web/WebView2 content via CDP, only in NEXUS-launched validation builds.
  - Native Windows UI Automation facts within the NEXUS-launched PID tree (non-elevated targets only).
  - Adapt the TasteCode Apache-2.0 annotation probe for web content.
- **V2 — visual regression:** pixelmatch (ISC) or odiff (MIT); baselines tied to source revisions; owner acceptance flow.

## Mission 04 remainder (kept, interleaved)

- **IDE-closed recovery qualification (DCC-08):** the owner procedure is ready.
- **Desktop close/reopen during a run.**
- **Security & reliability review:** independent reviewers plus adversarial tests, folded into F4/F5/R1.
- **Visual pass at 1280×800 and 1920×1080** for every view.
- **Contrast measurement.**
- **The owner's visual acceptance.**

## Rejected or deferred, with reasons (details in COMPARISON.md)

- **Rejected:** hosted relays or plaintext push (privacy, billing); agent-driven nested coordinators (D17);
  `taskkill`-style process control (weaker than Job Objects); unauthenticated local APIs (bb); hosted VMs (Boxes);
  copying GPL/AGPL/EPL code (pattern only).
- **Deferred:** full mobile IDE or remote shell (the mandate excludes it); integrated editor/LSP and terminals (lower
  owner value than diff, visual and preview); voice (later, on the PWA).

## Workers

- **For DeepSeek workers (contract first, non-overlapping write scopes):** W1 UI, the W3 annotation canvas, the R2 PWA
  views, F1 conformance fixtures, documentation.
- **Owned by the principal:** contracts F1–F4, the resolver, the gateway security (R1), threat-model decisions and
  integration.
