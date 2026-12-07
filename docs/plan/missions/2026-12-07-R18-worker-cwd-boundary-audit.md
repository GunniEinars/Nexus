Delegated mission R18 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate RGSEARCH §3, §6, §10): an audit of how NEXUS gives every worker its working directory and of the ways a worker could still search outside its project.

Tracked by goal **G-R18-cwd-audit** (level mission, mandate RGSEARCH). Its criterion is the merge of R18A.

**Background.** On 2026-12-07 a Kilo session launched by Trae, not by NEXUS, called the grep tool with the Windows profile root as its path. ripgrep then hydrated cloud-only OneDrive files. NEXUS is adding a JavaScript path-boundary plugin to every Kilo worker it launches (D114). This audit checks the NEXUS side independently.

## Rules

- **Read-only code audit.** Read only this repository's source and tests.
- **No filesystem searches outside the repository.** Never run rg, grep -r, Get-ChildItem -Recurse, dir /s, tree or find on a path outside your worktree.
- **Never read** the user profile, OneDrive, Documents, Desktop or Downloads, or any `state/logs` folder.
- No inference calls, no installation, no network.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R18A** | Worker working-directory and boundary audit | new `docs/research/security/WORKER_CWD_AUDIT.md` | — |

## R18A

Cite `file:line` for every finding and mark each one **verified** (read in code) or **inferred**.

1. **Working-directory propagation.** For each worker launch path, state the working directory the agent process gets, where it comes from, and whether any path can yield an empty, relative, profile-root or drive-root directory:
   - mode0 Kilo: `orch.runworker` builds `kilo run --dir <worktree>`, starting the process with `cwd=`;
   - restricted workers (`mode1`, the agent clone);
   - ACP (`run_acp_task`, `acp_policy`, `session_cwd_default`);
   - Codex (`codex exec`, the MXC profile);
   - agy (Antigravity);
   - local routes (`localroute`);
   - the principal (architect) activation.

   Name every place where a missing worktree would fall back to the supervisor's or the process's current directory.
2. **Kilo permissions.** List every NEXUS-written Kilo config and its `external_directory`, `read`, `grep`, `glob`, `list` and `bash` permissions:
   - `mode1_kilo_config`;
   - `acp_kilo_config`;
   - `localroute.kilo_config` and `lean_agent`;
   - the mode0 overlay, if present in your tree.

   State which external paths a worker legitimately needs (done file, broker, dedicated Python, temp, agent folder), so `external_directory` could become a pattern allowlist instead of `allow`. Propose the exact patterns. Do not change the code.
3. **Bypass catalogue.** For a worker in each profile, assess each route that could still reach a broad root, and say whether NEXUS currently stops it and how:
   - direct tool calls with absolute paths;
   - `..` traversal;
   - junctions and symbolic links created inside the worktree;
   - 8.3 short names;
   - `\\?\` prefixes;
   - UNC paths;
   - environment variables (`$env:USERPROFILE`, `%USERPROFILE%`, `~`);
   - subprocesses (`python -c "os.walk(...)"`, `node -e`, `pwsh -c`);
   - scripts written to the worktree and then run;
   - git commands (`git -C <path>`, `git grep --no-index`).

   The possible answers are:
   - restricted-workers Low integrity;
   - G21 labels;
   - the content-free guard;
   - the path-boundary plugin;
   - nothing.
4. **Recommendations,** ranked by risk reduction per unit of breakage risk. Each needs a regression test idea, with both a refusal case and a legitimate case (D26).

## Checks and report

- Write scope (D102): only your file plus `reports/R18A.md`.
- Check: `python -m pytest tests/test_docs_integrity.py`.
- Commit with explicit paths; report; done file; stop.

## Stop conditions

- Merged.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
