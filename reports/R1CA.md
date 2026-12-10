# R1CA — create a brand-new local project (READY R1c)

Date: 2026-12-09
Branch: `r1ca-new-project` (from `main`)
Status: complete, awaiting review.

## What changed

- `src/command_center/newproject.py` (new) — `TEMPLATES`, `validate()`, `create()`, and the two failure exceptions.
  Standard library only; `git` runs through `subprocess.run` with list arguments and
  `creationflags=0x08000000` on Windows.
- `tests/test_newproject.py` (new) — 50 tests under `tmp_path`: every template, every validation problem, the
  refusals untouched, the mid-way failure cleanup, and the legitimate paths (D26).
- `reports/R1CA.md` (this report).

Nothing else was touched: no `dcc.py`, `api.py`, `orch.py`, app or documentation change. Registering the project with
NEXUS and creating a GitHub repository are explicitly out of scope and no network/GitHub call exists here.

## Behaviour

### `TEMPLATES`

Six `.gitignore` starters: `python`, `node`, `android` (Gradle/Android Studio), `rust`, `dotnet`, `generic`. Every
one includes `.DS_Store`, `Thumbs.db`, `.vscode/` and `.idea/`, plus the ecosystem's common build, cache,
environment and secret entries (for example `__pycache__/` and `.venv/`; `node_modules/` and `.env`; `.gradle/`,
`local.properties` and `*.keystore`; `/target/`; `bin/`, `obj/` and `.vs/`). No downloads and no network.

### `validate(parent, name) -> list[str]`

Plain-English problems; an empty list means allowed:

- name must fully match `[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}` (1–64 characters; `fullmatch`, so a trailing newline
  cannot slip through);
- the name must not end with a space or a dot;
- the name must not be a Windows reserved name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`,
  case-insensitive; also the stem before a dot, so `CON.txt` is refused);
- the parent must exist and be a folder;
- the target must not exist, or must be an empty folder (an existing file, a symlink, and a non-empty folder are
  separate problems);
- `git rev-parse --is-inside-work-tree` runs in the parent; `true` means the parent is inside an existing work tree
  and the target is refused. A missing `git` is reported as a problem, not raised.

### `create(parent, name, *, template="generic", description="", author_name, author_email, default_branch="main")`

Runs `validate` first (plus an unknown-template problem) and raises `ProjectRefused` with `.problems`; nothing is
created. Otherwise it makes the folder (or reuses an existing empty folder), runs
`git -c init.templateDir= init -b <default_branch>`, writes `.gitignore` and `README.md`, stages both files and makes
the single commit `Start <name>`. The author and committer both come from `GIT_AUTHOR_*`/`GIT_COMMITTER_*`
environment variables; no `git config` command is run. Returns
`{"path": <absolute string>, "branch": <actual branch>, "commit": <full SHA>, "files": [".gitignore", "README.md"]}`.

`README.md` is `# <name>\n`, plus a blank line and the stripped description when one is given. `description` is
optional and does not appear when empty.

Failure handling: any exception after the folder step triggers a best-effort rollback and then
`ProjectCreationFailed` naming the original error. A folder this call created is removed (read-only git files cleared
with a bounded retry). A folder that existed empty before the call is only emptied of the `.git`, `.gitignore` and
`README.md` this call created, never deleted; an unrelated sibling is never touched.

Git hardening: `GIT_CONFIG_NOSYSTEM=1`, no inherited `GIT_DIR`/`GIT_WORK_TREE`/`GIT_CONFIG*`/index overrides,
`GIT_TERMINAL_PROMPT=0`; `git init` with `-c init.templateDir=` (no user template hooks or files), commit with
`-c core.hooksPath=`, `-c commit.gpgsign=false` and `--no-verify`. Global and system config are never written.

## Decisions made alone, with reasons

1. **Refusal is an exception, not a return value.** `create()` returns a dict only on success, so
   `ProjectRefused(ValueError)` carries `.problems` for the caller (the future app) to display. This mirrors the
   repository's `IntegrationRefused`/`CheckpointRefused` pattern.
