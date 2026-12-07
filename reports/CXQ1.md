# CXQ1 Codex argv edge tests

Added `tests/test_codex_argv_edges.py` using the existing `import codex_adapter as ca` convention. It checks the full option order and final stdin marker, rejection of invalid effort, model and worktree inputs, resume placement and validation, and case-insensitive removal of the credential selectors while preserving `PATH`.

I used a synthetic Windows worktree path with an internal space to check that `--cd` receives a single argv element. I parametrized the invalid inputs and the environment key spellings so pytest identifies the failing case. The tests exercise the Python builders with synthetic data. The targeted run showed no behavior differences requiring xfails.

## Verification

| Command | Result |
| --- | --- |
| `python -m pytest -q tests/test_codex_argv_edges.py` | 9 passed in 0.09s, exit 0 |
| `git rev-parse --short HEAD` | Exit 128. Git could not open the linked worktree repository metadata and returned no hash. |

The PowerShell provider failed to launch Git, so I ran the commands above using `cmd.exe` in the assigned worktree. The run conditions reserve committing for the principal. The completion receipt records `BLOCKED` with an empty `head` because the required hash could not be verified. The principal needs to resolve the hash and commit the test and report. There are no open questions about the test cases.
