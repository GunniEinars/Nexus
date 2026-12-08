# Worker working-directory and boundary audit (R18A)

**Status:** read-only code audit (mission R18, task R18A; owner mandate RGSEARCH §3, §6, §10).
**Scope:** this repository's source and tests only. No code or configuration was changed by the audit.
**Date:** 2026-12-07.

The audit answers three questions: what working directory each NEXUS worker launch path gives the agent
process, which NEXUS-written Kilo permissions apply to it, and which route could still reach a broad root.
Every finding cites `file:line` and is marked **verified** (read in code; a code fact) or **inferred** (from
documented harness/OS behaviour or from a decision record, not executed in this audit).

**What was read:** `AGENTS.md`, `CLAUDE.md`, the mission file, `src/command_center/{orch,localroute,acp,
acp_policy,acp_runner,codex_adapter,agy_adapter,path_boundary,adcc_settings,make_task}.py`,
`src/command_center/kilo_plugins/nexus-path-boundary.js`, `privacy/{privacy_rules,content_free}.py`,
`templates/hooks/content-free-guard.js`, the preamble templates, the relevant `tests/`, and the cited
DECISIONS entries. Nothing outside the worktree was read; no inference, network, installation or process
termination was performed.

One local Windows behaviour was measured in this worktree, because the fallback analysis depends on it
(command and output in §5.1): `subprocess` with `cwd=""` raises `OSError: [WinError 123]` and
`Path("")` is `"."`.

---

## 1. Working-directory propagation

### 1.1 The common launch chain

`launch()` creates the worktree, then starts a detached Python runner with the task worktree as its
current directory; the runner starts the harness and sets the agent's working directory again
(verified):

```
launch()                       orch.py:1659-1736
  ensure_worktree(task)        orch.py:1686, 1560-1574
  spawn_detached(_runworker,
      cwd=Path(task["worktree"]))   orch.py:1712-1713
runworker()                    orch.py:1791-1963
  ad = agents_root(cfg)/tid    orch.py:1801-1805 (restricted only)
  workdir = ad/"repo" if ad else task["worktree"]   orch.py:1806
  argv per harness             orch.py:1808-1850
  spawn: cwd=workdir (Low) or cwd=task["worktree"]  orch.py:1917, 1925
```

The worktree string comes from the task record. The normal producers derive it from the resolved
absolute `S.worktree_parent` (verified): `make_task.build` at `make_task.py:51-55,75` and the
principal broker's `register_task` at `orch.py:808-811`. `adcc_settings.Settings` resolves every configured
path to an absolute `Path` (`adcc_settings.py:149-163`, `worktree_parent` at `:159`,
`main_checkout` at `:162`). The unvalidated producers are listed in §1.3.

### 1.2 Per launch path

| Launch path | Working directory of the agent process | Where it comes from | Can it be empty, relative, profile-root or drive-root? |
|---|---|---|---|
| **mode0 Kilo** (cloud, and local route without restricted-workers) | `task["worktree"]`; Kilo is also given `--dir <workdir>` with the same value. The runner's cwd is the same path. | Task record (`tasks.json`), normally `S.worktree_parent/<prefix><branch>`; `ensure_worktree` creates it. (verified: `orch.py:1842-1843`, `:1925`, `:1560-1574`) | **No by construction**, but yes through malformed task input: `add_task` does not validate it (`orch.py:3726-3741`), `make_task --worktree` does not require an absolute or in-root value (`make_task.py:51-55`), and `ensure_worktree` returns for any path that exists, including `"."` (`orch.py:1562-1564`). A relative value resolves against the supervisor's cwd. An empty value starts the runner in the supervisor's cwd (because `Path("") == "."`) and then fails when the agent is spawned with `cwd=""` (WinError 123). A configured profile/drive root starts the process there. |
| **restricted workers (`restricted-workers`, the implemented "mode1 preview")** | `<agents_root>/<project>/<tid>/repo` (the Low agent clone). Kilo gets `--dir` with it; Low starts with `cwd=workdir`. | `agents_root(cfg)` (`orch.py:490-492`), then `ensure_agent_clone` builds and Low-labels the clone (`orch.py:520-558`, label at `:557`). | **No**: `runworker` refuses unless `(ad/"repo").is_dir()` (`orch.py:1802-1805`). The only residual is an owner-configured relative `agents_root` (`:490-492`; it is owner authority, `orch.py:112-116`), which resolves against the runner's cwd. The default `Path.home()/".nexus-agents"` is absolute. |
| **ACP** (`run_acp_task`) | `task["worktree"]`: passed to `workspace_policy` (`orch.py:1996`), to `run_acp_worker(..., task["worktree"], ...)` (`:2004`), and then used as the `session/new` cwd (`acp.py:233-240`) and the client's process cwd (`acp.py:180,186`). | Task record. | **No** for empty: `workspace_policy` raises `ValueError` for an empty/non-string workspace (`acp_policy.py:199-202`). **Yes for relative**: the policy resolves it with `os.path.abspath` against the runner's cwd (`acp_policy.py:202,250-253`), and `AcpClient.new_session` only checks "non-empty", not absolute, despite its message (`acp.py:238-239`). If the worktree is `"."`, the supervisor's cwd becomes both the agent cwd and the policy's workspace root. `session_cwd_default=True` then treats cwd-less commands as running in that workspace (`orch.py:1997`, `acp_policy.py:119-122`). |
| **Codex** (`codex exec`) | `--cd <workdir>` on the argv, and the process cwd `task["worktree"]` (mode0) or `workdir` under Low (restricted). | `workdir` as above; `codex_adapter.build_argv` emits `--cd` (`codex_adapter.py:103-109`). | `_validate_worktree` requires non-empty, no leading `-`, no control characters, but **not** absolute (`codex_adapter.py:127-134`). `"."` therefore works and resolves both `--cd` and the process cwd to the supervisor's cwd. Empty is refused by the validator. A profile/drive root is accepted if supplied as the task worktree. |
| **agy (Antigravity)** | Only the process cwd: `workdir` (`task["worktree"]`, or the Low clone). `agy_adapter.build_argv` has **no** cwd/`--cd` flag (`agy_adapter.py:98-130`). | Task record, via `job.spawn`/`spawn_low` (`orch.py:1917,1925`). | Same as mode0 Kilo: no construction-time validation; `"."` resolves to the supervisor's cwd; profile/drive root is possible. There is no `--dir` equivalent to make the two disagree. |
| **local routes** (`localroute`) | Same Kilo process and same cwd as mode0 (or the Low clone). `task["kilo_config"]` is set at dispatch (`orch.py:2916-2927`) and exported as `KILO_CONFIG` (`orch.py:1867-1868`); the lean agent is selected explicitly when enabled (`orch.py:1845-1847`, `localroute.py:164,191`). | Task record / clone. | Same as mode0 (or restricted when the profile is `restricted-workers`). The local route adds no cwd validation. |
| **principal (architect) activation** | `S.main_checkout` for the detached runner and for the Claude CLI (`orch.py:3125-3126`, `:3284`, `:3459`). The CLI is additionally given `--add-dir <state>` and `--add-dir <worktree_parent>` when they are outside the main checkout (`orch.py:3108-3114`). | `main_checkout`, resolved absolute (`adcc_settings.py:149-153,162`); default repo or root. | **No fallback to the process cwd**; the configured value is absolute. If the owner configures it to a broad root the principal starts there, but that is an owner configuration, not a missing-worktree fallback. The principal is a trusted Medium component by design (D19; D73/D78) and is not a worker profile. |

