# Checkpoint restore, resume and fork per harness (R16B)

Design and harness research for mission R16, task R16B. **Docs only; no runtime code was changed by this task.**
Accessed **2026-12-07**. It executes owner mandate GROQ §6/§7 (as delegated by the NEXUS principal; this note is
not itself an owner mandate).

Read for this note: `src/command_center/checkpoints.py` (`validate_restore`, `validate_fork`, `plan_restore`,
`plan_fork`, the reason codes and the `checkpoint_operations` schema), `src/command_center/transcripts.py`,
`docs/research/conversation-checkpoints.md`, and D107 in `docs/DECISIONS.md`. Companion evidence lives in
`docs/research/antigravity.md`, `docs/research/codex.md`, `docs/research/acp.md` and
`docs/operations/EVIDENCE.md`.

Evidence labels:

- **verified here** — produced by a command run in this session. Only `--help` and `--version` of the installed
  CLIs were run; **no model/provider inference, prompt, session, login, install or network API call** was made.
- **documented** — official provider documentation, with URL/access date.
- **local record** — a versioned project record read here but not re-run.
- **inferred** — a conclusion drawn from documented facts, CLI help or source; not a provider guarantee.
- **unverified** — not established by help, source or documentation reachable here.

The one non-obvious operational detail observed here: `agy --help` **waits on an open stdin pipe**; with stdin
closed (`< /dev/null`) it returns the full help and exits 0. Every `agy` invocation below used closed stdin.

---

## 1. What was run, and what is read-only

Installed CLIs on this workstation and the exact commands run (**verified here**, all exit 0 unless noted):

| Harness | Version | Commands |
|---|---|---|
| Claude Code | `2.1.336 (Claude Code)` | `claude.exe --version`; `claude.exe --help` |
| Kilo | `7.8.40` | `kilo.exe --version`; `kilo.exe --help`; `kilo.exe run --help`; `kilo.exe session --help` |
| Antigravity (`agy`) | `1.5.25` (`--version`) | `agy.exe --version`; `agy.exe --help`; `agy.exe help conversations`; `agy.exe conversations list --help` |
| Codex | **not installed** | no `--help`/`--version`; `where codex`, the npm global root, `~/.codex`, `~/.cargo/bin` and the Scoop shims contain no `codex` executable. |

Codex facts below therefore come only from the official OpenAI documentation (and the pinned open-source record in
`docs/research/codex.md`), and are labelled **documented**. A Codex `--help` was not run and is not claimed.

No provider session, prompt, login, server or billed call was started. The provider transcript stores were not
opened or parsed; this note adds no transcript content.

---

## 2. Capability matrix

| Harness | Resume conversation (headless) | Fork conversation (headless) | Rewind to an earlier turn (headless) | NEXUS support |
|---|---|---|---|---|
| **Claude Code 2.1.336** | `claude -p --resume <id>` / `--continue` | `claude -p --resume/--continue --fork-session` | **No.** `/rewind` and `/branch` are interactive only | resume **supported**; fork **partial** (whole-session; cross-worktree unqualified); rewind **unsupported** |
| **Kilo 7.8.40** | `kilo run -s/--session <id>` / `-c/--continue` | `kilo run --session/--continue --fork` | **No.** `/fork` "from message" and `/timeline` are interactive only | resume **supported**; fork **partial** (whole-session; cross-worktree unqualified); rewind **unsupported** |
| **Codex (not installed)** | `codex exec resume <id> "<prompt>"` / `--last` | `codex exec fork <id> "<prompt>"`; `codex fork <id> --worktree` | **No headless CLI flag.** `Esc Esc` fork-from-message is interactive; app-server `thread/fork` accepts `lastTurnId` (protocol only) | resume **supported** (documented; unverified here); fork **supported** (documented; unverified here); rewind **unsupported** via CLI |
| **Antigravity 1.5.25** | `agy -p --conversation <id>` / `-p -c` | **No headless `--fork` flag.** Interactive `/fork` only | **No.** `/rewind` (`/undo`) is interactive only | resume **supported**; fork **partial** (interactive only — no automated fork); rewind **unsupported** |

