# R23A — Portability and first-run audit (mandate PORTABLE)

- **Mission:** R23 (principal-authored), goal `G-R23-portability`, mandate PORTABLE.
- **Task:** R23A — read-only audit of this repository's code, templates, tests and docs.
- **Date:** 2026-12-07/08.
- **Scope inspected:** `src/`, `apps/desktop/src/`, `apps/desktop/src-tauri/src/`, `templates/`, `config/`,
  `tests/`, and the docs named below. **No installation, network, inference or real-provider run was performed.**
- **Purpose:** the evidence base for a self-sufficient, multi-device NEXUS that installs on any Windows computer and
  configures itself from the app.

## 0. Method and labels

Everything here was read from the working tree at the branch head. Two labels are used, as in the other research
documents:

- **verified** — read directly in a file in this worktree at the cited line, in this session.
- **inferred** — my own reasoning (e.g. what a browser or a fresh Windows install does); not observed here.

This audit is read-only. It does not install, start, sign in, pair, or call any provider. It also does not read the
user profile, OneDrive, Documents, Desktop, Downloads, any `state/logs/` folder or any credential folder; one candidate
scan was refused by the privacy guard and was not worked around.

The prior design records this audit builds on: **D11** (no elevation), **D16** (central runtime, snapshots),
**D18** (data root outside `%LOCALAPPDATA%`), **D42** (desktop onboarding), **D52/D56/D59** (mobile gateway, Tailscale
Serve, workstation independence), **D83/D99** (dedicated Python, service runtime, keeper), **D84** (device-bound
pairing), **D102** (scope gate), **D123** (keys and services from the app).

---

## 1. Machine-specific assumptions

### 1.1 Already portable (verified — recorded so the gaps below are not overstated)

| Concern | Where it is handled | Evidence |
|---|---|---|
| Data root | `DCC_DATA_ROOT`, else `%USERPROFILE%/.dcc`; never a literal user path | `src/command_center/dcc.py:58-62`; the desktop derives the same (`apps/desktop/src-tauri/src/main.rs:34-39`) |
| No real user name / organisation / absolute drive path in product code | Confirmed by search; only placeholders in the example config and synthetic values in tests | `grep` over `src/`, `apps/desktop/src`, `src-tauri/src`, `templates`, `config` found only `config/command_center.example.json:4` and a boundary-rule comment (`src/command_center/kilo_plugins/nexus-path-boundary.js:13`) |
| Tool discovery is data-driven | `config/discovery.json` patterns use `%VAR%` and globs; PATH first, then per-user install folders | `config/discovery.json:1-125`; expansion `src/command_center/host.py:129-170` |
| Startup folder | resolved with `SHGetFolderPathW(CSIDL_STARTUP)`, not hard-coded | `src/command_center/dcc.py:554-563` |
| API discovery by the app | the API writes URL+token to `<data root>/api/endpoint.json`; the app reads it (no fixed port) | `src/command_center/api.py:1351-1353`; `apps/desktop/src-tauri/src/main.rs:41-57` |
| API/gateway bind | both loopback-only, random port by default | `src/command_center/api.py:1268-1272`; `src/command_center/gateway.py:1034`; `src/command_center/dcc.py:905` |
| Host identity | random `h-` id, never derived from machine/user; per-host files never synced | `src/command_center/host.py:100-125`; D59 §3 |

### 1.2 Findings — values that are hard-coded, this-machine-only, or assumed

Each row: **id · value · where it comes from today · what happens on a fresh computer · self-setup replacement ·
label**.

**A. Per-user, NEXUS-managed tool roots (`~/.nexus-tools`)**

| Id | Value | Today | On a fresh computer | Self-setup replacement | Label |
|---|---|---|---|---|---|
| A1 | `~/.nexus-tools/python` | Dedicated runtime root: `Path.home()/".nexus-tools"/"python"` | Directory absent; `dcc service use-dedicated` fails ("no verified dedicated Python"); the Rust terminal helper fails ("dedicated Python runtime not provisioned (D83)") | Wizard step "Install NEXUS runtime" runs `agentpython.provision` → `testenv` → `service use-dedicated`; or a bundled/portable runtime | verified (`src/command_center/agentpython.py:68-69`, `src/command_center/dcc.py:463-489`, `apps/desktop/src-tauri/src/terminal.rs:266-284`) |
| A2 | `~/.nexus-tools/python/3.14.10/python.exe` | The Kilo guard plugin hard-codes the version, not just the root | Falls back to bare `python` on PATH; D114 recorded that a Store alias broke the guard | Resolve the newest provisioned runtime (`~/.nexus-tools/python/*`), or read `<data root>/service.json`; only fall back to `python` when neither exists | verified (`templates/hooks/content-free-guard.js:21-25`) |
| A3 | `~/.nexus-tools/git` | Agent-only Git copy for Low agents | Absent; Low agents fall back to the owner's mingw namespace (disclosed N5) | Wizard "Prepare the sandbox runtime": `dcc security agent-git provision` | verified (`src/command_center/agentgit.py:53-54`, `:120`) |
| A4 | `~/.nexus-tools/agy/<version>/agy.exe` | Antigravity dispatch fallback when no `agy_command` is configured | Not dispatched: "agy is not installed … not dispatched" | Discovery pattern + Connections "link" step; wizard runs the guided install/verify | verified (`src/command_center/orch.py:1041-1046`; pattern `config/discovery.json:113-122`) |
| A5 | `~/.nexus-tools/codex/<version>/codex.exe` | Codex dispatch fallback when no `codex_command` is configured | Not dispatched: "codex is not installed … not dispatched" | Same as A4 | verified (`src/command_center/orch.py:1055-1060`; pattern `config/discovery.json:39-42`) |
| A6 | `~/.nexus-agents/<project>` and `~/.nexus-agents/_previews|_terminals` | Restricted-worker home and Low preview/terminal clones | Created on demand under the user profile; works on any user, but assumes write access to `%USERPROFILE%` | Keep; surface the location and a chooser in Settings | verified (`src/command_center/orch.py:492-493`; `src/command_center/lowpreview.py:103`; `src/command_center/terminal_host.py:66`) |

