# Tailscale Personal as the NEXUS Mobile private-network route — setup research

Research date **2026-12-05**. This responds to owner mandate DEC2 §1
(`docs/product/mandates/2026-12-05-DEC2-owner-decisions-mobile-bionic-codex-antigravity.md`). It builds on
`docs/research/mobile/architecture-options.md` (§2 "Tailscale + Serve", R3) and `threat-model.md`. The gateway it
fronts is D52 (`src/command_center/gateway.py`, `dcc remote serve`).

Labels used below:
- **[verified-docs]**: an official Tailscale page, with its "last updated/validated" date as shown on 2026-12-05.
- **[verified-source]**: Tailscale's open-source client, `github.com/tailscale/tailscale`, read at `main` commit
  `aeb0f740f509cbfa4655453c5583868ed8835cd7`. The latest release is `v1.106.4`, published 2026-12-04.
- **[verified-local]**: a read-only command run on this workstation on 2026-12-05.
- **[claim]**: a community or third-party statement.
- **[inferred]**: our own reasoning.

Method limits:
- Nothing was installed, signed up for, started, stopped or changed.
- No Tailscale account was used.
- Official pages were read through a fetch tool that summarises them. Text shown in quotation marks is what the tool
  returned as verbatim. Before relying on a wording, re-check it on the live page.

---

## 1. Personal plan: limits and terms

| Fact | Evidence |
|---|---|
| Price $0, **"Up to 6 users"**, **"Unlimited user devices"**. Description: "For individuals who want to securely connect devices, servers, or software. Access nearly all of Tailscale's offerings and products for free, indefinitely." | [verified-docs] https://tailscale.com/pricing |
| Pricing FAQ ("What is the difference between business and personal use?"): **"Our Personal plan is for individuals who want to use Tailscale at home. This is a free plan and is only suitable for non-commercial use of Tailscale."** Examples given: "building a homelab or home VPN, playing games with friends, …" | [verified-docs] pricing FAQ |
| "If you create a tailnet with a public domain, such as Gmail, Apple, or a personal GitHub account, it's treated as personal use. These tailnets are automatically enrolled in the free Personal plan." A custom domain "is considered business use" and enrolls you in a trial. Also: "If you signed up with a custom domain but you're using Tailscale for personal use, you don't need an Enterprise plan." | [verified-docs] pricing FAQ |
| Terms of Service (last updated **2026-08-25**). Licence grant: use of the Services "solely for your own personal use or internal business purposes". Restrictions: you may not "commercially exploit any part of the Services" or "frame, mirror, sell, resell, rent or lease use of the Services". | [verified-docs] https://tailscale.com/terms |

What this does and does not establish:
- **The user count is confirmed.** Six users is far more than single-owner operation needs (one user, two or more
  devices).
- **The terms do not define "non-commercial".**
  - The Personal plan is described as being for use "at home" and as "only suitable for non-commercial use".
  - A sole developer using a personal tailnet to reach his own personal tool fits the examples Tailscale gives
    (homelab, home VPN). [inferred]
- **Three facts could change that reading, and Tailscale's pages do not resolve them:**
  - if NEXUS is sold or otherwise exploited commercially;
  - if the owner uses the tailnet for employer work;
  - the workstation itself is an employer-managed device (§10).

  Whether the use counts as "non-commercial … at home" is **the owner's determination**. This document does not
  claim that it does. If in doubt, ask Tailscale (sales/support) before relying on the plan.
- **Sign-in identity matters.** Signing in with a public identity provider (personal Google, Apple, Microsoft or
  GitHub account) puts the tailnet on Personal automatically. Signing in with an employer (custom-domain) identity
  starts a business trial instead. So the owner should sign in with a **personal** identity, not the employer
  Entra/Microsoft 365 account. [verified-docs pricing FAQ; inferred recommendation]

## 2. Windows install requirements (administrator / UAC)