"Whole-session" fork means the harness copies the conversation as it stands now; none of the four exposes
"fork at turn N" as a headless flag. `rewind` here means provider-side conversation rewind; it is **not** a git
operation and never restores files.

---

## 3. Per-harness facts

### 3.1 Kilo 7.8.40

**Resume** (**verified here**, `kilo run --help`):

- `-s, --session` — "session id to continue".
- `-c, --continue` — "continue the last session".
- `--dir` selects the directory; `--worktree` (top-level `kilo --help`) "create (or reuse) a git worktree with this
  name and start kilo there".
- ACP (`kilo acp`) exposes `session/load`. The 2026-12-05 owner-authorized probe loaded a session in a **new
  process**, replayed history (7 updates) and retained model/effort (**local record**, `docs/operations/EVIDENCE.md`;
  capability recorded in `config/adapters/kilo.json`). QACP1 later qualified NEXUS's ACP **dispatch** end to end
  (D111), but NEXUS's `src/command_center/acp.py` still does **not** implement `session/load`. ACP resume is
  therefore a follow-up, not a v1 command path.

**Fork** (**verified here**): `--fork` — "fork the session before continuing (requires `--continue` or
`--session`)"; `--cloud-fork` fetches a session from the cloud and continues locally. This is a **whole-session**
fork; there is no turn selector. Interactive `/fork` "from message" and `/timeline` exist only in the TUI (**local
record**). ACP `session/fork` is **UNSTABLE** upstream, was advertised by the local probe, and is not implemented in
NEXUS (**local record**).

**Rewind**: no headless rewind; `/fork` from message and `/timeline` are interactive (**local record**).

**What is restored**: the provider **conversation only**. Resume/fork never touch the worktree, the index or git
history.

**Worktree handling**: a Kilo session stores its own directory, and the v7.8.40 source resolves the run directory as
`sess.directory ?? directory` (forked: `forked.data?.directory ?? current.data.directory`) — **local record,
inferred**. The stored directory may win over `--dir`, so a cross-worktree Kilo fork is **not qualified**. It is
refused today by `validate_fork` with `cross_worktree_fork_unqualified`. Pass a git branch/commit at the checkpoint
head; do not rely on `--dir` to relocate a resumed session.

**Risks**: two writers to one session are not documented as safe; a resumed/forked session may run in the original
directory; the session may have moved past the anchor; the SQLite schema/flags change across versions.

**NEXUS support**: resume **supported** (same worktree, headless `-s`); fork **partial** (whole-session; cross-worktree
unqualified); rewind **unsupported**.

### 3.2 Claude Code 2.1.336

**Resume** (**verified here**, `claude --help`):

- `-r, --resume [value]` — resume a conversation by session ID or name, or pick from a list.
- `-c, --continue` — continue the most recent conversation in the current directory.
- `-p, --print` — non-interactive/headless mode. NEXUS's headless shape is `claude -p --resume <id>`.
- `--resume <absolute .jsonl transcript path>` is **documented** (Claude Code "Manage sessions"), not shown in the
  `--help` text; it is the handle a verified transcript snapshot would need.

**Fork** (**verified here**): `--fork-session` — "When resuming, create a new session ID instead of reusing the
original (use with `--resume` or `--continue`)". `--worktree`/`-w` creates a git worktree for the session.
Forking is **whole-session** (`/branch` and `/rewind` are interactive only). Resuming the same session in two
processes writes one transcript and can lose messages; the documented remedy is `--fork-session` (**documented**).

**Rewind**: `/rewind` (`Esc Esc`) restores "code and conversation", "conversation", or "code" from Claude's own
per-prompt file snapshots; `/branch` copies the conversation up to that point. Both are **interactive**; headless
`-p` cannot invoke them (**documented**). Claude's snapshots are its own product feature, not a git substitute and
not used by NEXUS.

