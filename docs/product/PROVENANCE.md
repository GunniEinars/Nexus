# Provenance and reuse status (2026-12-04)

The owner's statement of intent is a personal development tool; **ownership, licence and reuse authorization of
extracted code are unresolved** (NOTICE.md). Local operation does not establish permission. Nothing may be pushed,
published or distributed until the owner records a decision.

| Component | Origin | Reuse status |
|---|---|---|
| `src/command_center/orch.py` (core scheduler, lanes, lease, runners) | extracted from the owner's earlier engineering project harness, generalised (D10) | **unresolved** |
| `janitor.py`, `native.py`, `orphans.py`, `make_task.py` (derived) | extracted / generic replacement of an extracted generator | **unresolved** |
| `privacy/content_free.py`, `privacy_rules.py`, `kilo_session_purge.py`, `templates/hooks/*` | extracted | **unresolved** |
| `templates/prompts/_preamble.md`, `architect_prompt*.md` | extracted, placeholders | **unresolved** |
| `docs/DECISIONS.md` D1–D9 (incident history) | distilled from the source harness README | **unresolved** (contains no source code or data) |
| Everything written in this repository since `cf7f226` (dcc.py, contracts, store, ingest, api, normalizers, authroute, scope, launchenv, desktop app, tests, docs) | new work for DCC (by the principal and DCC-managed workers) | new; licence still to be chosen by the owner |
| Third-party npm/crates dependencies | lockfiles in `apps/desktop` | their own licences (MIT/Apache/ISC/OFL); copyleft-only packages avoided (D31) |
| `@xterm/xterm` 6.0.0, `@xterm/addon-fit` 0.11.0 (npm), `conpty` =0.7.0 (crates.io) | owner decision #15 (APPR4 §1); verified 2026-12-06 ([record](../security/SUPPLY_CHAIN_TERMINAL_2026-12-06.md)) | MIT; pinned exactly; lockfiles committed |
| `@git-diff-view/react` 0.1.8 (npm; with `@git-diff-view/core`, `lowlight`, `highlight.js`, `fast-diff`, `reactivity-store` 0.4.1, `use-sync-external-store`) | D156 research (`docs/research/CRITICAL_PATH_REUSE.md`) and FINISH_PLAN G3; verified 2026-12-10: the registry's repository is github.com/MrWangJustToDo/git-diff-view (the authoritative repo, not the look-alike Topi9999 one), maintainer mrwang555, MIT; installed with `--ignore-scripts`, `npm audit`: 0 vulnerabilities | MIT; pinned exactly; lockfile committed |
