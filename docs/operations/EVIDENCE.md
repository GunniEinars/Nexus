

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
exus-quallocal
un-20261205T082852`.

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

## W3 UI native end-to-end (D58), 2026-12-05 — real desktop build, REAL dcc-auto supervisor

- **Probes:** `docs/operations/probes/qualify_w3_ui.py` and `w3_ui_drive.mjs`.
- **Build:** release build of canonical main `39d41b9` (`cargo build --release`; no installer). Launched on dcc-auto's
  native lane (package QUALW3UI, isolated WebView data) with a loopback DevTools port, and closed gracefully
  afterwards.
- **Runtime:** supervisor and API on `f7e3624ba631`.

| # | Step | Result |
|---|---|---|
| 1 | Navigate to "Visual feedback" | ✔ |
| 2 | "Capture running build" from the UI → `visual_capture` executed by the live supervisor; the capture appears in the gallery (scoped capture of this very instance, 1602×1032, revision "unknown") | ✔ |
| 3 | Capture detail opens; image loaded via `/visual/{id}/image` | ✔ |
| 4 | Box drawn with real pointer input (DevTools Input events) on the annotation canvas | ✔ |
| 5 | "Send to the principal" → UI says "accepted", not done | ✔ |
| 6 | Supervisor executed `visual_feedback`: past feedback lists the annotated image and message `MSG-20261205T123220395`, delivered to the dcc-auto principal | ✔ |

- **Result: 9/9** (sub-steps included).
- **Screenshots:** `docs/design/screenshots/2026-12-05/nexus-w3-ui-{1,2,3}-*.png`.
- **Found by the run (fixed):**
  1. **The local API was a stale runtime** (started 02:23, before two promotions), so `/visual` returned 404. The
     deploy procedure lacked an API restart; it is now in CLAUDE.md. The API was restarted through its STOP file.
  2. **After a successful send, the empty draft showed a red "1..30 annotations" error.** Errors now appear only for
     a non-empty draft; test updated.
  3. **First driver attempts** drew outside the viewport and clicked a disabled button; the driver now scrolls into
     view and treats a disabled button as a failure.

## G4 native visual check (D60), 2026-12-05 — real desktop build, real dcc-auto supervisor and API

- **Probe:** `qualify_w3_ui.py dcc-auto <out> g4_ui_drive.mjs`. It sends nothing, so the principal is not activated.
- **Steps:**
  1. Principal workspace opens.
  2. The mode switcher shows Chat / Plan / Goal.
  3. Plan mode states that the principal "does not start work until you approve".
  4. Goal mode shows the goal form.
  5. The Goals panel loads from the real API ("No goals yet").
- **Result: 6/6** on the second build.
- **Found by the first run (fixed):**
  1. The empty goal form opened with red validation errors. Errors are now shown only once the draft is not pristine;
     2 tests updated.
  2. A large blank gap below Outcome: `.gf-field`'s row flex-basis (220px) applied to the field in the form's column.
     Fixed with `.gf > .gf-field { flex: none; }`.
  3. The probe looked for a criterion row that only exists after "Add criterion"; it now checks the title field.
- **Screenshots:** `docs/design/screenshots/2026-12-05/nexus-g4-{plan-mode,goal-form,goals-panel}.png`.

## Mobile path re-qualification with host identity (D59 stage 1+2), 2026-12-05 — REAL dcc-auto supervisor

- **Probe:** `docs/operations/probes/qualify_mobile_gateway.py`, runtime `996ef127c07e`, loopback only.
- **Pause guard:** the probe refuses to run while the project is paused, so it never overrides the principal's or
  the owner's pause.
- **Result: 17/17.** The 14 checks from the first qualification pass, plus three new ones:
  - the host proof and the ES256 host key verify at pairing (host `h-59cf983437b84237e0dd`, key
    `hk-88a51317391b77f4064f`, created on this host by the first real pairing);
  - an authenticated response is signed by the paired host for that request;
  - `GET /r/v1/host` proves the pinned key for a fresh nonce.
- The device's pause and the confirmed resume were executed by the real supervisor. Remote access was left disabled.
- **Still open:** rendering on a real phone over a private network (R3–R5, B12), which may run on the owner's
  personal computer (HOST).

## W5 Connections / Team Builder and D64 local model discovery — native check, 2026-12-05 (real dcc-auto supervisor and API)

- **Probe:** `qualify_w3_ui.py dcc-auto <out> w5_ui_drive.mjs` (read-only, submits nothing). Runtime `7d4ee7d95e52`.
- **Steps:**
  1. Connections lists the harnesses (Claude Code, Kilo).
  2. Local runtimes: LM Studio reachable on its discovered port 1235.
  3. Local models: five models discovered with no hardcoded list. Inkling 2 Mini is marked "loaded" (the owner's
     Bionic session) and untested; Qwen3 4B "not qualified" with its evidence; fit against free RAM shown.
  4. Team Builder shows principal `opus` and worker `deepseek/deepseek-flash`, both at Model default effort.
  5. The worker field suggests the five discovered models.
  6. The owner-approved defaults are visible.
- **Result: 8/8.**
- **Found by the first run (fixed):**
  1. Discovery probed LM Studio on 1234 and reported it unreachable; it now probes the discovered port.
  2. Team Builder said "local max workers not reported by the API"; the snapshot now reports it.
- **Screenshots:** `docs/design/screenshots/2026-12-05/nexus-w5-{connections-local-models,team-builder}.png`.
- **Inkling 2 Mini qualification:** waiting. The owner's Bionic session holds the model and free RAM is short. A
  watcher (`wait_and_qualify.py`) starts the controlled qualification only after 15 idle minutes with enough free RAM.

## LAI checks, 2026-12-05 — LM Studio verification, watcher cancellation, Qwen3 4B root cause, Kilo timeout

- **LM Studio 0.4.30, Bionic 1.2.5** (executable versions). `lms runtime ls`: llama.cpp avx2 2.86.0 selected; CUDA
  and Vulkan builds installed. Server `{"running":true,"port":1235}`. Inkling is absent from `lms ls`.
- **Inkling watcher:** it had ended at 14:38 (`lms ps --json` timed out after 60 s while LM Studio was updating).
  Only the earlier stopped incident run directory exists, so no qualification ran. A CIM process scan shows no
  remaining `wait_and_qualify` or `qualify_local_model` processes.
- **Qwen3 4B root cause** (`%TEMP%\nexus-quallocal\run-20261205T082852\ollama-serve.log`, a server log):

  | Request | Duration | Result | Prefilled tokens at stop |
  |---|---|---|---|
  | 1 | 5m0s | HTTP 500 | 8,192 |
  | 2 | 4m50s | HTTP 500 | 13,312 |
  | 3 | 4m50s | HTTP 500 | 17,408 |
  | 4 | 5m0s | HTTP 500 | 20,480 |
  | 5 | (cancelled at the 25-min limit) | — | — |

  - Prompt size: 21,003 tokens.
  - CPU: 7 threads, AVX2/AVX-VNNI; `total_vram 0 B`.
  - No output token was produced.
- **Kilo `options.timeout` honoured.** Loopback fake server delaying the response by 12 s:

  | Timeout | Result |
  |---|---|
  | 4,000 ms | 13 requests, no reply within 120 s |
  | 30,000 ms | 1 request, reply received, exit 0 |

  Probe: scratchpad `kilo_timeout_probe.py`; no provider contacted.
