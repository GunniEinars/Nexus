<!-- Owner mandate R22GO, recorded verbatim from the principal session transcript (2026-12-08). Never edit; interpretations go to docs/DECISIONS.md. -->



<pasted_content id="db3f">
Owner decisions on the 2026-12-08 09:41 report.

H1.0: proceed now.

R22A: APPROVED once these are in (all with legit-path tests, D26):
- your five proposed tests (no credential route in the API; same for the
  gateway; no key in any file under the data folder after a save; no key
  in a failed save's error output; no key in browser storage after a save)
- Tauri capability check: credential_set (and the other credential
  commands) can be invoked only from the main app window, never from
  remote or loaded content. Show the capability config and add a test or
  config assertion.
- test that the key never appears in the launcher's command line or in
  native-side (Rust) logs; the spawn uses stdin and CREATE_NO_WINDOW.
- drop the character count from <name>.json (name and save time only).
Then integrate R22A and R25A together: resolve the bridge.test.ts
conflict, run the full gate (pytest, vitest, tsc, cargo), promote, and
report which repo each change is in.

ANDROIDCONTROL SETUP (approved):
- Clone to C:\Users\goe\Build\AndroidControl-nexus. Never modify the
  original folder; it stays as my backup.
- git init the copy. That copy becomes my working repository from now on.
- .gitignore: scout_report*.txt (device data, never committed), build/,
  .gradle/, local.properties, *.jks/*.keystore, IDE files. Scan for
  secrets before the first commit and show me the file list for it.
- The project's CLAUDE.md applies to workers.
- I will create an empty private GitHub repo and add it as a remote
  myself; the H1.6 push step uses it. Give me the exact steps (no tokens
  in NEXUS; Git Credential Manager handles sign-in).

LOW-WORKER TOOLCHAIN (H1.2), as you proposed, plus:
- JAVA_HOME set explicitly to the JDK 17 used by the project, not my
  JDK 21 default.
- Gradle runs offline (--offline) against the read-only dependency cache.
  A missing dependency fails clearly; no downloads.
- No adb on the worker PATH; nothing talks to the device.

MISSION 1: APPROVED with these conditions:
- Behaviour-preserving refactor: you verify every moved function line by
  line against the original and say so in the review.
- Split into 2–3 worker tasks: (a) extract pure logic plus tests, (b) the
  timestamped export file name, optionally (c) report-text tests with a
  fixed clock.
- Done when: testDebugUnitTest passes with the new tests and assembleDebug
  builds, both at Low, offline.
- After merge, I install the APK on the head unit for a smoke test before
  using it in the truck; record my result as evidence.
- Runs only after H1.2 (Low workers) and H1.3/H1.4 (project setup and
  approval in the app), as part of H1.6 driven from the app.
</pasted_content id="db3f">

