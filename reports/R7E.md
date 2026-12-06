# R7E — Fix the checkpoint-locator defects found by R7C

Mission R7 follow-up. Fixes the two real defects R7C recorded as strict xfails in
`tests/test_hostile_paths.py` and removes exactly those two xfail markers.

## Files changed

- `src/command_center/checkpoints.py`
  - New pre-filesystem locator validation in `create_anchor`, immediately after `_text` normalizes
    `transcript_path` and before the idempotency payload/lookup, `os.stat` or any git call:
    - a locator containing a control character (C0 `0x00`–`0x1F`, DEL `0x7F`, C1 `0x80`–`0x9F`) is refused
      with `INVALID_INPUT`, so an embedded NUL can no longer reach `os.stat` and raise `ValueError`;
    - a locator whose final path component (both `/` and `\`; trailing dots/spaces trimmed; first
      dot-segment as the stem) is a Windows reserved device name is refused with `INVALID_INPUT`;
    - the reserved set is exactly the mandated one: `CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`,
      `LPT1`–`LPT9`, case-insensitive, with or without extension.
  - `_transcript_metadata` now accepts only a regular file: after the single `os.stat`, a mode where
    `stat.S_ISREG` is false (directory, device, anything else) raises
    `CheckpointRefused(TRANSCRIPT_UNAVAILABLE, ...)`. The transcript is still only `stat`ed, never
    opened or read.
  - Defensive `ValueError` mapping around `_transcript_metadata` (R7C's wiring request): although the
    pre-check means an embedded NUL never reaches `os.stat`, a residual `ValueError` is now a stable
    `INVALID_INPUT` refusal instead of escaping to the caller.
  - Comment on `INVALID_INPUT` updated to mention control characters and device names.
- `tests/test_hostile_paths.py` — only the two `@pytest.mark.xfail(strict=True, ...)` decorators on
  `test_checkpoint_locator_nul_byte_is_a_stable_refusal` and
  `test_checkpoint_locator_refuses_directories_and_devices` were deleted. Nothing else changed.
- `tests/test_checkpoints.py` — new regression tests (22 cases):
  - 4 control-character locators (`a\x00b`, `a\x01b`, `a\x7fb`, `a\x85b`) refused with `INVALID_INPUT`
    while `_transcript_metadata` is patched to raise if called, proving no locator `stat`;
  - 14 reserved-device locators (bare names, `con.txt`, `nul.jsonl`, `COM1`/`COM9`, `LPT1`/`LPT9`,
    nested `dir/NUL`, `dir\CON`, `CON.`, `NUL `) refused with `INVALID_INPUT` with the same
    no-`stat` proof;
  - 2 relative directory locators (`.`, `..`) and 1 absolute directory locator refused with
    `TRANSCRIPT_UNAVAILABLE`;
  - D26 legitimate path for the new checks: a real regular file whose stem merely resembles a device
    name (`console.jsonl`) is accepted and recorded.
- `reports/R7E.md` (this report).

Nothing else was modified. `orch.py`, `commands.py`, `store.py`, `gateway.py`, `api.py`, the other
protected files, docs and dependency manifests are untouched.

## Defects closed

1. `create_anchor(..., transcript_path="a\x00b")` raised `ValueError` from `os.stat`. It now raises
   `CheckpointRefused(INVALID_INPUT)` before any filesystem call on the locator.
2. `transcript_path` of `..`, `NUL` or `CON` was accepted. `..`/directories are now refused after
   `stat` as non-regular (`TRANSCRIPT_UNAVAILABLE`); `NUL`/`CON` (and the rest of the reserved set) are
   refused before `stat` (`INVALID_INPUT`).

## Decisions made alone (and why)

1. **Reason codes follow R7C's wiring request.** Control characters and reserved device names are
   malformed locator *fields* and are refused before touching the filesystem, so `INVALID_INPUT` fits
   its documented "malformed/oversized field" meaning. A path that `stat`s but is not a regular file
   is an unusable transcript locator, matching `TRANSCRIPT_UNAVAILABLE`'s documented "absent/unreadable"
   meaning. Both codes already exist; no reason code or `REFUSAL_CODES` entry was added or renamed.
2. **Reserved-name detection is final-component-only**, as specified. The component is taken after
   trimming trailing separators and the trailing dots/spaces Windows ignores, then the first
   dot-segment (stem) is upper-cased and compared. This refuses `CON`, `con.txt`, `nul.jsonl`,
   `dir/CON`, `CON.`, `NUL ` but not `console.jsonl` or `com1.jsonl`-style prefixes that are not the
   whole stem (`com10` is not `COM1`).
3. **The reserved set is exactly the mandated list.** I did not add extras such as `CONIN$`,
   `CONOUT$`, `COM0` or superscript-digit device names; they are outside the assignment and no test
   depends on them.
4. **Control-character range.** `ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F` covers NUL, C0 controls,
   DEL and C1 controls with the standard library only; no new dependency.
5. **Validation placement.** The check runs before the idempotency payload hash and lookup, so a
   repeated `command_id` carrying a hostile locator is refused identically instead of returning an
   earlier checkpoint. Legitimate paths, dedupe and idempotency are untouched.
6. **No `docs/DECISIONS.md` entry.** AGENTS asks for one for behaviour changes, but this task's write
   scope excludes the docs; the behaviour and the reason codes are recorded here instead. A D-numbered
   entry can be appended by the principal if desired (wiring request below).

## Commands and results

Environment for every pytest run: `DCC_DATA_ROOT`, `ADCC_ROLE`, `ADCC_TASK_ID` unset, repo root as
working directory, system `python`.

- `python -m pytest tests/test_checkpoints.py -q`
  → **61 passed**, 0 failed, 0 skipped, 0 errors, exit 0 (41.68 s).
- `python -m pytest tests/test_hostile_paths.py -q -k checkpoint -rx`
  → **19 passed**, 114 deselected, **0 xfailed**, 0 failed, exit 0 (33.04 s). This is the checkpoint
  surface with no xfail marker left; the two former xfails now pass.
- `python -m pytest tests/test_checkpoints.py tests/test_hostile_paths.py -q`
  → **188 passed, 6 xfailed**, 0 failed, exit 0 (61.41 s). The remaining 6 xfails are the other R7C
  defects (task-id device names, prompt/worktree escape, broker trailing-dot branch), not checkpoints.
- Whole suite `python -m pytest -q`
  → **1309 passed, 6 xfailed, 1 warning**, 0 failed, 0 skipped, 0 errors, **exit 0** (626.18 s). The
  warning is the pre-existing `SyntaxWarning: invalid escape sequence '\T'` in `tests/test_profiles.py`.

Git state: the worktree was clean at `ba189de` before the change; only the four files above are
modified/added.

## Limitations and deviations

- **Heavy lane not acquired.** The prescribed command
  `.../python.exe C:/Users/goe/.dcc/runtime/50b7f0bcfe0f/src/command_center/orch.py heavy acquire
  --package R7E --summary "..."` was refused twice by the environment's CONTENT-FREE GUARD
  (WORKFLOW 4.2: "recursive enumeration of the user profile root (inside a script the command runs)").
  AGENTS forbids working around a guard refusal, so I did not retry with another spelling or tool. The
  whole suite (626 s, over the 5-minute threshold) was therefore run directly without the shared heavy
  lane, and `heavy release` was not called because nothing was acquired. This is a deviation from the
  shared-resource rule caused by the guard; I report it rather than bypass it.
- No web access was needed or used. No provider CLI was started; nothing was installed.
- The non-regular-file check is exercised with real directories on this workstation. Real character
  devices other than the reserved names are not opened/statted by the new tests; the `S_ISREG` gate is
  the general control and `NUL`/`CON` are covered by the pre-filesystem refusal.
- Windows path semantics are the target. On POSIX, `CON`/`NUL` would be ordinary filenames and are
  still refused as reserved device names by policy; no existing test creates such a file.

## Open questions / wiring requests

- **`docs/DECISIONS.md`:** add an entry recording that checkpoint transcript locators refuse control
  characters and reserved device names as `INVALID_INPUT` before any filesystem call, and non-regular
  files as `TRANSCRIPT_UNAVAILABLE` after `stat`. I could not add it because the write scope excludes
  docs.
- The other six R7C xfails (task-id/device-name validation in `orch.py`/`commands.py`, `orch new`
  prompt/worktree escapes, broker trailing-dot branch) remain out of this task's scope and are still
  recorded as xfails by design.
