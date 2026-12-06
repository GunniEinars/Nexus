# R8A — Preview start/stop qualification driver (WS4)

## What changed

- `docs/operations/probes/preview_drive.mjs` (new) — native-lane driver for per-task previews. It drives the real
  desktop over CDP: **Runs & review → the run for the task → Previews tab**, starts the first configured preview,
  waits for `ready` and the loopback URL, fetches that URL, exercises the D26 second-start refusal, stops the
  preview, and checks the port stops answering. One JSON result is printed last; exit code 0 only when every check
  passed. A `finally`-style block stops any preview the run started if a later check fails.
- `tests/test_drivers_syntax.py` (new) — module-level `DRIVERS = [...]` list and one parametrized test that asserts
  each listed driver exists and then runs `node --check <path>` (60 s timeout) when `shutil.which("node")` finds
  Node ≥ 22; otherwise it skips. R8B/R8C can append one path each.
- `reports/R8A.md` (this file).

No protected file, `package.json`/lockfile, Cargo file or application code was touched. No new dependency.

## Selectors used (from component sources)

| Purpose | Selector / text | Source |
| --- | --- | --- |
| Open Runs & review | nav button whose text starts with `Runs & review` | `apps/desktop/src/App.tsx:51`, `:218` |
| Run list | `ul.run-list` (aria-label `Runs`), one button per run | `apps/desktop/src/App.tsx:272-282` |
| Selected run | `ul.run-list button[aria-current='true'] .run-id` | `apps/desktop/src/App.tsx:275` |
| Task of a run | `.run-inspector dl.ri-facts` `dt` `Task` → next `dd`; `Run id` likewise | `apps/desktop/src/views/RunInspector.tsx:331-338` |
| Previews tab | `.run-inspector button[role='tab'][data-tab='previews']` | `apps/desktop/src/views/RunInspector.tsx:274`, `:350-357` |
| Previews panel | `section[aria-label='Previews']` | `apps/desktop/src/views/RunInspector.tsx:569-577` |
| Live task discovery (auto) | `.plan-board section[aria-label]`, `.plan-card-select strong` | `apps/desktop/src/views/PlanView.tsx:714`, `:727-729` |
| Preview row / name / state | `li.previews-row`, `.previews-name`, `.state-chip` | `apps/desktop/src/views/PreviewsPanel.tsx:139-143` |
| URL (text only) | `.previews-url code` | `apps/desktop/src/views/PreviewsPanel.tsx:144-158` |
| Detail | `.previews-detail` | `apps/desktop/src/views/PreviewsPanel.tsx:172` |
| Start / Stop | `button[aria-label="Start preview <name>"]`, `...Stop preview...` | `apps/desktop/src/views/PreviewsPanel.tsx:161`, `:166` |
| Action error | `p[role='alert']` inside the panel | `apps/desktop/src/views/PreviewsPanel.tsx:125`; text from `outcomeMessage` `:42-56` |
| Unbound launcher / loading | `p[role='status']` / `p.ri-side-empty` | `apps/desktop/src/views/PreviewsPanel.tsx:116`, `:122` |

URL validation is the driver's own rule (`^http://(127.0.0.1|localhost):<1..65535>(/...)?$`), slightly wider than
the panel's copy affordance (`PreviewsPanel.tsx:10`, which requires `127.0.0.1` and a trailing `/`).

## Decisions made alone (and why)

1. **First listed preview.** The panel has no separate "configured default" marker; it renders the owner's
   `previews` names in configuration order (`PreviewsPanel.tsx:130`). The driver starts the first row.
2. **Task id is optional on the command line.** The assignment's driver signature is
   `<cdp-port> <out-dir> <task-id>`, but `docs/operations/probes/qualify_w3_ui.py` forwards only the CDP port and
   the out directory (`qualify_w3_ui.py:40`; it does not pass `sys.argv[4:]`). The driver therefore also reads
   `DCC_PREVIEW_TASK` from the inherited environment and, if neither is set, discovers a non-terminal task from
   the Plan board that has a run. This lets the unmodified native-lane wrapper run it. The explicit argument still
   takes precedence.
