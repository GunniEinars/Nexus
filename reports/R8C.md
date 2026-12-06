# R8C — Visual feedback import, before/after and task-link driver (WS2 remainder)

Worktree: `C:/Users/goe/.dcc/projects/dcc-auto/worktrees/wt-r8c-visual-import-driver` (branch
`r8c-visual-import-driver`, from `main`). Mission R8 (goal G-R8-qualify), task C. Read `AGENTS.md`,
`docs/DECISIONS.md` D26/D53/D90, the R8 mission, `qualify_w3_ui.py`, `gallery_drive.mjs`,
`preview_drive.mjs`, `VisualView.tsx`, `AnnotationCanvas.tsx` and `importImage.ts` before writing.

## What changed

- `docs/operations/probes/visual_import_drive.mjs` (new) — native-lane qualification driver for the Visual feedback
  remainder. Over loopback CDP only it:
  1. opens **Visual feedback**, writes a tiny `.txt` into `<out-dir>` and puts it on the real file input with
     `DOM.setFileInputFiles`; the D26 refusal must show `Only PNG or JPEG images can be imported.` and must create
     no imported record (no `Imported:` line, no annotation canvas, no annotations, same capture count);
  2. imports `fixtures/visual-import-sample.png` (absolute path resolved from the driver's own directory), checks the
     accepted line (`Imported: … · 640 × 360 px · PNG · local only`) and that the base image is a local `blob:`
     URL, then draws one box on `[data-testid="ac-overlay"]` with real `Input.dispatchMouseEvent` drag;
  3. selects an existing server capture in **Compare imported screenshot with capture**, checks the before/after
     block (slider at 50 and side-by-side mode with both images), then opens that same capture in the gallery, links
     its feedback draft to `<task-id>` with **Link to task**, and checks the draft shows the task id.
  It never clicks a send/submit control: both drafts are left unsent. One JSON result is printed last (`nonce`,
  `ok`, `task_id`, `fixture`, `refusal`, `imported`, `comparison`, `task_link`, `draft`, `checks`, `screenshots`);
  exit 0 only when every check passed. Node ≥ 22 built-ins only.
- `docs/operations/probes/fixtures/visual-import-sample.png` (new) — **22,298 bytes**, 640 × 360, PNG color type 2
  (truecolor), generated with the Python stdlib snippet below.
- `tests/test_drivers_syntax.py` — appended `docs/operations/probes/visual_import_drive.mjs` to `DRIVERS` (one
  entry). No other change.
- `reports/R8C.md` (this file).

No protected file, runtime code, desktop source, `package.json`/lockfile, Cargo file or dependency was touched.

## PNG generator (stdlib only; only the PNG is committed)

Run from the repository root:

```python
import struct, zlib
W, H = 640, 360
rows = []
for y in range(H):
    row = bytearray([0])
    for x in range(W):
        r = 28 + (x * 40) // (W - 1)
        g = 38 + (y * 50) // (H - 1)
        b = 58 + ((x + y) * 60) // (W + H - 2)
        if 70 <= x < 570 and 60 <= y < 300:          # panel
            r, g, b = 236, 238, 244
        if 70 <= x < 570 and 60 <= y < 92:           # title bar
            r, g, b = 30, 42, 66
        if 100 <= x < 300 and 120 <= y < 250:        # card 1
            r, g, b = 208, 216, 230
        if 340 <= x < 540 and 120 <= y < 250:        # card 2
            r, g, b = 200, 226, 214
        if 360 <= x < 450 and 150 <= y < 210:        # green accent square
            r, g, b = 34, 160, 120
        if 100 <= x < 300 and 225 <= y < 242:        # amber bar
            r, g, b = 224, 168, 48
        row += bytes((r, g, b))
    rows.append(bytes(row))
raw = b"".join(rows)

def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
       + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
with open("docs/operations/probes/fixtures/visual-import-sample.png", "wb") as f:
    f.write(png)
```

Checked here: magic bytes `89 50 4E 47 0D 0A 1A 0A`, IHDR 640 × 360, depth 8, color type 2, 22,298 bytes
(≤ 50 KB).

## Selectors used (source file:line)

| Purpose | Selector / text | Source |
| --- | --- | --- |
| Open Visual feedback | `nav button, nav a` whose text starts with `Visual feedback` | `apps/desktop/src/App.tsx:52`; `shell/Sidebar.tsx:55-56` |
| Import panel | `section[aria-label='Import an external screenshot']` | `views/VisualView.tsx:712` |
| File input | `input[type="file"][aria-label="Screenshot file"]` | `views/VisualView.tsx:723-724` |
| Accepted line | `p.vv-muted` text `Imported: <name> · W × H px · PNG|JPEG · local only` | `views/VisualView.tsx:735-738` |
| Refusal alert | `p[role="alert"]` text `Only PNG or JPEG images can be imported.` | `views/VisualView.tsx:731`; `visual/importImage.ts:8`, `:57-64` |
| Imported base image | `img[alt="Imported screenshot (annotation base)"]`, `src` is `blob:` | `views/VisualView.tsx:743-745`; `visual/importImage.ts:145` |
| Import tool toolbar / Box | `[aria-label='Imported screenshot annotation tools'] button` text `Box` | `views/VisualView.tsx:740-742`; `:219-223` |
| Annotation overlay / list | `[data-testid="ac-overlay"]`; `.ac-list li`; `.ac-item-kind` | `visual/AnnotationCanvas.tsx:279`, `:318-330` |
| Compare select | `select[aria-label="Compare imported screenshot with capture"]` | `views/VisualView.tsx:749-759` |
| Before/after block | `.vv-compare`; imgs `Capture <id>` and `Imported screenshot`; range `aria-label="Before/after split"` | `views/VisualView.tsx:276-325`, `:301-321` |
| Side-by-side | `.vv-compare-modes` buttons `Side by side` / `Slider`; `[data-testid="vv-side-by-side"]` | `views/VisualView.tsx:288-296`, `:302-311` |
| Capture cards / gallery | `[data-testid="vv-capture-card"]` inside `.vv-grid` | `views/VisualView.tsx:133-134`, `:902-907` |
| Capture detail | `.vv-detail[aria-label="Capture <id>"]` | `views/VisualView.tsx:462` |
| Task link control | `select[aria-label="Link to task"]`, option value/text `<task-id>` | `views/VisualView.tsx:496-502`, `:408` |
| Draft send control (never clicked) | `.vv-detail button` text starts `Send to the principal` | `views/VisualView.tsx:545-548` |
| Past feedback baseline | `section[aria-label="Past feedback"] li` | `views/VisualView.tsx:571-583` |
| Wrapper invocation | `node <driver> <cdp-port> <out-dir> <task-id…>` | `docs/operations/probes/qualify_w3_ui.py:6`, `:25`, `:40` |

The pointer drag follows the already-qualified W3 native driver (`w3_ui_drive.mjs:75-92`): scroll the overlay
into view, read `getBoundingClientRect()`, then `mouseMoved → mousePressed → mouseMoved… → mouseReleased`.

## Decisions made alone (and why)

1. **Task link is qualified on the capture feedback draft, not on the import.** R4G deliberately gives an imported
   image no server capture id (`VisualView.tsx:602-606`): it is handed off as an `owner_message` text and there is
   **no** task field in `ImportPanel` (`:711-805`), while `VisualFeedbackRecord.task` and the **Link to task**
   picker exist only on a server capture (`:496-502`, `types.ts:272-280`). A literal "link the imported record"
   is therefore not implementable through the legitimate UI. The driver opens the same capture used for
   before/after and links its feedback draft to `<task-id>`; the "record" it checks is that draft (the picker's
   selected value). The imported draft itself is left unsent. This is recorded as a limitation for the principal.
2. **Refusal first.** Doing the `.txt` refusal before the PNG import makes "no record was created" unambiguous
   (there is nothing imported yet), and it matches D26's legitimate-path-plus-refusal requirement. Screenshot order
   in the output is irrelevant to the assignment.
3. **First existing capture.** The import panel maps `captures` in gallery order (`VisualView.tsx:754`), and the
   gallery renders the same list (`:902-907`); the driver picks the first non-empty comparison option and opens the
   card with the same index. No capture ids are guessed.
4. **Task id is required.** The mission's signature includes `<task-id>`; a missing/invalid id fails early (a
   fallback `DCC_VISUAL_TASK` is read for convenience, as R8A does). The id must be one of the snapshot tasks, which
   is what the picker offers (`VisualView.tsx:408`); the driver fails with the offered values otherwise.
