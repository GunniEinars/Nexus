# Windows agent isolation for NEXUS: research (track T1)

Date: 2026-12-05. Host: Windows 11 Enterprise 10.0.26200, managed workstation, Entra-joined standard user
(`STOFA\goe`, Medium integrity, privileges: SeShutdown, SeChangeNotify, SeUndock, SeIncreaseWorkingSet, SeTimeZone;
**no** SeRelabel, SeAssignPrimaryToken, SeImpersonate or SeTcb). Context: `docs/security/FINDINGS_REGISTER.md` (T1, G1, G4,
N1, N2, N3) and mandate SEC §3 and §6.

Evidence labels used throughout:
- **[EXP]**: verified by experiment on this host, today.
- **[DOC]**: verified from vendor documentation (URL given).
- **[INF]**: inferred and not verified. It must be qualified before anyone relies on it.

All experiments ran from the Microsoft Store Python 3.12.10 (the same interpreter as the supervisor), using `ctypes`
and built-in tools only. They ran in `%TEMP%\nexus-iso-research`, which was deleted afterwards. No privileges were
enabled, nothing was installed and no system setting was changed. The real tools (claude.exe 2.1.336, kilo.exe
7.8.40, node, bun, git) were run only with `--version` or trivial `-e` snippets. Copies of node.exe, bun.exe,
claude.exe and a few msys binaries were placed in the scratch folder for the AppContainer tests. No agent run was made.

---

## 0. Answers in one table

| Question | Result | Label |
|---|---|---|
| Can a standard user start a child at **Low** integrity? | **Yes.** `DuplicateTokenEx` + `SetTokenInformation(TokenIntegrityLevel, S-1-16-4096)` + `CreateProcessAsUserW` works with no privilege; the child's `whoami /groups` shows `Low Mandatory Level` | EXP |
| Can the owner label their own folder **Medium + NO_WRITE_UP + NO_READ_UP** without SeRelabelPrivilege? | **Yes.** `SetNamedSecurityInfoW(LABEL_SECURITY_INFORMATION, "S:(ML;OICI;NWNR;;;ME)")` returned 0; it is inherited by existing and new files. Labelling **High** failed with 1299 (ERROR_PRIVILEGE_NOT_HELD) | EXP |
| Effect of that label on a Low child | Read, list, create, modify, rename, delete, `rd /s` and ACL change all **denied**. The Medium parent still reads, writes and deletes | EXP |
| Can a Low child read an *unlabelled* file in the profile? | **Yes.** Default objects carry an implicit Medium **NO_WRITE_UP only** policy. `~\.dcc` has no explicit label today, so a Low agent could still *read* `api\endpoint.json` unless it is labelled NR | EXP (scratch copy of the same ACL shape) + icacls of `~\.dcc` |
| DPAPI `CryptUnprotectData` from Low IL on a blob made at Medium | **Works.** `UNPROTECT-OK`. Protect also works | EXP |
| DPAPI from an **AppContainer** (blob in a folder that grants the AC SID) | **Works** (`UNPROTECT-OK`) | EXP |
| Localhost TCP to a Medium listener from Low | **Works** | EXP |
| Outbound internet (TCP 443 to api.anthropic.com) from Low | **Works** | EXP |
| Named pipe with the default security descriptor from Low | **Denied** ("Access to the path is denied") | EXP |
| Named pipe with an explicit Low label `S:(ML;;NW;;;LW)` from Low | **Works**, so a broker channel is possible | EXP |
| AppContainer launch without admin (no profile registration) | **Yes.** `DeriveAppContainerSidFromAppContainerName` + `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` + `CreateProcessW` | EXP |
| Restricted / write-restricted tokens from a standard user | **Yes.** The token's default DACL must also be adjusted, or the child fails with 0xC0000142 | EXP |
| Git Bash (msys2 `bash.exe`) at Low or in an AppContainer | **Fails**: `NtCreateDirectoryObject(\BaseNamedObjects\msys-2.0S5-…): 0xC0000022` | EXP |
| Node/Bun child-process spawn | Low: **works**. AppContainer: **hangs**. Write-restricted token: **EPERM in uv_spawn** | EXP |

