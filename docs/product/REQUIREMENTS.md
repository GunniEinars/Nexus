# NEXUS master requirements index

Consolidated from every registered owner mandate ([MANDATES.md](MANDATES.md)). Verbatim sources are in
[`mandates/`](mandates/), and the plan of work is in [`../plan/NEXUS_ROADMAP.md`](../plan/NEXUS_ROADMAP.md).

**Status values** (MOB C4):
- **P** — proposed
- **I** — implemented: code and unit tests
- **S** — synthetically verified: stubs or fixtures
- **Q** — operationally qualified: real providers, devices or apps, recorded in docs/operations/EVIDENCE.md
- **D** — deferred, with a reason

Every status must be traceable to a commit, decision or evidence entry; do not raise one without that.

## Standing constraints (all mandates)

| ID | Constraint | Source |
|---|---|---|
| C1 | No installer, push, publish or distribution until the owner authorizes it | M01–REC |
| C2 | No elevation or admin actions; user-space only (D11). Workstation and network policy changes need owner approval | AGENTS, MOB B9, REC §5 |
| C3 | No new billed route: no Fable (disabled), no Gateway, no paid service, unless authorized | M02, MOB, REC §2 |
| C4 | Privacy guard; no confidential material in the repository or in tool output | AGENTS |
| C5 | Process control only through ownership-verified mechanisms (D33/D34); never terminate unrelated processes | M03, REC §4 |
| C6 | Honesty: no invented numbers or claimed confirmations; requested, applied and confirmed kept distinct | AGENTS D8, MOB A12, REC §3 |
| C7 | Third-party licensing, attribution and provenance recorded; no GPL/AGPL/EPL code copied | RES, REC §1 |
| C8 | Runtime promotion is test-gated; the worktree discipline holds; no history rewrite | M01–M04 |
| C9 | Owner mandates retained verbatim and registered (this index) | REC §7 |
| C10 | Progress reported meaningfully and unprompted during long operations; no repetitive no-change updates | REC §8 |
| C11 | Never design around the current managed workstation: no hardcoded user, organisation, profile paths or installed software; on it, respect organisational policy (no admin bypass, no firewall/VPN change, no unauthorized remote access) | HOST |
| C12 | No automatic synchronization of confidential projects, credentials or source code between hosts | HOST |
| C13 | Commits by NEXUS agents in owner projects are authored "NEXUS (<role>)" with the owner noreply email and carry a `NEXUS-Task: <id>` trailer; owner commits use the owner identity; NEXUS never pushes (D137, D142) | GITID |

## Owner-approved defaults (REC §2)

| ID | Default | Status |
|---|---|---|
| DEF1 | Principal: Claude Code + Claude Opus 5.5, **native Medium** reasoning effort; no automatic escalation; no `--effort` flag passed (D46: `execution` {}) | I (D46); Q pending a real-run record showing no flag |
| DEF2 | Workers: Kilo CLI + direct DeepSeek route + DeepSeek Flash, **native High** (no `--variant`) | I (D46) |
| DEF3 | Fable disabled; adaptive effort allocation available only as an opt-in, off by default | Fable: I (D14). Adaptive allocation: P |

## Requirements

### Operation and runtime (M01–M04)

| ID | Requirement | Status | Evidence / decision |
|---|---|---|---|
| OP1 | Principal-led autonomous development with parallel DeepSeek workers in isolated worktrees | Q | R1–R6 (EVIDENCE) |
| OP2 | Durable authoritative state (SQLite), owner command inbox, idempotent commands | Q | D35–D37, R5 |
| OP3 | Owned cancellation (Job Objects); stall and timeout detection | Q | D34; Mission 03 evidence |
| OP4 | Kilo native/in-band cancellation qualification (owner-approved REC §4) | Q (ACP `session/cancel` 293/425 ms; `session/load` recovery); ACP worker adapter: P (U1) | D48; EVIDENCE 2026-12-05 |
| OP5 | Multi-project: registration, validation, switching, archive (registry only), isolation, global worker cap | Q | D40, D42, R6 |
| OP6 | Recovery with the IDE closed and the desktop closed/reopened (DCC-08) | P (owner procedure ready) | IDE_CLOSED_QUALIFICATION.md |
| OP7 | Runtime snapshots and promotion with a test gate | Q | D16, D30 |
| OP8 | Security and reliability review with independent reviewers and adversarial tests | P | M04 |
| OP9 | Independent host lifecycle: locked workstation, clients closed, reconnect; sleep/reboot documented | P | MOB B10 |

