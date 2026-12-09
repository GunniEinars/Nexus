# Current state (2026-12-05 late evening, security checkpoint 2)

> **2026-12-09:** live runtime moves to `c26f096` (D151–D154) on promotion; workers at Low by default (D150); status in `docs/status/STATUS_AUDIT_2026-12-09.md`; plan in `docs/plan/READY_PLAN.md`.


- **Runtime:** `a56b10732e8d` (507 passed during promotion). The supervisors and the local API run on it. The API now
  runs detached from the promoted runtime (port 51800, health reports `stale: false`).
- **Security (D72–D77):**
  - live state labels applied (D75): a Low probe was denied on all 22 targets;
  - capability broker for Low workers (D76), qualified in a real run (Q4);
  - mode1-preview workers at Low, qualified with real Kilo/DeepSeek workers (Q2–Q4);
  - safe integration; msys guard (N5);
  - N6 (Store-Python escapes owned jobs) fixed by the descendant sweep.
  - Mode 0 is the default.
  - **Open:** N1 against Medium agents and the principal; principal verbs in the broker; principal at Low (owner
    decision); credential exposure between Low agents; the re-review.
- **Delegated:** T6 and T7 integrated (gateway, API and mobile hardening; re-pair notice; API runtime indicator;
  stale-API warning).
- **Tests:** pytest 512, vitest 604 (+1 skipped), tsc clean.

---

# Current state (2026-12-05 evening, security checkpoint — owner mandates SEC/ISO)

- **Runtime:** promoted `d52abf28beaf` (482 passed during promotion). The dcc-auto and nexus-r6-units supervisors
  and the local API run on it. The gateway is disabled.
- **Security profile:** Mode 0 (cooperative) is the default and unchanged. Records:
  - `docs/security/THREAT_MODEL.md` (enforced vs cooperative);
  - `FINDINGS_REGISTER.md` (G1–G20, N1–N5);
  - `CAPABILITY_BROKER.md` (T2 design);
  - `SAFE_INTEGRATION.md`;
  - D72–D74.
- **Done this checkpoint:**
  - T3 provider authorization on every attempt and at principal activation.
  - T6 gateway, API and mobile hardening (G6b–d, G7, G10a, G10d), delegated to DeepSeek workers, principal-reviewed
    and integrated.
  - `lowil` (Low spawn, labels, msys guard N5).
  - `safeint` (fetch through a Low `upload-pack`, object inspection, hardened merge).
  - **mode1-preview** (D74): workers at Low in their own clone, qualified with a real Kilo/DeepSeek worker
    (EVIDENCE.md).
- **Open (no production-readiness claim):**
  - Critical N1: the API token is readable by agents.
  - G1/G2 state and pairing remain cooperative until state is labelled (needs a migration and recovery procedure).
  - Broker T2 implementation.
  - Principal at Low: Claude Code with `CLAUDE_CONFIG_DIR` plus an agent-only Git copy.
  - Independent re-review.
- **Tests:** pytest 487, vitest 593 (+1 skipped).

---

# Current state (2026-12-05, NEXUS checkpoint)

- **Product:** NEXUS (internal name DCC). The native desktop app (Signal 2, NEXUS brand) has these sections:
  - Mission Control, Principal (Chat / Plan / Goal modes, goals panel), Team, Activity;
  - Plan, Runs & review (integrated diff inspector), Visual feedback (W3), Quality;
  - Projects, Connections, Team Builder, Settings.
- **Runtime:** promoted `7d4ee7d95e52`. The dcc-auto supervisor and the local API run on it. Since 2026-12-05 the
  deploy procedure restarts the API too (CLAUDE.md).
- **Store:** schema v4 (goals). Owner command inbox with issuer provenance. Evidence-gated goals (merge + ancestry,
  artifacts, verify commands in owned Job Objects, owner review), with guarded continuation (off by default).
- **Execution:** owner defaults are principal Opus 5.5 Model default (Medium) and worker DeepSeek Flash Model default
  (High). Fable is disabled and there is no automatic escalation. Team Builder changes models only on authorized
  routes (D62).
- **Visual feedback (D58):** PID-tree-scoped native capture, annotation, structured feedback to the principal and
  review. Qualified natively end to end against the real supervisor (9/9).
