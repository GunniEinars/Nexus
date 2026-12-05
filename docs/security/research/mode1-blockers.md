# Mode 1 compatibility blockers: Git Bash, Claude Code and Kilo at Low integrity (experiment record)

Date: 2026-12-05. Host: Windows 11 Enterprise 10.0.26200, standard user `STOFA\goe`, session 1, Medium integrity,
no admin. Mandate: ISO §2 (resolve the Mode 1 blockers first; no Medium-integrity shell broker; do not weaken the
boundary) and §6 (honest guarantees). Background: `windows-agent-isolation.md` (T1), `../THREAT_MODEL.md` §6.

Labels: **[EXP]** verified by experiment on this host today; **[DOC]** vendor documentation or source (URL and commit
given); **[INF]** inferred, not verified.

Method and limits:
- All experiments ran in `%TEMP%\nexus-mode1-exp`, deleted afterwards. Low-integrity children were started with
  the repository's `src/command_center/lowil.py` (`spawn_low`, `set_label`) from the Microsoft Store Python 3.12.
  Each child got a full explicit environment.
- No admin, no installation, no registry or firewall change. Only processes I started were affected.
- No real credential file was read. No real model request was made.
- To exercise the harnesses' tool loops without a model or a credential, Claude Code and Kilo were pointed at a
  **loopback mock** API: a Medium Python process on 127.0.0.1 that returns one scripted tool call, then a final text.
  The mock was given dummy keys (`ANTHROPIC_API_KEY=dummy-not-a-real-key`, `DEEPSEEK_API_KEY=dummy-deepseek-key`)
  through `ANTHROPIC_BASE_URL` and a Kilo `provider.deepseek.options.baseURL` override.
  **These are stub runs, not real-provider runs.** They show that the harness starts and executes its shell tools at
  Low. They do not show model behaviour, and they are not the "genuine engineering session" ISO §2 requires.
- Binaries used: Git for Windows (msys runtime `3.6.5-22c95533`, `%LOCALAPPDATA%\Programs\Git`), `claude.exe`
  2.1.336, `kilo.exe` 7.8.40.

---

## Summary

| Blocker | Root cause | Decisive result | Recommendation |
|---|---|---|---|
| A. Git Bash at Low | msys opens its per-installation object directory `\BaseNamedObjects\msys-2.0S5-<key>` with `OBJ_OPENIF` and write rights (`DIRECTORY_CREATE_OBJECT`/`CREATE_SUBDIRECTORY`). When the owner's Medium msys processes already hold it, it carries an implicit Medium no-write-up label, so a Low open fails with 0xC0000022 | **Git Bash runs at Low from a private copy of the Git for Windows tree** (different path, so a different key, so a separate Low-created namespace). bash, coreutils, git, and git hooks via `sh` all work [EXP] | Agents use a dedicated, read-only (Medium-labelled), agent-only Git copy. The supervisor must also **hold the owner's namespace directories open** to stop Low squatting (see A.4) |
| B. Claude Code at Low | Only Git Bash, as above. Claude Code itself starts at Low with `CLAUDE_CONFIG_DIR` and TEMP redirected | Starts at Low. Without Git Bash it logs "Git Bash not found; BashTool will be unavailable" and uses the **PowerShell tool**, which ran at Low end to end. With `CLAUDE_CODE_GIT_BASH_PATH` pointing at the private copy, **the Bash tool also ran at Low**, including git and a hook [EXP, mock API] | Supported configuration (A or PowerShell). The credential has to be readable by the Low principal, so every Low process can read it |
| C. Kilo at Low | Kilo probes write access to `~/.local/state/kilo` and creates the data, config, cache and tmp folders at startup | With `XDG_{CONFIG,DATA,STATE,CACHE}_HOME`, `USERPROFILE`/`HOME` and `TEMP` pointed into a Low-labelled folder: `--version`, `debug paths`, `debug config` and a full `kilo run` tool loop work at Low. It writes only there. Its shell tool used Windows PowerShell 5.1 [EXP, mock API] | Use the exact environment in C.3. `DEEPSEEK_API_KEY` reaches Kilo by inheritance and is visible to the agent's own shell commands and to every other Low process |

None of the recommendations uses a Medium-integrity process to execute agent commands.

---

## A. Git Bash (msys2 runtime) at Low integrity

### A.1 Root cause, from source [DOC]

