# NEXUS threat model (permanent; owner mandate SEC §2; D72)

This is the authoritative statement of what NEXUS protects, against whom, and which boundaries are **genuinely
enforced** as opposed to **cooperative**. A cooperative boundary depends on a component behaving well, so it is no
defence against that component.

**Rule:** an AI agent is never trusted to enforce its own permission boundary. A control that the constrained
party can switch off, by editing a file, changing its environment, choosing another command or ignoring an
instruction, is recorded as cooperative.

## 1. Actors and their intended authority

| Actor | Intended authority | Trust |
|---|---|---|
| **Owner** | Everything: mandates, approvals, billing routes, security policy, remote access, devices | Trusted |
| **Desktop app** (Tauri/WebView) | The owner's interface: reads state, submits owner commands | Trusted as the owner's channel. Renders untrusted text as text only |
| **Mobile owner device** (paired PWA) | Owner commands within its tier (emergency / standard; restricted refused until passkey step-up) | Trusted only after pairing and confirmation; each request is signed |
| **Supervisor** (orch) | The single writer of authoritative state: dispatch, merge, evidence gate, plan holds, goal decisions | Trusted (the code is promoted through the test-gated runtime) |
| **Local API** | Read-only view, plus an owner-command inbox for the desktop | Trusted service; **its callers must prove owner authority** |
| **Gateway** | Remote channel for paired devices | Trusted service; callers are authenticated per device |
| **Principal** (Claude Code + model) | Plan, register tasks, review, request corrections, merge through the supervisor CLI, answer the owner | **Untrusted for authority.** It may misbehave (prompt injection, error). It acts only through supervisor capabilities |
| **Workers** (Kilo + model) | Change files in their task worktree within the write scope, run tests, commit, hand back | **Untrusted** |
| **Coding harnesses** (Claude Code, Kilo, future) | Execute agent tool calls | Untrusted beyond their sandbox (which today is none) |
| **Local model runtimes** (LM Studio, Ollama, llama.cpp) | Serve tokens on loopback | Untrusted output; trusted to stay on loopback only when the endpoint is validated |
| **Cloud providers** (Anthropic, DeepSeek) | Model inference on authorized routes | Untrusted output; billing exposure |
| **Project repositories** | Code under development | **Untrusted content.** READMEs, AGENTS files and code comments can carry prompt injection |
| **External tools** (git, shells, test runners) | Run inside a worker's task | Untrusted execution context |

## 2. Assets

- Owner authority: approvals, plan release, billing routes, security policy, remote pairing.
- Provider credentials and billing (the Claude subscription, the DeepSeek API key, any future routes).
- Authoritative state: `<data root>` config, `<state>/dcc.sqlite3`, `plan_holds.json`, `AUTH_HOLD`, verification
  records, the native registry, the audit log.
- Secrets: the API bearer token (`api/endpoint.json`), DPAPI device keys (`remote/state.json`), the host identity key
  (`host.json`).
- The owner's other repositories and personal files.
- Evidence integrity: EVIDENCE, DECISIONS and the store's event log.

## 3. Threats considered

1. **Misbehaving or prompt-injected agent**, through malicious repository text, a poisoned tool output or a model
   error. It tries to approve its own plan, raise its capabilities, change billing, alter verification commands,
   pair a device, read secrets, or modify other projects.
2. **Unauthorized command execution:** commands recorded as the owner but issued by an agent.
3. **Accidental privilege escalation** through configuration layering (state overrides).
4. **Exfiltration** of secrets or source through the network or a local route pointed at a remote host.
5. **Remote attacker** reaching the gateway: unauthenticated DoS, replay, a leaked pairing link.
6. **Local denial of service** against the API or gateway.

## 4. Boundary inventory: enforced vs cooperative (honest status 2026-12-05)

