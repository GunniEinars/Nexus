# C3A — Merge engine for integration branch → main (CP3, R13)

## What changed and why

Added `src/command_center/integrate_flow.py` (standard library only, `git` invoked as a list through `subprocess`
with `creationflags=0x08000000` on Windows; never `shell=True`). It is the engine the principal will wire to the
owner's approval (D137): NEXUS merges the project's integration branch into `main` in the owner's local repository,
detects conflicts before touching anything and can never silently overwrite the owner's own work.

The module provides:

- `check_ref(name)` — refuses a name that a leading `-` or `git check-ref-format --branch` rejects.
- `status(repo, integration, main="main")` — `ahead`/`behind` from
  `git rev-list --left-right --count <main>...<integration>` (integration ahead = its own commits, behind = commits
  it lacks from main), `main_checked_out` (symbolic HEAD), `dirty` (`git status --porcelain`, untracked included) and
  `conflicts` (file names from `git merge-tree --write-tree -z --name-only`, which computes a tree only and touches
  neither index nor worktree). Refuses clearly when git is older than 2.38.
- `merge(repo, integration, main="main", *, message, author_name, author_email, committer_name, committer_email,
  trailers, expected_main=None)` — re-runs the conflict check and refuses with the file list; refuses a dirty
  checkout of `main`; builds the merge commit with `merge-tree --write-tree` + `commit-tree -p <old main>
  -p <integration>` using the caller's message, `git interpret-trailers` output and the given author/committer
  (`GIT_AUTHOR_*` / `GIT_COMMITTER_*` environment, which override config); advances `main` with
  `git update-ref refs/heads/<main> <new> <old>` (compare-and-swap); and, when `main` is the clean checkout, brings
  the working files up to date. Returns `{"merged": True, "commit", "files_changed"}` or
  `{"merged": False, "reason", "conflicts"}`; every refusal leaves refs, index and files untouched.

Added `tests/test_integrate_flow.py` (pytest, 16 tests on temporary repositories) covering the legitimate path and
every refusal (D26): the two-parent commit with trailers and identities and the updated checkout; status counts;
conflicts reported with refs/tree/status/file unchanged; a stale expectation after the owner moved `main`; a move
during the merge caught by the compare-and-swap; a dirty checkout (untracked and modified); `main` not checked out
(ref-only advance, side checkout untouched); invalid ref names at `check_ref`, `merge` and `status`; and that every
git call is an argv list without a shell.

## Decisions made alone

- **Ordering for the checked-out case.** The ref is advanced first with the compare-and-swap `update-ref`, then the
  worktree/index is updated with `git read-tree -m -u <old> <new>`. `git merge --ff-only <new>` cannot be used after
  the ref moved (it is already at `<new>`), and running it before the CAS would mutate the checkout even if the owner
  moved `main` in between. `read-tree` is the two-tree update and refuses on its own if local changes would be lost.
  If it fails (the owner edited a file between the dirty check and the update), the index and working files are left
  exactly as they are and only the ref is moved back with the CAS `update-ref <old> <new>`; nothing is reset, so the
  owner's edit survives. If that CAS also fails (`main` moved again), nothing is touched and the refusal says `main`
  was left at the merge commit and the checkout needs the owner's attention, including the merge commit id.
- **`expected_main` keyword.** The task's listed signature has no way to pass the expectation captured at check time,
  so `merge` takes an optional keyword-only `expected_main`. When given and different from current `main`, the merge
  is refused up front ("moved since the check"); the final `update-ref` still CASes against the resolved old value,
  which is what catches a move made *during* the merge. The test for the mid-merge race monkeypatches the
  conflict-check seam so the owner commits after the check and before the CAS.
- **`status` raises `Refused` for an invalid ref name or old git; `merge` returns a refusal dict.** `status` has no
  `merged` shape, so a programming/owner error is raised; `merge` is the operation the app calls, so all of its
  failures are uniform refusal dicts with `conflicts`.
