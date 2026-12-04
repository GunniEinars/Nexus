# NEXUS remote control — threat model (STRIDE)

Research date **2026-12-04**. Scope: the architecture recommended in `docs/research/mobile/architecture-options.md`
(PWA → Tailscale Serve → loopback NEXUS remote gateway → local API v1 → owner-command inbox → supervisor). Baseline
code inspected at commit **`46105105be51b2711fe67a1f0f9bef4931c5db02`**. Required by mandate B9 ("Establish a documented
threat model before enabling remote commands"). Labels as in the companion document: **[verified-source]**,
**[verified-docs]**, **[claim]**, **[inferred]**. Everything in "Mitigation" is a design requirement, not an
implemented control, unless marked [verified-source].

---

## 1. Assets

| ID | Asset | Why it matters |
|---|---|---|
| A1 | Ability to issue owner commands (missions, approvals, cancel, stop) | Directs autonomous agents that write code and spend provider budget |
| A2 | Emergency stop / pause availability | The owner's safety brake (B9) |
| A3 | Source code, diffs, task specs, principal conversation text, screenshots | Confidential employer/project information |
| A4 | Provider credentials, API bearer tokens, VAPID private key, device secrets | Direct impersonation or billing |
| A5 | Approval authority for billed routes (D14), security and project-boundary changes | Expenditure and permission escalation |
| A6 | Integrity of the authoritative state (SQLite store, inbox, audit) | Basis for "no duplicate execution" and evidence |
| A7 | The workstation itself (shell, filesystem, other applications) | Must never become reachable (B9 "no unrestricted shell", "no unauthorized workstation access") |
| A8 | Notification content on the phone's lock screen | Shoulder-surfing, shared/seized phones |

## 2. Actors

| Actor | Capability assumed |
|---|---|
| Owner (legitimate) | Has the paired phone, the desktop, tailnet login; can be in a hurry (emergency) |
| Phone thief / finder | Physical possession, possibly unlocked or with known PIN |
| Another tailnet member or compromised tailnet node | Network reach to the workstation's tailnet address and Serve port |
| Malicious website opened on the phone or desktop | Can make the browser send cross-origin requests (CSRF), attempt DNS rebinding |
| Push service operator (Apple/Google) or network observer | Sees push metadata, TLS metadata |
| Compromised agent/worker or prompt-injected principal | Writes content that the owner later views (diffs, conversation, screenshots); local process on the workstation |
| Other local user/process on the workstation | Can connect to 127.0.0.1 ports; may read files under the user's profile if same user |
| Tailscale control plane / Let's Encrypt / CT logs | Key distribution trust; public machine name |

## 3. Trust boundaries

```
[B1] phone OS + Home Screen web app storage (device key, session)       ← physical theft, malicious sites
   │  TLS over WireGuard (tailnet)                                       ← [B2] tailnet: other nodes, control plane
[B3] tailscaled on workstation (TLS termination, identity headers)
   │  127.0.0.1
[B4] NEXUS remote gateway (device auth, scopes, tiers, audit)           ← other local processes
   │  127.0.0.1 + gateway credential
[B5] local API v1 (validation, idempotent inbox)  [verified-source api.py]
   │  SQLite
[B6] supervisor (sole executor under state.lock) → workers/principal     [verified-source commands.py, D35]
Out-of-band: [B7] gateway → Web Push service → phone (encrypted payload, visible notification)
```

Principle: each boundary re-authenticates; nothing beyond B3 trusts the network position (B9 "private-network
membership alone is not sufficient").

---

## 4. STRIDE analysis

### S — Spoofing

| Threat | Mitigation | B9 item |
|---|---|---|
| S1 Another tailnet node/user calls the gateway | Tailnet grants restrict the workstation's Serve port to the owner's identity/devices [verified-docs KB 1324]; gateway requires a paired device credential per request; `Tailscale-User-Login` must match the configured owner login (secondary signal only; gateway listens on loopback so the header cannot be forged by direct callers [verified-docs KB 1312]). | app-level authn, device authorization, no unauthorized workstation access |
| S2 Pairing QR photographed/forwarded | 5-min TTL, single use, created only by an explicit desktop action; SAS code confirmed on the desktop before the device record becomes active; pairing attempts audited. | secure device pairing |
| S3 Local process on the workstation calls the gateway on 127.0.0.1 | Same device-signature requirement as remote callers (loopback is not trusted); gateway credential to the API stored with user-only ACL like `endpoint.json`. Residual: a same-user process can read that file (same as today's API token) [inferred]. | no credential exposure |
| S4 Forged identity headers | Backend on loopback only; headers ignored unless request arrived via Serve; never used as sole authority. | app-level authn |
| S5 Fake NEXUS page phishing the owner | PWA installed from the `*.ts.net` origin; device keys are origin-bound (WebCrypto/IndexedDB, WebAuthn RP ID); `ts.net` is a public suffix so other tailnets cannot share the site [verified-source PSL]. | — |

### T — Tampering

| Threat | Mitigation | B9 item |
|---|---|---|
| T1 Modify a command in transit | TLS inside WireGuard; per-request signature over method, path, body hash, timestamp, nonce. | encrypted transport, replay protection |
| T2 Remote client alters arbitrary state | Gateway route allow-list; command kinds tiered (architecture §6); API's `commands.validate` contract still applies [verified-source commands.py]; supervisor single-writer under `state.lock` [verified-source D35]. | protection against unauthorized commands |
| T3 Malicious attachment (image/file) alters workstation | Uploads to a per-project quarantine directory under the data root, size/count limits, allow-listed types by magic bytes, never executed, never written into a worktree by the gateway; principal receives a reference; privacy guard still applies to agent tool calls. | secure handling of attachments, project-scoped access |
| T4 Tampering with the audit trail | Append-only audit file + inbox rows in the project store with `issued_by=remote:<device>`; gateway has no delete route. Residual: same-user local processes can edit files [inferred]. | auditable remote actions |

### R — Repudiation

| Threat | Mitigation |
|---|---|
| R1 "I didn't send that mission" / unclear device of origin | Today every API POST is recorded `issued_by="desktop"` [verified-source `api.py:196`] — **must change** to carry the gateway-asserted device id; audit records device id, tier, step-up used, Tailscale login, client timestamp, server timestamp, result. |
| R2 Accepted vs executed confusion on mobile | Show the inbox state machine (`accepted → executing → succeeded|failed|rejected`), never "done" on 202 [verified-source D35/D36]. |

### I — Information disclosure

| Threat | Mitigation | B9/B8 item |
|---|---|---|
| I1 Lock-screen leakage | Payload contains only kind/severity/opaque refs; service worker displays generic text by default; details after unlock + app auth; per-device opt-in for previews; recommend iOS "Show Previews: When Unlocked". | B8 lock-screen exclusion |
| I2 Push service sees content | RFC 8291 payload encryption to the device's keys [verified-docs W3C Push API]; residual metadata (timing, size, endpoint) unavoidable — pad payloads to a fixed size [inferred]. | no confidential data in payloads |
| I3 Lost/stolen phone exposes code/diffs | Session ≤15 min; app re-lock after inactivity (optional WebAuthn/biometric unlock); no offline cache of diffs/conversation beyond the open view (service worker caches the app shell only); revoke from desktop/CLI. | expiring sessions, device revocation |
| I4 Machine name public via Certificate Transparency | Choose a non-sensitive machine name before enabling HTTPS [verified-docs KB 1153]. | — |
| I5 Gateway leaks the raw API token or provider credentials | Gateway never returns tokens; separate gateway credential; no route reads settings/credential files; responses built from explicit field lists (like `api.py` snapshot [verified-source]). | no credential exposure |
| I6 Cross-project leakage | Device record holds an explicit project list; every route checks it; project ids validated (`ID_RE`) [verified-source api.py]. | project-scoped access |
| I7 Screenshots show unrelated windows | Only evidence-registry screenshots with provenance (project, task, app, revision, time) are servable (B7); no live screen capture route. | B7 |
| I8 Command-id probing across issuers | Inbox idempotency key is project-global and duplicate detection ignores the issuer [verified-source `store.py:340-345`]; gateway namespaces remote ids `r-<device>-…`. | idempotent execution |

### D — Denial of service

| Threat | Mitigation |
|---|---|
| D1 Flood of commands/messages from a compromised device | Per-device and global rate limits; T2/T3 queued per device; owner_message text ≤ 20,000 chars [verified-source `commands.py` MAX_TEXT]; body limits. |
| D2 Many SSE streams | One stream per device; short-lived stream tickets; heartbeat; server caps. |
| D3 Gateway outage blocks emergency stop | Desktop app, CLI (`orch command` / PAUSE/STOP files) remain independent paths; gateway failure never affects supervisor (B10). Residual: when away, the gateway is the only path. |
| D4 Workstation sleeps/offline | Not mitigable remotely; UI shows "unreachable since …" and never implies work continues (B10). |

### E — Elevation of privilege

| Threat | Mitigation | B9 item |
|---|---|---|
| E1 Remote session reaches shell/filesystem | No such routes exist; gateway is not a proxy; Tailscale grants allow only tcp:443 to the workstation; Tailscale SSH not enabled. | no unrestricted remote shell |
| E2 T1/T2 session performs T3 action | Tier check in gateway + WebAuthn user verification for T3; before WebAuthn exists, T3 is refused remotely and queued for the desktop. | additional protection for expenditure, security, provider auth, destructive ops, boundary changes |
| E3 Remote grant of unrestricted agent permissions | Not routable (B6 "Do not remotely grant unrestricted agent permissions"). | — |
| E4 Prompt-injected principal crafts content that tricks the owner into approving | Approvals show structured, server-derived facts (scope, cost estimate, affected project) separately from untrusted principal text (already marked `trust: untrusted` [verified-source api.py]); render Markdown without raw HTML, no auto-loaded remote images. | appropriate confirmation |
| E5 XSS in the PWA via agent output → steals device key/session | Strict CSP (`default-src 'self'`, no inline script), sanitizing Markdown renderer, non-extractable WebCrypto keys (script can use but not export them — residual: XSS can still sign requests while open) [inferred]. | — |

---

## 5. Focus topics

**Emergency stop availability vs friction.** `emergency_stop`, `pause`, `stop`, `cancel_task` are tier T1: valid device
session + an in-app hold-to-confirm (prevents pocket taps) and nothing else — no WebAuthn, no second device. If the
15-minute session has expired, the device key renews it silently in the same tap. Rate limits must exempt T1 at
least once per minute per device. They are idempotent (same `command_id` on retry) and the UI shows the inbox
state until `succeeded`. `resume` is *not* T1 because it re-enables spending. Notification action buttons are not
relied on (iOS support unverified). Residual: a thief with an unlocked, paired phone can stop work — accepted
(stop is safe-by-design; worst case is lost time), but every stop is audited and notified to the desktop.

**Replay and idempotency.** Transport replay: per-request timestamp (±60 s) + nonce cache (≥ the window) + signature.
Application replay/duplicates: the client creates one `command_id` per user intent and reuses it on every retry and
after reconnect; the gateway prefixes it with the device id; the inbox returns `duplicate: true` instead of a second
execution [verified-source store.py, D35]; a command found `executing` after a crash becomes `failed`, never
re-executed silently [verified-source commands.py docstring]. Owner messages and missions carry the same guarantee
(B5, B12 step 12). A different payload under the same id is refused (409) — the UI must treat that as a client bug.

**Lock-screen leakage.** See I1/I2. Default text contains no project name, task title, code, cost or branch. Severity
can be shown as a word ("blocker"). Badge counts are fine.

**Lost or stolen phone.** Device revocation from desktop and CLI, effective on next request; `remote disable` kill switch;
remove node in the tailnet console; push subscription deleted on revoke. With asymmetric (Phase 2) device keys the
private key never leaves the phone, so a read of the server's device table cannot clone a device; Phase 1 HMAC
secrets are stored server-side, so the device table must be user-ACL protected [inferred]. Storage
eviction on iOS removes the key → re-pair (fail-closed).

**Compromised tailnet node.** Grants limit who can reach tcp:443 on the workstation; even with reach, an attacker needs
a paired device credential; T3 additionally needs a passkey. Tailnet key expiry and device approval in the admin
console (owner decision). Funnel must stay off (public).

**CSRF / origin issues for a PWA.** The PWA and the gateway share one origin, so no CORS is configured and the browser
blocks cross-origin reads. Authentication uses a signed `Authorization` header, not cookies → classic CSRF does not
apply. If any cookie is introduced: `SameSite=Strict`, `Secure`, `HttpOnly`, and an `Origin` check on every
non-GET. Host header pinned to the configured `*.ts.net` name (DNS-rebinding defence, mirroring the API's loopback
Host check [verified-source api.py:340-343]). The local API keeps its Tauri-only Origin allow-list; the gateway
origin is **not** added to it.

**Attachments.** Upload only on authenticated T2 routes; ≤ configured size; image types only in phase 1, verified by
magic bytes; stored outside worktrees in a per-project quarantine with random names; served back with
`Content-Disposition: attachment` or as images with `nosniff` and CSP; EXIF/location metadata stripping is desired
but needs an image library (not in stdlib) — Rust gateway [inferred]. Downloads limited to evidence-registry items.

**Audit.** Gateway audit log (pairing created/used/expired, SAS confirmed, device enrolled/revoked, auth failures,
rate-limit hits, step-up results); project event store via inbox for every command with device id; daily summary
of remote actions visible on desktop. Audit never contains tokens, secrets or message bodies beyond what the store
already holds.

---

## 6. Mapping to the B9 requirement list

| B9 requirement | Control (section) |
|---|---|
| Explicit owner opt-in | `remote.enabled` off by default; per-device pairing by the owner (arch §5.1, §8) |
| Secure device pairing | One-time QR secret in URL fragment, TTL, single use, SAS (S2) |
| Device authorization / revocation | Device table with project list + scopes; revoke + kill switch (lost phone) |
| Encrypted transport | WireGuard + TLS (Serve) (T1) |
| App-level authentication / authorization | Per-request device signature; route allow-list; tiers (S1, T2, E2) |
| Expiring sessions | ≤15 min sessions, stream tickets 60 s, periodic re-pair (I3) |
| Replay protection / idempotent execution | Timestamp+nonce+signature; namespaced `command_id` into D35 inbox (Replay) |
| Project-scoped access | Device project list on every route (I6) |
| Protection against unauthorized remote commands | S1–S4, E1–E3 |
| Auditable remote actions | Audit (R1, Audit) |
| Rate limits | D1, D2 (T1 exemption) |
| Secure handling of attachments | T3, Attachments |
| Confirmation for consequential actions | Tiers T2 confirm, T3 WebAuthn (E2, E4) |
| Safe handling of disconnected clients | Commands are durable server-side; reconnect resumes SSE after `seq`; client retries with same id; supervisor unaffected (D3, B10) |
| No credential exposure | I5, S3 |
| No unrestricted remote shell / workstation access | E1 |
| No public API exposure by default | Loopback gateway; Serve only; Funnel/tunnels rejected |
| Emergency stop promptly accessible | T1 tier (Emergency stop) |
| Do not bypass employer policy; no networking install/firewall change without approval | Owner/IT steps (arch §8); user-space tunnels rejected |

---

## 7. Residual risks (accepted or open)

1. Same-user local malware can read the API/gateway credentials and the device table — same exposure as today's `endpoint.json`; out of scope without OS-level isolation [inferred].
2. XSS in the PWA could use (not export) the device key while the app is open; mitigated by CSP and sanitization, not eliminated.
3. Synced passkeys prove the owner's platform account, not possession of a specific phone; an account takeover plus tailnet access would satisfy T3 step-up [inferred].
4. A thief with an unlocked paired phone can issue T1/T2 actions until revocation (T1 by design).
5. Push metadata (timing, volume) is visible to Apple/Google; machine name is public in CT logs.
6. While the owner is away, the gateway + tailnet are the only control path; their outage (or workstation sleep) leaves agents running under existing local limits (task timeouts, stall detection, D34) with no remote stop.
7. Tailscale control-plane compromise could add nodes to the tailnet; application-level pairing limits impact to S1-level (still needs device credential).
8. Phase 1 HMAC device secrets are symmetric: a read of the device table lets an attacker impersonate devices — move to asymmetric device keys in Phase 2.

## 8. Preconditions before enabling remote commands (gate)

- This threat model reviewed and accepted by the owner (DECISIONS entry).
- Tests for each control **and** for the legitimate path (D26): paired device can emergency-stop with an expired session; revoked device refused; replayed request refused; duplicate `command_id` returns `duplicate`; cross-project request refused; T3 without step-up refused; Host/Origin mismatch refused; attachment type spoof refused.
- Owner approvals in `architecture-options.md` §8 obtained and recorded in `docs/operations/EVIDENCE.md`.
- Real-device qualification from a separate network (B12); a desktop browser emulator does not count.
