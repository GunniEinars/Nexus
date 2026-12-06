# R1C — WS3 visual-regression harness

## What changed

- `tools/visual/pngdiff.py` (new, stdlib only): PNG decode/encode and comparison.
  - decode: 8-bit RGB/RGBA, non-interlaced, filter types 0–4 (Sub, Up, Average, Paeth included);
    palette, 16-bit, interlaced, non-PNG, truncated and bad-filter data raise `PngError` with a
    message that names the refusal.
  - encode: 8-bit RGB/RGBA (RGBA is used for diff images), filter type 0.
  - `compare()`: per-pixel delta is the maximum channel difference; changed when
    `delta > pixel_tol` (default 16); verdict `identical` (0 changed), `tolerated`
    (`ratio <= ratio_tol`, default 0.001) or `changed`; returns
    `{same_size, width, height, changed_pixels, ratio, max_delta, verdict}`. A size mismatch is
    always `changed` with `same_size: false`.
  - `make_diff()`: dimmed RGBA copy of the baseline with changed pixels highlighted.
- `docs/operations/probes/visual_regression.py` (new): probe CLI. Fixed targets are the desktop web
  build at 1440×900 and 1024×768 (`/`) and the mobile app at 390×844 (`/app`, mobile metrics).
  Captures into a run folder, compares with `tools/visual/baselines/<name>.png`, writes
  `<name>.diff.png` for changed targets and `report.json`. Exit 0 all identical/tolerated (or an
  explicit update), 1 any changed/missing, 2 capture/harness error.
  - The capture step is an injected callable `capture(target, destination)`. The real path
    (`capture_with_edge`) starts headless Edge in an `ownedjob.OwnedJob` (D34) and drives it over
    loopback CDP; tests and qualification passes inject their own callable and never start Edge.
  - Without `--update` a missing baseline is reported as `missing` and is never created.
- `tools/visual/capture_drive.mjs` (new): minimal CDP driver (Node ≥ 22 built-ins only) used by the
  real capture path; it sets an emulated viewport, navigates, settles and screenshots.
- `tools/visual/README.md`, `tools/visual/baselines/.gitkeep`, `tools/visual/__init__.py`,
  `tools/visual/.gitignore` (`runs/`).
- `tests/test_visual_regression.py` (new, 18 tests): round-trip RGB/RGBA, all five filters,
  tolerance verdicts, diff image, size mismatch, palette/16-bit/interlaced refusal, and the probe
  with an injected capture (missing → exit 1 and no baseline; `--update` creates it; second run
  identical exit 0; changed run writes a diff and exits 1; capture error exits 2; report.json
  content and paths/timestamps checked).

## Decisions made alone

- **Real capture does not start an app server.** The probe requires `--base-url` and captures an
  app that is already served; it only owns Edge. Starting Vite/static servers would add process
  management outside the task and outside the existing gallery-probe pattern.
- **The CDP driver lives in `tools/visual/`**, not `docs/operations/probes/`, because the write scope
  only allows the one probe `.py` under `docs/operations/probes/`.
- **`--update` verdict is `updated`**, exit 0; when a baseline already existed the previous
  comparison (`previous_verdict`) is retained in the report, and `baseline_updated` marks the run.
- **Size-mismatch metrics:** `changed_pixels = max(area)`, `ratio = 1.0`, `max_delta = 255`, always
  changed. No diff image is produced for different sizes (the library raises).
- **Compare across RGB/RGBA:** an RGB image is treated as opaque RGBA, so alpha is compared when both
  sides carry it. Baseline pixels are the reference for `width`/`height` in the result.
- **`main()` accepts injected `capture` and `targets`** so the same code path is tested without
  launching anything; the CLI defaults remain the three fixed targets and the real Edge capture.

## Commands and results (final head)

All pytest runs were executed from the worktree root with `DCC_DATA_ROOT`, `ADCC_ROLE` and
`ADCC_TASK_ID` unset.

| command | result |
| --- | --- |
| `python -m pytest tests/test_visual_regression.py -q` | **18 passed** in 0.64s, exit 0 |
| `python -m pytest tests/test_visual.py tests/test_scope.py -q` | **90 passed** in 3.40s, exit 0 |
| `python -m pytest -q` (whole suite) | **577 passed, 1 warning** in 418.16s (0:06:58), exit 0 |
| `node --check tools/visual/capture_drive.mjs` | exit 0 |
| `python -m py_compile tools/visual/pngdiff.py docs/operations/probes/visual_regression.py tests/test_visual_regression.py` | exit 0 |

The heavy-lane acquire command from the preamble was attempted for the whole suite but the privacy
guard refused it ("touches a protected location"); per the rules no workaround was attempted, so the
whole suite ran without the heavy lane. It took 418.16s, above the 5-minute guideline; there was no
concurrent heavy work in this session.

## Not verified here

- **No real capture was run** (no Edge, no app server, no Node driver execution). The principal
  qualifies the Edge capture end to end; this report only proves the codec/comparison/probe logic
  and the syntax of the driver.
- Baseline images are not committed (the folder holds only `.gitkeep`); the first deliberate
  `--update` against a served build creates them.
- Comparison is raw pixels with no masking of dynamic regions; targets must render deterministically
  or rely on the tolerances.

## Open questions / follow-up ideas

- When the real capture is qualified, decide whether the desktop target should be the Tauri build
  (WebView2 CDP) or a served web bundle; the probe supports either through `--base-url`, but the
  documented command should name the canonical one.
- Consider a `--serve-static` option later if starting a loopback static server becomes acceptable
  under the process rules.
