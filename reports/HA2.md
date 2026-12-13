# HA2 - a test that binding rules never go missing (D146 style)

Task: keep each binding safety rule stated in the always-loaded files, so a rule that quietly disappears is caught.
Scope kept: `tests/test_binding_rules_present.py` (new), one entry in `tests/mutations.json`, and this report.
`AGENTS.md` and `CLAUDE.md` are not modified.

## What changed

- `tests/test_binding_rules_present.py` (new, 29 test items): 26 exact phrases, one per binding safety rule, spread
  over `AGENTS.md` (17) and `CLAUDE.md` (9). Each phrase is parametrized; a missing phrase fails with its file, the
  phrase and the rule it identifies. A missing file fails instead of skipping. Two further tests pin the list itself
  (both files covered, 15-30 phrases, one phrase per rule, each phrase occurs exactly once, ASCII, at least 12
  characters, no surrounding whitespace, no newline) and a negative-control test proves the check bites (D26).
- `tests/mutations.json`: new entry `binding-rule-removed`. It deletes the D28 phrase
  "Gate commits on pytest's own exit code (never on a pipe's `tail`)" from `CLAUDE.md` and replaces it with a
  weaker sentence, and names `tests/test_binding_rules_present.py` as the test that must then fail.

## How the test works

`BINDING_RULES` is a list of `(file, exact phrase, rule name)` triples. The parametrized test reads the named file
and asserts the phrase is present; the failure message names both the file and the phrase (and the rule), so a
deleted or reworded rule is reported precisely. The phrase-level tests read the repository's own two binding files
only - no state, no logs, no network, no subprocesses.

Rules covered (one phrase each): no manual process termination and never unrelated processes; no elevation;
user-space installs only; a privacy-guard refusal stops the work; never read/search/print protected material; never
commit the protected lists; no client names, file names, credentials, keys, tokens or session ids in the repository;
no paid sessions or real providers in tests; no network in tests; native apps only through `native.py`; the session
purge is never run with `--apply`; honesty and no unmeasured numbers; standard library only; single writer of
`tasks.json`; push only when the owner says so; `AGENTS.md` takes precedence; never read raw worker transcripts
(`<state>/logs/`); no billed route without authorization; gate on pytest's own exit code (D28); never truncate a
durable doc; every safety gate needs a legitimate-path test (D26); Git Bash arguments via stdin; done means the
owner's route (D157).

## Decisions made alone

1. **Which phrases.** The task's examples include rules that live in the mandate/registry documents (owner-only
   commands, BACKUP2/PUSH1, `.claude/settings.local.json`), not in `AGENTS.md`/`CLAUDE.md`. I did not invent phrases
   for them; I took one phrase from each binding rule that is actually stated in these two files, including the
   nearest stated form of the push rule ("Commit locally; never push unless the owner says so.").
2. **Exactness over brevity.** Every phrase is ASCII, lies within one line, and occurs exactly once in its file. That
   keeps a legitimate re-wrap from matching a different rule and makes the mutation's `old` unique (the catalogue
   requires exactly one occurrence).
3. **A missing file fails.** `test_docs_integrity.py` skips when docs are absent in a runtime snapshot; here the two
   files are the subject, so absence fails. The mutation gate and normal suites run from a Git checkout where they
   exist.
4. **Mutation choice.** `new` must be non-empty for the catalogue checker, so the entry replaces the D28 phrase with
   a plausible weakening instead of an empty string; the phrase is still deleted, which is what the test must catch.
5. **No DECISIONS entry.** This is test-only coverage of existing rules; no runtime behaviour changes. No runtime
   module was edited (`orch.py`, `api.py`, `commands.py`, `store.py`, `dcc.py`, `gateway.py` untouched).

## Commands and results

All measured in this session.

- `python -m pytest -q tests/test_binding_rules_present.py` -> `29 passed in 1.86s`, exit 0 (0 failed, 0 skipped,
  0 errors). Run at code commit `27da7e5` while holding the project heavy lane through the broker.
- The same command at the report head `9f7797e` -> `29 passed in 0.38s`, exit 0.
- `python -m pytest -q tests/test_mutation_catalogue.py` -> `2 failed, 2 passed in 5.00s`, exit 1; both failures
  are `FileNotFoundError` launching `sys.executable` (interpreter alias, see the note below), not catalogue
  content, and neither test reads the new entry.
- `py -m pytest -q tests/test_mutation_catalogue.py` (user-space Python 3.14.10) -> `4 passed in 6.79s`, exit 0.
- `python -c "import mutation, pathlib; print(mutation.check_catalogue(pathlib.Path('.')))"` -> `[]` (all 79
  catalogue entries, including `binding-rule-removed`, apply exactly once). This is the catalogue checker directly,
  not a pytest run.
- Direct exercise of the module logic (no pytest, no lane): 26 phrases all present; the list-coverage, uniqueness
  and negative-control tests all returned normally.

Interpreter note: in this restricted run `python` is the Microsoft Store execution alias and `sys.executable`
resolves inside the run's redirected profile (`.../HA2/home/AppData/Local/Microsoft/WindowsApps/...`), which is not
an executable file, so a test that spawns `sys.executable` fails with `FileNotFoundError` (D18 virtualization). Only
the two catalogue tests that spawn pytest are affected; the catalogue file itself passes 4/4 under the user-space
interpreter (`py`, Python 3.14.10, and `requires-python = ">=3.12"`). The new test spawns nothing, so the required
run is unaffected.

Notes on the shared host lane (D144): ad-hoc pytest is refused with exit 4 while any gate, sandbox or promotion
holds the host heavy lane. This session saw the lane held continuously by a "gate run AI Development Command Center"
holder (two pids over roughly an hour) and later by a sandbox run. The passing run above was made after queueing for
the lane through the sanctioned broker (`heavy_acquire` / `heavy_release`), which is also how it was released.

## Refusal encountered

One bash call was refused by the NEXUS path boundary (message: "this location is protected by the owner's list
(another project's data); refused"), naming no location. It had bundled the lane queue, the pytest run and an
in-worktree `mutation.run` invocation with an explicit temporary path. Per the standing rules I stopped that line of
work: I did not retry it, did not use another spelling, tool, path or copy, and did not reroute. Consequence: I did
not execute the local mutation-kill demonstration myself. The catalogue entry is verified structurally
(`check_catalogue` returns no problems) and `dcc gate mutate` / the principal's mutation gate is where the
killed/survived verdict is produced.

## Limitations / open questions

- The kill verdict for `binding-rule-removed` was not executed here (see the refusal above); the structural check
  passed, and the principal's mutation gate is the evidence for the verdict.
- The full test suite was not run (the task asks for the single test file, and the host lane is a shared, busy
  resource); pytest was run on the new file and on the mutation-catalogue checker only.
- The test deliberately relies on exact text, so any future deliberate edit of a rule must update this list in the
  same change. That is the intended failure mode, not a flake.
