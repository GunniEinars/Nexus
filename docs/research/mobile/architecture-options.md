# NEXUS mobile and secure remote access — architecture options

Research date **2026-12-04**. Mandate: `docs/product/NEXUS_Mandate_Execution_Profiles_and_Mobile.md` Part B (B3, B8,
B9, B10). NEXUS baseline inspected at commit **`46105105be51b2711fe67a1f0f9bef4931c5db02`** (main). Companion
document: `docs/research/mobile/threat-model.md`. Competitor evidence is taken from
`docs/research/competitive/{t3-code,moshi,atrium,orca-dev}.md` (same date) and not re-verified here unless stated.

Labels: **[verified-source]** seen in code at the cited revision · **[verified-docs]** official vendor documentation or
specification (URL in §11) · **[claim]** marketing / third party / community · **[inferred]** own reasoning.
Nothing was installed, signed up for or changed on this machine; no vendor service was used beyond reading public pages.

---

## 0. Constraints that decide the design

| # | Constraint | Source |
|---|---|---|
| C1 | No elevation on the workstation: no UAC prompt, no installers, winget, msiexec, RunAs; user-space only. | D11 [verified-source `docs/DECISIONS.md`] |
| C2 | No billed route or account without the owner's explicit authorization. | D14, B8 "Do not introduce separately billed infrastructure", B3 "Avoid unnecessary hosted infrastructure" |
| C3 | Do not install networking software or change firewall policy without explicit owner approval; do not bypass employer/workstation security policy. | B9 (last two bullets) |
| C4 | Never expose the existing local execution API directly; private-network membership alone is not authorization. | B3, B9 |
| C5 | The local API v1 binds 127.0.0.1, random per-instance bearer token in `<data root>/api/endpoint.json`, Host must be loopback, Origin allow-list (Tauri origins), GET + one POST (`/v1/projects/{id}/commands`). The Tauri webview never sees the token; the Rust shell refuses a non-loopback endpoint URL. | [verified-source `src/command_center/api.py:1-26, 339-352`; `apps/desktop/src-tauri/src/main.rs:1-46`] |
| C6 | Commands are accepted into a durable inbox, idempotent by client `command_id` (same id + same payload = duplicate, different payload = refused); only the supervisor executes; `executing` found at restart becomes `failed`, never re-executed. 202 never means executed. | D35/D36 [verified-source `src/command_center/commands.py:1-8`, `store.py:334-345`] |
| C7 | Command kinds today: pause, resume, drain, stop, emergency_stop, set_priority, set_task_state, cancel_task, cancel_principal, owner_message, approve, new_principal_session. The API records every POST as `issued_by="desktop"`. | [verified-source `commands.py:18-27`, `api.py:196`] |
| C8 | The supervisor is Python 3.12 **standard library only**. The stdlib has `hmac`, `hashlib`, `secrets`, `ssl`, but **no elliptic-curve signing/verification, ECDH or AES-GCM**. | [verified-source `docs/ARCHITECTURE.md:3-4`]; stdlib content [inferred from Python docs knowledge] |
| C9 | Rust 1.97 (GNU target) + tauri-cli 2.9.6 + Node 24 are installed in user space; no MSVC, no macOS. | D23 [verified-source `docs/DECISIONS.md`] |

Consequence of C8 [inferred]: Web Push sending (ECDH P-256 + HKDF + AES-128-GCM per RFC 8291, ES256 JWT per RFC 8292)
and WebAuthn/passkey verification (ES256 signatures) **cannot be implemented in the stdlib supervisor** without
hand-written elliptic-curve code (unacceptable for security code). They belong in a small user-space Rust binary
(C9), or the design must use symmetric (HMAC) device credentials and a notification channel that needs no EC crypto.

---

## 1. Client options

