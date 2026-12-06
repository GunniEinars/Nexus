# Security evidence record (SEC; D72)

Separate from docs/operations/EVIDENCE.md. Every entry distinguishes **unit/integration evidence** (NEXUS's own
checks behave) from **OS or end-to-end evidence** (a boundary holds against the threat).

## 2026-12-05 — batch 1 (D72-a, b, e, f, g, h, i)

- **Unit/integration:** `tests/test_security_d72.py`, 15 passed:
  - state config cannot grant owner-authority keys;
  - agent CLI refused for approve, set_model, set_capacity and new_principal_session, while the owner CLI works;
  - an agent-issued `approve plan:` is rejected at the executor and the hold stays;
  - dispatch denies unauthorized providers and allows the authorized ones;
  - 8 malformed or non-loopback endpoints are refused and 3 legitimate forms accepted;
  - the gateway answers a negative Content-Length with 413 and a malformed one with 400, before reading;
  - `dcc remote` administration is refused inside agents, while the owner's status works.
- **OS / end-to-end:** none yet. The agent-facing checks are **cooperative**: an agent can clear `ADCC_ROLE`, read the
  API token (N1) or write `<state>` (G1). Boundary evidence is expected from track T1.

## 2026-12-05 — batch 2 (G3 detection, G4 environment, G13 atomic host identity, G15 probes)

- **Unit/integration:** `tests/test_security_d72.py`, 18 passed in total. New in this batch:
  - the worker environment allowlist: Claude, Anthropic and GitHub tokens are dropped; the DeepSeek key is passed only
    on the deepseek route; a local worker gets no cloud key; the owner's allowlist works;
  - an out-of-scope edit is detected and blocks MERGED; an agent cannot accept it; after the owner's acceptance the
    merge works;
  - 8 concurrent first host-key creations produce one key.
- **The concurrency test found a real Windows race.** An access-denied error during lock creation, and sharing
  violations during read/replace, could surface as `PermissionError`. Fixed, then 10/10 repeated runs passed.
- **OS / end-to-end:** none. The environment allowlist is enforced by the supervisor, but a worker can still read
  credential files on disk under the same identity (T1). Scope checking is detection, not prevention.

## 2026-12-05 — deployment and real-worker compatibility (runtime `21bc6260ef87`)

- **Runtime:** `21bc6260ef87` (D72 batches 1–2 plus W6) promoted (427 passed during promotion). dcc-auto and
  nexus-r6-units supervisors and the API restarted on it.
- **Real Kilo/DeepSeek worker** (nexus-r6-units R6-PRES, write scope `units/pressure.py`, `tests/test_pressure.py`):
  WORKER_DONE, exit 0, **no scope violation**, 66 environment variable names withheld (names only recorded). The
  allowlist is compatible with the real harness and the scope check passes for in-scope work.

## 2026-12-05 — T1 isolation research (experiments; research/windows-agent-isolation.md)

- [EXP] A standard user can start children at Low integrity. Children of Low stay Low.
- [EXP] The owner can label their own folder Medium NWNR (setting High fails, error 1299). A Low child is denied read,
  list, create, modify, rename, delete and ACL changes there; the Medium parent keeps full access.
- [EXP] DPAPI unprotect works from Low and AppContainer → register N2 corrected.
- [EXP] AppContainer launch works without admin, but Node/Bun child spawns hang. A write-restricted token breaks
  Node/Bun spawning (EPERM).
- [EXP] At Low: git (mingw), node, bun, Store Python, PowerShell and `claude --version` work. **Git Bash fails.** Kilo
  fails until its state folders are redirected.
- These are isolated experiments, not yet a NEXUS-integrated boundary. The prototype is next.

## 2026-12-05 — Mode 1 blocker experiments (research/mode1-blockers.md) and independent re-check

- **Stub only.** Claude Code and Kilo tool loops were driven by a mock API on 127.0.0.1 with dummy keys. **No real
  provider run.**
