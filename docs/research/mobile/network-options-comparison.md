# NEXUS Mobile private-network route: comparison of options

Research date **2026-12-05**. This applies owner policy POL2 §3 and §5
(`docs/product/mandates/2026-12-05-POL2-research-open-source-supply-chain-policy.md`) to one deployment. It builds on
`tailscale-personal-setup.md` (Tailscale plan facts, owner steps, access-policy JSON), `architecture-options.md` and
`threat-model.md`. The gateway being fronted is D52/D56 (`src/command_center/gateway.py`, `dcc remote serve`).

## 0. The deployment being decided

- **Workstation.** Windows 11 Enterprise, **Entra ID-joined** (organisation-managed). The owner's account is **not a
  local administrator**. **Cisco Secure Client (AnyConnect) 5.1** is installed and running. [verified-local, see
  `tailscale-personal-setup.md` §10]
- **Gateway.** Listens on `127.0.0.1` only (`gateway.py:426`). It checks the Host header against an allow-list
  (`gateway.py:282-285`; `dcc remote serve --host`, D56). Every request must carry the paired device's HMAC
  signature (D52). `--port` defaults to 0, meaning random. [verified-source NEXUS]
- **Clients.** The owner's iPhone and/or Android phone, running the NEXUS PWA. A PWA needs a **secure context**
  (HTTPS with a certificate the phone trusts) for its service worker and WebAuthn. So an option that only delivers
  plain HTTP over a VPN still leaves NEXUS to solve certificates. [inferred from web-platform rules]
- **Constraints.** One user. Encrypted private path. No paid service unless it is materially better (POL1/POL2 §2,
  D14). No circumvention of workstation policy.

**Labels.**
- **[verified-source]**: read in the project's source at the revision given.
- **[verified-docs]**: an official page read on 2026-12-05.
- **[verified-api]**: GitHub REST API metadata read on 2026-12-05.
- **[claim]**: a third-party or marketing statement.
- **[inferred]**: our own reasoning.

**Method limits.**
- Nothing was installed, signed up for, built or run. Source was read from shallow clones in the session
  scratchpad.
- Official pages were read through a summarising fetch tool. Re-check any exact wording on the live page before
  relying on it.

## 1. Authenticity record (POL2 §3)

Checks applied to each project:
- the repository is the one linked from the official site;
- it is not a fork (`fork=false` via the API);
- it is not archived;
- the latest release or tag and the last push date;
- the licence file was read.

Stars were not used as evidence.

