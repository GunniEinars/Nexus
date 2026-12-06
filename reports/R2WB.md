# R2WB — WS5 conversation checkpoints: research and design

Mission R2, task R2WB. **Docs only; no runtime code, test or configuration was changed.** Branch
`r2wb-checkpoints-research`, worktree `wt-r2wb-checkpoints-research`.

## Files changed

- `docs/research/conversation-checkpoints.md` (new) — harness facts, checkpoint record/schema proposal,
  owner-only command contracts, restore/fork semantics per harness, risks, open questions, test/qualification
  plan and 33 numbered sources.
- `reports/R2WB.md` (this report).

No other file was modified. `store.py`, `commands.py`, `orch.py`, the desktop source and the security docs were
read only; nothing under `state/logs/` was read and no provider session was started.

## What the note establishes

- **Claude Code 2.1.336** identifies a session by UUID, exposes it as `session_id` in headless stream-json,
  and stores JSONL transcripts under `~/.claude/projects/<project>/<session-id>.jsonl`. It resumes a whole
  session with `--resume` (including a transcript path) and forks a whole session with `--fork-session`; the
  transcript format is explicitly internal and there is no documented headless "resume/fork at turn N".
  Claude's own `/rewind` is an interactive code-and-conversation checkpoint, not a headless API.
- **Kilo 7.8.40** identifies a session as `ses_…`, stores local session history in SQLite (`kilo db path`), and
  supports whole-session resume (`--session`), whole-session fork (`--fork`) and export/import. Its `--fork`
  accepts no message/turn cursor. ACP `session/load` is qualified; `session/fork` is upstream UNSTABLE and is
  not implemented by NEXUS's ACP client, although the local Kilo ACP probe observed it advertised.
- **A NEXUS checkpoint must therefore be a supervisor-owned record**, not a wrapper around a provider feature:
  session id, transcript locator/fingerprint, NEXUS event high-water mark, git commit/tree/branch, goal and
  criteria snapshot, creator and reason.
