# NEXUS Mobile and multiple development hosts: prior art and recommended design

Research date **2026-12-05**. Mandate: HOST ("Multiple development hosts",
`docs/product/mandates/2026-12-05-HOST-workstation-independence-mobile-networking.md`). Policies POL1/POL2 (D57).
NEXUS baseline: commit **`ebd9cb15e9da7e29e29a89b0781ff4f1b8cbb6eb`** (main). Companion documents:
`threat-model.md`, `architecture-options.md`, `network-options-comparison.md`; decisions D49, D52, D56.

Labels: **[verified-source]** seen in code at the cited revision · **[verified-docs]** official documentation or
specification · **[claim]** third party, marketing or community · **[prior-record]** taken from an earlier NEXUS
research record (date given there) and not re-verified here · **[inferred]** own reasoning.

Nothing was installed, run, signed up for or configured. Third-party pages and code were read as untrusted data
(POL2). Some GitHub API calls were rate-limited; files were then read through `raw.githubusercontent.com` at the
pinned revision.

---

## 0. The problem in one paragraph

The owner runs NEXUS on a managed work computer **and** a personal computer. The phone must be able to control
both. Each host authorizes the phone on its own, and nothing (projects, credentials, source) is synchronized
between them. Today one NEXUS host = one gateway (`src/command_center/gateway.py`) = one HTTPS origin (for example
`https://<machine>.<tailnet>.ts.net`, D56) that serves both the PWA and `/r/v1/*`. The PWA stores **one** credential
record (`apps/desktop/src/mobile/storage.ts`: database `nexus-mobile`, store `credentials`, `RECORD_ID = 1`, a
non-extractable HMAC `CryptoKey`) [verified-source]. The manifest (`apps/desktop/public/manifest.webmanifest`) is
static: `name` "NEXUS", `start_url`/`scope` `/app/`, **no `id`** [verified-source]. The gateway proves nothing about
*itself* to the phone. Pairing returns `device_id`, `device_key`, `confirmation_code`, `projects`, with no host
identity, and responses are not signed [verified-source `gateway.py` `redeem`, `_send`].

---

## 1. Browser facts that decide the design (verified)

| # | Fact | Source |
|---|---|---|
| B1 | An origin is the scheme, host and port tuple. "Access to data stored in the browser such as Web Storage and IndexedDB are separated by origin. Each origin gets its own separate storage, and JavaScript in one origin cannot read from or write to the storage belonging to another origin." | [verified-docs] MDN Same-origin policy |
| B2 | Storage Standard: "A storage key is a tuple consisting of an origin". Keys are obtained from the environment's origin, and the spec says this is "expected to change" with partitioning. A bucket becomes `persistent` only with the `persistent-storage` permission. | [verified-docs] WHATWG Storage Standard, last updated 19 Oct 2026 |
| B3 | Partitioning: in third-party contexts, data stored by an iframe is "only available to contexts with the same origin and same top-level site" (Chrome 115+). WebKit: "A cross-origin frame uses a different storage partition than the frame it is embedded in." **So an iframe of host B embedded in host A's app cannot reach host B's first-party keys.** | [verified-docs] developer.chrome.com/docs/privacy-sandbox/storage-partitioning (search summary of that page); WebKit blog 14403 |
| B4 | Eviction is per origin and LRU: "WebKit normally evicts data on an origin basis: the data of an origin will be deleted as a whole." A Home Screen web app has the same quotas as the browser. `persist()` is granted "based on heuristics like whether the website is opened as a Home Screen Web App". | [verified-docs] WebKit blog 14403 (10 Aug 2023); MDN Storage quotas |
| B5 | iOS Home Screen web apps "are not part of Safari and thus have their own counter of days of use". The 7-day script-storage cap therefore counts actual use of the app. | [verified-docs] WebKit blog 10218 (24 Mar 2020) |
| B6 | iOS: "iOS has supported multiple installs of the same web app since the very beginning … multiple accounts, separate work vs personal usage". iOS 16.4 combines the name with the manifest ID "to uniquely identify the web app". | [verified-docs] WebKit blog 13878 |
| B7 | Home Screen storage is not shared with Safari ("Storage shared with Browser ❌"). Login cookies have been copied at install since 17.2. Out-of-scope links open in an in-app browser (since 12.0). | [claim] firt.dev/notes/pwa-ios (updated 13 Oct 2026); consistent with B5 |
| B8 | Manifest `id` must be same-origin with `start_url`. A new `id` is "a distinct application"; a matching `id` replaces the installed manifest. `scope` must be same-origin with the manifest URL. Off-scope navigation is allowed and shows browser UI. | [verified-docs] MDN manifest `id`, `scope` |
| B9 | `CryptoKey` objects are serializable, so IndexedDB can hold them. `[[extractable]]` false blocks `exportKey`/`wrapKey`. ECDSA and Ed25519 key generation are in Web Crypto. | [verified-docs] W3C WebCrypto ED 22 Oct 2026; MDN `generateKey` |
| B10 | No browser mDNS/DNS-SD: the W3C Network Service Discovery API is "discontinued and … should not be referenced or used as a basis for implementation" (Note, 12 Jan 2017). | [verified-docs] w3.org/TR/discovery-api |
| B11 | Local Network Access (draft CG report, 7 Aug 2026): **100.64.0.0/10 (CGNAT, the Tailscale range) is "local"**. A request from a more-public context to a less-public address needs a user permission. | [verified-docs] wicg.github.io/local-network-access |
| B12 | Cross-origin requests with custom headers (`X-Nexus-*`) are preflighted and need `Access-Control-Allow-Origin` (an explicit origin when credentialed) and `Access-Control-Allow-Headers`. | [verified-docs] MDN CORS |

