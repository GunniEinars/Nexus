# R9B — File and worktree inspection driver (WS5)

## What changed

- `docs/operations/probes/files_drive.mjs` (new) — native-lane qualification driver for the Files browser in the
  **real** desktop build. Over CDP on the loopback port only (`Runtime.enable`, `Page.enable`,
  `Runtime.evaluate`, `Page.captureScreenshot`) it:
  1. opens **Runs & review** and selects the **most recent run of `<task-id>`** (the run list is reversed, so the
     first matching run is the newest; a run carries its task id only in the inspector facts);
  2. opens that run's **Files** tab and reads the committed directory listing (non-empty, or a stated
     empty/truncated state) → `files-tree.png`;
  3. opens a listed text file and checks that the `File content: <path>` group contains only the FileBrowser row
     structure (`div.fb-line` → `span.fb-line-no` + `span.fb-line-text`, line numbers 1..N, no other elements) →
     `files-file.png`;
  4. reads the **Changes** tab, picks a changed file (rename forms normalised to the After path), shows it on
     **After** then **Before** through the `Reference` toggle, and accepts a text difference or the exact
     `not present before this task` text → `files-before.png`;
  5. opens the **Changes** tab diff section for that file → `files-diff.png`.
- `tests/test_drivers_syntax.py` — appended `docs/operations/probes/files_drive.mjs` to `DRIVERS` and extended the
  comment (one entry + comment, as the file asks).
- `reports/R9B.md` (this file).

No protected file, Python runtime code, desktop source, dependency manifest/lockfile or Cargo file was touched. No
new dependency: the driver uses Node ≥ 22 built-ins only (`fs`, `path`, `crypto.randomUUID`, global `WebSocket` and
`fetch`). It is read-only: it never clicks approve/merge/reject/send and never navigates the app itself; the only URL
it opens is the CDP loopback endpoint.

## Refusal (D26) and legitimate path

- **Legitimate path:** tree listing → open file → After/Before reference toggle → Changes diff. All four have
  dedicated checks, and the driver fails if any is missing.
- **Refusal:** `review/FileBrowser.tsx` has **no free-text path input** (there is no `input` or `textarea` in the
  component). The driver verifies this at run time: it requires `0` `input`/`textarea` inside `#ri-panel-files`
  **and** `0` in the active run inspector while the Files tab is open, and records the literal result
  `no path input exists`. The tree is navigated only by its own buttons.
- **Above-root check:** after clicking the breadcrumb root the driver requires exactly one crumb, `root`, marked
  `aria-current="page"`, path `""`, and rejects any crumb containing `..`, a drive letter or `Windows`. There is no
  parent/up control in `nav[aria-label="Breadcrumb"]`.

## Flow and checks

1. Validate arguments before any connection: task id against `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`, CDP port
   `1..65535`, non-empty output directory. An invalid task id refuses before `fetch`/`WebSocket`.
2. Connect to a `page` target whose `webSocketDebuggerUrl` is `ws:` on `127.0.0.1`/`localhost` **and** the same
   numeric port.
3. Open `Runs & review`, read `ul.run-list`, iterate (up to 200) and select the first run whose `dl.ri-facts`
   `Task` equals the argument; fail clearly when no run matches.
4. Open `Files` (rendered only for runs with a task id), wait for the panel and a stable root listing.
5. Record the listing evidence and take `files-tree.png`.
6. Run the refusal and above-root checks (see above).
7. Breadth-first (bounded: 10 directories, 10 files) find a file that renders a text `File content` group; verify
   the group structure, label and line numbers; take `files-file.png`.
8. Open `Changes`; collect changed paths from `.dv-file-list .dv-path` **and** `section.dv-section` labels.
9. Normalise git rename forms (`old => new`, `dir/{old => new}.ts`) to the After path, try text-like paths first
   (max 6), then fall back to the text file from step 7 and the remaining diff paths (max 8 total). For each
   candidate: require a text After view, click `Before`, and accept only `not present before this task` or a text
   difference. Take `files-before.png`.
10. Open `Changes`, scroll the section for the chosen file into view, require a rendered diff row or the section's
    stated no-text/binary note, and take `files-diff.png`.