| Option | Evidence | Fit for NEXUS |
|---|---|---|
| **Installable PWA** (React, shares Signal 2 components with the desktop UI) | **iOS/iPadOS 16.4+**: a web app *added to the Home Screen* can request push permission, only in response to a direct user interaction; manifest `display` must be `standalone` or `fullscreen`; uses Push API + Notifications API + Service Workers; delivered through APNs, endpoints on `*.push.apple.com`; **no Apple Developer Program membership needed**; Badging API (`setAppBadge`) supported; notifications integrate with Focus [verified-docs WebKit 13878, 12945]. Every push must produce a visible notification (`userVisibleOnly`), violations revoke the subscription [verified-docs WebKit 12945]. **Android Chrome** installability: HTTPS, manifest with name/short_name, 192 and 512 px icons, `start_url`, `display` in fullscreen/standalone/minimal-ui/window-controls-overlay, engagement heuristic [verified-docs web.dev install-criteria]. Push API requires a secure context and a service worker; payload encrypted with the subscription's p256dh/auth keys; `applicationServerKey` = VAPID [verified-docs MDN, W3C Push API WD 2026-11-21]. **Storage**: Safari's 7-day cap on script-writable storage does not count days for Home Screen web apps ("their own counter of days of use") [verified-docs WebKit 10218]; Safari 17 quotas: Home Screen web apps get browser-level quotas, eviction is LRU by origin, `navigator.storage.persist()` may be granted to Home Screen apps [verified-docs WebKit 14403]. EU: Apple withdrew its iOS 17.4 plan to remove Home Screen web apps in the EU [claim, press March 2024]. **Background**: no background execution on iOS except the push event in the service worker [inferred; consistent with ntfy docs "iOS heavily restricts background processing"]. | **Recommended client.** One code base with the desktop React app, no store, no Mac, no developer account, Web Push free. Must be served from a stable HTTPS origin with a publicly trusted certificate (secure context) — a bare LAN IP does not qualify [inferred]. Pairing must happen *inside the installed Home Screen app*, because its storage is separate from Safari's [inferred from WebKit 10218 "not part of Safari"]. Device keys in IndexedDB can be evicted → design so loss means "re-pair", never "locked out of emergency stop on the desktop". |
| Responsive web page (not installed) | Same origin as above, but on iOS no Web Push outside Home Screen apps [verified-docs WebKit 13878]; Safari 7-day storage counter applies [verified-docs WebKit 10218]. | Fallback for a browser that is not installed; read + commands only, no push. Comes for free with the PWA. |
| **Tauri 2 mobile** | "iOS development requires Xcode and is only available on macOS"; Android needs Android Studio, SDK, NDK, JDK, four Rust Android targets [verified-docs v2.tauri.app/start/prerequisites]. Tauri 2 notification plugin documents local notifications only; no APNs/FCM remote push documented [verified-docs v2.tauri.app/plugin/notification]. | **Defer.** No Mac (C9) → no iOS build; Android SDK install is large but user-space possible [inferred]; remote push would need native APNs (Apple Developer Program, US$99/yr [claim, not checked]) and FCM (Firebase project = account) → C2. No capability gain over the PWA for B4 scope. |
| Native apps (Swift/Kotlin, or Expo/React Native as T3 Code and Orca do) | T3 Code ships Expo 58 / RN 0.88 apps (`apps/mobile`); Orca ships an Expo app with an Orca-hosted APNs/FCM push gateway [verified-source, see competitive files]. | **Reject for now.** Store accounts, signing, Mac for iOS, hosted push gateway — all C2/C9 conflicts. Revisit only if a PWA limitation blocks B12 acceptance. |

---

## 2. Transport / private networking

Elevation, accounts and data path are recorded explicitly because C1–C3 decide feasibility.