**B. Assumed tool locations / discovery coverage**

| Id | Value | Today | On a fresh computer | Self-setup replacement | Label |
|---|---|---|---|---|---|
| B1 | Kilo found only in named editor-extension folders | `%USERPROFILE%/.{vscode,vscode-insiders,cursor,windsurf,vscode-oss,trae}/extensions/kilocode.kilo-code-*/bin/kilo.exe` + `%APPDATA%/npm/kilo.cmd` | If Kilo is installed through an editor not in this list (e.g. a JetBrains/other path) or a standalone install elsewhere, it is not found | Enumeration of the *specific* known editor folders only (as today) plus an owner "Add tool location" entry in `discovery`, plus a guided "Install Kilo" step | verified (`config/discovery.json:17-31`) |
| B2 | Kilo / Claude are the only harnesses `probe` checks | `dcc probe` iterates `("claude","kilo")` | Codex/Antigravity/Gemini/opencode are absent from `probe` though discovered by `host` | Use `host.discover` as the single source; make `probe` a thin view over it | verified (`src/command_center/dcc.py:110-117`) |
| B3 | Default worker/architect commands are bare names | `worker_command ["kilo"]`, `architect_command ["claude"]` | Only works when they are on PATH; `project init` auto-selects from discovery, else refuses ("CLI not found") | Wizard resolves both through `find_cli` and stores absolute paths (as `project init` already does when discovery succeeds) | verified (`src/command_center/adcc_settings.py:95-96`; `src/command_center/dcc.py:263-266`) |
| B4 | PATH-first discovery assumes a sane PATH | `host.candidates` uses `shutil.which` first; `launchenv` repairs a broken PATH | A freshly opened shell has the normal user+system PATH; an IDE/supervisor shell may carry a literal `${PATH}` (D21) | Keep `launchenv` repair; wizard re-validates PATH before first start | verified (`src/command_center/host.py:148-155`; `src/command_center/launchenv.py:163-260`; D21) |
| B5 | `guard_loaded_marker` is a Kilo path | `~/.config/kilo/content-free-guard.loaded` | Only meaningful when Kilo is the worker and the plugin is installed there | Derive per harness from the linked worker; default unchanged | verified (`src/command_center/adcc_settings.py:108`) |

**C. Fixed ports and endpoints**

| Id | Value | Today | On a fresh computer | Self-setup replacement | Label |
|---|---|---|---|---|---|
| C1 | `127.0.0.1:11434` (Ollama), `:1234` (LM Studio), `:8080` (llama-server) | `localroute.PROVIDERS` defaults; `discovery.json` endpoints | Wrong port if the owner changed it; LM Studio is mitigated, Ollama/llama.cpp are not | Discover the live port (as LM Studio already does) or let the owner set `local_endpoints`; wizard probes loopback and reports | verified (`src/command_center/localroute.py:24-29`, `:48-77`; `config/discovery.json:66-111`; `src/command_center/adcc_settings.py:72`) |
| C2 | Preview port range `41000..41999` | `previews.DEFAULT_PORT_RANGE`; overridable | Could collide; range is a default, not fixed | Keep default; surface the range in Settings | verified (`src/command_center/previews.py:49`) |
| C3 | API / gateway ports default `0` (random); desktop app reads `endpoint.json` | `api.py:1271`, `gateway.py:1034`, `dcc.py:905` | Correct: the app discovers the API; but the gateway needs a **fixed** port for Tailscale Serve (D56) | Persist a chosen gateway port + host in the remote config (network-comparison §6 item 1) | verified for bind/discovery (`api.py:1351-1353`, `main.rs:41-57`); the gateway fixed-port gap is verified (`dcc.py:905`, `--port 0`) |

**D. Bootstrap interpreter and network**

