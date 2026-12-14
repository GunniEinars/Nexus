# Hygiene proposal, 2026-12-13 (HA3)

Proposal only: no file was moved, archived or deleted; no rule was changed. Binding safety rules and owner
decisions stay verbatim. The facts file exists at the staged read-only root:
`research-sources/hygiene-2026-12-13.txt` (798 bytes; separately found under `%USERPROFILE%\.dcc\research-sources`,
not linked into this worktree — **CHECKED**, `Test-Path`). Commands used for measured numbers: `Get-Item`,
`Get-ChildItem -Recurse`, `Select-String`, `git for-each-ref`, `git status --porcelain`, `git worktree list`.

## 1. Always-loaded instructions

### 1.1 Current size (measured, **CHECKED**)

| File | Bytes | Lines | Command |
|---|---:|---:|---|
| `AGENTS.md` | 3,524 | 43 | `Get-Item` |
| `CLAUDE.md` | 3,110 | 38 | `Get-Item` |
| **Auto-injected total** | **6,634** | **81** | sum |

`AGENTS.md:3-4` also instructs every session to read `README.md`, `docs/ARCHITECTURE.md` and `docs/DECISIONS.md`
before changing behaviour: 7,205 + 15,694 + 306,363 = **329,262 bytes**, i.e. **335,896 bytes** with the instruction
files (**CHECKED**, `Get-Item`; `docs/DECISIONS.md` is 4,229 lines and 172 `## Dn` headings, **CHECKED**,
`Select-String '^## D\d+'`).

### 1.2 Proposal: keep, move, do not archive

| File / block | Proposal | Bytes moved (measured) | Target / reason |
|---|---|---:|---|
| `AGENTS.md` safety rules 1–7 (`AGENTS.md:8-33`) | **Keep verbatim** | 0 | Binding; never shortened or reworded. |
| `AGENTS.md` engineering rules (`AGENTS.md:35-43`) | **Keep** | 0 | Convention contract for DeepSeek workers too; the shared rules require more structure for them. |
| `CLAUDE.md:6-12` "Where things are" | Move verbatim | 501 | `docs/DOCS_INDEX.md` (new, on-demand); leave one pointer. |
| `CLAUDE.md:24-26` real-provider runs | Move verbatim | 239 | `docs/operations/REAL_PROVIDER_RUNS.md` (new); D14/D8 references intact. |
| `CLAUDE.md:27-30` deploy/promotion procedure | Move verbatim | 526 | `docs/operations/DEPLOY.md` (new); D16 reference intact (also `docs/ARCHITECTURE.md:205-222`). |
| `CLAUDE.md:16-18` D155, `:20-22` D157, `:31-38` gotchas | **Keep verbatim** | 0 | Owner decisions and gotchas; `tests/test_docs_integrity.py` already turns the durable-doc rule into a test (`:1-4,38-57`). |
| `docs/DECISIONS.md` | **Keep whole and append-only** | 0 | Its own rule (`docs/DECISIONS.md:3-4`: "keep them stable and append new entries at the end"). Do not split or rewrite. |
| `docs/product/MANDATES.md` + `mandates/` | **Keep** | 0 | Test-guarded (`tests/test_docs_integrity.py:30-35`), regardless of `CLAUDE.md:16-17` calling the verbatim texts "history". |

New on-demand page: `docs/DECISIONS_INDEX.md` — one line per `## Dn — title` (172 headings), generated, never a copy
of the decision text. `AGENTS.md:3-4` would then say: read `README.md` and `docs/ARCHITECTURE.md`; consult the index
and read only the D-numbers the task or the touched area cites, in full. A small test can fail when a new heading is
missing from the index (recurring rule turned into code). Sizes after are projections, **NOT CHECKED**:

| Set | Before | After (projected) |
|---|---:|---:|
| Auto-injected (`AGENTS.md` + `CLAUDE.md`) | 6,634 B / 81 lines | ~5,650 B / ~70 lines |
| Effective first read (instructions + README + ARCHITECTURE + DECISIONS/index) | 335,896 B | ~35,500 B |

Reduction comes from (a) 1,266 bytes of procedure moved verbatim out of `CLAUDE.md`, (b) the 306,363-byte blanket
`DECISIONS.md` read replaced by a ~7 KB index plus cited entries (**projected, NOT CHECKED**; the index does not exist
yet).

### 1.3 Rubric check (leads, verified against these files)