**What is restored**: the provider **conversation only**. Claude's interactive `/rewind` can additionally restore
its own file snapshots, but NEXUS's headless path cannot reach it, so NEXUS must treat Claude restore/fork as
conversation-only.

**Worktree handling**: `--resume <id>` searches the current project directory and its git worktrees (then other
projects), but cross-worktree placement of a copied/forked transcript is not documented. Use a git commit/branch at
the checkpoint head; a fork creates a new branch/worktree rather than moving the original. Cross-worktree placement
is **unverified** and must be qualified before offering.

**Risks**: transcript format is explicitly internal and may change between releases; 30-day default retention;
interactive `/rewind` is unavailable to the headless path; concurrent same-session writes corrupt context.

**NEXUS support**: resume **supported**; fork **partial** (whole-session; cross-worktree unqualified); rewind
**unsupported**.

### 3.3 Codex CLI

**Not installed here**, so every behavioural statement is **documented** (official OpenAI Codex docs) or **local
record** (`docs/research/codex.md`, pinned release `0.174.0`, accessed 2026-12-06), not verified on this host.

**Resume** (**documented**):

- `codex resume [SESSION_ID] [--last] [--all] [-C <dir>]` — resume an interactive session by id or name; `--last`
  skips the picker for the most recent session in the current directory; `--all` widens the picker.
- `codex exec resume [--last] [SESSION_ID] [PROMPT]` — non-interactive resume; it reuses the session's saved
  working directory, workspace roots and sandbox. `-C/--cd` must appear **before** `resume` to override the
  directory. There is **no** `--continue` flag.

**Fork** (**documented**):

- `codex fork [SESSION_ID] [--last] [--all]` — fork a saved session into a new chat with its own id.
- `codex fork <session-id> --worktree` — fork into a managed git worktree.
- `codex exec fork <session-id> "<prompt>"` — non-interactive fork; without a prompt it creates the fork without
  starting a turn.
- `/fork` inside the TUI clones the current chat. The app-server method `thread/fork` accepts `lastTurnId` to copy
  history through a turn, and `ephemeral: true`; this is a **protocol/server** capability, not a CLI flag.

**Rewind**: no CLI `--rewind`. `Esc Esc` with an empty composer edits the last message and forks from that point
(interactive, **documented**). The app-server `thread/fork` `lastTurnId` is the only turn-level primitive found; it
is not exposed by `codex exec`.

**What is restored**: the provider **conversation only**; a fork copies history to a new chat id and leaves the
original untouched. `--worktree` creates a **new** checkout/ref; it does not restore files in the original.

**Worktree handling**: resume reuses the saved directory and asks which directory to use when the current and
saved directories differ (`tui.resume_cwd` = `current`/`session`; `-C` overrides). Fork with `--worktree` creates a
branch/worktree at the current session state. NEXUS must still create the branch at the **checkpoint head** and use
`-C` explicitly.

**Risks**: unverified on this host (no binary); resume/fork reuse the saved cwd unless overridden; `--worktree`
placement and the exact on-disk store are version-specific; provider retention differs by login method.

**NEXUS support**: resume **supported** (documented; unverified here); fork **supported** (documented; unverified
here); rewind **unsupported** via CLI.

### 3.4 Antigravity CLI 1.5.25

**Resume** (**verified here**, `agy --help`):

- `-c` / `--continue` — "Continue the most recent conversation".
- `--conversation` (aliases `--resume`, `-r`) — "Resume a previous conversation by ID".
- `-p/--print/--prompt` — headless mode; `agy -p "<prompt>" --conversation <id>` or `agy -p "..." -c`.
- The session cache is workspace-keyed: `~/.gemini/antigravity-cli/cache/last_conversations.json` maps an absolute
  workspace path to its most recent conversation id (**documented**).