### Desktop product and visual quality (M03UX, M04, VR, REF, BRAND)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| UX1 | Signal 2 design system, premium dark-first app, light theme, reduced motion | I, S | D32, D42 |
| UX2 | Mission Control flagship (active/idle) | I, Q (native screenshots) | D42; screenshots 2026-12-04 |
| UX3 | Live AI team visualization from real events only | I, Q (R6 live capture) | R6 evidence |
| UX4 | Principal workspace: markdown, code copy/highlighting, sessions, interrupt, composer | I | D42 |
| UX5 | Engineering intelligence (Quality), human-readable Activity, categorized Settings, Plan, Run inspector | I | D42 |
| UX6 | Projects onboarding wizard | Q (R6) | D42, R6 |
| UX7 | NEXUS brand: wordmark, symbol, 7-size ICO, splash, About, window title | I, Q (native) | D43 |
| UX8 | Command palette, shortcuts, accessibility, contrast measurement, 1280×800 and 1920×1080 passes | Palette: I. Contrast: S (measured gate, D51). 1280×800 and 1920×1080 passes done for Mission Control, Runs & review, Principal; defects found and fixed (timeline grid, conversation paging) | M04, D51 |
| UX9 | Owner visual acceptance of Signal 2 | P (owner) | VR |

### Execution profiles and reasoning effort (MOB Part A, REC §2–3)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| EP1 | Capability manifests per harness/model with exact tokens; unsupported values refused | I, S | D46 |
| EP2 | Precedence global → project → preset → role → agent → mission → task → turn, with origins | I for global/project/task; P for the rest | D46 |
| EP3 | Per-run record: requested, applied, documented default, confirmed, unknown | I (D46 records; D50 endpoint shows the documented default and last applied) | D46, D50 |
| EP4 | Principal workspace controls: model, effort (incl. Model Default), session, pending vs effective | I (effort + session; model display only), S (vitest), native render verified | D50, commit 231b11f |
| EP5 | Team Builder: per-agent profiles and presets | I partial (W5C a0a0a97: per-role model, effort, capacity and restore-defaults commands with the server outcome followed; S vitest/FakeBridge; presets and per-agent profiles still P) | MOB A7, D62 |
| EP6 | Usage reporting: tokens, duration, cost where reported, estimates labelled | P | MOB A9 |
| EP7 | Real qualification of applied effort (flag reaches the harness; no billing change) | P (needs real runs) | MOB A13 |
| EP8 | Adaptive allocation, opt-in and bounded | P | MOB A8 |
| EP9 | Model and effort benchmarking workspace (no invented results; paid runs authorized individually) | P | MOB A11 |

### Universal integration (UNI via REC §6)

| ID | Requirement | Status |
|---|---|---|
| UN1 | IDE independence: development runs without any IDE session | Q for supervisor/workers (R5/R6 ran from the desktop); the Kilo binary path still lives in the Trae extension folder |
| UN2 | Harness adapters: Claude Code and Kilo (qualified); ACP; OpenCode; Codex; Antigravity | Claude Code/Kilo: Q. Others: P (U1, U3) |
| UN3 | Local inference: LM Studio, Ollama; real coding-agent qualification, not text completion; no silent cloud fallback | I, S (D61: route check, owned Kilo config, no fallback, resource guard). Real run 2026-12-05: route verified, but qwen3 4B on this CPU-only workstation did not hand back in 25 min — NOT qualified (EVIDENCE) |
| UN4 | Bionic: research its external-control interfaces; document the limitation if there is none | P (identity to be confirmed) |
| UN5 | IDE integrations: discover installed editors (Trae, Antigravity, VS Code, Cursor, Windsurf, JetBrains, Visual Studio, custom); open project/worktree/file/diff | P |
| UN6 | Connections workspace: installation, version, authentication, models, readiness, qualification | I partial (W5A 78e3af8, W5B f76735c: discovered harnesses with version/adapter/shims, local runtime reachability/version/models, tools, hardware, rediscover; S vitest/FakeBridge; authentication, readiness and qualification still P); native check 8/8 against the live API with D64 local models and the discovered LM Studio port (EVIDENCE 2026-12-05) |
| UN7 | Hybrid cloud/local teams; resource monitoring (CPU, RAM, GPU/VRAM); model load/unload; resource-aware scheduling; per-project resource policy | P |

### Local models: discovery and qualification (INK)

| ID | Requirement | Status |
|---|---|---|
| LM1 | Dynamic discovery of locally available models through LM Studio, Ollama and future runtimes (no hardcoded model list) | I, S, native check (D64; Connections lists 5 discovered models) |
| LM2 | Per-model facts: variant, quantization, context, tool calling, image input, reasoning configuration, resource use; shared files between Bionic and LM Studio; no duplicate downloads | I (discovery facts + memory estimate; Inkling: Q4_K_M 17.5 GB, sha256 matches HF, one shared file for Bionic and LM Studio); measured CPU/RAM under load: P (qualification) |
| LM3 | Controlled qualification in a scratch project: repository investigation, file modification, tool execution, test execution, correction, cancellation, handback; comparison with Qwen3 4B | Harness I (qualify_local_model.py); Qwen3 4B not qualified (D61); Inkling run waiting for owner idle + RAM (watcher) |
| LM4 | Qualified models selectable in Connections and Team Builder; never interrupt the owner's Bionic use or unload a model in use; no silent cloud fallback | I, native check: discovered models with qualification in Connections and suggested in Team Builder; LM Studio gate never cold-loads; harness uses its own instance and yields to the owner |
| LM5 | Inkling 2 Mini (thinkingmachines/Inkling-2-Mini) as a qualification candidate, repository authenticity verified (POL2) | Superseded by LAI §1: the owner deleted the model as too resource-intensive for this workstation (not a coding failure; research and compatibility evidence retained; do not re-download here) |