| Lead | Verdict | Evidence |
|---|---|---|
| Boosters (IMPORTANT/MUST/CRITICAL) | Not present | `grep -i 'IMPORTANT|CRITICAL|MUST|mandatory'` over `CLAUDE.md`/`AGENTS.md`/`README.md`: no match (**CHECKED**). Lower-case "must" in `AGENTS.md:13,25` is a safety boundary, kept. |
| Verification ritual | Completion criterion, keep | `CLAUDE.md:20-22` "Done means run the way the owner runs it (D157)"; a check on finished work, not an intermediate ritual (**CHECKED**). |
| Reviewer on every tool call / forced think-out-loud / forced sub-agents / token budget / hidden time limit | Not present | Same grep set (`think`, `sub-agent`, `delegat`, `reviewer`, `every tool call`, `token budget`) gives no match in `CLAUDE.md`/`AGENTS.md` (**CHECKED** for these two files only). |
| Fixed process instead of goal + reasons + criteria | Partly present | Deploy steps `CLAUDE.md:27-30` move on-demand; D155/D157 and `AGENTS.md` rules have reasons and boundaries, kept. |
| Narrow tools that do not enforce a boundary | Not a docs rule | Boundaries live in code/guards; prompt templates are out of scope (DeepSeek structure is protected). |
| Hidden/oversized context budget | Present | The 306,363-byte `DECISIONS.md` first read (measured above) is the one real context cost. |
| KEEP: boundary tools, approvals, hard limits, one final check, reason and scope | Keep | `AGENTS.md:8-33`, approvals/owner commands in `README.md:66-86`, one pytest gate (`AGENTS.md:43`) — untouched. |

## 2. Docs archive (never deleted)

`docs/archive/` does not exist (**CHECKED**, `Get-ChildItem docs/archive` empty). Proposed index
`docs/archive/INDEX.md` (not created): columns *Archived path · Original path · Why · Superseded by · Inbound links
updated · Owner approval*. Content is a pointer index only, never a second copy.

| Candidate | Action | Evidence |
|---|---|---|
| `docs/status/STATUS_AUDIT_2026-12-08.md` (24,051 B) | Move to `docs/archive/status/`; update 3 links | `docs/status/STATUS_AUDIT_2026-12-09.md:3`: "What changed since `STATUS_AUDIT_2026-12-08.md`"; links in `docs/operations/EVIDENCE.md:1705`, `docs/product/MANDATES.md:60` (**CHECKED**). Evidence → **owner approval needed**. |
| `docs/status/NIGHT_2026-12-09.md` (8,433 B) | Move to `docs/archive/status/`; update 1 link | Superseded by `NIGHT_2026-12-10.md`; cited at `docs/plan/FINISH_PLAN.md:5` (**CHECKED**). Evidence → **owner approval needed**. |
| `docs/plan/MISSION_04_PLAN.md` (2,843 B) | Move to `docs/archive/plans/` | No inbound reference found by `grep` in the worktree (**CHECKED** as a search result). |
| `docs/plan/LIVE_PLAN.md:65-163` | Extract to `docs/archive/plans/LIVE_PLAN_HISTORY_TO_2026-12-07.md`; leave a 2-line pointer | Heading at `:67`: "Previous plan (2026-12-05, kept for history)" (**CHECKED**); `:25-63` stays current. |
| `docs/CURRENT_STATE.md:23-end` | Extract to `docs/archive/state/CURRENT_STATE_HISTORY_TO_2026-12-05.md`; leave a pointer | Stacked dated snapshots at `CURRENT_STATE.md:1`, `:23`, `:51` (**CHECKED**); only the newest stays. |

Kept, not archived: `docs/plan/NEXUS_ROADMAP.md` (cited by `docs/product/REQUIREMENTS.md:4`,
`docs/DECISIONS.md:549`, `docs/plan/LIVE_PLAN.md:67`); `docs/plan/MISSION_03_PLAN.md` (cited by
`docs/DECISIONS.md:400`, which is append-only); `docs/status/APP_AUDIT_2026-12-09.md` (cited by
`docs/plan/READY_PLAN.md:39`); `docs/operations/EVIDENCE.md`; `docs/acceptance/*` review packages;
`docs/product/mandates/`; `docs/research/`. `docs/design/screenshots/` (40,314,172 B, 175 files — **CHECKED**) is
evidence: keep in place; any move needs **owner approval**.

Rules proposed: archive by `git mv`; update every inbound link in the same commit; leave a pointer where a tracked
file cited the old path; exclude `docs/archive/` from first-read lists; never delete; anything in state or evidence
needs **owner approval**.

## 3. Working tree, branches and folders (facts + measured)

