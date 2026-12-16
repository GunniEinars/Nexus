# CLAUDE.md

Instructions for Claude Code sessions in this repository. **`AGENTS.md` is binding and takes precedence**; read it
first, then `README.md` and `docs/ARCHITECTURE.md`; consult `docs/DECISIONS.md` by D-number on demand (append-only,
very long).

## Where things are

- Product vision (never edit; record changes as DECISIONS entries): `docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md`
- Actual state: `docs/CURRENT_STATE.md`, `docs/product/IMPLEMENTATION_BASELINE.md`
- Live plan and next work: `docs/plan/LIVE_PLAN.md`
- Acceptance gates: `docs/acceptance/ACCEPTANCE_MATRIX.md`; evidence: `docs/operations/EVIDENCE.md`
- Provider facts (versions, ids, event shapes, routes): `docs/operations/PROVIDER_CAPABILITIES.md`

## Working rules specific to Claude sessions

- **Owner instructions (D155, superseding D47):** no verbatim mandate file per message any more (`docs/product/MANDATES.md`
  and `mandates/` are history). A change to real behaviour or a safety rule gets a DECISIONS entry; a plan change goes
  into READY_PLAN. The product's purpose is stated in D155: judge work against it.

- **Done means run the way the owner runs it (D157):** never report anything done until it has been run exactly as
  the owner will run it (the installed app from its shortcut, the APK on the device route, the command from the app).
  The owner must never be the first to try something.
- Run tests with `python -m pytest` (≈1 min; stub workers only). Never point tests at real `kilo`/`claude`.
- Real-provider runs go through `src/command_center/dcc.py` against a registered project; keep them bounded and
  record them in `docs/operations/EVIDENCE.md` with exact commits, session ids and results. Never call a stub run
  "real".
- The active supervisor runs from an immutable snapshot under `%USERPROFILE%\.dcc\runtime\`. Editing this
  repository does not change it; to deploy a change: commit → `dcc runtime snapshot` → `dcc runtime promote <id>`
  (runs the snapshot's tests) → `dcc supervisor stop <project>` → `dcc supervisor start <project>` (D16) → restart the local API so it serves the new
  runtime (`dcc api stop`, then `dcc api serve` or the desktop's API start); a stale API returns 404 for new routes.
- Never read `<state>/logs/` (raw worker transcripts). Architect output in `<state>/arch-logs/` may be read.
- Never enable an advisor or another billed route (Fable usage credits, Kilo Gateway, OpenRouter) without the
  owner's explicit authorization (D14).
- Gate commits on pytest's own exit code (never on a pipe's `tail`) — D28.
- Never rewrite a durable doc with `open(p, "w").write(open(p).read() + ...)`: the write truncates the file before the read. Read into a variable first; `tests/test_docs_integrity.py` guards DECISIONS/EVIDENCE/MANDATES (2026-12-05 incident).
- Every safety gate needs a test that the legitimate path passes, not only that the bad path is stopped — D26.
- Git Bash rewrites arguments that start with `/`; pass prompts to CLIs on stdin.
- Disk (D200): never create a new `cargo-target-*` or `src-tauri/target*` folder in the repository for a manual
  build (five of them held 12.6 GB on 16 Dec); build the desktop app through `dcc runtime update`, which reuses
  `%USERPROFILE%\.dcc\build\cargo-target`, or set `CARGO_TARGET_DIR` to that folder. Finished worktrees are the
  janitor's (`dcc orch <project> retention`).
- The interpreter is the Microsoft Store Python: writes under `%LOCALAPPDATA%` are virtualized (D18).