All waits are bounded (8–60 s per step; CDP calls time out at 60 s) and wait for content, not a fixed sleep. Page
functions receive JSON-serialized arguments; page text is never evaluated. The result is a single JSON object printed
last (`nonce`, `ok`, `task_id`, `run_id`, `changed_file`, `checks`, `screenshots`); the process exits 0 only when
every check passed.

A directory listing is waited for with two consecutive matching reads 250 ms apart, so a render where the breadcrumb
has already advanced but the previous listing is still visible does not count as the new directory. File views must
show the same `ref_name` in `.fb-file-meta` as the tree in `.fb-ref-name`, so a stale After view cannot be mistaken
for Before during the reload.

## Selectors used (source file:line)

| Purpose | Selector / text | Source |
| --- | --- | --- |
| Open Runs & review | nav button/link text starting `Runs & review` | `apps/desktop/src/App.tsx:51`, `shell/Sidebar.tsx` |
| Run list (newest first) | `ul.run-list[aria-label='Runs']`, `button .run-id`, `button[aria-current='true']` | `App.tsx:272-283`; reversal `App.tsx:273` |
| Inspector facts | `.run-inspector dl.ri-facts` `dt` `Run id` / `Task` → `dd` | `views/RunInspector.tsx:331-338` |
| Files tab exists only with a task | tabs array `...(run.task_id ? [files, previews] : [])` | `RunInspector.tsx:274` |
| Tabs | `.run-inspector button[role='tab'][data-tab='files'/'changes']`, `aria-selected` | `RunInspector.tsx:350-357` |
| Files panel | `section[aria-label='Files']#ri-panel-files` | `RunInspector.tsx:556-567` |
| Changes panel | `section[aria-label='Changes']#ri-panel-changes` | `RunInspector.tsx:538-554` |
| Reference toggle | `[role='group'][aria-label='Reference'] button` `After` / `Before`, `aria-pressed` | `review/FileBrowser.tsx:133-140` |
| Ref label / ref name | `.fb-ref-label` (`task branch` / `base, before this task`), `.fb-ref-name` | `FileBrowser.tsx:141-144` |
| Breadcrumb | `nav[aria-label='Breadcrumb'] button.fb-crumb`, `aria-current` | `FileBrowser.tsx:147-157` |
| Listing | `[aria-label='Directory listing']` | `FileBrowser.tsx:160` |
| Loading / error / missing | `[role='status']` `Loading files…`; `[role='alert']`; `.fb-state` | `FileBrowser.tsx:161-177` |
| Note / truncated / empty | `.fb-note`; `.fb-truncated` (`listing truncated`); `.fb-empty` | `FileBrowser.tsx:181-184` |
| Entries | `.fb-entry`, `.fb-dir`, `.fb-file`, `.fb-name` | `FileBrowser.tsx:186-207` |
| Viewer states | `.fb-file-path`, `.fb-file-meta`, `.fb-binary`, `.fb-empty` (`empty file`), `.fb-state` (`not present before this task`, `removed by this task`) | `FileBrowser.tsx:225-239` |
| File content | `[role='group'][aria-label='File content: <path>']` → `.fb-line` → `.fb-line-no`, `.fb-line-text` | `FileBrowser.tsx:241-248` |
| Changes loading / state / error | `.dv-loading`; `.dv-state`; `[role='alert']` | `review/DiffView.tsx:238-246` |
| Changed file list | `.dv-file-list .dv-path` | `DiffView.tsx:285-297` |
| Diff sections / rows | `section.dv-section[aria-label='Changes for <path>']`, `.dv-hunk`, `.dv-row` | `DiffView.tsx:340-354`, `:364-429` |
| Integrated diff label | `.dv-integrated` | `DiffView.tsx:272-277` |

## Decisions made alone (and why)

1. **"Most recent run" = first match in the rendered run list.** `App.tsx:273` renders `[...snap.runs].reverse()`,
   and the inspector is the only place a run exposes its task id (`RunInspector.tsx:331-338`). The driver iterates
   the DOM order and stops at the first run whose `Task` fact equals the argument. It caps the scan at 200 runs.
2. **The refusal is the "no path input exists" branch, not a traversal attempt.** The current `FileBrowser.tsx`
   contains no `input`/`textarea`; typing a traversal string is impossible through the UI. The driver therefore
   asserts zero `input`/`textarea` in `#ri-panel-files` and zero in the active inspector and records
   `no path input exists`. If a future build adds a path input this check fails rather than silently passing; that
   build would need a traversal case.