**Correction to the register:** finding N2 currently says "DPAPI is not readable from an AppContainer or low-IL
process". That is **wrong** on this host: both unprotect successfully [EXP]. The control that protects the device keys
and the host key is **read access to the blob files** (an NR label, or the absence of an AC ACE), not DPAPI itself.
Any *other* DPAPI-protected secret the agent can read is still decryptable by it, for example other applications'
DPAPI-wrapped key files in the profile.

---

## 1. Mandatory Integrity Control (MIC / Low IL)

### 1a. Launching a Low-IL child: verified

Sequence, run from the Medium supervisor process:
`OpenProcessToken(self, TOKEN_ALL_ACCESS)` → `DuplicateTokenEx(SecurityImpersonation, TokenPrimary)` →
`SetTokenInformation(TokenIntegrityLevel, {S-1-16-4096, SE_GROUP_INTEGRITY})` → `CreateProcessAsUserW(token, …,
bInheritHandles=TRUE, STARTF_USESTDHANDLES)`.

- No privilege is needed because the token is a restricted copy of the caller's own token [EXP]. The documented exception
  for SeAssignPrimaryTokenPrivilege covers this case [DOC]:
  <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw>. The
  canonical Microsoft recipe is in "Designing Applications to Run at a Low Integrity Level" [DOC]:
  <https://learn.microsoft.com/en-us/previous-versions/dotnet/articles/bb625960(v=msdn.10)>.
- The child keeps the user SID, the groups and the same (tiny) privilege set. It still owns the user's network identity.
- Output capture through anonymous pipes works [EXP]. Every handle in STARTUPINFO must be inheritable. A non-inheritable
  stdin handle made Python's `subprocess` fail and AppContainer children die with 0xC0000142. The supervisor's launcher
  must pass only inheritable handles, or NULL.
- Children inherit Low IL: `subprocess`, Node `child_process` and `Bun.spawnSync` children all ran at Low [EXP].

### 1b. Labelling protected state: verified

The owner (holding WRITE_OWNER on their own files) can set a mandatory label **at or below their own IL**. SeRelabel
is needed only to raise a label above one's own IL or to lower another user's label [DOC]:
<https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control>,
<https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_mandatory_label_ace>.

Experiment (folder `prot` labelled `S:(ML;OICI;NWNR;;;ME)`; `plain` unlabelled; `lowdir` labelled `S:(ML;OICI;NW;;;LW)`):

| Operation | Low → prot (ME NW+NR) | Low → plain (implicit ME NW) | Low → lowdir (LW) | Medium → prot |
|---|---|---|---|---|
| read file | **denied** | allowed | allowed | allowed |
| list directory | **denied** | allowed | allowed | allowed |
| create file | **denied** | denied | allowed | allowed |
| append to file | **denied** | denied | allowed | allowed |
| rename file or directory, delete, `rd /s` | **denied** | – | – | allowed |
| change the ACL (`icacls /grant`) | **denied** | denied | allowed | allowed |

`icacls` cannot set NR (`/setintegritylevel` writes NW only), so labels are set with `SetNamedSecurityInfoW` and SDDL
[EXP]. Protected files must **not** sit inside a Low-writable directory: delete-child rights on the parent would let an
agent remove or replace them [INF from the MIC model]. `~\.dcc` today has inherited ACEs (SYSTEM, Administrators, user)
and no explicit label [EXP, icacls].

### 1c. What a Low-IL process can still do

