Delegated mission R4 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate APPR4, "Owner Approvals and Persistent Engineering Mission R4", 2026-12-06): integrated terminal, ACP, conversation checkpoints, Codex and Antigravity adapters, native visual regression, and the remaining workspace requirements.

Tracked by goal **G-R4-engineering** (level mission, mandate APPR4). Its criteria are the merges of R4A–R4H, decided by the supervisor's evidence gate. **These task ids were verified unused in this project before the goal was created.** Guarded goal continuation is on.

## Binding rules (as in R1–R3, plus D90)

- `AGENTS.md`.
- Never read any `state/logs/` folder.
- Every control needs a test of the legitimate path (D26).
- Model defaults: principal Opus 5.5 at Medium; workers DeepSeek Flash at High. No escalation; Fable disabled.
- Untrusted text is rendered as text.
- Desktop work uses Signal 2 tokens only (V01).
- **Dependencies:** none, except the three approved terminal packages that are already installed and pinned:
  `@xterm/xterm` 6.0.0, `@xterm/addon-fit` 0.11.0 and `conpty` =0.7.0. Do not change `package.json`,
  `package-lock.json`, `Cargo.toml` or `Cargo.lock`.
- **Python:** stdlib only.

**Protected (do not modify):**
- `orch.py`, `commands.py`, `store.py`, `gateway.py`, `api.py`, `lowil.py`, `safeint.py`, `statelabels.py`,
  `broker.py`, `ownedjob.py`, `lowpreview.py`, `agentgit.py`, `agentpython.py`, `sigstore_min.py`, `host.py`,
  `contracts.py`, `normalize.py`;
- `apps/desktop/src-tauri/**`;
- `docs/security/**`.

The principal engineer wires new modules into these files.

**Credentials and billing:**
- No provider is ever called. Fixtures and stub launchers only.
- No code may read credential file contents.
- No code may set or pass `OPENAI_API_KEY`, `CODEX_API_KEY`, `GEMINI_API_KEY` or `AGY_ADC_AUTH`, except to remove
  them.

**Tests:**
- Python: `python -m pytest`.
- Desktop: `npx vitest run` and `npx tsc --noEmit` in `apps/desktop`.

## Work packages (use exactly these task ids)

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R4A** | Integrated terminal front end (WS5; D90) | new `apps/desktop/src/terminal/**`; `apps/desktop/src/App.tsx` (section registration only); `apps/desktop/src/shell/Sidebar.tsx` only if needed | — |
| **R4B** | ACP worker transport, ready to wire into harness selection (U1) | `src/command_center/acp.py`; new `src/command_center/acp_runner.py`; `config/adapters/kilo.json` (transport metadata only); `tests/test_acp.py`, new `tests/test_acp_runner.py`, new `tests/stubs/stub_acp_agent.py` | — |
| **R4C** | Conversation checkpoints, anchor mode (WS5) | new `src/command_center/checkpoints.py`, new `tests/test_checkpoints.py`, new `tests/fixtures/checkpoints/**` | — |
| **R4D** | Codex adapter without login (APPR4 §3) | new `src/command_center/codex_adapter.py`; `src/command_center/normalize_codex.py`; `src/command_center/profiles.py`; new `config/adapters/codex.json`; `tests/test_normalize_codex.py`, new `tests/test_codex_adapter.py`, `tests/test_profiles.py` | — |
| **R4E** | Antigravity adapter with the billing-route guard (APPR4 §2) | new `src/command_center/agy_adapter.py`, new `src/command_center/normalize_agy.py`; new `config/adapters/antigravity.json`; new `tests/test_agy_adapter.py`, new `tests/test_normalize_agy.py`, new `tests/fixtures/agy/**` | — |
| **R4F** | Native visual regression and element-inspector support (WS3, WS6) | `docs/operations/probes/visual_regression.py`, `docs/operations/probes/cdp_inspect.py`, `tools/visual/**` (not `baselines/`), `tests/test_visual_regression.py`, `tests/test_cdp_inspect.py`, `tests/test_visual.py` | — |
| **R4G** | Visual feedback: external screenshots, before/after, task linking (WS2 remainder) | `apps/desktop/src/visual/**`, `apps/desktop/src/views/VisualView.tsx`, `VisualView.css`, `VisualView.test.tsx` | — |
| **R4H** | Goal budgets and limits in the desktop (GL6 remainder) | `apps/desktop/src/goals/**` | — |

