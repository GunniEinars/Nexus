# Cross-network phone sync: route recommendation (for owner approval)

2026-12-08. Implements DECIDE8 §2 / D126. Evidence was gathered on 2026-12-08 from official sources and this
repository (sources at the end). Nothing is installed or built until the owner approves a route.

**Today.** The phone is a PWA served by the NEXUS gateway, which is loopback-only and off by default (`gateway.py:1035`).
Every request is signed (HMAC with nonce, 60 s window, rate limits), the host proves itself, and its ES256 key is
pinned on the phone (D52, D84, `hostkey.py`). All of that stays unchanged on top of whichever transport is chosen.

## Recommendation: Tailscale Personal (free), with tailnet lock, Serve inside the tailnet only, and port mapping off

| Requirement | How it is met | Residual |
|---|---|---|
| **Outbound-only connections; no port forwarding, no UPnP; the API stays loopback** | WireGuard NAT traversal is outbound, with a fallback to DERP relays over 443. The client tries UPnP/NAT-PMP/PCP by default, so this is turned **off** with `TS_DISABLE_PORTMAPPER=true`. Serve forwards to the loopback gateway; nothing listens publicly; Funnel is never enabled. | To be verified on the installed client by `dcc remote doctor` (new). |
| **End-to-end encryption; relays and coordination never see content or credentials** | WireGuard end to end: DERP forwards ciphertext blindly. Serve terminates TLS **on the desktop** with a ts.net certificate. | The closed-source coordination server sees **metadata**: devices, IPs, keys, timing. **Tailnet lock**, available on the free plan, stops it adding nodes. Machine names appear in Certificate Transparency logs, so neutral names are used. |
| **Existing protections stay on top** | Unchanged: signed requests, host proof, ES256 pinning, rate limits, Host allow-list (D56). | — |
| **Phone scope unchanged** | Same owner verbs and gateway tiers. No key entry or secret reading on the phone (D123 is desktop-only). | — |
| **Free and open source first; authenticity verified** | `tailscaled` is open source (BSD-3) at github.com/tailscale/tailscale (v1.106.4). The Windows MSI is Authenticode-signed; packages carry distsign signatures. The **$0 Personal** plan allows 6 users and unlimited devices. | The Windows GUI and the coordination server are closed source. The free plan is "non-commercial use": **the owner decides whether this use qualifies.** |
| **Agents never elevate** | The MSI install needs an administrator **once**. The owner does it from the steps below. After that, `tailscale serve` and status checks need no elevation. | A managed work computer may forbid the install (corporate policy). Then use a personal computer (D59), or the fallback. |
| **Failure is visible and nothing is lost** | New NEXUS work (below): "desktop unreachable since T" on the phone and "last seen" per device on the desktop; a phone outbox for safe queueing. | A coordination outage blocks new connections only; existing ones continue. A tunnel-all corporate VPN can interfere. |

**What it adds to the threat model.**
- A third party (Tailscale Inc.) holds tailnet metadata and the node registry. Tailnet lock is required to remove its
  ability to add a node.
- The phone becomes reachable for NEXUS through the tailnet, limited by an access rule to phone → desktop tcp:443
  only (no SSH, no Funnel).
- A lost phone is handled by the existing NEXUS device revoke **plus** removing it from the tailnet.

**Fallback: NetBird, cloud free tier or self-hosted.**
- All open source: the client is BSD-3, management and relay are AGPL. There is no non-commercial clause.
- It also needs an administrator install. It has no Serve equivalent, so NEXUS would add a loopback TLS front with its
  own certificate the phone must trust. That is more NEXUS work and more for the user to do.

**Rejected.**
- Headscale: needs a public server.
- Plain WireGuard: needs an inbound port.
- ZeroTier: non-commercial license and needs an administrator.
- Cloudflare Tunnel: Cloudflare terminates TLS and sees plaintext.
- Embedded relays such as iroh or WebRTC: the PWA cannot be loaded off-network without public hosting or a native
  app, and the public relays are "development and testing" only. Revisit after 1.0.

## Owner steps, once

The full step-by-step is written when the route is approved.

1. Use a personal identity at login.tailscale.com.
2. Install the signed MSI from tailscale.com/download/windows. **This step needs an administrator.**
3. Turn port mapping off (environment setting for the service), then restart the service.
4. Rename the computer to a neutral name.
5. Install the Tailscale app on the phone.
6. Turn on device approval and **tailnet lock**, with the desktop as signing node.
7. Apply the access rule phone → desktop tcp:443 only.
8. Enable HTTPS certificates.
9. NEXUS runs `tailscale serve` to its fixed loopback port; no elevation.
10. Pair the phone in NEXUS with the QR code and compare the confirmation code.

## NEXUS work after approval (RC-blocking per D127 #6)

1. A fixed gateway port, and the ts.net host allow-listed. `dcc remote doctor` plus an in-app status checks that Serve
   is on, Funnel is off and port mapping is off.
2. Connectivity shown on both devices.
3. A phone outbox: idempotent command ids; each item signed when sent, not when queued. Restricted and emergency
   verbs are never auto-sent after a long gap without re-confirmation. Events resync from the cursor.
4. A QR pairing screen.
5. A real-phone qualification over mobile data, with and without the corporate VPN.
6. Answer review question 26 (asymmetric device keys) before going live.

**Estimate:**
- about 1 working day of NEXUS work for items 1–4, mostly delegated;
- owner setup about 30 minutes;
- qualification within a day of setup.

**Sources (accessed 2026-12-08).**
- tailscale.com: /pricing, /opensource, /kb/1232/derp-servers, /kb/1226/tailnet-lock, /kb/1112/userspace-networking
- github.com/tailscale/tailscale (net/portmapper/portmapper.go; releases); pkg.go.dev/tailscale.com/cmd/distsign
- headscale.net/stable/setup/requirements
- netbird.io/pricing
- docs.iroh.computer (relays, wasm-browser-support); github.com/n0-computer/iroh
- github.com/aiortc/aiortc; github.com/binwiederhier/ntfy/issues/69
- Earlier comparison: `docs/research/mobile/network-options-comparison.md` (2026-12-05).