- [EXP] **Root cause of the Git Bash failure** (msys2-runtime source `mm/shared.cc`):
  - the runtime opens `\BaseNamedObjects\msys-2.0S5-<hash of the msys-2.0.dll path>` with create access;
  - the owner's Medium msys processes already hold that directory with a Medium label, so a Low process gets
    0xC0000022.
- [EXP] **A complete private Git for Windows copy** runs at Low: bash, coreutils, git commit and hooks work, and
  profile writes are denied. A partial copy leaks back to the owner's `sh.exe` through git hooks.
- [EXP] **N5, msys namespace squat by Low.** The Medium guard (pre-create and hold) denies the squat, and the owner's
  bash still runs.
- [EXP] **Claude Code at Low:**
  - starts with `CLAUDE_CONFIG_DIR` and TEMP redirected;
  - the PowerShell tool and the Bash tool (agent Git copy) both run at Low against the mock.
- [EXP] **Kilo at Low,** with the XDG, HOME and TEMP environment of §C.3: a full tool loop against the mock, with all
  files written inside the agent folder.
- [EXP] **A Low process opened another Low process** and read its environment. The same against a Medium process was
  denied.
- **Independent re-check by the principal** (`scratchpad/lowtest/verify_blockers.py`):
  - the original bash at Low: 0xC0000022 (reproduced);
  - a `usr\bin`+`etc` copy at Low: `BASH_OK`, Low-folder write succeeded, profile write `Permission denied`;
  - `OpenProcess(VM_READ|QUERY)` from Low: Low target OPEN, Medium target DENIED (error 5).

## 2026-12-05 — mode1-preview implemented and qualified with a real worker (D74)

- Code:
  - `lowil` msys guard (N5): key formula verified against the runtime's own name. Tests: squat denied, Medium join
    still works, fail-closed on a pre-existing Low squat.
  - `safeint`: Low `upload-pack`, object inspection, hardened merge. A planted fsmonitor payload did not run;
    positive control: it runs under plain `git status`.
  - `mode1-preview` in the supervisor: per-agent Low clone, owned job, C.3 environment, per-agent Kilo config,
    untrusted done file, safe-integration return path.
  - Commits `1300c14`, `f4ccb12`, `e71097d`, `01bbe8d`.
- Adversarial tests (stub worker at Low, proven by its own token report `Low Mandatory Level`):
  - writes to the trusted worktree and to supervisor state are denied;
  - out-of-scope work is quarantined and blocks MERGED;
  - an unknown profile is refused;
  - the profile cannot be set from state config;
  - 8 parallel stress runs of the suite pass.
- Real worker (EVIDENCE.md, mode1-preview section):
  - Kilo/DeepSeek at Low completed a synthetic task;
  - live token check: Kilo and its shell at Low;
  - integrated without violation; tests independently re-run at Low.
- **Not yet Mode 1:**
  - the principal runs at Medium;
  - `~\.dcc` is not labelled, so a Low worker can read the state and the API token;
  - no broker;
  - provider credentials in the agent environment are readable by other Low processes.

## 2026-12-05 20:33 UTC — supervisor-state labels applied to the LIVE data root (D75)

- **Preconditions:**
  - procedure qualified on scratch roots (`tests/test_statelabels.py`, 4 tests, both paths);
  - full suite 491 passed at `c7e0c6a`;
  - rollback tested.
- **Apply:** `dcc security labels apply --yes` labelled 17 paths: `api`, `remote`, `host.json`, `config.json`,
  `slots`, and the state folder and `command_center.json` of each of the 5 projects. The manifest is
  `~\.dcc\.nexus-labels.json`. Deep files carry the inherited label (for example `dcc-auto/state/dcc.sqlite3`
  `S:AI(ML;ID;NWNR;;;ME)`), and `work/` stays unlabelled.
- **Verify:** `dcc security labels verify`: a Low-integrity probe was **denied on all 22 targets**; exposed: none.
- **Owner path unaffected:**
  - the dcc-auto and nexus-r6-units supervisors kept ticking (20:34:44 / 20:34:40);
  - API: unauthenticated request 401; authenticated request from a Medium process 200;
  - no process was restarted.