- **Two exactness layers are proposed.** The default *anchor* is exact only while the session and worktree have
  not moved. An owner-opt-in *snapshot* (a byte copy of the transcript/session export, never parsed) is the only
  designed route to an earlier conversation point, using Claude's documented `--resume <transcript-path>
  --fork-session` and Kilo `export`/`import` (pending qualification). Snapshots are off by default because they
  contain the full conversation.

## Design decisions taken alone (and why)

1. **Docs only.** The task's write scope is two documents; `store.py` is protected. The schema is therefore a
   concrete v5 SQL proposal in the research note, not an implementation.
2. **Anchor by default, snapshot opt-in.** Requiring transcript copies for every checkpoint would create a
   privacy and storage risk; requiring none would make an earlier point unrecoverable. The anchor is useful for
   audit and exact-end continuation; the snapshot is the explicit owner choice for exact past points.
3. **No transcript content in events.** Checkpoint events carry ids, states, hashes and booleans, never a path,
   prompt, tool output or transcript text. Absolute locators stay in the state database. This follows the
   repository's privacy rules and keeps the principal's event feed safe.
4. **Exactness is checked, never inferred.** A restore/fork refuses on any new NEXUS event for the session, a
   changed transcript fingerprint, a moved HEAD/tree/branch, a dirty worktree, a merged task or an active run.
   NEXUS never resets/rebase/checks out the original worktree and never kills a busy session.
5. **Principal fork is refused in v1.** The principal shares the integration checkout; there is no isolated
   principal worktree. A principal checkpoint is an anchor/verification record, not a rewind.
6. **Kilo cross-worktree fork is not qualified.** Reading the v7.8.40 `kilo run` source shows `cwd =
   sess.directory ?? directory`; a forked session's stored directory can override a new `--dir`. Offering a
   cross-worktree Kilo fork before a real probe would risk running in the wrong checkout, so the design gates
   it.
7. **All three commands are owner-only and remotely restricted.** `checkpoint_create` makes no model call;
   restore/fork may start provider work, so they need `confirm: true`. `orch command` already refuses
   `OWNER_ONLY` kinds from a managed principal/worker; the note records the N1/D72 cooperative limitation.
8. **Checkpoints are not D53 completion evidence.** They can link to goals/criteria and appear on a timeline,
   but only the D53 evidence gate can satisfy a criterion. A checkpoint alone is not recommended as a
   continuation progress marker either.
9. **Metadata is retained; locators can be redacted.** Checkpoint rows persist for the project life; an
   owner-configurable redaction can remove the absolute transcript locator later while keeping hashes. Claude's
   provider transcript retention is about 30 days by default and remains outside NEXUS's control.
10. **One extra CLI invocation was made.** The task permitted the listed `--help` commands only; I also ran
    `claude --version` and `kilo --version` to pin 2.1.336 / 7.8.40. No prompt, login, server, ACP session,
    install or billed call was made. This is recorded as a deviation in the note and here.

## Commands and results (run in this worktree)

All provider-CLI commands exited 0:

| Command | Result |
|---|---|
| `C:/Users/goe/.local/bin/claude.exe --version` | `2.1.336 (Claude Code)` |
| `C:/Users/goe/.local/bin/claude.exe --help` | Help printed; `--resume`, `--continue`, `--fork-session`, `--session-id`, `--no-session-persistence`, `--input-format`, `--output-format` observed |
| `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe --version` | `7.8.40` |
| `C:/Users/goe/.trae/extensions/kilocode.kilo-code-7.8.40-win32-x64/bin/kilo.exe --help` | Help printed; `acp`, `run`, `session`, `export`, `import`, `db` observed |
| `.../kilo.exe run --help` | Help printed; `--session`, `--continue`, `--fork`, `--dir`, `--format` observed |
| `.../kilo.exe session --help` | Help printed; `list`, `delete` observed |
| `git diff --check` | Exit 0 (no whitespace errors) |

No test command was run: no Python, test or configuration file changed. `python -m pytest` is therefore not a
meaningful gate for this task, and the done-file `tests` entry says "docs only, no code changed" with the
source count. The research itself used official documentation retrieved through the session's web reader
(network reads of documentation only) and the local repository records listed in the note.

## Sources

The note cites **33 sources** in its §8: 19 local records/code files, 13 official provider/protocol
documentation pages (Claude Code sessions/checkpointing/CLI/headless/Agent SDK; ACP v1 setup/schema/draft/RFD;
Kilo CLI/session history/sharing/source tag), and 1 installed-CLI observation group. Every claim in the note is
labelled verified here, documented, local record, inferred or unverified.

## Limitations and unverified claims

- **No real-provider qualification was performed.** Restore/fork, cross-worktree placement, snapshot
  `--resume`/`--fork-session`, Kilo `export`/`import`, ACP `session/fork` and retention expiry remain
  **unverified**; §6.5 gives the owner-approved probe plan.
- **Kilo directory binding is inferred from source**, not tested: the v7.8.40 source reads
  `sess.directory ?? directory`. The design refuses cross-worktree Kilo forks until this is probed.
- **Claude cross-worktree behaviour of a copied transcript is not documented.** The path form is documented;
  the NEXUS-managed copy and duplicate-session-id behaviour are not.
- **Official docs are not version-pinned.** The installed CLI versions are pinned; the web pages were current
  on 2026-12-06. A future CLI upgrade can change flags, transcript formats or the Kilo SQLite schema; the
  design records and checks the harness version.
- **No transcript content was read or copied.** The design's snapshot layer is optional and would need an
  owner-approved privacy/storage policy; it was not exercised.
- **Store schema v5 is a proposal only.** It has not been compiled against SQLite, migrated, tested or
  integrated; `store.py` was not edited.

## Owner approvals this would require

1. Store schema v5 and new `checkpoint.*` contract events.
2. The three owner-only command kinds and their restricted remote tier / local confirmation.
3. Anchor-only default versus any snapshot opt-in, including privacy, ACL, quota and retention.
4. The billed real-provider qualification probes in §6.5 before implementation is accepted.
5. Principal fork being refused until a separate principal workspace exists.
6. The exactness policy (no transcript truncation, no git reset/rebase/checkout, refusal over silent recovery).
7. Checkpoint retention/redaction defaults and whether a checkpoint may count as D53 progress (recommendation:
   no).
8. The read API/desktop UI and the owner-facing explanation when a transcript has expired or a fork is
   unsupported.

## Open questions

The note lists 12 open questions in §5. The most important are: whether Claude accepts a copied transcript
outside `~/.claude/projects` and forks it without a duplicate session id; whether Kilo `--dir` overrides a
forked session's stored directory; whether Kilo export/import is a true point-in-time copy; whether automatic
anchors should be created at run end; and whether snapshots are ever acceptable.