**Fork** (**documented**; **not** a headless flag): `/fork` (alias `/branch`) clones the conversation up to the
current turn into a **new independent session** with a new id, keeping the same workspace; `/fork <project_id>`
attaches the fork to another configured project. `agy --help` lists **no** `--fork` option, so automated headless
fork is not available. ACP (`agy acp`) is documented to support session load/resume/list/close; a documented
session-fork capability is not present.

**Rewind** (**documented**): `/rewind` (alias `/undo`) rolls the conversation history back to an earlier message,
in place. Interactive only; no headless flag.

**What is restored**: the provider **conversation only**. The docs are explicit: "Forking clones the conversation
thread, not your local Git checkout."

**Worktree handling**: resume is scoped to the current workspace (cache key: absolute path; a different workspace
falls back to a fresh session). `/fork <project_id>` changes the *project*, not the git checkout. Use a git
branch/worktree at the checkpoint head; do not expect resume/fork to move files.

**Risks**: resume is cached per workspace path; fork is interactive-only; the CLI self-updates, so flags can change;
`agy --help` blocks on an open stdin pipe.

**NEXUS support**: resume **supported** (`agy -p --conversation`); fork **partial** (interactive `/fork` only — no
automated headless fork); rewind **unsupported**.

---

## 4. What a checkpoint binds, and why a conversation operation never restores files

A NEXUS checkpoint is supervisor-owned metadata, not a file snapshot. `create_anchor` records:

- the provider `session_id`;
- a transcript **locator + metadata fingerprint** (`stat` only — size/mtime; content is never read);
- the NEXUS event high-water mark `last_event_seq`;
- the clean worktree's `git.head`, `^{tree}`, branch/detached flag and status digest.

A conversation operation therefore restores **at most the provider conversation**. It never writes files, never
runs `git reset/checkout/clean/stash`, and never rewinds the worktree. File state is a **separate** concern handled
by git (a commit/branch at the checkpoint head) and, only under the explicit third command below, by a destructive
worktree reset.

**Transcript-discovery implication.** `transcripts.locate` supports Claude Code (`supported`) and Kilo (`partial`,
SQLite store located via `kilo db path`), but returns no locator for Codex (`partial`, date-partitioned rollouts)
or Antigravity (`unsupported`, no documented transcript store). `create_anchor` refuses `transcript_unavailable`
without a locator. So today **anchors can only be created for Claude Code and Kilo**; Codex and Antigravity
resume/fork are designed here but need transcript discovery before an anchor can exist.

---

## 5. The three NEXUS operations

The operations are deliberately separate. A checkpoint is the shared input; none implies another.

| Operation | Provider effect | Git effect | Destructive? | Existing code |
|---|---|---|---|---|
| **resume conversation** | continue the recorded session as a **new attempt** | **none** (worktree must already match) | no | `validate_restore` + `plan_restore` (anchor) |
| **fork** | copy the conversation into a **new** session where supported | **new** task + branch/worktree at checkpoint head | no (original untouched) | `validate_fork` + `plan_fork` |
| **restore worktree** | none | **reset existing worktree** to checkpoint head | **yes** | **none — new** |

`checkpoint_operations.kind` currently allows only `('restore','fork')`. The conversation-resume command maps to
`kind='restore'`; the new worktree-restore command needs a new kind (e.g. `worktree_restore`) or a separate table
— a schema follow-up, not part of this docs task.

### 5.1 `checkpoint_resume` — resume the conversation from a checkpoint

**Semantics.** Create a new **attempt** that continues the recorded provider session in the **existing** worktree.
It is the existing `validate_restore` path made explicit as "resume", never a file restore.

**Preconditions**

- Checkpoint exists in the project and `state == 'valid'`.
- An owner continuation `prompt` is supplied for a worker scope (bounded like other owner text); optional for a
  principal scope.
- If a verified snapshot exists, its hash matches. If no snapshot, the live session and transcript still match the
  anchor (event high-water mark not advanced; transcript size/mtime unchanged).