| # | Project | Authoritative repo (fork? archived?) | Official site cross-ref | Revision inspected | Latest release | Licence (read) | Maintenance signal |
|---|---|---|---|---|---|---|---|
| 1-2 | Tailscale client and `tailscaled` | `github.com/tailscale/tailscale` (no, no) | tailscale.com is the repo homepage; pkgs.tailscale.com links back | `main` `aeb0f740f509cbfa4655453c5583868ed8835cd7` (2026-12-04) | `v1.106.4`, 2026-12-04 | BSD-3-Clause | pushed 2026-12-05 [verified-api] |
| 3 | Headscale | `github.com/juanfont/headscale` (no, no) | headscale.net docs name maintainers Kristoffer Dalby and Juan Font. It is **independent of Tailscale Inc.** [verified-docs] | release tag | `v0.29.8`, 2026-11-26 | BSD-3-Clause | pushed 2026-12-05 |
| 4 | NetBird | `github.com/netbirdio/netbird` (no, no) | netbird.io is the repo homepage | `main` `9e77c1e457d19f066f2552c761d80c769ab958d4` (2026-12-03) | `v0.84.1`, 2026-12-01 | **Mixed**: BSD-3-Clause, except `management/`, `signal/`, `relay/` and `combined/`, which are **AGPL-3.0** (root `LICENSE`) | pushed 2026-12-04 |
| 5 | ZeroTier | `github.com/zerotier/ZeroTierOne` (no, no), default branch `dev` | zerotier.com is the repo homepage | `dev` `LICENSE.txt` | `1.16.2`, 2026-05-28 | **Mixed**: MPL-2.0 for `node/`, `osdep/`, `service/` and most code; `nonfree/` is **source-available, not open source** | last push 2026-09-03, slower |
| 6 | Nebula | `github.com/slackhq/nebula` (no, no) | nebula.defined.net docs (Defined Networking, maintainers) | `master` `514f8b0aa4cfbb1410ab97f1ab5245497ec5f502` | `v1.12.0`, 2026-10-29 | MIT | pushed 2026-12-04. The mobile app `DefinedNet/mobile_nebula` (`v0.12.0`) has **no licence file detected by the API**, so its licence is unverified. |
| 7 | WireGuard for Windows | `github.com/WireGuard/wireguard-windows` (no, no) | wireguard.com/install is the homepage | `master` `6ece77bc487c8aa697e3c092197621c4f3e5ccb8` (2026-09-22) | tag `v1.1.1` `f0605c3e…` (no GitHub "release" objects) | MIT | pushed 2026-09-26 |
| 8 | cloudflared | `github.com/cloudflare/cloudflared` (no, no) | the repo homepage is developers.cloudflare.com | `master` `60656a9c731ec9e4e74de1f93ff32c826cde05d4` (2026-12-04) | `2026.12.0`, 2026-12-03 | Apache-2.0 | pushed 2026-12-04 |
| 9 | Microsoft Dev Tunnels | `github.com/microsoft/dev-tunnels`: SDKs only (MIT). The `devtunnel` CLI and the relay are Microsoft services. [inferred: no CLI source found in the SDK repo] | learn.microsoft.com | n/a | `java-v0.5.0` (SDK) | MIT for the SDKs; the service is proprietary | active |

**Advisories.** No project-specific CVE review was done for this comparison. Before adopting the chosen client, check
https://tailscale.com/security-bulletins and the repository's GitHub Security tab. [gap]

## 2. Findings per option

### (1) Tailscale Personal with the official Windows client

- **Admin.** Installation needs administrator rights: a service, the Wintun driver and HKLM policy. Day-to-day
  `tailscale up` and `tailscale serve <port>` need **no** elevation. Serving files or paths does need admin.
  [verified-source `ipn/localapi/serve.go:80-108`, `ipn/ipnserver/server.go`; details in `tailscale-personal-setup.md`
  §2-3]
- **TLS and certificates.** Serve terminates TLS on the workstation with an automatic Let's Encrypt certificate for
  `<machine>.<tailnet>.ts.net`. This is the only option here that provides a **phone-trusted HTTPS certificate with
  no public hostname and no plaintext at any third party**.
- **Host and port.** It preserves `Host` and proxies to a fixed loopback port.
- **Inbound traffic.** It is handled inside tailscaled's netstack, so no Windows Firewall rule is needed.
  [verified-source `wgengine/netstack/netstack.go`]
- **Phones.** iOS 16+ and Android 8+ apps. [verified-docs KB 1020/1079]
- **NAT traversal.** Direct UDP where possible. Otherwise traffic goes through DERP relays over HTTPS/443, still
  end-to-end encrypted with WireGuard. [verified-docs]
- **Corporate VPN.** Risks come from tunnel-all routing, a 100.64.0.0/10 overlap, or blocked UDP or DERP. Tailscale's
  other-VPNs page has no Cisco-specific guidance, so this must be tested. [verified-docs KB 1105; Cisco behaviour
  untested]
- **Cost.** $0 on Personal (6 users, unlimited devices). The plan is "only suitable for non-commercial use", which
  is the owner's call. [verified-docs pricing]

### (2) Open-source `tailscaled` in userspace-networking mode, run as the user