3. **Changed-file choice prefers the Changes tab, then a text file whose refs differ.** Paths are collected from
   both the file nav and the section labels; git rename spellings are normalised to the After path for navigation.
   The driver tries up to six text-like changed paths, then falls back to the text file found in step 7 and the
   remaining diff paths (eight attempts total). It accepts only a text difference or the exact
   `not present before this task` text, which is the assignment's criterion.
4. **Stale-view guards.** A file view is accepted only when `.fb-file-meta` starts with the current `.fb-ref-name`
   and the toggle label matches the requested ref; directory waits require two stable reads. This costs a little
   latency but prevents counting the old After content as Before.
5. **Structure check is strict.** The `File content` group may contain only `div.fb-line` direct children, each with
   exactly two spans (`.fb-line-no`, `.fb-line-text`), and line numbers must be 1..N. Any other descendant is
   counted as an extra element. This is the run-time proof that content is rendered as text rows, not HTML.
6. **Extra screenshot.** `files-before.png` is captured while the Before view is shown. The assignment requires
   tree/file/diff screenshots; the extra Before image is visual evidence for the Before/After check and is listed
   in the result.
7. **Task id shape exactly as assigned** (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`), validated before the CDP `fetch` and
   socket. The port and output directory are also validated before connecting.

## Commands and results (final head)

- `node --check docs/operations/probes/files_drive.mjs` → exit **0**.
- `node docs/operations/probes/files_drive.mjs 1 tmp-r9b-refusal "bad/id"` →
  `{"ok":false,...}` with checks `task id accepted: false` and `CDP connected: false` (detail
  `invalid arguments; refusing to connect`), exit **1**. This exercised the pre-connection refusal; no directory was
  created and no socket was opened.
- `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest tests/test_drivers_syntax.py -q` →
  `6 passed in 0.68s`, exit **0**.
- `env -u DCC_DATA_ROOT -u ADCC_ROLE -u ADCC_TASK_ID python -m pytest -q` →
  `1354 passed, 6 xfailed in 528.27s (0:08:48)`, exit **0**. (The known `SyntaxWarning` at
  `tests/test_profiles.py:143` appeared during collection; no test failed.) This run was made on the final driver
  head after the small exact-label diff-section fix; an earlier identical run before that fix reported
  `1354 passed, 6 xfailed in 526.59s`.
- The prescribed heavy-lane acquire command was attempted before the full run but was **refused by the session's
  content-free privacy guard** (it classified the command as touching a protected user-profile path). The guard was
  not worked around, so the full suite was run directly in the worktree; the final run took 528.27 s.

## Native-lane command (not run here)

The rules for this task forbid launching the desktop or connecting a driver here. The principal should run:

```
python docs/operations/probes/qualify_w3_ui.py dcc-auto <out> files_drive.mjs <task-id>
```

The wrapper runs `node files_drive.mjs <cdp-port> <out> <task-id>` (`qualify_w3_ui.py:40` forwards extra args).
Expected screenshots: `files-tree.png`, `files-file.png`, `files-before.png`, `files-diff.png`.

## Limitations and open questions

- **Not natively exercised in this session.** Only `node --check`, the pre-connection refusal, and the Python suite
  were run; the desktop/CDP path remains for the principal's native lane. No evidence is claimed for that path.
- **Deletions.** A task that only deletes files has no After entry for those paths, so the driver cannot open them
  on After; it falls back to another After-present changed file. If the task has no such file it fails clearly
  rather than inventing a comparison. Handling a pure deletion would need a Before-first navigation variant.
- **Future path input.** If the Files browser later gains a path input, the refusal check fails; a traversal case
  (`../../../../Windows/win.ini` rejected, no content) must then be added.
- **Rename normalisation** for navigation is a heuristic for git's `old => new` / `{old => new}` spellings; the raw
  diff path is always also included when matching the diff section, so a rename can still be scrolled to.
- **Run scan cap.** The run scan stops at 200 runs and at the first match. If the desktop holds more than 200 runs
  and the task's newest run is older than that, the driver reports "no run in the list reports task …" rather than
  scanning the whole history.
