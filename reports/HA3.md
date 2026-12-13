# HA3 report: restructure and hygiene proposal

## What changed

- `docs/research/HYGIENE_PROPOSAL_2026-12-13.md` (new, 134 lines / 12,001 bytes): the proposal. Part 1 covers the
  always-loaded instruction set, on-demand targets, archive candidates and `docs/archive/INDEX.md`; part 2 covers the
  working tree, branches and per-folder hygiene from the facts file plus this session's measurements.
- `reports/HA3.md` (this report).
- Nothing was moved, archived, deleted or renamed; no branch, state or configuration was changed. No code was written.

## Precondition and inputs

- `research-sources/hygiene-2026-12-13.txt` exists (798 bytes) at the staged read-only root
  `%USERPROFILE%\.dcc\research-sources`; it is not linked into this worktree (`Test-Path` false for
  `research-sources/` here). I used the staged copy as data.
- The facts file's canonical git status heading has no entries (clean at collection); its branch list has 16 canonical
  branches; it reports 198 dcc-auto branches and the state sizes 273 M runtime, 141 M logs, 35 M arch-logs, 793 K
  verify.
- This worktree: HEAD `c0b0fb9`, clean (`git status --porcelain` = 0 lines), one git worktree.

## Decisions made alone

1. Did part 2 as well: the precondition file was present at the documented staged root, so the "missing precondition"
   branch did not apply.
2. Used the facts file for supervisor-state sizes instead of inspecting `%USERPROFILE%\.dcc` state. The restricted
   run cannot read it, and `<state>/logs/` is protected. Sizes not in the facts are marked not measured.
3. Kept `AGENTS.md` unchanged in the proposal. Its safety rules stay verbatim and its engineering rules stay because
   DeepSeek workers need the structure; only `CLAUDE.md` procedure moves on-demand.
4. Did not propose archiving `docs/DECISIONS.md`, `docs/product/MANDATES.md`/`mandates/`, or `docs/operations/EVIDENCE.md`;
   the first stays whole and append-only, and the other two are test-guarded.
5. Kept `docs/plan/NEXUS_ROADMAP.md` and `docs/plan/MISSION_03_PLAN.md` because `docs/DECISIONS.md` cites them and is
   append-only. Only files with updatable inbound links or no inbound links were proposed for the archive.
6. Marked every state/evidence action "owner approval needed"; nothing was executed.

## Commands run and results

Measurements (all run in this session):

- `Get-Item AGENTS.md,CLAUDE.md` and `Get-Content`: `AGENTS.md` 3,524 B / 43 lines; `CLAUDE.md` 3,110 B / 38 lines;
  total 6,634 B / 81 lines. `docs/DECISIONS.md` 306,363 B / 4,229 lines; `Select-String '^## D\d+'` found 172
  headings. README 7,205 B; `docs/ARCHITECTURE.md` 15,694 B.
- `Get-ChildItem -Recurse | Measure-Object Length`: `docs/` 48,815,975 B / 449 files; `docs/design/screenshots/`
  40,314,172 B / 175 files; `reports/` 1,367,586 B / 193 files; `apps/` tracked/source 4,240,910 B / 330 files;
  `apps/desktop/node_modules/` 429,841,327 B / 24,767 files; `research-sources/` 462,011,472 B / 44,994 files.
- `git for-each-ref`: 202 remote-tracking branches excluding `origin/HEAD`; 198 merged into `origin/main`; 47 merged
  and older than 2026-12-06. `git worktree list`: 1 worktree. `git status --porcelain`: 0 lines.
- `git check-ignore`: `apps/desktop/node_modules` ignored (`apps/desktop/.gitignore:1`); `.claude/settings.local.json`
  is not ignored; `privacy/protected_roots.json` and `command_center.json` are ignored (`.gitignore:2,13`).
- Direct control-character check with `Select-String` on the new proposal: no C0 control characters.

Tests:

- `python -m pytest tests/test_docs_integrity.py -q` was invoked 15 times (initial, after the broker call, after two
  sleeps, and a 10-attempt retry loop, plus one final attempt). Every invocation exited 4 before collection with:
  "the host heavy lane is held by gate run AI Development Command Center (pid 36644)" (later pid 33652); no passed,
  failed, skipped or error counts were printed.
- `python -m pytest -q` was not run: the same `tests/conftest.py:91-105` guard runs before collection and would exit 4.
- No test counts are claimed. The new document was checked directly for control characters (above); the repository's
  docs-integrity tests remain unrun.

## Refusal / blocker

The host heavy lane was held by gate runs throughout the session, so the D144 guard refused ad-hoc pytest runs
(`tests/conftest.py:91-105`, exit 4). Per the NEXUS rule I stopped that line of work and did not reroute: I did not set
`NEXUS_IN_HOST_LANE=1`, did not redirect `DCC_DATA_ROOT`, did not use the owner's "run anyway", and did not touch the
lane. One broker `heavy_acquire` call returned `{"ok": true, "acquired": false, "state": "free"}`; it did not make the
ad-hoc test session pass the host-lane check. Nothing was released because nothing was acquired.

The proposal and report are complete; the remaining blocker is the test run, which the principal can repeat when the
lane is free.

## Limitations

- Canonical branch merge state is NOT CHECKED (not in the facts; canonical is outside this worktree). The 47 stale
  merged branches are measured in this dcc-auto checkout only.
- Worktree, gate and agent-folder sizes are NOT CHECKED (not in the facts; supervisor state is off-limits here).
- "After" sizes in the proposal are arithmetic projections, marked NOT CHECKED; `docs/DECISIONS_INDEX.md` does not
  exist yet.
- The facts file's state sizes were not re-measured; they are reported as the principal recorded them.
- No state, log, protected root, real configuration or secret was read, and none is proposed for commit.
