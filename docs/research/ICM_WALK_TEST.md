# ICM walk test and routing files vs NEXUS handoff (R03B)

Source: `research-sources/icm-architect/` (MIT, `LICENSE:1-3`). Read: `README.md`, `SKILL.md`,
`references/core.md`, `forms.md`, `system-map.md`, `bundle-from-sources.md` (grep), `assets/templates/entry.md`,
`CONTEXT.md`, `stage-CONTEXT.md`. Labels: **CHECKED** = seen in the cited file; **NOT CHECKED** = inference/estimate.

## 1. The walk test

- "Every result is validated with the **walk test**: an agent with no memory must orient, act, and report status
  from the files alone." **CHECKED** `README.md:19`; "Walk it cold, as an agent with no memory" **CHECKED**
  `SKILL.md:96`; required after Build (`SKILL.md:71`) and Restructure (`SKILL.md:92`).
- Generic checks **CHECKED** `SKILL.md:98-105`: (1) from the entry file plus at most two reads, answer "where am I"
  and "where do I go for the current task"; (2) a folder's contract names exact input paths, the job, output and
  check; (3) status stated purely from disk, including `check.md` verdicts; (4) routing files carry no content and
  duplicated facts have one home; (5) `links.py` passes or every followed link resolves; (6) one contract plus
  inputs stays under ~8,000 tokens; (7) every broken invariant is explained where it breaks.
- Failure is fixed by "moving or splitting files until the walk works", not more explanation **CHECKED**
  `SKILL.md:107`.
- Status is answered by the entry route "asked for status → scan `stages/*/output/` and any `check.md` → report
  what exists" **CHECKED** `assets/templates/entry.md:21`, and "Status is whatever exists: a stage is complete
  when its `output/` holds an artifact and any `check.md` there says pass" **CHECKED**
  `assets/templates/CONTEXT.md:16`. Variants: pipeline `status` scan `forms.md:27`; System map
  `system-map.md:104-115`; Knowledge bundle `bundle-from-sources.md:80-82` **CHECKED**.
- A non-person check writes `check.md` beside the output, first line `pass` or `fail: <why>` **CHECKED**
  `SKILL.md:22`; a check is concrete, never "review" **CHECKED** `references/core.md:50`.

## 2. Small routing files

- Entry `AGENTS.md` answers "where am I, where does everything live, where do I go for task X" and nothing else;
  under ~60 lines; routes and never holds content; other tool names get a one-line pointer, never a copy
  **CHECKED** `SKILL.md:18`, `references/core.md:54`.
- Catalog = "a small file that points down and stores no content" **CHECKED** `SKILL.md:41`; "The catalog holds no
  books. Routing files point at everything and store almost nothing." **CHECKED** `references/core.md:63`.
- Layer sizes **CHECKED** `references/core.md:11-15`: L0 `AGENTS.md` 300–800 tokens; L1 root `CONTEXT.md` 200–500;
  L2 stage `CONTEXT.md` 200–500; L3 references 500–2k; L4 outputs varies.
- Templates: `entry.md` 26 lines / 1009 bytes, `CONTEXT.md` 16 / 631, `stage-CONTEXT.md` 24 / 1401 **CHECKED**
  (directory listing; contents read). Generated indexes are rebuilt by script, never hand-edited **CHECKED**
  `SKILL.md:25`. A step's full context stays under ~8,000 tokens vs a 30k–50k monolithic prompt **CHECKED**
  `references/core.md:72`.

## 3. NEXUS handoff today

- The template is at `templates/prompts/generic_architect_prompt.md` (24 lines, 4701 bytes), not the
  `src/command_center/templates/...` path named in the task **CHECKED** (glob). "Reconstruct state (brief)": read
  `AGENTS.md`/`CLAUDE.md` and the current-state document, then `ORCH status`; inspect unacknowledged event JSON;
  per event read task prompt, worker report, `git log`/`diff --stat` **CHECKED** lines 5-9. Plan goes to
  `<state>/plan.md`, decisions to `<state>/architect-decisions.log` **CHECKED** lines 12, 21.
- `goal_brief()` reads the event store and emits active/blocked/paused goals with criteria met and blocked reasons;
  `compose_principal_prompt()` appends it to every activation **CHECKED** `src/command_center/orch.py:4050-4074,
  4095-4105`. It carries goals only, not repository status or handoff state **CHECKED** (code).
- `docs/CURRENT_STATE.md` stacks five checkpoints, newest heading "Current state (2026-12-05 late evening, security
  checkpoint 2)" plus a 2026-12-09 pointer note **CHECKED** lines 1-19, 23, 51, 85, 101, 134, 160; the 2026-12-08
  audit says it was "last reconciled 2026-12-05 or earlier" **CHECKED** `docs/status/STATUS_AUDIT_2026-12-08.md:167`.