### 1.3 Every place a missing/relative worktree can fall back

1. **`orch.add_task`** accepts a hand-written task record without validating `worktree` (`orch.py:3726-3741`);
   `orch add <file>` is the direct entry point (`orch.py:3826-3827`).
2. **`make_task` with an explicit `--worktree`** accepts any string; only the *derived default* is checked to
   stay inside `worktree_parent` (`make_task.py:51-55`).
3. **`ensure_worktree`** returns immediately if the path exists; `Path("")` is `"."` and exists, so an empty
   value is treated as the current directory (`orch.py:1562-1564`; measured, §5.1).
4. **`launch`** starts the runner with `cwd=Path(task["worktree"])` (`orch.py:1712-1713`), so a relative value
   is resolved against the supervisor's process cwd.
5. **`runworker`** builds Kilo's `--dir` from `workdir` and spawns with `cwd=task["worktree"]`
   (`orch.py:1842-1843`, `:1925`); a relative value is resolved against the runner's cwd, which is itself the
   relative path. `"."` therefore yields the supervisor's cwd for both. Empty yields a CreateProcess failure at
   the agent spawn (measured), but the runner has already started in the supervisor's cwd.
6. **`acp_policy._prepare_workspace`** resolves a relative workspace against the runner's cwd
   (`acp_policy.py:199-202,250-253`); `AcpClient.new_session` accepts a relative cwd (`acp.py:238-239`).
7. **`codex_adapter._validate_worktree`** accepts a relative path (`codex_adapter.py:127-134`).
8. **`agents_root`** can be relative if the owner configures it so (`orch.py:490-492`); the clone's `is_dir`
   check then resolves it against the runner's cwd.
9. **`ADCC_DONE_FILE` for agy/Codex/ACP** is built from `Path(workdir) / ".nexus-done.json"`
   (`orch.py:1886-1887`); an empty/relative `workdir` makes that a relative location too.

### 1.4 Findings

- **F1 (high, verified).** The worktree is not validated at task creation or before launch. `add_task` and an
  explicit `make_task --worktree` can produce a relative, empty, profile-root or drive-root value
  (`orch.py:3726-3741`, `make_task.py:51-55`), and `ensure_worktree` accepts any existing path
  (`orch.py:1562-1564`). This is the root cause behind every fallback below.
- **F2 (high, verified for the code path; measured for the Windows result).** A relative worktree, in
  particular `"."`, becomes the supervisor's current directory for mode0 Kilo, agy, Codex, ACP and local
  routes (`orch.py:1712-1713,1925`; `acp.py:180,186,238-239`). With the normal absolute worktree this does not
  happen; with a malformed task record it does.
- **F3 (medium, verified).** An **empty** worktree does not silently run in the supervisor's cwd at the agent
  step: Python's `CreateProcess` rejects `cwd=""` with WinError 123 (measured). The detached runner still starts
  in the supervisor's cwd because `Path("") == "."`; the agent then fails, so the run ends rather than searching.
  Treat this as a fail-closed accident, not a validation.
- **F4 (high, verified).** ACP is the most exposed fallback: the same relative value becomes both the agent cwd
  and the policy's *workspace root* (`acp_policy.py:199-202`). A malformed `"."` therefore makes the supervisor's
  cwd the confinement root, and `session_cwd_default=True` allows cwd-less commands there (`orch.py:1997`,
  `acp_policy.py:119-122`).
- **F5 (low, verified).** Restricted workers are the only path with a construction-time check: the clone's
  `repo` must exist (`orch.py:1802-1805`). The remaining risk is an owner-configured relative `agents_root`.
