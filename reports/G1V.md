# G1V — receipt verifier (a worker's own claims and whether its tests exercise the change)

## What changed and why

- **Added `src/command_center/receipt_check.py`** (standard library only, read-only, no LLM): the independent check the
  merge gate does not make. It parses pytest's final summary line, decides which claimed commands are safe to repeat,
  repeats them through an injected `runner`, and compares the observed counts with the receipt. It also flags tests
  that patch a changed module itself and changed modules no supplied test imports. Summary lines:
  - `parse_pytest_summary(text)` — counts for `passed, failed, skipped, xfailed, xpassed, errors, deselected,
    warnings` from the last pytest summary line (missing kinds 0; `None` when there is no such line). Handles
    `-q` (`12 passed in 3.1s`), decorated (`=== 3 failed, 10 passed, 2 skipped in 4.00s ===`), all kinds, the
    `error`/`errors` and `warning`/`warnings` spellings, minute durations (`1m23.45s`), ANSI colour codes, and
    `no tests ran in 0.01s` (all zeros).
  - `rerunnable(command)` — argv only for a plain pytest run (`python -m pytest ...`, `py -m pytest ...`,
    `pytest ...`) and `None` for anything with a shell operator (``| ; & > < ` $(``), a newline, another program, or
    another interpreter. The interpreter is normalised to the literal `"python"`.
  - `rerun(commands, runner)` — calls the injected `runner(argv) -> (exit_code, text)` once per rerunnable command and
    parses the output; non-rerunnable commands are listed with `"not rerun: not a plain pytest command"`. A runner
    that raises is recorded, not propagated.
  - `mocks_changed_code(changed_files, test_texts)` — plain sentences for test files that patch a changed module
    itself (`monkeypatch.setattr(<mod>, ...)`, `monkeypatch.setattr("<mod>.`, `mock.patch("<mod>.`,
    `patch.object(<mod>, `).
  - `untested_changes(changed_files, test_texts)` — changed `src/command_center/<mod>.py` files no supplied test
    imports (`import <mod>`, `from <mod> import`, `command_center.<mod>`, `from command_center import <mod>`,
    including comma lists such as `import foo, <mod>`).
  - `verify(receipt, changed_files, test_texts, runner)` — `{"ok", "findings", "observed"}`; `ok` is True only when
    there are no findings. Findings: a claimed command fails on rerun; fewer passes than claimed; any
    failure/error on rerun; more skipped/xfailed than claimed; counts claimed but no rerunnable command; no tests in
    the receipt; a test mocks changed code; a changed module is untested.
- **Added `tests/test_receipt_check.py`** — 83 tests (`fake runner` with an asserted call list) covering the honest
  path, each finding on its own, every parser form, every refusal, and the "nothing is executed" case.

## Decisions made alone (and why)

1. **`rerun` result shape.** `{"results": [item, ...]}`, one item per command in order, with a stable shape:
   `{"command", "argv", "exit_code", "counts"}` for a rerun and additionally `"note"` for a refused one
   (`argv`/`exit_code`/`counts` are `None`). Uniform items are easier for the principal to consume than two lists.
2. **Bare `pytest` becomes `python -m pytest ...`.** Replacing the interpreter with the caller's literal `"python"`
   only makes sense for the `python`/`py` forms; for a bare `pytest` the runnable equivalent through an interpreter
   is `python -m pytest`. This is the only interpretation that actually runs the test.
3. **Newline is refused in addition to the listed operators.** A newline is a command separator in every shell, so a
   multi-line claim is not a plain pytest run.
4. **Counts are `None` when a rerun prints no summary.** A command that exits 0 but prints no summary is not silently
   treated as "0 passed" (which would be a false finding); comparisons that need counts are skipped for it.
   `observed.counts` aggregates only reruns that produced a summary.
5. **Claims are compared per receipt entry.** A claimed count belongs to its own command; otherwise a receipt with a
   non-pytest command plus a pytest command would compare unlike totals. `observed` still aggregates all rerun counts.
6. **Strict full-line summary matching after stripping `=` and ANSI codes.** This avoids matching a traceback or test
   output that merely mentions "passed in ...". pytest's own final line always has this shape.
7. **Import detection by text, not AST.** `test_texts` are supplied snippets and may not parse; the four listed forms
   are matched with word boundaries. A comma list (`import foo, <mod>`) is treated as importing `<mod>`.
8. **Mock detection exactly as specified** (the four forms), whitespace tolerant, stable order (sorted test paths,
   changed-file order). Widening to `mocker.patch` is deliberately left out; it can be added when the principal needs
   it.
9. **`untested_changes` returns repository-relative paths** (forward slashes, normalised from Windows input) in the
   order changed; `verify` turns each into a plain sentence.
10. **No `docs/DECISIONS.md` entry.** The assignment says to commit only scoped files plus this report and the
    principal wires the module. When it is wired into a worker-done activation, add a numbered DECISIONS entry
    (D169+) describing the receipt check and its findings.

## Commands and tests run (this session, final head content)

- `python -m pytest -q tests/test_receipt_check.py` → **83 passed in 0.62s** (exit 0). This is the run on the exact
  file content committed below.
- The first run of the same file found two real bugs and failed: `1 passed, 2 failed, 3 skipped, 4 xfailed,
  5 xpassed, 6 deselected, 7 warnings in 1.00s` raised `KeyError: 'deselected'` (kind map missed `deselected`), and
  `import foo, receipt_check` was not recognised as importing `receipt_check`. Both were fixed before the 83-pass run.
- `python -m py_compile src/command_center/receipt_check.py tests/test_receipt_check.py` → exit 0.
- Control-character scan of both new files (the `test_docs_integrity` rule) → `[]` (no hits).
- The repository's smoke tests (`tests/test_docs_integrity.py`, `tests/test_mutation_catalogue.py`,
  `tests/test_kilo_isolation.py`) and the full suite were **not run**: every `python -m pytest` attempt was refused by
  `tests/conftest.py` (D144) because a merge gate, a sandbox or another gate held the host heavy lane, and a 15-minute
  wait for a free window found none. The module adds no reference to the global Kilo folder and no control
  characters, so those checks are not expected to change; the principal's merge gate reruns the full suite.

## Limitations

- `shlex.split(posix=True)` treats a backslash as an escape, so a receipt command with Windows backslash path
  separators (`pytest tests\test_a.py`) would be tokenised wrongly. All observed worker claims in this repository use
  forward slashes; the caller can also pass its own argv. This is the one place the plain-run detection is narrower
  than a raw command line.
- `verify` has no LLM and cannot judge whether a passing test is meaningful beyond the two mechanical checks asked
  for (mocking the changed module, no import at all).
- A test that only mentions `import <mod>` in a comment or string counts as importing it; this is the documented
  text-matching behaviour of the specification, not AST-level proof.

## Open questions

None blocking. Follow-ups for the principal: wire `verify` into the worker-done activation with a Low sandbox
`runner`, and add the DECISIONS entry when wired.
