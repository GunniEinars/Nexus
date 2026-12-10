# C2A — Git state of a registered project (project card)

CP2 / READY R1. Adds a read-only Git state reader for the project card: branch (or detached + short
head), dirty-file count, `origin` with a credential-free display URL, current-branch upstream and
ahead/behind, `main` and integration-branch existence and divergence, and the last fetch time.

## Files changed

- `src/command_center/gitstate.py` (new) — `state(repo, integration_branch="nexus/integration")` and
  `display_url(url)`.
- `tests/test_gitstate.py` (new) — 15 tests over disposable local repositories (no network).
- `reports/C2A.md` (this report).

No other file, config, doc or app module was touched.

## Behaviour and design decisions taken alone

- **Read-only.** Every call is `git --no-optional-locks <cmd>` through `subprocess` with a list of
  arguments, `creationflags=0x08000000` on Windows and a 20 s timeout. Nothing runs `fetch`, `pull`
  or any network command. `test_repository_is_unchanged_after_state` compares `git status`, refs,
  HEAD and the `.git/index` mtime before/after.
- **`dirty_files`** counts records from `git status --porcelain -z --untracked-files=all`: untracked
  files are expanded to individual paths, and a rename/copy record (two NUL records) counts as one
  file.
- **`remote` shape is always `{"name", "url"}`**, with `origin` and a cleaned URL when present, and
  `{"name": None, "url": None}` when there is no `origin` (the spec says "for origin if present").
  A missing remote is not an error; only command failures and structural problems go to `errors`.
- **`display_url`** strips the userinfo from `http`/`https` URLs via `urlsplit`/`urlunsplit` and
  leaves `git@host:path` and `ssh://` forms intact (there the user part is a login, not a secret).
- **Detached HEAD** is reported as `branch = "detached"` plus the short commit in `head`; an attached
  branch also carries its short `head`. A fresh repository with no commits keeps its symbolic branch
  name (e.g. `main`), has `head = None`, and reports `"repository has no commits yet"` in `errors`.
- **Not a repository / missing directory** returns the full result shape with `None` values and a
  plain-English `"not a Git repository: <path>"` error; `state()` never raises for these.
- **Upstream/ahead-behind** use `@{upstream}` and `git rev-list --left-right --count <upstream>...HEAD`
  (`left` = behind, `right` = ahead). With no upstream, both are `None`.
- **`main` vs integration** use `main...refs/heads/<integration_branch>`: `main.ahead_of_integration`
  is the main-only count, `main.behind_integration` the integration-only count, mirrored as
  `integration.ahead`/`integration.behind`. When either branch does not resolve to a commit, both
  counts stay `None` rather than guessing.
- **`last_fetch_utc`** is the UTC mtime of `FETCH_HEAD` from the git directory resolved with
  `rev-parse --absolute-git-dir` (so linked worktrees work), or `None` when the file is absent.

## Tests run (final head)

The ambient `python` in this worktree resolves to an unusable Windows Apps alias, so the required
command was run through the run's Python shim:

```
& "C:\Users\goe\.nexus-agents\dcc-auto\C2A\bin\python.cmd" -m pytest -q tests/test_gitstate.py
```

Result: **15 passed**, 0 failed, 0 skipped, 0 errors, exit code 0 (20.00 s).

The first run, before the bare-origin fix, was **1 failed, 14 passed**; the bare repo had been
initialized without `-b main`, so its HEAD pointed at `master` and the second clone had no local
`main` to push. The test now initializes the bare origin with `-b main`; the final run above is green.
No other test command was run on the final head.

## Lane

The first attempt was refused by the suite's own D144 check because a host-wide gate held the heavy
lane; it was not given up. On this attempt the broker reported `acquired: true`, the suite ran, and
the lane was released (`released: true`).

## Limitations / follow-ups

- `main` is the local branch `main`; remotes are not examined for comparison. The integration branch
  is the local `refs/heads/<integration_branch>`.
- A bare repository (no work tree) would report `git status` failure in `errors` while still returning
  branch/ref data; this path is not covered by a test.
- Linked worktrees are handled for `FETCH_HEAD` via `--absolute-git-dir` but not tested separately.
- One attempted temporary-script location was refused by the NEXUS path boundary. Per the standing
  rules I did not reroute it; the module was instead sanity-checked read-only against this worktree
  (`branch=c2a-git-state`, `dirty_files=2`, upstream in sync), and the disposable repositories used
  by the test suite are created under the suite's own temp root.
- The project card is not wired to `gitstate.state()` here: the task restricted changes to the two
  new files and this report.