Sources:
- The installed runtime: `git-for-windows/msys2-runtime` commit `22c9553388114c3178f1f3e0e24db123c68d313a`
  (`uname`: `3.6.5-22c95533`).
- Upstream: `msys2/msys2-runtime` commit `50c44b7c03c8a3298dc838b8768973e2020b9ed6` (branch `msys2-3.6.12`).

The code below is identical in both.

- `winsup/cygwin/mm/shared.cc`, `get_shared_parent_dir()` (L38):
  - name: `\BaseNamedObjects\<shared_id>-<installation_key>`, which is the **global** BNO, not the session one;
  - `InitializeObjectAttributes(&attr, &uname, OBJ_OPENIF, NULL, everyone_sd(CYG_SHARED_DIR_ACCESS))`;
  - `NtCreateDirectoryObject(&shared_parent_dir, CYG_SHARED_DIR_ACCESS, &attr)`;
  - any failure leads to `api_fatal("NtCreateDirectoryObject(%S): %y")`, which is exactly the message we see.

  <https://github.com/git-for-windows/msys2-runtime/blob/22c9553388114c3178f1f3e0e24db123c68d313a/winsup/cygwin/mm/shared.cc>
- `get_session_parent_dir()` (L65): the same call on `\Sessions\BNOLINKS\<SessionId>\<shared_id>-<key>`, with the
  same SD and access. It is used for the session-scoped objects.
- `winsup/cygwin/local_includes/ntdll.h` L96: `CYG_SHARED_DIR_ACCESS = DIRECTORY_QUERY | DIRECTORY_TRAVERSE |
  DIRECTORY_CREATE_SUBDIRECTORY | DIRECTORY_CREATE_OBJECT | READ_CONTROL`. The create rights are generic-write rights
  for a directory object, so the mandatory no-write-up policy blocks them.
- `winsup/cygwin/sec/helper.cc` L687, `_everyone_sd()`: the DACL is a single ACE, Everyone ⇒ `CYG_SHARED_DIR_ACCESS`.
  There is **no SACL or mandatory label**, so a new directory gets the creator's integrity: Medium if a Medium msys
  created it, Low if a Low one did.
- `winsup/cygwin/mm/cygheap.cc` L162–219, `init_installation_root()`: `installation_key =
  hash_path_name(0, <final path of msys-2.0.dll>)`. The comment says: *"different Cygwin installations generate
  different object names and so are isolated from each other"*. The key depends **only on the DLL's path**.
- Inside that directory, `open_shared()` (L127) uses `CreateFileMappingW`, and on `ERROR_ALREADY_EXISTS` it **reuses
  the existing section**. Examples are `shared_info::create()` (L278, section `shared.5`: tty table, pid source) and
  `user_info::create()` (L221, section `<user SID>.1`: the per-user **mount table**).