- `docs/status/HANDOFF_2026-12-11.md` (99 lines) is the freshest handoff: budget/reset, temporary settings, what
  runs, queued work, known problems, and a 6-item "Read first" list (`AGENTS.md`, `CLAUDE.md`,
  `NIGHT_2026-12-10.md`, `FINISH_PLAN.md`, `APP_VISION_GAP.md` "when written", `DECISIONS.md` D169–D172)
  **CHECKED** lines 1-99, 92-99. `APP_VISION_GAP.md` is absent in this worktree **CHECKED** (`Test-Path`).
- Status is spread across `CURRENT_STATE.md`, two status audits, two night reports, the handoff, READY/FINISH
  plans, and live orchestrator state (`ORCH status`) **CHECKED** (files read). No per-folder `CONTEXT.md` or
  `check.md` equivalent exists; the closest is the worker done file (`AGENTS.md:40`) and
  `architect-decisions.log` **NOT CHECKED** as exhaustive absence.

## 4. Recommendation (a): walk test for R15/R16

**Yes, as one required acceptance check, adapted; no restructuring.** R15 is Claude-limit park and resume
**CHECKED** `docs/plan/READY_PLAN.md:58`; R16 is the overnight goal whose morning view shows what was done,
evidence, what was rejected or parked and why, and usage/cost **CHECKED** `docs/plan/READY_PLAN.md:59`. Both are
handoffs where stale or split state breaks a fresh principal today (**CHECKED** above).

Concrete procedure (stub providers, AGENTS.md rule 4; **NOT CHECKED** as designed test):
1. Drive a scenario to handoff: (R15) park on a usage limit with reset time; (R16) end an overnight run with
   mixed done/rejected/parked tasks.
2. Start a fresh principal session with no prior transcript; give only the shipped prompt and repo/state paths.
3. Within the entry file plus at most two reads plus `ORCH status`, it must state base head and live runtime,
   active/parked/blocked tasks with reasons, pending events, and next action; a script compares this to
   tasks/store ground truth.
4. Status must come from disk files (tasks/events, reports, gate verdicts) with the path cited; missing or
   conflicting facts fail.
5. Every path named in the prompt/entry resolves; no fact has two homes with different values.
6. Total reads stay under ~8,000 tokens (measured from the stub session's logged reads).
7. After simulated resume/next morning, repeat steps 2–6 and require the resume point and parked reasons.
8. Any failure is fixed by splitting or pointing, not prose; assert in the R15/R16 harness entries (CP1,
   `docs/plan/READY_PLAN.md:75`).

## 5. Recommendation (b): token savings from small routing files

**Modest likely saving for a fresh principal; take the pattern, not ICM's folders.** Measured sizes in this
session **CHECKED** (PowerShell), token column = chars/4 estimate **NOT CHECKED**:

| Fresh principal reads today | Bytes | Est. tokens |
|---|---:|---:|
| Prompt `templates/prompts/generic_architect_prompt.md:1-24` | 4,701 | ~1,175 |
| `AGENTS.md` | 3,524 | ~881 |
| `CLAUDE.md` | 3,110 | ~778 |
| `docs/CURRENT_STATE.md` (stale) | 17,784 | ~4,446 |
| **Minimal per prompt line 6** | **29,119** | **~7,280** |
| Plus HANDOFF "Read first": `HANDOFF_2026-12-11.md` 4,233 + `NIGHT_2026-12-10.md` 11,529 + `FINISH_PLAN.md` 7,764 | +23,526 | **~13,161** |

- `docs/DECISIONS.md` is 306,363 bytes (~76,600 est tokens) **CHECKED** size; reading only D169–D172 not measured
  **NOT CHECKED**.
- ICM routing is ~300–800 tokens for `AGENTS.md` and 200–500 for root `CONTEXT.md` **CHECKED**
  `references/core.md:11-12` (blank templates smaller: entry ~252 est, CONTEXT ~158 est). A ~1–2.5k-token routing
  layer replacing 7.3k–13.2k would save roughly 5–11k est tokens per fresh activation **NOT CHECKED** (estimate;
  `ORCH status`, events and diffs remain). Cache hits on later activation prompts shrink the billed effect
  **NOT CHECKED**.
- ICM is for sequential checked work and "loses" on real-time multi-agent collaboration **CHECKED** `SKILL.md:113`;
  NEXUS status is live orchestrator state. Use one small entry file routing to a generated/live status source
  (`SKILL.md:25`), not static copies of live state.
