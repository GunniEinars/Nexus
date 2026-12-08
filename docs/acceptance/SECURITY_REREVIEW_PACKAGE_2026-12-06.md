# NEXUS security and architecture re-review package (2026-12-06)

Prepared by the NEXUS principal engineer for **independent** re-review. It answers owner mandates SEC §11, SECDEC §8
and PYRT §4.

- The original review package, `docs/acceptance/SECURITY_ARCHITECTURE_REVIEW_PACKAGE.md`, is preserved unchanged.
- No production-security claim is made before an independent review.

Repository state at preparation:
- branch `main`, local commits only (never pushed);
- runtime promoted during preparation: `4660b4334bc1`, with later commits pending deployment;
- pytest 558 passing (the full suite at the D84 commit was 556), vitest 616 (+1 skipped), `cargo check` and
  `cargo test` clean (D84; EVIDENCE 2026-12-06).

## 1. How to read this package

**Security profiles (D78, THREAT_MODEL §6a):**

| Profile | Status |
|---|---|
| `mode0` | Trusted development, the default. Every agent control is cooperative |
| `restricted-workers` | Available and qualified with real workers. Workers run at Low integrity in their own clones, behind safe integration and the broker. **The principal is a trusted Medium-integrity component.** Its owner-only compliance is cooperative, and **N1 stays open against it.** This is **not** Mode 1 |
| `mode1` | Fully restricted, with the principal at Low. **Not available**; requesting it refuses dispatch |
| `mode2` | Separate identity or VM. **Not available**; it is the target for appropriately provisioned hosts |

**Classifications (owner mandate PYRT §4):**

| Class | Meaning |
|---|---|
| **Fully remediated** | The fix applies in every profile and has tests. Operational evidence is listed where it exists |
| **Restricted workers only** | Enforced against Low-integrity workers (`restricted-workers`). Still open or cooperative against Medium-integrity agents, including the principal and Mode 0 workers |
| **Partially mitigated** | Reduced, with a named residual |
| **Outstanding** | Not remediated |
| **Deferred to Mode 2** | Needs a separate identity, a VM or network control, beyond this workstation |
| **Accepted** | A documented, bounded residual, accepted for its context |

**Evidence sources:**
- Unit and adversarial tests: `tests/`.
- Operational evidence: `docs/operations/EVIDENCE.md` and `docs/security/EVIDENCE_SECURITY.md`.
- Decisions: `docs/DECISIONS.md` D72–D84.
- Research: `docs/security/research/`.

## 2. Findings

### 2.1 Original review findings (G1–G20)