- The msys2-runtime has **no low-integrity code path**: the only integrity SIDs referenced are Medium, High and
  System, in `sec/helper.cc`. No `CYGWIN`/`MSYS` environment option changes the namespace or the key. The documented
  options are export, error_start, glob, pipe_byte, proc_retry, reset_com, wincmdln, winjitdebug, winsymlinks and
  disable_pcon (<https://cygwin.com/cygwin-ug-net/using-cygwinenv.html>) [DOC]. The only knob is the `disabled_key`
  property, patched into the DLL binary with cygcheck (cygheap.cc comment). It would make *all* installations share
  one name, which is the opposite of what we need.

### A.2 Namespace facts on this host [EXP]

| Object | Security descriptor (SDDL, read with `GetKernelObjectSecurity`) |
|---|---|
| `\BaseNamedObjects` (global) | `D:(A;;CCDCLCSWRC;;;WD)…S:AI(ML;;NW;;;LW)`: Everyone may create objects and subdirectories, and the label is **Low** |
| `\Sessions\1\BaseNamedObjects` | the logon SID may create; label **Low** |
| `\BaseNamedObjects\msys-2.0S5-d7eb2de32c348957` (owner's install, held by the owner's running `bash.exe`/`nohup.exe`) | `D:(A;;CCDCLCSWRC;;;WD)`, **no explicit label**, so the implicit label is Medium no-write-up. Contents: `shared.5`, `<SID>.1`, `cygpid.*`, `winpid.*` |

From a Low process (`probe_low.py`):

| Operation | Result |
|---|---|
| open the owner dir with `CYG_SHARED_DIR_ACCESS` | **0xC0000022** |
| `OBJ_OPENIF` create of the owner dir (exactly what msys does) | **0xC0000022** |
| open the owner dir with QUERY \| TRAVERSE \| READ_CONTROL | success (read-up is allowed) |
| create a *new* directory in the global BNO and in `\Sessions\BNOLINKS\1` | success; the new directory is labelled `S:(ML;;NW;;;LW)` |

**Root cause (confirmed).** Git Bash fails at Low because the owner's Medium msys processes already own the
namespace for that installation key. `OBJ_OPENIF` then opens the existing object, the Medium no-write-up label denies
the requested create rights, and msys has no fallback.

This also explains the earlier T1 observations:
- Pre-creating a Low-labelled directory from Medium "did not help" because the name already existed; `OBJ_OPENIF`
  just returns the existing Medium object.
- "A copy at another path computed the same name" is explained by the key depending only on the path of
  `msys-2.0.dll`. A copied `bash.exe` that still loads the original DLL (from PATH) gets the original key [INF].
  With the whole `usr\bin` copied, the name differs (A.3).

### A.3 Making it work: private copy of the tree [EXP]

| Experiment | Result |
|---|---|
| Original `bash.exe -c "echo hi"` at Low | `fatal error - NtCreateDirectoryObject(\BaseNamedObjects\msys-2.0S5-d7eb2de32c348957): 0xC0000022` (reproduced) |
| Copy of `Git\usr\bin` + `etc` to `…\gitcopy` (92 MB), bash at Low | **works**: `BASH-OK 5.2.37`, `uname`, `ls /`. New namespace `msys-2.0S5-1343d936c31083a9`, created by Low and labelled Low (global and session) |
| Same, worktree, HOME and TEMP in a folder labelled `S:(ML;OICI;NW;;;LW)` | `git init/add/commit` work, `sed -i` works, a `pre-commit` hook ran, `find`/`awk`/`grep` work, writing `$TMP` works. Writing `C:\Users\goe\…` is **denied** |
| Original mingw `git.exe` at Low running a hook, `sh` from the *original* `usr\bin` | the hook's `sh.exe` dies with the same 0xC0000022 |
| Same, with the copy's `usr\bin` on PATH instead | hook runs |
| Claude Code Bash tool (`CLAUDE_CODE_GIT_BASH_PATH=<copy>\usr\bin\bash.exe`) with the original `mingw64\bin` | hook resolved the **original** `sh.exe` and died |
| Claude Code Bash tool with a **full copy of the whole Git for Windows install** (430 MB; `CLAUDE_CODE_GIT_BASH_PATH=<copy>\bin\bash.exe`, PATH `<copy>\cmd`) | `MINGW64_NT`, `git` from `/mingw64/bin`, the hook printed `HOOK-OK`, the commit succeeded, the profile write was denied |

Conclusion: **Git Bash runs at Low when the agent uses a complete Git for Windows installation at a path no Medium
process ever runs msys from.** Partial copies leak back to the owner's install through git's `sh` lookup.

### A.4 Security implications and a new finding [EXP]

1. **Low can squat a Medium msys namespace, and has write access to it.** `\BaseNamedObjects` lets Low create
   subdirectories. If no Medium process of an installation is running, a Low process can create that installation's
   directory first, and the Medium msys process will join it. Test, using only a scratch copy (`gitcopy2`, key
   `86f9d209e451f791`):
   - a Low process created the global and session directories and planted a writable 1 MB section `shared.5`
     (`squat_low.py`);
   - a Medium `bash.exe` from `gitcopy2` then **started normally inside the Low-owned namespace**;
   - the planted section went from all zero to `79455f20b8e70000…`: **a Medium msys process initialised and used
     shared memory that a Low process holds a write handle to.**

   The same applies to `<SID>.1` (the mount table) and `cygpid.*`. Consequence: a Low agent could alter the state of
   the owner's Medium Git Bash (mount table, tty and pid tables). That is a write-up across the integrity boundary
   [INF on exploit details; EXP on the primitive]. This exposure exists for any Low process on the machine. Mode 1
   makes it relevant because it deliberately runs untrusted code at Low.
2. **Mitigation verified (D26, both paths).** The Medium supervisor pre-creates and **holds open** the owner's
   namespace directories:
   - `\BaseNamedObjects\msys-2.0S5-<owner key>` and `\Sessions\BNOLINKS\<session>\msys-2.0S5-<owner key>`;
   - each with the same DACL as msys (Everyone ⇒ `CYG_SHARED_DIR_ACCESS`) and the default (Medium) label, using
     `OBJ_OPENIF`, so it simply joins the directory if the owner's msys already holds it (`guard_medium.py`).

   Results:
   - the Low squat was **denied** (0xC0000022 on both directories);
   - the legitimate Medium `bash.exe` of that installation **still ran** (`MEDIUM-BASH-RAN-WITH-GUARD`);
   - a Low `bash.exe` of that installation failed, as intended.

   The handles must be held for as long as any agent runs. The key is computable: run that installation's bash once
   at Medium and read the name, or reimplement `hash_path_name`.
3. **The agent Git copy's namespace is shared by every Low process.** It is created by Low, labelled Low, and its
   DACL grants Everyone. Every Low process can open it and its sections. Agents using the same copy share msys state:
   - one agent can tamper with another's mount table or pid table;
   - per-agent copies give distinct names but no protection, because the names are computable and the objects are
     Low.

   This is consistent with Mode 1 offering **no individual agent isolation** (ISO §4, §6). Mode 1 must not claim it.
4. **Never run the agent Git copy at Medium.** A Medium msys process started from the agent copy would join the
   Low-writable namespace, which is the problem in A.4.1. The supervisor's own git use must keep using the owner's
   install, or mingw `git.exe` without `sh`.
5. **Protect the agent Git copy's files.** It should live outside `%LOCALAPPDATA%` (D18 virtualization) and outside
   every Low-writable folder, with the default Medium no-write-up label, so agents can execute it but cannot trojan
   it. The scratch copy in `%TEMP%` had exactly that inherited label, and Low could execute it.
6. Low processes can **read** (query and traverse) the owner's Medium msys namespace and, subject to the section
   DACLs, map its sections for reading [EXP for the directory; INF for the sections]. This is a minor information
   leak (pids, tty use).

### A.5 Recommendation (does not weaken the boundary)

- Ship an **agent-only Git for Windows copy**: one per host, read-only to Low, outside `%LOCALAPPDATA%`, updated by
  the owner. Point agents at it with `CLAUDE_CODE_GIT_BASH_PATH=<copy>\bin\bash.exe`, `KILO_GIT_BASH_PATH` (if Kilo
  should use bash) and `PATH=<copy>\cmd;…`. Keep the owner's own Git install off the agent PATH.
- The supervisor **guards the owner's msys namespaces** (A.4.2) before starting any Low agent, and fails closed if
  it cannot.
- Record the residual risk: the agent msys namespace is writable by all Low processes, so there is no cross-agent
  isolation of msys state.

---

## B. Claude Code at Low integrity

### B.1 Documentation [DOC]

- **Git Bash is optional on native Windows.** "Installing Git for Windows is optional. It provides Git Bash, which
  the Bash tool and the Monitor tool need." "Without Git for Windows, Claude Code runs shell commands via the
  PowerShell tool." <https://code.claude.com/docs/en/setup#set-up-on-windows>
- **PowerShell tool.** "Windows without Git Bash: the tool is enabled automatically". With Git Bash it is "on by
  default for claude.ai and Console accounts". `CLAUDE_CODE_USE_POWERSHELL_TOOL=0/1` turns it off or on. It
  "auto-detects `pwsh.exe` for PowerShell 7+ with a fallback to `powershell.exe` for PowerShell 5.1". Preview
  limitations: profiles are not loaded, and there is no sandboxing on Windows.
  <https://code.claude.com/docs/en/tools-reference#powershell-tool>
- The Monitor tool on Windows is available only with Git Bash (same page).
- `CLAUDE_CODE_GIT_BASH_PATH`: path to `bash.exe`. An invalid path is ignored and Git Bash is auto-detected.
  `CLAUDE_CODE_TMPDIR`: Claude Code's own temp files, default `os.tmpdir()`, plus `\claude\`. `CLAUDE_CONFIG_DIR`:
  "All settings, session history, and plugins are stored under this path."
  <https://code.claude.com/docs/en/env-vars>
- **Credentials.** "On Windows, credentials are stored in `%USERPROFILE%\.claude\.credentials.json` … If you've set
  `CLAUDE_CONFIG_DIR`, Claude Code keeps the `.credentials.json` file under that directory instead."
  Alternatives: `CLAUDE_CODE_OAUTH_TOKEN` (env; generated with `claude setup-token`), `ANTHROPIC_API_KEY`, and
  `apiKeyHelper`. <https://code.claude.com/docs/en/authentication#credential-management>,
  <https://code.claude.com/docs/en/env-vars>
- Claude Code on native Windows has no sandbox of its own ("Not supported").
  <https://code.claude.com/docs/en/setup#set-up-on-windows>

### B.2 Experiments [EXP]

Environment: clean allowlist (no inherited `CLAUDE*`/`ANTHROPIC*`).
- `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`, `TEMP`/`TMP` and `CLAUDE_CONFIG_DIR` all point into a folder
  labelled `S:(ML;OICI;NW;;;LW)`.
- `DISABLE_AUTOUPDATER=1`.
- PATH = System32 + Windows + WindowsPowerShell, with **no Git**.

| Run at Low | Result |
|---|---|
| `claude --version` | `2.1.336 (Claude Code)`, exit 0 |
| `claude --help` | usage text, exit 0 |
| `claude -p "hi" --debug`, no credentials | exit 1, **`Not logged in · Please run /login`**. The debug log shows startup completed: `Git Bash not found; BashTool will be unavailable`, then `Could not resolve authentication method`. It failed only at authentication |
| `claude -p … --allowedTools PowerShell` against the loopback mock (dummy key, `ANTHROPIC_BASE_URL=http://127.0.0.1:18765`) | The mock received 14 tools including `PowerShell` (and no `Bash`). The tool result came back: `Low Mandatory Level S-1-16-4096`, writing a file in the project worked, `Access to the path 'C:\Users\goe\nexus-x.txt' is denied`, PowerShell `5.1.26100.9818`. Final answer returned, exit 0 |
| Same with `--allowedTools Bash`, `CLAUDE_CODE_GIT_BASH_PATH=<full Git copy>\bin\bash.exe` | Bash tool ran at Low: `MINGW64_NT`, git init, a hook `HOOK-OK`, a commit, `Permission denied` on the profile |

Folders written at Low:
- `CLAUDE_CONFIG_DIR` (`.claude.json` and its backups, `debug/`, `projects/<cwd>/…jsonl`, `sessions/`,
  `session-env/`, `shell-snapshots/`, `plugins/store/`, `.last-cleanup`);
- `%TEMP%\claude\…` (task output) and `%TEMP%\claude-*-cwd`;
- the working directory;
- `%LOCALAPPDATA%\Microsoft\Windows\PowerShell\StartupProfileData-NonInteractive`, written by PowerShell itself.

Nothing was written to the redirected `home` root or `APPDATA`. With `CLAUDE_CONFIG_DIR` set, `.claude.json` lives
inside it, not in `%USERPROFILE%` [EXP].

### B.3 Assessment

- **Claude Code starts and runs its shell tools at Low.** Two supported configurations work:
  - (i) no Git Bash: the PowerShell tool only. Git still works through mingw `git.exe` if it is on PATH, except
    hooks that need `sh`;
  - (ii) Git Bash from the agent-only Git copy (A.5).

  Neither needs any Medium helper. What is still unproven (ISO §2 list): a real-model session covering file editing
  (the Edit/Write tools), persistence and resume, cancellation, recovery, and broker communication. The next step is
  a bounded real-provider run, recorded in EVIDENCE.md.
- **Writable folders it needs:** its own `CLAUDE_CONFIG_DIR`, TEMP (or `CLAUDE_CODE_TMPDIR`), the worktree, and a
  Low-writable `LOCALAPPDATA` for PowerShell. Without the last, PowerShell's profile-data write is expected to fail
  harmlessly [INF].
- **Authentication in Mode 1 (the decisive constraint).** The principal must read its Claude credential, as
  `.credentials.json` in its Low config folder, `CLAUDE_CODE_OAUTH_TOKEN`, or `ANTHROPIC_API_KEY`.
  - A **file** readable by the Low principal is readable by **every Low process** of the user: other agents, and
    browser or other Low helpers. MIC gives no per-process read protection at the same level.
  - An **environment variable** is no better. A Low process opened another Low process with
    `PROCESS_QUERY_INFORMATION|PROCESS_VM_READ` and read its environment block, recovering the secret
    `NEXUS_FAKE_SECRET=dummy-token-low` [EXP, `readenv.py`]. The same read against a Medium process was **denied**
    (error 5) [EXP].
  - So in Mode 1 the principal's Claude credential is exposed to all Low agents, including DeepSeek workers.
    **Mode 1 provides no individual agent isolation**, and must not be described as protecting the Claude
    credential from workers.
  - Mitigations that keep the boundary:
    - use a **dedicated, revocable, least-privilege credential** for the agent: a separate `claude setup-token`
      token or a separate Console API key with a spend limit. Never use the owner's interactive login;
    - put it **only** in the principal's environment, not in a shared file;
    - accept and document that every Low process can read it.

    Real separation needs Mode 2 (a separate account) or a future per-agent restricted-SID/AppContainer token.

---

## C. Kilo at Low integrity

### C.1 Source [DOC]

Kilo-Org/kilocode tag `v7.8.40` = commit `c0b44ac0b63b4c8354db3b36ac0ed19a552ccc56`.

- `packages/core/src/global.ts`: `data = xdgData/kilo`, `cache = xdgCache/kilo`, `config = xdgConfig/kilo`,
  `state = resolveState(xdgState/kilo, XDG_STATE_HOME ? undefined : data/state)`, `tmp = os.tmpdir()/kilo`,
  `log = data/log`, `bin = cache/bin`, `repos = data/repos`, `home = KILO_TEST_HOME ?? os.homedir()`.
  `make()` uses `config: Flag.KILO_CONFIG_DIR ?? Path.config`, but `ensureRealDir(Path.config)` still creates the
  XDG one.
  <https://github.com/Kilo-Org/kilocode/blob/c0b44ac0b63b4c8354db3b36ac0ed19a552ccc56/packages/core/src/global.ts>
- `packages/core/src/kilocode/global.ts`, `resolveState()`/`writable()`: writes a probe file
  `.kilo-write-<pid>-<uuid>`. That probe is the T1 `EPERM … .kilo-write-…` failure.
- `xdg-basedir` (<https://github.com/sindresorhus/xdg-basedir/blob/main/index.js>): `XDG_DATA_HOME`,
  `XDG_CONFIG_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME`, each falling back to `os.homedir()` plus
  `.local/share`, `.config`, `.local/state` or `.cache`.
- `packages/core/src/shell.ts`: on Windows the shell is `$SHELL` if set, else the first of
  `[pwsh, powershell, gitbash(), %COMSPEC%]`. `gitbash()` = `KILO_GIT_BASH_PATH`, else `<git.exe>\..\..\bin\bash.exe`.
- `packages/core/src/flag/flag.ts`: `KILO_CONFIG_DIR`, `KILO_CONFIG`, `KILO_CONFIG_CONTENT`,
  `KILO_DISABLE_AUTOUPDATE`, `KILO_GIT_BASH_PATH`, `KILO_DISABLE_CLAUDE_CODE*`, `KILO_DISABLE_MODELS_FETCH`, `KILO_DB`
  and others.
- The DeepSeek provider (from the `models.json` Kilo cached at Low): `env: ["DEEPSEEK_API_KEY"]`,
  `npm: @ai-sdk/openai-compatible`, `api: https://api.deepseek.com`.

### C.2 Experiments [EXP]

Clean environment; Low-labelled `work\kilo`; no credentials for the first three rows.

| Run at Low | Result |
|---|---|
| `kilo --version` | `7.8.40`, exit 0. In T1 this failed with EPERM |
| `kilo debug paths` | every path is under the scratch folder: home `…\kilo\home`, data `…\xdg\data\kilo`, bin `…\xdg\cache\kilo\bin`, log, repos, cache, config `…\xdg\config\kilo`, state `…\xdg\state\kilo`, tmp `…\tmp\kilo` |
| `kilo debug config` | resolved config, exit 0 |
| `kilo run -m deepseek/deepseek-flash` against the loopback mock (`DEEPSEEK_API_KEY=dummy-deepseek-key` in env) | The mock saw `Authorization: Bearer dummy-deepseek-key` (so the inherited env var reached the provider) and 23 tools including `bash`. The tool ran in **Windows PowerShell 5.1** (`SHELL` unset): `Low Mandatory Level`, it wrote `k-probe.txt` in the project, and **`DEEPSEEK_API_KEY visible to tool: True`**. Final answer `MOCK-DONE` |
| First attempt, with a command that referenced `C:\Users\goe\…` | Kilo's own cooperative `external_directory` check auto-rejected it in `run` mode (no `--auto`) |

Files written (complete list):
- `xdg\config\kilo\{kilo.jsonc,.gitignore,.bash-permission-migrated}`;
- `xdg\data\kilo\{kilo.db,log\*,storage\…,telemetry-id}`;
- `xdg\cache\kilo\models.json`;
- `xdg\state\kilo-sandbox-policy\…`;
- the project file.

Nothing outside the scratch folder, and at Low it could not have written anywhere else unlabelled.

### C.3 Exact environment NEXUS should use for a Low Kilo worker

Each `<A>` is a per-agent folder outside `~\.dcc` and outside `%LOCALAPPDATA%`, labelled `S:(ML;OICI;NW;;;LW)`.

```
USERPROFILE=<A>\home        HOME=<A>\home
APPDATA=<A>\home\AppData\Roaming    LOCALAPPDATA=<A>\home\AppData\Local
TEMP=<A>\tmp                TMP=<A>\tmp
XDG_CONFIG_HOME=<A>\xdg\config      XDG_DATA_HOME=<A>\xdg\data
XDG_STATE_HOME=<A>\xdg\state        XDG_CACHE_HOME=<A>\xdg\cache
KILO_DISABLE_AUTOUPDATE=1
SHELL=<unset>   (PowerShell 5.1)   or   KILO_GIT_BASH_PATH=<agent Git copy>\bin\bash.exe + PATH=<agent Git copy>\cmd;…
PATH=C:\Windows\System32;C:\Windows;C:\Windows\System32\WindowsPowerShell\v1.0[;<agent Git copy>\cmd]
DEEPSEEK_API_KEY=<worker key>   (only on routes the owner authorized, D14/D72-e)
```

Notes:
- Set `XDG_STATE_HOME` explicitly. Otherwise `resolveState` uses a fallback under the data folder.
- `KILO_CONFIG_DIR` is optional, since the XDG config folder already isolates config.
- NEXUS writes the per-agent `kilo.jsonc` (provider, permissions) **before** launch. Because the folder is
  Low-writable, the agent, or any Low process, can rewrite it at runtime. The supervisor must therefore treat it as
  untrusted. Provider-route enforcement remains a dispatch control, not an in-agent one.
- `SHELL` must not be inherited from a Git Bash parent. If it is, Kilo picks `bash` and resolves it via
  `which`/`gitbash()` to the owner's install, which fails at Low [INF from source].

### C.4 How the provider credential reaches Kilo, and what that implies

`DEEPSEEK_API_KEY` is an **inherited environment variable** that Kilo's openai-compatible provider reads. No file is
involved [EXP: the mock saw the dummy bearer]. Implications:
- the agent's own shell commands can read it (`DEEPSEEK_API_KEY visible to tool: True`), as in Mode 0 today;
- every other Low process can read it from the worker's process memory (B.3 experiment);
- use a **dedicated DeepSeek key with a spend cap**, scoped to NEXUS workers and rotated, and never a key that
  serves other purposes. NEXUS-owned secrets (API token, device keys) must never be placed in agent environments.

---

## D. What this changes in the Mode 1 design (no weakening)

1. **Git Bash is no longer a blocker.** It needs:
   - an agent-only, read-only Git copy;
   - the supervisor's guard handles on the owner's msys namespaces (A.4.2, a new required control, with a D26 test
     covering both the squat denied and the owner's bash still working).
2. **Claude Code is not blocked by the shell.** PowerShell-only or Git Bash (agent copy) both run at Low.
   Authentication forces a credential that **all Low processes can read**, so Mode 1 must state that it does not
   protect the principal's model credential from workers or other Low processes. Use dedicated, revocable, capped
   credentials.
3. **Kilo is no longer blocked.** Use the C.3 environment.
4. **Residuals (unchanged or newly evidenced):**
   - no cross-agent isolation: shared msys namespace, readable credentials, process-memory reads between Low
     processes;
   - network and localhost open;
   - agent configs are Low-writable.
5. **Next experiments (still owed under ISO §2):**
   - a bounded real-provider Claude Code session at Low (edit, shell, git, resume, cancel), recorded in EVIDENCE.md;
   - a bounded real DeepSeek Kilo task at Low in an isolated scratch project;
   - implement and test the namespace guard in the supervisor;
   - check whether `pwsh`/PowerShell writes to HKCU fail at Low in longer sessions.

No Medium-integrity process executes agent-generated commands in any configuration above. The Medium components are
the supervisor, which only holds directory handles, and the mock servers, which only answered HTTP. Neither runs
agent input.
