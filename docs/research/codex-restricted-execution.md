# Codex under restricted execution (CODEXSEC research)

Status: research for mandate CODEXSEC / D97. No configuration in this document is authorized by it. Access date
for every source: **2026-12-06**.

Labels:

- **[source]**: read in `github.com/openai/codex` at tag `rust-v0.174.0`, commit
  `2d42293d1d32079068f1e4ed8aa70fdbf146ec01` (the installed version, per `docs/research/codex.md`).
- **[doc]**: official OpenAI documentation. `developers.openai.com/codex/*` now redirects with 308 to
  `learn.chatgpt.com/docs/*`; the redirect target was read.
- **[host]**: observed on this workstation with read-only commands (`codex --help`, `exec --help`,
  `sandbox --help`, `exec-server --help`, `codex doctor`, `icacls`, registry build number).
- **[inferred]**: a conclusion from source, docs or Windows semantics that was **not exercised** here. Every
  inferred item must be qualified by a bounded test before it is relied on.

## 0. Summary

1. **Codex can probably run under NEXUS restricted-workers, but only by giving it credentials, and that is the
   blocker.** Low integrity blocks writes to Medium objects, not reads, and not the network. A Low Codex with
   `danger-full-access` needs a refresh token that the model's own commands can read and send anywhere.
   - ChatGPT refresh tokens are **single use**. A copied `auth.json` that refreshes invalidates the owner's
     sign-in (`refresh_token_reused`).
   - **Copying the owner's `auth.json` into a Low agent home is rejected.**
2. **Credential exposure exists today.** `%USERPROFILE%\.codex` and `auth.json` have no explicit integrity
   label [host]. They get the default (Medium, no-write-up only). Any existing NEXUS Low worker can **read** the
   owner's Codex refresh token now. This is a NEXUS hardening item, separate from Codex dispatch (§A.3.6).
3. **This host can run Codex's own no-admin Windows sandbox, MXC.**
   - Codex 0.174.0 ships a third Windows backend, **MXC**. It uses Microsoft's process-container API. It needs no
     administrator setup, no extra accounts, no firewall rules and no ACL edits [source, doc]. The docs call it
     the recommended backend [doc].
   - This host is Windows 11 25H2, build 26200.9974. MXC needs 26200.9278 or later [doc].
   - Codex's own startup log on this host records `MXC availability: true` [host].
   - `codex doctor` says "sandbox backend: disabled" only because no backend is **selected**. The default is
     disabled, and `windows.sandbox` / `features.prefer_mxc` are unset.
   - MXC was **not executed** in this research. It needs owner authorization and a bounded qualification.
4. **There is an architecture for external enforcement: a split agent and executor (`codex exec-server`).**
   - Codex can send all model-driven shell and filesystem operations to a separate `codex exec-server` process
     (`CODEX_EXEC_SERVER_URL` / `CODEX_HOME/environments.toml`) [source].
   - NEXUS could run the agent at Medium with protected credentials, and run the executor at **Low** inside the
     agent clone and the supervisor job.
   - The feature is marked **experimental**, so it needs qualification.
5. **The Windows elevated sandbox setup** creates two local user accounts and a local group. It adds firewall
   rules and persistent WFP filters, hides the accounts from the logon screen through HKLM, and writes ACL
   grants across the user profile and system folders. It needs UAC elevation (admin).
   - Uninstall (admin) removes the accounts, firewall, WFP and hidden-user entries.
   - Uninstall **deliberately keeps** ACL entries on user files (§B).
6. **Recommended configuration for this host:**
   - **Primary:** profile `codex-native-mxc`, after owner authorization of one probe and a bounded qualification.
   - **Secondary:** `codex-split-low-executor`, as an experimental NEXUS-enforced profile.
   - **Never:** Medium `danger-full-access`, or a Low Codex holding a copy of the owner's tokens.

## A. Codex inside NEXUS restricted-workers (Low integrity, agent clone), without Codex's Windows sandbox

### A.1 Low-integrity executable compatibility