| Id | Value | Today | On a fresh computer | Self-setup replacement | Label |
|---|---|---|---|---|---|
| D1 | NEXUS runs on the interpreter that launched it (`sys.executable`) when no `service.json` exists | `service_python()` falls back to `sys.executable`; README/CLAUDE name the Microsoft Store Python on this box | A computer without Python cannot run `dcc.py` at all; there is no bundled interpreter and no installer (D43 "No installer") | First-run wizard provisions the dedicated runtime (A1) from the app; an installer or portable launcher ships a base interpreter | verified (`src/command_center/dcc.py:449-456`; `README.md:27`; `CLAUDE.md`; D43) |
| D2 | `dcc runtime promote` runs `sys.executable -m pytest` inside the snapshot | Tests gate promotion | Needs pytest (and its deps) available to the source interpreter; otherwise promotion fails | Wizard bundles/provisions the test site (`agentpython.make_testenv`) or promotes with recorded evidence | verified (`src/command_center/dcc.py:380-402`) |
| D3 | `git` is an external hard dependency | `runtime snapshot` (`git archive`), `canonical_repo`, `integrate` | A computer without Git cannot snapshot/register/integrate | Discover Git (`config/discovery.json:88-96`); wizard refuses early with a "install Git for Windows" step | verified (`src/command_center/dcc.py:65-69`, `:170-177`, `:328-347`) |

**E. The bootstrap chain (the single largest first-run assumption)**

| Id | Assumption | Evidence | Label |
|---|---|---|---|
| E1 | The desktop app cannot do anything until a runtime is promoted, because every app action runs the launcher, and the launcher requires `runtime/current.json` | `dcc_control`/`dcc_project`/`credential_*` read `<data root>/bin/launcher.json` and error "no promoted DCC runtime (bin/launcher.json missing)" (`apps/desktop/src-tauri/src/main.rs:237-240`, `:304-311`, `:393-399`); the launcher itself reads `runtime/current.json` and fails without it (`src/command_center/dcc.py:411-424`) | verified |
| E2 | `dcc api start` also needs a promoted runtime: it installs the launcher, then spawns the launcher's `api serve`, which needs `current.json` | `src/command_center/dcc.py:518-536` (calls `install_launcher()` then spawns it) + E1 | verified |
| E3 | The app cannot even connect until the API is running, because it reads `endpoint.json` | `apps/desktop/src-tauri/src/main.rs:41-46` | verified |

Net effect: on a fresh computer the **terminal is mandatory before the app can be the entry point** (see §2).

---

## 2. First run on a fresh computer

### 2.1 What a new user must do today, step by step

Traced from code (not run). "Type" is what the user must actually do.

| # | Step | How today | Type | Evidence | Label |
|---|---|---|---|---|---|
| 1 | Obtain NEXUS | `git clone`/copy the repository (no installer; desktop must be built) | terminal + manual | `README.md` "Quick start"/"DCC activation"; D43 "No installer" | verified |
| 2 | Get a Python that can run `dcc.py` | Use an existing Python ≥3.12 (this box: the Microsoft Store Python) | terminal/assumed | `pyproject.toml:6`; `README.md:27`; D1 above | verified |
| 3 | (Recommended) install the dedicated runtime | `dcc security agent-python provision 3.14.10` (network, Sigstore), `… testenv 3.14.10`, then `dcc service use-dedicated` | terminal | `src/command_center/agentpython.py:170-256`; `src/command_center/dcc.py:463-489`; D83/D99 | verified |
| 4 | Snapshot + promote the runtime | `dcc runtime snapshot` (git archive of HEAD) then `dcc runtime promote <commit>` (runs pytest, writes `<data root>/bin/dcc.py` + `launcher.json`) | terminal | `src/command_center/dcc.py:328-347`, `:380-408`, `:427-433` | verified |
| 5 | Register a project | CLI `dcc project init …`, or the desktop onboarding wizard **after** step 4 | terminal or app-after-promote | `src/command_center/dcc.py:241-292`; `apps/desktop/src/views/ProjectsView.tsx:116` | verified |
| 6 | Discover harnesses | `dcc host discover`, or Connections "Rediscover" (after step 4) | terminal or app-after-promote | `src/command_center/host.py:467-517`; `apps/desktop/src/views/ConnectionsView.tsx:1019`, `:1084` | verified |
| 7 | Sign in / add keys | Kilo/Claude sign-in via their own CLIs; provider keys via `dcc credentials set <name>` (getpass/stdin) or the app's `credential_set` (after step 4) | terminal or app-after-promote | `src/command_center/credstore.py:1-16`, `:118-131`; `src/command_center/dcc.py:1119-1144`; `apps/desktop/src-tauri/src/main.rs:327-360` | verified |
| 8 | Start the API | `dcc api start` (needs step 4), or the app's API control after step 4 | terminal or app-after-promote | `src/command_center/dcc.py:518-536`; `apps/desktop/src-tauri/src/main.rs:243-262` | verified |
| 9 | Start the supervisor | `dcc supervisor start <id>`, or the app's "Start supervisor" | terminal or app | `src/command_center/dcc.py:728-778`; `ProjectsView.tsx:83` | verified |
| 10 | Keeper + start at sign-in | `dcc keeper enable`; `dcc service autostart on` (no desktop UI yet — see §5) | terminal | `src/command_center/dcc.py:573-596`, `:1100-1118`; Rust actions exist `main.rs:251-258` but no frontend | verified |
| 11 | Desktop app finds the API | app reads `<data root>/api/endpoint.json` written by step 8 | automatic | `src/command_center/api.py:1351-1353`; `main.rs:41-57` | verified |

