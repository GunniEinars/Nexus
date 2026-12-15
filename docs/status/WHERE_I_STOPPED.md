# Where I stopped (canonical principal), updated after each step

**Last update:** Sun 13 Dec, 18:05 UTC.

**Monday 14 Dec, after 09:00 UTC, first:**
1. Switch the principal back to `opus` (`set_model`).
2. Set the weekly reserve back to 0.9 (`set_runtime_settings`, dcc-auto).

The app alert "revert-temporary-settings" says the same. Then read `docs/status/MONDAY_QUEUE.md` and continue here.

## Done (Sun 13 Dec)

- **Plan addendum** (harness lessons: problem-report channel, agent meters, re-audit on model change, walk test,
  slim docs): f0834ba.
- **Test fix:** the OwnerActionsPanel time test passed only on 11 Dec, and the 13 Dec gate found it: c7268fb.
- **Slimmer loading** (from HA1's audit): 3721ded. Pointers only; binding rules untouched.
  - `DECISIONS.md` is read by D-number instead of in full: about −76.6k tokens per start.
  - The headless principal reads only the current checkpoint and skips what a resumed session already has: per
    activation, up to about 89.6k tokens → about 1.5–3.1k.
  - Also applied to both projects' rendered principal prompts (state files).
  - **Provisional** until Monday's before/after replay (one standard replay task).
- **HA1 audit merged in dcc-auto** (`docs/research/HARNESS_AUDIT.md`). Not yet integrated into canonical.
- **N39 merged in dcc-auto.** Its gate passed once dcc-auto had the key-guard fix.

## In progress or unmerged

- **HA2** (binding-rules test and mutation): worker done; waits for the principal's review. Branch
  `ha2-binding-rules-test` in dcc-auto.
- **HA3** (restructure and hygiene proposal, dry-run): accepted; merge pending. Branch `ha3-hygiene-proposal`.
- **F01, then F02:** unblocked by N39; dispatching.
- **Final gate on the canonical head**, with `git push backup main` chained to a pass (BACKUP2). If it did not pass,
  rerun it on Monday.

## Not started (needs the owner, or Monday)

- **HA3's proposals** (owner approval):
  - move CLAUDE.md's "where things are", deploy and real-provider sections to on-demand docs;
  - archive superseded status and plan files under `docs/archive/` with an index;
  - extract the history out of CURRENT_STATE and LIVE_PLAN;
  - any pruning of runtime, gates or worktrees (dry-run sizes in
    `%USERPROFILE%\.dcc\research-sources\hygiene-2026-12-13.txt`).
- Integrating dcc-auto (HA1, HA2, HA3, N39, F01, F02, R01, R02, R04, R05, N14, N69, N72) into canonical, after review.
- The "do first" list in `MONDAY_QUEUE.md`.

## Held

- R03: on hold again. The owner asked why; answer on Monday.

## Addendum 2026-12-15 (Tue, 02:45 UTC)

The night of 14–15 Dec is written up in `docs/status/HANDBACK_2026-12-15.md` (what landed with evidence, what went
wrong, cost, what to try first, what is left with dates). Canonical `main` holds D183–D188 and the integrations of
DS1, A2, AH1, DC1, IA1, AP1, ES1, TB1, AP2, HB1, LS1, WS1 and AP3; the full gate passed. The installed app is still
e06f3c8; the update waits for the owner (Tue, with the owner watching), then the three remaining Resume states.