| ID | Original finding | Classification | Remediation (decisions, commits) | Unit / adversarial tests | Operational evidence | Remaining limitations | Profiles |
|---|---|---|---|---|---|---|---|
| G1 | Agents can modify `<state>` (config, AUTH_HOLD, plan holds, verify records) | **Restricted workers only** | D72-a (owner-authority keys cannot be set from state config); D75 labels: state is unreadable and unwritable at Low (`c7e0c6a`, live `a0e4b3d`) | `test_statelabels.py` (4), `test_security_d72::test_state_config_cannot_grant…`, `test_mode1_preview::…cannot_write…` | Live Low probe denied 22/22 (EVIDENCE_SECURITY 2026-12-05 20:33) | Medium agents (the principal, Mode 0 workers) can still write state | restricted-workers |
| G2 | The CLI issuer and `dcc remote` are usable by agents | **Restricted workers only** | D72-b issuer checks and `refuse_inside_worker`; remote state labelled (D75); no broker verb for remote administration (D76) | `test_security_d72::test_dcc_remote_administration_is_refused_inside_agents`; broker owner-only refusal tests | Live labels | Environment-based refusal is cooperative for Medium agents (N3) | restricted-workers |
| G3 | Write scopes only order dispatch; nothing checks a worker's actual changes | **Restricted workers only** (preventive); detection in Mode 0 | D72-c detection blocks MERGED; restricted-workers: OS-enforced writes only in the agent clone, then safe integration with object inspection (D74, `safeint`) | `test_safeint.py` (12), `test_mode1_preview::test_out_of_scope…quarantined`, `test_security_d72::test_out_of_scope…` | Real Q2–Q6 integrated without violation | Mode 0 is detection after the run | restricted-workers (prevention), all (detection) |
| G4 | No OS sandbox for workers; full user filesystem and network; inherited environment | **Partially mitigated** (network part **deferred to Mode 2**) | Environment allowlist (D72); Low integrity, labels, per-agent folders (D74, D75) | `test_lowil.py`, `test_mode1_preview.py`, `test_security_d72::test_worker_environment_is_allowlisted…` | Live token checks: Kilo and its shell at Low (Q1) | Low processes can read unlabelled user files and reach the network and localhost. Agents are not isolated from each other | restricted-workers |
| G5 | Provider allow-list enforced only by `set_model`, not at dispatch | **Restricted workers only** (enforcement points fully implemented) | D72-e at dispatch; T3 rechecked in `launch()` on every attempt and at principal activation; bare Kilo models refused (`e53660d`) | `test_security_d72::test_t3_*`, `test_dispatch_denies…` | Real workers ran only on `deepseek/deepseek-flash` | Owner config is unwritable at Low but writable by Medium agents | all (checks); restricted-workers (config protection) |
| G6a | Gateway: negative or malformed Content-Length read unbounded | **Fully remediated** | D72-f | `test_security_d72::test_gateway_refuses_negative_or_malformed_content_length…` | — | — | all |
| G6b | Unauthenticated requests not rate-limited | **Fully remediated** | T6A (per-client bucket before any state or DPAPI work; behind Serve, the rightmost X-Forwarded-For from a loopback peer) | `test_gateway.py` | Mobile re-qualification 18/18 (EVIDENCE 2026-12-06 07:30) | — | all |
| G6c | Nonce cache lost on restart (replay window up to 60 s) | **Fully remediated** | T6A (persisted nonces; a corrupt history fails closed for one clock window) | `test_gateway.py` | Mobile re-qualification 18/18 | — | all |
| G6d | Emergency tier not exempt from the rate limit | **Fully remediated** | T6A (separate emergency budget; authentication unchanged) | `test_gateway.py` | Mobile re-qualification 18/18 | — | all |
| G6e | No expiring device sessions | **Fully remediated** | T8A (default 30 days; owner `device_days`; same undisclosed 401; lazy expiry for legacy devices); D84 CLI `renew` and `device-days` | `test_gateway.py` incl. `test_g6e_owner_controls…` | Mobile re-qualification 18/18 | — | all |
| G6f | Confirmation code derived from the pairing secret | **Fully remediated** | D84: HMAC(secret; device id, fresh nonce) at redeem; `start_pairing` reveals no code; `dcc remote pending` | `test_gateway::test_g6f_confirmation_code_is_bound…` and the whole pairing suite | Mobile re-qualification 18/18 | — | all |
| G6g | Audit log not integrity-protected | **Partially mitigated** | T8A hash-chained audit with `verify_audit()`; the audit file is unreadable and unwritable at Low (D75) | `test_gateway.py` (edits, deletions, reordering, legacy prefix) | — | Tail truncation and a complete rewrite by a same-identity writer are not detected (no external head anchor) | all |
| G6h | Pairing confirmation only in the CLI | **Fully remediated in code** (API, desktop UI and Tauri command; native visual check pending) | D84 API `GET /v1/remote/pending` and `POST /v1/remote/confirm`; desktop UI delegated (T9) | `test_api::test_g6h_desktop_lists_and_confirms…` | — | Desktop UI pending T9 integration | all |
| G7 | Unsigned 401s can un-pair the phone | **Fully remediated** | T6B (no automatic deletion; persisted `needsRepair`); T7A notice mounted | `client.test.ts`, `shared.test.tsx`, `main.test.tsx` | Mobile re-qualification 18/18 | — | all |
| G8 | Loopback validation by prefix | **Fully remediated** | D72-g parsed validation (Python and Rust) | `test_security_d72::test_local_endpoints_*` | Local routes qualified (D61/D65 evidence) | — | all |
| G9 | Verification timeout can hang when the job is not owned | **Fully remediated** | D72-h (`proc.kill` when not owned) | `test_security_d72::test_g9_verification_timeout…` (added 2026-12-06) | — | — | all |
| G10a | Local API: no rate limit or SSE cap | **Fully remediated** | T6C (8 streams, 60 commands per minute per host, after authentication) | `test_api.py` | — | All local token holders share the loopback bucket | all |
| G10b | API token in plaintext in `endpoint.json` | **Restricted workers only** (= N1) | D75 labels | `test_statelabels.py` | Live Low probe denied | Readable by Medium agents | restricted-workers |
| G10c | `compare_digest` TypeError on a non-ASCII Authorization header | **Fully remediated** | D72-i bytes comparison | `test_security_d72::test_g10c_non_ascii_authorization_is_a_clean_401` (added 2026-12-06) | — | — | all |
| G10d | 409 echoes exception text | **Fully remediated** | T6C (stable message plus error id) | `test_api.py` | — | — | all |
| G11 | Principal not in a Job Object; permission mode auto; Claude credential reachable | **Outstanding** (by owner decision; **deferred to Mode 1/Mode 2**) | Option B (SECDEC §1): the principal is a trusted Medium component. Its untrusted execution is routed to Low through the sandbox (D81, cooperative). Broker operations exist (D82) | `test_mode1_preview::test_principal_sandbox…`, `test_principal_broker.py` | — | The principal is unconfined and holds owner-equivalent access | — |
| G12 | Privacy guard is a denylist; the hook matcher omits Write | **Outstanding** | — (cooperative harness hook). For restricted workers, OS labels protect supervisor state regardless | — | — | A harness-level guard is not a boundary | — |
| G13 | Host key creation not atomic | **Fully remediated** | D72 batch 2 (lock, re-read, retry) | `test_security_d72::test_concurrent_first_host_key_creation…` | 10/10 concurrency runs | — | all |
| G14 | No adversarial tests; stub only | **Partially mitigated** | OS-level adversarial suites (`test_lowil`, `test_safeint`, `test_statelabels`, `test_broker`, `test_principal_broker`, `test_ownedjob_escape`, `test_service_independence`, `test_mode1_preview`, `test_agentgit`, `test_security_d72`); real-provider runs Q1–Q6 | listed | Q1–Q6, live labels | **Independent review still required** | all |
| G15a | `mobile_gallery` probe ends Edge with `Popen.terminate` | **Fully remediated** | D72 batch 2 (owned job) | — | — | — | all |
| G15b | `qualify_w3_capture` hardcodes a user path | **Fully remediated** | D72 batch 2 | — | — | — | all |
| G16 | DevTools port during qualification lets any local process attach | **Accepted** | Qualification-only use, bounded | — | — | Present while a qualification run is active | qualification |
| G17 | Host discovery executes discovered `.exe --version` | **Fully remediated** | D85: probes at Low in an owned job, minimal environment | `test_host::test_g17_version_probes_run_at_low_in_an_owned_job` | git and Kilo probed live at Low | — | all |
| G18 | Native PID tree uses parent ids; only the root is checked | **Fully remediated** | D85: creation-time validation of every child, root start checked | `tests/test_native_tree.py` (3) | — | — | all |
| G19 | No TODO markers | n/a (observation) | — | — | — | — | — |
| G20 | Supply-chain residuals (caret ranges, unpinned pytest) | **Partially mitigated** | Agent runtime: pytest and dependencies hash-pinned from PyPI (D83); agent Git copy verified (D79); CPython runtime verified by Sigstore (D83) | `test_agentgit.py` | EVIDENCE_SECURITY 2026-12-06 | audited 2026-12-06: npm 0 vulnerabilities, Cargo 1 informational advisory (chrono unmaintained, transitive); residuals: caret ranges behind the lockfile, unpinned development pytest, MSYS2 provenance | all |