| Fact | Evidence |
|---|---|
| Supported: "Windows 10 or later or Windows Server 2016 or later". Installers: `.exe` (32- and 64-bit) or `.msi`. Steps: run the installer, find the tray icon, then "Log in". | [verified-docs] https://tailscale.com/kb/1022/install-windows (2025-11-21) |
| The MSI is installed with `msiexec /i <path_to_tailscale_msi.msi>`. Its properties (e.g. `TS_UNATTENDEDMODE` = always/never/user-decides, `TS_NOLAUNCH`, `TS_INSTALLUPDATES`) "are stored in the `HKEY_LOCAL_MACHINE\SOFTWARE\Policies\Tailscale` registry key". | [verified-docs] https://tailscale.com/docs/install/windows/msi (2026-01-05) |
| **Neither install page explicitly states that administrator rights are required.** | [verified-docs], both pages |
| The client runs as a Windows service. `tailscaled` recognises the Windows LocalSystem identity (`isLocalSystem`), and the Windows tray app is only the GUI client of that service. | [verified-source] `ipn/ipnserver/actor.go` |
| Tailscale staff (2021): "It's always required admin permissions to install". | [claim] https://forum.tailscale.com/t/tailscale-on-windows-in-user-mode/896 |

Conclusion: **installation needs an administrator / UAC elevation.**
- Windows only lets administrators create a system service, install the virtual network adapter driver, or write
  HKLM. [inferred from the service, the HKLM policy key and OS rules; not stated on the install page]
- **There is no supported non-admin path for the full client.**
- The only non-admin route is a user-space embedded node (`tsnet`, or TailBox built on it). It provides proxies
  only: no inbound Serve to a phone without your own code. `architecture-options.md` already rejects it, because on
  a managed workstation it would bypass the device's network controls.

## 3. After install: is elevation needed again?

| Question | Answer | Evidence |
|---|---|---|
| `tailscale up` / `login`, `set`, `serve` (proxy mode) from a normal console? | **No elevation needed.** On Windows, LocalAPI permissions are `return true, true` (read/write) for any user allowed to connect. A connection is refused only if another Windows user is currently using Tailscale ("Tailscale already in use by …"). | [verified-source] `ipn/ipnserver/server.go` `Permissions()` and `checkConnIdentityLocked()` |
| Does `tailscale serve` need admin? | **Only for serving files, directories or Unix sockets.** The source refuses with "must be a Windows local admin to serve a path or Unix socket" only when the config `HasPathHandler()` or serves a Unix socket. Reverse-proxying to a port is allowed for the normal user. The CLI reference says: "Root access required for files, directories, or Unix sockets; port forwarding does not require elevated privileges." | [verified-source] `ipn/localapi/serve.go` `authorizeServeConfigForGOOSAndUserContext()`; [verified-docs] https://tailscale.com/kb/1080/cli (2026-12-03), https://tailscale.com/kb/1312/serve (2026-01-20) |
| Is the service per machine? | Yes. There is one `tailscaled` service per machine. Its configuration belongs to the Windows user who logged in, and while that user is connected, other Windows users are blocked. | [verified-source] `server.go`; [verified-docs] run-unattended |
| Does unattended mode matter? | Without it: "When the user signs out or the device restarts, Tailscale disconnects until a user logs in again." With it, the client stays connected with no interactive session, and "The Windows account that activated it owns the Tailscale configuration on that device." It is enabled with `tailscale set --unattended=true` or tray > Preferences > Run unattended, and the MSI can force it on or off (`TS_UNATTENDEDMODE`). | [verified-docs] https://tailscale.com/docs/how-to/run-unattended (2026-09-25) |
| Locked workstation | Locking the screen does not sign the user out, so Tailscale stays connected. [inferred; the docs do not discuss locking] The NEXUS gateway runs as the owner's own process, so after a reboot nothing is served until the owner signs in, whatever Tailscale's mode. **Recommendation: leave unattended mode off.** It would only keep the node reachable while NEXUS is not running anyway. | [inferred] |

## 4. `tailscale serve`: syntax, persistence, scope

**What the docs say** [verified-docs] (https://tailscale.com/kb/1242/tailscale-serve, 2026-01-26; CLI reference
2026-12-03):
- Forms: `tailscale serve localhost:3000` (HTTPS by default), `tailscale serve 3000`, and
  `tailscale serve --http=80 localhost:3000`.
- **`--bg`**: "it runs persistently in the background until you disable it. When you reboot the device or restart
  Tailscale … Serve automatically resumes sharing." Without `--bg`, Serve stops when the command exits.
- Management:
  - `tailscale serve status`
  - `tailscale serve reset` clears everything.
  - Disable one mapping by appending `off`: `tailscale serve --https=443 localhost:3000 off`.