**Whether it can run on Windows without admin.** Technically yes, from v1.104.0 onwards, but only through a
developer mode. [verified-source]
- `--tun=userspace-networking` exists on all platforms. On Windows the default is a TUN device named `Tailscale`.
  The flag help still calls userspace mode "(beta)" (`cmd/tailscaled/tailscaled.go:216`).
- **Without the Windows service manager**, `tailscaled.exe` runs the IPN server directly in the foreground
  (`tailscaled.go:509-597`).
- **The blocker before v1.104 was the LocalAPI pipe.** Its default name is
  `\\.\pipe\ProtectedPrefix\Administrators\Tailscale\tailscaled`, and only administrators can create pipes under
  that prefix (`paths/paths.go:24-28`).
- **Commit `b4e3a529`** (2026-09-28, Brad Fitzpatrick, "cmd/tailscaled, safesocket: add --windows-mode=dev") added
  `--windows-mode=dev`. It listens on `\\.\pipe\tailscale-<user SID>`, accepts only that user, and the CLI falls back
  to that pipe (`tailscaled.go:225,355-385,605-612`; `client/local/local.go:136-151`;
  `safesocket/pipe_windows.go`).
- The commit message says it is so that people can "work on tailscaled.exe+tailscale.exe in a terminal easily during
  development, as either an admin or non-admin".
- The flag first appears in tag **v1.104.0**: it is absent in v1.102.0 and present in v1.104.0 and v1.106.4
  (checked by fetching `cmd/tailscaled/tailscaled.go` at each tag).
- Even so, the product feature request remains **open**: issue #2791 "Windows: Install/run Tailscale in user mode
  (without admin privileges)", opened 2021. [verified-api]

**What it needs.**
- **A user-writable `--statedir`.** The Windows default state path is `%ProgramData%\Tailscale\…`
  (`paths/paths.go:108`).
- **The `--statedir` is also where certificates go.** The Serve HTTPS certificate store needs `TailscaleVarRoot`,
  which comes from `--statedir` (`feature/acme/certstore.go:69-78`).
- **There is no official standalone binary.** pkgs.tailscale.com publishes only `.exe` and `.msi` *installers* for
  Windows (v1.106.4). [verified-docs]
- **Getting binaries means one of two things:**
  - building from source with a Go toolchain, which itself has to be obtained; or
  - extracting the signed binaries from the MSI.
- Either way, code from outside the organisation's normal software path would run on the managed device.
- No step-by-step is given here, on purpose (see the policy note below).

**Does `tailscale serve` work with it?** Yes. [verified-source]
- In userspace mode netstack handles every inbound TCP connection to the node's own addresses
  (`cmd/tailscaled/netstack.go:42`, `ProcessLocalIPs = onlyNetstack`).
- It first asks `LocalBackend.TCPHandlerForDst`, which is the Serve handler (`wgengine/netstack/netstack.go:1753-1761`).
- Serve authorisation for a port proxy does not require admin (`ipn/localapi/serve.go:93-95`).
- `serve --bg` stores its config in the node's state, so it resumes when tailscaled restarts. [verified-docs KB 1242;
  assumed to apply the same way in userspace mode, inferred]

**Security difference from option 1.** [verified-source `netstack.go:1779-1823`]
- In userspace mode, an inbound TCP connection to the node's Tailscale IP on a port **without** a Serve handler is
  **forwarded to `127.0.0.1:<port>`**.
- This means every loopback-only service on the workstation becomes reachable from any tailnet peer the access
  policy allows. That includes the NEXUS gateway's plain-HTTP port and the supervisor API.
- **Mitigations:**
  - The §6 grant in `tailscale-personal-setup.md` (phone → `tcp:443` only) blocks this at the packet filter.
    [inferred: the filter runs before netstack]
  - Both NEXUS servers reject any Host that is not allow-listed (`gateway.py:282-317`; `api.py:435-436`, which also
    requires a bearer token).
- **The access policy is mandatory**, not optional, for this option.