- **F6 (medium, verified; trusted by design).** The principal's cwd is absolute, but its allowed directories are
  the whole state directory and the whole worktree parent (`orch.py:3108-3114`). Claude Code confines
  Bash/Glob/`cd`/`git -C` to those directories, but `Read` worked outside them in the first real activation
  (D19:188-193). The principal is trusted Medium, so this is a documented exposure, not a worker-boundary gap.
- **F7 (low, maintenance, verified).** For mode0 Kilo the agent cwd and `--dir` are two independent uses of the
  same value (`orch.py:1842-1843,1925`); a future change that sets only one would let Kilo's session directory
  differ from the process cwd. Keep them derived from one validated variable.

---

## 2. NEXUS-written Kilo permissions

### 2.1 The four configurations

All four carry the D114 path-boundary plugin (`path_boundary.py:24-29`; existing wiring test
`tests/test_path_boundary.py:147-158`). The permission values are (verified):

| Config | Written at | `external_directory` | `read` | `grep` | `glob` | `list` | `bash` | Other |
|---|---|---|---|---|---|---|---|---|
| **`mode1_kilo_config`** (restricted workers; also the base of ACP) | `orch.py:565-581`; written to `<agent_dir>/xdg/config/kilo/kilo.jsonc` at `:1905-1908` | `"allow"` (`:575`) | `"allow"` (`:574`) | `"allow"` | `"allow"` | `"allow"` | object: `"*": "allow"` plus the `LOW_BASH_DENY` denies (`:561-562,571,575`) | `edit` allow, `skill` deny, `task` allow, `doom_loop` allow, `continue_loop_on_deny` true (`:574-577`) |
| **`acp_kilo_config`** | `orch.py:1966-1974`; written to `<state>/runs/<tid>-<attempt>.kilo-acp.json` at `:1985-1987` and exported as `KILO_CONFIG` | `"deny"` (`:1972`) | `"allow"` (inherited from mode1) | `"allow"` | `"allow"` | `"allow"` | `"ask"` (`:1972`) | `edit` ask, `task` deny, `skill` deny, `doom_loop` allow |
| **`localroute.kilo_config`**, lean agent disabled (default) | `localroute.py:185-207`; path returned by `write_kilo_config` (`:210-221`) | **not set** — the owner's global config applies (`localroute.py:191`; D114:2511 records the global value as `allow`) | not set | not set | not set | not set | not set | only `enabled_providers`, the local provider block, and the plugin |
| **`localroute.lean_agent`** (when `local_lean_agent` is true) | `localroute.py:176-182`, attached at `:191` | `"allow"` (`:182`) | `"allow"` (`:180`) | `"allow"` | `"allow"` | `"allow"` | object: `"*": "allow"` plus `LEAN_BASH_DENY` (`:172-173,181`) | `"*": "deny"` first, `edit` allow, `doom_loop` allow |
| **mode0 overlay** | `path_boundary.write_overlay` (`path_boundary.py:32-36`), exported as `KILO_CONFIG` only for mode0 cloud Kilo (`orch.py:1871-1874`) | **not set** — inherits the owner's global config (D114:2511) | not set | not set | not set | not set | not set | only `$schema` and `plugin` (existing test asserts exactly that: `tests/test_path_boundary.py:156-157`) |

Consequences:

- The mode0 overlay and the default local-route config **do not constrain Kilo's own file permissions at
  all**; their effective `external_directory`, `read`, `grep`, `glob`, `list` and `bash` come from the owner's
  global `~/.config/kilo/kilo.jsonc`, which is outside this repository and was not read. D114:2511 records
  `external_directory: allow` there. The path-boundary plugin is the only NEXUS-provided boundary on those
  paths (verified from the code; the global values are inferred from D114).
- `acp_kilo_config` is the only NEXUS-written config that sets `external_directory: deny`; it combines that
  with `edit`/`bash` `"ask"`, so ACP requests reach `acp_policy` (`orch.py:1966-1974`; `acp_policy.py:108-142`).
- `mode1_kilo_config` deliberately keeps `external_directory: allow`; D114:2558-2559 says this waits for this
  audit's exact path list. The Low integrity profile, not this permission, is the containment.

### 2.2 External paths a worker legitimately needs

These are the paths NEXUS itself puts in front of a worker; they are the candidates for a pattern allowlist.
All citations are code (verified); the exact on-disk layout is the configured one.

