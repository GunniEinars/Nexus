# WS3 visual-regression harness

Pixel comparison for NEXUS UI checkpoints. Standard library only; no npm dependency and no build step
for the Python side.

## What it does

- `pngdiff.py` decodes 8-bit RGB/RGBA non-interlaced PNGs (filter types 0–4), encodes PNG, compares
  two images per pixel and builds a diff image.
- `docs/operations/probes/visual_regression.py` captures the fixed targets, compares each capture with
  `tools/visual/baselines/<name>.png`, writes `<name>.diff.png` for changed targets and one
  `report.json` in the run folder.
- `capture_drive.mjs` is the CDP driver used by the real capture path. It is never used by tests.

## Targets

| name | viewport | path | notes |
| --- | --- | --- | --- |
| `desktop-1440x900` | 1440×900 | `/` | desktop web build |
| `desktop-1024x768` | 1024×768 | `/` | desktop web build |
| `mobile-390x844` | 390×844 | `/app` | mobile app, mobile metrics |

Paths are relative to `--base-url`. The probe **does not start an app server**: serve the build you
want to check first (for example a Vite preview or the mobile static build) and pass its URL.

## Run

```text
python docs/operations/probes/visual_regression.py --run-dir OUT --base-url http://127.0.0.1:5173
```

Real capture starts headless Edge in an owned job (`ownedjob.OwnedJob`, D34) and ends it through that
job. Node >= 22 must be available for `capture_drive.mjs`.

Exit codes:

- `0` — every target `identical`, `tolerated` (or `updated` in an explicit update run);
- `1` — any target `changed` or `missing`;
- `2` — capture or harness error (Edge missing, driver failure, unreadable baseline).

Without `--update`, a **missing baseline is only reported as `missing`; it is never created**. This
keeps a first run from silently blessing whatever happened to render.

Output layout:

```text
OUT/
  desktop-1440x900.png       capture
  desktop-1024x768.png
  mobile-390x844.png
  desktop-1024x768.diff.png  only when changed
  report.json                verdicts, ratio, max_delta, paths, timestamps
```

## Tolerances

- `--pixel-tol N` (default `16`): a pixel is changed when its maximum channel difference exceeds N.
  Tiny antialiasing noise below this is treated as identical.
- `--ratio-tol F` (default `0.001`): changed pixels at or below this fraction of the image are
  `tolerated`; anything larger is `changed`.
- JSON report keys per pixel comparison: `same_size`, `width`, `height`, `changed_pixels`, `ratio`,
  `max_delta`, `verdict`.

A size mismatch is always `changed` with `same_size: false`, regardless of tolerances.

## Update baselines deliberately

Only after reviewing a diff (and usually after a reviewed UI change) refresh the baselines:

```text
python docs/operations/probes/visual_regression.py --run-dir OUT --base-url http://127.0.0.1:5173 --update
```

This copies every capture over its baseline. The report records `verdict: "updated"` and, when a
baseline already existed, `previous_verdict` so the change is visible in the run artifact. Commit
the updated `tools/visual/baselines/<name>.png` files explicitly; never commit a run folder (it is
git-ignored).

## Tests and qualification

`tests/test_visual_regression.py` uses synthetic PNGs and an injected capture callable; it never
starts Edge, Node or any app. The Edge capture path is qualified separately by the principal against
a real served build.

## Limitations

- PNG only: 8-bit RGB/RGBA, non-interlaced. Palette, 16-bit and interlaced files are refused with a
  clear error instead of being approximated.
- Comparison is raw pixels; it does not mask dynamic regions (animations, clocks, live counters).
  Targets should render deterministically or use tolerances.
- The harness records a single screenshot per target; it is a snapshot check, not a video or DOM
  assertion.