### Scalable local AI (LAI; supersedes INK's pending qualification)

Committed product position (LAI §15): powerful local AI is a committed NEXUS capability. Local model performance on
this workstation is not a release gate; this workstation is cloud-first; stronger hosts may run hybrid or fully local
teams; hardware limits never become product restrictions.

| ID | Requirement | Status |
|---|---|---|
| LA1 | Verify the installed LM Studio version and capabilities; cancel the Inkling watcher and verify no processes remain | Done (D65: LM Studio 0.4.30, Bionic 1.2.5, CPU llama.cpp engine selected; watcher had ended, no processes remain) |
| LA2 | Runtimes distinct from harnesses: LM Studio, Ollama, direct llama.cpp, Bionic (only where an external agent-control interface exists), future runtimes; harness research (Kilo plus lighter alternatives where justified) | I partial (D65/D68: llamacpp provider, runtime vs harness separation, lean Kilo agent; Bionic: no external agent-control interface documented; Pi as the one alternative harness, deferred) |
| LA3 | Hardware discovery: CPU identity and capabilities, RAM total and available, GPUs, VRAM total and available, supported backends (CPU, CUDA, ROCm/Vulkan as verified), loaded models, concurrency, utilisation where observable; never claim an unverified backend | I (D65: CPU identity/features, RAM, registry GPU memory, nvidia-smi when present, installed backends labelled unverified); physical cores and live utilisation: partial |
| LA4 | Host-specific resource policies; no product-wide one-local-worker constant; conservative here, qualified concurrency on stronger hosts; responsiveness protection | I (D65: host.json max_concurrent overrides local_max_workers; conservative default) |
| LA5 | Model states: installed, available, loadable, runtime-compatible, tool-compatible, resource-constrained, untested, qualification failed, qualified; qualification keyed by model + quantization + runtime + harness + execution profile + host; a resource-constrained model is never globally rejected | I (D65: state flags + qualification keyed by quantization/runtime/harness/profile/host) |
| LA6 | Optional: limited research, one authorized download (≈7 GB or less), and a bounded real qualification of one promising CPU-friendly coding model (load time, prompt and generation speed, memory, tool reliability, completion time, responsiveness); conclude honestly | Concluded (D69): Qwen3.5-4B candidate with standard Kilo (coding + cancellation PASS, correction incomplete); lean agent opt-in; no further benchmarking here |
| LA7 | Root-cause the previous Qwen3 4B result (model, tools, harness, runtime, context, resources, timeout, configuration or infrastructure) and improve the architecture accordingly | Done (D65: infrastructure — Kilo 5-min request timeout vs CPU prefill of a 21k-token prompt; fixed; reclassified resource_constrained) |
| LA8 | Cloud-first, hybrid and local-first team configurations with per-agent execution profiles; the principal need not stay Claude once another harness and model are qualified; the default stays Claude + DeepSeek; no brand hardcoded | Design done (D67, TEAM_CONFIGURATIONS.md); non-Claude principal via U1: P |
| LA9 | Local inference ownership and safety: explicit ownership, no interference with owner sessions, no unauthorized unload or duplicate load, reliable cleanup, endpoint discovery, safe cancellation, network boundaries, no cloud fallback, visible reasons; a waiting qualification never blocks other work | I partial (D64 safeguards) |
| LA10 | Operational qualification audit: which requirements are complete and which still need operational evidence (Mission 04, R6, Trae closed, supervisor and API recovery, isolation, attribution, multi-agent operation, security review, portability) | Done (docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md; evidence gaps listed) |
| LA11 | Visual checkpoint: native screenshots of Mission Control, Principal Chat/Plan/Goal, Connections, Team Builder, Visual feedback, Quality, Projects, Settings, mobile; active and idle states | P |
| LA12 | Supervisor-enforced Plan approval (no task additions or dispatch before approval) | I, S (D66: plan holds; tasks held; principal cannot release; owner approve plan:<id>); real end-to-end run: P |
| LA13 | Lightweight coding harness research (Pi and other open-source harnesses): source architecture, loop, tool schemas, prompt construction, context management, model compatibility, permissions, cancellation, Windows; value across modest and powerful hosts; not release-blocking; existing Kilo/Claude Code not replaced unnecessarily (LQC) | Research done (D71: source study of Pi + mini-swe-agent); adapter deferred; one bounded Pi probe pending the owner's approval to install pinned third-party software |

