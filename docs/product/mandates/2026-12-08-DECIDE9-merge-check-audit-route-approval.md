<!-- Owner mandate DECIDE9, recorded verbatim from the principal session transcript (received 2026-12-08, after the 01:31 report). Never edit; interpretations go to docs/DECISIONS.md. -->



<pasted_content id="db3f">
Owner review of the 2026-12-08 01:31 report. Decisions and direction:

MERGE-CHECK FINDING (highest priority, before step 2)
1. Re-run the scope check over every canonical merge since the vacuous-pass
   bug was introduced, not only R19C/R20A/R20B. Report per task: files,
   in/out of scope, accepted by whom. Any unaccepted out-of-scope file is a
   finding; I'll review the list.
2. Add a regression test: a task already merged in dcc-auto with an
   out-of-scope file is still flagged at canonical integration (bad path),
   and an in-scope one passes (legit path, D26). Record as D131.

VISUAL CHECKPOINT
3. Prove the screenshot-driver fix: show each of the three repaired checks
   failing against a deliberately broken fixture, then passing on the real
   screen. Evidence in EVIDENCE.md.
4. Fix the ~20 s first load of the Principal conversation (latest messages
   first: your API change, a worker's UI change) before my visual sign-off.

PHONE ROUTE (D126)
5. Approved: Tailscale Personal (free plan). Non-commercial use confirmed:
   NEXUS is my personal project. Record this in the decision entry. If
   that ever changes, the route must be re-decided before continued use.
6. Required hardening, in addition to your one-pager:
   - Tailnet lock on; key expiry on; port mapping off; Funnel never; NO
     "funnel" nodeAttr in the tailnet policy; only I edit the policy.
   - ACL: my phone → desktop:443 only; nothing else in the tailnet can
     reach the desktop.
   - Serve forwards ONLY to the mobile gateway, never to the local API
     (51800) or any other local port.
   - Agents may not run the tailscale CLI: add it to the privacy guard /
     broker deny list, with a test that the guard blocks it and that
     NEXUS's own drift check still works (D26).
   - NEXUS checks `tailscale serve status` and the Funnel state at startup
     and periodically. If either differs from the expected config, raise an
     owner alert and disable the mobile path until I acknowledge.
   - Mobile protections unchanged on top (signed requests, host proof,
     ES256 pinning, rate limits).
   - Give me numbered install steps for the one-time admin install,
     including how to confirm it's the genuine Tailscale installer
     (publisher signature).
7. Add the Tailscale path to the threat model (metadata seen by the
   coordination server; same-user agents and the CLI) and to the security
   re-review package.

THEN continue with order step 2: dcc-auto workers at Low by default.
</pasted_content id="db3f">