| Option | What it is | Install / elevation on the Windows workstation | Accounts / billing | Data path & exposure | Verdict |
|---|---|---|---|---|---|
| **Tailscale + Serve** | WireGuard mesh; `tailscale serve <port>` proxies tailnet HTTPS to `http://127.0.0.1:<port>` [verified-docs KB 1312, 1242]. Requires HTTPS certificates enabled for the tailnet, which requires MagicDNS; certificates from Let's Encrypt via DNS-01, names `machine.tailnet.ts.net` [verified-docs KB 1153]. Serve adds `Tailscale-User-Login`, `-Name`, `-Profile-Pic` headers (not for tagged source devices); vendor advice: backend should listen only on localhost so headers cannot be forged [verified-docs KB 1312]. `--bg` persists the config until disabled [verified-docs KB 1242]. `ts.net` is on the Public Suffix List (submitted by Tailscale) [verified-source publicsuffix.org list, fetched 2026-12-04] → each machine name is its own site for cookies/WebAuthn. | **Admin required.** "It's always required admin permissions to install" (Tailscale staff, 2021) [claim — community forum, staff post]; current installer docs do not state it either way [verified-docs KB 1022, MSI docs: silent]. Installs a Windows service and adapter; client manages Windows Firewall (WFP) itself [verified-docs Tailscale blog "windows-firewall"]. Docs: "On Windows, run the command from an Administrator console" for `tailscale serve` (reference page ties it to file/directory serving; proxy mode unverified) [verified-docs KB 1312/1242]. Unattended ("server") mode keeps it running when signed out; the activating Windows account owns the config [verified-docs run-unattended]. | Personal plan: $0, up to 6 users, but **"for individuals who want to use Tailscale at home"**; company use → business plan / Enterprise trial [verified-docs pricing]. An employer-operated tailnet is the clean option. | Device-to-device WireGuard; Serve keeps TLS end-to-end inside the tailnet (tailscaled terminates TLS on the workstation). **Certificate Transparency publishes the machine name** ("Do not enable the HTTPS feature if any of your machine names contain sensitive information") [verified-docs KB 1153]. | **Preferred transport, conditional on IT/owner approval** (install + account plan). NEXUS never installs or configures it. |
| Tailscale **Funnel** | Public internet ingress to a tailnet service on 443/8443/10000, needs `funnel` nodeAttr [verified-docs KB 1223]. | as above | as above | **Public.** | **Reject** (C4, B9 "No public API exposure by default"). |
| `tsnet` / TailBox (user-space embedded Tailscale node) | `tsnet` embeds Tailscale in a Go program with a user-space network stack, "eliminating the need for root privileges or a system daemon" [verified-docs KB 1244]. TailBox (MIT; 1 star, "early experiment", outbound SOCKS/HTTP proxies only) [verified-docs github franklinbaldo/tailbox]. | No admin [verified-docs]. | Tailnet account (C2). | Would make the workstation a tailnet node without IT involvement. | **Reject unless IT explicitly sanctions it**: it would circumvent the workstation's managed network controls (C3 "do not bypass employer policy"); Go toolchain not present. Record as an option only for an IT-approved setup. |
| WireGuard (official Windows client) | Kernel tunnel; the UI runs for Administrators; `LimitedOperatorUI` lets "Network Configuration Operators" start/stop tunnels with keys redacted, configured via an HKLM registry key [verified-docs wireguard-windows adminregistry.md]; mailing-list reports that it must run once as admin [claim]. | **Admin required** (install, HKLM key, group membership). Needs an inbound UDP port or a reachable peer/hub. | None, but a reachable endpoint (home router port-forward or VPS) is needed for a phone outside the LAN → hosting (C2). | Encrypted L3. | **Not preferred**: same admin requirement as Tailscale plus manual key management and NAT/hub problems. |
| Cloudflare Tunnel + Access | `cloudflared` makes outbound-only connections to Cloudflare [verified-docs connect-networks]. Windows service install: "Open CMD as an administrator" [verified-docs as-a-service/windows]; running as a plain user process is not documented there [unverified]. Zero Trust free plan: up to 50 users [claim, search summary of cloudflare.com]; named tunnels need a Cloudflare account and a domain on Cloudflare [inferred]. Quick Tunnels (`trycloudflare.com`): no account, public random URL, 200 in-flight requests, **no SSE**, "for testing and development" [verified-docs trycloudflare]. | Service = admin; process mode = probably no admin [inferred] — which again means tunnelling out of a managed network. | Account + domain; hosted third party. | **Cloudflare terminates TLS** (sees plaintext) and the hostname is publicly resolvable; Access adds an identity gate in front. | **Reject as default** (hosted data path, public hostname, C2/C3). Quick Tunnels: reject (public, no SSE). |
| ngrok and similar public tunnels | Public URL forwarding to localhost [inferred]. | Usually a user-space binary [inferred]. | Account; paid tiers [claim]. | **Public**, third party in data path. | **Reject** (C4). |
| Direct LAN only | Phone and workstation on the same network. | Listening on a non-loopback interface triggers Windows Defender Firewall's inbound decision, which a standard user cannot approve [inferred]; corporate Wi-Fi often isolates clients [inferred]. No publicly trusted certificate for a LAN IP → no secure context → no service worker / push [inferred from MDN secure-context requirement]. | None. | Unencrypted unless NEXUS runs TLS with a private CA the phone must trust (profile install on iOS). | **Reject as product path**; B12 also requires a separate network. Possible only as a lab test. |
| SSH (as Moshi does) | Windows OpenSSH Server install needs admin [see `moshi.md`]. | Admin. | None. | Shell access = "unrestricted remote shell" (B9 forbids). | **Reject.** |