### 2.2 Where the sequence breaks

- **Bootstrap inversion (E1–E3).** Steps 4 and 8 must happen before the app can perform steps 5–10, so the app is not
  yet the entry point. A real "install from the app" needs a runtime promotion that does not itself require the app.
- **No bundled interpreter and no installer (D1, D3).** Steps 2 and 3 are terminal steps with network access and a
  Git dependency; a user starting from nothing cannot satisfy them from the app.
- **Promotion runs tests (D2).** Step 4 silently needs pytest; on a bare interpreter it fails with a test error rather
  than a "install the test runtime first" message.
- **Keys/sign-in (step 7).** The backend exists (D123) but the **Settings key form and keeper/sign-in screens are
  delegated to R22 and not merged** (`apps/desktop/src/api/bridge.ts:12` `ControlAction` has no keeper/autostart; grep
  for `credential_*`/`keeper_enable` in `apps/desktop/src` finds only the Rust side). So step 7/10 are terminal-only
  in the UI today.
- **Dedicated runtime is optional but recommended (step 3).** Without it, services run on whatever interpreter
  launched `dcc.py`; D86/D99 record why that is fragile (Store Python updates, alias failure at Low).

### 2.3 Proposed ordered first-run wizard

Detection is shown to the user as a status; the app control is the button; failure messages are the ones the code can
already produce (quoted where a check exists) or a new fixed sentence (marked *new*). Each step is a candidate for the
UI; protected core steps (runtime provisioning, promotion, scope) stay principal-owned per §5.

| Order | Step | Detection (shown) | User action | App control | Failure message |
|---|---|---|---|---|---|
| 0 | App + data root | is `DCC_DATA_ROOT`/`%USERPROFILE%/.dcc` writable? is `bin/launcher.json` present? | choose data root (default) | "Choose data folder" (writes nothing until confirmed) | *new*: "NEXUS cannot write to <path>. Choose another folder." |
| 1 | Base interpreter / runtime | `runtime/current.json` + `bin/dcc.py` present and manifest verifies | install/provision | "Set up NEXUS runtime" (runs provision → testenv → snapshot → promote) | *new*: "No network to download Python 3.14.10"; "Signature verification failed"; "Git for Windows is required"; reuse "runtime <id> not promoted: tests failed (<tail>)" (`dcc.py:402`) |
| 2 | Git | `find_cli("git")` / `%ProgramFiles%/Git` present | install Git for Windows | "Open Git download" + re-check | reuse "not a git repository: <p>" (`dcc.py:176`) → *new*: "Git for Windows is not installed." |
| 3 | Discover tools | `host.discover` result (per tool found/not found/version) | review, link | "Rediscover" → guided "Install Kilo/Claude" | existing "shim only: …" / "not found" (`host.py:526`); *new* "Kilo was not found. Install it, then Rediscover." |
| 4 | Sign in / keys | `harness_status` + `credstore.services` presence (names/times only) | add keys / sign in | "Keys" form (R22); "Sign in to Claude/Kilo" instructions | reuse "the key is empty, too long or has line breaks" (`main.rs:343-344`); *new* "Kilo is not signed in." |
| 5 | Choose service runtime | `service.json` selection vs `sys.executable` | adopt dedicated runtime | "Use dedicated runtime" (`service use-dedicated`) | reuse "no verified dedicated Python under <root>" (`dcc.py:478`) |
| 6 | Register first project | `project validate` checks | pick repo, id, models | onboarding wizard (already exists, D42) | reuse validation JSON (`dcc.py:1001-1004`); "repository already registered as project …" |
| 7 | Start services | supervisor/api/keeper status | start | "Start supervisor", "Start API", "Keep running", "Start at sign-in" | reuse "supervisor … already running"/"not ready within <s> s" (`dcc.py:735`, `:778`) |
| 8 | Pair phone (optional) | remote enabled? gateway running? devices | show QR | "Pair a phone" (see §4.4) | §4 failure messages |

The key design constraint: **step 1 must be executable before the app depends on the launcher.** Either the app ships
its own bootstrap that can create the launcher without a promoted runtime, or an installer/portable package performs
steps 1–2 and the app starts at step 3.

---

## 3. Linking tools

### 3.1 What "link" means today

A "linked" tool is not stored in one place; it is three facts:

1. **Binary path, per host** — discovered into `<data root>/host-profile.json` (`tools.<name>.selected`,
   `src/command_center/host.py:467-517`), and, for the two tools that drive runs, copied into the **project's**
   generated `command_center.json` as `worker_command` / `architect_command` (`src/command_center/dcc.py:263-281`).
   The host identity itself is in `<data root>/host.json` (`host.py:100-125`).
2. **Version** — `host.version()` runs `--version` (Low, owned Job Object, minimal env) for up to three candidates
   (`host.py:238-250`, `:474-476`; D85/G17).