3. **Refusal path = second start while running.** `PreviewsPanel` has no name input and disables Start while a
   preview is live (`PreviewsPanel.tsx:162`). The driver re-enables that disabled button in the DOM and clicks the
   same element, so the panel's own `control(name, "start")` handler and the real API call run. The API answers
   HTTP 409 (`api.py:948-950`); `bridge.ts:249` maps it to `conflict`, and `PreviewsPanel.outcomeMessage`
   intentionally renders a fixed owner-facing sentence rather than the raw body (`PreviewsPanel.tsx:46-48`).
   The driver records that exact visible text as data and only passes if it appears **and** the row still shows the
   same single `ready` record with the same URL. (Changing the component to surface the raw API body is out of this
   task's write scope; noted as a follow-up.)
4. **Never stop a preview the run did not start.** If the chosen preview is already `starting`/`ready` at
   precondition time, the driver fails without touching it. `startAttempted` is only set after the Start click, so
   cleanup never stops a pre-existing preview.
5. **Bounds.** 30 s for the run list / plan board, 20 s for the panel and the refusal alert, 180 s for `ready`
   (server-side `timeout_s` defaults to 30 s and is capped at 300 s), 60 s for the stopped state, 15 s for the port
   to stop answering, 45 s for cleanup. At most 200 runs are scanned; the list is not virtualized.
6. **Screenshot failure is a failed check** (a missing artifact is not "pass with a note").

## Commands run and results (all on the final head content)

- `node --check docs/operations/probes/preview_drive.mjs` → **exit 0** (run after the last edit).
- `python -m pytest tests/test_drivers_syntax.py -q` → **1 passed**, exit 0.
- Whole suite, final head `8be38d1`:
  - `python -m pytest -q` → **1161 passed in 559.10s (0:09:19)**, `PYTEST_EXIT=0`.
  - Earlier on the same content, one full run reported **1161 passed** (no failure), and one full run reported
    **1 failed, 1160 passed, exit 1** on `tests/test_mode1_preview.py::test_low_agent_finds_python_through_its_own_shims`.
    That test passed in isolation (`1 passed`, exit 0) and in the other two full runs; it spawns a Low-integrity
    `cmd /c python` shim and is unrelated to this change. The final full run above is green.
  - Env for every Python run: `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset.

### Heavy lane

The whole suite takes > 5 minutes, so the required heavy-lane acquire command (the exact path given in the
assignment) was attempted first:

```
C:/Users/goe/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0/python.exe
  C:/Users/goe/.dcc/runtime/50b7f0bcfe0f/src/command_center/orch.py heavy acquire --package R8A --summary "..."
```

The global privacy guard refused it before it ran: `CONTENT-FREE GUARD (WORKFLOW 4.2): this call touches a
protected location (recursive enumeration of the user profile root (inside a script the command runs))...`. Per the
hard rules I did not work around the guard (no alternate path/spelling/tool). No lane was held, so nothing was
released. The suite was therefore run directly; it took 9-12 minutes per full run. This is the one process
discipline gap in this task and needs the principal's attention on the lane.

## Native-lane command for the principal

Preconditions: a built `apps/desktop/src-tauri/target/release/dcc-desktop.exe`; the project's
`command_center.json` has a valid `previews` block; the chosen task is **non-terminal**, has a worktree and a
recorded run; no preview for it is already live. The desktop must have its local API reachable (the API's
`serve()` binds the Low-integrity preview launcher on Windows, `api.py:1219-1221`).

```powershell
# Task id supplied through the environment because qualify_w3_ui.py forwards only port and out dir.
$env:DCC_PREVIEW_TASK = "<LIVE_TASK_ID>"
python docs/operations/probes/qualify_w3_ui.py dcc-auto <OUT_DIR> preview_drive.mjs
```

If the wrapper is extended to forward extra arguments, the equivalent is:

```
python docs/operations/probes/qualify_w3_ui.py dcc-auto <OUT_DIR> preview_drive.mjs <LIVE_TASK_ID>
```

Expected artifacts in `<OUT_DIR>`: `previews-running.png`, `previews-refusal.png`, `previews-stopped.png`. The
driver prints one JSON object last (`ok`, `nonce`, `task_id`, `preview`, `url`, `checks`, `screenshots`) and exits
0 only when every check passed. The screenshot names are not prefixed by the wrapper, as the assignment specifies.

## Limitations / open questions

- The panel renders the fixed conflict sentence, not the raw `HTTP 409: preview is already live` body (see
  decision 3). The report records what the owner actually sees.
- The refusal check needs a real live preview and therefore a task the API considers non-terminal; on a terminal
  task the API refuses the first start ("task is not live for previews"), which the driver reports as a failed
  `preview ready` check with the panel alert text.
- The auto-discovery path requires at least one non-terminal task in the Plan board with a run whose previews are
  configured. The explicit task id is the intended route.
- The driver was syntax-checked only. Per the task rules it was not connected to a desktop and no preview was
  started in this session; the principal runs it on the native lane.
