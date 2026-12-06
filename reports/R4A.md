# R4A — Integrated terminal front end (WS5; D90)

Status: implementation complete; front-end only. The ConPTY/Low-helper backend in `src-tauri` is the principal
engineer's separate task, so the runtime IPC path was not exercised here.

## Files changed

| File | Change |
|---|---|
| `apps/desktop/src/terminal/bridge.ts` | `TerminalBridge` contract, `TauriTerminalBridge` (dynamic `invoke`/`listen` imports), `FakeTerminalBridge`, UTF-8 `chunkUtf8` split at 64 KiB, resize clamps, 4-session constant. |
| `apps/desktop/src/terminal/model.ts` | Pure session attribution, permanent banner text/tone, ended label, newline detection and paste line count. |
| `apps/desktop/src/terminal/xterm.ts` | Lazy xterm + `FitAddon` construction and D90 options; only the fit addon is loaded. |
| `apps/desktop/src/terminal/TerminalView.tsx` | Engineer-group view: owner/task-low open form, tab list, per-session banner, xterm panes, event routing, resize, copy/paste, confirmations, `terminal_list` restore, Runs & review note. |
| `apps/desktop/src/terminal/terminal.css` | Signal 2 token-only styling (V01); owner banner amber/caution, task banner neutral. |
| `apps/desktop/src/terminal/model.test.ts` | Labels, banners derived from open results, ended text, paste line counting. |
| `apps/desktop/src/terminal/TerminalView.test.tsx` | Behavioural tests with the fake bridge and mocked xterm/fit/ResizeObserver. |
| `apps/desktop/src/terminal/rules.test.ts` | Source-level guards: only `@xterm/addon-fit`, no mobile terminal import, no storage/HTML sink/window opening. |
| `apps/desktop/src/App.tsx` | Section registration only: one `Terminal` entry (Engineer group), the render branch, and a `TauriTerminalBridge` instance passed as the view's bridge prop. |
| `reports/R4A.md` | This report. |

No dependency files (`package.json`, `package-lock.json`, `Cargo.toml`, `Cargo.lock`), protected modules or `src-tauri`
files were touched.

## Contract implemented

- `terminal_open({projectId, taskId, profile, cols, rows})` — owner sends `taskId: null`; task-low sends the selected
  snapshot task. Initial size is 80×24.
- `terminal_write({sessionId, data})` — every call is at most 64 KiB of UTF-8; larger input is split on code-point
  boundaries.
- `terminal_resize({sessionId, cols, rows})` — clamped to cols 20–400 and rows 5–200 in the view and again in the
  Tauri bridge.
- `terminal_close({sessionId})`, `terminal_close_all()`, `terminal_list()`.
- Event `nexus-terminal` with `kind` `data|exit|error|closed`; events are routed by `session_id`, unknown ids are
  ignored, and `data` is written only into xterm. `error`/`detail` is untrusted React text.
- Args are camelCase at the JS boundary; returned fields and event payloads are snake_case as the Rust side emits them.

## Decisions made alone (and why)

1. **Appended the section instead of inserting it inside the Engineer block.** `SECTIONS` order drives Alt+1…9; the
   existing test expects Alt+8 = Quality and Alt+9 = Projects. Appending the entry keeps every existing shortcut stable,
   while the Sidebar (which groups by `group`) still renders Terminal in the Engineer group after Quality.
2. **No `terminal_close_all()` on mount.** The research note §6.10 suggested it after a webview reload, but this
   task's requirement 9 and D90 explicitly require showing surviving sessions from `terminal_list()` and attaching the
   stream. I followed the task requirement: list and show, never hide or silently close.
3. **The 4-session cap counts tabs, including ended-but-undismissed tabs.** Ended sessions "stay visible until
   dismissed" (requirement 8); while they are visible they occupy one of the four tabs, so Open stays disabled with the
   reason until the owner dismisses one. Dismissing frees the slot.
4. **One close leaves an ended tab; "Close all" clears the tab list.** A running tab close is confirmed, then the tab
   remains as `ended` until dismissed. "Close all" is an explicit owner action to close everything, so after
   `terminal_close_all()` resolves the view clears its tabs.
5. **Paste/close confirmations are in-app dialogs, not `window.confirm`.** An in-app dialog shows the paste line count,
   is keyboard/test accessible, and does not depend on a blocking browser dialog (which jsdom does not implement).