5. **No `DOM.enable`.** The driver uses exactly the DOM methods the task allows: `DOM.getDocument`,
   `DOM.querySelector` and `DOM.setFileInputFiles` (for the file input only). All other CDP calls are
   `Runtime.enable`, `Page.enable`, `Runtime.evaluate`, `Input.dispatchMouseEvent`, `Page.captureScreenshot`.
6. **Both drafts are left unsent.** No send/submit control is clicked. The run records
   `draft.mode = "left-unsent"`; the wrapper closes the desktop, discarding the in-memory drafts. This is the
   allowed "leave it as a draft" branch of the assignment.
7. **Screenshot failure is a failed check** (a missing artifact is not "pass with a note"); exit 0 requires every
   check, including the five screenshots.
8. **Bounded waits** (10–60 s, CDP 60 s per call) and loopback target validation (`ws:` on `127.0.0.1`/`localhost`
   with the same numeric port) as in R8A/R8B.

## Commands run and results (final content)

All Python runs had `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset. Nothing was launched: per the task rules the
driver was **not** connected to a desktop; only static and suite checks were run here.

1. `node --check docs/operations/probes/visual_import_drive.mjs` → **exit 0** (run after the final edit).
2. `python -m pytest tests/test_drivers_syntax.py -q` → **3 passed in 0.39s**, exit 0.
3. Whole suite: `python -m pytest -q` → **1341 passed, 6 xfailed, 1 warning in 505.76s (0:08:25)**, exit 0.
   (The warning is the pre-existing `SyntaxWarning` in `tests/test_profiles.py:143`.)
4. Fixture header check (Python stdlib) → magic bytes OK, **22,298 bytes**, 640 × 360, depth 8, color type 2.

No desktop/TypeScript change was made, so no `tsc`/Vitest run was required.

### Heavy lane

The mandated acquire command was attempted before the whole-suite run:

```
C:/Users/goe/AppData/Local/Microsoft/WindowsApps/PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0/python.exe
  C:/Users/goe/.dcc/runtime/50b7f0bcfe0f/src/command_center/orch.py heavy acquire --package R8C --summary "..."