### Relay-brokered designs (from competitor research)

| Product | How it works | What it requires | Assessment |
|---|---|---|---|
| T3 Connect | Clerk identity; Cloudflare relay Worker brokers links and mints DPoP-bound bootstrap credentials, "not in the data path"; traffic over a managed cloudflared tunnel; optional device approval; free for 3 hosts [verified-docs per `t3-code.md`]. | Vendor account, vendor-operated relay + Cloudflare tunnel. | Pattern worth copying (scoped sessions, DPoP, short-lived WS tickets, per-RPC scope check, pairing secret in URL fragment); infrastructure rejected (hosted, C2). |
| Orca relay | Hosted "director/cell" WebSocket splice phone↔desktop with X25519 host keys; hosted APNs/FCM push gateway [verified-source per `orca-dev.md`]. Pairing: one-time code or QR that expires after 10 min, establishes a per-phone device token; paths Relay (sign-in required), LAN, Tailscale [verified-docs orca.dev/docs/mobile]. | Orca account and Orca-operated relay for off-LAN use. | Reject infrastructure; adopt "one-time code → per-device token, QR expiry". |
| Moshi | Per-user daemon `moshi-hook` (no elevation on Windows, experimental) keeps a WebSocket to Moshi servers for push + approvals; E2EE with a host-held key handed to the phone over SSH; server still sees ids, event type, host id, IP, timing [verified-docs per `moshi.md`]. | Vendor account/servers; SSH for key exchange. | Adopt the small attention vocabulary and "metadata still leaks under E2EE" lesson; reject the vendor relay. |

[inferred] A NEXUS-operated relay would be new hosted, billed infrastructure (C2) and a new attack surface; it is not
needed if a sanctioned private network exists. Keep a relay out of scope.

---

## 3. Push notifications without new billed infrastructure

