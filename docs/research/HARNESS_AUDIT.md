# Harness audit — what loads at start, and the rubric audit

Date: 2026-12-13. Scope: the repository at this branch only. Method: character counts from
`(Get-Content -Raw).Length`; **token estimate = characters / 4** (no tokenizer was run). Every claim is marked
**CHECKED** (measured or read in this worktree this session) or **NOT CHECKED** (inference / not verifiable here).
The rubric is the owner's leads from *Unhobbling agent harnesses* (8 Dec 2026), applied as: CLAUDE-model
anti-patterns (verification rituals, review on intermediate steps, forced think-out-loud, fixed process instead of
goal + reasons + completion criteria, narrow tools without a boundary, forced sub-agent delegation, undersized or
hidden budgets, hidden time limits, boosters); KEEP boundary tools, required approvals, hard limits as backstops,
one check on finished work with capped retries, and the reason + scope for every kept rule. Worker prompts, the
supervisor, the merge gate, the privacy guard, approvals and mutation tests are out of scope and are not proposed
for removal (**CHECKED**: assignment).

## 1. What is loaded at start

### (a) Interactive Claude Code principal in this repo
`CLAUDE.md` is the file Claude Code treats as session instructions; its own "read first" list is
`AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (CLAUDE.md:3-4), and `AGENTS.md` repeats
"Read `README.md`, then `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` before changing behaviour"
(AGENTS.md:3-4) (**CHECKED**). The extra pointers under "Where things are" (CLAUDE.md:6-12) are detail-on-demand,
not read-first (**CHECKED**).

| File | Chars | Tokens (chars/4) | When loaded | Re-read per session |
|---|---:|---:|---|---|
| `CLAUDE.md` | 3,110 | 778 | session start | yes (**CHECKED** size; auto-load is Claude Code behaviour, **NOT CHECKED**) |
| `AGENTS.md` | 3,524 | 881 | read-first (AGENTS.md:3-4) | yes |
| `README.md` | 7,205 | 1,801 | read-first | yes |
| `docs/ARCHITECTURE.md` | 15,694 | 3,924 | read-first | yes |
| `docs/DECISIONS.md` | 306,363 | 76,591 | read-first | yes |
| **Total** | **335,896** | **83,974** | | |

`docs/DECISIONS.md` is 172 append-only entries, D1–D172 (DECISIONS.md:1-5; headers D1 at :7 … D172) (**CHECKED**).

### (b) Headless principal, every activation
The base template is `templates/prompts/generic_architect_prompt.md`, rendered once into `<state>/architect_prompt.md`
at `dcc project init` (`src/command_center/dcc.py:300-301`), then read and appended each activation by
`compose_principal_prompt` (`src/command_center/orch.py:4095-4125`, base re-read at :4105/:4107) (**CHECKED**). The
rendered template tells the activation to read "`AGENTS.md`/`CLAUDE.md` and the current-state document"
(generic_architect_prompt.md:6); the current-state document is `docs/CURRENT_STATE.md` (README.md:8) (**CHECKED**).

> Note: the assignment names `src/command_center/templates/generic_architect_prompt.md`; that path does not exist
> (**CHECKED**: glob). The actual file is `templates/prompts/generic_architect_prompt.md`, and
> `templates/prompts/architect_prompt.md` remains the older manual quick-start copy (README.md:41).

| Item | Source | Chars | Tokens | Re-read per activation |
|---|---|---:|---:|---|
| Base template | `templates/prompts/generic_architect_prompt.md` → `<state>/architect_prompt.md` (dcc.py:300-301) | 4,701 | 1,175 | yes, re-fed on stdin incl. `--resume` (orch.py:3722-3727, :4105) |
| Goal brief | `goal_brief()` (orch.py:4050-4074) | dynamic | dynamic | yes; ≤30 goals, ≤8 unmet-criteria lines each |
| Review findings | `review_findings()` (orch.py:4077-4092) | dynamic | dynamic | per `worker_done` |
| Owner messages | orch.py:4099-4121 | dynamic | dynamic | when delivered |
| `AGENTS.md` | template:6 | 3,524 | 881 | instructed |
| `CLAUDE.md` | template:6 | 3,110 | 778 | instructed |
| `docs/CURRENT_STATE.md` | template:6 | 17,784 | 4,446 | instructed |
| `README.md` | via AGENTS.md:3-4 | 7,205 | 1,801 | chained |
| `docs/ARCHITECTURE.md` | via AGENTS.md:3-4 | 15,694 | 3,924 | chained |
| `docs/DECISIONS.md` | via AGENTS.md:3-4 | 306,363 | 76,591 | chained |
| **Fixed set (template + AGENTS + CLAUDE + CURRENT_STATE)** | | **29,119** | **7,280** | |
| **With the AGENTS chain** | | **358,381** | **89,595** | |

`CURRENT_STATE.md` is a stack of dated checkpoints: the current one is lines 1-19 (1,257 chars / 314 tokens); the rest
(lines 20-260, 16,265 chars / 4,066 tokens) is history (**CHECKED**). The base template is re-fed every activation,
including a resumed session (`--resume`, orch.py:3722-3723); whether the model re-reads the docs on a resumed session
is model behaviour (**NOT CHECKED**).

## 2. Rubric audit

**KEEP VERBATIM** (never shortened, reworded or dropped): the seven permanent safety rules (AGENTS.md:6-33); every
entry in `docs/DECISIONS.md` (content unchanged — only the *loading pointer* below changes); the owner decisions
quoted in CLAUDE.md:16-18 (D155), :20-22 (D157), :32 (D14); the template's **Boundaries** (generic:21) and
**Untrusted execution** (generic:23-24, D78/D81). D145 already makes this binding: "Fixed, never the principal's to
change: the binding safety rules (AGENTS.md, CLAUDE.md); owner decisions on scope, spending, pushing, ownership and
destructive actions; the D8 and D26 evidence standards" (DECISIONS.md:3461-3464) (**CHECKED**).

| Rubric lead | Where | Verdict | Reason |
|---|---|---|---|
| Verification rituals | template:13 (`re-run the task's tests`, D8); CLAUDE.md:34 (D28) | KEEP | one check on finished work, tied to decisions — not a per-step ritual |
| Verification rituals | CLAUDE.md:20-22 (D157 run it as the owner will) | KEEP VERBATIM | owner decision; a single acceptance check |
| Verification rituals (re-read unchanged docs) | template:6 + AGENTS.md:3-4 chain | SHORTEN | re-reading AGENTS/CLAUDE/CURRENT_STATE and the full DECISIONS log every activation is the ritual; on resume it is already in context |
| Reviewers on intermediate steps / every tool call | CLAUDE.md, AGENTS.md, template | KEEP (none found) | review happens once, at `worker_done` (template:13) |
| Forced think-out-loud | — | KEEP (none found) | `--verbose` is stream logging (ARCHITECTURE:121), not a thinking scaffold |
| Fixed process instead of goal+reasons+criteria | template:5-18 (numbered event menu) | SHORTEN the framing; KEEP cited decisions | D145 says goals are binding, suggestions are not (DECISIONS.md:3457-3460); keep D5/D8/D115/D26 and all boundaries verbatim |
| Fixed process | CLAUDE.md:16-38 working rules | KEEP | each rule carries its reason (a Dn), which the rubric requires |
| Narrow tools without a boundary | `ORCH` commands (template:3,21) | KEEP | enforce the state machine and lease |
| Narrow tools without a boundary | `native.py`, `content_free.py` (template:9,21,24; ARCHITECTURE:139-155) | KEEP | lane + privacy boundaries are enforced |
| Forced sub-agent delegation | template:12 (split work into tasks) | KEEP | product purpose (D155), not a reasoning scaffold |
| Undersized / hidden token budgets | these files | KEEP (none found) | no budget text here; limits are surfaced in config |
| Hidden time limits | ARCHITECTURE:188-193; dcc.py:288 (`task_timeout_seconds` 14400, `stall_seconds` 1200) | KEEP | documented, visible backstops |
| Boosters (IMPORTANT/MUST/CRITICAL) | CLAUDE.md, AGENTS.md, template | KEEP (none literal) | no such words (grep, **CHECKED**); the "Never" terms are safety boundaries or duplicates |
| Boosters | CLAUDE.md:23 duplicated by AGENTS.md:25-27 (rule 4) | SHORTEN | duplicate rule; keep one |
| Boosters | CLAUDE.md:35 docs-integrity gotcha | SHORTEN to pointer | already enforced by `tests/test_docs_integrity.py` |
| Keep: boundary tools | as above | KEEP | — |
| Keep: required approvals | D33/D34 cancellation (AGENTS.md:8-14); merge gate D115 (template:15); owner-only actions D171 (DECISIONS.md:4200) | KEEP | approvals stay |
| Keep: hard limits as backstops | `architect_max_activations_per_day` 12, `lease_stale_seconds` 5400 (ARCHITECTURE:190-193) | KEEP | visible backstops |
| Keep: one check + capped retries | template:16 ("After 3 failed attempts … `PARKED`"); D167 one tracked retry | KEEP | one check, capped |
| Keep: reason + scope per rule | each rule cites Dn | KEEP | — |