**Limitations.**
- Nothing runs before logon: no service, so the node is reachable only while the owner's session runs it.
- Starting it at logon means a user-level autostart entry, which is itself a workstation change.
- There is no tray app.
- In userspace mode tailscaled does not add routes. Its sockets follow the OS default route (`netns.SetEnabled(false)`,
  `tailscaled.go:886`), so with AnyConnect connected, its traffic goes into the corporate tunnel. [verified-source;
  effect inferred]
- Client logs go to `log.tailscale.com`, as with option 1.

**Policy note (neutral).** Running a network daemon from user space on an Entra-managed workstation avoids the admin
gate that the organisation controls.
- Whether that is permitted is a **workstation-policy question for the owner and the organisation's IT**. This
  document does not recommend it as a way around policy.
- Endpoint controls on the device (for example application control or EDR) may also block or flag it. [inferred]

### (3) Headscale (self-hosted control server)

- **Needs a server.** The docs require "a server with a public IP address", Linux or BSD, TCP/443 and optionally
  UDP/3478 for embedded DERP. [verified-docs headscale.net requirements]
- **Hosting cost.** The workstation cannot host it. That means a VPS (typically a few USD a month [claim]) or a
  provider's free tier, plus a domain or DNS name and TLS. The owner then has a server to patch.
- **Clients.** It uses the **official Tailscale clients**, so the Windows install still needs admin, or option 2's
  user-mode question applies.