- The source worktree still exists, `HEAD`/tree/branch match the record, and it is clean.
- The task is not `MERGED`; no run/lease is active; installed harness version equals the recorded version; the
  current provider session is the checkpoint's session.

**Refusals** (existing codes; all before any side effect):

`checkpoint_not_found`, `checkpoint_not_valid`, `transcript_unavailable` (degraded/missing transcript),
`confirm_required`, `prompt_required` (worker), `invalid_input` (oversized prompt), `snapshots_disabled` /
`snapshot_corrupt`, `conversation_ahead` (session moved past the anchor), `worktree_moved`, `worktree_dirty`,
`task_merged`, `run_active`, `harness_version_changed`, `session_mismatch`.

**Owner confirmation.** `confirm: true` is required (it starts provider work). A worker resume also needs the
owner's continuation `prompt`; a principal resume does not send a prompt (the next owner message drives the
session).

**What it must never do.** Reset/checkout/clean the worktree, start a process while a run is active, or silently
fall back to a new session on `conversation_ahead` / `transcript_unavailable`.

**Harness support**

| Harness | Support | Notes |
|---|---|---|
| Kilo | **supported** | `kilo run -s <id>` in the original worktree; ACP `session/load` is a follow-up (not in `acp.py`). |
| Claude Code | **supported** | `claude -p --resume <id>`. |
| Codex | **supported** (documented; unverified here) | `codex exec resume <id> "<prompt>"`. |
| Antigravity | **supported** | `agy -p --conversation <id> "<prompt>"`. |

**Snapshot nuance.** `plan_restore` currently sets `fork=True` whenever a snapshot path exists. A snapshot resume
is a fork-from-copy, not a continuation of the recorded live session. The implementation should either split
`plan_resume` (same session) from the snapshot-fork path, or report `live_session_ahead: true` and the new session
id explicitly so a snapshot resume is never presented as "the same session continued".

### 5.2 `checkpoint_fork` — fork into a new task and branch

**Semantics.** Create an **independent** continuation: a new task, a new branch/worktree created at
`checkpoint.git.head`, and a **new** provider session forked from the recorded one where the harness supports it.
The original task, branch, worktree and session are untouched.

**Preconditions**

- Checkpoint exists, belongs to the project, `state == 'valid'`, and is a **worker** checkpoint.
- `confirm: true` and a non-empty `prompt`.
- New task id matches `TASK_RE` and does not exist; new branch is a valid ref and does not exist; the new worktree
  path is free.
- Conversation source is exact: a verified snapshot, or an unchanged live session + transcript.
- The source worktree is at the checkpoint commit and clean; no active run; the task is not `MERGED`; the harness
  version matches.

**Refusals**: `principal_fork_unsupported`, `confirm_required`, `prompt_required`, `invalid_input` (bad task/branch),
`fork_artifact_conflict` (task/branch/worktree exists), `cross_worktree_fork_unqualified` (Kilo), plus the same
`checkpoint_*`, `transcript_unavailable`, `snapshot_*`, `conversation_ahead`, `worktree_moved`, `worktree_dirty`,
`task_merged`, `run_active`, `harness_version_changed` gates as resume.

**Owner confirmation.** `confirm: true` plus the new task id and prompt; the command shows that it will create a
branch/worktree and start provider work (cost). A fork never deletes or moves an existing artifact; a collision is a
refusal.

**Harness support**

| Harness | Support | Notes |
|---|---|---|
| Kilo | **partial** | `kilo run --session <id> --fork` is whole-session; the stored session directory may override `--dir`, so a **cross-worktree** fork is refused (`cross_worktree_fork_unqualified`) until a probe qualifies it. |
| Claude Code | **partial** | `claude -p --resume <id> --fork-session` (whole-session). Cross-worktree placement must be qualified; do not assume the new branch/worktree wins. |
| Codex | **supported** (documented; unverified here) | `codex exec fork <id> "<prompt>"`, or `codex fork <id> --worktree`; `-C` to the new worktree. |
| Antigravity | **partial** | No headless `--fork`; only interactive `/fork`. Automated fork is unsupported until a headless surface exists. |

