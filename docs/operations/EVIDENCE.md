

## W3 native capture qualification (D58), 2026-12-05 — repository code, isolated scratch project

- **Probe:** `docs/operations/probes/qualify_w3_capture.py`.
  - Disposable project root under the temp folder, event store on, the principal disabled (`auto_architect: false`),
    no workers.
  - The NEXUS release build was launched through `native.py` on the native lane.
  - Owner commands were executed by in-process supervisor ticks.
- **Note:** not run through the dcc-auto supervisor, which still runs runtime `957980dbce25` without D58.

| # | Check | Result |
|---|---|---|
| 1 | `visual_capture` refused with no launched instance (explains the native-lane rule) | rejected ✔ |
| 2 | Release build launched on the native lane (verified start: WebView + window) | ✔ |
| 3 | Supervisor captured the launched instance (`V-20261205T072813-45eb`) | ✔ |
| 4 | Real content at physical size: 1602×1032, 910 distinct sampled colours, title recorded as untrusted | ✔ |
| 5 | `visual_feedback` with a box, an arrow and a note rendered the numbered annotated PNG and delivered the structured owner message | ✔ |
| 6 | Instance closed gracefully (WM_CLOSE) | ✔ |
| 7 | Closed instance can no longer be captured | rejected ✔ |

- **Result: 7/7.** Screenshot: `docs/design/screenshots/2026-12-05/nexus-w3-annotated-native-capture.png`.
- **Found by the run:** the source revision fell back to the main checkout's HEAD for a non-task package. Fixed: the
  revision is reported only from the launching task's worktree, otherwise as unknown.
- **Caveats:**
  - The build captured was the 2026-12-04 release exe, so it shows the pre-NEXUS brand.
  - Capturing while the workstation is locked is refused as blank, by design. That behaviour is not exercised here.