3. **Sign-in / key status** — `host.harness_status()` measures Antigravity (`agy usage`, `agy models`) and Codex
   (`codex login status`), Medium, only for NEXUS-managed binaries (`host.py:258-306`; D92/D98). Provider **keys** are
   DPAPI-encrypted in `<data root>/credentials/<name>.bin` and injected per worker route at dispatch
   (`src/command_center/credstore.py:56-131`; `src/command_center/orch.py:1456-1467`, `:1936-1938`; D123).

There is no single "linked tools" record; the host profile is rebuilt on demand and the project file is the
authoritative per-project choice.

### 3.2 Per tool: detection, version, sign-in, link

All discovery patterns are `%VAR%`-relative and expanded on the current computer (`host.py:129-170`); only real `.exe`
files are auto-selected, script shims are reported but never launched (`host.py:166-169`; D59 §2).

| Tool | Detection (registry-free) | Version | Sign-in / key status today | What "link" stores | Label |
|---|---|---|---|---|---|
| **Kilo** (worker) | PATH `kilo`; extension folders of VS Code, Insiders, Cursor, Windsurf, VSCodium, **Trae** matching `kilocode.kilo-code-*/bin/kilo.exe`; `%APPDATA%/npm/kilo.cmd` (shim) | `host.version` (`--version`) | none measured; Kilo uses its own login/config; workers read a per-route key (`DEEPSEEK_API_KEY` etc.) if saved | project `worker_command` (absolute exe) + provider key route | verified (`config/discovery.json:17-31`; `host.py:258-306` covers only antigravity/codex; `orch.py:1456-1467`) |
| **Claude Code** (principal) | PATH `claude`; `%USERPROFILE%/.local/bin/claude.exe`; `%LOCALAPPDATA%/Programs/claude/claude.exe`; `%APPDATA%/npm/claude.cmd` | `host.version` | none measured (subscription login is external) | project `architect_command` + account sign-in (external) | verified (`config/discovery.json:5-15`; `dcc.py:263-281`) |
| **Codex** | PATH `codex`; `%USERPROFILE%/.nexus-tools/codex/*/codex.exe`; `%APPDATA%/npm/codex.cmd`; `%USERPROFILE%/.codex/bin/codex.exe` | `host.version` | `codex login status` → signed_in (chatgpt) / not_signed_in / refused (api key) | dispatch fallback `~/.nexus-tools/codex/<ver>`; ChatGPT plan only | verified (`config/discovery.json:33-42`; `host.py:288-303`; `orch.py:1049-1060`) |
| **Antigravity (`agy`)** | PATH `agy`; `%USERPROFILE%/.nexus-tools/agy/*/agy.exe`; `%LOCALAPPDATA%/agy/bin/agy.exe` | `host.version` | `agy usage`/`agy models` → signed_in / not_signed_in / auth route; quota + models + reasoning profiles | dispatch fallback `~/.nexus-tools/agy/<ver>`; personal Google OAuth only | verified (`config/discovery.json:113-122`; `host.py:266-287`; `orch.py:1035-1046`) |
| **Gemini / OpenCode** | PATH; `%APPDATA%/npm/*.cmd` | `host.version` | none | discovery only; no adapter/status | verified (`config/discovery.json:45-64`; `host.py:478-489` has no adapter) |
| **Pi** | not in `discovery.json`; manifest exists, `qualified:false` | n/a | none | not linked yet | verified (`config/adapters/pi.json`) |
| **Ollama** | PATH `ollama`; `%LOCALAPPDATA%/Programs/Ollama/ollama.exe`; loopback `:11434` | `host.version` + loopback `/api/version` | loopback reachable + models | `local_endpoints`/discovery; per-host qualification records | verified (`config/discovery.json:66-75`; `host.py:309-328`) |
| **LM Studio** | PATH `lms`; `~/.lmstudio/bin/lms.exe`; `~/.cache/lm-studio/bin/lms.exe`; loopback (dynamic port) | `host.version` + `lms runtime ls` | loopback reachable; installed backends | dynamic port via `lms server status --json` | verified (`config/discovery.json:76-87`; `localroute.py:48-77`; `host.py:440-464`) |
| **llama-server** | PATH; several install/build folders; loopback `:8080` | `host.version` + loopback | loopback reachable | discovery only | verified (`config/discovery.json:98-110`) |
| **Git** | PATH `git`; `%LOCALAPPDATA%/Programs/Git/cmd/git.exe`; `%ProgramFiles%/Git/cmd/git.exe` | `host.version` | n/a | `agent_git_root` for Low agents; otherwise the system Git | verified (`config/discovery.json:88-96`; `agentgit.py:53-66`) |

### 3.3 Fresh-computer behavior and the linking gap

- Discovery is already correct in form: it enumerates specific per-user editor folders (including Trae) and never does
  a profile-wide search. On a fresh computer, tools that are installed through those editors are found; tools installed
  elsewhere are not (B1).
- The **Connections view already renders** the discovered status, versions, harness auth, quotas, local runtimes and a
  "Rediscover" button (`apps/desktop/src/views/ConnectionsView.tsx:74-82`, `:461`, `:1019-1096`). It is the natural home
  of the "link" step.