| Mechanism | Evidence | Privacy | Fit |
|---|---|---|---|
| **Web Push** (W3C Push API + RFC 8030 delivery, RFC 8291 payload encryption, RFC 8292 VAPID) | Browser chooses the push service (APNs for iOS Home Screen apps, `*.push.apple.com`); no Apple developer account [verified-docs WebKit 13878/12945]. Payload encrypted to the subscription keys (aes128gcm) [verified-docs W3C Push API]. VAPID = sender identifies itself with a signed token [verified-docs RFC 8292 abstract]. The sender is any HTTPS client: the workstation POSTs to the endpoint URL outbound [inferred from RFC 8030 model]. Chrome/Android endpoints are on Google's FCM infrastructure without needing a Firebase project when VAPID is used [inferred, to verify in qualification]. | Push service sees endpoint, size, timing, VAPID `sub` contact — **not** the plaintext [verified-docs + inferred]. Lock screen shows whatever the service worker displays → NEXUS controls it. The subscription endpoint is a secret capability URL [verified-docs MDN]. | **Recommended.** Free, no new account, sender runs on the workstation (outbound HTTPS only). Needs EC crypto → Rust sidecar (C8). |
| ntfy (self-hosted) | Self-hosted server cannot deliver instant iOS notifications by itself: it must forward `poll_request`s to `ntfy.sh` (`upstream-base-url`), sending only the message id and SHA-256 of the topic URL; otherwise iOS delivery can take 20–30 min to hours [verified-docs docs.ntfy.sh/config]. A self-hosted server also needs to be reachable by the phone (same transport problem as the PWA). | Content stays on own server; upstream sees id + topic hash. | Viable alternative, adds a server process + third-party app on the phone; no advantage over Web Push once the PWA exists. |
| ntfy.sh (public) | Messages cached 12 h, attachments 3 h; content not logged by default; "If you … messages are sensitive, you can self-host" [verified-docs docs.ntfy.sh/privacy]. Publishing is an outbound HTTPS POST, no account [inferred]. | Third party sees content and topic name. | **Only as a content-free "attention ping" fallback** (Phase 1b) when no private network is approved; requires owner approval of the third-party service. |
| Pushover | US$4.99 one-time per platform after 30-day trial; teams US$5/user/month; 10,000 messages/month [verified-docs pushover.net/pricing]. | Third party sees content. | Billed (C2) → reject unless owner buys it. |
| Telegram bot | Cloud chats are client-server encrypted and stored on Telegram servers; only secret chats are E2E [verified-docs telegram.org/faq]; bots use cloud chats [inferred]. | Telegram sees content; account bound to phone number. | Reject (privacy, account). |
| Email / SMS | — | Content to mail/SMS providers; SMS billed. | Reject for alerts; email digest only if owner asks. |