- **Recovery:** `dcc security labels rollback --yes`.
- **Meaning:** Low-integrity processes on this host can no longer read the API token, key blobs, owner
  configuration or project state. **Medium processes (every Mode 0 agent, and the principal) are unaffected.** N1 is
  closed against Low agents only.

## 2026-12-05 21:08–21:40 UTC — real Low worker with labelled state and broker (Q3); finding N6

- **Q3** (nexus-m1-qual, runtime `a67831f97f9a`: D75 labels on the scratch project's state, D76 broker, Python
  shims):
  - WORKER_DONE, exit 0, session `ses_db7f62e5affembXfnRltxWheco`;
  - commit `84d9f52` (calc.py, test_calc.py, reports/Q3.md) integrated through safe integration, no violation;
  - the worker reported pytest 9 passed.
- **Broker audit: 14 refusals, "client is not in this run's job".** Root cause found by experiment: Store-Python
  programs started from a normal process in a job land in the package's job (the "ps/cmd → python" chains refused;
  direct child and PowerShell client served).
- **N6 (Mode 0 too):** a Medium `cmd → Store Python` grandchild was outside the owned job, and `TerminateJobObject`
  left it alive. Fixed by the escaped-descendant sweep (D77, tests).
- The broker client for agents is now PowerShell (`broker.ps1`), served from inside the job.

## Real Low worker using the capability broker (Q4; D76/D77), 2026-12-05 21:28–21:30 UTC — PASS

- **Setup:** nexus-m1-qual on runtime `143a27923e32` (496 passed during promotion): mode1-preview, D75 labels on
  this project's state, D76 broker, D77 PowerShell client, Python shims. Kilo 7.8.40 with `deepseek/deepseek-flash`.
  Synthetic task: add `variance`.
- **Result:**
  - Dispatched 21:28:25, WORKER_DONE 21:29:34, exit 0, owned job, session `ses_db7e43dcdffegU9QGFv45cTaJ9`.
  - Commit `ba4835f` (calc.py +8, test_calc.py +15/−1, reports/Q4.md) went through safe integration with no scope
    violation.
- **Broker audit:** `heavy_acquire` served, `heavy_release` served, `report` served. **No refusals.** The worker's
  note reached the run record: "Q4 variance: python -m pytest -q => 9 passed in 0.02s (exit 0), heavy lane acquired
  and released."
- Compared with Q3 (D77): the same task family with the Python client was refused 14 times. This confirms the
  PowerShell client path in a real run.

## 2026-12-05 22:10 UTC — agent Git for Windows copy provisioned and qualified (D79)

- **Source:** `C:\Users\goe\AppData\Local\Programs\Git`, `git version 2.52.0.windows.1`, 411 MB in 9,325
  files.
  - Authenticode `Valid` for `cmd\git.exe`, `mingw64\bin\git.exe`, `usr\bin\bash.exe` and `git-bash.exe`. Signer
    `CN=Johannes Schindelin, O=Johannes Schindelin, S=Nordrhein-Westfalen, C=DE`.
  - `usr\bin\msys-2.0.dll` is NotSigned upstream.
  - `LICENSE.txt` is GPLv2.
- **Provision:** `dcc security agent-git provision` produced `~\.nexus-tools\git\2.52.0.windows.1`: 9,325 files,
  byte-identical to the source manifest, in 492 s.
- **Verify:** full verify ok (9,325 files), label `S:AI(ML;OICI;NW;;;ME)`.
- **At Low,** with the owner's namespace guarded: bash 5.2.37 from the copy ran `git init`, a pre-commit hook
  (`HOOK_OK`) and a commit (`COMMIT_OK`). Writing `usr\bin\sh.exe` in the copy was `Permission denied`; the copy
  still verified afterwards.
- **Unit tests:** `tests/test_agentgit.py` (4) cover the copy being identical and reused, Low reading but not
  writing, tamper detection (modified and unexpected files), and prune removing only other copies.