- **Mobile (D52/D59/D63):**
  - loopback gateway, signed device requests, one app per host origin;
  - host proof and an ES256 host key pinned by the phone; signed responses;
  - rate limiting and clock skew never drop a pairing.
  - Qualified 17/17 against the real supervisor on loopback. A real phone over a private network is open (owner;
    may run on the personal computer).
- **Portability (D59):** data-driven tool discovery, host identity and profile (`dcc host discover`), and nothing
  workstation-specific in product code.
- **Local models (D61/D64):**
  - discovered dynamically (LM Studio, Ollama);
  - the route check uses the discovered LM Studio port; no cloud fallback; never cold-loads; per-host qualification
    records.
  - Qwen3 4B is not qualified on this CPU-only workstation. The Inkling 2 Mini qualification is waiting for the
    owner's Bionic session to end and for free RAM (watcher).
- **Tests:** pytest 407, vitest 529+ (V01 token and contrast gates), tsc clean, cargo check clean.
- **Delegated missions completed on dcc-auto and merged:** W1, R2, W3, G4, W5.

---

# Current state (2026-12-04, Mission 03 checkpoint)

- **Product milestone reached:** from the native DCC app the owner converses with the real principal
  (`claude-opus-5-5`, exact session continuation), starts a development mission, watches real DeepSeek workers,
  pauses/resumes, answers principal decisions, and the team develops DCC itself (R5).
- **State:** schema v3; SQLite is the scheduling authority (tasks.json = export); durable owner-command inbox;
  owner-message delivery states; re-derivation with supersession links (D35–D39).
- **Process ownership:** worker runs in owned job objects; real cancellation qualified; wall-clock and stall limits.
- **Runtime:** promoted `3d5eb05c793b`; `dcc-auto` supervisor started on it; desktop app built at `3d5eb05`.
- **Tests:** pytest 343, vitest 132 (incl. V01 token gate), tsc clean.
- **Open:** IDE-closed qualification (owner procedure), command palette, per-task cancel in the UI, agent-inspector
  diffs/files, test receipts (`test.result` producers), fixed visual gates in the matrix, budget enforcement.
- History of earlier checkpoints follows.

---

# Current state (2026-12-04, end of Mission 02 session)

## Operational now (verified with real providers unless marked)

- **Runtime:** promoted snapshot `84d7c61ed1eb` (commit `84d7c61`, gate 331 passed); stable launcher
  `%USERPROFILE%\.dcc\bin\dcc.py`. Project `dcc-auto` (integration clone) supervisor running on it, idle.
- **Autonomous self-development:** R3 and R4 — a headless Opus principal received missions as durable owner
  instructions, planned, dispatched DeepSeek workers with enforced write scopes, rejected deficient work, sent
  corrections into the same worker sessions, merged, and did its own engineering (EVIDENCE).
- **DCC-01:** event contract v1 (+`tool.progress`), per-project SQLite event store, ingestion of real Kilo and
  Claude logs with observed model/session attribution (D20–D22, D29).
- **Safety gates:** write-scope overlap, auth route before and after launch, launch-environment repair, principal
  role guard, recursion guard (D17, D21, D25, D26).
- **Cancellation:** Claude principal in-band interrupt (verified + implemented); Kilo worker cancellation recorded
  as unresolved (no supported mechanism in 7.8.40; owner decision) (D27).
- **DCC-06:** read-only local API v1 and a Tauri 2 desktop app (Dashboard, Plan, Runs, Activity, health bar) over
  real state; smoke-tested three times via `native.py` (EVIDENCE).
- **Tests:** 331 Python (stubs only), 53 frontend (vitest); 6/6 loaded parallel runs passed at `84d7c61`.

## Known limitations / open items

- Phase A authority: `tasks.json` still authoritative for scheduling (Phase B open). Historical events are not
  re-derived when normalizers improve (40 old `tool_progress` lines stay `provider.unknown`).
- No owner controls in the UI yet (DCC-07); no owner chat; IDE-closed operation **not demonstrated** (the
  supervisor is detached from any terminal, but no run was done with Trae closed).
- Kilo cancellation blocked; headless principal cannot run `npm`/`npx` (owner decision on its allow list).
- No per-task wall-clock limit (a watch-mode worker held a slot ~2 h in R4).
- The workstation's IDE setting gives Claude Code sessions `PATH=...;${PATH}` (not expanded); DCC repairs its own
  launch environment, the setting itself is unchanged.
