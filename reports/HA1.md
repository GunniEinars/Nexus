# HA1 — Harness audit: what loads at start, and the rubric audit

Task HA1 under the owner's shared rules (docs/hygiene day, no feature code). Deliverable:
`docs/research/HARNESS_AUDIT.md`. No code, configuration, prompt template, DECISIONS entry or safety rule was changed;
the only edits are the new audit document and this report.

## What changed and why

- `docs/research/HARNESS_AUDIT.md` (new, 10,804 chars / 126 lines, ~2 pages). Measured every file loaded at start
  for (a) an interactive Claude Code principal and (b) the headless principal per activation; audited each against
  the owner's rubric; estimated the tokens saved by the safe changes.
- `reports/HA1.md` (this file).

## Findings (all values measured this session; tokens = characters / 4)

- **Interactive principal start set**: `CLAUDE.md` 3,110, `AGENTS.md` 3,524, `README.md` 7,205,
  `docs/ARCHITECTURE.md` 15,694, `docs/DECISIONS.md` 306,363 chars = **335,896 chars / 83,974 tokens**. The
  append-only decision log (172 entries, D1–D172) is 91% of it.
- **Headless principal per activation**: base template `templates/prompts/generic_architect_prompt.md` 4,701,
  plus the docs it is told to read (`AGENTS.md` 3,524, `CLAUDE.md` 3,110, `docs/CURRENT_STATE.md` 17,784) =
  **29,119 chars / 7,280 tokens**; following `AGENTS.md:3-4` onward adds `README.md`, `ARCHITECTURE.md`,
  `DECISIONS.md` for a ceiling of **358,381 chars / 89,595 tokens**, plus the dynamic goal brief, review findings
  and owner messages.
- **Safe savings proposed (pointers only; content unchanged)**: read `DECISIONS.md` by D-number on demand →
  −76,591 tokens per interactive start (83,974 → 7,383); on the headless side, reconstruct from `ORCH status` +
  events + the current checkpoint of `CURRENT_STATE.md` (lines 1-19 only) and consult DECISIONS by Dn per
  activation → −86,447 to −88,106 tokens per activation.

## Decisions taken alone

- Interpreted "current-state document" as `docs/CURRENT_STATE.md` (README.md:8, template:6).
- The assignment's template path `src/command_center/templates/generic_architect_prompt.md` does not exist; used the
  actual `templates/prompts/generic_architect_prompt.md` (rendered into `<state>/architect_prompt.md` by
  `dcc.py:300-301`).
- Counted only the read-first lists (CLAUDE.md:3-4, AGENTS.md:3-4) as start-loaded; the "Where things are" pointers
  are treated as detail-on-demand and not counted.
- Treated the worker preamble/supervisor/merge gate/privacy guard/approvals/mutation tests as out of scope per the
  owner's "DeepSeek workers need more structure" rule and proposed none of them for removal.
- `research-sources/` is not present in this restricted worktree, so only repository files were used (no network).

## Commands and tests run (exact)

- Measurement: PowerShell `(Get-Content -Raw).Length` over each file, plus `(Get-Content).Count`,
  `Select-String` for headers and boosters, and arithmetic for the totals. No counts are estimated.
- `python -m pytest -q`: **five attempts, every one refused by the D144 host-lane guard** with exit code 4
  (`pytest.exit(... returncode=4)`, `tests/conftest.py:91-105`), 0 tests collected, no pass/fail/skip/error counts
  printed. Observed holders: `gate run AI Development Command Center` pid 36644, later pid 33652. I waited (180 s,
  600 s, 900 s blocking) and retried; I did **not** set `NEXUS_IN_HOST_LANE=1` or otherwise bypass the guard. The
  principal's own re-run will supply the test receipt.

## Limitations / open questions

- Tokens are characters / 4 (no tokenizer). The dynamic prompt sections (`goal_brief`, `review_findings`, owner
  messages) were bounded by code, not measured live.
- Whether Claude Code auto-loads `CLAUDE.md`, and whether a `--resume` session re-reads docs, are tool/model
  behaviour and are marked NOT CHECKED.
- The pre-commit `python -m pytest` could not run (external gate holds the host lane); the change is a markdown
  document and the report is explicit about the refusal.
- Open: whether to split history out of `CURRENT_STATE.md`, and whether on-demand DECISIONS lookup misses a rule in
  practice (mitigated: every kept rule cites Dn; D145 keeps the safety rules in AGENTS/CLAUDE).