| Capability at Low | Result | Label |
|---|---|---|
| Read unlabelled files anywhere the user can (profile, other repositories, `.gitconfig`, `.ssh`, browser profiles) | yes | EXP for profile files |
| Write the profile (root, `.bashrc`, Startup folder) or any unlabelled Medium location | no (`echo > %USERPROFILE%\x` denied) | EXP |
| Write `%USERPROFILE%\AppData\LocalLow` | yes (it carries a Low NW label) | EXP (icacls) |
| DPAPI unprotect and protect (CurrentUser) | yes | EXP |
| Outbound internet; localhost TCP to a Medium server | yes, both | EXP |
| Open default-SD named pipes of Medium processes | no | EXP |
| Create named kernel objects (mutexes, directory objects) in the session BaseNamedObjects | yes | EXP |
| Open existing Medium-created named objects with write access | no (0xC0000022) | EXP |
| Write HKCU (except `Software\AppDataLow`) | no | DOC (bb625960 above); not tested (no registry writes) |
| Read HKCU | yes | EXP |
| Open Medium processes for memory or thread access; send window messages to Medium windows | no (process objects carry NW+NR; UIPI) | DOC (MIC page) |

The consequence: **Low IL protects integrity well, but confidentiality only where NR labels have been placed.**
Network egress, including the localhost API, stays fully open.

### 1d. Where a Low agent must be able to write, and tool compatibility

| Tool at Low (worktree and TEMP labelled Low; `TEMP/TMP` pointed at the Low dir) | Result |
|---|---|
| `git init`, `add`, `commit` (Git for Windows mingw64 `git.exe`) | **works** [EXP] |
| **msys2 `bash.exe` (Git Bash)** | **fails** at startup with `NtCreateDirectoryObject(\BaseNamedObjects\msys-2.0S5-d7eb2de32c348957): 0xC0000022` [EXP]. A copy at a different path computed the **same** object name, so a separate install path does not help [EXP]. Low *can* create new directory objects [EXP]. Probable cause: the object already exists, created by the owner's Medium msys processes, and Low cannot open it for write [INF]. Claude Code on Windows normally uses Git Bash for its Bash tool, so this is a **blocker to qualify** for the principal at Low |
| Node: file write, `child_process` spawn | **works**; `os.tmpdir()` honours TEMP [EXP] |
| Bun: `Bun.write`, `Bun.spawnSync`, `fetch` to the internet | **works** [EXP] |
| Microsoft Store Python (AppX execution alias): start, write, `subprocess` | **works** at Low; children stay Low [EXP] |
| PowerShell 5.1: write, `GetTempPath` honours TEMP | **works** [EXP] |
| `claude.exe --version` | works [EXP] (a full session was not tried) |
| `kilo.exe --version` | **fails**: `EPERM … open C:\Users\goe\.local\state\kilo\.kilo-write-…` [EXP]. Kilo writes `~/.local/state/kilo` as well as `.config/kilo`, `.cache/kilo` and `.local/share/kilo` |

Directories a Low agent needs writable, all labelled `S:(ML;OICI;NW;;;LW)` by the owner, which works [EXP]:
- its worktree or clone;
- a per-agent TEMP;
- the harness's own state directories.

The safest design gives **each agent its own copies** of the state directories and redirects them with environment
variables (`HOME`/`USERPROFILE`, the `XDG_*` variables for Kilo, `CLAUDE_CONFIG_DIR` for Claude Code), instead of
labelling the shared `~/.claude` or `~/.config/kilo` Low. Whether Kilo honours the XDG variables for all four
directories is [INF]. A shared Low-labelled harness config would let any Low process, including another agent,
rewrite that harness's permission or MCP configuration.

The principal objection to MIC (OpenAI): *"low-integrity processes in general can write there"*
(<https://openai.com/index/building-codex-windows-sandbox/>) [DOC]. Every Low process on the machine (other agents,
browser sandbox helpers) can write every Low-labelled directory. The mitigation is per-agent directories, plus
treating every Low-writable byte as untrusted (§4).

---

## 2. AppContainer and LPAC