| Need | Path (configured) | Evidence |
|---|---|---|
| Completion (done) file, mode0 | `<state>/done/<TID>.json` | `orch.py:588`, `:1885`; placeholder `{DONE_FILE}` at `make_task.py:61`; prompt at `templates/prompts/generic_preamble.md:20` |
| Completion file, restricted | `<agent_dir>/done.json` (inside the agent folder) | `orch.py:588`, `:1882`, `:2053`; `mode1_prompt` at `:584-602` |
| Completion file, agy/Codex/ACP | `<worktree>/.nexus-done.json` (inside the workspace) | `orch.py:1886-1887`, `:2031-2056` |
| Broker client (restricted) | `<supervisor_module_dir>/broker.ps1`; the broker itself is a **named pipe** (`ADCC_BROKER_PIPE`), not a filesystem path | `orch.py:1913-1915`; `mode1_prompt` at `:595-602` |
| Orchestration entry point for mode0 | `<supervisor_module_dir>/orch.py`, `<supervisor_module_dir>/native.py`, and the privacy guard `<project>/privacy/content_free.py` (the `{PYTHON} {ORCH} {NATIVE} {GUARD}` placeholders) | `make_task.py:61-63`; `templates/prompts/_preamble.md:11-15` |
| Heavy/native lane lock and queue | `<root>/locks/HEAVY.lock`, `<root>/locks/HEAVY.queue/<package>.json` (and the `NATIVE` equivalents) | `orch.py:82-84`, `:1253-1296`; settings at `adcc_settings.py:175-177` |
| Dedicated Python (read + execute) | `<agent_python_runtime>/**` (e.g. `~/.nexus-tools/python/<version>/**`) | `orch.py:1857-1863`, `:917-941`, `:862-866` |
| Agent Git (read + execute, restricted) | `<agent_git>/**` (e.g. `~/.nexus-tools/git/<version>/**`) | `orch.py:853-856`, `:903-914` |
| Temp, mode0 | the inherited `%TEMP%`/`%TMP%` | allowlist `orch.py:1430-1434` |
| Temp, restricted | `<agent_dir>/tmp` | `orch.py:846-850` |
| Agent folder, restricted | `<agent_dir>/**` (`repo`, `home`, `tmp`, `xdg`, `done.json`, Kilo's own config/session store) | `orch.py:490-492`, `:520-558`, `:839-850` |
| Kilo config/session store, mode0 | the owner's `~/.config/kilo` and `~/.local/share/kilo` (process startup, not a tool target); the guard marker `~/.config/kilo/content-free-guard.loaded` | `adcc_settings.py:108`; `templates/hooks/content-free-guard.js:9-10` |

Notes:

- The heavy-lane command is run by the worker as a **process** (`orch.py heavy acquire`), so the worker's file
  tools need to read the NEXUS source and write `<root>/locks/**`; a pattern list must include both.
- For restricted workers the broker replaces direct access to `<state>`, which is Medium/no-write-up
  (`orch.py:596-602`); the agent folder is the only writable tree.
- The ACP config needs no external path for the done file because it is inside the workspace; its
  `KILO_CONFIG` file in `<state>/runs` is read by Kilo at startup, not by a tool.

### 2.3 Proposed `external_directory` allowlist (proposal only; no code was changed)

Kilo's permission map uses per-pattern rules in object form (the same shape already used for `bash`; per-agent
rules were verified in `docs/research/harnesses/lighter-local-harnesses.md:116-140`). Whether
`external_directory` accepts exactly that object form should be confirmed once with `kilo debug config` before
shipping; the **set** of patterns below is the audit's proposal, and each entry is derived from the table in
§2.2.

For **mode0 Kilo and the local route** (the overlay is per run, so exact per-run values are available):

```jsonc
"external_directory": {
  "*": "deny",
  "<state>/done/<TID>.json": "allow",
  "<root>/locks/HEAVY.lock": "allow",
  "<root>/locks/HEAVY.queue/*.json": "allow",
  "<root>/locks/NATIVE.lock": "allow",
  "<root>/locks/NATIVE.queue/*.json": "allow",
  "<supervisor_module_dir>/**": "allow",
  "<project>/privacy/**": "allow",
  "<python_runtime>/**": "allow",
  "<temp>/**": "allow"
}
```

For **restricted workers** (`mode1_kilo_config`; the values are known when the clone is created, so `<TID>` and
`<agent_dir>` can be exact):

```jsonc
"external_directory": {
  "*": "deny",
  "<agent_dir>/**": "allow",
  "<python_runtime>/**": "allow",
  "<agent_git>/**": "allow",
  "<supervisor_module_dir>/broker.ps1": "allow"
}
```

For **ACP** keep `"external_directory": "deny"` (`orch.py:1972`): the workspace and the done file are inside the
workspace. If an ACP worker must take the heavy lane itself, add only
`"<supervisor_module_dir>/orch.py": "allow"` and the two lock patterns above; the ACP permission policy still
checks the command cwd (`acp_policy.py:168-193`).

Caution: an `external_directory` pattern list that is too narrow **breaks workers mid-run** (a missing done
file or lock path), which is why D114:2558-2559 deferred it. Adopt the list together with the tests in §4
(R2), and keep the path-boundary plugin's owner allowlist (`nexus-path-boundary.allow.json`,
`nexus-path-boundary.js:123-133`) as the second, independent control for external projects.

---

## 3. Bypass catalogue

### 3.1 What each mechanism actually checks

