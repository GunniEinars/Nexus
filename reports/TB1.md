# TB1 — An honest Team Builder

## What changed and why

The Team Builder screen no longer suggests that harness switching or Antigravity model changes work when they do not, and it describes saved changes more truthfully.

- **Harness section:** the inert radio buttons are gone. Each role now shows plain static text for its current harness: "Principal: Claude Code" and "Workers: Kilo" (with the configured harness name looked up from the existing harness list when it differs). The availability list remains as plain text (no inputs) with its status chips and reasons, and one muted line reads "Switching the harness is not available yet." The old duplicated wording in the section heading was removed.
- **Restore defaults:** the button and the confirmation dialog are renamed to "Restore effort defaults". The dialog still says that models and capacity are unchanged.
- **Outcome wording:** a succeeded command no longer says "Applied". Principal changes show "Saved — applies from the next activation"; worker and capacity changes show "Saved — applies to newly started work". The accepted notices are unchanged.
- **Antigravity-role model Apply:** the Apply button for a role whose harness is Antigravity is always disabled, with the note "Not available for this harness yet." The existing listed-model validation message is still shown for an unlisted id, and no command is sent.
- **Local max workers:** a new hint reads "The computer's own limit for local models can be lower and wins."

The commands sent for model, effort and capacity Apply are unchanged.

## Decisions made alone

- Kept the per-role harness availability list as non-interactive text instead of deleting it, because the existing screen and tests rely on its status and reason phrases, and the assignment only asked to replace the inert radios with static text and a note.
- Used the plural "Workers:" in the static text exactly as given in the assignment, while the existing section headings keep their "Worker" label.
- Moved the switching note to the single muted line the assignment specified and removed the older card-heading sentence so the screen does not state the same fact twice.

## Tests and commands run

All commands were run in `apps/desktop` on the final commit, except status/diff checks at the repository root.

- `npm test -- src/views/TeamBuilder` — first failed at startup because the shared `node_modules` junction is read-only to this restricted account and Vitest tried to clear `node_modules/.vitest-cache`. With the cache redirected to a worktree folder via `VITEST_FS_MODULE_CACHE_PATH`, the same command passed: 1 test file, 28 tests passed, 0 failed, exit code 0.
- `npx tsc --noEmit` — passed with exit code 0 and no output.
- An earlier run with `--no-fsModuleCache` also passed 28 of 28 tests.

No long test suite was run, so the heavy lane was not used.

## Limitations and open questions

- The plain `npm test -- src/views/TeamBuilder` command needs a writable cache location in this restricted environment; without `VITEST_FS_MODULE_CACHE_PATH` (or `--no-fsModuleCache`), Vitest stops before running tests because `node_modules` is a read-only link to the main checkout. No project configuration was changed because that was outside this assignment's file scope.
- The screen still displays harness availability statuses from the host profile; only the inert radio controls were removed.
- No runtime/provider behavior was exercised; all checks are the view tests and TypeScript typecheck.