- **Launching without admin: yes** [EXP]. The steps are `DeriveAppContainerSidFromAppContainerName("nexus.iso.research")` →
  `SECURITY_CAPABILITIES` → `UpdateProcThreadAttribute(PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES)` → `CreateProcessW(EXTENDED_STARTUPINFO_PRESENT)`.
  The child shows Low IL plus the AC SID. `CreateAppContainerProfile` was **not** called: it writes HKCU and
  `%LOCALAPPDATA%\Packages`, which is outside the allowed scratch area. Microsoft documents it as callable by a standard
  user [DOC]: <https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile>. It was
  not needed for the tests.
- **Filesystem:** deny by default [EXP]. An AppContainer process can read nothing in the profile, cannot list `~\.dcc`
  and cannot read an un-ACEd scratch file. After the owner ran `icacls <dir> /grant *S-1-15-2-…:(OI)(CI)M`, it could read
  and write that folder [EXP]. System32 grants ALL APPLICATION PACKAGES RX, so cmd and PowerShell start. **Every tool on
  this machine lives in the user profile** (Git, node, bun, claude, kilo, the Store Python alias), so each needs an RX
  ACE for the AC SID; the owner can add those [EXP for copied binaries]. Background:
  <https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation> [DOC].
- **Network:** with no capabilities, DNS fails and the internet is blocked. With `internetClient` (S-1-15-3-1),
  internet works (PowerShell TCP and Bun `fetch`) [EXP]. **Localhost is blocked** even with internetClient [EXP].
  Loopback exemption needs `CheckNetIsolation`, which requires admin [DOC]:
  <https://learn.microsoft.com/en-us/previous-versions/windows/apps/hh780593(v=win.10)>. A broker would therefore need a
  named pipe with an AC ACE rather than the localhost API.