- **Serve is tailnet-only.** "For public internet exposure, use `tailscale funnel` instead." Funnel "is disabled by
  default", needs the `funnel` nodeAttr, and only listens on 443, 8443 or 10000. "The same port number cannot be
  used for Serve and Funnel at the same time … whichever command you run last" wins. (https://tailscale.com/kb/1223/funnel,
  2026-01-20)
- New tailnets start with an "allow all" policy, and the policy shown in the web UI by default includes
  `"nodeAttrs": [{"target": ["autogroup:member"], "attr": ["funnel"]}]`. In other words, **any member may turn
  Funnel on until that block is removed.** [verified-docs search result from tailscale.com Funnel and policy pages;
  confirm in your own console]

**Recommended command for NEXUS**, run from a normal console with no elevation (`<port>` is the fixed gateway port,
§11):
```
"C:\Program Files\Tailscale\tailscale.exe" serve --bg --https=443 http://127.0.0.1:<port>
```
- Use `127.0.0.1` rather than `localhost`, because the gateway binds IPv4 loopback only
  (`gateway.py:414`). [verified-source NEXUS]
- The install path is the default one. [inferred; Tailscale was not installed here to confirm]

**Behaviour that matters to the gateway** [verified-source] (`ipn/ipnlocal/serve.go`):
- tailscaled terminates TLS itself. The certificate is fetched in-process (`GetCertPEM`) during the TLS handshake,
  so no `tailscale cert` file handling is needed.
- The proxy **preserves the incoming Host header** (`r.Out.Host = r.In.Host`), so the gateway sees
  `Host: <machine>.<tailnet>.ts.net`.
- It sets `X-Forwarded-Host`, `X-Forwarded-Proto: https` and `X-Forwarded-For`, plus
  `Tailscale-User-Login` / `-Name` / `-Profile-Pic`.
- It strips any client-supplied copies of those identity headers.
- The vendor advises that the backend listen on localhost only, so those headers cannot be forged. That is already
  true for D52. [verified-docs KB 1312]

## 5. MagicDNS, HTTPS certificates, Certificate Transparency

- Enable HTTPS in the admin console under **DNS**: enable MagicDNS (required), then "Enable HTTPS" under HTTPS
  Certificates.
- When enabling it you must acknowledge that "machine names and your tailnet DNS name will be published on a public
  ledger". The vendor warns: "**Do not enable the HTTPS feature if any of your machine names contain sensitive
  information.**"
- Certificates come from Let's Encrypt via DNS-01, with a 90-day expiry. Serve renews them automatically because it
  fetches on demand. [verified-docs https://tailscale.com/kb/1153/enabling-https (2025-12-10); renewal by Serve
  inferred from source]
- Renaming: Machines > menu > "Edit machine name". Untick "Auto-generate from OS hostname" so a hostname change does
  not rename it back. "If MagicDNS is enabled … editing the machine name also edits the MagicDNS domain name."
  The CLI alternative is `tailscale set --hostname=<name>`. [verified-docs https://tailscale.com/kb/1098/machine-names
  (2026-01-05)]

**Recommendation:** rename the workstation **before** enabling HTTPS to a neutral, non-identifying name such as
`nx1`. Avoid the Windows hostname (often an employer asset tag), the employer's name, and "nexus".
- Once a name appears in CT logs it stays public.
- The tailnet DNS name (`tailXXXX.ts.net`) is also published. Whether it can be changed was not verified (the
  machine-names page does not cover it).

## 6. Access policy on Personal: only the owner's phone may reach the workstation's port 443

Available on Personal [verified-docs]:
- **Device approval**: "available for all plans". Enable it under Device management (requires the Owner, Admin or
  IT admin role). https://tailscale.com/kb/1099/device-approval (2026-01-05)
- **Key expiry**: 180 days by default for new domains. Machines > menu > "Disable Key Expiry" turns it off per
  device. On expiry, "connections to/from the given endpoint will stop working".
  https://tailscale.com/kb/1028/key-expiry (2026-01-05)
- **Grants**: deny-by-default once you replace the allow-all policy.
  - `src` may be a user, group, tag, autogroup, CIDR/IP, a **host alias**, or ipset.
  - `ip` may be `"tcp:443"`.
  - https://tailscale.com/kb/1324/grants (2026-07-24); https://tailscale.com/docs/reference/syntax/grants
    (validated 2026-01-05); https://tailscale.com/kb/1337/policy-syntax (2026-04-08)
