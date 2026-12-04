# DCC-08 owner procedure — development with Trae completely closed

Purpose: prove that a real mission continues with **no IDE process running**, and that the desktop app and this
repository's principal session can reconstruct everything afterwards. Closing Trae ends the interactive Claude
Code session that runs inside it, so the owner runs this procedure; it uses only the DCC desktop app.

Preconditions (verified by the principal before handing over): a promoted runtime; the local API and the project's
supervisor are **started from the DCC desktop app** (Projects → Start supervisor; the API offers "Start local API"
when unreachable), so neither is a child of the Trae process tree; `auto_architect` is on for the project.

1. Start `apps/desktop/src-tauri/target/release/dcc-desktop.exe` from Explorer (not from a terminal inside Trae).
2. In the app: Projects → the project → *Start supervisor* (if not running). Confirm the health bar shows
   *Supervisor: running* and the runtime id.
3. Principal → Mission → paste a small, bounded mission (e.g. one view improvement with tests) → Send. Watch the
   command become *succeeded* and the message *delivered*.
4. **Close Trae completely** (File → Exit; confirm in Task Manager that no `Trae.exe` remains). Do not close the DCC
   app yet. Note the time.
5. Wait 10–15 minutes. Mission Control should keep changing: workers *Active*, live activity streaming, tasks
   moving to *Submitted* and later *Integrated*. Optionally close the DCC app and reopen it (step 1) to check that
   the state is restored from the runtime, not from the window.
6. Reopen Trae, open this repository, and ask the principal session: "Audit the IDE-closed run since <time>". The
   audit uses the event store (activations, worker runs, process ids and their parents, commands, merges).

Pass criteria: during the window with no `Trae.exe`, at least one principal activation and one worker run started
and ended (event timestamps), the supervisor pid is unchanged, and none of the managed processes had a Trae ancestor
(recorded in run records / launch records). Anything else is reported as a failure, not explained away.