| Component | Windows mechanisms used | At Low integrity |
|---|---|---|
| `codex.exe` (agent, `exec`) | HTTPS/WSS to OpenAI; SQLite in `CODEX_HOME`; writes `CODEX_HOME/tmp/arg0/codex-arg0*` helper links at startup; unnamed Job Objects (`utils/pty/src/win/job.rs`); ConPTY for TTY commands (`utils/pty`) [source] | Unnamed job creation, nested jobs, ConPTY, outbound network and loopback all work at Low per Windows semantics [inferred]. Writes fail anywhere not labelled Low, so `CODEX_HOME` must be a Low-labelled per-agent folder [inferred] |
| Legacy "unelevated" backend (restricted token) | `CreateRestrictedToken` with `WRITE_RESTRICTED`, capability SIDs, `SetNamedSecurityInfoW` ACEs on writable roots and `CODEX_HOME` (`windows-sandbox-rs/src/token.rs`, `lib.rs::run_windows_sandbox_legacy_preflight`) [source] | It derives from the caller's own token, so a Low Codex would create Low, write-restricted children. The ACL preflight needs `WRITE_DAC` on the workspace, which works only on Low-labelled owner-owned folders [inferred]. Not needed by the recommended profiles |
| `codex-command-runner.exe` | Used **only by the elevated backend**. Launched as the sandbox user via `CreateProcessWithLogonW`, connects to named pipes (`CreateNamedPipeW`), spawns via ConPTY or pipes (`windows-sandbox-rs/src/bin/command_runner/win.rs` header; `elevated/runner_client.rs`) [source] | Irrelevant without elevated setup. `CreateProcessWithLogonW` needs the sandbox account's password, which comes from DPAPI secrets written by setup [source] |
| `codex-code-mode-host.exe` | gRPC "code mode" tool host. Default transport `grpc+stdio://` (`code-mode-host/src/transport.rs`). Used only when `features.code_mode_host` is enabled; otherwise Codex falls back to direct tools (`core/src/tools/code_mode/mod.rs`) [source] | stdio child; no listener by default; no Low-specific blocker known [inferred]. NEXUS should keep `code_mode_host` disabled until qualified |
| MXC (`mxc-sandbox`) | Microsoft MXC V1 SDK `ProcessContainer`/BaseContainer; the probe checks `base_container_api_present` (`mxc-sandbox/src/availability.rs`) [source] | **Unknown** whether a BaseContainer can be created from a Low caller. Run MXC from a Medium Codex (§C) |

The credential stores also matter (`login/src/auth/storage*.rs`, `config/src/types.rs`) [source].

- Windows default keyring backend: `Secrets`.
- File storage replaces `auth.json` through a temp file that copies the destination DACL
  (`storage_file_windows.rs`).
- Access to the Windows credential vault from Low integrity is not assured [inferred]. The file backend is what
  this host uses [host].

### A.2 Writable directories (`CODEX_HOME`)

- `CODEX_HOME` overrides `~/.codex`. The value must exist and be a directory, and it is canonicalized
  (`utils/home-dir/src/lib.rs`) [source].
