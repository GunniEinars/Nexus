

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
