# Safe integration of untrusted agent clones (owner mandate ISO §5; D73)

Implementation: `src/command_center/safeint.py`. Tests: `tests/test_safeint.py`. **Status:** implemented and tested
in isolation; not yet wired into the supervisor (the Mode 1 prototype will use it); not security-qualified.

## Threat

In Mode 1 the agent clone is written by a Low-integrity agent. Its working tree and its `.git` are both
attacker-controlled:
- config: `core.fsmonitor`, `core.pager`, `core.editor`, aliases, `includeIf`, `uploadpack.*`, filter and diff
  drivers;
- hooks;
- `.gitattributes` (filters, LFS, `eol` and `ident` rewriting);
- `.gitmodules` and gitlinks;
- symlinks and reparse points;
- unsafe or reserved path names;
- forged refs.

Git's own documentation says Git commands must not be run inside an untrusted `.git`.

**Rule:** the supervisor never runs Git in the clone's directory at Medium. That covers `status`, `diff`, `log` and
`commit`. Our test shows that plain `git status` there runs a planted `core.fsmonitor` payload.

## Procedure

1. **Fetch through a Low `upload-pack`.**
   - `git fetch --no-tags --no-recurse-submodules --force --upload-pack=<lowil wrapper> file://<clone>
     +refs/heads/<branch>:refs/nexus/incoming/<task>`.
   - The wrapper starts `git upload-pack` at Low integrity with a minimal environment (no secrets). Whatever the
     clone's config or hooks cause runs at Low.
   - The Medium side receives a pack stream, checked with `fetch.fsckObjects`/`transfer.fsckObjects`, which is the
     same trust boundary as fetching from any remote.
   - Branch and task names are validated against `[A-Za-z0-9][A-Za-z0-9._/-]*`, with no `..`.
2. **Inspect objects, not files.** `git diff-tree -r -z --no-renames --no-ext-diff --no-textconv base ref` in the
   trusted repository. The change is refused when it contains:
   - a symlink (mode 120000);
   - a gitlink (160000);
   - `.gitmodules`, `.gitattributes`, `.lfsconfig`, `.gitconfig` or `.mailmap`;
   - `.git`, `.` or `..` path components, control characters, `: * ? " < > | \`, or DOS device names;
   - a path over 400 characters;
   - any path outside the task's write scope (the `reports/` folder is allowed);
   - more than 200 commits.
3. **Merge in the trusted checkout** with `core.hooksPath=NUL`, `core.fsmonitor=false`, `submodule.recurse=false`,
   `core.symlinks=false`, LFS filters off (`GIT_LFS_SKIP_SMUDGE=1`) and no external diff. Nothing is merged when
   inspection fails.

Only committed work is integrated. Uncommitted changes in the clone are ignored.

## What it does not guarantee

- The **content** of in-scope files can still be malicious code. That is reviewed by the principal and the owner and
  covered by tests. Tests run at Low in Mode 1, never at Medium.
- Pack-parsing vulnerabilities in Git itself are out of scope. Keep Git updated.
- A repository whose own trusted configuration defines filters (for example LFS) needs its own review before Mode 1
  use.

## Tests (D26: each refusal is paired with the legitimate path)

- A legitimate in-scope commit is fetched, inspected and merged.
- A planted `core.fsmonitor`/`uploadpack.packObjectsHook` payload does not run during integration. Positive control:
  plain `git status` at Medium inside the clone does run it.
- Each of the following is refused, and HEAD is unchanged: symlink, gitlink, `.gitattributes`, `.gitmodules`, an
  out-of-scope path.
- Unsafe branch names are refused.
