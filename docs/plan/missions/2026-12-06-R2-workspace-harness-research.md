Delegated mission R2 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate PERSIST §3–§4, second wave): engineering-workspace and harness integration groundwork.

Tracked by goal **G-R2-workspace** (level mission). Its criteria are the merges of R2A–R2F. The same rules as mission R1 apply: `AGENTS.md`, the security boundaries listed in R1, D26, never read `state/logs/`, the model defaults, and no new dependency without a research note and principal approval (POL2).

**Host facts:** `codex`, `antigravity` and `pi` are **not installed** on this host. Do not install anything, do not log in, and make no provider calls. Research uses official documentation, specifications and source repositories. Record versions, dates and URLs.

## Work packages (use exactly these task ids)

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R2A** | WS5 integrated terminal: research and design | `docs/research/terminal.md` (new) | — |
| **R2B** | WS5 conversation checkpoints: research and design | `docs/research/conversation-checkpoints.md` (new) | — |
| **R2C** | WS6 element inspection: research, design and read-only CDP probe | `docs/research/element-inspection.md` (new), `docs/operations/probes/cdp_inspect.py` (new), `tests/test_cdp_inspect.py` (new) | — |
| **R2D** | Codex CLI adapter groundwork: event normalizer from the documented JSON output | `docs/research/codex.md` (new), `src/command_center/normalize_codex.py` (new), `tests/test_normalize_codex.py` (new), `tests/fixtures/codex/` (new) | — |
| **R2E** | Antigravity integration research (authentication and interface) | `docs/research/antigravity.md` (new) | — |
| **R2F** | Lightweight harness research update (Pi and others) against D71 | `docs/research/lightweight-harnesses.md` (new) | — |

**R2A — terminal.**
- Compare ConPTY options for the Tauri shell: Rust pseudo-terminal crates, and xterm.js for the webview.
- Cover licences, maintenance, security model and size.
- Design: a terminal for the **owner only** (never an agent tool), scoped to a task worktree or the main checkout, closed with the window, with no network listeners.
- Recommend exact versions. Implementation waits for the principal engineer's approval of the dependencies.

**R2B — conversation checkpoints.**
- How Claude Code and Kilo sessions can be checkpointed and restored or forked: session ids, `--resume` and fork options, and transcript positions.
- Design a NEXUS checkpoint record (stored by the supervisor, not by agents), the restore and fork commands as owner-only, and the evidence linkage to goals.

**R2C — element inspection.**
- Research CDP for WebView2 (the remote-debugging port, already used by qualification probes, G16 accepted) and UI Automation.
- Implement `cdp_inspect.py`, a read-only probe: connect to a given loopback CDP port, list targets, return the DOM node at a point and its accessibility properties, with no script evaluation that mutates the page.
- Tests use a stub CDP websocket server (stdlib).

**R2D — Codex groundwork.**
- From the official Codex CLI documentation and source: the non-interactive exec mode, its JSON event stream, session ids, effort and model flags, and cancellation.
- Implement `normalize_codex.py`, mapping Codex events to NEXUS normalized events (match the shape of `normalize_kilo.py` and `normalize_claude.py`).
- Test with fixtures built from documented examples, and label them as such.
- State exactly what remains blocked by the missing installation and login.

**R2E — Antigravity.** The official interface (CLI, IDE or API), the authentication model (the Google account the owner would use), whether a headless or agent mode exists, terms, and what NEXUS could integrate. The owner action required, stated precisely.

**R2F — lightweight harnesses.** Update D71's assessment of Pi and comparable open-source harnesses: architecture, tool schemas, licences, Windows support and what a bounded probe would install. **No installation.**

## Principal responsibilities, verification and stop conditions

As in mission R1:
- review each deliverable for accuracy and cited sources;
- reproduce the tests for R2C and R2D;
- merge one at a time.

Stop conditions:
- all merged, so the goal completes;
- the continuation guard blocks the goal;
- the owner pauses;
- any step would need an installation, a login or a billed call: stop it and write an owner-decisions entry.

## Owner approvals that may result

Dependencies for the terminal (R2A), the Codex and Antigravity logins (R2D, R2E), and the Pi probe installation (R2F). All are recorded in `owner-decisions.md` with exact versions and sources.