Facts source: `research-sources/hygiene-2026-12-13.txt`. Canonical working tree: heading `:2` has no entries
(**CHECKED** as recorded). This worktree: `git status --porcelain` = 0 lines; only ignored
`apps/desktop/node_modules/` (`apps/desktop/.gitignore:1`); `git worktree list` = 1 worktree (this one) (**CHECKED**).
No scratch or stale files found here. `.claude/settings.local.json` is absent and **not ignored**
(`git check-ignore` exit 1): propose adding it to `.gitignore`, never commit it. `privacy/protected_roots.json`
and `command_center.json` are absent and already ignored (`.gitignore:2,13`); never commit either.

Branches: facts list 16 canonical branches (`:4-19`); five are older than 7 days (2026-12-04: `r3-integrated`,
`r4-integrated`, `r5-integrated`, `s1-status-deps`, `s2-helper-tests` — **CHECKED**, dates in facts). Their merged
state is **NOT CHECKED** (not in the facts; canonical is outside this worktree). dcc-auto: facts say 198 branches
(`:21`); measured here, 202 remote-tracking branches excluding `origin/HEAD`, 198 merged into `origin/main`, 47 merged
and older than 2026-12-06 (**CHECKED**, `git for-each-ref`). Proposal: tag `archive/<name>` then delete only
merged-and-older-than-7-days branches; **owner approval needed**; keep `main`, unmerged branches and branches checked
out in a worktree; no force push.

| Folder | Size (source) | Proposal |
|---|---|---|
| Runtime snapshots | 273 M (`hygiene-2026-12-13.txt:23`) | Keep `current` + last 2 promoted snapshots; never prune `current` or a project pin (`docs/ARCHITECTURE.md:214-216`). **Owner approval needed** (state). |
| `state/logs` | 141 M (`:24`) | Protected raw transcripts (`AGENTS.md:18-20`, `CLAUDE.md:31`); never read. Age-based prune (e.g. 30 days) or cold archive, **owner approval needed** (state, privileged). |
| `state/arch-logs` | 35 M (`:25`) | Age-prune except runs cited by `docs/operations/EVIDENCE.md`; **owner approval needed** (state). |
| `state/verify` | 793 K (`:26`) | Keep (small evidence); **owner approval needed** before any prune. |
| Worktrees | Not in facts; not measured | `git worktree list`; remove only clean, merged, older-than-7-days worktrees; never active/unmerged. **Owner approval needed** (state). |
| Gates | Not in facts; not measured | Keep gate records bound to commits as evidence; prune only superseded records older than 30 days. **Owner approval needed** (evidence). |
| `research-sources/` | 462,011,472 B / 44,994 files (measured) | Read-only data. Keep while R01–R05 and the research tasks cite it; when they close, bundle once outside the repo. **Owner approval needed**; never modify contents. |
| Agent folders (`~/.nexus-agents/dcc-auto/<TASK>`) | Not measured | Archive a completed task folder after its `done.json` and report are committed; never active runs. **Owner approval needed** (state). |
| `apps/desktop/node_modules/` | 429,841,327 B / 24,767 files (measured) | Ignored install output; keep ignored, never commit; regenerate with `npm ci` if removed. No evidence value. |
| `reports/` | 1,367,586 B / 193 files (measured) | Keep latest per task; archive older reports by year under `docs/archive/reports/`; **owner approval needed** (evidence). |

## 4. Decisions made alone

1. Did part 2 even though `research-sources` is not linked into the worktree: the precondition file exists at the
   documented staged root, so the precondition is met.
2. Used the facts file's state sizes instead of inspecting `%USERPROFILE%\.dcc` state (restricted run; logs are
   protected). Where facts were missing, sizes are marked not measured.
3. Kept `AGENTS.md` whole; only `CLAUDE.md` procedure moved. DeepSeek structure, supervisor, merge gate, privacy
   guard, approvals and mutation tests are untouched.
4. Did not archive `NEXUS_ROADMAP.md` or `MISSION_03_PLAN.md` because `DECISIONS.md` cites them and is append-only.
5. Marked every state/evidence action "owner approval needed"; nothing was executed.

## 5. Limits and open questions

- Canonical branch merge status is **NOT CHECKED**; the 47 merged dcc-auto stale branches are measured locally.
- After sizes are arithmetic projections (**NOT CHECKED**); the `DECISIONS_INDEX.md` size is an estimate.
- Worktree, gate and agent-folder sizes are **NOT CHECKED** (not in the facts; off-limits in this run).
- No state, log, protected root or real configuration was read; no secret or state file is proposed for commit.