For all harnesses the **branch/worktree is created by NEXUS** with the existing supervisor worktree procedure
(`git worktree add -b <branch> <new-path> <head>`); the provider's fork only supplies the conversation. The new
session id is observed from the run and stored in `checkpoint_operations.new_session_id`.

### 5.3 `checkpoint_worktree_restore` — restore the worktree to the checkpoint head (destructive)

**Semantics.** Reset the **existing** worktree to `checkpoint.git.head`, discarding any later commits/working-tree
changes there. This is the only operation that touches files, and it is **never implied** by resume or fork.

**Preconditions**

- Checkpoint exists and `state == 'valid'`; its `git.head`/`^{tree}` are recorded.
- `confirm: true` **and** an explicit destructive acknowledgement (e.g. `discard_worktree_changes: true`) that
  names what will be lost.
- No run/lease is active; no process is attached (D1); the task is not in a state that must not be reopened
  (refuse `task_merged` unless the owner explicitly reopens).
- Before resetting, NEXUS creates a **rescue ref** at the current `HEAD` (and may stash uncommitted changes) so the
  discarded state is recoverable; failure to create the rescue ref refuses the reset.

**Refusals**: `checkpoint_not_found`, `checkpoint_not_valid`, `confirm_required`, a new
`discard_unconfirmed` (destructive acknowledgement absent), `run_active`, `task_merged`, `worktree_moved` **is not
a refusal here** (moving the worktree is the point) but is reported in `detail_json`, and `invalid_input` for a
malformed head. A rescue-ref failure is a new `rescue_ref_failed`. These new codes require a `REFUSAL_CODES`
extension (implementation follow-up).

**Owner confirmation.** Two-step: `confirm: true` **and** an explicit discard acknowledgement. The command reports
the current `HEAD`, the target `HEAD`, the number of commits/changed files that will be lost, and the rescue ref it
created. It never runs when a run is active and never touches another worktree.

**Harness support.** This operation is **git-only and harness-independent**: supported for every harness (it does
not call the provider), provided the checkpoint's recorded worktree still exists and is the intended target.

**What it must never do.** Run as a side effect of resume/fork; reset a worktree other than the checkpoint's; run
without the destructive acknowledgement; or delete a branch/tag/remote.

---

## 6. Worktree handling rules

1. **A checkpoint is captured only from a clean worktree**, at a recorded `HEAD` and tree. Uncommitted files are
   never part of the checkpoint.
2. **Resume** requires the worktree to **already** be at the checkpoint head and clean. A mismatch is
   `worktree_moved`/`worktree_dirty`; NEXUS refuses rather than resetting.
3. **Fork** creates a **new** branch/worktree at `checkpoint.git.head`; it never moves the original. The provider
   fork (where supported) supplies only the conversation.
4. **Worktree restore** is the **only** destructive operation: explicit, owner-confirmed, rescue-ref-first, never
   implied by resume or fork.
5. **No operation rewrites history** (no rebase, no force-push) and none terminates a process (D1). An active run is
   always a refusal.

---

## 7. Risks

1. **Destructive restore.** `checkpoint_worktree_restore` can discard commits and uncommitted work. Mitigations:
   separate command, `confirm` + explicit discard acknowledgement, a rescue ref at the pre-reset `HEAD`, refusal
   while a run is active, and a report of exactly what will be lost.
2. **Session moved past the anchor.** Provider activity after capture (including out-of-band interactive use) makes
   a plain resume misleading. `validate_restore`/`validate_fork` detect this with `conversation_ahead` (event
   high-water mark and transcript size/mtime) and refuse. Forking a moved session would fork the *current*
   conversation while checking out an *old* commit, so it is refused; the owner creates a new checkpoint instead.