2. **`files` holds committed repository-relative paths**, read back from `git ls-files` rather than hard-coded. It
   proves the commit contains exactly what the function reports.
3. **`branch`/`commit` are read back from Git**, not echoed from arguments, so the result reflects what actually
   happened (`HEAD` is the branch Git created and the commit it made).
4. **An existing empty folder is reused and preserved on failure.** Deleting a folder the call did not create would
   violate "never delete anything that existed before"; only this call's known artifacts are removed.
5. **Reserved-name check also examines the stem before the first dot.** `CON.txt` is just as unusable as `CON` on
   Windows; the task's list is still enforced exactly for the full name.
6. **Normalize line endings to `\n`** for the starter files; the content is identical on every platform and Git's
   `core.autocrlf` remains the owner's choice at commit time.
7. **Commit signing is disabled and hooks are bypassed** (`commit.gpgsign=false`, `core.hooksPath=`, `--no-verify`).
   Creating a project must not depend on, or execute, the user's global signing/hook setup. This does not modify any
   configuration.
8. **No `docs/DECISIONS.md` entry was added.** The assignment restricts the commit to the two source files and this
   report; the principal should record the R1CA/R1c decision (and the app wiring point) when integrating.

## Tests run and results (this worktree)

Environment: Windows, Python 3.12.10, `git version 2.52.0.windows.1`.

1. `python -m pytest -q tests/test_newproject.py`
   → `50 passed in 22.28s`, exit `0`. (Run before the final small rollback-cleanliness tweak.)

2. `python -m pytest -q tests/test_newproject.py` (final code state)
   → `50 passed in 20.26s`, exit `0`.

The assignment's Run command is the targeted file; the whole suite was not run for this isolated new module (nothing
imports it, and the principal re-runs tests per D8).

The 50 cases cover: all six templates (files, branch, one commit, author and committer from the environment, clean
tree, global identity ignored and unchanged, user template hook neither copied nor run); every validation problem
(name form, trailing space/dot, reserved names, missing parent, file parent, non-empty target, file target, parent
inside a work tree); legitimate names and an existing empty folder; an existing non-empty folder refused untouched;
an unknown template refused with nothing created; and a monkeypatched failing commit that removes only the new folder
while a pre-existing sibling and a pre-existing empty folder survive.

## Waiting and refusals

- The host heavy lane was held by a merge gate (D144), so `pytest` refused to start repeatedly with "the host heavy
  lane is held by gate run …; ad-hoc tests wait for it". I waited (repeated 60 s and 300 s blocking waits) and reran;
  I did not set `NEXUS_IN_HOST_LANE` or otherwise bypass D144. The suite is short, so it ran without taking the heavy
  lane once the gate released it.
- One early diagnostic attempt to create a scratch probe folder under the run's temporary area was refused by the
  privacy/path guard as a protected location. I stopped that line immediately and did not retry with another path or
  tool; all later test work used pytest `tmp_path` only.
- The first attempt to write this report was also refused by the same protected-location guard because the draft
  repeated the refused probe path. The literal is omitted here; writing the report then succeeded through the same
  normal file tool, and the guard was not bypassed.

## Limitations and follow-ups

- The module is intentionally not imported or exposed by `dcc.py`, `api.py`, `orch.py` or the desktop app (scope).
  The principal/app step that calls `create()` and then registers the project is follow-up work.
- `validate()` calls `git rev-parse` even when the name is already invalid, to report all problems at once; this is
  cheap but means creating a project still requires `git` on `PATH`.
- The rollback removes read-only git files with `shutil.rmtree(onerror=...)` (consistent with `orch.remove_tree`);
  Python 3.12 marks `onerror` deprecated but it remains functional. A future runtime change should switch to `onexc`.
- No real application/UI run was possible here; the API/app wiring and owner-visible flow belong to the principal's
  integration.
