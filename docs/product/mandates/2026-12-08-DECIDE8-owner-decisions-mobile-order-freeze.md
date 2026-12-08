<!-- Owner mandate DECIDE8 (owner decisions and direction), recorded verbatim from the principal session transcript (received 2026-12-08T00:21:09.610Z). Never edit; interpretations go to docs/DECISIONS.md. -->



<pasted_content id="db3f">
Owner decisions and direction, 2026-12-08. These are my decisions; record them.

DECISIONS
1. Autostart: keep ON. I'll do one real sign-in to confirm no console
   window or focus stealing (SILENT); record the result as evidence.
2. Mobile: the phone must stay in sync with the desktop even when they're
   on different networks. This reverses the v1 exclusion of "internet
   remote access"; record it as a scope decision. Hard requirements:
   - outbound-only connections from the desktop; no inbound port opened on
     my router, no port forwarding, no UPnP; the local API stays loopback-only
   - end-to-end encrypted; any relay or coordination service must never see
     content or credentials
   - existing protections stay on top of whatever transport is used: signed
     device requests, host proof, ES256 host-key pinning, rate limits
   - phone scope unchanged: observe, approve and steer within existing
     owner verbs; no key entry or reading of secrets from the phone
   - free and open source first (POL1); verify the authenticity of any tool
     on GitHub; free tier only, no paid plan
   - agents never elevate. If the chosen route needs an admin install, I do
     it once myself, following a written step-by-step from you
   - if the remote path drops, the app says so on both devices and queues
     safely; no silent loss of approvals or events
   Before building: research candidates (e.g. Tailscale free tier, Headscale,
   a WireGuard-based userspace option, an end-to-end-encrypted relay) and
   send me a one-page recommendation: security, cost, the install/elevation
   needed, failure modes, and what it adds to the threat model. I approve
   the route; then you build it.
3. PORTABLE items that block the release candidate:
   - #1 no machine-specific paths
   - #4 keys and billing owner-only (done)
   - #5 every service operable from the app
   - #2 in minimal form: a first-run checklist screen
   - #3 detection only: find each tool and show its status
   - #6 phone pairing via QR + confirmation code, working across networks
     per decision 2
   Not blocking: the full wizard, auto-configuring tools, bundled runtime,
   installer (still not authorized).

DIRECTION
4. Order: R23 audit → dcc-auto workers default to Low (mode1) → DeepSeek via
   the inference guard → cross-network mobile route (research, my approval,
   build) → first-run checklist and tool detection → RC qualification.
   Reason: Medium workers can decrypt the whole credential store (N1). Close
   that before keys and access spread across machines and networks.
5. Adopt your scope-acceptance proposal (6), and add a separate
   principal-acceptance command recorded as such. Stop using owner-only
   commands under general permission. Add a retroactive D### entry for
   R21A's scope acceptance.
6. Declare the adapter freeze now: Kilo/DeepSeek, Claude Code, Groq via the
   guard. Everything else stays research-only until after 1.0.
7. Add the policy mode to inference-guard "allow" log lines.
8. Integrate R20A, R20B and R21A into canonical, gate on pytest's exit code,
   snapshot, promote. Run the visual checkpoint on the promoted canonical
   runtime. Every report says which repo each merge is in.
9. Dispatch a worker to refresh ACCEPTANCE_MATRIX.md from EVIDENCE.md (docs
   only). Add a row for cross-network mobile sync.
10. No ungated commits in canonical (rules 10/14), including fixes bundled
   with documents.

Report back with: the decision entries created (D###), the updated order in
LIVE_PLAN, and an ETA for the mobile-route recommendation.
</pasted_content id="db3f">