| Boundary | Mechanism today | Against an agent | Against a remote attacker |
|---|---|---|---|
| Owner authority vs agent | CLI issuer checks, `refuse_inside_worker`, OWNER_ONLY (environment-based); API token | **Cooperative.** An agent can read the API token (N1), clear its environment (N3) or edit state (G1) | n/a |
| Protected supervisor state | File locations; D72-a filter on state config | **Cooperative.** Same user, full write access (G1) | n/a |
| Worker filesystem scope | Worktree as working directory; write scope orders dispatch | **Cooperative** (G3/G4). Detection only, after the run, once D72-c lands | n/a |
| Secrets at rest | DPAPI (user scope) | **None** against a same-user agent (N2) | Protects against other users and copied disks |
| Provider routes | `allowed_worker_providers` at set_model and dispatch (D72-e); the agent's config is NEXUS-owned | **Enforced at dispatch** for supervisor-launched workers. A cooperative agent could still run other tools itself | n/a |
| Local-only inference | Parsed loopback validation (D72-g) | Enforced for NEXUS-launched routes, provided config is not agent-writable (G1) | n/a |
| Process termination | Owned Job Objects (D34) | Enforced: NEXUS terminates only what it owns | n/a |
| Remote access | Gateway off by default, pairing plus owner confirmation, HMAC device signatures, replay/clock/rate checks, host proof, ES256 host key | Agents can pair themselves (G2, cooperative fix) and read keys (N2) | **Enforced** per request (signatures), with gaps G6b–g |
| Plan approval | Supervisor holds tasks; owner `approve` | **Cooperative** until T1/T2 (an agent can forge approval through the API token or the store) | Restricted tier: refused remotely |

## 5. Same-user Windows limitations (why most boundaries are cooperative today)

- Every NEXUS process runs as the owner's account with the same medium-integrity token. File ACLs grant that account
  full access, so **an ACL cannot protect a file from another process of the same identity.**
- DPAPI user-scope keys are available to every process of that user, which can therefore decrypt every DPAPI blob.
- Environment variables, command lines and loopback ports are visible to or reachable by same-user processes.
- An enforceable boundary needs one of the following (research: docs/security/research/windows-agent-isolation.md):
  - a **reduced token**: low integrity with mandatory labels (no-write-up, optionally no-read-up), AppContainer, or a
    restricted token;
  - a **separate identity**: another account, or a VM/sandbox (these usually need administrator or IT).

## 6a. Security profiles as implemented (D78, owner mandate SECDEC)

| Profile | Name in config | Status on this host | What is enforced | What stays cooperative |
|---|---|---|---|---|
| Mode 0, trusted development | `mode0` (default) | Available | Owned jobs, provider check at dispatch, launch and activation, loopback validation; labelled state is unreadable to Low processes (D75) | Everything an agent does at Medium: every agent can act with owner authority |
| Restricted workers with a trusted Medium principal | `restricted-workers` (alias `mode1-preview`) | Available, qualified with real workers (Q2–Q4) | Workers at Low: they cannot read or write supervisor state, the token, keys or the trusted worktree. Their work returns only through safe integration. Their supervisor capabilities come only through the authenticated broker | **The principal** (Claude Code at Medium) remains a trusted component. It can read the API token and authoritative state, and its compliance with owner-only boundaries is cooperative. **N1 stays open against it.** Workers are not isolated from each other, and their provider credential is readable by every Low process |
| Mode 1, fully restricted | `mode1` | **Not available** (requesting it refuses dispatch) | Target: the principal at Low as well, owner authority only through the broker | — |
| Mode 2, hardened | `mode2` | **Not available** (requesting it refuses dispatch) | Target: a separate identity or VM, isolated and brokered credentials, network control | — |

A requested profile is never silently replaced by a weaker one: an unavailable or unknown profile refuses dispatch with
the reason.

## 6. Deployment security modes (target)

- **Mode 0, cooperative (today).** Owner-supervised development. Agents can, in principle, act with owner authority.
  Mitigations reduce accidents, not malice.
- **Mode 1, Low-integrity agents (feasible without admin; verified by experiment, research/windows-agent-isolation.md).**
  - The principal and all workers run at **Low integrity** (a duplicated, lowered token, no privilege needed) inside
    supervisor-owned Job Objects, with an environment allowlist.
  - `~\.dcc` is labelled **Medium no-write-up and no-read-up**. Low processes cannot read the API token, device and
    host key blobs, the state, the store or the audit log, and cannot write them. The supervisor (Medium) keeps full
    access [EXP].
  - Agents work in per-agent Low-labelled clones, TEMP and harness state folders. Integration is a supervisor
    `git fetch` with hooks and fsmonitor disabled. Owner-authority operations go through a brokered channel with
    issuers derived from authentication (T2).
  - **Does not protect:**
    - unlabelled data elsewhere in the profile (readable by Low);
    - network and localhost access;
    - agents from each other. They share the Low-writable folders and the agent msys namespace, and a Low process
      can read another Low process's memory and environment [EXP]. The provider credentials given to agents (the
      Claude credential and the DeepSeek key) are therefore readable by every agent. Use dedicated, revocable,
      spend-capped credentials;
    - per-agent harness configuration. It is Low-writable, so route enforcement stays at dispatch.
  - **Former blockers, resolved by design without weakening the boundary** (research/mode1-blockers.md, independently
    re-checked):
    - Git Bash runs at Low from an agent-only Git for Windows copy that never runs at Medium.
    - The supervisor must hold the owner's msys namespaces (N5).
    - Claude Code runs at Low with `CLAUDE_CONFIG_DIR` and TEMP redirected, using the PowerShell tool or the agent
      Git copy.
    - Kilo runs at Low with its XDG, HOME and TEMP folders redirected.
  - **Owner channel:** the capability broker (CAPABILITY_BROKER.md): per-run named pipes, with the caller authenticated
    by Job Object membership and a closed verb set.
  - **Still owed:** a bounded real Claude Code session and a real DeepSeek Kilo task at Low, plus supervisor
    integration.