**Consequence [inferred from B1–B4, B8]:** an installed PWA served from host A's origin **cannot hold, read or
use keys stored by host B's origin**. One installed PWA serving several hosts is possible only if (a) every host is
reached through **one shared origin** (a hub or proxy), or (b) the app at origin A talks **cross-origin** to host
B's gateway and keeps B's key in A's storage, which needs CORS on B (B12) and, from a public origin, Local Network
Access permission (B11). B10 rules out discovery inside the browser.

---

## 2. Findings per system

### 2.1 Syncthing: device ID = certificate hash (MPL-2.0)
- **Identity.** A device ID is "the SHA-256 hash of the certificate data in DER form", base32-encoded and split
  into groups with check digits. Both sides present certificates in TLS. The receiver computes the remote ID and
  checks it against its configuration; on a mismatch the connection is dropped. [verified-docs docs.syncthing.net/dev/device-ids]
- **Trust.** "The certificate fingerprint of each device is compared to a preset list of acceptable devices."
  Device IDs "are OK to share" (not secret). [verified-docs docs.syncthing.net/users/security]
- **Discovery.** Global discovery announces the device ID and ports every 30 min. Local discovery broadcasts every
  30 s. The docs state that eavesdroppers learn which machines run Syncthing and their IDs. [verified-docs same page]
- **Lesson.** A stable key-derived ID is a good *identity*, and names are only labels. Discovery leaks identity, so
  NEXUS does not need it.

### 2.2 OpenSSH known_hosts: trust on first use plus hard fail (BSD-style)
- Host keys are stored in `~/.ssh/known_hosts`. "If a host's identification ever changes, ssh warns about this and
  disables password authentication to prevent server spoofing or man-in-the-middle attacks." `StrictHostKeyChecking`
  controls unknown or changed keys. Fingerprints come from `ssh-keygen`. `VisualHostKey` shows ASCII art.
  SSHFP DNS records are optional. [verified-docs man.openbsd.org/ssh]
- **Lesson.** Pin at first contact, show a fingerprint the owner can compare out of band, and **hard-fail on change**.
  Re-trusting is a deliberate owner action, never a button on the warning screen.

### 2.3 WireGuard / Tailscale: the public key is the node (WireGuard GPL-2.0 kernel; Tailscale client BSD-3-Clause)
- WireGuard: the Curve25519 static public key is the peer's identity (cryptokey routing). There are no
  certificates and no names. [verified-docs wireguard.com/protocol]
- Tailscale: "Each node generates a random public/private keypair" and "the private key never, ever leaves its
  node". The coordination server distributes public keys, so it decides who connects. [verified-docs
  tailscale.com/blog/how-tailscale-works] Node keys expire every 180 days by default. [verified-docs KB 1085]
  Tailnet Lock: "all new node keys must be signed by an existing Tailnet Lock key". It is available on Personal
  and Enterprise. [verified-docs KB 1226]
