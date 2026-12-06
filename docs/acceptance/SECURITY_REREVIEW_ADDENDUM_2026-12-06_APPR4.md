# Security re-review: addendum for changes after the package (APPR4, 2026-12-06)

`SECURITY_REREVIEW_PACKAGE_2026-12-06.md` and `INDEPENDENT_REVIEW_INSTRUCTIONS.md` remain valid and unchanged.
This addendum lists the attack surface added **after** they were written. The reviewer should include it in scope.
Nothing here changes a finding's status in `docs/security/FINDINGS_REGISTER.md`. All Medium-integrity limitations
stay open as recorded (N1 against Medium agents; restricted-workers is not Mode 1).

| Area | What changed | Where | Suggested attacks |
|---|---|---|---|
| Integrated terminal (D90) | Owner PowerShell at **Medium** and a task sandbox at **Low**, through ConPTY inside the desktop process. Tauri commands are accepted from the `main` window only, with no API or gateway route | `apps/desktop/src-tauri/src/terminal.rs`, `main.rs` (terminal_*); `src/command_center/terminal_host.py`; `lowil.spawn_low(inherit_console)` | Reach a terminal command from an agent or another window; escape the Low sandbox to the trusted worktree; command-line injection through project or task ids (conpty does not quote arguments); escape-sequence abuse in xterm (OSC 52/8, title); output flooding; a stale or forged `.owner` marker in `_terminals` |
| Supervisor and lock files (D91) | Exclusive files are created complete (private file + `os.link`); empty or garbled remnants older than 2 s are stale | `orch.create_exclusive`, `StateLock`, `supervise`, `emit`, `heavy_acquire` | Can a Low process plant a lock or record under the state root to wedge or impersonate a supervisor? (The state root is labelled Medium no-write-up, D75) |
| Antigravity CLI | A Google-signed binary installed user-local and labelled Medium no-write-up. The adapter refuses billed routes, remote and update flags, and runs without a verified entitlement | `docs/security/SUPPLY_CHAIN_ANTIGRAVITY_2026-12-06.md`; `src/command_center/agy_adapter.py` | Bypass the route guard through settings or environment; smuggle forbidden flags through the model, resume or prompt values; tamper with the binary from Low |
| Codex adapter | Argv builder, environment strip and auth classification; no installation, no login | `src/command_center/codex_adapter.py` | An API-key route through the environment or config; `--dangerously-*` smuggling |
| ACP worker transport | Runner over an injected launcher; not yet wired into dispatch | `src/command_center/acp_runner.py`, `acp.py` | Message-size and timeout bounds; permission requests (deny by default) |
| Conversation checkpoints (anchor) | Metadata only; no transcript content read; not yet wired into store or commands | `src/command_center/checkpoints.py` | Path tricks in transcript locators; command idempotency |
| Native visual tooling | CDP capture by attaching to the running WebView2 (loopback), selector lookup added to the read-only allow-list | `docs/operations/probes/visual_regression.py`, `cdp_inspect.py` | Is the allow-list still read-only? Is the loopback-only binding enforced? |
| New dependencies | `@xterm/xterm` 6.0.0, `@xterm/addon-fit` 0.11.0, `conpty` =0.7.0 | `docs/security/SUPPLY_CHAIN_TERMINAL_2026-12-06.md` | The provenance gaps (no npm attestation; no conpty tags) |

Evidence: `docs/operations/EVIDENCE.md`, the 2026-12-06 sections after "Owner mandate APPR4", and DECISIONS D90 and
D91.