- **Tailnet lock**: Personal and Enterprise only.
  - Needs **at least two signing nodes**. Windows can sign (CLI or app) and iOS can sign (QR/URL), but "Android
    cannot serve as a signing node".
  - It generates ten disablement secrets: "If you lose your disablement secrets … the tailnet cannot be recovered."
  - https://tailscale.com/kb/1226/tailnet-lock (2025-12-02)

**Policy to paste** (admin console > Access controls). It replaces the default allow-all. Fill in the two 100.x
addresses shown on the Machines page after both devices have joined.
```jsonc
{
  // NEXUS Mobile: only the owner's phone may open HTTPS to the workstation. Nothing else is allowed.
  "hosts": {
    "nx-workstation": "100.x.y.z/32",  // workstation's Tailscale IPv4 (Machines page)
    "nx-phone":       "100.a.b.c/32"   // owner's phone Tailscale IPv4
  },
  "grants": [
    { "src": ["nx-phone"], "dst": ["nx-workstation"], "ip": ["tcp:443"] }
  ],
  // No Funnel for anyone: the default "funnel" nodeAttr is removed on purpose.
  "nodeAttrs": [],
  // No Tailscale SSH.
  "ssh": [],
  "tests": [
    { "src": "nx-phone", "accept": ["nx-workstation:443"], "deny": ["nx-workstation:22", "nx-workstation:3389", "nx-workstation:80"] }
  ]
}
```

Notes on the policy:
- **Why it uses IPs and not users.** A user-based `src` would let every device of that account (a future laptop,
  a tablet) reach the workstation. Host aliases pin access to the phone. [inferred]
- **Why the workstation is not tagged.** Tagging it would remove user ownership and change key-expiry behaviour.
  The trade-off is that a node's 100.x address changes if the device is deleted and re-added, so the policy must
  then be edited. [inferred]
- **The workstation appears in no `src`.** So it cannot initiate connections to other nodes, which limits pivoting
  if it were compromised. Return traffic of connections the phone opened is still allowed. [inferred from
  deny-by-default and stateful filtering]
- **MagicDNS needs no grant.** Each client answers it locally at 100.100.100.100. [inferred]
- **Check `tests` when saving.** Using a host alias as `src` in `tests` is not confirmed by the pages read, and the
  console validates the policy when you save it. If it rejects that, use the owner's login as `src` and keep only
  the `deny` assertions.
- **Recommended settings:**
  - device approval **on**;
  - key expiry **left on** for the phone and workstation (re-authenticate about every 180 days; the iOS app sends a
    push before expiry);
  - tailnet lock **optional, deferred**. Only consider it with an iPhone plus the workstation as signers, and with
    the disablement secrets stored offline.

## 7. Phone side

- **iOS**: "iOS 16.0 or later", from the App Store. Sign in with the **same** identity as the workstation, then
  "accept the prompts to install a VPN configuration, and allow push notifications". [verified-docs
  https://tailscale.com/kb/1020/install-ios (2025-02-21)]
- **Android**: "Android 8.0 or later", from Google Play. "Get Started", accept the VPN and notification prompts,
  then sign in. [verified-docs https://tailscale.com/kb/1079/install-android (2026-01-05)]
- "Not all devices support using multiple VPNs simultaneously", with iOS and Android cited as examples. A work VPN
  profile on the phone would compete with Tailscale. [verified-docs https://tailscale.com/kb/1105/other-vpns
  (2026-01-12)]
- **For the NEXUS PWA:**
  - Open `https://<name>.<tailnet>.ts.net/app/` with Tailscale connected.
  - On iOS, add it to the Home Screen and pair *inside* the installed app (`architecture-options.md` §1).
  - `ts.net` is on the Public Suffix List, so each machine is its own site. [verified-source PSL, per
    architecture-options]

## 8. Windows Firewall

- The client programs the Windows Filtering Platform itself. It adds rules allowing "all traffic in and out of our
  VPN interface" and needs no user-created rules. [verified-docs blog https://tailscale.com/blog/windows-firewall,
  2021-08-13; older post, mechanism still present in source `wgengine/router` (not re-read)]
- **Serve does not depend on Windows Firewall inbound rules.** With a TUN device, inbound TCP to the node's own
  Tailscale IP on a Serve port is intercepted in tailscaled's user-space netstack (`shouldProcessInbound` →
  `ShouldInterceptTCPPort`). It never reaches the Windows TCP stack, and tailscaled then dials `127.0.0.1:<port>`
  over loopback. [verified-source `wgengine/netstack/netstack.go`]