- Multiple tailnets on one client: `tailscale switch` switches accounts ("fast user switching"). [verified-docs
  KB 1080] Whether a phone can be in two tailnets **at once** is not stated there. Only one active profile is
  [inferred].
- **Lesson for NEXUS.** Tailnet identity authenticates the *network path* (the machine name and the TLS cert for
  `*.ts.net`), not the *NEXUS installation*. A reinstalled NEXUS on the same machine, or a different service on the
  same name, would pass. NEXUS needs its own application-level host identity (threat model S1: "private-network
  membership alone is not sufficient"). The work and personal hosts may sit on **different networks**
  (personal tailnet vs. employer path), so the phone must treat endpoint and network as mutable per host.

### 2.4 Home Assistant companion apps: per-server registration (Apache-2.0)
- Multi-server support arrived in iOS 2021.12 and Android 2023.3. Servers are added in settings. On iOS a
  three-finger swipe switches servers. Wear OS lacked support at the time. [verified-docs home-assistant.io blog posts]
- Registration: OAuth 2 with IndieAuth, then `POST /api/mobile_app/registrations`, which returns `webhook_id`,
  `secret`, and optionally `cloudhook_url`/`remote_ui_url`. "Together, `app_id` and `device_id` identify the
  registration", so each server holds its own registration and credentials. [verified-docs
  contributors.home-assistant.io/companion/mobile-app-api/setup]
- The Android `servers` table (`common/.../database/server/Server.kt` @ `f0e71ae4e8d675ba8e4bcffa48b8d65c7e5eb2cc`) has:
  - an auto-increment local `id`, `_name` and `name_override`;
  - `device_registry_id` (per server), `list_order`, `device_name`;
  - embedded `connection`, `session` and `user` info.
  There is **no cryptographic server identity**: the server is known by URL and its session. [verified-source]
- **Lesson.** Copy the per-server credential and registration, the server list, the user-editable display name and
  the always-visible current-server context. Do not copy identity by URL alone.

### 2.5 Jellyfin web client: server list keyed by self-reported Id (GPL-2.0, pattern only, no code reuse)
- `src/lib/jellyfin-apiclient/connectionManager.js` @ `4be956da2fe0ae51e3f4192579ab5edc2611ca55`:
  - credentials hold `Servers[]`, each with `Id`, `AccessToken` and addresses, persisted per client;
  - `updateServerInfo` **overwrites** `server.Id` with whatever `/System/Info` reports (no pinning);
  - `findServers()` discovers only through `window.NativeShell.findServers` and otherwise returns `[]`: **a pure
    browser cannot discover local servers.** [verified-source]
- Quick Connect: a new device shows a 6-character code, and an already logged-in device enters it to authorize
  the new one. [verified-docs jellyfin.org/docs/general/server/quick-connect]
- **Lesson.** A good multi-server list UX, but a self-reported ID is not identity: a replaced or impersonating
  server is accepted. B10 is confirmed in practice: a web client gets discovery only from a native shell.

### 2.6 Plex: per-server certificate hash in the hostname (proprietary; pattern only)
- Each server gets a wildcard certificate `*.HASH.plex.direct`, and `IP.HASH.plex.direct` resolves to the
  embedded IP. This was built because the HTTPS plex.tv web app was blocked from making XHR calls to HTTP servers
  (mixed content). Users may have to relax DNS-rebinding protection. [claim, Filippo Valsorda blog, 6 Jun 2015;
  Plex forum threads]
- **Lesson.** Plex is the "hub origin" pattern: one web origin that talks to many servers cross-origin. It needed
  vendor-operated DNS and certificate infrastructure and accounts. That conflicts with C2 (no hosted
  infrastructure) and B11 (Local Network Access prompts) for NEXUS.

### 2.7 VS Code Remote Tunnels: identity = machine name under an account (proprietary service)
- URL `https://vscode.dev/tunnel/<machine_name>/<folder>`. Both ends must use "the same GitHub or Microsoft
  account". Remote Explorer lists the registered machines. At most 10 tunnels per account: with 10 registered,
  "the CLI will pick a random unused tunnel and delete it". An SSH connection runs over the tunnel for end-to-end
  encryption, through "a service hosted in Azure". Machines are removed with `code tunnel unregister`.
  [verified-docs code.visualstudio.com/docs/remote/tunnels]