Write scopes do not overlap. If a package needs a change outside its scope, stop and hand back with the request; do
not edit outside the scope.

## R4A — terminal front end

The Rust backend is written by the principal engineer. Build against this contract with an injectable
`TerminalBridge`: a Tauri implementation using `invoke` and `listen`, plus a fake for tests. Arguments are
camelCase.

**Commands:**
- `terminal_open({projectId, taskId: string|null, profile: "owner"|"task-low", cols, rows})` returns
  `{session_id, profile, integrity: "medium"|"low", cwd, shell, project_id, task_id}`;
- `terminal_write({sessionId, data})`, where data is at most 64 KiB (split larger input);
- `terminal_resize({sessionId, cols, rows})`, with cols 20–400 and rows 5–200;
- `terminal_close({sessionId})` (idempotent);
- `terminal_close_all()`;
- `terminal_list()` returns
  `[{session_id, project_id, task_id, profile, integrity, started_utc, state: "running"|"closing"|"ended", exit_code}]`.

**Event `nexus-terminal`:** `{session_id, kind: "data"|"exit"|"error"|"closed", data?, exit_code?, detail?}`.

**Requirements:**
- A "Terminal" section in the ENGINEER group.
- Open a session for the selected project. It can be an owner session, or a "Task sandbox (Low)" for a chosen task.
- Sessions appear as tabs labelled with project, task and profile, so attribution is always visible.
- A permanent banner per session:
  - "OWNER TERMINAL · MEDIUM · NOT A SANDBOX" in the caution color;
  - "TASK SANDBOX · LOW · CLONE OF <task>" in the neutral color.
- xterm with `@xterm/addon-fit` only, and **no other addons**.
- Inert link handling: `linkHandler` with no navigation.
- Window/title change requests ignored. `scrollback: 5000`.
- Copy and paste only through an explicit owner action: Ctrl+Shift+C/V or context buttons. A paste of more than one
  line asks for confirmation.
- Resize through fit on container resize. Close a tab with confirmation when the session is running.
- Ended sessions stay visible as "ended (exit N)" until dismissed.
- On mount, call `terminal_list` and show any sessions that survive.
- Captured agent output is **not** shown here; link to Runs instead.
- Nothing is persisted (no localStorage of terminal content).
- The terminal is never offered in the mobile app.

**Tests (fake bridge):**
- open, write, data rendering, resize, close and close-all;
- banners for both profiles;
- the multi-line paste confirmation;
- that no addon other than fit is loaded;
- ended state;
- `terminal_list` restore.

xterm needs a canvas, so mock it in jsdom.

## R4B — ACP worker transport

- Extend `AcpClient` with `load_session(session_id, cwd)`, used only when the agent's `initialize` result advertises
  `loadSession`.
- New module `acp_runner.py`, function `run_acp_worker(launcher, argv, cwd, prompt, on_event, cancel, timeout_s,
  resume_session=None)`:
  - `initialize`, then `new_session` or `load_session`, then `prompt`;
  - normalized events go to `on_event` (contracts kinds, as `acp.py` already maps);
  - when `cancel` (a `threading.Event`) is set, send `session/cancel` and then wait a bounded time;
  - returns `{session_id, stop_reason, cancelled, error}`;
  - the launcher is injected (the principal binds it to Low execution); never `subprocess` directly.
- Add `"transports": {"headless": {...existing...}, "acp": {"argv": ["acp"], "qualified": false}}` to
  `config/adapters/kilo.json`, keeping the existing keys unchanged.
- Tests against `tests/stubs/stub_acp_agent.py`, a stdlib ACP agent: success, cancel, load session, a malformed
  message, oversize, timeout, and a permission request denied by default.

## R4C — conversation checkpoints, anchor mode

Implement §3–§6.4 of `docs/research/conversation-checkpoints.md` in `checkpoints.py` against an `sqlite3.Connection`
passed in:
- a `SCHEMA_V5_DDL` string (the principal applies it in `store.py`);
- `create_anchor`, which records the provider session id, git head and tree, `last_event_seq`, and transcript
  locator metadata (path, size, mtime) **without reading content**;