### Security acceptance gates (SEC; D72; docs/security/)

Mandatory product acceptance gates (SEC §13). No production-readiness claim while a Critical finding is open. A security-sensitive capability may be implemented without being security-qualified.

| ID | Gate | Status |
|---|---|---|
| SG1 | Owner authority: agents cannot approve plans, release owner-only holds, change billing/security policy, enable remote access, pair or revoke devices, or impersonate the owner | Restricted workers only: workers cannot reach owner authority (labels D75, broker D76; no owner-only verbs). Medium principal cooperative (Option B); N1 open against Medium agents |
| SG2 | Provider and billing authorization deny-by-default at every execution boundary | Implemented and tested at dispatch, launch, activation (D72-e, T3); owner config protected from Low (D75); Medium agents can edit owner config |
| SG3 | Protected supervisor state not modifiable by agents | Restricted workers only (D75 live, Low probe 22/22 denied); open against Medium agents |
| SG4 | Remote access security (gateway, pairing, device keys, replay, sessions) | Implemented and tested: G6a–g, G7, D84 (G6f, G6h API); mobile operational re-qualification pending; desktop G6h UI pending (T9) |
| SG5 | Worker isolation: preventive filesystem scope plus independent verification | Qualified for restricted workers (real Q2–Q6): Low clones, safe integration, broker, untrusted execution at Low (D81); detection only in Mode 0 |
| SG6 | Endpoint and input validation (loopback URLs, sizes, malformed input) | Implemented and tested for G8, G6a, G10c, D84 inputs; full T4 audit pending |
| SG7 | Adversarial regression and operational security qualification | Substantial OS-level adversarial suites and real runs (re-review package §2); continuing |
| SG8 | Independent re-review of every original finding | Re-review package prepared (docs/acceptance/SECURITY_REREVIEW_PACKAGE_2026-12-06.md); independent review not yet performed |
| SD1 | Security profile naming and enforcement: Mode 0, restricted workers with a trusted Medium principal, Mode 1 (fully restricted), Mode 2 (hardened); a requested profile is never silently downgraded (SECDEC §1) | Done (D78): mode0, restricted-workers, mode1/mode2 refused when unavailable; tests |
| SD2 | Principal broker operations (task registration, task-state operations, safe integration) and execution of agent-written code, tests and builds at Low (SECDEC §1, §6) | Implemented and tested: principal broker operations (D82), verification at Low (D81, enforced), sandbox (D81, cooperative) |
| SD3 | The Medium-principal limitation is documented; N1 stays open against Medium agents until an enforceable boundary exists (SECDEC §1) | Done: THREAT_MODEL §6a, D78, re-review package |
| SD4 | Future principal isolation research: separate identities, virtualization, isolated and brokered credentials, network control (SECDEC §2, §4) | Research recorded (Mode 2 target); no host provisioning here |
| SD5 | Agent Git for Windows copy: authenticity, version, licence, integrity, protected shared destination, host-independent discovery, update procedure; msys namespace guard kept (SECDEC §3) | Done and qualified (D79): verified copy, protected, per-launch check, update/prune |
| SD6 | N6 process-escape prevention research; cancellation, emergency stop and recovery qualified on the supported process architectures (SECDEC §5) | Done (D80) and qualified via supervisor cancellation in both profiles; dedicated runtime prevents the packaged escape (D83); residuals documented |
| SD7 | Runtime service independence: API and supervisors survive the end of the development session; application-owned startup, discovery, health, restart, recovery (SECDEC §7) | Simulation qualified; desktop-owned API lifecycle integrated (T8B); real session-end survival not yet observed |
| SD8 | Re-review package: every finding with classification, remediation, commits, unit and operational evidence, limitations and applicable profiles (SECDEC §8) | Prepared (2026-12-06); awaiting independent review |
| SD9 | N6 ownership: job-member handle pinning, notifications registered before execution, periodic discovery backstop, validated escapee tracking, safe termination and handle cleanup; qualified on the reproduced scenarios incl. an exited launcher; unrelated processes untouched (N6R §1) | Done (D80); qualified incl. exited launcher and supervisor cancellation |
| SD10 | Dedicated non-packaged Python runtime: research and recommend exact runtime, version, source and approach (official, portable, uv-managed) before any installation authorization (N6R §2) | Done: research recommended CPython 3.14.10 official zip; authorized by the owner (PYRT) |
| SD11 | Dedicated runtime provisioned with verified provenance (manifest SHA-256 at download time, Sigstore, publisher signatures, dependency hashes, extracted binary integrity), protected, discoverable, with licence, integrity, dependency and qualification records and update/rollback (PYRT §1, §3) | Done (D83): provenance verified (release page, Sigstore, catalogue, signatures, PyPI hashes); protected; records; update/rollback |
| SD12 | Runtime qualified before adoption: Medium/Low execution, job membership, nested ownership, cancellation, emergency stop, recovery, restricted workers, tests, broker, protection, discovery; N6 scenarios reproduced; adoption with tested rollback (PYRT §2) | Qualified (D83): Medium/Low, 16/16 in-job scenarios, protection, compatibility 549/550, broker, real Q6; adopted via agent_python with tested rollback |
| SD13 | dlltool.exe Rust toolchain limitation researched; any further installation reported before proceeding (PYRT §5) | Resolved without installation: existing MSYS2 binutils on PATH for test builds; cargo test 4/4 |
| SD14 | Persistent evidence-based development mission executed through NEXUS's own durable supervisor, principal, Goals and workers; continuation independent of the development conversation verified with evidence; honest limitation reporting (PERSIST) | Qualified: R1–R3 and R6 continued through dcc-auto's supervisor, principal activations, workers and goals after the development turn ended (EVIDENCE 2026-12-06; R6A merged and R6B–R6D progressed after 16:43 without the conversation). Guarded goal continuation itself is still to be exercised (SD21) |
| SD15 | Terminal dependencies conpty 0.7.0, @xterm/xterm 6.0.0, @xterm/addon-fit 0.11.0 verified (origin, identity, licence, integrity, compatibility, dependency tree) and installed pinned, project-local, with lockfiles; no global install (APPR4 §1) | Done (`1e9f4a9`; docs/security/SUPPLY_CHAIN_TERMINAL_2026-12-06.md) |
| SD16 | Integrated terminal for owner, principal and worker workflows preserving process ownership, security profiles, restricted workers, attribution, cancellation, emergency stop, recovery, resources, host independence; no Medium escalation by agents; interactive sessions distinct from captured output; escape/clipboard/sensitive/excessive-output/attachment controls investigated; real native qualification (APPR4 §1) | Partial: backend natively qualified (ConPTY 14/14, Low sandbox tests); front end R4A integrated; desktop end-to-end run open |
| SD17 | Antigravity CLI `agy` 1.5.25 verified (publisher, source, version, integrity, licence, Windows, auth, billing, headless, output, sessions, cancellation, profiles) and installed user-local without PATH/system changes; auth prepared for the owner; only personal OAuth and included entitlements; refuse when entitlements are exhausted or unverifiable; no inference before the route is established (APPR4 §2) | Partial: verified and installed user-local; adapter R4E queued; owner login prepared; no inference |
| SD18 | Codex adapter implementation and qualification without owner authentication; precise owner login instructions; ChatGPT entitlements only, no OpenAI API route or paid fallback (APPR4 §3) | Partial: adapter R4D running; Codex installation needs an owner decision; login instructions prepared |
| SD19 | Persistent mission R4 through supervisor, principal, Goals and DeepSeek workers with non-overlapping write scopes; durable task and goal records before reporting active (APPR4 §4) | Active: G-R4-engineering and G-R5-correctness with durable tasks R4A–R4H and R5A–R5B on dcc-auto; R4A merged |
| SD20 | Intermittent crash-recovery failure investigated to root cause with regression evidence, or residual risk documented as an explicit open acceptance item; no timeout inflation (APPR4 §5) | Done: root cause (empty state.lock after a kill) established from diagnostics, fixed for all exclusive files (D91), regression test fails on old code; 20/20 load runs and promotion 4137eadbe8c7 green; kept under observation |
| SD21 | Guarded goal continuation qualified in a controlled mission (activates when eligible, completed goals do not restart, blocked goals do not loop, stop/pause effective, no duplicate principals, limits enforced); evidence-gated integration and promotion architecture researched; no unrestricted automatic deployment (APPR4 §6) | Qualified (mechanism): controlled run on nexus-r6-units (activation, completion without restart, blocking after the no-progress limit, pause suppression, resume, no duplicate principals, routes); promotion-architecture part is research only |
| SD22 | Visual acceptance index for the active and idle sets (file, section, state, workflow, known defects, outstanding functionality); sets preserved (APPR4 §7) | Done: docs/acceptance/VISUAL_ACCEPTANCE_INDEX_2026-12-06.md (42 screenshots, 14 defects to decide) |
| SD23 | Antigravity dispatched through NEXUS on the included Starter Quota only (no upgrade, credits, Gemini API, Cloud billing, ADC or paid fallback; useG1Credits:false; stop at exhaustion; refuse when unverifiable); auth independent of the desktop app; bounded real qualification (AUTH8 §1) | Qualified for bounded mode0 dispatch: gate refusal and pass on real runs, merged deliverable, quota 100->76%; Low dispatch, resume and cancellation not yet exercised; dcc-auto authorization withdrawn after qualification |
| SD24 | Codex CLI 0.174.0 standalone exe verified (publisher, source, version, integrity, signatures, licence, Windows, auth, output, sessions, cancellation, profiles) and installed user-local without npm/PATH/registry changes; owner notified with login steps; ChatGPT entitlements only; independent of any desktop app (AUTH8 §2) | Done: installed and verified (docs/security/SUPPLY_CHAIN_CODEX_2026-12-06.md); owner notified with login steps; awaiting the owner's login |
| SD25 | Connections shows per harness: identity, version, install and auth status, billing route, models, quota and reset, reasoning profiles, security-profile compatibility, qualification status, owner actions, never fabricated; Team Builder permits only compatible and authorized combinations (AUTH8 §3) | Implemented: measured harness status in host discovery (Low, no inference, no account e-mail); Connections per-harness detail (R8E) and Team Builder gating (R8F) merged and integrated; native run pending |
| SD26 | Integration backlog closed: dcc-auto deliverables reviewed, integrated into canonical, promoted and connected to the real application; the gap kept small (AUTH8 §4) | Active: canonical integrated through 5289b76 (R4I-R8F, AGQ2), dcc-auto synced both ways (db84584), runtime 402b92d2972d promoted |
| SD27 | R8 integration and qualification mission: harness dispatch (ACP, agy, Codex, Pi readiness), workspace wiring and native qualification, goals, desktop native qualification; evidence per qualified row (AUTH8 §5, §7) | Active |
| SD28 | Refreshed consolidated visual acceptance package (all listed sections, active and idle states, corrected and outstanding defects) (AUTH8 §8) | Open |
| SD29 | Silent background execution (permanent): no visible console window or focus theft from any NEXUS-managed process; lifecycle and security controls preserved; output inside NEXUS; native qualification with a real multi-agent mission (SILENT) | Open |
| SD30 | Codex under the NEXUS restricted architecture researched from authoritative sources (Low integrity, writable dirs, ChatGPT credential exposure, sessions, helpers, child ownership, FS, commands, cancellation, network, billing); Windows sandbox setup requirements identified without running it; no Medium danger-full-access; CXQ1 HOLD; explicit status levels; never silently downgrade a profile (CODEXSEC) | Partial: Medium danger-full-access refused in code (D97, test); research done (docs/research/codex-restricted-execution.md: MXC no-admin backend eligible on this host, unverified; split Low executor experimental; elevated setup requirements identified); credential-folder exposure G21 disclosed; CXQ1 HOLD pending owner authorization |
| SD31 | G21: harness credential folders protected from Low readers by a tested, reversible procedure that preserves every authorized harness route (MXCOMNI §1) | Pending |
| SD32 | Bounded Codex MXC qualification: availability test, confinement tests with synthetic secrets, one CXQ1; stop when incompatible; adapter preserved (MXCOMNI §1) | Pending |
| SD33 | Runtime independence: NEXUS services on the verified dedicated Python, no incidental Store Python/PATH alias dependency; health monitoring and bounded automatic recovery preserving owner stops, pause, emergency stop, adoption and profiles; qualified on a real unexpected termination; silent (MXCOMNI §2) | Pending |
| SD34 | OmniRoute and free-provider research: authenticity, licence, architecture, capabilities verified against source, provider shortlist with terms, fail-closed free-only design, security review, Connections/Team Builder design, smallest integration recommendation, bounded qualification proposal; no install, accounts, inference or downloads (MXCOMNI §3–§10) | Pending |
| SD35 | Lifecycle monitor distinguishes unexpected termination, owner stop, pause, emergency stop, controlled restart, runtime upgrade and unrecoverable start failure; bounded backoff with visible failure; no competing supervisors; qualified on supervisor and API termination during active work with no duplicate execution or lost work; independent of an Opus conversation (CONSOL §6) | Pending |
| SD36 | Conversation checkpoints wired end to end: per-harness session/transcript discovery (supported/partial/unsupported), store, supervisor, commands, native UI, owner-visible history (CONSOL §30) | Pending |
| SD37 | Network interruption and resumption resilience: preserve durable state; distinguish no-internet, provider outage, auth failure, quota exhaustion and suspended sessions; bounded retries; no wasted principal activations; no unauthorized fallback; safe recovery on reconnection and resume (MORN §3–§5) | Pending |
| SD38 | Pre-integration scope gate: an out-of-scope change cannot be merged through the normal integration path without the owner's acceptance; regression test (MORN §6) | Pending |
| SD39 | Infrastructure circuit breaker: repeated principal activations failing on the same infrastructure cause end in a blocked condition, not cap exhaustion (MORN §12) | Pending |
| SD40 | Owner-configurable principal activation allowance: view allowance, consumed, remaining, reset time and timezone, history with reasons and infrastructure failures; temporary and permanent changes; pause; mobile considered (ACT100 §2) | Pending |
| SD41 | Native operational settings (permanent design rule): global defaults and project overrides, temporary and permanent, for activation limits, concurrency, models, reasoning levels, provider permissions, quota reserves, execution profiles, retry and recovery policies, autonomous permissions; mobile where relevant; validated, persisted, audited, applied without restarts; Settings/Projects audit and gap closure (SETUI) | Pending: audit first |
| SD42 | Permanent test isolation: automated tests cannot reach live data roots, databases, scheduler state, slots, supervisor state, process records, live API, real credentials or live worktrees; regression with negative controls (GROQ §7) | Partial: D110 fixture |
| SD43 | Integration and promotion evidence bound to the exact candidate tree; a gate invalidated by candidate changes during the run (GROQ §8) | Pending |
| SD44 | Privacy-guard precision fix: the heavy-lane false positive resolved with prohibited behaviour still detected (GROQ §9) | Pending |
| SD45 | NEXUS free-only request guard for direct providers and gateways (GROQ §14) | Pending |
| SD46 | Universal provider usage policy: modes, billing mechanisms, limits from authoritative sources, optional budgets with disclosed estimate limits, owner-only audited switching in Connections, Settings and mobile, DeepSeek behaviour preserved (BILLMODES) | Pending |
| SD47 | Principal-led end-to-end delivery (LEAD): a live, prioritized build plan driven through NEXUS missions and DeepSeek workers, principal review and integration, evidence for every result | Active |
| SD48 | In-app credential entry and storage for every service key NEXUS uses (owner-only, never in commands/logs/events, DPAPI store) (APPCTL) | Active |
| SD49 | In-app service lifecycle on any installation: keeper, API, supervisors, start at sign-in — start/stop/status/enable from Settings, paths derived from the installation (APPCTL) | Active |
| SD50 | Self-sufficient first run on any computer: guided setup (runtime, data root, tools discovery and linking, keys, projects, services, sign-in start) with no terminal and no machine-specific paths (PORTABLE) | Active |
| SD51 | Phone pairing and sync with the desktop as a user flow: install, pair, sync, with a network path the user chooses (PORTABLE; R3–R5) | Active |
| RX5 (tracked separately) | Groq direct connection and OmniRoute gateway trial (GROQ §10-§17) | Preparing |
| RX4 (research, tracked separately) | OmniRoute controlled trial preparation: release verification, STRICT_ZERO_COST boundaries, OpenRouter and Groq eligibility, configuration and bounded qualification proposal (MORN §14–§18) | Pending |
| RX1 (research, tracked separately) | OmniRoute upstream, free providers and integration architecture (CONSOL §8–§16, assignments A–C) | Running: R12A |
| RX2 (research, tracked separately) | 100x Engineer Skill: verification ledgers, evidence invalidation and requalification, mutation/invariant testing, independent review (CONSOL §19–§22, assignment D) | Pending |
| RX3 (research, tracked separately) | 100X Parallel, 100x Orchestrator, 100xPrompt: orchestration, roles, workflows, agent messaging and UX compared with NEXUS (CONSOL §17–§18, §23–§28, assignment E) | Pending |