- **Mode 2, separate identity or VM** (stronger; needs administrator/IT or another machine). Documented for capable
  hosts.

**Product gate (SEC §13):** owner authority, provider authorization, protected supervisor state and remote access
security are mandatory acceptance gates. No production-readiness claim is made while a Critical finding is open. A
security-sensitive capability may be implemented without being security-qualified, and is labelled so.

## 7. Cross-network mobile route: Tailscale Personal (D126, D132, D133; added 2026-12-08)

**New parties and paths.**
- Tailscale Inc. runs a closed-source coordination server and DERP relays.
- The owner's phone reaches the desktop through the tailnet. Tailscale Serve terminates TLS on the desktop and forwards
  to the loopback mobile gateway.

| Threat | Exposure | Control | Residual |
|---|---|---|---|
| Coordination server sees metadata | Device names, tailnet IPs, public keys, connection timing, endpoint IPs | Neutral machine names; only the owner's two devices | **Accepted** (owner, D132). Content is not visible: WireGuard end to end, and TLS terminated on the desktop. |
| Coordination server (or its compromise) adds a node | A rogue node could try to reach desktop:443 | **Tailnet lock** (owner-signed nodes), device approval, ACL owner → desktop:443 only | The NEXUS gateway still requires signed device requests, host proof and ES256 pinning (D52, D84). A rogue node without a paired device key gets refused requests. |
| DERP relay reads traffic | None: relays forward ciphertext | WireGuard | — |
| Public exposure through Funnel | Would publish the gateway to the internet | Funnel never enabled; no `funnel` nodeAttr; **NEXUS drift check** disables the mobile path and alerts (D133) | The policy file is checked by the owner, not by NEXUS (the CLI cannot read it). |
| Serve pointed at the local API or another port | Would expose the owner API (51800) or arbitrary services | Drift check: only `/` → the approved gateway port; API port and TCP forwards flagged | — |
| Same-user agent runs the tailscale CLI (enable Funnel, change Serve) | Agents run as the owner's user (Medium in mode0) | CLI refused by the path-boundary plugin, the privacy rules and the Kilo bash deny lists (D133); drift check within 5 minutes; mobile path disabled until the owner acknowledges | An obfuscated invocation can evade text rules (an in-process guard, D114). The drift check is the backstop. Low workers (D128 step 2) cannot reach the tailscaled service pipe at all. |
| Port mapping opens an inbound path on the router | UPnP, NAT-PMP or PCP | `TS_DISABLE_PORTMAPPER=true` (owner, at install) | Verified by the owner (`tailscale netcheck`), not by NEXUS. |
| Lost or stolen phone | Holds the device key and the tailnet membership | NEXUS device revoke + remove the device in the tailnet; key expiry on | Until revoked, the phone can use its owner verbs (restricted tier needs re-pairing; R5 passkey step-up is post-RC). |
| Provider terms | Free plan is "non-commercial use" | Owner confirmed a personal project (D132) | Re-decide if the use changes. |

**Correction (D140, owner H1DIR).**
- The tailscale CLI block is **defence in depth, not a boundary**. A same-user process can reach tailscaled's LocalAPI
  directly, run a renamed copy of the binary, or script the same calls.
- The **controlling mitigations** are the tailnet **ACL** (owner devices → desktop:443 only, no funnel nodeAttr, owner
  edits only) and the **NEXUS drift check**, which disables the mobile path with an owner alert.
- Without Tailscale installed, the drift check reports **"remote: not configured, local-only"**, the normal state.