- `list` and `get`;
- `validate_restore` and `validate_fork`, returning the stable refusal reason codes from the note;
- `plan_restore` and `plan_fork`, returning the argv for the harness through an injected argv builder, never
  running it;
- `command_id` idempotency.

Snapshots are refused with `snapshots_disabled`.

Tests use a disposable git repo and stub transcript files: every reason code, idempotency, and that no transcript
content is read (open is not called on the transcript path).

## R4D — Codex adapter

Per `docs/research/codex.md` §11. `codex_adapter.py` provides:
- `build_argv(model, effort, worktree, prompt_via_stdin=True, resume=None, ephemeral=False)`, with flag order as
  the note requires;
- `child_env(base_env)`, which strips `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL`;
- `auth_status(run)`, which runs `codex login status` through an injected runner and classifies the result as
  chatgpt, api_key, none or unknown. An API-key login is refused (`api_key_route_not_authorized`);
- `detect()`, which finds `codex` on PATH and its version.

`profiles.harness_id` also recognises `codex` and `agy`. `config/adapters/codex.json` is a draft with
`"qualified": false`. Tests cover each.

## R4E — Antigravity adapter

Per `docs/research/antigravity.md` and D90.
- `normalize_agy.py` maps stream-json (`init`, `step_update`, `result`, with usage) to contracts kinds, with fixtures
  from the note's documented shapes, labelled as documentation-derived.
- `agy_adapter.py` provides:
  - `build_argv(...)`, which never emits `--dangerously-skip-permissions` and always sets `--output-format
    stream-json` and `--print-timeout`;
  - `child_env(base_env)`, which removes `GEMINI_API_KEY`, `GOOGLE_API_KEY` and `AGY_ADC_AUTH`, and sets
    `AGY_CLI_DISABLE_AUTO_UPDATE=true`;
  - `route_check(settings: dict, env: dict)`, which refuses with stable reasons: `gemini_api_route`, `adc_route`,
    `g1_credits_enabled`, `overages_enabled`, `not_logged_in`, `entitlement_unverified`;
  - `classify_exit(...)`, which maps "authentication required", quota and exhaustion messages to refusals.
- Settings are passed in as a dict. The module never reads credentials.

## R4F — native visual regression and inspection

- `visual_regression.py`:
  - a target mode `--cdp-attach 127.0.0.1:<port>` that captures an already-running WebView2 (the native desktop)
    through `Page.captureScreenshot`, at the window's CSS size;
  - `--sections`, which navigates sections through the app's existing hash or command;
  - loopback only.
- `cdp_inspect.py`:
  - a screenshot-to-viewport mapping using `devicePixelRatio` and the scroll offset;
  - a read-only `DOM.querySelector` and `DOM.describeNode` lookup by CSS selector (added to the allow-list);
  - an iframe and open-shadow-root traversal for `elementFromPoint`.
- Tests against the existing stubs. The principal captures the real baselines.

## R4G — visual feedback remainder

- Import an external screenshot (PNG or JPEG via a file input, up to 10 MB, decoded into an image) as an annotation
  base.
- A before/after slider or side-by-side comparison for two images.
- Link a feedback record to a task id chosen from the snapshot's tasks.
- No new API: use the existing `VisualFeedbackRecord` fields or the hand-off text.
- Tests for each.

## R4H — goal budgets

- The goal inspector shows limits and consumption: `max_continuations`, continuations used, cooldown, the
  no-progress limit and progress, and the next eligible time when the API provides them.
- GoalForm gains optional limit fields, validated, and sent in `goal_create.limits`.
- Tests.

## Principal responsibilities, verification, stop conditions

**The principal engineer** (outside the goal criteria):
- the terminal Rust backend and the Low helper;
- wiring ACP, Codex, agy and checkpoints into the protected modules;
- the agy installation;
- crash-recovery root cause;
- continuation qualification;
- native baselines;
- the visual acceptance index.

**Process:** review each diff, reproduce the tests, and merge one task at a time.

**Stop conditions:**
- all merged, so the goal completes;
- the continuation guard blocks the goal;
- the owner pauses;
- a security boundary would be crossed.

No owner approvals are expected: decisions #15 and #16 are approved (APPR4).
