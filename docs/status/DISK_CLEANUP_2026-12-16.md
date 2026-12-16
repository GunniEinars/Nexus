# Disk clean-up, 16 Dec 2026 (owner-approved; D200)

Sizes measured with a size-only walk (no file contents read, links not followed). GB = 10^9 bytes.

## Before and after

| Location | Before | After | What went |
|---|---|---|---|
| Free on C: | 2.13 GB | see EVIDENCE (after the gate) | |
| `~/.dcc` | 17.21 | 5.58 | 203 merged, clean dcc-auto worktrees (janitor, D200) |
| canonical checkout | 12.98 | 0.36 | `cargo-target-nexus`, `-nexus2..5`, `apps/desktop/src-tauri/target`, `target-s2` |
| `%TEMP%` | 9.50 | 7.17 | `pytest-of-goe` (15 base-temp folders, 2.35) |
| `~/.rustup` | 5.62 | 4.95 | `tmp` (interrupted downloads, 0.67) |
| AndroidControl folders (4) | 0.11 | 0.11 | nothing (not a grower) |

## Kept on purpose

- Installed app and rollback target, runtime snapshots (0.28 GB, 28 of ~10 MB), canonical `main`,
  `nexus/integration`, backups, the Mission 1 and Mission 2 stage 1 APKs (`AndroidControl-nexus/.nexus/build-m2s1`),
  every branch (git refs).
- dcc-auto worktrees kept: AGQ1, QPV1, R03 (cancelled, branch NOT merged), R2C (merged but uncommitted changes),
  and 26 merged within the last 2 days (the janitor removes them when they are 2 days old).
- AndroidControl worktrees (5) and nexus-r6-units worktrees (6 unmerged): unmerged by ancestry; kept.
- `~/.dcc/build/cargo-target` (1.35): the update's incremental Rust build; deleting it only slows the next update.
- `%TEMP%/nexus-cargo-test-target` (2.12): the gate's Rust test build cache (`tests/test_webview_debug.py`).
- `%TEMP%/claude` (3.44): Claude Code session scratchpads; the external DeepSeek balance watchdog runs from one.

## For the owner to decide

1. **npm cache** `%LOCALAPPDATA%/npm-cache` 5.66 GB: shared with every Node project on this PC; regenerable
   (`npm cache clean --force`), but the next installs download again.
2. **Android emulator images** `~/.android/avd` 4.05 GB: yours or AndroidControl's; delete in Android Studio's Device
   Manager if unused.
3. **Rust toolchains** `~/.rustup/toolchains` 4.95 GB: `rustup toolchain list`; remove the ones NEXUS does not use.
4. **dcc-auto worktrees AGQ1, QPV1, R03** (cancelled, unmerged) and **R2C** (dirty): archive the branch and remove,
   or keep.
5. **`~/.dcc/projects/dcc-auto/native-instances/qualw3ui`** 0.48 GB: an old native qualification instance.
6. **nexus-r6-units**: old qualification project with leftover ACCEPTED work (also asked in the 16 Dec handoff).
7. **Outside NEXUS:** most of the 950 GB used on C: is not NEXUS. Not measured (the brief was NEXUS only), but the
   `Build` folder has 19 `bim-target-*` folders whose names look like Rust build outputs of another project.