### 2.2 New findings (N1–N6)

| ID | Finding | Classification | Remediation | Tests | Operational evidence | Remaining limitations | Profiles |
|---|---|---|---|---|---|---|---|
| N1 | **Critical.** The API token is readable by agents, and API commands are recorded as `desktop` | **Restricted workers only.** **Open against Medium agents** | D75 labels (live) | `test_statelabels.py` | Live Low probe denied 22/22 | The Medium principal and Mode 0 workers can read the token and act as the owner through the API | restricted-workers |
| N2 | DPAPI protects only against other users; a same-user agent can decrypt the device and host key blobs | **Restricted workers only** | Blob files labelled no-read-up (D75); DPAPI unprotect works from Low, so file read access is the protection (corrected finding) | `test_statelabels.py` | Live labels | Medium agents can read and decrypt them | restricted-workers |
| N3 | Agent refusals are based on the agent's environment | **Restricted workers only** | The broker binds the issuer to job membership plus Low integrity (D76) | `test_broker.py` | Q4 and Q6 broker audits | Environment-based refusals stay cooperative for Medium agents | restricted-workers |
| N4 | The principal can promote runtimes and control supervisors | **Outstanding** for the Medium principal; **restricted workers only** for workers | Runtime folders are not writable at Low (implicit no-write-up) | — | — | Option B principal | restricted-workers (workers) |
| N5 | A Low process can squat the msys2 namespace used by the owner's Medium Git Bash | **Restricted workers only** | Each Low runner holds the guard and fails closed (D74/D79 with `lowil`); agents use the protected agent Git copy | `test_lowil.py` (squat denied, legitimate join, fail-closed) | Real runs held the owner's namespace | Mode 0 hosts stay exposed to any other Low process on the machine | restricted-workers |
| N6 | Store-Python processes started from a worker's shell escape the owned job | **Partially mitigated** | D77/D80: notifications before execution, listener pinning, validated escapee tracking, handle-based termination. D83: the dedicated non-packaged runtime stays in the job | `test_ownedjob_escape.py` (6), `test_mode1_preview::test_adopted_runtime…` | Scratch qualification: dedicated runtime 16/16 in job; Store control 16/16 escaped. Real Q5/Q6 `escaped_alive_at_end` 0 | Escapes through other packaged apps (untested); unobserved sub-second non-member intermediates; hostile same-user escapes (WMI, Task Scheduler, COM, parent spoofing). **Jobs are lifecycle and cleanup, not containment** | all (pinning); with `agent_python` (runtime) |