6. **Leaving the Terminal section does not close sessions.** The xterm instances are disposed on unmount, but the
   backend session is left alone; returning re-runs `terminal_list()` and shows it as reported. This is what makes the
   D90 restore path meaningful and avoids killing a shell just because the owner changed sections.
7. **Ctrl+Shift+C / Ctrl+Shift+V are handled on the pane, in addition to the buttons.** Copy reads only the current
   selection; paste reads the clipboard only on the explicit action and confirms multi-line text.
8. **No `onTitleChange` subscription anywhere.** Window/document title is never derived from terminal output.

## Commands and results (run in this worktree)

From `apps/desktop`:

```
node node_modules/typescript/bin/tsc --noEmit -p .
  exit code 0 (no diagnostics)

node node_modules/vitest/vitest.mjs run
  Test Files  60 passed (60)
  Tests       738 passed | 1 skipped (739)
  exit code 0
```

The individual terminal files also passed on their own (`src/terminal`: 3 files, 25 tests). The full suite ran in about
30 s, so the heavy lane was not needed. No Python code changed, so `pytest` was not run.

## Evidence coverage (tests)

- Exact open args for owner (`taskId: null`) and task-low (chosen task), plus refusal when task-low has no task and the
  legitimate open once one is chosen (D26).
- Typed input write; >64 KiB input split into two ≤64 KiB chunks that reassemble to the original.
- `nexus-terminal` data event written into the terminal; a different session id is ignored.
- Resize clamping at both bounds and the debounced `ResizeObserver → fit() → resize` path.
- Close confirmation (cancel then confirm) and close-all confirmation.
- Banners for both profiles, asserted from the open result and their caution/neutral class.
- Multi-line paste confirmation with line count (cancel writes nothing; confirm writes) and single-line paste written
  directly; explicit copy uses the selection.
- Exactly one `loadAddon` call with a `FitAddon`; hardened options (`scrollback: 5000`, no-op `linkHandler`,
  `windowsPty.backend === "conpty"`, `logLevel: "error"`, `allowProposedApi: false`).
- Ended `(exit 7)` display and dismissal; `terminal_list` restore of running and ended survivors with stream attach.
- 4-session cap with a visible reason.
- No `localStorage`/`sessionStorage` writes; source tests assert no other `@xterm/addon-*` import, no mobile import of
  terminal code or xterm, no HTML sink and no `window.open(` in `src/terminal`.

## Limitations and untested risks

- **Front-end only.** `terminal_open/write/resize/close/close_all/list` and the `nexus-terminal` emit are not
  implemented in this worktree; `src-tauri` is protected and owned by the principal engineer. The IPC round trip, the
  real ConPTY behaviour and Low-integrity verification remain unverified here.
- xterm and `@xterm/addon-fit` are mocked in jsdom, as the environment has no canvas/matchMedia-backed terminal. The
  real DOM renderer, real fit measurements and WebView2 behaviour were not exercised.
- The view does not call `terminal_close`/`terminal_close_all` on component unmount (see decision 6), so sessions can
  outlive a section switch within one app run. Desktop exit must call `terminal_close_all` in the Rust/App lifecycle
  (wiring request below).
- The clipboards are browser-level (`navigator.clipboard`); permission/availability failures are shown as text and do
  not write to the PTY.
- No native qualification (ConPTY open/I-O/resize/close, job cleanup, Low-integrity checks) was performed; that is the
  principal engineer's backend task.

## Wiring request for the principal

No protected file change is needed beyond the backend itself. The Rust side must:

1. Register `terminal_open`, `terminal_write`, `terminal_resize`, `terminal_close`, `terminal_close_all`,
   `terminal_list` and emit `nexus-terminal` to the `main` window, with the camelCase JS argument names and snake_case
   result/event fields used by `bridge.ts`.
2. Enforce the same limits server-side: ≤64 KiB UTF-8 per write, cols 20–400, rows 5–200, at most 4 live sessions.
3. Call the equivalent of `terminal_close_all` when the desktop window/app exits; the front-end view intentionally
   does not own that lifecycle.

`App.tsx` already constructs `TauriTerminalBridge` and passes it as the `TerminalView` bridge prop; the view is not
rendered in the mobile build (`src/mobile` has no import of it, guarded by a test).