- Missing for a true "link" action: a per-tool **install/verify** flow, a persisted per-host "linked" flag distinct
  from "found", and a Kilo/Claude sign-in status probe (only Codex/Antigravity are measured today). These are UI +
  small discovery additions, not core-protected changes.

---

## 4. Phone pairing and sync

### 4.1 Today's pairing flow (loopback only)

1. **Enable** remote access: `dcc remote enable` (off by default; the flag is the kill switch). `RemoteState` in
   `<data root>/remote/` (`src/command_center/dcc.py:1036-1037`; D52).
2. **Serve the gateway**: `dcc remote serve [--port N] [--static <built mobile app>]`. It binds `127.0.0.1` only
   (`src/command_center/gateway.py:1034`); `--static` is optional and defaults to none, so without it the app answers
   "no mobile app configured" (`gateway.py:826-829`). The mobile build is produced by `npm run build:mobile` into
   `apps/desktop/dist-mobile` (`apps/desktop/vite.mobile.config.ts:32-37`).
3. **Create a pairing** (owner, terminal): `dcc remote pair --name … --project …` returns a one-time
   `pairing_secret` (5 min, single use, stored only as SHA-256), a `pairing_id`, the `host_id`, and a hint to compare the
   code (`gateway.py:543-564`; `dcc.py:1042-1046`). **No URL and no QR code are produced.**
4. **Open the app on the phone** at `<gateway origin>/app/pair#<secret>`; the shell strips the fragment and hands the
   secret to `PairScreen` (`apps/desktop/src/mobile/main.tsx:96-109`; `PairScreen.tsx:1-18`).
5. **Redeem**: the phone `POST`s `/r/v1/pair`; the gateway mints a device id, a 256-bit device key, a **device-bound**
   6-digit confirmation code, and the host proof + host identity key (`gateway.py:645-675`; `client.ts:393-441`). The
   phone verifies the host proof and pins the host key (`client.ts:324-337`, `:412-425`; D59 stage 2).
6. **Show the code and wait**: the phone displays the 6-digit code and polls `checkConfirmed` (`PairScreen.tsx:58-72`;
   `client.ts:543-568`).
7. **Confirm on the workstation**: `dcc remote pending` lists pending devices with their codes, then
   `dcc remote confirm <device> <code>` (or the desktop Connections "Mobile devices awaiting confirmation" panel calls
   `GET /v1/remote/pending` + `POST /v1/remote/confirm`) (`gateway.py:566-587`; `dcc.py:1049-1050`; D84;
   `apps/desktop/src/views/ConnectionsView.tsx:216-260`).
8. **Active**: the device is `active` with an expiring session; every request is HMAC-signed with method/path/query/
   timestamp/nonce/body-hash (D52); responses are host-signed (`client.ts:330-337`).

Qualified **17/17 on loopback against the real supervisor** (`docs/CURRENT_STATE.md:63-68`).

### 4.2 What blocks a real phone on another network

| Blocker | Evidence | Label |
|---|---|---|
| Gateway listens on `127.0.0.1` only | `gateway.py:1034`; D52 | verified |
| No tunnel/forwarding is implemented; the network front is an explicit owner decision | D52 "The network path … stays out of scope until the owner approves it"; D59 §4 | verified |
| Gateway port defaults to `0` (random); Tailscale Serve needs a **fixed** port and an allow-listed Host | `dcc.py:905`; D56; network-comparison §6 item 1 | verified |
| The phone must load the PWA from the gateway origin, but `--static` defaults to none and the mobile build is a manual `npm run build:mobile` | `gateway.py:826-829`; `vite.mobile.config.ts:32-37`; `dcc.py:906` | verified |
| PWA service worker / WebAuthn need a **secure context** (HTTPS the phone trusts) | inferred from web-platform rules; network-comparison §0 | inferred |
| No QR code and no "create pairing" action in the desktop; pairing is CLI-only and no command builds the link | `gateway.py:543-564`; no `qrcode` dependency in `apps/desktop/package.json`; only `remotePending`/`remoteConfirm` are wired | verified |
| Workstation policy: no non-loopback listener; on the managed box no networking software/VPN/firewall change without owner+IT authorization | D59 §4; D52 | verified |
| Real-device qualification from a separate network is still open | `docs/CURRENT_STATE.md:67-68`; threat-model §8 | verified |

### 4.3 Network-path options (security properties and owner decisions)

Distilled from `docs/research/mobile/network-options-comparison.md` (which cites Tailscale/Headscale/NetBird/ZeroTier/
Nebula/WireGuard/Cloudflare/Dev Tunnels sources) and `threat-model.md`. The gateway's contract is already right for
any front: a loopback port plus an allow-list of Host names (`dcc remote serve --host`, D56).

