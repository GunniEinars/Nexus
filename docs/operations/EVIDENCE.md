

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

## Local-model worker qualification (D61), 2026-12-05 — REAL Kilo run on a local model, scratch project

- **Probe:** `docs/operations/probes/qualify_local_worker.py`, repository code at `d33b710`+.
  - Ollama 0.40.16 server started as a NEXUS-owned process (owned Job Object, `OLLAMA_HOST=127.0.0.1:11434`,
    `OLLAMA_CONTEXT_LENGTH=32768`) and stopped at the end.
  - One Kilo 7.8.40 worker task (add `mul` and its test to the toy calculator) on
    `ollama/qwen3:4b-instruct-2507-q4_K_M`.
  - Principal disabled; one worker; 25-minute limit.
  - Run directory `%TEMP%
exus-quallocalun-20261205T082852`.

| Check | Result |
|---|---|
| Model on disk and listed by the owned server | ✔ |
| Worker received the NEXUS-owned Kilo config with only the local provider (`enabled_providers: ["ollama"]`) | ✔ |
| Server reports the model loaded with the requested context (`context_length 32768`) | ✔ |
| Observed model in normalized events is the local one (`ollama/qwen3:4b-instruct-2507-q4_K_M`); no cloud model observed | ✔ |
| Kilo installed nothing into its cache during the run (POL2 supply-chain check) | ✔ |
| **Worker reached a handback within 25 minutes** | **✘ — still RUNNING after 1501 s; 1 normalized event; no diff** |
| Leftover worker cancelled through the owned Job Object (D34) | ✔ (CANCELLED) |
| Owned Ollama server stopped | ✔ |

- **Conclusion: the local route works but the run did not qualify.**
  - What works: routing, isolation (no fallback), context and cleanup.
  - Why it failed: on this workstation (Intel integrated graphics, inference on CPU only, `size_vram 0`, 7.6 GB
    resident at 32k context), the 4B model is far too slow for agentic Kilo work. No coding result was produced.
  - It is **not qualified** as a worker model here.
- **Next:**
  - qualify on a computer with a GPU (the owner's personal computer, HOST mandate), or with a smaller context or
    model and a much simpler task;
  - try LM Studio's runtime;
  - measure tokens per second before dispatch (a route-check extension).
- **Run 1 and run 2 failed before the worker started:** a probe setup error (no preamble; then a stale run directory)
  — fixed in the probe. The probe now also cancels its task on timeout.