- No installer (not authorized); no licence (NOTICE.md).

---

# Earlier: DCC-A0 operational bootstrap (2026-12-04)

## Summary of 2026-12-04

- Baseline `cf7f226` reproduced (49 passed) and tagged `baseline/extraction-cf7f226`.
- Real providers qualified on disposable repositories (`docs/operations/PROVIDER_CAPABILITIES.md`): Kilo 7.8.40 +
  `deepseek/deepseek-flash` (run, resume, concurrency); Claude Code 2.1.336 headless + `claude-opus-5-5` on the
  Team subscription (run, resume, interruption/recovery); Fable 5.2 advisor available but not consulted (D14).
- `src/command_center/dcc.py`: reusable activation with isolated per-project state under `%USERPROFILE%\.dcc`,
  immutable runtime snapshots with test-gated promotion and supervisor handover (D16–D19).
- Run R1: real worker + real headless principal on a disposable repository, seeded defect rejected, corrected
  in the resumed worker session, merged; dependent task dispatched only after the merge.
- Run R2: DCC developing DCC with two real DeepSeek workers; one correction; merged `3122349`, `3ec3bc0`;
  promoted runtime `3ec3bc0c0f3e` (EVIDENCE).
- Tests: `python -m pytest` — 71 passed at `3ec3bc0` (stub workers only).
- Capability classification: `docs/product/IMPLEMENTATION_BASELINE.md`; gates: `docs/acceptance/ACCEPTANCE_MATRIX.md`.

## Known limitations added by DCC-A0

- No supported cancellation of a running provider session yet (D1 forbids termination).
- Auth-route checks are manual; no launch-time mismatch detection.
- One intermittent test failure under load was seen once during a promotion (EVIDENCE); not yet identified.
- The workstation's agent shells had `PATH=${PATH}` (unexpanded); start supervisors from a shell with a sane PATH.

---

# Earlier state (2026-12-03, initial extraction)

## What this repository is

A copy-first extraction of the orchestration harness that ran coding-agent workers and an architect for one
application project. The reusable core (supervisor, janitor, native lifecycle, orphan list, privacy guard, prompt
and hook templates) was copied and generalised behind one configuration file. Application-specific release and
qualification tooling of the source was not copied. The source locations were only read, never modified.

## Does NOT exist yet

- **No Command Center UI.** There is no graphical or web "Command Center"; the system is a CLI plus files.
- **The product (desktop app, adapters, API, dashboard) is not implemented.** The owner's product and build plan
  was recovered on 2026-12-04 and is kept verbatim in
  `docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md`. How this extraction maps to its packages,
  and the verification levels, are in `docs/product/IMPLEMENTATION_BASELINE.md`.
- No installer/packaging (run from source), no CI, no cross-platform support (Windows only).
- No licence (see NOTICE.md).

## Verified in this repository (with stubs; 2026-12-03)

Test suite: `python -m pytest` (Python 3.12.10, pytest 9.1.1) — 49 tests. The worker and architect binaries are
stub Python scripts (`tests/stubs/`) on a disposable synthetic git repository; no Kilo or Claude session is started.

- Dispatch of a READY task into its own worktree/branch; run record, session-id capture, `-s` resume on retry.
- Dependency sequencing: a dependant stays READY on WORKER_DONE and ACCEPTED, dispatches after MERGED.
- Completion: `worker_done` exactly once across repeated ticks; `wait-event`; `ack`.
- Fast failure: bounded auto-retry with backoff (`RETRY_WAIT` -> `CONTINUE`), then `worker_failed`; backoff delay
  respected.
- Runner exit without a done file: exit 0 -> `worker_stopped`, exit 1 (slower than `fast_fail_seconds`) ->
  `worker_failed`; continue prompt re-dispatches.
- Pause blocks dispatch, resume restores; STOP makes `supervise` exit by itself; `--max-ticks`.
- State lock: held lock refuses a second writer after the configured timeout; stale lock (dead pid) recovered;
  duplicate supervisor refused; state change on a running task refused; dispatch failure recorded.
- Architect lease: acquire/release/refusal, dead-pid takeover, headless staleness and heartbeat.
- Headless architect activation **mechanism** with a stub architect: lease held by the runner and released,
  `architect_run_ended`, `architect_session` stored, output in `arch-logs/`, no activation while an interactive lease
  is held.