## 3. Safe changes and estimated savings

Only pointers and loading are changed; `AGENTS.md` safety rules, `DECISIONS.md` text, the owner-decision bullets in
CLAUDE.md, and the template's boundaries stay verbatim (**CHECKED** content unchanged by these proposals).

1. **AGENTS.md:3-4** — keep README/ARCHITECTURE as read-first, but read `DECISIONS.md` by D-number on demand (every
   rule already cites Dn; the log is append-only). Saves the full-log read: **interactive start 83,974 → 7,383
   tokens (−76,591 / −91%)**; if ARCHITECTURE is also on demand, 83,974 → 3,460 (−80,514).
2. **generic_architect_prompt.md:6** — on a resumed activation do not re-read docs already in context; reconstruct
   from `ORCH status`, unacknowledged events and the goal brief; read only the current checkpoint at the top of
   CURRENT_STATE.md; consult DECISIONS by Dn. Per activation the ceiling 89,595 tokens falls to **3,148** (fresh:
   template + AGENTS + CLAUDE + current checkpoint) or **1,490** (resumed) — **−86,447 to −88,106**.
3. **generic_architect_prompt.md:15** — make the D115 supervisor gate the single full-suite check on the merged
   result (keep the targeted self-check and the merge gate). Aligns with "one check on finished work"; saves work,
   not tokens.
4. **CLAUDE.md:23 and :35** — turn duplicates into pointers (AGENTS.md rule 4; `test_docs_integrity.py`); ~110 tokens.

Dynamic `goal_brief`, `review_findings` and owner messages are not counted (near zero when empty; bounded by
orch.py:4050-4074, :4077-4092).

## 4. Decisions taken alone, limitations, open questions

- **Decisions.** Interpreted "current-state document" as `docs/CURRENT_STATE.md` (README.md:8, template:6). Used the
  real template path `templates/prompts/generic_architect_prompt.md` (the assignment path is absent). Counted only
  CLAUDE.md's/AGENTS.md's read-first list as start-loaded; on-demand pointers are not counted. `research-sources/` is
  not present in this restricted worktree, so only repository files were used.
- **Limitations.** Tokens are characters / 4, not a tokenizer. Dynamic sections were bounded by code, not measured
  live. CLAUDE.md auto-load and `--resume` doc retention are model/tool behaviour (**NOT CHECKED**).
- **Open questions.** Whether to split the history out of `CURRENT_STATE.md`; whether on-demand DECISIONS lookup
  misses a rule in practice (mitigated: every rule cites Dn and D145 keeps the safety rules in AGENTS/CLAUDE).
