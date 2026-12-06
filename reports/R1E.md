# R1E — WS4 previews: API routes and desktop panel

Date: 2026-12-06
Branch: `r1e-previews-api-panel` (from `main` @ `d2f22ce`, which contains R1A and R1B)
Status: complete, awaiting review.

## What changed

- `src/command_center/api.py`
  - `GET /v1/projects/{id}/tasks/{task}/previews` returns `{configured, previews, launcher}` (and `error`
    when the owner's `previews` block is invalid).
  - `POST`/`DELETE /v1/projects/{id}/tasks/{task}/previews/{name}` start/stop one preview through the
    server's `PreviewManager`. Both use the existing bearer token and `rate_limit_command`.
  - `ApiServer.preview_launcher` is `None` by default (so `serve()` stays unbound, D81). A manager is created
    lazily per process only after a launcher is injected. `preview_port_range` is an optional test-only
    narrowing of the loopback range.
  - `Backend.preview_config(pid)` reads `previews` only from `<project dir>/command_center.json`, never from
    `<state>/config.json`, and validates it with `previews.parse_previews`.
  - `_resolve_worktree` requires the task's registry `worktree` to resolve strictly under
    `<project dir>/worktrees/`, comparing components case-insensitively (the same technique as
    `api_runtime`).
- `tests/test_api.py` — new R1E section (15 tests, including two parametrised ones) using an injected stub
  launcher that starts a real stdlib HTTP server on loopback, as in the R1A tests.
- `apps/desktop/src/api/types.ts` — `PreviewState`, `PreviewStatus`, `PreviewsInfo`, `PreviewControlResult`.
- `apps/desktop/src/api/bridge.ts` — `Bridge.previews`, `previewStart`, `previewStop`; the Tauri
  implementation maps `HTTP 503/409/404/429` to typed outcomes and never rejects; `FakeBridge` seeds previews
  and records control calls.
- `apps/desktop/src/views/PreviewsPanel.tsx` (new) — configured previews, state, loopback URL as text with a
  copy button, Start/Stop, the unbound explanation, config/read/action errors, 5 s refresh cleared on
  unmount.
- `apps/desktop/src/views/PreviewsPanel.test.tsx` (new) — 8 tests.
- `apps/desktop/src/views/RunInspector.tsx` / `.test.tsx` — mount the panel as a "Previews" tab after Files
  (only for a run with a `task_id`). The two existing tab-order/wrap assertions were updated for the new tab;
  no other RunInspector behaviour changed.
- `apps/desktop/src/api/bridge.test.ts` — Tauri and Fake bridge preview tests.
- No `src-tauri` change (out of scope) and no new npm dependency.

## API behaviour and decisions

- **Route/status contract.** `200` for a ready start or a stop; `504` for a readiness timeout; `502` for
  `exited`/`failed`; `400` invalid project/task/name; `404` unknown project/task/configured preview (or no
  live preview to stop); `409` terminal task, invalid previews config, unsafe worktree, or an already-live
  start; `503` with `{"error": "preview launcher not configured"}` while unbound. A non-ready start returns
  the status record so the UI can show `detail`.
- **Terminal states.** `MERGED`, `CANCELLED`, `PARKED`, `REJECTED`: every previews request for such a task
  calls `manager.teardown_task(task)` before answering, and start/stop answer `409`. GET remains `200` and
  shows the resulting `stopped` records.
- **Unbound never executes.** With no launcher the server returns `503` before constructing a manager or
  touching a worktree; the test monkeypatches `previews.PreviewManager` and asserts it is never constructed.
- **Config source.** Only the install config is read. An absent `previews` key means "none configured, no
  error"; malformed JSON, non-object configs, and invalid blocks produce `configured: []` plus a bounded
  `error` on GET, and `409` on start (the message on start is stable and does not echo the block).
- **Worktree.** The registry `worktree` is resolved (relative paths against the project dir) and must be
  strictly under `<project dir>/worktrees/`; `../` escapes and an unrelated absolute path both get `409`
  and the launcher is not called.
- **Stop does not re-read config.** A preview that is already running can be stopped even if the config has
  since become invalid or the name was removed; an unbound server still answers `503`.
- **Idempotence.** Starting an already-live preview is `409` (the manager's `ValueError` is translated, so a
  handler exception cannot reset the connection). A failed/timeout start releases the name for a retry (R1A
  behaviour).
- **Refresh.** GET calls `reap()` first so a process that exited on its own is reported `exited` rather than
  stale `ready`.
- **CORS.** `OPTIONS` now advertises `DELETE` as well as `GET, POST`; no wildcard was added.

## Desktop behaviour

- `PreviewsPanel` selects the live record for a name, else the most recently started one, so stopped history
  never masks a live preview.
- The URL is rendered as `<code>`; there is never an `<a>`. The copy button is shown only for a
  `http://127.0.0.1:<port>/` URL, and the clipboard write is awaited and guarded.
- The unbound state is explained in plain language and disables Start/Stop. An invalid config, a read error
  and a control outcome are all shown as text (server details bounded to 300 chars in the bridge).
- Start/Stop never throw: a 503 is `unconfigured`, 409 `conflict`, 404 `not_found`, 429 `rate_limited`,
  anything else `failed`.
- The 5 s interval is cleared in the effect cleanup; the interval is re-created only when the bridge or ids
  change. A refresh runs after every action.

## Tests run (on the final working tree; HEAD before the report commit)

| Command | Result |
|---|---|
| `python -m pytest` (env `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset) | **649 passed**, 0 failed; exit 0 (386.98 s) |
| `node node_modules/typescript/bin/tsc --noEmit -p .` (from `apps/desktop`) | no diagnostics; exit 0 |
| `node node_modules/vitest/vitest.mjs run` (from `apps/desktop`) | 56 files passed; **668 passed, 1 skipped** (669); exit 0 |

Focused runs used while working (same code, before the whole-suite runs):

- `python -m pytest tests/test_api.py -k previews -q` → 15 passed, 32 deselected.
- `python -m pytest tests/test_api.py -q` → 47 passed.
- `node node_modules/vitest/vitest.mjs run src/views/PreviewsPanel.test.tsx src/api/bridge.test.ts
  src/views/RunInspector.test.tsx` → 3 files, 55 passed.

Whole-suite coverage of the new Python tests is included in the 649 (test_api.py went from 32 to 47 tests).
The known `ActivityView` stress test did not time out here.

## Decisions made alone, with reasons

1. **Tab placement.** Previews is appended after Files, so the "next to Diff/Files" intent is met while the
   older ArrowLeft-from-Timeline contract is untouched. The two existing assertions that enumerated the tabs
   and the right-edge wrap were updated; that is the only modification to `RunInspector.test.tsx` besides
   the new tab test.
2. **Absent vs invalid config.** A missing `previews` key is not an error (most projects have none); a present
   but malformed block is. This keeps GET useful for projects that never opted in while surfacing typos.
3. **503 after task/terminal checks.** For a terminal task the server tears down and returns `409` even if no
   launcher is bound; otherwise unbound is `503`. Both are safe because neither executes anything.
4. **`preview_port_range` test hook.** The assignment names only `preview_launcher`; a small optional attribute
   lets API tests use a free range instead of competing for 41000–41999. Default behaviour is unchanged.
5. **No new CSS.** The panel reuses the existing card/chip/button classes, so no colour literals or new tokens
   were introduced (V01).
6. **Stop ignores current config.** Stopping is a safety-positive action; requiring a still-valid config would
   make a running preview unkillable after an owner edit.

## Limitations / open questions

- **Tauri command.** `apps/desktop/src-tauri/` is out of scope. The bridge calls
  `api_preview_control({projectId, taskId, name, action})`; until the NEXUS principal adds it, Start/Stop in the
  desktop will resolve to `failed` with the Tauri error text. Reads (`api_get`) work today.
- **Production launcher.** `serve()` leaves `preview_launcher` None, so production reports `unbound` and
  answers `503`; binding it to the Low-integrity / owned-job launcher is the principal's D81 work.
- **Heavy lane.** The prescribed `orch.py heavy acquire --package R1E` call was refused by the privacy guard
  ("recursive enumeration of the user profile root (inside a script the command runs)"). I did not work around
  it. The whole `pytest` suite then ran without the lane and took 6:26, over the 5-minute heavy threshold;
  this is recorded here rather than hidden.
- The panel polls every 5 s; there is no SSE route for preview state (not requested).
- Preview status records are historical; the panel shows the live one for a name, but a name started, stopped
  and started again within one poll window shows only the manager's records (the newest live one is chosen).
