# NEXUS — AI Development Command Center

> **Product name:** NEXUS (visible identity, [docs/design/BRAND.md](docs/design/BRAND.md)). Internal identifiers — the DCC runtime,
> the `dcc` CLI, the `~/.dcc` data root, database and API identities — keep the DCC name (D43).


> **Product plan:** [docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md](docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md)
> (v1.0, 3 Dec 2026), the product baseline. **Current state:** [docs/CURRENT_STATE.md](docs/CURRENT_STATE.md). **Implementation status:**
> [docs/product/IMPLEMENTATION_BASELINE.md](docs/product/IMPLEMENTATION_BASELINE.md). DCC-A0, DCC-01 and a first
> operational DCC-06 desktop exist and were exercised with real providers; see the current-state document.

A local orchestration harness for AI-assisted software development on one Windows workstation:

- a **supervisor** (`src/command_center/orch.py`) that keeps a task registry, dispatches ready tasks to coding-agent
  **workers** (Kilo CLI by default) each in its own git worktree, records every run, detects completion, retries
  fast provider failures with backoff, and emits exactly-once events;
- a **principal architect** (an interactive Claude Code session, or a headless `claude -p` activation the supervisor
  starts when events wait and nobody holds the architect lease) that reviews, corrects, merges and unblocks;
- shared **lock lanes** (heavy / native) with FIFO fairness, an **orphan janitor** (detection only), a **native app
  lifecycle** tool (isolated launch, verified start, graceful close), and a **content-free privacy guard** for both
  Claude Code and Kilo tool calls.

It was extracted from a working project-specific harness; see `docs/CURRENT_STATE.md` for what is verified here and
what is not, and `docs/DECISIONS.md` for the incidents that shaped it. There is **no graphical Command Center UI**;
everything is a CLI.

Platform: **Windows** only. Python **3.12**, standard library only (pytest for the tests). Run from source;
`pyproject.toml` holds metadata and pytest configuration (it is not set up as an installable package).

## Quick start

1. Configuration (one JSON file):
   ```
   copy config\command_center.example.json <workspace>\command_center.json
   ```
   Fill every `<placeholder>` (the loader refuses leftovers): workspace `root`, the integration checkout `repo`,
   `base_branch`, `main_checkout`, absolute paths of `python`, `worker_command` (kilo.exe) and
   `architect_command` (claude.exe), `runtime.model`, `runtime.architect_model`.
   Run commands from that directory, or set `ADCC_CONFIG=<path to the file>`.
2. Prompts: copy `templates/prompts/_preamble.md` to `<state>/prompts/_preamble.md` and
   `templates/prompts/architect_prompt.md` to `<state>/architect_prompt.md`; replace their `<PLACEHOLDERS>`
   (the `{ID}`-style fields are filled per task by `orch.py new`).
3. Privacy guard: copy `privacy/protected_roots.example.json` to `privacy/protected_roots.json` and list your
   protected locations; install the hooks from `templates/hooks/` (Claude Code: merge the `hooks` block into your
   settings; Kilo: copy the plugin to `~/.config/kilo/plugin/`). Check with `python privacy/content_free.py selftest`.
4. Register a task and start the supervisor:
   ```
   python src/command_center/orch.py new --id PKG-1 --branch pkg-1 --phase <spec file> --specific <section.md>
   python src/command_center/orch.py supervise          (foreground; or start it hidden, see below)
   ```

## DCC activation, runtime and desktop (current way to run it)

```
python src/command_center/dcc.py probe                                  # find kilo/claude, versions
python src/command_center/dcc.py project init --id ID --repo PATH --worker-model deepseek/deepseek-flash --architect-model opus
python src/command_center/dcc.py runtime snapshot && python src/command_center/dcc.py runtime promote <commit-prefix>
python %USERPROFILE%/.dcc/bin/dcc.py supervisor start|stop|status ID   # promoted runtime only
python %USERPROFILE%/.dcc/bin/dcc.py orch ID mission <file>            # owner instruction to the principal
python %USERPROFILE%/.dcc/bin/dcc.py orch ID cancel-principal | cancel <task>
python %USERPROFILE%/.dcc/bin/dcc.py api serve                          # read-only local API for the desktop app
apps/desktop: npm ci; npx vite build; (src-tauri) cargo build --release  -> target/release/dcc-desktop.exe
```
State lives in `%USERPROFILE%\.dcc` (D16, D18). See `docs/CURRENT_STATE.md` for what is verified.

## Owner commands

`orch` below = `python <this folder>/src/command_center/orch.py` (or `python -m command_center` with `src` on
`PYTHONPATH`).

| Want to | Command |
|---|---|
| See what is happening | `orch status` |
| Stop new work starting (running workers finish) | `orch pause` (undo: `orch resume`) |
| Stop the supervisor itself | `orch stop` (running workers keep running; nothing is deleted) |
| Stop a running worker immediately | Task Manager: end the worker process whose PID is `worker_pid` in `<state>/runs/<ID>-<n>.json`; its work stays in its worktree |
| Restart the supervisor | `orch stop`, wait until `<state>/supervisor.pid` is gone (wall-clock deadline, DECISIONS D12), `orch resume`, then start `orch supervise` hidden (PowerShell: `Start-Process <python> -ArgumentList '"<path>\orch.py"','supervise' -WindowStyle Hidden`) |
| Unblock a dependant after merging | `orch pause`, `orch set <dep> MERGED`, finish follow-up commits, `orch resume` (D5) |
| Send a task back to its worker | `orch set <ID> CONTINUE --continue-prompt <file> --note "<why>"` |
| Wait for / acknowledge events | `orch wait-event [--timeout S]`, `orch ack <id ...|all>` |
| Lock lanes | `orch heavy acquire|release|show [--lane native] --package <ID>` |
| Architect lease | `orch lease acquire|release|show|heartbeat --holder <name> [--pid P] [--mode interactive]` |
| Native test instances | `python src/command_center/native.py launch|close|list ...` |
| Orphans in build output | `python src/command_center/orphans.py list` (detection only) |
| Headless architect on/off | `"auto_architect": true|false` in `<state>/config.json` (re-read every tick) |

## Tests

```
python -m pytest
```

The tests never start Kilo or Claude: the worker and architect commands point at `tests/stubs/`, on a disposable
synthetic git repository in a temporary directory.

## Layout

```
src/command_center/   orch.py (supervisor/CLI), adcc_settings.py, make_task.py, janitor.py, native.py, orphans.py
config/               command_center.example.json, state_config.example.json
templates/prompts/    _preamble.md (worker contract), architect_prompt.md, architect_prompt_synthetic.md
templates/hooks/      claude_settings_hooks.example.json, content-free-guard.js (Kilo plugin)
privacy/              content_free.py, privacy_rules.py, kilo_session_purge.py, *.example.json
docs/                 ARCHITECTURE.md, CURRENT_STATE.md, DECISIONS.md
tests/                pytest suite + stubs
```

See `NOTICE.md` (ownership to be confirmed) and `AGENTS.md` (rules for agents working on this repository).