- **Path-boundary plugin (PB)** is a Kilo `tool.execute.before` hook (`nexus-path-boundary.js:242-252`). It
  handles only `grep`, `glob`, `list`, `codesearch`, `read`, `write`, `edit`, `multiedit`, `patch`,
  `apply_patch`, `lsp`, `bash`, `shell`, `powershell` (`:33-35`); every other tool returns `null` (`:187`).
  - It refuses a session only when the session directory itself is **broad** (`:190-194`). Broad means a drive
    root, a UNC share root, `X:/Users`, an exact profile root, or a protected tree; protected trees are
    `OneDrive*` and `Documents`/`Desktop`/`Downloads`/`Pictures`/`Videos`/`Music` (`:84-103`). A non-protected
    path (another project, `AppData`, a sibling worktree) is **not** refused.
  - For file tools it judges path values (`:226-238`), resolving real paths of the deepest existing ancestor
    (`:106-121`), so `..`, junctions, 8.3 names and `\\?\` resolve when a literal target is present.
  - For shell it checks `workdir`/`cwd` (`:198-204`), recursive command forms (`:38-51,205`), home shorthand
    **only when the command is recursive** (`:205-208`), and literal absolute/UNC/Git-Bash path tokens
    (`:162-169,209-214`). A relative `..` is judged only for recursive commands (`:215-223`).
  - It is an in-process text/shape check, not an OS boundary; the module says so
    (`nexus-path-boundary.js:25-27`).
- **Content-free guard (CFG)** is a Kilo plugin (correction, D146: NEXUS never installed its template, now removed; the
  live global `~/.config/kilo/plugin/content-free-guard.js` is the owner's installation from another project)
  backed by `privacy/content_free.py`; it refuses protected locations and broad user-folder enumeration and
  can inspect a script the command runs. Its rules are in `privacy/privacy_rules.py`: recursive markers
  (`:77-96`), home shorthand (`:105-110`), user roots (`:331-366`), script inspection (`:399-450`) and listing
  checks (`:453-472`). It depends on Python; the 2026-12-07 incident was its unavailability (D114:2507-2510).
- **ACP policy (ACPP)** allows read/edit paths only inside the workspace, after `realpath` and case folding, and
  allows `execute` only when its cwd is inside the workspace; it denies UNC, device paths, ADS, reserved names,
  traversal and escaping links (`acp_policy.py:148-247,265-298`). It does **not** inspect the command's
  arguments, only the cwd (`:168-193`). `session_cwd_default=True` allows a cwd-less command as the workspace
  (`:119-122`; D111:2411-2416).
- **Kilo `external_directory` (KED)** is Kilo's own cooperative check; mode1 and the mode0 overlay currently
  leave it `allow` (or inherit `allow`), ACP sets `deny` (§2.1). In `run` mode Kilo may also cooperatively
  reject some outside paths (`docs/security/research/mode1-blockers.md:299`), but that is not a boundary and is
  not relied on here.
- **Restricted-workers Low integrity (Low)** is an OS mandatory-integrity boundary: the agent clone is Low and
  the supervisor state is Medium/no-write-up/no-read-up; G21 labels cover the credential folders
  (`orch.py:557`, `:839-850`; D73/D74, D99:2126-2145). Low can still **read unlabelled user files** and cannot
  write unlabelled Medium files (D114:2563-2564).
- **G21** is the credential-folder labelling from D99; it covers only the seven credential folders
  (D99:2126-2145, D100:2175-2179), not the rest of the profile.
- **Codex sandbox / MXC (CDX)**: `--sandbox workspace-write` is the default; `danger-full-access` is refused at
  Medium (`orch.py:1825-1832`; D97). On this host the default Windows sandbox backend is disabled, so
  `workspace-write` could not run commands (D97:2065-2068, 2092-2093). The qualified `mxc` mode uses the
  `nexus` profile: `:root` read, `:workspace_roots` write, and explicit denies in `CODEX_MXC_DENY`
  (`orch.py:1833-1836,1062-1075`; D100:2167-2199). MXC does **not** honour integrity labels; its profile is
  the boundary (D100:2180-2182).

### 3.2 Per profile and route

Legend: **PB** path-boundary plugin; **CFG** content-free guard; **ACPP** ACP policy; **KED** Kilo
`external_directory`; **Low** restricted-workers Low integrity; **G21** credential-folder labels; **CDX** Codex
sandbox/MXC; **—** nothing specific. ACPP, KED and CDX are controls the mission names in §1/§2 (or the
harness's own sandbox); they are recorded in addition to the five answer tokens in the mission, because a
table that omitted them would misstate what ACP and Codex actually enforce.

#### mode0 Kilo (cloud or local, Medium)

| Route | Stopped by | Detail |
|---|---|---|
| Direct tool call with an absolute path | PB for broad roots/protected trees; **—** otherwise | `tests/test_path_boundary.py:45-73` covers a profile root, drive root, `X:/Users`, OneDrive, Documents, Desktop; an absolute path to another project or `AppData` is not classified (`:84-103`) |
| `..` traversal | PB for file/recursive targets; **—** for non-recursive shell `..` | `judge` resolves `..` (`:143-155`); the shell `..` loop runs only when recursive (`:215-223`) |
| Junction/symlink created inside the worktree | PB for a target that classifies broad/protected; **—** for a target that does not | `realOf` (`:106-121`); junction test `tests/test_path_boundary.py:76-89`; a junction to `AppData` or another project is not classified |
| 8.3 short names | PB (resolves through `realOf`) for tool targets; **—** in a non-recursive shell relative path | `:106-121`; `:215` only for recursive commands |
| `\\?\` prefixes | PB | `prep` (`:136-141`); test `tests/test_path_boundary.py:57` |
| UNC paths | PB for a share root; **—** for a subfolder of a share | `classify` matches only `//host/share` (`:87`); deeper paths are not classified |
| Environment variables (`$env:USERPROFILE`, `%USERPROFILE%`, `~`) | PB for **recursive** shell commands; CFG for recursive enumeration; **—** for a non-recursive read/listing | `HOME_SHORTHAND` only with `isRecursive` (`:205-208`); CFG's home shorthand is in `recursive_enumeration_hit` (`privacy_rules.py:369-381`), not a single file read |
| Subprocesses (`python -c`, `node -e`, `pwsh -c`) | PB/CFG for recognised recursive forms (`os.walk`, `rglob`, `scandir`, `rg`, recursive PowerShell); **—** for arbitrary code (e.g. `os.listdir`, `fs.readdirSync`, string-built paths) | `RECURSIVE_SHELL` (`:38-51`); CFG `_ENUM_MARKER` (`privacy_rules.py:77-96`) |
| Scripts written to the worktree and run | CFG if it can read the script and finds enumeration/copy; **—** otherwise | `scripts_user_folder_operations` (`privacy_rules.py:430-450`); PB never reads the script |
| Git (`git -C <path>`, `git grep --no-index`) | PB for a literal broad/protected path token; **—** for `git -C ..`, relative `--no-index`, or a non-protected external path | `shellPaths` (`:162-169`); no git-specific rule in PB/CFG |

