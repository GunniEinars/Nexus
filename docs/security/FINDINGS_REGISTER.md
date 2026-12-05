# NEXUS security findings register (owner mandate SEC; D72)

**Source of the original findings:** `docs/acceptance/SECURITY_ARCHITECTURE_REVIEW_PACKAGE.md`, committed in
`b9c4f9f`, which cites commit `7502668`. That package is preserved unchanged as the independent review record. This
register is the **principal's response**. Each finding was re-verified against the source at `8fc9c94` + the D72
working changes.

## Classification legend

- **Validation:** Confirmed / Partially confirmed / Incorrect / Already resolved / Further investigation.
- **Severity** (assuming the SEC threat model, docs/security/THREAT_MODEL.md, including a misbehaving or
  prompt-injected agent): **Critical** / High / Medium / Low.
- **Remediation status:** Open / In progress / Mitigated (not a boundary) / Resolved (with evidence).

## The root cause shared by most findings

NEXUS runs the supervisor, the API, the gateway, the principal and every worker **under the same Windows user and
the same unrestricted token**. Under that identity, file ACLs, "refuse inside a worker" checks (which read the
process's own environment variables) and agent instructions are all **cooperative**. A misbehaving agent can do
anything the user can, including:
- reading the API token;
- writing `<state>`;
- unprotecting DPAPI blobs;
- calling the CLIs with a cleaned environment.

A real boundary needs the agent processes to run with a **reduced token**: low integrity, AppContainer, a restricted
token, or a separate account. Owner-authority operations then go through a broker that holds the authority. This is
remediation track **T1**; research is under way. Until it lands, every agent-facing control below is classified
**Mitigated (not a boundary)** at best.

## Findings

| ID | Finding (short) | Validation | Severity | Components | Practical consequence | Remediation | Status |
|---|---|---|---|---|---|---|---|
| G1 | `<state>` (config.json, AUTH_HOLD, plan_holds.json, verify/*.json, native/*.json, dcc.sqlite3) is writable by the principal and workers | **Confirmed** | **Critical** | orch, store, commands | An agent can grant itself owner-authority settings: verification argv (executed by the supervisor), providers, advisor, auth route. It can also release holds, forge evidence or insert owner-issued rows | D72-a: state config.json can no longer set owner-authority keys (stops the cheapest path). **T1** (reduced-token agents) plus protected state outside agent reach is the real fix | Partly mitigated (D75 live): state is unreadable and unwritable at Low; mode1-preview workers cannot modify it. Still open for Medium agents |
| G2 | The CLI `cli` issuer and `dcc remote …` are usable by agents; `approve` does not check the issuer | **Confirmed** | **Critical** | orch CLI, commands, dcc | An agent approves its own plan, changes models or capacity, pairs a device and issues commands as `device:<id>` | D72-b: agent issuers (`principal`/`worker`), OWNER_ONLY kinds refused for agent issuers, `approve plan:` rejected for agent issuers, `dcc remote` admin refused inside agents. The **issuer comes from the agent's environment**, so these are cooperative until T1/T2 | Mitigated (not a boundary) |
| N1 (new) | **The local API token is in `<data root>/api/endpoint.json`, readable by every same-user process; any holder submits commands recorded as `desktop` (owner)** | **Confirmed (principal)** | **Critical** | api.py, Tauri, endpoint file | An agent can impersonate the owner for every command kind, bypassing all of G2's mitigations | **T2:** owner commands require owner-held authority the agents cannot read: a broker or token protected from reduced-token processes (T1), and an issuer bound to the authentication used rather than a constant | Partly mitigated (D75, live 2026-12-05): the token and state are unreadable to Low-integrity processes (Low probe denied, 22/22). Still open for Medium agents (Mode 0 workers, the principal) until the principal's authority goes through the broker or the principal runs at Low |
| N2 (new) | DPAPI (device keys, host identity key) protects only against other users; any same-user process can unprotect | **Confirmed; mechanism corrected by T1 experiment** | High | gateway, hostkey | An agent can sign as a paired device or as the host **if it can read the blob files**. DPAPI unprotect works from Low integrity and AppContainer [EXP, research/windows-agent-isolation.md], so the protection is file read access, not DPAPI | T1 Mode 1: `~\.dcc` labelled Medium no-write-up and no-read-up (NWNR); agents at Low integrity cannot read the blobs [EXP] | Open (T1) |
| N3 (new) | "refuse inside worker/principal" checks (`refuse_inside_worker`, the new OWNER_ONLY check) read `ADCC_TASK_ID`/`ADCC_ROLE`, which the agent controls | **Confirmed** | High | dcc.py, orch.py | Any refusal is bypassed with `env -u` / `set ADCC_ROLE=` | Kept as defence in depth, documented as cooperative; the real control is T1/T2 | Mitigated (not a boundary) |
| N4 (new) | The principal can call `dcc runtime snapshot/promote`, `dcc supervisor start/stop` and `dcc project …` once it clears its environment | **Confirmed** (consequence of N3) | High | dcc.py | It could promote a runtime built from code it modified (the promotion gate runs that code's own tests) | T1/T2; plus a promotion that requires owner confirmation of the commit (T5) | Open |
| N5 (new) | Low-integrity processes can create (squat) the msys2 object namespace of a Git for Windows installation before a Medium process does. A later Medium Git Bash then joins it and uses shared memory the Low process can write (mount, tty and pid tables) | **Confirmed by experiment** (scratch copy only; research/mode1-blockers.md A.4) | High in Mode 1 (it runs untrusted code at Low); exists for any Low process today | msys2 runtime `shared.cc`; `\BaseNamedObjects` allows Low subdirectories | Mode 1 control: before starting any Low agent the supervisor pre-creates and holds the owner's msys namespace directories at Medium, and fails closed if it cannot. Verified both ways (squat denied; owner's bash still runs). Agents use a separate agent-only Git copy that never runs at Medium | Mitigated in mode1-preview (each Low runner holds the guard and fails closed; `1300c14`, `e71097d`; held on the owner's real namespace in the real run). Mode 0 hosts remain exposed to any other Low process |
| N6 (new) | A Store-Python (packaged) program started from a worker's shell is not in the worker's owned job: termination left it running, and the broker refused it | **Confirmed by experiment and in a real run (Q3)** | Medium (D34 ownership; affects Mode 0 cancellation of test runs) | Windows packaged-app activation; ownedjob | D77: escaped-descendant sweep on terminate (parent walk plus creation-time checks), and a PowerShell broker client for agents. Limit: an escapee whose launching shell already exited is not found | Mitigated (D77, D80): handle pinning, notifications, validated escapee tracking; supervisor cancellation qualified in both profiles. Residual: an unobserved sub-second non-member intermediate; hostile same-user escapes. Jobs are lifecycle and cleanup, not containment |
| G3 | Write scopes only order dispatch; nothing checks a worker's diff against its scope | **Confirmed** | High | scope.py, orch | Out-of-scope edits reach review; only the principal's diff review can catch them | D72 batch 2: at hand-back the changed files (committed since base + uncommitted) are compared with `write_scope`; a violation is recorded and evented, blocks `orch set MERGED/ACCEPTED` and the goal evidence gate, and only the owner can accept it (`approve scope:<task>`; agent issuers rejected). Detection, not prevention; prevention needs T1 | Mitigated (detection) — D72 batch 2 |
| G4 | No OS sandbox for workers; full user filesystem/network; inherited environment; prompt on the command line | **Confirmed** | High | orch runworker, localroute | A prompt-injected worker can read or modify anything the user can, including other projects and credentials in the environment | D72 batch 2: worker environment allowlist; provider credentials only for the worker's own route (`DEEPSEEK_API_KEY` for deepseek); other harnesses' session tokens (e.g. `CLAUDE_CODE_MESSAGING_TOKEN`; the dcc launcher already strips parent-session variables, so this matters when a supervisor is started from an agent shell) never passed; dropped variable NAMES recorded in the run record. Prompt still on argv; OS sandbox: T1 | Partially mitigated — D72 batch 2 (env); OS sandbox open (T1) |
| G5 | Provider allow-list enforced only by `set_model`, not at dispatch; missing auth_route = unrestricted | **Confirmed** | High | orch dispatch, profiles | A per-task model on a billed route would run | D72-e: dispatch-time deny-by-default check of the worker provider against `allowed_worker_providers`, which cannot be set from state config (D72-a). T3 (`e53660d`): the route is rechecked in `launch()` on every attempt (first run, retry, correction); a bare Kilo model is refused (Kilo would pick its own possibly billed default); a Claude Code worker runs only Claude models; a provider-named model is checked whatever the harness; the principal model is checked at every activation (refused with AUTH_HOLD, never substituted). Still cooperative against an agent that edits owner config (G1) | Mitigated (dispatch/launch/activation); boundary depends on T1/T2 |
| G6a | Gateway: negative or malformed Content-Length reads unbounded before authentication | **Confirmed** | Medium | gateway.py | Pre-auth resource exhaustion (memory/CPU), even with remote access disabled | D72-f: 400 for malformed, 413 for negative or oversized | Resolved in code; test pending |
| G6b | Unauthenticated requests not rate-limited | Confirmed | Medium | gateway | Pre-auth DoS | T6 (mobile hardening) | Resolved in code with tests (T6A, DeepSeek worker; principal-reviewed): per-client bucket checked before any state or DPAPI work; behind Tailscale Serve keyed by the proxy-appended (rightmost) X-Forwarded-For entry, trusted only from a loopback peer |
| G6c | Nonce cache lost on restart (replay ≤ 60 s) | Confirmed | Medium | gateway | A captured request can be replayed right after a restart | T6: persist nonces, or refuse requests older than the gateway start time | Resolved in code with tests (T6A): accepted nonces persisted atomically next to state.json; a corrupt history fails closed for one clock window; revocation drops the device's nonces |
| G6d | Emergency tier not exempt from the rate limit | Confirmed | Low | gateway | The owner's emergency stop may be refused under the limit | T6: separate, small, authenticated budget for emergency commands (no unauthenticated path) | Resolved in code with tests (T6A): emergency-tier kinds use a separate per-device budget; authentication unchanged |
| G6e | No expiring device sessions (threat model I3) | Confirmed | Medium | gateway, client | A stolen device key stays valid until revocation | T6 | Open |
| G6f | Confirmation code derived from the pairing secret | **Partially confirmed** | Medium | gateway | A leaked QR lets the first redeemer obtain the code. Mitigated by the single-use secret and owner confirmation, but the code does not identify the device | T6: device-bound code (HMAC over the device id and a fresh device nonce) shown on both sides | Open |
| G6g | Audit log not integrity-protected | Confirmed | Low | gateway | A same-user writer can edit the history | T1 + a hash-chained audit | Open |
| G6h | Pairing confirmation only in the CLI | Confirmed | Low (UX) | gateway, desktop | — | Later (desktop confirm) | Open |
| G7 | Unsigned 401s can un-pair the phone (needs a valid TLS origin) | **Confirmed** | Low (availability) | mobile client | An attacker at the same origin can force re-pairing | T6: require a signed revocation notice, or never clear automatically (show "re-pair needed") | Resolved in code with tests (T6B): unsigned 401s never delete the credential; a persisted needsRepair flag and a Re-pair notice; only a verified signed response or a new pairing clears it. The on-load notice is mounted at app level (T7A, integrated) |
| G8 | Loopback validation by prefix (`localroute.base_url`, `main.rs` endpoint) | **Confirmed** | Medium (High with G1) | localroute.py, main.rs | "Local" inference or the desktop API URL could point to a remote host | D72-g: URL parsing — scheme http, host exactly 127.0.0.1/localhost/::1, no userinfo, explicit port, no path/query. Rust: exact `127.0.0.1:<digits>`. Remaining: an audit of the other URL uses (T4) | Resolved in code; tests pending |
| G9 | Verification timeout can hang when the job is not owned | **Confirmed** | Medium | orch runverify | The supervisor's verification runner could block forever | D72-h: when the job is not owned, kill our own child; bounded wait | Resolved in code; test pending |
| G10a | Local API: no rate limit or SSE cap | Confirmed | Low | api.py | Local DoS | T6 | Resolved in code with tests (T6C): at most 8 concurrent SSE streams (slot released on disconnect) and 60 POST /commands per client host per minute, both after authentication. Local token holders share the loopback bucket (Mode 1 removes agent token access) |
| G10b | API token plaintext in endpoint.json | Confirmed | **Critical** (see N1) | api | See N1 | T2 | Open |
| G10c | `compare_digest` TypeError on non-ASCII Authorization | **Confirmed** | Low | api.py | A dropped connection (not a bypass) | D72-i: compare bytes | Resolved in code; test pending |
| G10d | 409 echoes exception text | Confirmed | Low | api | Minor information exposure to a token holder | T4 | Resolved in code with tests (T6C): 409 bodies carry a stable message and an error id; detail logged server-side |
| G11 | Principal not in a Job Object; permission-mode auto; Claude hook not verified active | **Confirmed** | High | orch principal launch | A misbehaving principal cannot be stopped by process ownership; its guard may not be loaded | T1 (the principal in an owned job); T5 (verify hook presence before activation, the way Kilo's guard evidence works) | Open |
| G12 | Privacy guard is a denylist; the hook matcher omits Write/Edit/WebFetch/MCP | Confirmed | Medium | privacy/ | Confidentiality guard bypassable | T1 (filesystem isolation is the real control); extend the matcher | Open |
| G13 | Host key creation not atomic | **Confirmed** | Low | hostkey, host | Two keys on concurrent first pairing | D72 batch 2: `host_lock` (O_EXCL lock file, stale-lock recovery, access-denied treated as busy), re-read inside the lock, unique temp names, sharing-violation retries on read/replace (a real race was found by the new concurrency test and fixed) | Resolved in code — D72 batch 2 |
| G14 | No adversarial tests; stub-only | Confirmed | High (process) | tests | Controls unproven against misuse | T7: adversarial regression suite (a principal, worker, CLI, API, mobile and alternative-path attempt for each owner-only action) | In progress |
| G15a | mobile_gallery probe ends Edge with Popen.terminate (not the job mechanism) | **Confirmed** | Low | probe | Policy deviation; Edge children not covered | Edge launched in an owned Job Object and terminated through it | Resolved — D72 batch 2 |
| G15b | qualify_w3_capture hardcodes a user path | **Confirmed** | Low | probe | Portability | no workstation path in any probe (also fixed in kilo_acp_cancel_probe.py and kilo_timeout_probe.py: Kilo path now discovered) | Resolved — D72 batch 2 |
| G16 | DevTools port during qualification lets any local process drive Tauri IPC | Confirmed | Medium (qualification only) | native.py | A same-user process could submit commands through the app while a probe runs | Accepted for qualification; document; never in normal runs (the `--cdp` flag is probe-only) | Accepted |
| G17 | Host discovery executes discovered `.exe --version` | Confirmed | Low | host.py | A planted exe in a discovered folder runs on Rediscover | T4: only run `--version` for known publisher paths, or skip version probing for user-writable PATH entries | Open |
| G18 | Native PID tree uses parent ids; only the root checked for reuse | Confirmed | Low | native, capture | A theoretical capture of a reused-PID window of the right class | T4 | Open |
| G19 | No TODO markers | Informational | — | — | — | — | — |
| G20 | Supply-chain residuals (caret ranges, unpinned pytest, no SBOM/audit) | Confirmed | Low | build | Reproducibility | T8: record `npm audit`/`cargo audit`, pin pytest | Open |

## Remediation tracks

- **T1 Reduced-token agents (the boundary).** Run the principal and workers with a token that cannot write (and,
  where needed, cannot read) protected state. Candidates: low integrity with mandatory labels (`NO_WRITE_UP`,
  optionally `NO_READ_UP`) on protected files, AppContainer, restricted tokens; feasibility without administrator
  rights on this workstation, harness compatibility (Claude Code, Kilo, git, node, python). Research → prototype →
  adversarial qualification. Deployment security modes for what this workstation cannot provide.
- **T2 Owner authority and command authorization.** An actor model with capabilities; owner-only commands need
  authority that agents cannot obtain; the issuer derived from the authenticated channel; enforcement at the
  supervisor's execution boundary.
- **T3 Provider authorization everywhere.** Dispatch, activation, resume, retry, alternate harnesses, local routes;
  deny by default.
- **T4 Endpoint and input validation audit.** All URL, path and size checks in Python, Rust and TypeScript.
- **T5 Integrity of promotion and agent guards.** Owner confirmation for promotions; verified hook presence.
- **T6 Mobile and gateway hardening.** G6b–g, G7, G10a.
- **T7 Adversarial regression and operational qualification.**
- **T8 Supply chain records.**

Each track records its decisions in DECISIONS.md and its evidence in docs/security/EVIDENCE_SECURITY.md.