### Integrated engineering workspace (RES §4, REC §6)

| ID | Requirement | Status |
|---|---|---|
| WS1 | Inline git diffs per task/turn with line-level review comments sent as corrections | I, S, native render verified at 1920×1080 incl. integrated tasks (D55; screenshots 2026-12-05) |
| WS1a | W1-A: `TaskDiff` type, `Bridge.taskDiff` (Tauri + Fake), pure never-throwing unified-diff parser with line numbers | I, S (merged) |
| WS1b | W1-B: review-note model and one deterministic, length-capped Markdown message for the principal | I, S (merged) |
| WS1c | W1-C: DiffView (Signal 2 tokens, untrusted patch as text only), inline notes, single owner_message send; RunInspector Changes tab | I, S (merged) |
| WS2 | Native application screenshot capture (NEXUS-launched windows only), attach, annotate, send to the principal, link to the task, before/after, acceptance | Q: backend D58 (native 7/7) and UI (delegated W3) qualified natively end to end against the real dcc-auto supervisor 2026-12-05 (9/9, EVIDENCE); import of external screenshots P; owner visual acceptance P |
| WS3 | Visual regression qualification | P (V2) |
| WS4 | Application previews (per-task ports, setup/teardown) | P (W4) |
| WS5 | Integrated terminal; file/worktree inspection; conversation checkpoints | P |
| WS6 | Element inspection: web via CDP, native via UI Automation within the PID tree; never claimed from pixels alone | P (V1) |