- **Lesson.** Account-scoped machine listing gives easy multi-host UX, but it is a hosted relay and account (C2).
  One account sees all machines, which is the opposite of independent authorization.

### 2.8 Happy (slopus/happy): one account key spans all machines (MIT)
- At `52522b7729488365e6c3bd8b8d9acf4643ed5ad7` (2026-12-05) [verified-source]:
  - `happy-cli/src/ui/auth.ts`: the CLI makes an ephemeral NaCl box keypair and shows the QR
    `happy://terminal?<publicKey>`, then polls `POST /v1/auth/request` on the relay. Once approved, it decrypts
    either the **32-byte account secret** (legacy) or the account public key, and then makes a local `machineKey`
    (dataKey variant).
  - `docs/encryption.md`: session and machine metadata are client-encrypted before reaching the relay (Postgres),
    which treats them as opaque. The server holds third-party tokens encrypted with a server master secret. These
    are "not end-to-end encrypted".
- **Lesson.** Happy is account-centric: the phone authorizes machines into **one** key domain behind a hosted relay.
  The QR-carries-public-key handshake is a good pattern (MIT). The trust model is wrong for HOST, where the work
  and personal hosts must not share a key domain, and the relay is C2.

### 2.9 Orca (stablyai/orca): host keypair pinned per host, per-host device credentials (MIT)
- At `247067916384979d512c5663e68bcb04ec334ed2` (read 2026-12-05) [verified-source]:
  - `mobile/src/host-catalog/host-profile.ts`: `HostProfile = {id, name, personalName?, lastKnownMachineName?,
    endpoint, directEndpointOrigin?: 'host'|'manual', deviceToken, publicKeyB64, lastConnected, relay?}`. The
    comment reads "Never persist deviceToken in AsyncStorage; join it from Keychain".
  - `host-store.ts` `resolvePairingHostIdentity`: re-pairing with a known `publicKeyB64` updates **the same host
    entry**. Per-host device token and device key live in separate keychain stores, with cleanup on unpair.
  - `src/shared/remote-runtime/pairing/remote-pairing-verification.ts`: distinct failure kinds `host-unreachable`,
    `host-identity-mismatch`, `access-link-invalid`, `protocol-incompatible`, `connection-interrupted`,
    `different-server` ("a re-pair link that reaches a server other than the saved one").
  - `host-store.web.ts`: the web build gets **no** device credential or public key, because "pairing belongs to
    the native shell".
- From the 2026-12-04 record [prior-record `docs/research/competitive/orca-dev.md`]:
  - the pairing offer carries `publicKeyB64`, and "Pairing pins the Curve25519 key";
  - the server stores only SHA-256 of device tokens;
  - the X25519 host key authenticates the host to the push gateway.
- **Lesson.** The closest prior art to what NEXUS needs. Host identity is a pinned public key, the endpoint is a
  mutable attribute (who chose it is tracked), there is one credential per host, and the failure states are
  explicit. Orca's own web build does not attempt multi-host keys in browser storage: it delegates to the native
  shell.

### 2.10 Moshi and T3 Code (prior records)
- Moshi: E2EE key "lives on host, obtained by phone only over SSH, stored in Keychain (not iCloud)". Servers still
  see the host id, IP and timing. Hosts are SSH targets, so identity = SSH known_hosts. [prior-record `moshi.md`,
  verified-docs there]
- T3 Code: one environment = one server. Scoped sessions, one-time pairing links that only narrow scopes, DPoP
  (ES256) bound tokens, a pairing secret in the URL fragment. T3 Connect brokers up to 3 hosts free through a
  hosted relay. [prior-record `t3-code.md` @ `9bc7148f…`, MIT]
- **Lesson.** Per-environment scoped auth and DPoP-style asymmetric device keys. Hosted brokering is rejected (C2).

---

## 3. Comparison