- **Parsing `merge-tree -z` output.** With `-z` the output is the merged tree OID, then the conflicted file names
  (NUL-terminated) up to the first empty NUL field, then informational messages. Only that first section is read, so
  conflict messages with spaces/newlines can never be mistaken for file names. Exit 1 is conflicts; any other
  nonzero exit is raised as a clear error.
- **Trailer validation.** Trailer names must match `[A-Za-z0-9][A-Za-z0-9-]*` and values must be a single line, so a
  caller value cannot inject extra trailers or a blank line into the commit message.
- **Dirty means any `git status --porcelain` entry**, including untracked files, as the task requires; a refused
  merge therefore never overwrites an untracked file either.
- **Trailers are added with `git interpret-trailers --trailer "Name: value"` reading the message on stdin**; this is
  git's own formatting (blank line before the trailer block) rather than hand-written message text.

## Commands and results

Run from the worktree `C:/Users/goe/.nexus-agents/dcc-auto/C3A/repo` with git 2.52.0.windows.1, Python 3.12:

- `python -m pytest -q tests/test_integrate_flow.py` → **17 passed** in 30.06s after the review fix below (and 16
  passed before it, including a post-commit run on head `2f01bef`). That 17-pass run used exactly the
  `src/command_center/integrate_flow.py` and `tests/test_integrate_flow.py` bytes committed at the fix head; only
  this report changed afterwards.
- **Post-commit reruns were refused by the host heavy lane (D144).** After the fix commit, every attempt to rerun the
  same command exited 4 with "the host heavy lane is held by gate/promote ... ad-hoc tests wait for it", for about an
  hour across `GATE-…`, promote `be2b9d733a36` (update build) and further gates. Per the standing rule the refusal
  was not worked around; the earlier 17-pass run on identical code stands as the receipt, and the principal's gate
  re-runs it at Medium.
- `python -m pytest -q tests/test_integrate.py` (existing scope-gate tests) was attempted while the principal's merge
  gate held the host heavy lane and was refused by `tests/conftest.py` (D144, exit 4) — no result to report.
- `python -m pytest -q` (whole suite) was attempted before that gate started and had to be aborted at the 15-minute
  timeout at 35% with many failures. It ran concurrently with `GATE-12b2413dd877` (D144 exists precisely to prevent
  that), so its failures are not evidence about this change and are **not** claimed as passing or failing results.
  The targeted suite and the existing `tests/test_integrate.py` are the relevant checks for this task.

## Review fix 1 — never reset the owner's working tree

Review of head `2f01bef` found that a failed `read-tree -m -u <old> <new>` was followed by
`git read-tree --reset -u <old>`, which discards index and working-tree changes; an owner edit made between the dirty
check and the update would be silently destroyed. The `--reset` call is removed. On a failed update the engine now
touches no index entry and no working file: it only moves the ref back with the compare-and-swap
`git update-ref refs/heads/<main> <old> <new>` and refuses with a plain-English reason that the checkout changed
during the merge and nothing was overwritten. If that compare-and-swap also fails (`main` moved again), nothing is
reset; the refusal says `main` was left at the merge commit and the checkout needs the owner's attention, and names
the merge commit id. The module docstring (point 6) now describes this instead of claiming a worktree rollback.

New test `test_an_owner_edit_after_the_dirty_check_is_never_reset` monkeypatches `integrate_flow._porcelain` so the
dirty check reports clean while it writes `owner edit\n` into `base.txt`, a tracked file the merge changes. It asserts
the result is `merged: False`, the file bytes are exactly `b"owner edit\n"`, `refs/heads/main` is back at the old
commit, and `git status --porcelain` still shows the owner's modification.

## Limitations and open questions

- A detached HEAD sitting on the same commit as `main` is reported as "main not checked out", so the ref is advanced
  without touching that worktree. A linked worktree that has `main` checked out is likewise not updated; only the
  repository `repo` is inspected, as specified.
- When the working-tree update fails and the CAS back also fails, `main` stays at the merge commit by design (never
  reset); no test drives that double-failure path, but it is reported to the owner as needing attention.
- Wiring into `api.py`/`orch.py`/the app and the D137 approval decision record are outside this task's allowed files;
  the principal wires the engine and records the behaviour change in `docs/DECISIONS.md`.