| Option | How it works | Security properties | Owner/org decisions needed | Verdict |
|---|---|---|---|---|
| **Tailscale Personal + official client** (recommended) | Install the Tailscale client; `tailscale serve --bg --https=443 http://127.0.0.1:<fixed port>` terminates TLS with a `<machine>.<tailnet>.ts.net` cert and forwards to the loopback gateway | End-to-end WireGuard; phone-trusted HTTPS with no public hostname and no plaintext at a third party; inbound handled in netstack (no firewall rule); grants restrict phone→workstation to `tcp:443`; device-key HMAC still authorizes each request | **Owner+IT:** may install on the managed box; confirm "non-commercial" Personal use; personal identity; device approval; replace allow-all with a `tcp:443`-only grant; neutral machine name before HTTPS; MagicDNS + certs; test with the corporate VPN on/off | Recommended (network-comparison §4) |
| **Userspace `tailscaled` (no admin)** | `--tun=userspace-networking --windows-mode=dev`, run by the user; same Serve/ts.net | Same cryptography; **but** in userspace mode an inbound port without a Serve handler is forwarded to `127.0.0.1:<port>` — every loopback service becomes reachable, so the `tcp:443`-only grant is **mandatory**; nothing runs before logon; manual updates | **Owner+IT:** whether a user-run network daemon is acceptable; how to obtain/start the binary; a logon entry | Fallback, policy-gated |
| **LAN (same Wi-Fi) only** | Bind the gateway to a LAN interface (breaks loopback-only) or port-forward | Corporate LAN would expose the port; no remote access off-LAN; TLS still needed for the PWA | Tightening D52/D59's loopback-only invariant; IT | Reject for the product |
| **Cloudflare Tunnel + Access** | `cloudflared` (no admin for a foreground run) to a public hostname behind Access | Cloudflare **terminates TLS and sees plaintext**; public endpoint; needs a domain (~$10/yr); Access cookies in an installed iOS PWA are a risk | Owner knowingly accepts a third party in the plaintext path and a public endpoint | Not recommended |
| **Headscale / NetBird / ZeroTier / Nebula / plain WireGuard** | Self-hosted or other meshes | Headscale loses Serve/certs; NetBird/ZeroTier/Nebula/WireGuard mostly need admin and/or a VPS and bring no phone-trusted HTTPS | Server/VPS + maintenance; admin; NEXUS TLS work | Rejected or second-tier (network-comparison §2–§3) |

Security invariants that must hold for **every** option (already enforced by NEXUS; keep them): the gateway is not a
proxy and never returns the local API token; every request is device-signed; the Host allow-list returns 421 otherwise;
remote tiers are emergency (device only), standard (confirmed sheet), restricted (refused until passkey step-up); the
audit is content-free (`threat-model.md` §3–§4; D52/D84). Residual risks to disclose: same-user local malware can read
credentials and the device table; Phase-1 device keys are symmetric HMAC (threat-model §7 items 1, 8).

### 4.4 Proposed user flow: install → scan QR → confirm → sync

1. **Install the mobile app.** Serve the built app from the gateway origin (`dcc remote serve --static <dist-mobile>`),
   with a per-host manifest id so each host installs as its own app (`gateway.py:838-851`; D59 §5). Add to Home Screen.
   *Gap:* ship a 180×180 apple-touch-icon (today only a 32×32 favicon, `apps/desktop/public/manifest.webmanifest`) and a
   service worker if installability requires one (inferred).
2. **Pair a phone (desktop).** A "Pair a phone" control in Connections creates the pairing (today CLI-only) and
   **renders a QR code** that encodes `<gateway origin>/app/pair#<secret>`; the same dialog shows the 6-digit code and the
   pending list. The owner picks the project(s). *Gap:* QR generation (no dependency today; a tiny stdlib/JS encoder or a
   vendored library under POL1/POL2) and a `start_pairing`-via-app path.
3. **Scan (phone).** The phone's camera opens the link; the PWA strips the fragment and redeems the secret; it verifies
   the host proof and pins the host key; it shows the 6-digit code.
4. **Confirm (desktop).** The dialog shows the phone's code next to the device name; the owner confirms. The phone's
   poll flips the device to `active` and it syncs via the signed `/r/v1/*` routes. Every subsequent request is signed;
   the gateway never sees the local API token.
5. **Sync** is the existing read model + command inbox, scoped to the paired projects (D49/D52); there is no file or
   credential sync.

The only genuinely new pieces are: QR rendering, a fixed persisted gateway port + Host for the chosen network front, the
static mobile build served automatically, and the network front itself (an owner/IT decision, not code).

---

## 5. Gap list, ranked by user impact

Ranking is by what stops a brand-new user on a brand-new computer from reaching a working project with workers, then by
what stops a real phone on another network. For each: the gap, the evidence, and a proposed mission split. **Protected
modules** (runtime provisioning, promotion, service selection, supervisor/keeper/API lifecycle, credential store,
gateway auth, scope gate) go to the **principal**; **UI and read-only surfaces** go to **workers** (D102 write scopes).

