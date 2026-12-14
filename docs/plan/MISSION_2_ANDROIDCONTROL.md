# Mission 2 (AndroidControl): proposal, not approved

Written Mon 14 Dec for the owner, from the owner's input in `docs/status/MONDAY_QUEUE.md`. **No building before the
owner approves.** The app (`com.androidcontrol.scout`) runs on the head unit: MTK6580, Android 8.1 (SDK 27), Android
Auto `yellow.android.aasink`. It already has a diagnostics recorder (`TripRecorder.kt`: Bluetooth, Wi-Fi and
foreground-app events, exported to `/sdcard/Download/scout_report.txt`).

## Before anything ships: automatic signing (CP13)

Automatic signing with the owner's debug key is **not built yet**. CP13 is NOT STARTED; the Dec 9 signing was a
one-off by the principal with the owner's authorization. CP13 is small:
- NEXUS's own trusted code (never a worker) signs each passing build with `~\.android\debug.keystore` (present);
- it refuses delivery unless the APK carries the owner's certificate (d4bcf96f…);
- it logs each signing;
- a test and a mutation show that a worker cannot reach the keystore.

**Proposed as stage 0, done by the principal.**

## Goals (owner)

1. **Bluetooth audio stutter** (Spotify on the phone, played through the head unit by Android Auto). Find the cause by
   measurement: record the conditions when the stutter happens.
2. **Call quality:** calls should work well on the built-in mic, or the switch to the external mic should be easy and
   automatic during calls.

**Fixed:** the H3 bubble, the mic switch and the Wi-Fi watchdog are not touched unless this mission requires it.
**Goal 2 does touch mic routing; this is said here and needs the owner's yes.**

## Stages

| Stage | What | Who | On-device check by the owner |
|---|---|---|---|
| 0 | CP13 automatic signing | principal | install the signed APK over the owner's install as an update (USB → KDE Connect → file manager); it must install without uninstalling |
| **1 (first small step)** | **Stutter diagnostics.** Extend `TripRecorder` with a 5-second sample: Bluetooth A2DP connected (and codec if readable), Wi-Fi state and connected network, phone hotspot (by SSID), Android Auto connected, free memory, CPU load (`/proc/stat`), foreground app, the vendor bloat packages running (yes/no). Add a **"Stutter now" action on the recorder's notification** (one tap while parked; the H3 bubble is not touched). The export gains a timeline with the marks. | worker, reviewed by the principal; unit tests for sampling and export formatting | drive and play Spotify through AA; tap "Stutter now" (when safe) at each stutter; export the report and send it to NEXUS (the principal reads it) |
| 2 | **Analysis.** Correlate the marks with the samples (Wi-Fi hotspot, memory, CPU, a foreground app, AA state). The principal writes the finding and 1–3 candidate fixes. | principal (and a worker for the parsing script) | none |
| 3 | **Stutter fix** from stage 2's evidence: for example keep Wi-Fi off while AA plays over Bluetooth, auto-run the Memory Sentinel when free memory drops, or lower the watchdog's activity during playback. Each option behind a toggle. | worker + principal | A/B drives with the toggle on and off; compare marks per hour |
| 4 | **Call diagnostics.** Record call start/end (audio mode, SCO state) and the mic route in use; a "call quality poor" mark. | worker | one or two test calls on each mic; mark when the other side complains |
| 5 | **Automatic external mic during calls** (opt-in toggle; reverts after the call). This touches mic routing (owner's yes needed). Optionally per-mic gain from stage 4's data. | worker + principal review | test calls: switch-over at call start, revert after, the other side hears well |

**Per change, the handover will say:**
- the signed APK path and checksum;
- the install route (USB → KDE Connect → file manager);
- the smoke checklist, with the must-not-change features (H3 bubble shortcut, mic switch, Wi-Fi watchdog) plus that
  change's own check.

## What the head-unit smoke test needs from the owner

The owner runs these on the unit; workers cannot:
- the install;
- one drive with Spotify through AA (stage 1);
- one or two test calls (stages 4–5).

Nothing else: no adb, no root.

## Open for the owner

- Approve stages 0–1 to start (stages 2+ follow from the data).
- Yes or no to touching mic routing in stage 5.
