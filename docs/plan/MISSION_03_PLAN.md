# Mission 03 — reconciliation and implementation sequence (2026-12-04)

Baseline: `main` `7fe8203` (after `6a072b3`), promoted runtime `84d7c61ed1eb`. Governing documents: product plan,
UX mandate, DECISIONS D1–D33, LIVE_PLAN, ACCEPTANCE_MATRIX.

## 1. State of DCC-01 … DCC-09

| Package | State | Gap that matters for Mission 03 |
|---|---|---|
| 01 contracts/state | Phase A: SQLite = history, `tasks.json` = scheduling authority | two authorities; no command or message tables; no re-derivation |
| 02 scheduler | operational with real providers; gates D25 | state transitions not transactional with their events |
| 03 Claude adapter | headless run/resume/interrupt verified; normalizer | no live (sub-second) ingestion; one activation = one prompt |
| 04 Kilo adapter | run/resume/concurrency; normalizer | no cancellation; no stall detection |
| 05 policy | privacy guard, auth route, scopes, role/recursion guards | command authorization absent |
| 06 API/desktop | read-only API v1, Tauri app, 4 views | no commands, no design system, no principal workspace |
| 07 owner controls | CLI only | everything |
| 08 independent lifecycle | detached supervisor; launcher; handover | supervisor is started from an IDE session; IDE-closed operation not demonstrated |
| 09 portability/faults | three projects; stress tests | fault matrix mostly open |

## 2. Key decision: commands and authoritative state together

Building owner command endpoints on top of Phase A would mean commands mutating `tasks.json` and SQLite separately
— the duplication Mission 03 warns about — and rework when Phase B lands. Decision (D35): **one schema migration
(v2) introduces both**:

- `tasks` becomes the **scheduling authority** (full task record + indexed state/priority/dependencies), updated
  in the same transaction as its `task.*` events; `tasks.json` becomes a **read-only export** written after commit
  for compatibility; edits to it are ignored and reported as drift.
- `commands` is a durable **inbox**: the API inserts (idempotent by client command id; authenticated, validated);
  only the supervisor executes, under the state lock, recording `accepted → executing → succeeded | failed |
  rejected` with a result. When no supervisor runs, commands stay `accepted` and the UI says so.
- `owner_messages` gains delivery states (`queued → delivered → answered`), linked to the principal activation
  and session that carried them.
- Migration: backup → import `tasks.json` → verify equality → flip `meta.scheduler_authority = sqlite`.
  Rollback: restore backup + previous runtime (snapshots are immutable).

## 3. Sequence (dependency order; parallel where marked ∥)

1. **Schema v2 + Phase B registry + command inbox + supervisor command executor** (principal; core).
2. ∥ **Design-system foundation** in the desktop (tokens, themes, state/agent identity, primitives) — principal,
   then frozen as the contract for UI workers.
3. **Owned-process cancellation and stall policy** (D34): job objects per worker run, graceful → terminate tree,
   wall-clock and inactivity limits from log growth + job CPU accounting (principal).
4. **Command API v1 (POST) + Rust bridge + owner controls UI** (principal API/bridge; UI pieces delegable).
5. **Principal workspace**: owner message → activation with exact `--resume`; live ingestion from the principal
   runner (sub-second); conversation view with markdown, tool activity, delivery states (principal backend; UI
   delegable after contracts).
6. **Supervisor start from the desktop** (independent of the IDE process tree) and the IDE-closed procedure
   (owner cooperation; §8 of the mission).
7. **R5**: the owner starts a development mission from the desktop; the headless principal develops further DCC
   views (team graph, quality, resources, settings) through DeepSeek workers on the frozen design contract.
8. Re-derivation of history (versioned projections), DCC-09 fault matrix.

## 4. Owner cooperation needed (requested at the right checkpoint)

- IDE-closed qualification: start a mission from the desktop, **close Trae entirely**, leave the workstation
  awake, reopen the desktop later, then reopen Trae and ask the principal session to audit. (Closing Trae ends this
  interactive session, so the procedure is written for the owner to run.)
- High-DPI visual gate V06 on the owner's monitors.