- `CODEX_SQLITE_HOME` can move the SQLite databases (`state/src/lib.rs`) [source].
- Written at runtime [host listing of the owner's home, and source]:
  - `sessions/` (rollouts);
  - `log/`;
  - `state_5.sqlite` with its WAL/SHM files, `logs_2.sqlite`, `goals_1.sqlite`, `memories_1.sqlite`,
    `queue_1.sqlite`, `thread_history_1.sqlite`;
  - `models_cache.json`, `installation_id`, `thread-writer-locks/`, `tmp/` (including `arg0` helper links),
    `cache/`, `plugins/`, `skills/`;
  - `.sandbox/` (sandbox log: `log_windows_sandbox_startup` writes `MXC availability` / `Windows sandbox
    selection` on every start);
  - `auth.json`, `auth.json.lock`, `auth.lock`;
  - `config.toml`, where Codex can persist edits such as `windows.sandbox` after setup
    (`core/src/windows_sandbox.rs::run_windows_sandbox_setup_and_persist`).
- `--ephemeral` avoids session files. `--ignore-user-config` skips `config.toml`, but **auth still uses
  `CODEX_HOME`** [host help text].
- **Conclusion:** `CODEX_HOME` can point to a per-agent, Low-labelled folder (`<agent>\home\.codex`). Codex
  then has its own state, sessions and logs there. The question is what credentials go in it (A.3).

### A.3 ChatGPT authentication and credential exposure

**A.3.1 Where the token lives [source, doc, host]**

- `cli_auth_credentials_store` takes `file | keyring | auto | ephemeral`.
- This host uses the **file** backend: `C:\Users\goe\.codex\auth.json`, with stored auth mode `chatgpt` and
  ChatGPT tokens present (`codex doctor`).
- The file holds an id token, an **access token** and a **refresh token**. The docs say: "treat
  `~/.codex/auth.json` like a password: it contains access tokens" [doc: learn.chatgpt.com/docs/auth].

**A.3.2 Refresh behaviour (`login/src/auth/manager.rs`) [source]**

- Refresh goes to `https://auth.openai.com/oauth/token`.
- When it refreshes:
  - when the access token is within 5 minutes of expiry (`CHATGPT_ACCESS_TOKEN_REFRESH_WINDOW_MINUTES = 5`);
  - when `last_refresh` is older than 8 days (`TOKEN_REFRESH_INTERVAL = 8`);
  - on a 401.
- **Refresh writes back.** `persist_tokens` locks the store, checks that the stored tokens are still the ones it
  refreshed, replaces the access token and the refresh token, sets `last_refresh`, and does `compare_and_save`.
- Refresh tokens are **rotating and single use**. The server error `refresh_token_reused` maps to `Exhausted`,
  with the message "your refresh token was already used. Please log out and sign in again."

**A.3.3 Consequences of copying `auth.json` into a per-agent home [inferred from the above]**

- The first refresh in the copy rotates the token. The owner's original then holds a spent refresh token, so the
  owner's sign-in breaks at its next refresh. The reverse can also happen.
- That violates "Preserve the existing Codex authentication" (CODEXSEC §2).
- A file in a Low-labelled folder is readable **and writable** by every Low process of the user: other agents,
  and the model's own commands under `danger-full-access`. Low processes have network access, so the refresh
  token can be exfiltrated. A refresh token is a long-lived credential for the owner's ChatGPT account.
- The docs warn about the same thing for external sandboxes: under `--dangerously-bypass-approvals-and-sandbox`
  in a container, "a malicious project can exfiltrate anything available inside the devcontainer, including
  Codex credentials" [doc: learn.chatgpt.com/docs/codex/agent-approvals-security].
- **Verdict: rejected.**

**A.3.4 Alternatives examined**

| Option | Finding | Verdict |
|---|---|---|
| Separate login into a dedicated agent `CODEX_HOME` (device-code login) | Avoids the rotation conflict with the owner's copy. Still puts a refresh token where a Low `danger-full-access` model can read and exfiltrate it | Rejected for a Low agent. Acceptable only when the home is **Medium + no-read-up** and Codex itself runs at Medium |
| NEXUS broker that performs auth: app-server `account/login/start` with `type: "chatgptAuthTokens"` (access token only, kept in memory (`Ephemeral`); the host answers `account/chatgptAuthTokens/refresh`) | Exists in source (`app-server-protocol/src/protocol/v2/account.rs`, `common.rs`; `login/src/auth/manager.rs` stores it `Ephemeral`). Marked **"[UNSTABLE] FOR OPENAI INTERNAL USE ONLY - DO NOT USE"** and `#[experimental]` [source] | Not usable. It would be the cleanest broker design, but it is explicitly not for third parties |
| `credential_export` command (`login/src/credential_export.rs`) | Runs an external exporter for **model-provider** credentials (bounded stdout). Not a ChatGPT-login mechanism [source] | Not applicable to ChatGPT sign-in |
| Codex at Medium, its **commands** at Low: `codex exec-server` as the executor | See A.4.3. The credentials stay with the Medium agent. Commands and filesystem tools run in a separate executor process that NEXUS can start at Low | **Recommended NEXUS-enforced design** (experimental) |
| Codex at Medium, commands in **MXC** | Native Codex sandbox; no admin (A.4.6, §C) | **Recommended native design** on this host |
| `sandbox_mode = danger-full-access` / `--dangerously-bypass-approvals-and-sandbox` "intended solely for running in environments that are externally sandboxed" [host help text] | Codex assumes the outer sandbox also protects the credentials. NEXUS Low integrity does **not** protect read access to the credentials unless they live in a no-read-up Medium folder, which a Low Codex cannot use | Only as the executor-side setting of the split design, or inside a VM or container with a dedicated login |

**A.3.5 Read access needed by a Low Codex.** A Low Codex agent needs read and write access to its
`CODEX_HOME/auth.json` (refresh writes back), so the credential must be in a Low-writable place. There is no
supported way to give a Low Codex a refresh-free, short-lived credential: the only such mode is internal-only.

**A.3.6 Existing exposure (host finding, independent of Codex dispatch)**

- `icacls` shows no explicit mandatory label on `C:\Users\goe\.codex` or `auth.json`.
- Windows therefore applies the implicit Medium label with **no-write-up only**.
- NEXUS Low workers run as the same user with the same DACL rights, so they **can read** `auth.json` today.
- Recommendation: NEXUS labels `%USERPROFILE%\.codex` (and other provider credential folders, for example
  `~/.claude`, `~/.kilo` if present) **Medium + NO_READ_UP + NO_WRITE_UP, container- and object-inherit**.
  `lowil.set_label` supports this without privilege.
  - Codex replaces `auth.json` by creating a new file that copies the DACL. The replacement must still inherit
    the folder label [inferred]. Test this with a stub writer before relying on it, and check that a Medium
    Codex still reads and refreshes.
  - This needs owner authorization because it changes the owner's profile.

### A.4 Sessions, helpers, child processes, filesystem, execution, cancellation, network

**A.4.1 Session persistence**

- Rollouts and session indexes live under `CODEX_HOME` (`sessions/`, `thread_history_1.sqlite`, `state_5.sqlite`)
  [source, host].
- `codex exec resume <id>|--last` resumes from that store and reuses the saved cwd, workspace roots and sandbox
  (`docs/research/codex.md` §4) [source, doc].
- A per-agent `CODEX_HOME` keeps sessions per agent. Resume must use the same `CODEX_HOME` [inferred].

**A.4.2 Helpers.** See the A.1 table.

- `codex-command-runner.exe`: elevated backend only.
- `codex-code-mode-host.exe`: optional code-mode tool host over stdio.
- `codex-windows-sandbox-setup.exe`: elevated setup, launched through `ShellExecuteExW` with verb `runas`, which
  raises a UAC prompt (`windows-sandbox-rs/src/setup.rs`). Its manifest says `asInvoker`, so elevation comes
  from `runas` [source].

**A.4.3 External executor (`codex exec-server`) [source: `exec-server/README.md`,
`exec-server/src/environment.rs`, `exec/src/lib.rs`]**

- A JSON-RPC server for `process/start|read|write|terminate` and `fs/*` (read, write, metadata, directory,
  remove, copy) over WebSocket (`ws://IP:PORT`) or stdio.
- The agent selects it with `CODEX_EXEC_SERVER_URL=ws://…` or `CODEX_HOME/environments.toml`.
  `CODEX_EXEC_SERVER_URL=none` disables shell and filesystem tools entirely.
- `codex exec` builds its environment manager from `CODEX_HOME` and honours a remote default environment
  (`exec/src/lib.rs`). `--worktree` refuses remote execution.
- When the WebSocket closes, the exec-server **terminates the remaining managed processes for that connection**.
- Listener auth exists: `--ws-auth capability-token --ws-token-sha256 HEX`. Clients send a bearer through
  `environments.toml` `auth_bearer_token`. Tokens require `wss://` or loopback.
- The CLI marks it `[EXPERIMENTAL]` [host help].
- Path-based fs requests can carry a `sandbox` object. With a ReadOnly or WorkspaceWrite policy, the executor runs
  the operation in a hidden helper through the platform sandbox transform. With full access it runs directly.
- `core/src/tools/sandboxing.rs::executor_windows_sandbox_level` maps a *disabled* Windows level to
  **RestrictedToken** for Windows paths on the executor side. So a workspace-write request to a Windows executor
  attempts the legacy restricted-token sandbox, which writes ACLs [source].
- The split design should therefore use `danger-full-access` as the Codex policy and let NEXUS enforce confinement
  [inferred; must be qualified].
- Not verified:
  - whether every model tool (apply_patch, file read, search, git info, MCP) goes through the executor rather than
    the agent's own filesystem;
  - AGENTS.md discovery.
  A qualification must check that the **agent** process writes nothing in the trusted repository.

**A.4.4 Child process ownership [source: `utils/pty/src/win/job.rs`; NEXUS `ownedjob.py`]**

- Codex puts each command in its own unnamed Job Object with `KILL_ON_JOB_CLOSE | BREAKAWAY_OK`.
  `preserve_descendants` drops kill-on-close so detached servers survive the foreground command.
- Under NEXUS the Codex job is nested in the supervisor job.
- NEXUS's job sets no `BREAKAWAY_OK`, so `CREATE_BREAKAWAY_FROM_JOB` from any descendant fails [inferred from
  Windows nested-job rules]. Descendants stay in the NEXUS job, and NEXUS job termination kills them.