3. **Harness version mismatch.** Transcript formats, flags and SQLite schemas change across releases (Claude calls
   its transcript format internal; Kilo changes its DB schema). A version mismatch is `harness_version_changed` and
   refuses; the checkpoint records `harness_version`/`version_source`.
4. **Cross-worktree placement unqualified.** Claude's cross-worktree resume is documented but its behaviour for a
   copied/forked transcript is not; Kilo's stored `session.directory` may override `--dir`. Until probed, NEXUS
   refuses cross-worktree Kilo forks.
5. **Concurrent writers.** Resuming one provider session in two processes can lose messages (documented for
   Claude; undefined for Kilo). NEXUS refuses while any run/lease is active and never attaches to a busy session.
6. **Provider retention.** Claude defaults to ~30-day transcript retention; Kilo's is indeterminate. A missing
   transcript makes the checkpoint `degraded`; restore/fork refuse `transcript_unavailable` rather than silently
   starting fresh.
7. **Principal fork is unsafe.** The principal shares the integration checkout; there is no isolated principal
   workspace. Principal fork stays refused (`principal_fork_unsupported`).
8. **Snapshot privacy.** A transcript copy contains prompts, tool output and possibly secrets; snapshots are off by
   default (D90) and, if ever enabled, need an owner-approved storage/retention policy.

---

## 8. Implementation gaps and follow-ups (outside R16B's write scope)

- **Schema.** Add a `worktree_restore` operation kind (or a separate table) and new refusal codes
  (`discard_unconfirmed`, `rescue_ref_failed`). `checkpoint_operations.kind` currently allows only
  `('restore','fork')`.
- **Resume vs snapshot-fork.** Split `plan_restore` so a snapshot is an explicit fork-from-copy, never silently
  presented as continuing the recorded session.
- **ACP resume.** Implement Kilo `session/load` in `acp.py` (qualified by the 2026-12-05 probe); until then ACP
  resume is unavailable even though the protocol supports it.
- **Cross-worktree qualification.** Run the owner-approved, disposable-repository probes for Claude and Kilo
  cross-worktree resume/fork before offering those paths (see `conversation-checkpoints.md` §6.5).
- **Codex/Antigravity anchors.** `transcripts.locate` returns no locator for Codex (date-partitioned rollouts) or
  Antigravity (no documented store), so no anchor can be created for them yet. Automation beyond resume/fork needs
  discovery work.
- **DECISIONS.** The design changes the earlier note's blanket "never reset" posture by adding a *separate*,
  owner-confirmed worktree restore; when implemented this needs an appended `docs/DECISIONS.md` entry and a
  `docs/ARCHITECTURE.md`/`docs/CURRENT_STATE.md` update.

---

## 9. Support-level summary

| Harness | Resume | Fork | Rewind (provider-side, headless) |
|---|---|---|---|
| Claude Code 2.1.336 | **supported** | **partial** (whole-session; cross-worktree unqualified) | **unsupported** |
| Kilo 7.8.40 | **supported** (ACP `session/load` is a follow-up) | **partial** (whole-session; cross-worktree unqualified) | **unsupported** |
| Codex (not installed) | **supported** (documented; unverified here) | **supported** (documented; unverified here) | **unsupported** |
| Antigravity 1.5.25 | **supported** | **partial** (interactive `/fork` only; no headless fork) | **unsupported** |

The three NEXUS operations cover every level: conversation resume, fork, and a separate destructive worktree
restore. None of the four harnesses exposes a headless "rewind to turn N"; that remains impossible without an
owner-approved conversation snapshot or a future provider API.

---

## 10. Sources

Local code and records (read-only for this task):

1. `src/command_center/checkpoints.py` — `validate_restore`, `validate_fork`, `plan_restore`, `plan_fork`, refusal
   codes, `checkpoint_operations` schema (kind `restore`/`fork`).