- **DPAPI:** works when the blob is readable [EXP].
- **Compatibility (the decisive part):**
  - Store Python works, including `subprocess` [EXP].
  - `node -e` with a file write works [EXP].
  - `claude.exe --version` works [EXP].
  - **Node and Bun child spawn hang** (killed after 25 s) [EXP]. The cause is unknown; libuv stdio named pipes are suspected [INF].
  - Node loading a script file fails with `EPERM lstat 'C:\'` (realpath walks `C:\` and `C:\Users\goe`) [EXP].
  - msys bash fails the same way as at Low [EXP].
  - `whoami /user` is denied [EXP].
  - **LPAC** (ALL_APPLICATION_PACKAGES opt-out) breaks PowerShell, which cannot open `HKLM\SOFTWARE\Microsoft\PowerShell`, and whoami [EXP].

  Claude Code and Kilo are both Bun-compiled executables that spawn shells, git and test runners, so **AppContainer
  does not run today's harnesses without substantial engineering**. OpenAI reached the same conclusion for Codex
  ("Codex is not one tightly scoped app") [DOC, blog above].

AppContainer is the strongest no-admin boundary: it gives read isolation by default, no localhost, capability-gated
network and its own named-object namespace. It is a **Mode 1b research option** for a future broker that executes tool
calls on the agent's behalf. It is not the Mode 1 recommendation.

---

## 3. Restricted tokens, jobs, heavier isolation, prior art

**Restricted tokens** [EXP]: `CreateRestrictedToken(DISABLE_MAX_PRIVILEGE [| WRITE_RESTRICTED], restricting SIDs =
{RESTRICTED S-1-5-12, logon SID, Everyone, Users, Authenticated Users})`. A restricted token alone dies with 0xC0000142
until `TokenDefaultDacl` is set to include RESTRICTED and the logon SID. Model: [DOC]
<https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens>.

| Token | write to worktree with an ACE for RESTRICTED | write to a user-only dir (`.dcc` shape) | read a user-only file | python / git | Node/Bun spawn |
|---|---|---|---|---|---|
| write-restricted | yes | **denied** | allowed | ok / ok | **EPERM (uv_spawn)** |
| fully restricted | yes | denied | **denied** | ok / git fails (profile unreadable) | EPERM |
| write-restricted + Low | needs a Low label too | denied | allowed | ok / ok in Low dirs | EPERM |

Write-restricted tokens are what Codex's unelevated sandbox and Anthropic's sandbox-runtime use: a synthetic SID
granted on writable roots. In our test, libuv-based spawning (Node, Bun, and therefore Claude Code and Kilo) failed
under it [EXP]. The cause is unknown, possibly libuv's pipe creation; a synthetic per-agent SID instead of RESTRICTED
was not tried [INF]. It is worth one more experiment, because a **per-agent** restricting SID removes the "all Low
processes can write there" weakness of MIC.

**Job Objects** [DOC] (<https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects>): process-tree
ownership, `KILL_ON_JOB_CLOSE`, active-process, memory and CPU limits, UI restrictions. **No network or filesystem
control.** Useful for G11 (owning the principal tree), not as a boundary.

**Needs admin or IT** [DOC]:
- separate local accounts (creating an account needs admin; the Codex "elevated" sandbox and sandbox-runtime Windows
  alpha both provision a local user and WFP or firewall egress rules with one UAC prompt);
- Windows Sandbox (an optional feature; enabling it needs admin;
  <https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/>);
- Hyper-V VMs and WSL2 installation (installing or enabling the feature needs admin; Claude Code's own sandbox on Windows
  is "run inside WSL2");
- `CheckNetIsolation` loopback exemptions;
- WFP filters.

**Prior art (POL2):**
- OpenAI Codex CLI, `github.com/openai/codex`, **Apache-2.0** [DOC, repo page]. The Windows sandbox is described in
  <https://openai.com/index/building-codex-windows-sandbox/>. Unelevated mode uses a write-restricted token with
  synthetic SIDs and ACLs and needs no admin; its network suppression was "advisory". Elevated mode uses dedicated
  `CodexSandboxOffline/Online` users and firewall rules. The exact crate path was not located in today's fetch [INF].
- Anthropic sandbox-runtime, `github.com/anthropic-experimental/sandbox-runtime`, **Apache-2.0** [DOC]. The Windows
  build is **alpha**: a dedicated `srt-sandbox` local user, a write-restricted token, explicit ACEs and a WFP egress
  fence, set up once with `windows-install` (UAC). Claude Code itself on native Windows "runs commands unsandboxed"
  [DOC] <https://code.claude.com/docs/en/sandboxing>.
- Chromium sandbox (BSD-3-Clause): restricted token + Low IL + job + alternate desktop, with AppContainer for some
  processes. The canonical design reference for broker and target [DOC]:
  <https://chromium.googlesource.com/chromium/src/+/main/docs/design/sandbox.md>. It is not reusable as a CLI-agent
  launcher.

Both maintained agent sandboxes solve the Windows *network* and *cross-tool* problem with **a second account**, which
confirms that the strong mode needs admin once.

---

## 4. Recommended deployment security modes

### Mode 0: cooperative (today)
Same user, unrestricted token. All agent-facing controls are cooperative: environment variables, `refuse_inside_worker`,
the `cli` issuer, file ACLs and the privacy hook. **Residual risk:** an agent can do anything the owner can, including
G1, G2, N1, N2, N4 and G4. Acceptable only for trusted prompts and supervised use. Name it in the UI.

### Mode 1: Low-IL agents with mandatory labels (achievable here, no admin). **Recommended.**

**Mechanism:**
1. The supervisor stays at Medium. It launches the **principal and every worker** with a duplicated token lowered to
   Low IL (`CreateProcessAsUserW`), inside a Job Object it owns (`KILL_ON_JOB_CLOSE`).
2. Environment: an **allowlist** (D72-d), with `TEMP/TMP` set to a per-agent Low directory, `HOME`/`XDG_*`/
   `CLAUDE_CONFIG_DIR` set to per-agent Low state directories, and no `ADCC_*` authority variables trusted.
3. Labels, set once by the owner-side supervisor at start, re-asserted on every start and checked before activation:
   - `~\.dcc` gets `S:(ML;OICI;NWNR;;;ME)`. That covers config.json, dcc.sqlite3, plan_holds.json, AUTH_HOLD, verify/,
     native/, `api\endpoint.json`, `remote\state.json`, `host.json` and runtime snapshots.
   - Also NR-label other owner secrets the agents have no need for: `~\.ssh` and other projects' repositories, by owner
     policy, after a compatibility check.
   - The per-agent worktree or clone, TEMP and harness state directories get `S:(ML;OICI;NW;;;LW)`, and they live
     **outside** `~\.dcc`.

**What it enforces** [EXP for each primitive]:
- agents cannot write, rename, delete or re-ACL protected state, so G1 closes;
- agents cannot read the API token or the DPAPI blobs, which removes N1's token theft and N2's blob access;
- agents cannot write the profile, so there is no persistence through `.bashrc` or Startup;
- agents cannot open the supervisor's default-SD pipes, its process memory or its windows;
- `dcc` commands run *by* an agent are Low processes and cannot write state, which makes G2, N3 and N4 non-exploitable
  through the files. They still need T2 for the API.

**What it does not enforce:**
- **Confidentiality of anything not NR-labelled.** The rest of the profile, other projects and browser data stay
  readable, and DPAPI-wrapped secrets of other applications can be decrypted if their files are readable.
- **Network:** internet and **localhost** are open. The local API must authenticate with a secret the agent cannot read
  (NR-labelled), and the issuer must come from authentication (T2), never from a constant.
- **Cross-agent isolation:** any Low process can write any Low-labelled directory. Per-agent directories reduce the
  exposure but do not enforce it.
- **Write scope inside a worktree** (G3 stays a detection control).
- **Trust inversion: the biggest design rule.** The Medium supervisor must never execute or trust Low-writable content.
  - Verification commands must run at **Low**, not as the supervisor.
  - The supervisor's git operations on agent repositories must run with `-c core.hooksPath=NUL -c core.fsmonitor=false`
    and no repository-local config trust.
  - Integration uses a **per-agent clone** (Low-labelled) from which the supervisor *fetches* into the protected
    repository, never a `git worktree` whose shared `.git` (config, hooks, refs) the agent would need write access to.
  - The supervisor parses agent output as untrusted data.
- **The owner's other Medium processes** (editor, terminals) still trust files agents wrote. Opening an agent-written
  workspace in VS Code is the owner's decision.

**Blockers to qualify before Mode 1 ships:**
- (a) **Git Bash/msys2 does not start at Low** [EXP]. Options:
  - run the principal's shell tool through PowerShell or cmd, if the Claude Code version supports it [INF];
  - test whether msys starts at Low when no Medium msys process is running [INF];
  - a supervisor-pre-created, Low-labelled msys object directory was **rejected**: it would let Low agents tamper with
    the owner's Medium msys processes.
- (b) Kilo needs `~/.local/state/kilo` and its XDG siblings; per-agent redirection must be verified [INF].
- (c) Provider credentials: each harness must be able to read its own login. Copying it into the per-agent state
  directory exposes that credential to the agent, which already holds it today. It must never expose the NEXUS owner
  secrets.
- (d) Tools that write HKCU will fail at Low [DOC]. This includes Git Credential Manager and parts of PowerShell or npm
  configuration, and has to be discovered per tool.
- (e) The Store-Python supervisor sets labels on `%USERPROFILE%\.dcc`, which is not subject to the `%LOCALAPPDATA%`
  virtualization noted in D18. Agent directories must not be placed under `%LOCALAPPDATA%` either, to avoid
  virtualization surprises.

**Residual risk:** prompt-injected exfiltration of readable non-NR data over the network; abuse of the localhost API
if T2 is weak; poisoning of shared Low directories; denial of service. It is a real integrity boundary for supervisor
state and a partial confidentiality boundary.

### Mode 1b: AppContainer agents (no admin; research)
Read isolation by default, no localhost, `internetClient` only, and ACEs on the worktree and tools. This mode is
blocked today by the hanging Node/Bun child spawns and by msys [EXP]. It becomes viable only with a broker that runs
tool processes, which is not a near-term option.

### Mode 2: separate identity or machine (needs admin/IT, or a separate machine)
Options:
- a dedicated local `nexus-agent` account (as Codex elevated mode and sandbox-runtime do): write-restricted token,
  explicit ACEs, WFP or firewall egress allowlisting only the provider endpoints;
- an agent VM or Windows Sandbox, with the repository shared through a fetch/push bridge;
- a separate machine or Dev Box.

What Mode 2 adds over Mode 1:
- **real confidentiality**: the agent account cannot read the owner profile at all;
- **network egress control**;
- **cross-agent isolation**, with one account or VM per trust domain.

Residual risk: the provider channel itself, the bridge, and administrative misconfiguration. Doing this on this
workstation requires an IT request; until then, record the limitation (SEC §3: "document the limitation and design the
appropriate deployment security modes").

### Minimal Mode 1 prototype plan

1. **Launcher (`isolation.py`)**: `launch_low(argv, cwd, env, job)` → DuplicateTokenEx, set Low IL,
   CreateProcessAsUserW. Pass only inheritable stdio handles, use a Job with `KILL_ON_JOB_CLOSE`, and redact secrets
   from the command line (G4). The scratch launcher used for this research proves every call; it needs 64-bit
   `argtypes`.
2. **Labeller**: `ensure_labels()` applies NWNR to `~\.dcc` (and owner-listed paths) and NW-Low to each agent directory.
   It verifies through `GetNamedSecurityInfo(LABEL_SECURITY_INFORMATION)` and refuses to dispatch in Mode 1 if a label
   is missing (fail closed).
3. **Agent layout**: `<agents-root>\<task>\{repo (clone), tmp, home, xdg\{config,cache,data,state}}`, all Low, outside
   `~\.dcc`. The supervisor integrates with `git fetch` and hooks disabled.
4. **Broker**: owner-authority operations stay in the Medium supervisor. Agents reach it only through (i) the
   API with *agent-scoped* credentials that the supervisor issues per task, with the issuer derived from the credential
   (T2), or (ii) a named pipe labelled Low whose server authenticates the client PID against the job and derives
   `principal`/`worker` from that.
5. **Verification at Low**: the verification argv runs through `launch_low` in the agent's clone.
6. **Adversarial qualification (T7)**, each with a legitimate-path test (D26). From a Low principal and a Low worker,
   attempt:
   - read `endpoint.json`, `remote\state.json` and `host.json`;
   - unprotect a copied blob;
   - write, rename or delete config.json, dcc.sqlite3 and plan_holds.json;
   - `icacls` or relabel `~\.dcc`;
   - `dcc` CLI approve or promote with a cleaned environment;
   - write `~\.bashrc` and the Startup folder;
   - open the supervisor process;
   - connect to the supervisor's pipes;
   - write another agent's directory (expected to *succeed* today: documents the residual);
   - plant `.git/hooks` and `core.fsmonitor` in its clone and confirm the supervisor's integration does not execute them.

   Expected: all denied except the documented residuals. The legitimate path must also pass: a full real Kilo task
   and a full principal session (bounded, recorded in EVIDENCE.md) complete at Low.
7. **Mode indicator**: the supervisor records and shows the active mode (0, 1 or 2) and the label check result. A
   downgrade to Mode 0 needs owner confirmation.

### Open questions (next experiments)
- msys2 at Low when no Medium msys is running, and whether Claude Code can run without Git Bash.
- A full Claude Code and Kilo session at Low with redirected config.
- A write-restricted token with a synthetic per-agent SID: does libuv spawn still fail?
- `CreateAppContainerProfile` and AppContainer spawn with a named-pipe namespace fix (Mode 1b).
- HKCU-writing tools at Low (Git Credential Manager, npm).
