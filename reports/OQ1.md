# OQ1 — Which questions only the owner can answer

## Changed

- `src/command_center/escalation.py` (new): standard-library-only, no-I/O classifier
  `classify(question: str) -> dict` returning `{"owner_only": bool, "category": str, "why": str}`.
  - Module-level, reviewable `RULES` table (regex keywords and phrases, case-insensitive) in the
    specification's category order: `billing`, `safety`, `delete`, `install`, `push`, `credentials`.
  - Each owner category returns a fixed plain-English `why` sentence; anything with no keyword match returns
    `{"owner_only": False, "category": "principal", "why": "the canonical principal can decide this"}`.
  - Negations are not parsed: "should we not push?" still matches `push`. Empty, whitespace-only or non-string
    input returns the principal answer.
- `tests/test_escalation.py` (new): 58 tests covering at least three real-sounding questions per owner category
  (billing 4, safety 4, delete 4, install 4, push 3 + 8 backup-push breaker cases, credentials 5), ten
  principal-decidable questions (task order, model per task, retry, which test to add, file layout, wording,
  merge order, worker count within the cap, research sources, review depth), negation, empty/non-string text,
  case-insensitivity, the routine backup push legitimate path and breakers, exact category names/order and the
  result shape.
- `reports/OQ1.md`: this report.

## Decisions taken alone

- Precedence when several categories match follows the specification's listing order
  (`billing`, `safety`, `delete`, `install`, `push`, `credentials`), making the result deterministic.
- Only keyword/phrase matches escalate; there is no fallback to owner on unmatched text, per the task
  ("no keyword → principal").
- `why` is a fixed sentence per category, not an excerpt of the input, so it cannot echo sensitive text.
- Non-string input is treated as empty text and returns the principal answer rather than raising.
- The delete pattern allows a few adjectives before the object ("drop the feature branch") after the first test
  run showed the initial pattern missed that wording.

### Fix 1: backup-push exemption narrowed and guarded by breakers

Review found the first exemption (any "backup push(es|ed|ing)" phrase removed before the push rules) sent real
owner decisions to the principal: "Run the backup push to a new remote?", "Should we force the backup push?" and
"Do the routine backup push with --force?" all classified as `principal`.

- The exempt phrase is now only `routine backup push` or `the backup push`, not any `backup push(es|ed|ing)`
  form.
- Added the module-level `EXEMPTION_BREAKERS` table, checked on the original text before the exemption applies:
  force / `--force` / `--force-with-lease` / `-f` / force-push; explicit remote or URL; `origin`, `main` or
  `master` target; deleting a branch; a tag.
- If the original text mentions a backup push (`backup push...`) and any breaker matches, the question is
  classified `push` ahead of the ordinary category loop. This matters for "Is the backup push deleting a remote
  branch?": without the pre-check, the `delete` rule (earlier in the table order) would take it. Category order
  and all other rules are unchanged.
- Legitimate plain backup pushes stay with the principal: "Do the routine backup push now?" and "Has the routine
  backup push run tonight?" contain no breaker, the exact phrase is removed, and no push keyword remains.

## Commands and tests run

1. Earlier round (commit `d3737b8`): `python -m pytest -q tests/test_escalation.py` eventually ran after the
   heavy-lane gate cleared: first `1 failed, 46 passed` (delete-pattern wording gap), fixed, then `47 passed in
   0.30s`. A full-suite exploration `python -m pytest -q` was attempted on `d3737b8`, showed unrelated failures
   and was terminated by the shell timeout at 400 s without final counts; it is not evidence of regressions in
   this module.
2. Fix 1, first test run on the new rules: `python -m pytest -q tests/test_escalation.py` →
   `1 failed, 57 passed` (`Is the backup push deleting a remote branch?` classified `delete`).
3. Fix 1, added the backup-push topic + breaker pre-check: `python -m pytest -q tests/test_escalation.py` →
   `58 passed in 0.32s`, exit code 0.

## Limitations

- The classifier is deliberately keyword/phrase based: a question containing an owner keyword in an unrelated
  sense (for example "key point") will route to the owner, as the task requests ("prefer owner_only when in
  doubt ... only if a keyword matches").
- Negations, questions and compound sentences are not parsed semantically; keyword presence decides.
- Exemption breakers are pattern-based; an unusual remote name not matching `origin`/`main`/`master`, an
  explicit URL/remote mention, or the listed breaker words would not break the exemption. Any mention of
  `remote` or `url` is a breaker, as are the other listed forms.
- Output classification is not wired into the supervisor or app in this task; only the pure module and tests
  are delivered.
- No full-suite run was completed in this fix round; verification here is the targeted escalation test file.

## Open questions / follow-ups

- Whether a future integration should surface the matched keyword in `why` or a separate audit field.
- Whether additional owner categories from the plan ("scope approvals", "settings", "product choices") should
  be added to this table in a later task.