| Rank | Gap | Evidence | Why it blocks a new user | Proposed split |
|---|---|---|---|---|
| **1** | **No bootstrap from the app; terminal is mandatory** (E1–E3). The launcher/`current.json` cannot exist without a terminal `snapshot`+`promote`, and every app action needs the launcher. | `main.rs:237-240`, `:304-311`, `:393-399`; `dcc.py:411-424`, `:518-536` | A non-technical owner cannot start at all | **Principal:** a bootstrap path that can create/promote a runtime without a pre-existing launcher (and an installer/portable package, needs owner authorization). **Worker:** the first-run wizard UI that drives it |
| **2** | **No bundled interpreter and no installer; Python/Git/pytest are assumed** | D1–D3; `README.md:27`; `pyproject.toml:6`; `dcc.py:380-402` | Nothing runs on a bare Windows install | **Principal:** packaging + runtime provisioning (owner-authorized installer). **Worker:** install/status screens |
| **3** | **D123 Settings screens not merged** (key form, keeper, start-at-sign-in); backend exists | `bridge.ts:12` lacks keeper/autostart; Rust has them `main.rs:251-258`, `:327-375`; D123 says delegated to R22 | Keys and services are terminal-only in the UI | **Worker (UI):** Settings keys form + keeper/autostart controls (R22). **Principal:** any change to the credential store/lifecycle |
| **4** | **Real-phone network path blocked**; no tunnel, fixed port or Host persisted; no QR; app not served by default | §4.2; `gateway.py:1034`, `:826-829`; `dcc.py:905-908`; no QR dep | The phone cannot reach or pair across networks | **Principal:** network-front integration contract, persisted gateway port/host, `dcc remote doctor` (network-comparison §6). **Worker:** QR + "Pair a phone" dialog UI |
| **5** | **Discovery coverage / link is read-only**; no per-tool install/verify; Kilo/Claude sign-in status unmeasured | B1–B3; `host.py:258-306` (only codex/antigravity); Connections is read-only | Tools installed in unlisted places are invisible; sign-in problems surface late | **Worker:** "link a tool" UI + `discovery` owner entries + a Kilo/Claude status probe call. **Principal:** discovery rule semantics if changed |
| **6** | **Dedicated runtime is optional; services may run on the Store Python** | D1; `dcc.py:449-456`; D86/D99 | Fragile first start; D114 already bit the guard | **Principal:** make "service runtime selected" a first-run gate (refuse until chosen or current is explicit) |
| **7** | **Fixed local-model ports** (Ollama/llama.cpp not discovered) | C1; `localroute.py:24-29` | Local workers wait/fail if the port moved | **Worker:** discover live ports (as LM Studio does) + Settings override |
| **8** | **`probe` is Kilo/Claude-only; host profile is the real source** | B2; `dcc.py:110-117` | Misleading "probe" in docs/UI | **Worker:** make `probe` a view over `host.discover` |
| **9** | **Mobile installability assets thin** (32×32 icon only; no service worker) | `manifest.webmanifest`; `mobile.html:8-11` | "Add to Home Screen" may be degraded | **Worker:** icons + manifest/SW (no protected logic) |

**Cross-cutting rule for the split:** the first-run wizard's *decisions* (which runtime, promotion, service selection)
are owner/protected; the wizard's *presentation and navigation* are UI work. That keeps D17 (no recursive
orchestration), D21 (principal never promotes), and D102 (scope gate) intact.

---

## 6. Verification, limitations and open questions

### 6.1 What was verified here

- Every `file:line` citation above was read in this worktree in this session. The audit changed no code.
- The three load-bearing facts were re-checked by reading the code paths end to end:

  1. the app reads `endpoint.json` and needs `bin/launcher.json` (E1–E3);
  2. the launcher needs `runtime/current.json` (E1) and `api start` goes through the launcher (E2);
  3. discovery is `%VAR%`-relative with per-editor folders including Trae, and only Codex/Antigravity have measured
     sign-in status (`host.py:258-306`).

- The check named by the task is run separately (see `reports/R23A.md`).

### 6.2 Limitations

- **Read-only / no execution.** Nothing was installed, started, signed in, paired or promoted. Statements about a
  *fresh Windows computer* (missing folders, PWA secure-context rules, installer behaviour) are **inferred**, not
  observed.
- **No real phone / no network.** Section 4's network properties are taken from the cited research documents and the
  code; no device was paired and no tunnel was tested.
- **One privacy-guard refusal.** A scan that would have enumerated a `Users` folder was refused by the guard and was not
  retried or worked around; the "no absolute user path in product code" conclusion rests on the earlier targeted grep
  (which returned only the example placeholder) and the code structure, not on a recursive scan.
- **Version drift.** Harness versions cited in other docs (Kilo 7.8.40, Claude Code 2.1.336, `agy` 1.5.25) are the
  documented references; this audit did not run `--version` on anything.

### 6.3 Open questions (owner decisions, not implementation tasks)

1. **Install channel:** bundled installer, portable package, or "the app bootstraps the runtime"? Each changes the
   first-run order and may need owner authorization (D11/D43 forbid elevation and require consent for installers).
2. **Network front:** Tailscale Personal (recommended) vs userspace `tailscaled` (policy-gated) vs accept no remote
   access on the managed box. This is an owner+IT decision (D59 §4; network-comparison §5).
3. **Non-commercial use:** whether the owner's use qualifies for the Tailscale Personal plan (network-comparison §5).
4. **Mobile distribution:** PWA served from each host origin (today) vs a store app; the PWA path keeps per-host keys
   and no relay (D59 §5).