## 3. Architecture summary for the reviewer

- **Untrusted execution** (restricted-workers):
  - Low token (`lowil.spawn_low`) inside an owned job;
  - per-agent Low clone and folders;
  - environment allowlist plus the C.3 redirections;
  - protected agent Git copy and dedicated Python runtime;
  - msys guard;
  - work returns only through `safeint`: Low `upload-pack`, object inspection, hardened merge;
  - verification commands and the principal sandbox run at Low (D81).
- **Protected state:** D75 targeted no-read-up/no-write-up labels with a manifest, a Low-probe verify and rollback.
- **Capability broker:** per-run pipe; caller authenticated by job membership (plus Low for workers); issuer bound
  to the run; closed verbs; owner-only kinds not configurable (D76/D82).
- **Remote access:** signed requests, host proof and host key, persisted replay protection, rate limits, device
  expiry, device-bound confirmation, hash-chained audit.
- **Honest boundaries:**
  - same-user Windows; the Medium principal is trusted;
  - no network isolation;
  - no cross-agent isolation;
  - provider credentials given to Low agents are readable by every Low process (SECDEC §4: no new key; brokered
    provider access is Mode 2 research).

## 4. What the independent reviewer is asked to do

1. Validate each classification above against the code and tests, and attempt to break the restricted-workers
   boundary as a Low worker:
   - state, token and key access;
   - trusted-worktree writes;
   - the broker issuer;
   - safe-integration bypass (hooks, filters, attributes, symlinks, submodules);
   - msys namespace;
   - job escape.
2. Review the gateway changes (T6, T8A, D84) and re-run the mobile qualification probe.
3. Review the provenance chains (D79 agent Git, D83 runtime incl. `sigstore_min`).
4. Confirm that no document presents `restricted-workers` as Mode 1.

## 5. Open items before production security claims

- N1, G1, G2, N4 and G11 against Medium agents. These need the principal at Low with brokered owner authority, or
  Mode 2.
- G12 outstanding.
- G6h desktop UI (T9).
- Real development-session-end survival (SD7).
- **The independent review itself.**

## Addendum 2026-12-08: cross-network mobile route (D126, D132, D133)

For the independent reviewer.
- **What to review:**
  - the threat-model rows in `docs/security/THREAT_MODEL.md` §7;
  - `src/command_center/tailnet.py`, the drift check: Serve only to the approved gateway port; Funnel, API-port
    forwards, TCP forwards, tailnet lock off and key expiry off all flagged; the mobile path disabled with an owner
    alert until `dcc remote tailnet-ack`;
  - the keeper's 5-minute check (`dcc.py keeper_run`);
  - the agent CLI refusals: `privacy_rules.TAILSCALE_CLI` with `content_free.guard`, the path-boundary plugin shell
    rule, `LOW_BASH_DENY` and `LEAN_BASH_DENY`;
  - the owner setup steps `docs/operations/TAILSCALE_OWNER_SETUP.md`, which include the Authenticode publisher check.
- **Questions:**
  - Is the 5-minute drift window acceptable, given same-user agents (mitigated by the CLI refusals and by Low workers)?
  - Should NEXUS refuse to enable the mobile path when tailnet lock cannot be confirmed (current: drift)?
  - Review question 26 (asymmetric device keys) before the route goes live.
- **Tests:** `tests/test_tailnet.py` and `tests/test_path_boundary.py::test_d133_agents_may_not_run_the_tailscale_cli`.