- NEXUS's escaped-descendant tracking (D80) still applies.

**A.4.5 Cancellation**

- `codex exec` handles Ctrl-C by sending `turn/interrupt`, then exits with code 1 on error or a failed turn
  (`docs/research/codex.md` §7) [source].
- NEXUS hard cancellation is job termination. It is immediate and kills the agent, the executor and the commands.
- The last rollout lines may be incomplete [inferred].
- With the split design, closing the agent's WebSocket also makes the exec-server terminate its processes
  [source].

**A.4.6 Filesystem restrictions**

- With the backend disabled on Windows, Codex treats filesystem restrictions as a *policy shape only*
  (`core/src/exec_policy.rs`: "When the Windows sandbox backend is disabled, managed filesystem restrictions are
  only a policy shape; there is no platform sandbox to enforce the boundary").
- The built-in default profile falls back to **read-only** (`core/src/config/permissions.rs::
  default_builtin_permission_profile_name`).
- Restricted commands are routed to approval, and that approval is rejected under `approval_policy=never`
  [source].
- **This explains the CXQ1 observations exactly** (D97): "approval request failed" and "file system read-only".
- MXC enforces the permission profile natively: writable roots, read-only roots, deny paths, and protected
  metadata (`.git`, `.codex`, `.agents` read-only inside writable roots) (`mxc-sandbox/README.md`) [source, doc].
- **Default read access remains broad** under the workspace profile. No source evidence was found that
  `CODEX_HOME/auth.json` is read-denied by default. A deny-read rule for `CODEX_HOME` must be configured and
  tested [inferred].

**A.4.7 Command execution path**

- Model tool → core exec policy → `SandboxType` selection.
- `None`: direct `CreateProcess` with the agent's token.
- `WindowsRestrictedToken`: legacy restricted token, or elevated via the runner.
- `WindowsMxc`: the codex.exe self-helper `--__codex-windows-mxc` → MXC SDK.
- Or the remote exec-server (`protocol/src/sandbox.rs`, `core/src/config/windows_sandbox_config.rs`,
  `mxc-sandbox/src/lib.rs`) [source].

**A.4.8 Network**

- Agent endpoints seen in source and doctor:
  - `wss://chatgpt.com/backend-api/…` (responses over WebSocket);
  - `https://chatgpt.com/backend-api/codex/responses`;
  - `https://auth.openai.com/oauth/token` (refresh) and `/oauth/revoke`;
  - `https://chatgpt.com/backend-api/…` for account, usage and workspace routing;
  - optional telemetry/OTel and plugin/app endpoints [source, host].
- `codex doctor` itself opens a WebSocket handshake to chatgpt.com (no inference) [host].
- No local listener in `exec`.
- Listeners appear only with `app-server --listen ws://…`, `exec-server` (default `ws://IP:PORT`) or the
  code-mode host in TCP mode [source].
- For **commands**:
  - Low integrity does not restrict network;
  - the legacy unelevated backend only sets dead proxy env vars and stub binaries (`windows-sandbox-rs/src/env.rs::
    apply_no_network_to_env`), which is advisory;
  - the elevated backend enforces with firewall and WFP per sandbox account;
  - MXC denies direct non-loopback egress and general inbound, but allows loopback both ways when managed
    networking is on (README) [source, doc].

### A.5 Does `danger-full-access` in a Low NEXUS agent clone give meaningful confinement?

Precise answer:

| Threat | Blocked by Low integrity + agent clone + job? |
|---|---|
| Writing the trusted repository, supervisor state, the owner's profile files, HKCU, and Medium named objects | **Yes**, for objects with the default or explicit Medium label (no-write-up). That covers nearly all user files [inferred, consistent with D73/D78] |
| Reading the owner's files (source trees, SSH keys, browser profiles, `~/.codex/auth.json`, cloud CLI configs) | **No**, unless a folder is explicitly labelled no-read-up. Today `~/.codex` is not (A.3.6) |
| Network exfiltration, downloads, calls to any API | **No** |
| Loopback access to local services (dev servers, the NEXUS API port, debug ports) | **No** (the service must authenticate) |
| Interference with other Low processes of the same user (other agents) | **No** (D73 "does not isolate Low processes from each other") |
| Process escape from the supervisor job | Blocked from breakaway (no `BREAKAWAY_OK`). Out-of-job spawn paths (COM/WMI/scheduled tasks) are partly restricted at Low; NEXUS tracks escapees (D80) [inferred] |
| Codex's own guardrails (`.git`/`.codex` protection, approval) | **Disabled** by `danger-full-access` |
| Credential exposure | A Low Codex must hold its token where every Low process can read it |

**Conclusion.** For a Low Codex agent holding credentials, Low + `danger-full-access` confines **writes** well and
does nothing for **reads, network or credentials**. Only the split design (credentials in a Medium no-read-up
home; executor at Low) or MXC (native read-deny and network-deny) give meaningful confinement of the credentials.

## B. Windows sandbox setup requirements (elevated backend, for provisioned hosts)

Sources: `windows-sandbox-rs/src/setup.rs`, `setup_provisioning.rs`, `setup_provisioning/{sandbox_users,
firewall}.rs`, `winutil.rs`, `hide_users.rs`, `wfp.rs`, `wfp/filter_specs.rs`, `uninstall_windows*.rs`,
`windows-sandbox-service/*`; docs `learn.chatgpt.com/docs/windows/windows-sandbox`. Every item is **[source]**
unless marked otherwise.

1. **Elevation.**
   - `codex-windows-sandbox-setup.exe` is launched through `ShellExecuteExW` with `runas`, which raises a UAC
     prompt and needs an administrator.
   - The docs give IT pre-provisioning: `codex sandbox setup --elevated --user 'DOMAIN\alice' --codex-home
     'C:\Users\alice\.codex'` [doc].
   - Uninstall checks `is_elevated()` ("sandbox cleanup requires administrator privileges").
2. **Accounts and group.**
   - Local users `CodexSandboxOffline` and `CodexSandboxOnline` are created with `NetUserAdd`: `USER_PRIV_USER`,
     `UF_DONT_EXPIRE_PASSWD`, random passwords. An existing account gets its password reset.
   - Both join the Users group and the new local group `CodexSandboxUsers` ("Codex sandbox internal group
     (managed)").
   - Passwords are stored with **DPAPI** in `CODEX_HOME\.sandbox-secrets`. That folder is deny-ACL'd to the
     sandbox group.
3. **Logon UI.** Both users are hidden through
   `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList`.
4. **Firewall (Windows Defender Firewall, COM `INetFwPolicy2`), scoped to the offline user's SID.**
   - Rules: `codex_sandbox_offline_block_outbound` (non-loopback), `…_block_inbound`, `…_block_loopback_tcp`,
     `…_block_loopback_udp`.
   - Optional `codex_sandbox_offline_allow_loopback_proxy` for configured proxy ports.
5. **WFP.**
   - A **persistent** provider and sublayer ("Codex Windows Sandbox WFP").
   - Persistent filters for the offline account: ICMP; DNS 53/853; SMB 445/139; and others in `filter_specs.rs`.
6. **ACL changes.**
   - Write ACEs (capability or sandbox SIDs) on workspace roots.
   - Deny-write ACEs on protected paths.
   - **Read grants for `CodexSandboxUsers`** on `C:\Windows`, `C:\Program Files`, `C:\Program Files (x86)`,
     `C:\ProgramData` and the user-profile top level. Excluded: `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube`,
     `.docker`, `.config`, `.npm`, `.pki`, `.terraform.d`, `.tsh`, `.brev`.
   - Locked DACLs on `CODEX_HOME\.sandbox`, `.sandbox-secrets` and `.sandbox-bin`, where copied helpers live.
   - Later runs refresh the ACLs unelevated where possible (`run_setup_refresh`).
7. **Services.**
   - The **packaged** Codex desktop app (MSIX) uses a Windows service `CodexSandboxService[.<family>]`. It has a
     hardened DACL and an authenticated named pipe, and provisions on behalf of the package.
   - The **unpackaged CLI** (this install) uses the legacy elevated helper path, not a service
     (`service_identity.rs`: "Unpackaged callers keep the legacy service lookup and may use ordinary elevated
     setup when it is absent").
8. **Persisted state.** `config.toml` `windows.sandbox = "elevated"`, plus setup markers and version
   (`SETUP_VERSION = 5`) in `CODEX_HOME`.
9. **Reversibility.**
   - `codex sandbox uninstall` [host help: "Remove the legacy Windows sandbox's machine-wide accounts and network
     rules"] runs as admin.
   - It stops sandbox work, removes the WFP filters, the firewall rules, the hidden-user entries, the accounts and
     the group (`uninstall_windows/principals.rs`), and the installation record.
   - It **explicitly keeps user files, including sandbox caches and ACLs** ("No home or desktop callback: retain
     all user files, including sandbox caches and ACLs"). After the accounts are deleted, the read and write ACEs
     on profile and system folders remain as **orphaned SIDs**. Remove them manually if a clean revert is needed.
10. **Alternatives the docs rank higher** [doc]:
    - MXC ("recommended": no administrator setup, extra accounts or firewall rules);
    - unelevated ("secondary fallback": ACL-based, "weaker network isolation", no deny-read).
    - `requirements.toml` `[windows] allowed_sandbox_implementations` lets IT constrain the choice.

## C. Recommendation: host-independent Codex execution architecture

### C.1 Profiles (selected explicitly per project or host; never downgraded silently)

| Profile | Who enforces | Credential location | Requirements | Guarantees | Limits |
|---|---|---|---|---|---|
| `codex-native-mxc` | Codex + Windows MXC | Owner's `~/.codex` at Medium (labelled no-read-up for Low) | Windows 11 24H2 ≥ 26100.9278 / 25H2 ≥ 26200.9278; MXC probe true; `-c windows.sandbox="mxc"`; deny-read rule for `CODEX_HOME`; Codex itself at Medium inside the NEXUS job and agent clone | Writes limited to the workspace (agent clone) and protected metadata; direct non-loopback egress denied; descendants killed when the command ends; no admin; no host changes [source, doc] | Experimental-tier backend; loopback open both ways; detached servers do not survive; read access broad unless denied; the agent process itself is unconfined (Medium) but runs only Codex code |
| `codex-native-elevated` | Codex elevated sandbox | Owner's `~/.codex` | Admin setup (§B) on a provisioned host | Separate sandbox user; firewall/WFP network block; ACL write boundary | Machine changes; residual ACLs after uninstall |
| `codex-split-low-executor` | NEXUS (Low + job + clone) | Medium, no-read-up agent home (owner login or dedicated device-code login) | `codex exec-server` started by NEXUS at Low in the agent clone; agent with `CODEX_EXEC_SERVER_URL` and `sandbox_mode=danger-full-access`; loopback WebSocket with capability token | Credentials unreadable by commands; command writes confined to Low-labelled clone; NEXUS job owns everything; WebSocket close kills commands | `[EXPERIMENTAL]` exec-server; network and loopback open for commands; reads of unlabelled user files open; tool routing completeness unverified |
| `codex-external-vm` | VM, Dev Container or Windows Sandbox | Dedicated login inside the VM | Hypervisor / container | Whole-machine isolation | Docs warn credentials inside are exfiltrable; needs a dedicated account login |
| **Forbidden** | none | none | none | none | Medium `danger-full-access` (D97); Low Codex with a copy of the owner's `auth.json` (A.3.3); the internal `chatgptAuthTokens` mode |

### C.2 Status levels (reported separately, per profile)

| Level | This host (2026-12-06) |
|---|---|
| Installed | Yes: 0.174.0 [host] |
| Authenticated | Yes: ChatGPT, file backend [host] |
| Entitlement verified | Route only: no usage meter without inference (D97) |
| Execution compatible | Disabled backend: **no** (CXQ1). MXC: **eligible, unverified** (build 26200.9974; startup log `MXC availability: true`). Elevated: **blocked by host** (no admin). Split executor: **unverified** |
| Security-profile compatible | None verified. Candidates: `codex-native-mxc`, `codex-split-low-executor` |
| Operationally qualified | No |
| Blocked by host limitation | Elevated backend only (no admin; setup not authorized) |

The status must be computed per profile. A failed MXC probe must leave `codex-native-mxc` *blocked*. It must not
fall back to unelevated, disabled or full access. NEXUS should pass `windows.sandbox` explicitly: `mxc` is strict
per the README ("`windows.sandbox = "mxc"` is strict … Command failures never trigger backend fallback") [source].

### C.3 Concrete plan for this host (each step needs owner authorization)

1. **Hardening (independent of Codex):** label `%USERPROFILE%\.codex` Medium + no-read-up + no-write-up (OI/CI).
   Then verify:
   - a Low probe cannot read `auth.json`;
   - a Medium `codex login status` still works;
   - after a stub-simulated file replacement, the label survives.
2. **MXC probe**, bounded and non-inferential, from the docs, run in a scratch folder at Medium:
   `codex -c windows.sandbox=mxc sandbox --permission-profile :workspace -- cmd.exe /d /c echo MXC_OK`.
   Record the result in EVIDENCE.
3. **MXC confinement tests** (stub commands, no model), using `codex sandbox` under the same profile. Each test
   must show the legitimate path succeeds as well (D26):
   - write inside the workspace succeeds; write outside fails;
   - `.git` write fails;
   - read of `CODEX_HOME\auth.json` fails once a deny-read rule is added;
   - non-loopback egress fails;
   - descendants die with the command;
   - everything runs inside the NEXUS job.
4. **CXQ1 under `codex-native-mxc`.** Run `codex exec --json -c windows.sandbox="mxc" --sandbox workspace-write
   -c approval_policy=never` at Medium, in a NEXUS agent clone, inside the supervisor job. NEXUS integration and
   scope verification stay as for other workers.
5. Only if MXC fails: qualify `codex-split-low-executor` (experimental). Checks:
   - the agent writes nothing outside its home;
   - all tools reach the executor;
   - the executor is Low and in the job;
   - the credential folder is unreadable from the executor.

### C.4 On a provisioned host

- Either MXC (same build requirement), or the admin-run elevated setup (§B), documented with its rollback
  including the residual-ACL cleanup.
- Status levels and profile names stay the same. Only "Blocked by host limitation" changes.

## D. Actions taken during this research (disclosure)

- Read-only commands: `codex --help`, `codex exec --help`, `codex sandbox --help`, `codex exec-server --help`,
  `codex doctor`. Doctor performed a WebSocket handshake and an HTTP reachability check to chatgpt.com, with no
  inference.
- **One unintended execution:** `codex sandbox windows --help` is not a help path. `codex sandbox` treats the
  remaining arguments as a command.
  - Codex tried to start `windows --help` under the legacy restricted-token sandbox with the read-only default
    profile. It failed immediately: `CreateProcessAsUserW failed: 2`.
  - Effects: one `START: windows --help` line in `C:\Users\goe\.codex\.sandbox\sandbox.2026-12-06.log`.
  - The legacy ACL preflight returns early for a profile with no write capability (`lib.rs::
    run_windows_sandbox_legacy_preflight`). The repository root ACL showed only inherited entries afterwards.
  - No setup program ran, no elevation was requested, and nothing was installed.
- The Codex source was sparse-cloned into the session scratchpad, not into the repository.
- `auth.json` contents were not read. Only its existence, ACL and label were checked.

## Sources

| # | Source | Used for |
|---|---|---|
| 1 | `codex-rs/windows-sandbox-rs/src/{lib.rs,token.rs,env.rs,process.rs,setup.rs,setup_provisioning.rs,setup_provisioning/{sandbox_users,firewall,service}.rs,winutil.rs,hide_users.rs,wfp.rs,wfp/filter_specs.rs,wfp_setup.rs,uninstall_windows.rs,uninstall_windows/*.rs,service_identity.rs,helper_materialization.rs,elevated/*.rs,bin/command_runner/win.rs}`, `codex-windows-sandbox-setup.manifest` @ rust-v0.174.0 | Backends, setup, uninstall, runner |
| 2 | `codex-rs/windows-sandbox-service/src/{main.rs,lib.rs,service.rs,package_identity.rs}` | Packaged-app service |
| 3 | `codex-rs/mxc-sandbox/{README.md,src/lib.rs,src/availability.rs,src/policy.rs}`; workspace `Cargo.toml` (`mxc-sdk` from `github.com/microsoft/mxc` rev `c66201839d63cae2239db5e92f1f1d6076cf5181`) | MXC backend |
| 4 | `codex-rs/core/src/{windows_sandbox.rs,config/windows_sandbox_config.rs,config/permissions.rs,exec_policy.rs,tools/sandboxing.rs,tools/code_mode/mod.rs}`; `codex-rs/protocol/src/config_types.rs`; `codex-rs/config/src/{types.rs,config_requirements.rs}` | Selection, disabled-backend behaviour |
| 5 | `codex-rs/login/src/auth/{manager.rs,storage_file_windows.rs}`, `login/src/credential_export.rs` | Token storage, refresh, rotation |
| 6 | `codex-rs/app-server-protocol/src/protocol/{common.rs,v2/account.rs}` | `chatgptAuthTokens` (internal only) |
| 7 | `codex-rs/exec-server/{README.md,src/environment.rs}`, `codex-rs/exec/src/lib.rs` | External executor |
| 8 | `codex-rs/utils/pty/src/win/job.rs`, `codex-rs/utils/home-dir/src/lib.rs`, `codex-rs/state/src/lib.rs`, `codex-rs/code-mode-host/src/{main.rs,transport.rs}`, `codex-rs/cli/src/doctor/security.rs` | Jobs, CODEX_HOME, helpers |
| 9 | https://learn.chatgpt.com/docs/windows/windows-sandbox (redirect from developers.openai.com/codex/windows) | MXC/elevated/unelevated, build requirement, IT setup |
| 10 | https://learn.chatgpt.com/docs/auth (redirect from developers.openai.com/codex/auth) | Credential stores, auth.json warning, refresh |
| 11 | https://learn.chatgpt.com/docs/codex/agent-approvals-security | Full access, protected paths, container credential exposure |
| 12 | Host: `codex doctor`, CLI help texts, `~/.codex/.sandbox/sandbox.2026-12-06.log`, `icacls`, `HKLM\…\CurrentVersion` (26200.9974, 25H2) | Current state |
| 13 | NEXUS: `src/command_center/{lowil.py,ownedjob.py,orch.py}`, `docs/DECISIONS.md` D73, D80, D96, D97; mandate CODEXSEC | Existing restricted-worker guarantees |