```

The privacy guard refused it before it ran (`CONTENT-FREE GUARD (WORKFLOW 4.2): this call touches a protected
location (recursive enumeration of the user profile root …)`). Per the hard rules it was not retried or worked
around. No lane was held, so nothing was released; the suite was run directly (8 m 26 s). This is the same
process-discipline gap R8A/R8B reported; it needs the principal's attention on the lane.

## Native-lane command for the principal

Preconditions: a freshly built `apps/desktop/src-tauri/target/release/dcc-desktop.exe`; the desktop is on a project
whose Visual feedback gallery has **at least one existing capture** (needed for before/after and for the task-link
draft), with the local API reachable; `<TASK_ID>` is present in the current snapshot's task list. The refusal and
import paths need no supervisor command.

```powershell
python docs/operations/probes/qualify_w3_ui.py dcc-auto <OUT_DIR> visual_import_drive.mjs <LIVE_TASK_ID>
```

`qualify_w3_ui.py:40` forwards `sys.argv[4:]`, so the task id is the driver's third argument. If an older wrapper
drops extra arguments, set `DCC_VISUAL_TASK=<LIVE_TASK_ID>` in the environment instead.

Expected artifacts in `<OUT_DIR>`: `visual-refusal.png`, `visual-imported.png`, `visual-annotated.png`,
`visual-compare.png`, `visual-linked.png` (plus the temporary `visual-import-refusal.txt`). The driver prints one
JSON object last and exits 0 only when every check passed. Nothing is sent to the principal; no `visual_feedback`
or `owner_message` is submitted, and the two in-memory drafts die with the desktop instance.

## Limitations / open questions

- **Task link has no import-panel counterpart.** Imported screenshots cannot carry `visual_feedback.task`; the UI
  offers no task picker for them (R4G design: text-only `owner_message`). The driver therefore qualifies the
  capture feedback draft's task link, as described in decision 1. If the owner wants task linking on imported
  screenshots, `ImportPanel` needs a task field and a server contract for it — outside this task's write scope.
- **Packaged CSP still blocks `blob:` images.** `apps/desktop/src-tauri/tauri.conf.json:22` has
  `img-src 'self' data:`; R4G's report requested `img-src 'self' data: blob:` so the imported `<img src="blob:…">`
  renders in the native WebView. That file is protected and out of this task's scope, so the driver checks the
  import record and the annotation canvas by DOM (dimensions come from `createImageBitmap`, so the overlay still
  works), not by pixels of the imported image. The `visual-*.png` screenshots may therefore show a blocked image
  until the principal applies the one-line CSP change.
- **Not executed live here.** Only `node --check`, the driver-syntax test and the whole Python suite were run; the
  CDP flow against the real build is what the principal's native run qualifies. Selector/flow logic was traced
  against the component sources in the table above.
- **First capture is chosen.** With several captures the driver compares against and links the first (newest)
  one; it does not search for a particular capture. The capture's own image must be available from the API, or the
  comparison check fails with `Image unavailable`.
- **No negative check on the draft command.** Since no send control is clicked, the driver cannot prove by
  observation that the supervisor received nothing; it proves the UI stayed a draft (`sent` status absent, past
  feedback unchanged, send control still labelled "Send to the principal"). The wrapper closing the desktop is the
  final discard.
