# C4A — Per-user install of the built NEXUS app with Start-menu and desktop shortcuts

## What changed and why

Added `src/command_center/appinstall.py` (standard library only), the plain-file per-user installation of the built
desktop executable, so the owner can open NEXUS from a Start-menu shortcut and a desktop shortcut (D11: no installer,
no registry, no administrator rights, no service — files and `.lnk` shortcuts only; C1/D34).

The module provides exactly the requested surface:

- `app_root(data_root)` → `<data root>/app`.
- `install(exe, data_root, version, label)` — validates the 12-hex commit id (`[0-9a-f]{12}`, else `ValueError`) and
  the owner-facing label (control/format characters stripped, must be 1–120 characters, else `ValueError`); copies
  the exe to `app/<version>/NEXUS.exe` through a temporary name in the same folder followed by `os.replace`; writes
  `version.json` (`version`, `label`, `installed_utc`, `sha256`); and updates `app/current.json`
  (`version`, `previous`) atomically. Re-installing the same version is idempotent: when the destination already has
  the same sha256 it is not copied and its original `installed_utc` is preserved. `previous` is the version that was
  current before and is left unchanged when re-installing the current version.
- `prune(data_root, keep=3)` — removes version folders beyond the newest `keep` by `installed_utc`, never the current
  or previous version, and skips (and reports on stderr) a folder whose `NEXUS.exe` cannot be deleted
  (`PermissionError`/`OSError`, e.g. a running executable on Windows).
- `select(data_root, version)` — makes an installed version current (rollback), `ValueError` when it is not installed.
- `current(data_root)` — the parsed `current.json` merged with the current version's `version.json`, or `None`.
- Shortcuts: `shortcut_dirs()` (CSIDL_PROGRAMS = 2, CSIDL_DESKTOPDIRECTORY = 0x10, resolved with `SHGetFolderPathW`
  exactly like the D123 Startup-folder code in `dcc.py`); `write_shortcut()` / `read_shortcut()` through PowerShell
  `WScript.Shell.CreateShortcut`, with every value passed in environment variables (never interpolated into the
  script), a hidden window, `CREATE_NO_WINDOW`, and `WindowStyle=7` as in D123; `ensure_shortcuts()` writes
  `NEXUS.lnk` per folder pointing at the current `NEXUS.exe` (workdir = its folder, description "NEXUS command
  center", icon = the exe) and reports a missing folder as `ok: false` with a reason instead of raising;
  `remove_shortcuts()` removes only the `NEXUS.lnk` files this module creates.
- `status(data_root, dirs=None)` — current and previous versions, installed versions with labels, and for each
  shortcut whether it exists and points at the current executable.

Added `tests/test_appinstall.py` (pytest, 11 tests). Every test uses `tmp_path` for the data root and passes its own
`dirs`, so no test reads or writes the real Start menu or Desktop (D110). Coverage: install + `current.json`;
idempotent re-install; previous tracking; select/rollback and refusal of an unknown version; prune keeping current and
previous and skipping an undeletable exe (monkeypatched `Path.unlink`); invalid version/label refused with the
legitimate sanitized-label path exercised (D26); a real `.lnk` written into `tmp_path` and read back (Windows only);
`ensure_shortcuts` rewriting a shortcut that pointed at an old version and `status` reporting it (Windows only); a
missing shortcut folder reported, not raised; `status` version/label/shortcut state.

## Decisions made alone

- **Over-long or empty labels are refused** (`ValueError`), while control/format characters are stripped silently.
  The specification says "max 120 chars, control characters stripped" and the test brief requires invalid label input
  to be refused, so the two behaviours are split: sanitize control characters, reject empty/over-120 results.
- **Re-install preserves `installed_utc`** when the sha256 is unchanged, so re-installing the same build is fully
  idempotent (the spec only says "no copy"; preserving the timestamp makes the whole record stable too).
- **`select()` returns the same `{version, path, previous, sha256}` shape as `install()`** for the caller's
  convenience; the spec does not pin its return value.
- **`prune()` considers only directories whose name is a valid 12-hex version** (what `install()` creates), so it can
  never delete an unrelated folder that happens to sit under `app/`. Undeletable folders are reported on stderr.
- **`remove_shortcuts()` returns `{name: bool}`** (whether each link existed and was removed); the spec does not pin a
  return value. It retries briefly on a sharing violation like the D123 `autostart("off")` path.
- **`ensure_shortcuts()` also reports `ok: false, reason` when no current version is installed**, in addition to a
  missing folder; it never raises for a per-shortcut problem.

## Commands and results

Run from the worktree `C:/Users/goe/.nexus-agents/dcc-auto/C4A/repo` on Python 3.12.10 / pytest 9.1.1:

- `python -m py_compile src/command_center/appinstall.py tests/test_appinstall.py` → OK.
- `python -m pytest -q tests/test_appinstall.py` → **11 passed** in 7.59s (first run) and **11 passed** in 7.91s
  (re-run on the final tree), exit code 0.
- The shared heavy lane was acquired through the broker before the full-suite attempt and released afterwards.

Full-suite attempt (not usable in this restricted run, so not counted as evidence): `python -m pytest -q` was started
under the heavy lane, produced many failures from the very first files and did not finish within a 15-minute wall
clock, so the shell terminated it. Those failures precede and do not involve this module (nothing imports
`appinstall` yet); the required targeted suite above is the requested evidence. No `git add -A` and no build output
was committed.

## Limitations / open questions

- **Documentation wiring left to the principal.** `AGENTS.md` asks behaviour changes to be recorded in
  `docs/DECISIONS.md`, but this assignment restricts commits to `appinstall.py`, its tests and this report and says
  the principal wires the module in. I did not edit `DECISIONS.md`, `dcc.py`, `api.py`, `orch.py` or the desktop app;
  a DECISIONS entry and the API/desktop wiring remain for the principal/integration step.
- The shortcut read/write tests are Windows-only (skipped elsewhere); they were exercised here on Windows and passed.
- `prune()` deletes a version's `NEXUS.exe` first (so a locked/running exe is detected before any partial deletion),
  then the remaining files and the folder. If a different file is locked after the exe is gone, the folder is
  partially removed and reported; it is retried on the next prune.