| System | Host identity | Replacement / impersonation detection | Discovery | Per-host device credential | Multi-host client UX | Hosted dependency | Licence (pattern use) |
|---|---|---|---|---|---|---|---|
| Syncthing | SHA-256 of cert (device ID) | Yes, mutual TLS + ID check, drop | Global/local announce (leaks IDs) | n/a (mutual keys) | Device list | Optional discovery/relay servers | MPL-2.0 |
| OpenSSH | Host key | Yes, TOFU, hard warn on change | Manual | User key per host optional | `~/.ssh/config` aliases | None | BSD-style |
| WireGuard/Tailscale | Node public key | Yes at network layer; Tailnet Lock vs. control plane | Tailnet list via control plane | Node key | `tailscale status`, `switch` | Control plane (Tailscale) | GPL-2.0 / BSD-3 |
| Home Assistant apps | URL + local row id | **No** crypto pinning | Manual URL (+ native discovery) | Yes (registration per server) | Server list, 3-finger switch | Optional Nabu Casa | Apache-2.0 |
| Jellyfin web | Self-reported `Id` | **No** (Id overwritten) | Native shell only | Access token per server | Server list | None | GPL-2.0 (no copying) |
| Plex | `*.HASH.plex.direct` cert | Via vendor PKI | plex.tv account | Account token | Account server list | plex.tv + DNS/PKI | Proprietary |
| VS Code Tunnels | Machine name in account | Account-level | Account listing | Account | Remote Explorer | Azure relay | Proprietary service |
| Happy | Account key; machine id | Account-level | Relay account | **Shared** account secret | Machine list | Relay | MIT |
| Orca | Pinned X25519 host key | **Yes**, `host-identity-mismatch`, `different-server` | QR / manual endpoint | Yes (keychain per host) | Host catalog | Optional relay | MIT |
| **NEXUS today** | Origin (ts.net name) only | **No** | QR from `dcc remote pair` | Yes (HMAC per device, per host) | One host per installed app | None | — |

---

## 4. PWA origin strategy: options

| Option | How | Pros | Cons | Verdict |
|---|---|---|---|---|
| **O1. One installed PWA per host origin** | Each host serves its own app at its own origin; the owner installs one Home Screen icon per host | No CORS. Keeps "same origin, no CORS, Host pinned" from the threat model. Browser-enforced isolation (B1): XSS or a bad build on one host cannot touch another host's keys. Eviction and revocation stay per host (B4). Each host serves the app version that matches its gateway (no version skew). iOS explicitly supports multiple installs for "work vs personal" (B6). Works **today** | Two icons. No single cross-host inbox (the OS notification centre still aggregates pushes). Identical icons invite wrong-host actions unless labelled | **Recommend** |
| O2. Hub origin (public static site or one of the hosts) talking cross-origin to every gateway | Hub app keeps every host's key in its own IndexedDB | One icon, unified view | Every gateway needs CORS for the hub (B12), which breaks the current model. Public hub → Local Network Access prompts to 100.x (B11) and new hosted infrastructure (C2). Whoever controls the hub's code controls **all** host keys (non-extractable keys can still be *used*, threat model residual 2), so a hub on the work host puts personal-host authority in employer-managed storage, and vice versa. Couples availability | **Reject** |
| O3. Shared reverse proxy under one origin (`/h/<host>/…`) | One proxy forwards to every host | One origin, no CORS | Needs a common box both hosts reach, which is a cross-host network bridge (HOST "do not synchronize", employer policy). Same single-point-of-authority problem as O2 | **Reject** |
| O4. Host switcher between origins | Each host app keeps a **non-secret** list `{label, origin, host_id/fingerprint}` and links to the other origin | Fast switching; no secrets cross | On iOS an out-of-scope link opens an in-app browser (B7). Which storage that view uses (installer's container vs. the target's installed app) is **unverified** → pairing must still happen inside each host's own installed app | Optional later (stage 3), convenience only |
| O5. Native shell (Capacitor/Expo) with Keychain per host | Orca / Home Assistant pattern | One app, true multi-host keys, native discovery possible | Store accounts, signing, Mac for iOS (rejected earlier, C2) | Defer; revisit only if O1 fails real-device qualification |

---

## 5. Recommended NEXUS multi-host design

**Principle:** a NEXUS host is a sovereign authority. The phone holds several independent relationships, one per
host. No relationship can see or vouch for another.

1. **Host identity = a per-host key, not a name.**
   - **Stage 1:** a random 128-bit `host_id`, generated once and kept in `<data root>/remote/state.json`. It is
     shown in Syncthing-style groups with a check character, for example `NXH-7Q4K-PM2D-…`.
   - **Stage 2:** a host **signing keypair** (ECDSA P-256; Ed25519 if every target WebView verifies it), with the
     private key DPAPI-protected like device secrets. Then `host_id = base32(SHA-256(SPKI))`, so identity equals
     the key.
   - The display label ("Work", "Personal") and colour are owner-set and never trusted.
   - DPAPI ties the key to the Windows user profile, so a data root copied to another computer cannot impersonate
     the host. It becomes a new host, which is intended [inferred].
