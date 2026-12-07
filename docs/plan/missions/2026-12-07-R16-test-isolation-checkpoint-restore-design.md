Delegated mission R16 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate GROQ §6, §7): a test-isolation audit with regression coverage, and the checkpoint restore, resume and fork design per harness.

Tracked by goal **G-R16-isolation** (level mission, mandate GROQ). Its criteria are the merges of R16A and R16B.

The rules of mission R4 apply:
- AGENTS.md and the protected files;
- no dependency changes; Python stdlib only;
- D26;
- **never read any `state/logs/` folder**;
- no provider is called and nothing is installed.

Integration is gated by write scope (D102).

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R16A** | Test-isolation audit and regression | new `tests/test_isolation_audit.py`, `tests/conftest.py`, new `docs/operations/TEST_ISOLATION.md` | — |
| **R16B** | Checkpoint restore, resume and fork design per harness | new `docs/research/checkpoint-restore.md` | — |

## R16A — test isolation (permanent requirement, GROQ §7)

D110 found that tests inherited the live `DCC_DATA_ROOT` and changed live slot files. An autouse fixture
(`tests/conftest.py`, `NEXUS_RUNTIME_VARS`) now clears the supervisor-exported variables.

**Audit.** Read the test suite and the modules it drives, and find every path through which a test could reach live
NEXUS resources:
- `Path.home()` (`~/.dcc`, `~/.nexus-tools`, `~/.nexus-agents`, `~/.codex`, `~/.local/share/kilo`);
- `%LOCALAPPDATA%` and `%APPDATA%`;
- the live API endpoint file;
- real provider credential variables (`DEEPSEEK_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`
  and others);
- live worktrees and the real `kilo`/`claude`/`codex`/`agy` executables.

Record each path in `docs/operations/TEST_ISOLATION.md` with its status: isolated, isolated by fixture, or exposed.

**Fix in the test layer only.** Extend the autouse fixture so that every test:
- runs with `USERPROFILE` and `HOME` pointing at a per-test temporary home, unless the test explicitly opts out with a
  marker you add (`@pytest.mark.real_home`, with the reason in the marker);
- has provider credential variables removed;
- cannot see a live `DCC_DATA_ROOT`.

Run the whole suite and fix tests that relied on the real home by giving them explicit fixtures. Do not change
production code; report any production change that is needed.

**Regression with negative controls.**
- A test that, with the fixture active, attempts to write `~/.dcc/slots/x.json` writes it into the temporary home,
  and the real home's slots folder is untouched. Assert this by comparing a hash of the real folder's listing before
  and after; read names only.
- A test proves that credential variables set in the outer environment are absent inside a test.
- A test proves that a test marked `real_home` sees the real `Path.home()` (the legitimate opt-out path).

Bound the whole change: the full suite must stay green, and its runtime must not grow by more than 10%.

## R16B — checkpoint restore, resume and fork design (GROQ §6)

Read:
- `src/command_center/checkpoints.py` (`validate_restore`, `validate_fork`, `plan_restore`, `plan_fork`);
- `src/command_center/transcripts.py`;
- `docs/research/conversation-checkpoints.md`;
- D107 in `docs/DECISIONS.md`.

For **Kilo** (headless `-s <session>` resume; the ACP `session/load` qualified in QACP1), **Claude Code**
(`--resume`, `--fork-session`), **Codex** and **Antigravity**, establish from official documentation and the
installed CLIs' `--help`. Do not run any inference.

For each harness:
- whether conversation resume, fork and rewind exist, and their exact flags;
- what state each restores: the conversation only, never files;
- how the worktree must be handled separately (git commit or branch at the checkpoint head);
- the risks: a destructive restore, a session that moved past the anchor, a version mismatch.

Then propose the NEXUS commands, keeping three operations clearly separate:
- **resume conversation from checkpoint**: a new attempt that continues the recorded session;
- **fork**: a new task and branch from the checkpoint head, with a forked session where the harness supports it;
- **restore worktree**: a separate, destructive, owner-confirmed reset to the checkpoint head, never implied by the
  other two.

For each command, give the preconditions, refusals and owner confirmations. Mark each harness supported, partial
or unsupported.

## Stop conditions

- Both merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