Notification content policy (B8) [inferred design]: payload = `{v, kind, severity, project_ref (opaque), event_seq,
dedupe_key}` encrypted; the service worker shows **generic text** by default ("NEXUS — decision waiting", "NEXUS —
blocker") and fetches details only after the app is opened and authenticated. Detailed previews are an explicit
per-device opt-in. Duplicate suppression by `dedupe_key` (`tag` + `renotify:false` in the Notification API),
severity and quiet hours enforced on the workstation before sending.

---

## 4. Device pairing and authentication patterns

| Pattern | Evidence | Decision |
|---|---|---|
| One-time pairing secret in a QR code, short TTL, single use | Orca: one-time code / QR, unused QR expires after 10 min [verified-docs]; T3: pairing links/QR are one-time and can only narrow scopes; hosted pairing puts the secret in the URL fragment [verified-docs per `t3-code.md`]. | **Adopt.** Secret ≥128 bits, TTL 5 min, single use, scopes and project list fixed at creation by the owner on the desktop; secret in the URL **fragment** (never sent to servers, logs or Referer). |
| Device key generated on the phone | T3: DPoP-bound tokens (ES256) [verified-docs per `t3-code.md`]. WebCrypto can create **non-extractable** keys stored in IndexedDB [inferred]. | **Adopt.** Phase 1 (stdlib-compatible): non-extractable HMAC-SHA-256 key per device, server stores the secret; every request signed over `method, path, body-hash, timestamp, nonce`. Phase 2: ECDSA P-256 device key (DPoP-style), verification in the Rust gateway. |
| Short-authentication-string confirmation | [inferred] Both screens show the same 6-digit code derived from the pairing transcript; owner confirms on the desktop. | **Adopt.** Defeats a QR photographed/relayed by someone else. |
| WebAuthn / passkeys as step-up | `ts.net` on the PSL → RP ID `machine.tailnet.ts.net` is a valid, isolated RP [verified-source PSL]. Passkeys may sync via iCloud Keychain / Google Password Manager, so they prove the owner's account, not this phone [inferred]. iOS Home Screen app WebAuthn support: [unverified — qualify on device]. | **Adopt for step-up** (user verification = Face ID / fingerprint) on consequential actions (B9 list); needs ES256 verification → Rust. Not required for emergency stop (§6). |
| Short-lived sessions | T3: short-lived WebSocket tickets so long-lived tokens never appear in URLs [verified-docs per `t3-code.md`]. | **Adopt.** Access session ≤15 min, renewed by a device-key-signed request; absolute device re-auth every N days (owner setting); SSE stream opened with a one-time 60 s ticket, not the token. |
| Revocation | [inferred] | Revoke from desktop and CLI (`dcc remote devices revoke <id>`, `dcc remote disable` = kill switch for all remote access); revocation effective on the next request (server-side device table, no stateless long-lived tokens); also remove the node in the tailnet admin console. |
| Tailscale identity header as a second signal | [verified-docs KB 1312] | Use **in addition** (must equal the owner's tailnet login configured at enablement); never sufficient alone (B9). |

---

## 5. Fronting the existing loopback API

The raw local API must stay loopback-only, Tauri-origin-only and desktop-token-only (C5). Remote access is a
**separate process, the NEXUS remote gateway** [inferred design]:

```
phone PWA ──TLS (tailnet, Serve cert)──> tailscaled on workstation ──> 127.0.0.1:<gw port>  NEXUS remote gateway
                                                                                │  (own state: <data root>/remote/)
                                                                                └──> 127.0.0.1:<api port>  local API v1 (unchanged token)
Web Push: gateway ──outbound HTTPS──> web.push.apple.com / FCM ──> phone service worker
```

Gateway rules:
1. Binds **127.0.0.1 only**; reachable remotely only through Tailscale Serve (or another owner-approved ingress). Off
   unless `remote.enabled` is set by the owner (B9 opt-in); not started by the supervisor implicitly.
2. Own route table — **no generic proxy, no path pass-through**. Read scope: projects (filtered to the device's
   project list), snapshot, events (sanitized; transcript content only on explicit request), conversation, command
   status, task diff/spec, evidence screenshots from the evidence registry. Write scope: an allow-list of command kinds
   mapped to risk tiers (§6). Never: supervisor start/runtime promote, project register/archive, settings that widen
   permissions, provider auth, filesystem paths, shell.
3. Calls the local API server-side with a **separate gateway credential** (not the desktop token), so the API can record
   `issued_by="remote:<device_id>"` (today hard-coded `"desktop"`, C7) and can refuse kinds the gateway must not send.
   The bearer tokens never leave the workstation.
4. Rewrites every remote `command_id` into a gateway namespace (`r-<device>-<client id>`), because the inbox's
   idempotency key is project-global and the duplicate check compares kind+args only, not the issuer (C6, `store.py:340-345`).
5. Enforces Host = the configured `*.ts.net` name, Origin = same origin, CSP `default-src 'self'`, no CORS; serves the
   PWA itself (same origin → no cross-origin requests at all).
6. Rate limits per device and globally; body ≤ 64 KiB except attachments (separate quarantined upload route).
7. Audit: every authentication event in `<data root>/remote/audit.jsonl` (append-only); every command additionally
   lands in the project event store via the inbox with the device identity.
8. Independent of the desktop app (B10): runs as a user-space process like the API; survives desktop close; stops
   when the workstation sleeps — say so in the UI, never claim otherwise.

Implementation language [inferred trade-off]: Python stdlib gateway is consistent with the codebase but cannot do
VAPID/RFC 8291/WebAuthn (C8). Options: (a) Python gateway for routing/auth with HMAC device keys + a small Rust
`nexus-push` helper for Web Push; (b) whole gateway in Rust (hyper/axum-class crates, `p256`, `aes-gcm`, a web-push
crate) as its own binary, built with the existing GNU toolchain. Recommend **(b)** for one security boundary in one
memory-safe process, keeping command validation and idempotency authoritative in the Python API. Crate licences
must be checked (MIT/Apache expected) before adoption.

---

## 6. Command risk tiers (proposal)

| Tier | Kinds | Remote requirement |
|---|---|---|
| T0 read | snapshot, events, conversation, diffs, screenshots | valid device session |
| T1 safety | `emergency_stop`, `pause`, `stop`, `drain`, `cancel_task`, `cancel_principal` | valid device session + in-app hold-to-confirm; **no** step-up, no extra round trip (B9 "emergency stop promptly accessible") |
| T2 normal | `resume`, `owner_message` (instruction/mission), `set_priority`, `set_task_state` (HOLD/READY/PARKED), `new_principal_session`, visual annotations | session + explicit confirm sheet |
| T3 consequential | `approve` of expenditure/billed routes (D14), security/provider-auth changes, destructive operations, project boundary changes, execution profile overrides that widen permissions | session + **WebAuthn user verification** (or, before Phase 2, refused remotely and queued for desktop) |
| never remote | runtime promote, supervisor start, project register/archive, settings granting unrestricted permissions, any shell | not routable |

`resume` is T2, not T1, because it re-enables spending after an emergency stop [inferred].

---

## 7. Recommendation

**Architecture**: installable PWA (shared React/Signal 2 components) served by a dedicated, loopback-bound NEXUS
remote gateway; transport = an owner/IT-approved Tailscale tailnet with **Serve** (never Funnel); application-level
device pairing (QR one-time secret + SAS) and per-request device signatures; Web Push sent directly from the
workstation through browser vendor push services with content-free payloads; the gateway exposes only a scoped
read set and tiered owner commands into the existing idempotent inbox; the raw local API stays loopback-only.

Phases:

| Phase | Content | Needs owner approval? |
|---|---|---|
| R0 — research & threat model | This document + threat model; DECISIONS entry. | Decision only. |
| R1 — gateway, local only | Gateway process, device table, pairing, HMAC request signing, scoped routes, command namespacing, `issued_by` remote identity in API/store, audit, rate limits, revocation, kill switch; full tests incl. legitimate-path tests (D26). Tested on loopback with a desktop browser — explicitly **not** mobile acceptance. | No (no networking change). |
| R2 — PWA | Mobile layouts (B4/B5/B11), manifest, service worker, offline shell, re-pair on storage loss, hold-to-confirm emergency stop. | No. |
| R3 — private network | Owner/IT installs Tailscale, chooses the tailnet/plan, enables MagicDNS + HTTPS, sets grants (owner's phone → workstation tcp:443 only), runs `tailscale serve --bg <gw port>` from whatever console IT requires; real-device test from a separate network (B12). | **Yes** (install, account/plan, policy, admin console). |
| R4 — push | Rust Web Push sender (VAPID keys generated locally), notification policy (severity, quiet hours, dedupe, generic lock-screen text), qualification on iPhone (iOS ≥16.4, Home Screen) and Android. | Yes: enabling outbound push to Apple/Google push services. |
| R5 — step-up | WebAuthn registration and verification for T3 actions; per-device scopes UI; B12 full acceptance with owner. | Owner enrols passkey. |
| Fallback (if R3 refused) | Notify-only: content-free pings via a third-party service (ntfy.sh) and no remote commands; or no remote at all. Do not use user-space tunnels to bypass IT. | Yes (third-party service). |

---

## 8. Steps that require explicit owner approval (NEXUS must never perform them itself)

1. Installing any networking software on the workstation (Tailscale client, WireGuard, cloudflared, tsnet-based tools) — needs admin (C1) and therefore IT; NEXUS only prints instructions.
2. Confirming that remote access is permitted by the employer's workstation/network policy (C3).
3. Creating or choosing the tailnet account and plan (Personal plan is for home use; business use may be billed) and the Tailscale apps on the phone.
4. Tailnet admin console changes: MagicDNS, HTTPS certificates (machine name becomes public in CT logs — pick a non-sensitive name), grants/ACLs, device approval, key expiry, never enabling Funnel.
5. Running `tailscale serve` (Administrator console where required) and any Windows Firewall rule change.
6. Enabling NEXUS remote access (`remote.enabled`), each device pairing, its project list and scopes.
7. Enabling Web Push (outbound traffic to Apple/Google push services) and any detailed lock-screen previews.
8. Any third-party notification service (ntfy.sh, Pushover, Telegram) or paid plan (D14).
9. Workstation power settings (sleep/hibernate) and startup entries for the gateway (B10).
10. Enrolling a passkey and approving which actions require step-up.

---

## 9. Open questions / to qualify

- Does the installed Tailscale Windows client allow a standard user to run `tailscale serve` in proxy mode, or is an admin console needed each time? Docs are ambiguous [verified-docs KB 1312 vs 1242].
- Web Push from a Chrome/Android subscription without any Firebase project: verify with a real device (R4).
- WebAuthn inside an iOS Home Screen web app with an `*.ts.net` RP ID: verify on device (R5).
- Whether the employer already operates a sanctioned zero-trust/VPN product that could carry the same design instead of Tailscale.
- Notification actions (buttons) support in iOS Home Screen web apps: not verified; do not design emergency stop around them.
- Cloudflare free-plan limits came from a search summary, not an official page read [claim].

## 10. What is not claimed

No transport, push or pairing step was executed. No statement here is a B12 qualification result.

## 11. Sources (all read 2026-12-04)

- WebKit: https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/ · https://webkit.org/blog/12945/meet-web-push/ · https://webkit.org/blog/14403/updates-to-storage-policy/ · https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/
- W3C Push API WD 2026-11-21: https://www.w3.org/TR/push-api/ · MDN Push API: https://developer.mozilla.org/en-US/docs/Web/API/Push_API · RFC 8292: https://www.rfc-editor.org/rfc/rfc8292.txt (RFC 8030, 8291 referenced by the W3C spec)
- Chrome install criteria: https://web.dev/articles/install-criteria
- Tauri: https://v2.tauri.app/start/prerequisites/ · https://v2.tauri.app/plugin/notification/
- Tailscale: https://tailscale.com/kb/1022/install-windows · https://tailscale.com/docs/install/windows/msi · https://tailscale.com/kb/1312/serve · https://tailscale.com/kb/1242/tailscale-serve · https://tailscale.com/kb/1223/funnel · https://tailscale.com/kb/1153/enabling-https · https://tailscale.com/kb/1324/grants · https://tailscale.com/kb/1244/tsnet · https://tailscale.com/kb/1112/userspace-networking · https://tailscale.com/docs/how-to/run-unattended · https://tailscale.com/pricing · https://tailscale.com/blog/windows-firewall · forum (staff, 2021-08-11): https://forum.tailscale.com/t/tailscale-on-windows-in-user-mode/896 · https://github.com/tailscale/tailscale/issues/14826
- Public Suffix List: https://publicsuffix.org/list/public_suffix_list.dat (`ts.net`)
- TailBox: https://github.com/franklinbaldo/tailbox
- WireGuard: https://git.zx2c4.com/wireguard-windows/about/adminregistry.md · https://lists.zx2c4.com/pipermail/wireguard/2020-November/006028.html
- Cloudflare: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/ · …/configure-tunnels/local-management/as-a-service/windows/ · …/do-more-with-tunnels/trycloudflare/ · plan summary via search (blog.cloudflare.com/teams-plans)
- ntfy: https://docs.ntfy.sh/config/ · https://docs.ntfy.sh/privacy/ · Pushover: https://pushover.net/pricing · Telegram: https://telegram.org/faq
- Orca mobile docs: https://orca.dev/docs/mobile · EU web apps reversal (press): https://www.macrumors.com/2024/03/01/apple-walks-back-decision-to-disable-eu-web-apps/