### NEXUS Mobile (MOB Part B, REC §5)

| ID | Requirement | Status |
|---|---|---|
| MB1 | Command provenance, device identity, idempotency with payload hash, replay protection | I (issuer bound to the command id; exact payload equality; D49). Device keys and replay window: I, Q (D52 R1: per-device DPAPI keys, signed requests, nonce/clock replay protection; real-supervisor 17/17) |
| MB2 | Remote gateway (loopback, own route table, never the raw API), pairing, device auth, revocation, risk tiers, audit | Q (local loopback against the real supervisor: 14/14, then 17/17 with host proof, signed responses and the pinned ES256 host key, EVIDENCE 2026-12-05); network path: P (owner; may run on the personal computer) |
| MB3 | Mobile PWA: projects, Mission Control, conversation, missions, approvals, controls, team, effort controls, evidence, screenshots and annotation | I, S (R2 merged: 334 desktop tests); rendered on real devices: P (needs R3) |
| MB4 | Private network path, push notifications, passkey step-up | P (R3–R5; owner/workstation approvals listed in MANDATES) |
| MB5 | B12 end-to-end acceptance on real devices from a separate network | P |

### Portability and multiple hosts (HOST)

| ID | Requirement | Status |
|---|---|---|
| HO1 | Portable Windows application: configurable hosts, project locations, harnesses, model providers, local runtimes, authentication, resource policies, mobile networking, security policies | I partial (D59: audit done, discovery and host resource policy data-driven); desktop configuration UI P (H2) |
| HO2 | Environment discovery and configuration on another Windows computer (no workstation-specific paths or software assumed) | I, S (`dcc host discover`; 393 tests); verified on a second computer: P |
| HO3 | Network-provider independence for NEXUS Mobile (Tailscale Personal first candidate, subject to verified eligibility; FOSS alternatives kept) | I by design (gateway = loopback port + Host allow-list, D56/D59) |
| HO4 | Multi-host architecture path: host identity, discovery, pairing, selection, device authorization, project and credential isolation, host-specific models and resource policies, connection status | Design decided (D59 §5); stage 1 I, S: per-host app install identity, host proof at pairing, signed responses verified by the phone (gateway 11 tests, mobile 78); stage 2 identity key I, S (ES256 via Windows CNG, pinned by the phone, changed identity refused; cross-language vector); real-device P |
| HO5 | Full remote mobile qualification may run on the owner's personal computer; local mobile work continues on this workstation | P |