- Heavy and native lanes: independent, one job each, CLI busy exit code 3, release only by owner, FIFO tickets,
  orphaned-lock clearing (and non-clearing for running owners, live pids and unsupervised holders), clearing from a
  supervisor tick.
- Janitor selection rules (pure function) and one faked full pass (report once, poisoned dir, no termination).
- Privacy guard with a temporary configuration: protected root refused / normal path allowed (Read, Bash, Glob),
  markers, path patterns, quoted-piece assembly, `.content-protected`, application-command guidance, wrapped
  invocation allowed only without shell operators, user-folder enumeration refused, `hook-claude` exit codes,
  `check-json`, `selftest`, sanitizer, corpus registry placeholder refusal and SHA256SUMS verification.
- Configuration: env var / cwd default, relative paths, placeholder refusal.

End-to-end CLI run (one, against a temporary synthetic repo + state dir, stub worker): `add` x2 with a dependency,
`supervise --max-ticks 400` in the background, `status`, A ran to WORKER_DONE while B stayed READY, `wait-event`,
`pause`, `set A MERGED`, B not dispatched while paused, `resume`, B dispatched and finished, `ack`, `stop` ->
`supervise` exited by itself (code 0, pid file removed), `python -m command_center status` exit 0, no runner alive.
The temporary directories were removed afterwards.

## Not re-verified here (verified in the source project per its README, or never)

- Real Kilo worker dispatch, the Kilo privacy plugin refusing a probe inside a real Kilo session, session resume of
  a real Kilo session.
- Real headless `claude -p` activation (permission mode, `--resume`, the hook inside it).
- `native.py` against a real application (WebView2 verification, WM_CLOSE on the app window, `blocked_by_dialog`)
  — not exercised at all in this repository.
- Janitor on real orphaned processes; abandoned-window sweep (disabled by default here).
- The Claude Code PreToolUse hook installed from `templates/hooks/` (the template was not installed by this
  extraction; the guard logic behind it is tested).
- `privacy/kilo_session_purge.py` (destructive; not run).
- Long-running behaviour (overrun notice after hours, lease staleness at real timescales, many workers in parallel).

## Known limitations

- Windows only (ctypes kernel32/user32).
- `pending events` in `status` counts informational events too (unchanged from the source).
- The supervisor picks up code changes only after a restart.
- A worker that asks a question ends its run (`worker_stopped`); the architect answers via a continue prompt.
- The interactive wake-up depends on the architect's Claude Code session staying open; the headless fallback needs
  `auto_architect: true`.

## 2026-12-04 — Signal 2 transformation and NEXUS identity

- **Product identity:** the product is now **NEXUS — AI Development Command Center** (D43, docs/design/BRAND.md).
  Internal DCC identifiers are unchanged. The approved wordmark and symbol are integrated: sidebar, splash, About,
  window title, and a 7-size Windows ICO. The NEXUS green is the Signal 2 brand layer; semantic colours are kept.
- **Signal 2 shell and views (D42):**
  - shell: grouped labelled sidebar with project switcher, page headers, status pill + Operations drawer
    (owner controls and diagnostics), Ctrl+K command palette with two-step confirmation for consequential commands
  - Mission Control: active/idle adaptive hero, KPIs, live team, activity, attention, work donut, priorities
  - Team: live topology of agent instances, edges from events, animation only for live events
  - Principal: reading-measure documents, code copy, syntax highlighting, context panel, new session with confirmation
  - Quality: engineering intelligence; Activity: human timeline
  - Settings: categorised; Plan graph and Run inspector redesigned
- **Project onboarding (D42):**
  - `dcc project validate` (writes nothing) and the `dcc_project` Tauri command with validated arguments
  - desktop wizard: validate, identity, models & limits, register; archive/restore are registry operations only
- **Verified here:**
  - 196 frontend tests across 18 files; 349 Python tests before D43, plus 2 brand-asset tests; Rust unit tests 3/3
  - native screenshots in docs/design/screenshots/2026-12-04/nexus-*.png (dark and light at 1440×900)
- **Open:**
  - The promoted runtime does not yet include `project validate`, so onboarding in the app needs a runtime promotion.
  - The owner's visual acceptance is pending.
  - Native 1280×800 and 1920×1080 passes for every view are still to do.
  - Quality counts merges in the retained event window while Mission Control counts registry state; both are
    labelled, but they can differ.
