# OQ1 — Which questions only the owner can answer

## Changed

- `src/command_center/escalation.py` (new): standard-library-only, no-I/O classifier
  `classify(question: str) -> dict` returning `{"owner_only": bool, "category": str, "why": str}`.
  - Module-level, reviewable `RULES` table (regex keywords and phrases, case-insensitive) in the
    specification's category order: `billing`, `safety`, `delete`, `install`, `push`, `credentials`.
  - Each owner category returns a fixed plain-English `why` sentence; anything with no keyword match returns
    `{"owner_only": False, "category": "principal", "why": "the canonical principal can decide this"}`.
  - The routine backup push (`routine backup push` / `backup push`) is stripped before the push rules run, so
    it stays with the principal; any other push mention in the same question still makes it owner-only.
  - Negations are not parsed: "should we not push?" still matches `push`. Empty, whitespace-only or non-string
    input returns the principal answer.
- `tests/test_escalation.py` (new): 47 tests covering at least three real-sounding questions per owner category
  (billing 4, safety 4, delete 4, install 4, push 3, credentials 5), ten principal-decidable questions (task
  order, model per task, retry, which test to add, file layout, wording, merge order, worker count within the
  cap, research sources, review depth), negation, empty/non-string text, case-insensitivity, the routine backup
  push exception, exact category names/order and the result shape.

## Decisions taken alone

- Precedence when several categories match follows the specification's listing order
  (`billing`, `safety`, `delete`, `install`, `push`, `credentials`), making the result deterministic.
- Only keyword/phrase matches escalate; there is no fallback to owner on unmatched text, per the task
  ("no keyword → principal").
- The routine backup push is handled as an explicit exempt phrase removed before the push patterns run, rather
  than as a separate category or negative lookahead, so the table stays simple and reviewable.
- `why` is a fixed sentence per category, not an excerpt of the input, so it cannot echo sensitive text.
- Non-string input is treated as empty text and returns the principal answer rather than raising.
- The delete pattern allows a few adjectives before the object ("drop the feature branch") after the first test
  run showed the initial pattern missed that wording.

## Commands and tests run

1. `python -m pytest -q tests/test_escalation.py` (first attempt, before the delete-pattern fix): the host
   heavy-lane guard refused the command (D144, gate run held the lane), so it did not run. Repeated attempts
   waited; the broker `heavy_acquire` returned `{"acquired": false, "state": "free"}` and `heavy_release`
   returned `{"released": false}`. Once the gate released the lane the command ran:
   `1 failed, 46 passed` — failure `test_delete_belongs_to_the_owner[Is it okay to drop the feature branch once
   it is merged?]`.
2. Fix: widened the delete verb+object pattern to permit up to two words between the article and the object.
3. `python -m pytest -q tests/test_escalation.py` (final head): `47 passed in 0.30s`, exit code 0.
4. `python -m pytest -q` (full suite, exploration only): run on the final head after the targeted pass; it
   produced many failures in unrelated existing tests and was terminated by the shell tool after the 400 s
   timeout at roughly 18% progress, so it printed no final counts and its exit code is unknown. It is not
   evidence of a regression in this change (the change only adds a new module and its test file), but it was
   not investigated further because the assignment scopes changes to the three new/report files.

## Limitations

- The classifier is deliberately keyword/phrase based: a question containing an owner keyword in an unrelated
  sense (for example "key point") will route to the owner, as the task requests ("prefer owner_only when in
  doubt ... only if a keyword matches").
- Negations, questions and compound sentences are not parsed semantically; keyword presence decides.
- Output classification is not wired into the supervisor or app in this task; only the pure module and tests
  are delivered.
- The full test suite could not be confirmed in this restricted environment (failures and timeout as noted
  above); verification here is the targeted escalation test file.

## Open questions / follow-ups

- Whether a future integration should surface the matched keyword in `why` or a separate audit field.
- Whether additional owner categories from the plan ("scope approvals", "settings", "product choices") should
  be added to this table in a later task.
