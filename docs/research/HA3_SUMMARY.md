# HA3 hygiene proposal: one-page summary for the owner (14 Dec)

Source: `docs/research/HYGIENE_PROPOSAL_2026-12-13.md` (DeepSeek, reviewed by the principal). **Nothing is archived or
deleted without the owner's approval. Deletions: none.**

## Docs that would be archived (moved with `git mv` under `docs/archive/`, an index, inbound links updated)

| File | Size | Why | Risk |
|---|---|---|---|
| `docs/status/STATUS_AUDIT_2026-12-08.md` | 24 KB | superseded by the 12-09 audit | low: 3 links to update; history kept in git and the archive |
| `docs/status/NIGHT_2026-12-09.md` | 8 KB | superseded by NIGHT_2026-12-10 | low: 1 link; it is an evidence-type report (owner approval) |
| `docs/plan/MISSION_04_PLAN.md` | 3 KB | no inbound reference | very low |
| `docs/plan/LIVE_PLAN.md` lines 65–163 | ~6 KB | "Previous plan (2026-12-05, kept for history)" | low: a 2-line pointer stays |
| `docs/CURRENT_STATE.md` from line 23 | ~16 KB | older dated checkpoints; the principal reads only the top one | low: a pointer stays; the history is still readable in the archive |

Kept (not archived): the roadmap, Mission 3's plan, the app audit, EVIDENCE, acceptance packages, mandates, research,
and the 40 MB of design screenshots (evidence).

## Folders (sizes only; HA3 proposes rules, all need approval)

- runtime snapshots 273 MB;
- worker transcripts (`state/logs`) 141 MB, never read;
- principal output 35 MB;
- gate records under 1 MB;
- research sources 462 MB;
- the desktop's `node_modules` 430 MB (ignored, regenerable);
- dcc-auto: 47 branches merged and more than a week old.

## Recommendation

1. **Approve now:** archive the five docs items above, with `docs/archive/INDEX.md`, links updated, nothing deleted.
   Also add `.claude/settings.local.json` to `.gitignore` (it is not ignored today; this guards against an accidental
   commit).
2. **Later, separately:** a runtime-snapshot rule (keep the current one plus the last two promoted) and tagging, then
   removing, merged dcc-auto branches older than 7 days. Both are state, so each needs its own approval.
3. **Not now:** any pruning of transcripts, principal output, gate records or research sources. They are evidence or
   still cited.
