# Tailscale for NEXUS Mobile: owner setup steps (D132, D133)

The owner does these steps once, by hand. No agent runs them, and agents are blocked from the tailscale CLI (D133).

Steps 2–4 need an administrator. Everything else runs as you. The use is a personal, non-commercial project (D132);
if that changes, stop using this route and re-decide.

## A. Account

1. Open https://login.tailscale.com in your normal browser and sign in with a **personal** identity, not the
   corporate one. Choose the free **Personal** plan. Never add a payment method.

## B. Install on the desktop (administrator, once)

2. Download the Windows installer **only** from https://tailscale.com/download/windows (MSI or EXE).
3. **Check that it is the genuine installer before running it.** In PowerShell, not as administrator:
   ```powershell
   Get-AuthenticodeSignature "$env:USERPROFILE\Downloads\<the file you downloaded>" |
     Format-List Status, @{n='Publisher';e={$_.SignerCertificate.Subject}}
   ```
   Continue only if **Status** is `Valid` **and** the publisher subject contains `O=Tailscale Inc.` (often also
   `CN=Tailscale Inc.`).
   - If either is different, **stop** and delete the file.
   - You can also right-click the file → Properties → Digital Signatures → Details: "This digital signature is OK",
     signer "Tailscale Inc."
4. Run the installer as administrator. Accept the service and driver (Wintun) prompts. Sign in when the tray app asks,
   with the same personal identity.

## C. Port mapping off (administrator)

5. Turn off UPnP, NAT-PMP and PCP port mapping:
   - create or edit `C:\ProgramData\Tailscale\tailscaled-env.txt` (administrator) and add the line
     `TS_DISABLE_PORTMAPPER=true`;
   - restart the service: Services → **Tailscale** → Restart, or `Restart-Service Tailscale` in an administrator
     PowerShell.
   - *Verify (as you):* `tailscale netcheck` should report no successful port mapping. If the environment-file
     location differs in your version, tell NEXUS; it records what was verified.

## D. Tailnet settings (in the web admin console, https://login.tailscale.com/admin)

6. Machines: rename the desktop to a **neutral** name (for example `desk-01`); names appear in public certificate
   logs. Leave **key expiry ON** for every device; do not choose "Disable key expiry".
7. Settings → **Device approval**: on. Approve only your desktop and your phone.
8. Settings → **Tailnet lock**: enable it with the desktop as the signing node (the console shows the command to run
   on the desktop, for example `tailscale lock init ...`; run it yourself). New devices then need your signature.
9. Access controls: replace the policy with this, adjusting the two names. Keep **no** `funnel` attribute anywhere,
   and do not invite other users who could edit it.
   ```json
   {
     "tagOwners": {},
     "acls": [
       {"action": "accept", "src": ["<your-login-email>"], "dst": ["desk-01:443"]}
     ],
     "nodeAttrs": []
   }
   ```
   This lets only your own devices reach the desktop, only on 443. Nothing else is reachable on the desktop.
   (A stricter per-device rule is possible once the phone's name is known; NEXUS will suggest it.)
10. DNS: enable **MagicDNS** and **HTTPS certificates**.

## E. Phone

11. Install **Tailscale** from the App Store or Google Play (publisher "Tailscale Inc."), sign in with the same
    personal identity, approve the device (step 7), and sign it for tailnet lock (step 8).

## F. Connect NEXUS (no administrator)

12. Choose the mobile gateway port, for example 8443, and tell NEXUS:
    `dcc remote tailnet-expect --port 8443`. The local API port (51800) is refused.
13. Start Serve to that port **only**:
    `tailscale serve --bg --https=443 http://127.0.0.1:8443`.
    **Never** run `tailscale funnel`.
14. Check: `dcc remote tailnet-check` must say `"state": "ok"`. From then on, the keeper re-checks at start and every
    5 minutes. On any drift it turns the mobile path off and raises an alert. After you fix it, acknowledge with
    `dcc remote tailnet-ack`.
15. Pair the phone in NEXUS (QR code plus confirmation code). The phone then reaches
    `https://desk-01.<tailnet>.ts.net/app/`.

## Undo

- `tailscale serve reset`;
- `dcc remote disable`;
- uninstall Tailscale from Windows Settings → Apps;
- remove the devices in the admin console.
