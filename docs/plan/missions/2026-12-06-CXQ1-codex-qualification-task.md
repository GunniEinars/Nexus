## Package CXQ1 — bounded Codex qualification task (owner mandate DEC9 §1; D96)

A deliberately small, real engineering task. It qualifies NEXUS's Codex dispatch end to end on the owner's ChatGPT
plan.

**Goal:** add edge-case tests for the Codex argv builder.

**Write scope:** create exactly one new file, `tests/test_codex_argv_edges.py`, plus your report `reports/CXQ1.md`.
Do not modify any other file.

**What to test:** `codex_adapter.build_argv` and `codex_adapter.child_env` in `src/command_center/codex_adapter.py`.
Import them the way `tests/test_codex_adapter.py` does. Write these tests:
1. The option order is `exec`, `--json`, `--sandbox workspace-write`, `-m`, `-c model_reasoning_effort=...`, `--cd`,
   then `-` last.
2. An invalid effort, a model with spaces and an empty worktree each raise `ValueError`.
3. `resume` places `resume <id>` after the options, and an invalid resume id raises.
4. `child_env` removes `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL` case-insensitively and keeps `PATH`.

Never run the real `codex`.

**Verification:** run `python -m pytest -q tests/test_codex_argv_edges.py` and confirm that every test passes. If a
behaviour differs from the list above, do not change the source: mark that test
`xfail(strict=True, reason=...)` and explain it in the report.

**Finish:** commit both files on your branch, then write the done file as described in the preamble.