- **No owner firewall change is needed, and NEXUS must not open any non-loopback listener.** [inferred]
- The client may fail to mark its adapter as a Private network on managed devices. The vendor has a page on that
  error ("Windows network configuration failed"). [verified-docs, title seen in search; not read in full]

## 9. Security considerations

**What Tailscale can see** [verified-docs https://tailscale.com/privacy-policy (2026-08-25); https://tailscale.com/kb/1011/log-mesh-traffic (2026-01-05)]:
- The coordination server receives "device name; relevant operating system type; host name; IP address;
  cryptographic public key; user agent …; date and time of access".
- Clients stream logs to `log.tailscale.com`, including "open and close events for every inter-machine connection".
- "Tailscale does not process, or have the ability to access, the content of User traffic data transmitted through
  the Tailscale Solution, which is fully end-to-end encrypted." TLS for Serve also terminates on the workstation.
- Network flow logs in the console are Premium/Enterprise only.
- Client logging can be disabled on Windows only via the `TS_NO_LOGS_NO_SUPPORT` environment variable (a
  system-level change, which would need admin). "Tailscale may not be able to provide technical support" if you do.
- **Recommendation:** do not disable logging. NEXUS's own audit (`<data root>/remote/audit.jsonl`, D52) remains the
  authoritative record.

**The trust boundary is unchanged** (D52, threat model):
- Tailnet membership is not authorization. Every request must still carry the paired device's HMAC signature.
- The Tailscale identity header is at most a secondary signal.
- If the control plane were compromised, a node could be added. Application pairing still blocks it, and tailnet
  lock would block that node at the network level.

**Employer workstation:** this machine is an employer-managed device (§10). Whether the employer's policies allow
installing third-party VPN/mesh software, connecting it to a personal account, or relaying traffic into the device
is **the owner's responsibility to check**. NEXUS takes no position and must not work around such controls.

## 10. Read-only detection on this workstation (2026-12-05)

All commands below were read-only [verified-local].

| Check | Result |
|---|---|
| `where.exe tailscale` | not found |
| `C:\Program Files\Tailscale\`, `C:\Program Files (x86)\Tailscale\`, `C:\ProgramData\Tailscale`, `%LOCALAPPDATA%\Tailscale` | none exist |
| `sc.exe query Tailscale` | `1060: The specified service does not exist` |
| `HKLM:\SOFTWARE\Tailscale IPN`, `HKLM:\SOFTWARE\Policies\Tailscale` | absent |
| Network adapters | no Tailscale/Wintun adapter |
| **Tailscale installed?** | **No** |
| Current user in local Administrators (`whoami /groups`, `net localgroup Administrators`) | **No**. Administrators lists only `Administrator`. |
| Device join (`dsregcmd /status`) | `AzureAdJoined : YES`, DomainJoined NO, so Entra ID-joined and organisation-managed. OS: Windows 11 Enterprise 10.0.26200. |
| Other VPN software | Cisco Secure Client – AnyConnect VPN 5.1.19.1862 installed; service `csc_vpnagent` running |

Consequences:
- **The owner cannot install Tailscale from this account.** The install needs an administrator credential or an
  organisation-sanctioned deployment (for example through the device-management portal).
- Tailscale's other-VPNs page has no Cisco-specific guidance.
  - A corporate VPN can conflict if it uses the 100.64.0.0/10 CGNAT range or enforces tunnel-all / no-local-routing
    policies. [verified-docs KB 1105 for CGNAT; Cisco behaviour inferred, not tested]
  - Coexistence must be tested with the corporate VPN both connected and disconnected.

## 11. NEXUS-side gaps found (no code changed here)

1. **Host allow-list is not reachable from the CLI.**
   - Serve preserves `Host: <name>.<tailnet>.ts.net` (§4).
   - `GatewayServer` accepts `extra_hosts`, but `dcc remote serve` does not pass any
     (`src/command_center/dcc.py:660,731`).
   - Every request through Serve therefore gets **421 "unexpected host"** today.
   - Needed: a `--host <name>.<tailnet>.ts.net` option, or persisted config, that pins exactly one extra Host.
2. **The gateway port is random by default.** `--port` defaults to 0, but Serve needs a fixed target, so a stable
   configured port is required (e.g. `--port 8787`).
3. **The identity header is unused.** The optional secondary check (`Tailscale-User-Login` must equal the configured
   owner login) and recording it in the audit log are not implemented yet (architecture-options §4).
4. **SSE through Serve has not been qualified.**
   - Go's `httputil.ReverseProxy`, which Serve uses, flushes `text/event-stream` responses immediately. [inferred
     from Go stdlib behaviour]
   - This still needs an on-device test from a separate network (B12).

---

## OWNER ACTION LIST

Do these in order. Each step is marked **needs admin/UAC**, **web console**, **phone** or **no admin**.

0. **Policy check** (*no admin*). Confirm two things yourself:
   - that the employer permits this software and a personal tailnet on this managed workstation (§9, §10);
   - that your use is "non-commercial … at home" under the Personal plan terms (§1).
1. **Create the tailnet** (*web console*).
   - Go to https://login.tailscale.com and sign in with a **personal** identity (personal Google, Apple, Microsoft
     or GitHub; not the employer account), so the tailnet lands on the free Personal plan.
   - Do not start a trial or add billing.
2. **Install the Windows client** (*needs admin/UAC*).
   - Download the official installer from https://tailscale.com/download/windows (`.exe`, or `.msi` via
     `msiexec /i <file>.msi`).
   - It must be run with an administrator credential or deployed by IT. This account is not a local admin.
   - Optional MSI property: `TS_UNATTENDEDMODE=never`.
3. **Log in on the workstation** (*no admin*). Use the tray icon > Log in, with the same personal identity, or
   `"C:\Program Files\Tailscale\tailscale.exe" up`.
4. **Rename the workstation before enabling HTTPS** (*web console*).
   - Machines > workstation > Edit machine name > untick "Auto-generate from OS hostname".
   - Choose a neutral name, e.g. `nx1`.
   - Alternative (*no admin*): `tailscale set --hostname=nx1`.
5. **Join the phone** (*phone*).
   - Install Tailscale from the App Store (iOS 16+) or Google Play (Android 8+).
   - Sign in with the same identity, accept the VPN configuration and notification prompts.
   - Optionally rename it (e.g. `nx-phone`) under Machines (*web console*).
6. **Device approval and key expiry** (*web console*).
   - Device management: enable **Device approval**. Approve only these two devices.
   - Leave key expiry **enabled** (180 days).
7. **Access policy** (*web console*).
   - Access controls: replace the default allow-all with the §6 policy, filling in both 100.x IPs.
   - This removes the default `funnel` nodeAttr and the SSH rule.
   - Save; the console validates the policy and its `tests`.
8. **MagicDNS and HTTPS** (*web console*).
   - DNS page: enable MagicDNS.
   - Under HTTPS Certificates, select **Enable HTTPS** and accept the public-ledger notice. Step 4 must be done
     first.
9. **Start Serve** (*no admin*). Do this after NEXUS has a fixed gateway port; see "What NEXUS does" below. In a
   normal console:
   ```
   "C:\Program Files\Tailscale\tailscale.exe" serve --bg --https=443 http://127.0.0.1:<port>
   "C:\Program Files\Tailscale\tailscale.exe" serve status
   ```
   - Never run `tailscale funnel`.
   - Check `tailscale funnel status` if in doubt; it should show no Funnel config.
10. **Leave unattended mode off** (*no admin*). This is the default. No firewall change is needed (§8).
11. **Optional, later** (*web console + phone + no admin*): tailnet lock with the workstation and an iPhone as
    signers (Android cannot sign). Store the ten disablement secrets offline first.

**What NEXUS does itself afterwards (no owner workstation configuration):**
- Starts the gateway on loopback only with a fixed port and the pinned ts.net Host (`dcc remote serve --port <port>
  …`, once gaps 1–2 in §11 are fixed).
- Remote access stays **off** until the owner runs `dcc remote enable`.
- Pairing:
  - The owner runs `dcc remote pair --name <phone> --project <id>` and opens the one-time link inside the installed
    PWA on the phone.
  - The owner confirms the 6-digit code with `dcc remote confirm <device> <code>`.
- Every request is then HMAC-signed, scoped and audited (D52).
- NEXUS never installs or configures Tailscale and never opens a non-loopback listener.

## Risks

| Risk | Mitigation |
|---|---|
| Employer policy or IT tooling (Entra-managed device, Cisco Secure Client) forbids or breaks the install or routing | Owner checks first (step 0). Test coexistence with the VPN on and off. NEXUS does not work around policy. |
| Personal-plan eligibility ("non-commercial … at home") is unclear for this use | Owner decision. Ask Tailscale if in doubt. Do not add billing without authorisation (D14). |
| Machine or tailnet name published in CT logs | Rename before enabling HTTPS (step 4). The tailnet name remains public. |
| Funnel turned on by mistake would make the port public | Remove the `funnel` nodeAttr (step 7). Never use `funnel` on 443. Check `tailscale funnel status`. |
| Allow-all default policy lets any tailnet device reach the workstation on any port | Apply the §6 policy before `serve` (step 7 before 9). The gateway still requires device signatures. |
| A new or rogue device joins the tailnet | Device approval; the policy pins the phone's IP; app-level pairing; optional tailnet lock. |
| Phone lost | Revoke it in NEXUS (`dcc remote revoke <device>`), remove the machine in the console, and use `dcc remote disable` as the kill switch. |
| Key expiry interrupts access every ~180 days | Expected. Re-authenticate (the iOS app pushes a reminder). |
| Tailscale metadata (device names, IPs, connection open/close events) is sent to the vendor | Accepted. Content is end-to-end encrypted and TLS terminates on the workstation. |

## Rollback

1. Stop exposure immediately:
   - `tailscale serve reset` (*no admin*);
   - and/or `dcc remote disable` (gateway returns 503 everywhere);
   - and/or `tailscale down` (*no admin*).
2. Remove devices: admin console > Machines > Remove, for both the workstation and the phone (*web console*).
3. Uninstall the client: Windows Settings > Apps > Tailscale > Uninstall, or `msiexec /x` (*needs admin/UAC*).
4. Phone: delete the Tailscale app and its VPN profile (*phone*).
5. Optional: delete the tailnet (*web console*, account settings). Disable tailnet lock first if it was enabled; this
   needs a disablement secret.

## Unverified / open

- **The admin requirement for installation is inferred.** It rests on the service, driver and HKLM writes plus a
  2021 staff post. The current official install pages do not state it.
- **The default install path** `C:\Program Files\Tailscale\tailscale.exe` and whether the installer adds it to PATH
  are not confirmed locally.
- **Cisco Secure Client coexistence** depends on the employer's VPN profile, which we cannot read. It must be tested.
- **Whether a host alias is accepted as `src` in policy `tests`.** The console validates it on save.
- **Whether the tailnet DNS name (`tailXXXX`) can be changed** was not established.
- **WebAuthn and SSE behaviour through Serve on a real phone** remain R5/B12 device tests.

## Sources (all read 2026-12-05)

- https://tailscale.com/pricing
- https://tailscale.com/terms
- https://tailscale.com/privacy-policy
- https://tailscale.com/kb/1022/install-windows
- https://tailscale.com/docs/install/windows/msi
- https://tailscale.com/docs/how-to/run-unattended
- https://tailscale.com/kb/1242/tailscale-serve
- https://tailscale.com/kb/1312/serve
- https://tailscale.com/kb/1080/cli
- https://tailscale.com/kb/1223/funnel
- https://tailscale.com/kb/1153/enabling-https
- https://tailscale.com/kb/1098/machine-names
- https://tailscale.com/kb/1324/grants
- https://tailscale.com/docs/reference/syntax/grants
- https://tailscale.com/kb/1337/policy-syntax
- https://tailscale.com/kb/1099/device-approval
- https://tailscale.com/kb/1028/key-expiry
- https://tailscale.com/kb/1226/tailnet-lock
- https://tailscale.com/kb/1011/log-mesh-traffic
- https://tailscale.com/kb/1105/other-vpns
- https://tailscale.com/kb/1020/install-ios
- https://tailscale.com/kb/1079/install-android
- https://tailscale.com/blog/windows-firewall
- https://forum.tailscale.com/t/tailscale-on-windows-in-user-mode/896
- Source at commit `aeb0f740f509cbfa4655453c5583868ed8835cd7`:
  - `ipn/localapi/serve.go`
  - `ipn/ipnserver/server.go`
  - `ipn/ipnserver/actor.go`
  - `ipn/ipnlocal/serve.go`
  - `wgengine/netstack/netstack.go`
- NEXUS: `src/command_center/gateway.py:270-273,411-415`; `src/command_center/dcc.py:655-745`; `docs/DECISIONS.md` D52