## 2026-12-05 — N6 ownership improvements qualified (D80)

- `tests/test_ownedjob_escape.py` (6 tests): escaped grandchild ended; exited-launcher orphan found by pinning and
  ended; members pinned from notifications; normal termination unchanged; supervisor cancellation ends an escaped
  orphan in `mode0` and `restricted-workers` (two consecutive runs both green); bystanders untouched in every test.
- Debug trace of the Mode 0 chain (packaged worker → escaped `cmd` → short-lived alias process → Store Python
  orphan): with the intermediate observable, every link was pinned as an escapee and the orphan was terminated. With a
  sub-second unobserved intermediate the orphan's parent is unknown, which is the documented residual.

## 2026-12-05 — runtime service independence (SD7), qualified by simulation

- `tests/test_service_independence.py`: a simulated session host (a Job Object with KILL_ON_JOB_CLOSE and
  BREAKAWAY_OK) runs a "session shell" that starts a service exactly as NEXUS starts supervisors and runners
  (`orch.spawn_detached`). Closing the job kills the session, **and the service survives.**
  - Negative control (KILL_ON_JOB_CLOSE without BREAKAWAY_OK): the service dies with the session.
- **Live observations:** the supervisors (pids 32340 and 28136) and the API launcher (26916) have exited parents. The
  API was started with CREATE_BREAKAWAY_FROM_JOB and the breakaway succeeded, so this development session's job
  permits breakaway. Every Store-Python process is in its package's job (N6), so "in a job" alone does not mean
  session-bound.
- **Not yet observed:** survival across an actual end of the development session. The application-owned start (the
  desktop starting and restarting the API with breakaway, T8B) is awaiting integration. Supervisors do not start at
  logon, because autostart would need a registry or Task Scheduler change that is not authorized.

## 2026-12-06 — dedicated CPython 3.14.10 runtime: provenance verified, provisioned, qualified (D83)

- **Downloads (python.org):** `python-3.14.10-amd64.zip` (32,987,388 bytes, SHA-256 `cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091`),
  `.spdx.json`, `windows-3.14.10.json` (`47eb0a77a09048a88fae77428122c9190eff664dc14572152b249992bf9bd680`) with `.sigstore`, `.crt` and `.sig`, and
  `index-windows.json` with `.cat`. 3.14.10 is the newest 3.14 release in the directory listing.
- The release page lists the manifest's SHA-256 exactly.
- **Sigstore:** {"identity": "hugo@python.org", "issuer": "https://github.com/login/oauth", "integrated_time": "2026-10-26T04:27:56+00:00", "fulcio": "https://fulcio.sigstore.dev", "log_index": 3479236403, "tree_size": 3357332475, "rekor": "https://rekor.sigstore.dev"}.
  - Negative controls refused: a tampered artifact, the wrong identity, and a forged checkpoint.
- `index-windows.json.cat`: Authenticode **Valid**, `CN=Python Software Foundation`, issued by Microsoft ID Verified
  CS AOC CA 03.
- **Binaries:** {'Valid CN=Python Software Foundation': 37, 'Valid CN=Microsoft Windows': 2, 'NotSigned': 6}.
- **Test dependencies (PyPI, SHA-256 equal to PyPI's published digests):** pytest 9.1.1 `37a86b45efb9a47a…`; pluggy 1.6.0 `e920276dd6813095…`; iniconfig 2.3.1 `9121e2c1fdb35523…`; packaging 25.0 `29572ef2b1f17581…`; pygments 2.21.0 `2363c69b61c4a97c…`; colorama 0.4.6 `4f1d9991f5acc0ca…`.
- **Job membership (the N6 reproduction):** dedicated runtime 16 of 16 runs in our job and terminated with it
  (Medium and Low × cmd, start /b, PowerShell, nested). Store Python: all escaped and survived.
- The full suite on 3.14.10 gave 549 of 550 (the expected behaviour change).