### Persistent goals (GOALS)

| ID | Requirement | Status |
|---|---|---|
| GL1 | Research Codex Goals mode (lifecycle, persistent objective, continuation, budget, completion verification, interruption) and its programmatic interfaces | Done (docs/research/goals/codex-goals.md, openai/codex@97df242) |
| GL2 | Harness-independent NEXUS Goals extending the existing supervisor, scheduler and mission/task lifecycle — no second orchestrator | I, S (D53 G1–G3, G2b; promoted in runtime 957980dbce25) |
| GL3 | Goal hierarchy (project objective → principal mission goal → worker goal → task objective) with outcome, measurable acceptance criteria, evidence, scope, constraints, dependencies, limits, iteration policy, completion and blocked-stop conditions, responsible agent, durable state | P |
| GL4 | Safe event-driven continuation: no prompting without evidence of progress; detect repeated failures, circular attempts, inactivity, exhausted budgets, blockers; no duplicate or competing continuation | I, S (G3, opt-in): idle-only, cooldown, limits, no-progress block, one activation per continuation. Failure-signature and NEEDS_FIX-cap guards: P |
| GL5 | Completion only on objective evidence (tests, artifacts, review, integration), never on an agent's claim | I, S: MERGED+ancestry, artifacts, owner review, verify_command (G2b: owner allow-list, owned Job Object, timeout, cancel, head-moved invalidation) |
| GL6 | Owner controls: Chat/Plan/Goal modes in the Principal workspace; create, inspect, edit, prioritize, pause, resume, cancel, completion review, progress evidence, budgets, blockers; desktop and mobile; notifications | Contract I (D60: plan mode, goal types, Bridge.goals); UI merged on dcc-auto 2026-12-05 via mission G4 (G4A model 97b5388, G4B inspector/form fb08ad6, G4C modes/Approve plan/Goals panel/notifications 442c2b1, G4D mobile goals c248b05); unit/FakeBridge-tested only; budgets not surfaced in the UI |
| GL7 | Goals survive session renewal, compaction, client closure and runtime recovery; linked to, but distinct from, enduring mandates | P |
| GL8 | Goals never raise reasoning effort, change provider or authorize expenditure (REC §2 defaults hold) | I (no goal code touches execution profiles; remote create/edit/cancel restricted) |
| GL9 | Native Codex Goals via a qualified Codex adapter, with clear ownership between native and NEXUS continuation | P (depends on U3 and billing authorization) |

### Research (RES, REC §6)

| ID | Requirement | Status |
|---|---|---|
| RS1 | Source-level research on T3 Code, Orca, Orca CLI, atrium, Moshi, Boxes.dev, bb, TasteCode, Conductor | Done (docs/research/competitive/) |
| RS2 | Comparison matrix and recommendations | Draft (docs/research/COMPARISON.md) |
| RS3 | Execution-capability matrix | Done (docs/research/execution-profiles/) |
| RS4 | Mobile architecture and threat model | Done (docs/research/mobile/) |