#### restricted-workers (Low; Kilo gets PB; agy/Codex do not)

| Route | Stopped by | Detail |
|---|---|---|
| Direct absolute path | Low for labelled state/credentials (G21); PB for broad/protected in Kilo; **—** for unlabelled user files | Low guarantee and its limits: D114:2563-2564; G21 scope D99:2126-2145; PB as above |
| `..` traversal | PB in Kilo; Low/G21 otherwise; **—** for unlabelled files | Same PB rules; Low reads unlabelled |
| Junction/symlink inside the worktree | PB in Kilo for broad/protected; **—** for a non-protected external target | `realOf`; Low can read unlabelled; G21 only labelled |
| 8.3 short names | PB resolves in Kilo; Low/G21 otherwise | `realOf` |
| `\\?\` prefixes | PB in Kilo; Low/G21 otherwise | `prep` |
| UNC paths | PB for a share root in Kilo; **—** for a share subfolder (Low's network access is not verified) | PB `:87`; no network test in this audit |
| Environment variables | Low redirects `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`, `TEMP`, `TMP` and `XDG_*` into the agent folder; PB for recursive shell | `orch.py:839-850`; `HOME_SHORTHAND` |
| Subprocesses | Low/G21; PB/CFG for recognised forms; **—** for arbitrary code reading unlabelled files | Low is an integrity boundary, not a read boundary for unlabelled files |
| Scripts | Low/G21; CFG script scan; **—** otherwise | No read boundary at Low for unlabelled files |
| Git | Low/G21; PB for literal broad/protected; **—** for a non-protected external repository | Low reads unlabelled; PB has no git rule |

#### ACP (mode0 only; refused under restricted-workers, `orch.py:429-432`)

| Route | Stopped by | Detail |
|---|---|---|
| Direct absolute path | ACPP + KED for read/edit; PB for execute arguments that name a broad/protected path; **—** for a non-protected external path in an `execute` command | `acp_policy.py:159-167`; `orch.py:1972`; PB `:209-214`; ACPP does not inspect command arguments |
| `..` traversal | ACPP for paths and cwd; **—** for a non-recursive shell `..` in an `execute` command | `acp_policy.py:176-193,225-247`; PB `:215-223` |
| Junction/symlink | ACPP for read/edit (`symlink_escape`); **—** for a non-protected target reached by an `execute` command | `acp_policy.py:237-247`; PB classifies only broad/protected |
| 8.3 short names | ACPP for read/edit; PB for execute | `acp_policy.py:237-247`; PB `realOf` |
| `\\?\` prefixes | ACPP (`device_path`) for paths; PB for execute | `acp_policy.py:205-223`; PB `prep` |
| UNC paths | ACPP denies all UNC; PB only a share root for execute | `acp_policy.py:278-279`; PB `:87` |
| Environment variables | **—** for a non-recursive `execute` read; PB only recursive | ACPP does not expand; PB `HOME_SHORTHAND` is recursive-only |
| Subprocesses | ACPP only checks cwd; PB/CFG recognise some forms; **—** for arbitrary code | `acp_policy.py:168-193` |
| Scripts | CFG script scan; **—** otherwise | ACPP checks only cwd |
| Git | PB for literal broad/protected; **—** for relative/`..`/non-protected | ACPP checks only cwd; PB has no git rule |

#### Codex

| Route | mode0 | restricted-workers |
|---|---|---|
| Direct absolute path | CDX: `workspace-write`/MXC `:root` read allows reads outside the workspace; MXC denies `CODEX_MXC_DENY`; **—** for other user files | Low + CDX; G21 only outside MXC (MXC does not honour labels, D100:2180) |
| `..` / junctions / 8.3 / `\\?\` / UNC | CDX resolves and applies the same read/write policy; **—** for reads of non-denied external paths | Low + CDX |
| Environment variables | **—** (real profile in the process env) | Low redirects the per-user env into the agent folder (`orch.py:839-850`) |
| Subprocesses / scripts / git | CDX applies to commands; reads outside the workspace are allowed except MXC denies; **—** otherwise | Low + CDX |
| Note | On this host the default Windows sandbox backend is disabled, so `workspace-write` is not operational (D97:2065-2068, 2092-2093); MXC is the qualified route (D100) | Codex is not `danger-full-access` at Low either (D97:2077-2078) |

#### agy (Antigravity)

| Route | mode0 | restricted-workers |
|---|---|---|
| Every route (absolute path, `..`, junction, 8.3, `\\?\`, UNC, env vars, subprocess, scripts, git) | **—**: agy gets no NEXUS Kilo config, no PB and no ACP policy; `agy_adapter.build_argv` only sets flags/settings (`agy_adapter.py:98-130`) and `orch.runworker` runs it with the inherited cwd (`orch.py:1808-1816,1925`). The CFG is a Kilo plugin, not an agy hook. | Low + G21 only; unlabelled user files remain readable (D114:2563-2564) |

This is the weakest worker path: in mode0 agy has no NEXUS-side boundary at all.

#### Principal (architect)

| Route | Stopped by | Detail |
|---|---|---|
| Bash/Glob/`cd`/`git -C` outside the allowed directories | Claude Code's working-directory confinement | `--add-dir <state>`, `--add-dir <worktree_parent>` (`orch.py:3108-3114`); D19:188-193 |
| `Read` of an absolute path outside | **—** (observed to work in the first real activation) | D19:188-191 |
| Env vars/subprocess/git | Claude Code's sandbox for Bash; the principal is a trusted Medium component | D19; D73/D78 |

The principal is not a worker profile. It is deliberately trusted Medium and is authorized to read the state
directory and every worktree; the audit records its `Read` exposure rather than treating it as a worker bypass.

### 3.3 Residual gaps (the important part)

1. **Non-protected external paths.** PB protects user *trees* and broad roots, not sibling projects or
   `AppData`. A mode0 Kilo or ACP `execute` command can read `C:/.../other-project/x` or an `AppData` file with
   a literal path; Low can read it too; G21 covers only credentials. This is the largest remaining hole after
   the plugin.
2. **Non-recursive shell reads.** `HOME_SHORTHAND` is enforced only for recursive commands
   (`nexus-path-boundary.js:205-208`), so `type $env:USERPROFILE\Documents\x` or
   `python -c "print(open(...).read())"` is not stopped by PB when it is not a recognised recursive form.
3. **Junctions to non-protected targets.** `realOf` only helps when the resolved target *classifies*; a
   junction to another project or `AppData` is allowed by PB and readable at Low.
4. **UNC subfolders.** PB classifies only `//host/share`; a deeper `//host/share/dir` is not a broad root.
5. **Arbitrary subprocess code.** Any text-based check is evadable (`nexus-path-boundary.js:25-27`);
   `os.listdir`, `fs.readdirSync`, encoded or string-built paths are not in `RECURSIVE_SHELL`/`_ENUM_MARKER`.
