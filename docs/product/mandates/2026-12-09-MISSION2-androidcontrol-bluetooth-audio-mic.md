<!-- Owner mandate MISSION2 (AndroidControl Mission 2: Bluetooth audio stutter and mic check; research, diary, mic display, one change at a time), recorded verbatim from the principal session transcript (received 2026-12-09T18:50:44.688Z, mid-turn). Never edit. -->





<pasted_content id="db3f">
MISSION 2: AndroidControl, Bluetooth audio stutter (plus mic check).
Starts after Mission 1 is complete and my head-unit smoke test is done.
Same conditions as Mission 1: nexus/integration only, workers at Low,
offline builds, no device access by workers, I install and test on the
head unit myself.

PROBLEM: Spotify over Bluetooth sometimes wobbles or sounds like a radio
with bad reception. Details from me:
- Spotify plays on: [my phone, streaming to the head unit / the head unit itself]
- When it happens most: [driving / parked / with navigation / with hotspot / ...]
- Mic problems are during: [phone calls through the head unit / other]

MUST NOT CHANGE: the H3 app bubble shortcut (open/close H3), the mic
switch to the connected mic, the Wi-Fi watchdog. I rely on these daily.
Add a smoke-test checklist for them to every build you hand me.

APPROACH (goal-level; your call how, per PRINCIPLE)
1. Research first (no code): likely causes on an MTK6580 / Android 8.1
   head unit: Wi-Fi/Bluetooth coexistence, background Wi-Fi and Bluetooth
   scanning, power saving and CPU throttling, A2DP codec and bitrate,
   interference, and the phone side if it's the audio source. For each:
   whether an ordinary app can detect it, change it, or neither (and
   what would need special permissions). Send me a short summary before
   building.
2. Evidence before fixes: a lightweight "Bluetooth diary" in the app that
   logs, with timestamps, Bluetooth connection and audio-state changes
   alongside Wi-Fi state, scanning settings, CPU/power state and
   foreground app. Exportable like the scout reports, no personal
   content. I drive with it for a few days and send you the export.
3. Mic check: show in the app which microphone is actually active (built-in
   or connected), so I can confirm the switch really takes effect, and
   log mic-route changes in the diary.
4. Then targeted changes based on what the diary shows, one at a time, so
   each can be judged. Success is judged by me in the truck, never
   claimed from tests alone.

Track friction in FRICTION_LOG as with Mission 1.
</pasted_content id="db3f">

