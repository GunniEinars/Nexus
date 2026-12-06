## Package QPV1 — small qualification task for native previews and file inspection (DEC9 §4)

A deliberately small, real change. It gives the native preview and file-inspection drivers a live, unmerged task.
The principal engineer holds and then cancels it after qualification; **it is not meant to be merged.**

**Write scope:** `tools/visual/README.md` only.

**Change:** append a short section "## Native qualification" at the end of `tools/visual/README.md`, in 3–5
sentences. It explains that the native drivers in `docs/operations/probes/` are run by the principal engineer on
the desktop's native lane through `qualify_w3_ui.py`, and that workers write drivers but never launch the desktop.
Keep the existing content unchanged.

**Verification:** `git diff` shows only additions to that file.

**Finish:** commit on your branch, then write the done file as described in the preamble.