6. **Script contents.** PB never reads a script; CFG reads only a script the command names and only for
   enumeration/copy patterns (`privacy_rules.py:399-450`). A script doing a single-file or listdir read over a
   non-protected external path passes.
7. **agy mode0.** No PB, no ACPP, no sandbox; only the content-free guard's Kilo hooks would apply, and it is
   not an agy hook.
8. **Codex `workspace-write`.** Reads outside the workspace are permitted except the MXC deny list; on this
   host the backend is disabled anyway (D97), so this is a future risk, not a current one.
9. **Malformed/relative worktrees.** Every harness except the restricted clone inherits the fallback in §1.3;
   ACP is the most dangerous because the fallback becomes the policy workspace.

---

## 4. Recommendations, ranked by risk reduction per unit of breakage risk

Each recommendation names the refusal case and the legitimate case required by D26; the test can live in the
existing `tests/test_path_boundary.py`, `tests/test_acp_policy.py` or a new `tests/test_worktree_validation.py`.

### R1 (first): validate the worktree once, at creation and at launch

Make `valid_worktree(path)` require: a non-empty string; an absolute path; an existing directory; not a drive
root; not `Path.home()`; not `X:/Users`; not inside a protected user tree; and, for a derived worktree, inside
`S.worktree_parent`. Call it from `add_task`, `make_task`, `ensure_worktree`, `launch` and `runworker` (and from
ACP before `workspace_policy`). Refuse with a stable token (e.g. `worktree_not_confined`) so the task becomes
`DISPATCH_FAILED` before any process starts.

- **Why first:** it closes F1-F4, the root cause for every harness, with little code and very low breakage:
  all legitimate producers already derive an absolute path from `S.worktree_parent` (`make_task.py:51-55`,
  `orch.py:808-811`).
- **Refusal test:** `orch.add_task` with `worktree` = `""`, `"."`, `"../x"`, `str(Path.home())`, `"C:/"` is
  rejected and no runner/run record is created.
- **Legitimate test:** a task with `S.worktree_parent/<prefix><branch>` is accepted; `ensure_worktree` creates
  it; a stub run starts and exits 0.
- **Risk:** an owner who deliberately used `--worktree` outside `worktree_parent` would now be refused; that is
  the intended tightening, and the report should record it.

### R2: make `external_directory` a per-run pattern allowlist

Replace `"allow"` in `mode1_kilo_config` (`orch.py:575`), the mode0 overlay (`path_boundary.py:32-36`) and the
lean agent (`localroute.py:182`) with the `"*": "deny"` plus pattern maps in §2.3. Keep ACP `deny`. This makes
Kilo's own cooperative check a second line behind PB for the direct-absolute-path route.

- **Why second:** large reduction for the simplest bypass (direct absolute path), with a bounded, testable
  configuration change; breakage is the main risk and is controlled by the legitimate-path test.
- **Refusal test:** a unit test asserts the generated mode0 overlay and `mode1_kilo_config` contain no
  `"external_directory": "allow"` and include the exact done/locks/source/python/temp patterns; a simulated
  external read is denied by the resolved rule set.
- **Legitimate test:** the same config still lets the worker read/write its done file, read the NEXUS source,
  run the dedicated Python, write the heavy lock and use temp. A real `kilo debug config` check (once) validates
  the object form.
- **Risk:** a missed pattern breaks a worker mid-run. Keep a single source of truth for the patterns and derive
  them from settings, not literals.

### R3: harden the path-boundary plugin for the residual paths

Three small changes: (a) treat a session inside a protected tree, not only a *broad* one, as a refusal for all
file/shell tools; (b) apply `HOME_SHORTHAND` to every shell command, not only recursive ones; (c) add a
"target must be inside the worktree or an allowlisted external root" rule (the owner allowlist already exists,
`nexus-path-boundary.js:123-133`) so a non-protected sibling project/`AppData` read is refused. This is the
direct fix for residual gaps 1-5 in §3.3.

- **Why third:** it closes the largest remaining class (non-protected external paths and env-var reads) for
  every Kilo profile; it has higher breakage risk than R1/R2 because the allowlist must be complete.
- **Refusal test:** read `C:/Users/tester/OtherProject/x`, `bash "type $env:USERPROFILE\\Documents\\x"`, and a
  junction to an arbitrary external directory are refused.