2. **Pairing = the existing D52 flow, per host, plus host binding.**
   - The QR/link fragment adds `h=<host_id>` (stage 2: the host public key).
   - The redeem response includes `host_id` and `host_proof = HMAC(SHA-256(pair_secret), "nexus-pair-v1\n" ||
     host_id || "\n" || device_id)`. The gateway already stores `SHA-256(pair_secret)`, so this is stdlib-only.
     The PWA refuses the pairing if the `host_id` or the proof does not match the QR.
   - The 6-digit owner confirmation stays. Each host issues its own device id and key, and never learns about
     other hosts.
3. **Host authentication on every response (TOFU + hard fail).**
   - **Stage 1:** the gateway adds `X-Nexus-Host: <host_id>` and `X-Nexus-Response-Signature = HMAC(device_key,
     "resp-v1\n" || request_nonce || "\n" || status || "\n" || SHA-256(body))`. A replaced or reinstalled NEXUS,
     or another service on the same name, cannot produce it. The app then shows **"Host identity check failed"**,
     shows no data, and sends nothing further.
   - **Stage 2:** the host key signs instead, so a stolen device table no longer lets anyone impersonate the host
     either.
   - As with SSH, there is no "accept new identity" button. The owner deletes the host on the phone and re-pairs
     from the desktop.
4. **PWA origin strategy = O1** (one installed app per host origin).
   - The gateway serves the manifest **dynamically per host**: `id: "/app/?h=<host_id>"`, `name: "NEXUS ·
     <label>"`, `short_name: <label>`, `theme_color: <host colour>`. iOS and Android then treat the installs as
     distinct apps (B6, B8), and the icons differ.
   - The host chip (label + colour + short host_id) is always visible. Every confirmation sheet names the host
     ("Stop all work on **WORK**?").
5. **Data model on the phone (per origin, in IndexedDB).**
   ```
   hosts[host_id] = { host_id, host_pubkey? (stage 2), label_from_host, personal_label?, origin,
                      paired_utc, last_ok_utc, last_status, protocol_version, nexus_version }
   credentials[host_id] = { device_id, key: CryptoKey (non-extractable), projects[], status }
   push[host_id] = { endpoint, created_utc }          // one subscription per origin, per host's VAPID key
   pending_commands[host_id][command_id] = {...}      // retry-with-same-id state (D35)
   ```
   - Under O1 each origin holds exactly one `host_id`. Keying by `host_id` (instead of `RECORD_ID = 1`) costs
     nothing now. It lets the app detect "this origin now answers as a different host" and keeps O4/O5 possible.
   - If the origin changes (machine rename), storage is gone → re-pair. That fails closed.
6. **What the host side must expose (all on `/r/v1`, all host-local):**
   - `GET /r/v1/host` (signed): `host_id`, label, colour, NEXUS version, gateway protocol version and
     min-compatible client version (Orca-style compatibility verdict), capabilities, and a **read-only** summary of
     host-specific harness, model and resource policy. The per-project detail is already in `/execution` (D50).
   - Desktop/CLI:
     - `dcc remote host show` prints the label, `host_id` and fingerprint, so the owner can compare them with the
       phone's host chip;
     - `dcc remote host set --label --color`;
     - `dcc remote host rotate` (new identity → every device must re-pair; audited).
   - The status vocabulary in the app follows Orca's distinct failure kinds:
     - `unreachable` (network path or host asleep: "unreachable since …", B10);
     - `disabled` (503);
     - `pending` (awaiting desktop confirmation);
     - `not-authorized` (401: revoked or unknown);
     - `identity-mismatch`;
     - `protocol-incompatible`.