2. `src/command_center/transcripts.py` — per-harness transcript discovery and support levels.
3. `docs/research/conversation-checkpoints.md` — anchor/snapshot design, §3.5 commands, §4 risks, §5 open
   questions, §6.5 qualification probes.
4. `docs/DECISIONS.md` D107 — checkpoints wired to store/supervisor/API; restore and fork not offered yet.
5. `docs/research/antigravity.md` — `agy` 1.5.25, ACP, headless flags, terms.
6. `docs/research/codex.md` — Codex 0.174.0 `exec resume`/`fork`, session ids, blocked-on-install limits.
7. `docs/research/acp.md` — ACP v1 session methods; `session/load` not implemented in `acp.py`.
8. `docs/operations/EVIDENCE.md` — 2026-12-05 ACP probe: `session/load` in a new process, history replayed,
   model/effort retained.
9. `config/adapters/kilo.json` — Kilo ACP record: `session/load` retains model/effort/history.

Installed CLI observations this session (**verified here**; `--help`/`--version` only):

10. `claude.exe --version` → `2.1.336 (Claude Code)`; `claude.exe --help` → `--resume`/`-r`, `--continue`/`-c`,
    `--fork-session`, `--session-id`, `--worktree`/`-w`, `-p`/`--print`, `--no-session-persistence`.
11. `kilo.exe --version` → `7.8.40`; `kilo.exe --help`, `kilo.exe run --help`, `kilo.exe session --help` →
    `-s/--session`, `-c/--continue`, `--fork`, `--cloud-fork`, `--dir`, `--worktree`, `kilo export|import`,
    `kilo session list|delete`, `kilo acp`.
12. `agy.exe --version` → `1.5.25`; `agy.exe --help`, `agy.exe help conversations`,
    `agy.exe conversations list --help` → `-c/--continue`, `--conversation` (aliases `--resume`, `-r`), `-p`,
    `--project`, `--new-project`, `acp`, `conversations`; **no `--fork` flag**.

Official provider documentation (accessed **2026-12-07**):

13. Claude Code, "Manage sessions" and "Checkpointing" and "CLI reference":
    <https://code.claude.com/docs/en/sessions>, <https://code.claude.com/docs/en/checkpointing>,
    <https://code.claude.com/docs/en/cli-reference> — resume by ID/name/path, `--fork-session`, `/rewind`,
    `/branch`, 30-day retention.
14. Kilo Code, "CLI Command Reference" and "Session History and Search":
    <https://kilo.ai/docs/code-with-ai/platforms/cli-reference>,
    <https://kilo.ai/docs/code-with-ai/agents/session-history> — `--session`, `--fork`, `kilo export|import`,
    SQLite store.
15. OpenAI Codex, "CLI reference", "Non-interactive mode", "Slash commands", "App Server":
    <https://developers.openai.com/codex/cli/reference>,
    <https://developers.openai.com/codex/noninteractive>,
    <https://developers.openai.com/codex/cli/slash-commands>,
    <https://developers.openai.com/codex/app-server> — `codex resume`/`fork`, `codex exec resume`/`fork`,
    `--last`/`--all`/`--worktree`/`-C`, `/fork`, `thread/fork lastTurnId`.
16. Google Antigravity, "Resume command", "Managing conversations", "CLI commands", "Headless mode":
    <https://antigravity.google/docs/cli/commands/resume/>,
    <https://antigravity.google/docs/cli-conversations>,
    <https://antigravity.google/docs/cli-reference>,
    <https://antigravity.google/docs/cli/headless> — `--continue`/`--conversation`, `/fork` (alias `/branch`),
    `/fork <project_id>`, `/rewind` (alias `/undo`), workspace cache, "forking clones the conversation thread, not
    your local Git checkout".
17. Agent Client Protocol, "Session Setup" (v1): <https://agentclientprotocol.com/protocol/v1/session-setup> —
    `session/new`, `session/load`, `session/resume`, `session/close`; `session/fork` remains unstable upstream.