- **Legitimate test:** the existing 16 legitimate calls in `tests/test_path_boundary.py:92-117` still pass,
  including the done file outside the worktree, one named file under the profile, and a named NEXUS script.
- **Risk:** too broad a rule breaks the legitimate `~/.config/kilo/kilo.jsonc` read
  (`tests/test_path_boundary.py:106`) and the done-file write. The allowlist must be explicit.

### R4: reject a relative/missing ACP workspace before `session/new`

In `run_acp_task`, require `os.path.isabs(task["worktree"])` and `Path(...).is_dir()` before constructing the
policy; make `AcpClient.new_session` check `os.path.isabs` (the message at `acp.py:238-239` already claims it).
This prevents the fallback cwd from becoming the policy workspace (F4).

- **Why fourth:** smaller blast radius than R3, but it removes the worst consequence of F1 for ACP.
- **Refusal test:** `workspace_policy(".", ...)` / `new_session(cwd=".")` raise; a dispatch with a relative
  worktree fails before the agent starts.
- **Legitimate test:** an absolute workspace is accepted; a read inside it is allowed and a read outside is
  denied (the existing `tests/test_acp_policy.py:103-174,176-311` cover both).

### R5: give agy a boundary or confine it to restricted-workers

Option A: refuse agy dispatch at mode0 unless an owner-configured boundary (a guard hook or an equivalent
plugin) is present. Option B: require `restricted-workers` for agy, as ACP already requires mode0. Record the
choice in DECISIONS. Codex `workspace-write` should get the same review: MXC is the qualified route; the
default `workspace-write` was not operational on this host (D97).

- **Why fifth:** agy mode0 is currently unbounded; the fix changes dispatch policy and is more visible than
  R1-R4.
- **Refusal test:** a mode0 agy dispatch without an approved boundary returns a refusal (e.g.
  `agy_boundary_missing`); a mode0 Codex dispatch with `workspace-write` is refused or held unless MXC is
  qualified.
- **Legitimate test:** agy on `restricted-workers` starts in the Low clone with the redirected env and writes
  `.nexus-done.json`; a stub Codex MXC run starts with the `nexus` profile.

### R6: narrow the principal's `--add-dir` surface

The principal gets the whole state directory and the whole worktree parent (`orch.py:3108-3114`) and
`--permission-mode auto` (`adcc_settings.py:50`). At minimum keep `<state>/logs` out of the allowed directories
(it is already protected by rule, not by this sandbox: D19:192-193) and prefer per-worktree add-dirs over the
whole parent. This is a trust-boundary refinement for a trusted component, not a fix for a worker bypass.

- **Why last:** the principal is trusted Medium by design; the change reduces accidental reach without
  changing worker containment.
- **Refusal test:** the principal argv does not contain a top-level broad root (drive/profile) and does not add
  `<state>/logs`; a request to search a sibling worktree outside its task is refused by the harness.
- **Legitimate test:** the principal can read its own state, the worktree of the task under review, and run
  `git -C <worktree>`.

---

## 5. Evidence and limitations

### 5.1 Commands run

Read-only inspection used `Read`, `Grep`, `Glob` and `git status/log` inside this worktree only. The one
behavioural measurement (Windows `cwd` semantics, in this worktree, no files created):

```
python -c "import subprocess,sys,os; print('parent',os.getcwd()); r=subprocess.run([sys.executable,'-c','import os;print(os.getcwd())'],cwd='',capture_output=True,text=True); ..."
-> OSError: [WinError 123] The filename, directory name, or volume label syntax is incorrect.
   parent C:\Users\goe\.dcc\projects\dcc-auto\worktrees\wt-r18a-worker-cwd-audit

python -c "from pathlib import Path; import os; print(str(Path('')), Path('').exists(), os.path.abspath(''))"
-> '.' True C:\Users\goe\.dcc\projects\dcc-auto\worktrees\wt-r18a-worker-cwd-audit
```

The documentation check on the final head (also recorded in `reports/R18A.md`):

```
python -m pytest tests/test_docs_integrity.py -q
```

### 5.2 Limitations

- **Not executed:** no real Kilo, agy, Codex or ACP session was launched; no test suite other than the docs
  check was run in this audit. The existing plugin/ACP tests are cited as coverage, not as results of this run.
- **External-tool semantics:** Kilo's `external_directory` object form, Codex's `workspace-write` read surface
  on Windows, agy's lack of a NEXUS boundary, and Low's network-share access are inferred from the code, the
  DECISIONS records and the harness docs; they were not re-qualified here.
- **The global Kilo config was not read** (it is outside the repository). Its `external_directory: allow` is
  taken from D114:2511; the other global permissions are unknown.
- **No filesystem search outside the worktree** was performed, and no `<state>/logs` or user folder was read.
- The audit is a snapshot of the code at the committed head; line numbers will move.

### 5.3 Open questions for the principal

1. Should an owner-supplied `--worktree` outside `S.worktree_parent` remain legal? R1 would refuse it; the
   alternative is an explicit owner allowlist.
2. Is `external_directory` in this Kilo version an object-pattern map (the `bash` shape) or only a string? A
   one-shot `kilo debug config` check settles it.
3. Should mode0 Codex/agy be allowed at all, or should they require `restricted-workers`/MXC as a condition of
   dispatch? The audit recommends at least a recorded boundary for agy.
4. Does the restricted-worker Low environment still load the global content-free guard (its XDG config is
   redirected into the agent folder, `orch.py:846-850`)? The NEXUS boundary plugin is loaded explicitly; the
   guard is not relied on for Low.
5. Should the principal's `Read` be confined like Bash/Glob, or is its broad read access an accepted part of
   the trusted Medium role (D19/D73/D78)?