7. **What must NEVER cross hosts:**
   - device keys, pairing secrets, confirmation codes;
   - project lists and ids, source, diffs, conversations, screenshots, evidence;
   - provider credentials and API/gateway tokens;
   - harness, model and resource configuration (each host reports its own, read-only, and the phone never copies
     one host's settings to another);
   - audit logs, push subscriptions and VAPID keys;
   - command ids and inbox state.

   In addition:
   - Hosts never contact each other.
   - No host vouches for or introduces another (no Syncthing-style introducer).
   - The phone runs no cross-host action ("stop all hosts" is N separate, separately authorized taps).
   - No cloud account or relay links them.
8. **Discovery = manual only.**
   - The QR or link comes from `dcc remote pair` on that host, or the owner types the URL.
   - No mDNS (B10).
   - No tailnet listing: it needs a Tailscale API credential, exposes unrelated nodes, and breaks
     network-provider independence (HOST mandate).
   - No global announce (Syncthing's leak).

---

## 6. Staged path

| Stage | Scope | Changes | Compatible with current gateway? |
|---|---|---|---|
| **0 (now, no code)** | Pair the work host and the personal host separately and install one icon per origin | None. Document it in the owner guide; rename one Home Screen icon by hand | Yes, works today (B1, B6) |
| **1 (minimal, stdlib)** | Host binding and labelling | Gateway: `host_id` + label/colour in `state.json`; `h=` in the pairing link; `host_id` + `host_proof` in the redeem reply; `X-Nexus-Host` + response HMAC; dynamic manifest; `GET /r/v1/host`; `dcc remote host show/set`. PWA: verify proof and response MAC; key the IndexedDB records by `host_id`; host chip; host name in confirmation sheets. Tests (D26) for both paths: legitimate pair + verified response passes; wrong `host_id` in the QR refused; forged/missing response MAC → identity-mismatch state; replaced host (fresh state, same origin) detected; label never used for trust | Yes. Additive fields and headers. Devices paired before stage 1 lack `host_id` → re-pair prompt (one-time) |
| 2 | Asymmetric keys (with R5) | Host signing key + fingerprint (CNG via ctypes or the Rust gateway, since the Python stdlib has no ECDSA/Ed25519 [inferred]); non-extractable ECDSA device keys generated on the phone, server keeps public keys only. This closes threat-model residual 8 for both directions | Needs a new provenance entry if a crypto library is added (D57) |
| 3 (optional) | Convenience across hosts | O4 non-secret host directory, owner-entered, with pinned `host_id`; links only, no cross-origin calls; per-host push already arrives in the OS notification centre labelled by host | Yes |
| 4 (only if O1 fails real-device qualification) | Native shell with Keychain per host (Orca/HA pattern) | Store accounts (C2) → owner decision | — |

---

## 7. Reuse and licences

| Source | Licence | Use |
|---|---|---|
| Orca host catalog, pairing failure kinds, key pinning on re-pair | MIT | Adopt pattern; implement independently (different stack). If any code is adapted, record it in `docs/product/PROVENANCE.md` with the revision `2470679…` |
| Syncthing device-ID format (hash of key, grouped base32 + check) | MPL-2.0 | Adopt pattern only (file-level copyleft; no code copied) |
| OpenSSH TOFU / hard-fail semantics | BSD-style | Adopt behaviour |
| Home Assistant per-server registration and server list UX | Apache-2.0 | Adopt pattern |
| Happy QR-with-public-key handshake | MIT | Adopt pattern; reject the account and relay model |
| Jellyfin server list | **GPL-2.0** | Read only; **no code copying**; negative example (self-reported ID) |
| WireGuard (kernel GPL-2.0), Tailscale client (BSD-3) | — | Concepts only |
| Plex, VS Code Tunnels | Proprietary | Concepts only; rejected infrastructure |

No dependency is proposed for stage 1 (stdlib `hmac`/`hashlib`/`secrets`, WebCrypto HMAC).

---

## 8. Open questions (owner or qualification)

1. **iOS in-app browser storage (O4):** when the work-host app opens a link to the personal-host origin, does the
   view use the installing app's container or Safari's? This needs a real-device test before stage 3.
2. **Two networks at once:** can the phone reach both hosts at once if the work host is on an employer-approved
   path and the personal host on Tailscale Personal (one active tailnet profile per client [inferred])? If not,
   the status must say "network path for this host not active" rather than "host down".
3. **Work-host remote access at all:** the HOST mandate says not to introduce unauthorized remote access on the
   managed computer. Multi-host may in practice mean "personal host remote, work host local-only" until IT
   approves.
4. **Ed25519 vs P-256** for stage 2: verify Web Crypto Ed25519 verification on the owner's iOS version. P-256 is
   the conservative choice.
5. Should the host label and colour appear on lock-screen notifications? It is useful for triage, but reveals that a
   work host exists (threat model I1). Proposed default: a generic text, with the label after unlock.
6. Host identity rotation policy: rotate on owner request only, or on a schedule (Tailscale node keys default to
   180 days)?

---

## 9. Sources (all read 2026-12-05)

- MDN: Same-origin policy https://developer.mozilla.org/en-US/docs/Web/Security/Same-origin_policy · Storage quotas
  and eviction https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria ·
  manifest `scope` https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/scope ·
  manifest `id` https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/id ·
  `generateKey` https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/generateKey · CORS
  https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS
- WHATWG Storage Standard (19 Oct 2026) https://storage.spec.whatwg.org/
- W3C Web Cryptography ED (22 Oct 2026) https://w3c.github.io/webcrypto/
- W3C Network Service Discovery (discontinued Note, 12 Jan 2017) https://www.w3.org/TR/discovery-api/
- WICG Local Network Access (7 Aug 2026) https://wicg.github.io/local-network-access/
- Chrome storage partitioning https://developer.chrome.com/docs/privacy-sandbox/storage-partitioning (via search
  summary; the direct page fetch 404'd at the alternate path)
- Privacy CG storage partitioning https://privacycg.github.io/storage-partitioning/
- WebKit: https://webkit.org/blog/14403/updates-to-storage-policy/ ·
  https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/ ·
  https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/
- firt.dev iOS PWA notes (third party) https://firt.dev/notes/pwa-ios/
- Syncthing https://docs.syncthing.net/dev/device-ids.html · https://docs.syncthing.net/users/security.html ·
  `LICENSE` (MPL-2.0, branch main)
- OpenSSH ssh(1) https://man.openbsd.org/ssh
- WireGuard https://www.wireguard.com/protocol/
- Tailscale https://tailscale.com/blog/how-tailscale-works · https://tailscale.com/kb/1226/tailnet-lock ·
  https://tailscale.com/kb/1085/auth-keys · https://tailscale.com/kb/1080/cli · `LICENSE` (BSD-3, main)
- Home Assistant https://www.home-assistant.io/blog/2021/12/18/ios-multi-server ·
  https://home-assistant.io/blog/2023/03/30/android-20233 ·
  https://contributors.home-assistant.io/companion/mobile-app-api/setup/ · github.com/home-assistant/android @
  `f0e71ae4e8d675ba8e4bcffa48b8d65c7e5eb2cc` `common/src/main/kotlin/io/homeassistant/companion/android/database/server/Server.kt`,
  `LICENSE.md` (Apache-2.0); home-assistant/iOS `LICENSE.md` (Apache License)
- Jellyfin https://jellyfin.org/docs/general/server/quick-connect/ · github.com/jellyfin/jellyfin-web @
  `4be956da2fe0ae51e3f4192579ab5edc2611ca55` `src/lib/jellyfin-apiclient/connectionManager.js`,
  `ServerConnections.js` (GPL-2.0 per GitHub API)
- Plex: https://words.filippo.io/how-plex-is-doing-https-for-all-its-users/ (6 Jun 2015) and forums.plex.tv threads
  (claims)
- VS Code https://code.visualstudio.com/docs/remote/tunnels
- Happy github.com/slopus/happy @ `52522b7729488365e6c3bd8b8d9acf4643ed5ad7` (`docs/encryption.md`,
  `packages/happy-cli/src/api/auth.ts`, `packages/happy-cli/src/ui/auth.ts`; MIT per GitHub API)
- Orca github.com/stablyai/orca @ `247067916384979d512c5663e68bcb04ec334ed2`
  (`mobile/src/host-catalog/host-profile.ts`, `host-store.ts`, `host-store.web.ts`,
  `mobile/src/host-screen/identity/host-stored-identity.ts`,
  `src/shared/remote-runtime/pairing/remote-pairing-verification.ts`; MIT)
- NEXUS: `src/command_center/gateway.py`, `apps/desktop/src/mobile/storage.ts`, `apps/desktop/src/mobile/client.ts`,
  `apps/desktop/public/manifest.webmanifest` @ `ebd9cb15…`; prior records `docs/research/competitive/{orca-dev,t3-code,moshi}.md`