- **Features.** The headscale feature list marks **Serve and Funnel as unsupported** (issues #1234, #1040) and does not
  list Tailscale HTTPS certificates. [verified-docs headscale.net features] So NEXUS would lose the automatic
  ts.net certificate and would have to provide TLS itself. [inferred]
- **Verdict.** It adds a server, cost and maintenance, removes the HTTPS advantage and does not solve the admin
  problem. **Reject** for this deployment.

### (4) NetBird

- **Licence.** Client BSD-3-Clause; self-hosted management, signal and relay are AGPL-3.0. That is fine to *run*;
  only copying that code into NEXUS would be constrained. [verified-source `LICENSE`]
- **Cloud free tier.** €0, "up to 5 users", "100 machines", access controls and social SSO. No non-commercial clause
  on the pricing page. [verified-docs netbird.io/pricing]
- **Windows admin.** "Silent installation writes to `C:\Program Files` and registers a Windows service, so it
  **requires an elevated administrator or `SYSTEM` context**". [verified-docs install/windows]
- **Userspace mode.** A netstack mode exists (`NB_USE_NETSTACK_MODE`, `client/iface/netstack/env.go`), but non-admin
  operation on Windows is not documented. The policy note from option 2 applies. [verified-source; unverified for
  Windows]
- **Phones.** iOS and Android apps exist. [verified-docs]
- **Missing piece.** NetBird has **no Serve equivalent and no automatic trusted HTTPS certificate**. NEXUS would need
  either to listen on the NetBird interface (which breaks the loopback-only rule) or to rely on local forwarding, and
  then to obtain its own certificate for the PWA. [inferred]
- **Verdict.** A credible open-source mesh, but strictly more NEXUS work than Tailscale and still admin-gated.
  **Second-tier.**

### (5) ZeroTier

- **Free plan.** "10 devices, one network", "one network admin", "**Personal, non-commercial use**". [verified-docs
  zerotier.com/pricing]
- **Licence.** Core MPL-2.0. The `nonfree/` tree is source-available, not open source. [verified-source `LICENSE.txt`]
- **Windows.** Needs a virtual network driver and service, so admin. [inferred]
- **Phones.** iOS and Android apps exist. [claim/vendor]
- **Missing piece.** No Serve or certificate equivalent; the same HTTPS gap as NetBird.
- **Verdict.** Same non-commercial question as Tailscale, a weaker licence position and more NEXUS work.
  **Reject.**

### (6) Nebula

- **Licence.** MIT. [verified-source]
- **Lighthouse.** Needs "lighthouses … whose IP addresses should not change" with inbound UDP 4242, which means a VPS
  with a public IP (cost and maintenance). [verified-docs quick start]
- **Windows.** A normal host needs a TUN device, so admin. The config's `tun.disabled` option only lets a
  *lighthouse* run "without root" (`examples/config.yml`). [verified-source]
- **Phones.** The Mobile Nebula app exists, but its licence was not determined.
- **Missing pieces.** No HTTPS or Serve equivalent. Manual certificate authority, keys and config per device.
- **Verdict.** **Reject** (server needed, admin needed, highest maintenance).

### (7) Plain WireGuard

- **Licence.** MIT for wireguard-windows. Official iOS and Android apps exist.
- **Admin.** Installation needs admin (service and driver). The `LimitedOperatorUI` HKLM key only lets members of
  "Network Configuration Operators" start and stop tunnels. [verified-docs `docs/adminregistry.md`]
- **Reachability.** One peer must accept inbound UDP. The workstation is behind corporate NAT and firewall, so in
  practice this needs a relay VPS with a public IP, or router port forwarding where the owner controls the router.
- **Missing pieces.** No NAT traversal and no HTTPS certificate.
- **Verdict.** **Reject.**

### (8) Cloudflare Tunnel + Access

- **Licence and binary.** cloudflared is Apache-2.0. The GitHub release ships a **standalone
  `cloudflared-windows-amd64.exe`** alongside the MSI. [verified-api]
- **Admin.** The connection is outbound-only. Only `service install` needs the service manager (admin). A
  `tunnel run --token` process (`cmd/cloudflared/tunnel/subcommands.go:42,854`) needs no driver, so a non-admin
  foreground process is feasible. The option-2 policy note applies equally: it is a user-run tunnel out of a managed
  network. [verified-source; non-admin inferred]
- **Free plan.** $0 "forever", "50 users", ZTNA (Access). [verified-docs cloudflare.com/plans/sase-zero-trust.md]
- **Domain.** Publishing needs "a website added to Cloudflare", that is, a domain whose DNS is on Cloudflare.
  [verified-docs create-remote-tunnel] Real cost: **a domain, typically about USD 10 a year** unless the owner
  already has one. [claim]
- **Encryption.** **Cloudflare terminates TLS at its edge and sees plaintext HTTP.** The hostname is **publicly
  resolvable**, with Access (identity login, email OTP or IdP) in front. This is not a private network path.
  [verified-docs/inferred]
- **Host header.** It is forwarded as the public hostname unless `httpHostHeader` overrides it; the original goes to
  `X-Forwarded-Host` (`ingress/origin_proxy.go:47-52`). So the gateway would need `--host <public name>`.
- **SSE.** `text/event-stream` responses are flushed (`connection/connection.go:34,43`). [verified-source]
- **NEXUS auth.** HMAC signing still applies end to end at the application layer. Access cookies inside an installed
  iOS PWA are a further qualification risk. [inferred]
- **Verdict.** Works without admin and is free apart from the domain, but it puts a third party in the plaintext path
  and creates a public endpoint. **Not recommended.** Consider it only if Tailscale is unacceptable outright and the
  owner accepts both properties.

### (9) Other options considered

- **Microsoft Dev Tunnels.**
  - Private to the creating account by default.
  - "TLS termination is done at service ingress", followed by "header rewriting".
  - Public preview, "not recommended for production workloads"; "for adhoc testing and development".
  - Proprietary relay; uses Microsoft or GitHub sign-in.
  - [verified-docs learn.microsoft.com dev-tunnels overview and security]
  - **Reject**: plaintext visible to the relay, preview status, and the organisation's tenant may restrict it.
- **Tailscale Funnel / ngrok / Quick Tunnels.** All give a public URL. **Reject** (a public endpoint; Quick Tunnels
  also have no SSE, per `architecture-options.md`).
- **`tsnet` or libtailscale embedded in NEXUS.** NEXUS is Python, and this needs a Go or C build. It raises the same
  policy question as option 2 and adds a native dependency. **Reject**, as in `architecture-options.md`.
- **Same-Wi-Fi LAN only.** No remote access, and a corporate LAN would expose the port. **Reject.**

## 3. Decision matrix

Key: ✔ good · ◐ partial or conditional · ✘ fails the requirement.

| Criterion | (1) Tailscale + official client | (2) userspace tailscaled | (3) Headscale | (4) NetBird | (5) ZeroTier | (6) Nebula | (7) WireGuard | (8) CF Tunnel + Access |
|---|---|---|---|---|---|---|---|---|
| Open-source client, verified repo | ✔ BSD-3 | ✔ BSD-3 (same repo) | ✔ BSD-3 (+ Tailscale clients) | ✔ BSD-3 / AGPL server | ◐ MPL + nonfree | ✔ MIT (mobile licence ?) | ✔ MIT | ✔ Apache-2.0 (service proprietary) |
| Windows without admin | ✘ install needs admin | ◐ yes technically (v1.104+, `--windows-mode=dev`); **policy decision** | ✘ (same clients) | ✘ documented admin | ✘ | ✘ | ✘ | ◐ yes technically (standalone exe); **policy decision** |
| iOS / Android | ✔ / ✔ | ✔ / ✔ (same apps) | ✔ / ✔ (Tailscale apps) | ✔ / ✔ | ✔ / ✔ | ✔ / ✔ | ✔ / ✔ | ✔ browser |
| NAT traversal with a corporate VPN | ◐ UDP or DERP over 443; test with AnyConnect | ◐ same; goes via the default route | ◐ needs own DERP | ◐ relay | ◐ | ◐ lighthouse/relay | ✘ needs inbound UDP | ✔ outbound 443 |
| Encryption | ✔ end-to-end WireGuard + TLS on the workstation | ✔ same | ✔ same | ✔ end-to-end WireGuard | ✔ end-to-end | ✔ end-to-end | ✔ | ✘ Cloudflare sees plaintext |
| Private (no public endpoint) | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✘ public hostname behind Access |
| Phone-trusted HTTPS for the PWA without NEXUS certificate work | ✔ Serve + ts.net certificate | ✔ | ✘ (Serve/certs unsupported) | ✘ | ✘ | ✘ | ✘ | ✔ (Cloudflare certificate) |
| Access control | ✔ grants, device approval, tailnet lock | ✔ same; the grant is **mandatory** (loopback forwarding) | ✔ policy | ✔ policies | ◐ | ✔ certificate groups | ◐ keys | ✔ Access policies |
| External dependencies | Tailscale SaaS | Tailscale SaaS | own VPS | NetBird cloud or VPS | ZeroTier SaaS | own VPS | own VPS or router | Cloudflare + domain |
| Real cost | $0 (non-commercial question) | $0 (same) | VPS + domain | $0 cloud | $0 (non-commercial) | VPS | VPS/router | ~$10/yr domain |
| Owner maintenance | low | medium (manual start, manual updates) | high | low to medium | low | high | high | medium |
| NEXUS fit (Host, fixed port) | ✔ Host preserved; `--host` + fixed `--port` (D56) | ✔ same | ◐ needs NEXUS TLS | ◐ needs NEXUS TLS + non-loopback or forwarding | ◐ same | ◐ same | ◐ same | ◐ `--host <public>`; Access-cookie risk in PWA |
| **Verdict** | **Recommended** | **Fallback (policy-gated)** | reject | second-tier | reject | reject | reject | not recommended |

## 4. Recommendation

**Recommended route: (1) Tailscale Personal with the official Windows client.**
- Install it through an administrator or the organisation's IT, using the owner's *personal* identity, with Serve
  terminating HTTPS on the workstation and proxying to the loopback gateway.
- It is the only option that meets all of the following at once:
  - an end-to-end encrypted private path;
  - NAT traversal with a 443 fallback;
  - a phone-trusted certificate with no public hostname and no plaintext at a third party;
  - fine-grained access control on the free plan;
  - zero NEXUS-side TLS work;
  - $0 cost.
- Its single blocker is the **admin install**, which is the organisation's to grant.

**Fallback: (2) open-source `tailscaled` in userspace mode, run by the owner.**
- Use it only if the owner and IT **explicitly decide** that a user-run network daemon is acceptable on this
  workstation while an admin install is not.
- It keeps the same tailnet, Serve, ts.net certificate and NEXUS integration.
- It costs a developer-mode flag, manual start at logon, binaries obtained outside an installer, and a *mandatory*
  port-443-only grant, because of loopback forwarding.
- If neither is permitted, there is no compliant no-admin private route. The honest outcome is "no remote access from
  this workstation". Cloudflare Tunnel is a non-private alternative the owner could choose knowingly (§2 (8)).

## 5. Owner actions for the recommended route

The full detail, the policy JSON and rollback are in `tailscale-personal-setup.md` ("OWNER ACTION LIST"). Summary:

| # | Action | Marker |
|---|---|---|
| 0a | Confirm with the organisation that Tailscale may be installed on this Entra-managed workstation and joined to a personal tailnet, and that it coexists with Cisco Secure Client | **policy decision** |
| 0b | Confirm the use is "non-commercial" under the Personal plan terms (or ask Tailscale) | **policy decision** |
| 1 | Create the tailnet at login.tailscale.com with a **personal** identity (not the employer account). No trial, no billing. | **web console** |
| 2 | Install the official client (`tailscale-setup-1.106.4*.exe/msi` from tailscale.com/download/windows) | **admin** (or IT deployment) |
| 3 | Log in on the workstation (tray > Log in, or `tailscale up`) | no admin |
| 4 | Rename the machine to a neutral name (e.g. `nx1`) **before** enabling HTTPS | **web console** (or `tailscale set --hostname`, no admin) |
| 5 | Install Tailscale on the phone, sign in with the same identity, accept the VPN profile | **phone** |
| 6 | Enable device approval; approve only the two devices; leave key expiry on | **web console** |
| 7 | Replace the allow-all policy with the phone → workstation `tcp:443`-only grant, with no `funnel` nodeAttr and no SSH | **web console** |
| 8 | Enable MagicDNS, then HTTPS certificates | **web console** |
| 9 | Start NEXUS's gateway on its fixed port, then `tailscale serve --bg --https=443 http://127.0.0.1:<port>`; check `tailscale funnel status` shows nothing | no admin |
| 10 | Test with AnyConnect both connected and disconnected, from the phone on mobile data | **phone** |
| 11 | Pair the phone in NEXUS (`dcc remote pair` → open the link in the installed PWA → `dcc remote confirm`) | no admin + **phone** |

**If the fallback is chosen instead:**
- Steps 2-3 change and every other step is the same. Step 7 becomes mandatory before any `serve`.
- The method for obtaining and starting the user-mode binary must be settled within whatever the organisation
  approves. It is deliberately not specified here.

## 6. What NEXUS must implement

Already done (D56): `dcc remote serve --host <name>.<tailnet>.ts.net` (repeatable, validated) and an explicit `--port`.

Still needed:
1. **A persisted fixed gateway port and host.** Store the chosen port (e.g. 8787) and the ts.net host in the remote
   config. `dcc remote serve` then needs no flags, and a reboot does not break the Serve mapping.
   - Tests: the configured ts.net host passes (the legitimate path, D26); `100.x.y.z`, `localhost:<other>` and an
     unknown name return 421.
2. **A read-only `dcc remote doctor`.**
   - Report whether `tailscale.exe` exists, run `tailscale serve status --json` and `tailscale funnel status`, and
     check that the Serve target equals the gateway's port and that no Funnel is configured.
   - NEXUS **never** installs, starts, configures or tunnels on its own. It only reads status and prints the owner
     steps.
3. **An optional secondary identity check.** If configured, compare the `Tailscale-User-Login` header with the
   owner's login and record it in `audit.jsonl`. The HMAC device signature remains the authorisation (D52). This is
   safe only because the gateway is loopback-only, so the header cannot be forged.
4. **SSE and WebAuthn qualification through Serve on a real phone on mobile data** (B12/R5), recorded in EVIDENCE
   with the Tailscale version.
5. **For the fallback:**
   - Document and test that the gateway's plain-HTTP port is not usable through the tailnet's loopback forwarding.
     The Host allow-list already returns 421 for `Host: 100.x…`; add an explicit test for it.
   - The supervisor API keeps its loopback Host check and bearer token (`api.py:435`).
   - Keep the invariant that NEXUS opens no non-loopback listener.

## 7. Open points

- **Advisory review:** Tailscale security bulletins and the GitHub Security tab were not reviewed in this pass.
- **Cisco Secure Client:** coexistence depends on the employer's VPN profile and can only be tested.
- **Userspace on Windows:** the developer mode has not been exercised. Whether DNS and router cleanup at startup
  (`tailscaled.go:568-569`) is harmless without admin is inferred, not tested.
- **Cloudflare:** the cost of a domain and Access behaviour inside an installed iOS PWA were not verified.
- **Licence gaps:** the Mobile Nebula licence is unverified. ZeroTier's Windows admin requirement is inferred.

## Sources (read 2026-12-05)

- Tailscale:
  - source at `aeb0f740f509cbfa4655453c5583868ed8835cd7`: `cmd/tailscaled/tailscaled.go`, `cmd/tailscaled/netstack.go`,
    `cmd/tailscaled/tailscaled_windows.go`, `paths/paths.go`, `client/local/local.go`, `safesocket/pipe_windows.go`,
    `wgengine/netstack/netstack.go`, `ipn/localapi/serve.go`, `feature/acme/certstore.go`
  - commit `b4e3a5299c6f1716fbe2a5bd3c43f90fe53d97ce`
  - issue https://github.com/tailscale/tailscale/issues/2791
  - https://tailscale.com/kb/1112/userspace-networking (validated 2025-11-12)
  - https://pkgs.tailscale.com/stable/
  - the pages listed in `tailscale-personal-setup.md`
- Headscale: https://headscale.net/stable/ · …/setup/requirements/ · …/about/features/
- NetBird: https://netbird.io/pricing · https://docs.netbird.io/get-started/install/windows · `LICENSE` and
  `client/iface/netstack/env.go` at `9e77c1e457d19f066f2552c761d80c769ab958d4`
- ZeroTier: https://www.zerotier.com/pricing/ · `LICENSE.txt` (branch `dev`)
- Nebula: https://nebula.defined.net/docs/guides/quick-start/ · `examples/config.yml` at `514f8b0a`
- WireGuard: `docs/adminregistry.md` (wireguard-windows `master`)
- Cloudflare:
  - https://www.cloudflare.com/plans/sase-zero-trust.md
  - https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/
  - …/downloads/
  - cloudflared source at `60656a9c`: `ingress/origin_proxy.go`, `connection/connection.go`,
    `cmd/cloudflared/tunnel/subcommands.go`
- Microsoft: https://learn.microsoft.com/en-us/azure/developer/dev-tunnels/overview · …/security
- GitHub REST API (`/repos/<owner>/<repo>`, `/releases/latest`, `/tags`, `/commits`) for every repository in §1
- NEXUS: `src/command_center/gateway.py:282-317,423-427`; `src/command_center/api.py:435-436`;
  `src/command_center/dcc.py:660-736`; `docs/DECISIONS.md` D52, D56
