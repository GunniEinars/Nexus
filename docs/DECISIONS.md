

## D59 — Workstation independence, network-provider independence, multi-host path (mandate HOST)

The owner develops and operates NEXUS on more than one Windows computer. The current one is organisation-managed.
NEXUS is therefore designed for any Windows computer. The managed workstation's limits are respected but never built
into the product.

1. **Portability audit (2026-12-05).**
   - No user name, organisation or absolute path in product code.
   - The data root is already `DCC_DATA_ROOT`, else `%USERPROFILE%\.dcc`, in both Python and Rust.
   - Gaps found: harness discovery was hardcoded to two editor-extension folders (Kilo) and one folder (Claude); local
     runtimes were not discovered at all; there was no host identity or resource profile.
2. **Data-driven discovery** (`config/discovery.json`, `host.py`).
   - Tools are found from `PATH` plus `%VAR%`-relative patterns expanded on the current computer. Covered:
     - Kilo in the VS Code, Insiders, Cursor, Windsurf, VSCodium and Trae extension folders;
     - Claude, Codex, Gemini, opencode, Ollama, LM Studio `lms` and git.
   - The owner's `<data root>/config.json` `"discovery"` entries are searched first.
   - Only real `.exe` files are auto-selected. Script shims are reported, never launched, because of `.cmd` argument
     quoting hazards.
   - `dcc project init` uses the same rules.
   - Shipped patterns must start with an environment variable (enforced by a test).
3. **Host identity.**
   - `<data root>/host.json` holds `host_id` (`h-` + 20 random hex, created once and never derived from the machine,
     user or hardware), an owner-editable display name and a resource policy (worker cap, local-inference RAM/VRAM
     caps, local inference allowed).
   - An invalid id stops with an error; it is never silently regenerated, because that would orphan every pairing.
   - `dcc host show|discover` writes `host-profile.json` (hardware, tools found, versions, loopback runtime status).
   - The probes are read-only: `--version`, and GET to loopback runtime endpoints only. A non-loopback URL is refused
     by code and by tests.
   - The API health check and the gateway pairing and projects responses carry `{host_id, name}`, so a device knows
     which host it paired with.
   - Host files are never synchronized (C12); a second computer creates its own.
4. **Network-provider independence.**
   - The gateway's contract with any network front is a loopback port plus an allow-list of Host names (D56).
   - Any front that terminates TLS on a private network and forwards to that port can be used, so the provider is a
     per-host configuration, not a dependency: Tailscale Serve (the first candidate, for personal non-commercial use
     subject to verified eligibility), or NetBird or WireGuard with a local reverse proxy (FOSS alternatives in
     network-options-comparison.md).
   - On the managed workstation: no networking software, firewall or VPN change, and no remote access without the
     owner's and the organisation's authorization.
   - Remote mobile qualification (R3–R5, B12) may run on the owner's personal computer. It no longer blocks other
     work. Local mobile development and loopback qualification continue here.
5. **Multi-host.** Designed now and implemented by roadmap priority. Stage 1 is shipped: host identity and its
   exposure to paired devices. The full design (identity keys and pinning, PWA origin strategy, host selection,
   per-host credentials and policies) follows the prior-art research in
   docs/research/mobile/multi-host-prior-art.md. These hard rules apply already:
   - each host authorizes its devices independently;
   - project, credential and source isolation per host;
   - no cross-host synchronization.

### D59 §5 — multi-host design (decided from docs/research/mobile/multi-host-prior-art.md)

- **One installed app per host origin.** The research's central finding: browser storage is per origin. Each host
  serves NEXUS Mobile at its own origin. The served manifest gets a per-host `id` (`/app/?host=<host_id>`) and the
  host's display name, so a phone can install the work host's app and the personal host's app side by side. Each
  app keeps its own non-extractable device key. A single "hub" origin is rejected: it would need CORS on every
  gateway, run into browser local-network permissions, and give one origin authority over every host's keys.
  Implemented.
- **Host identity, stage 1: proven possession.**
  - Pairing returns `host_id` plus `host_proof = HMAC(pairing secret, "nexus-host-proof/1
host
device")`. Only
    the host that displayed the one-time secret can compute it. Without a valid proof the phone stores nothing.
  - Every authenticated response carries `X-Nexus-Host` and
    `X-Nexus-Response-Signature = HMAC(device key, "nexus-response/1
host
request nonce
status
sha256(body)")`.
    The phone uses a successful response only if it verifies: the right host, signed for this request (no replayed
    answers), with an untouched body. A failed check never un-pairs the device, so an impostor cannot force
    re-pairing.
  - Pairings made before this change re-pair once.
  - Shared Python/TypeScript test vectors pin the byte format.
  - Implemented.
- **Stage 2 (planned).** A per-host asymmetric identity key (DPAPI-protected) whose hash is the host id, pinned by
  the phone, Syncthing/SSH style. A changed identity is a hard failure that requires re-pairing from that host's
  desktop. Open: P-256 vs Ed25519 (iOS support to verify on a real device).
- **Discovery stays manual** (QR code or typed address per host). Tailnet listing would need provider credentials
  and break provider independence; announcement leaks host ids.
- **Never crosses hosts:** device keys, pairing secrets, projects, source, conversations, provider credentials,
  model and resource configuration, audit logs, push subscriptions, command state. Hosts never talk to or vouch for
  each other. No relay, no account.
- **Open (owner, real devices):** whether a phone can reach the work and personal hosts at the same time over two
  different private networks; iOS behaviour when one host's app opens the other's link.

## D60 — G4: Chat, Plan and Goal modes; goal inspector; mobile goal controls; goal notifications

Mandates GOALS and DEC2 §4 ("evidence-backed Goals mode … genuinely operational").

- **Chat** sends `owner_message` with mode `message`: the principal answers directly.
- **Plan** sends `owner_message` with mode `plan` (new). The principal receives an explicit plan-only instruction:
  - it returns tasks with write scopes, dependencies, risks, verification and the goal criteria it would use;
  - it must not add, dispatch or modify tasks or change code.
  The owner approves with one action that sends a `mission` referencing the plan's message id.
  Honest limit: plan-only is an instruction to the principal. The supervisor does not block a principal that
  dispatches anyway. If that is ever observed it is a defect to report, and enforcing it (a supervisor-side hold on
  task additions during a plan activation) is the follow-up.
- **Goal**:
  - `goal_create` with evidence criteria (task_merged / artifact / verify_command / owner_review); completion stays
    with the supervisor's evidence gate (D53);
  - then a `mission` asking the principal to work toward the goal id;
  - continuation (G3) stays off unless the owner enables `goal_continuation`;
  - no effort, model, provider or spending change.
- **Contract (principal-owned):** `Goal`, `GoalCriterion`, `CriterionSpec`, `GoalsInfo`, `OwnerMessageMode`, the
  goal command kinds, and `Bridge.goals` (Tauri + Fake). Gateway tiers are unchanged: pause/resume/review are
  standard (confirmation required); create/edit/cancel are restricted (desktop only).
- **Delegated:** the mode switcher, goal inspector and notifications on the desktop; goal controls on mobile.
