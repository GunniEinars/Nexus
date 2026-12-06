Delegated mission R10 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandate AUTH8 §5 and §10): complete harness event handling from real Antigravity runs, and mobile usage parity.

Tracked by goal **G-R10-events** (level mission, mandate AUTH8). Its criteria are the merges of R10A and R10B. **These task ids were verified unused in this project before the goal was created.**

The rules of mission R4 apply:
- AGENTS.md and the protected files;
- no dependency changes;
- D26 (test the legitimate path as well as the refusal);
- **never read any `state/logs/` folder** (raw transcripts), including runs/logs of agy;
- no provider is called, and nothing is installed.

Tests: `python -m pytest`, plus `npx vitest run` and `npx tsc --noEmit` for desktop work.

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R10A** | Antigravity step kinds seen on real runs | `src/command_center/normalize_agy.py`, `tests/test_normalize_agy.py`, new fixtures under `tests/fixtures/agy/` | — |
| **R10B** | Mobile usage summary (EP6 mobile) | new `apps/desktop/src/mobile/UsageScreen.tsx` with its test; `apps/desktop/src/mobile/main.tsx` (registration only); `mobile.css` | — |

## R10A

The first real NEXUS agy runs (EVIDENCE, "Antigravity: first real NEXUS dispatches") produced `step_update` lines
whose `step_type` the normalizer does not map: **`error_message`** and **`system_message`**.

- Map `error_message` to a `provider.error` event. The payload is content-free: `{"step": <index>, "code": <short
  token if a code-like field exists, else "unspecified">}`. The message text goes only into the event **content**,
  truncated like other content, and never into the payload.
- Map `system_message` to a `provider.notice` event, or the closest existing contracts kind; check `contracts.KINDS`
  and do not add kinds. Payload `{"step": <index>}`, with the text in content.
- Real line shapes are not available to you, because raw logs must not be read. The known envelope is
  `{"event": "step_update", "step_update": {"step_index": n, "step_type": "error_message", "state": ..., ...}}`, with
  `conversation_id` and `duration_seconds` alongside. Write fixtures in that envelope, labelled
  **"shape from NEXUS provider.unknown records, content invented"**.
- Tests:
  - both kinds, enveloped and flat;
  - no text in payloads;
  - an unknown `step_type` still becomes `provider.unknown` with its content-free `shape`.

## R10B

- A Usage screen on mobile, reachable from the project home. It shows today's totals and the last few runs: tokens in
  and out, and the provider. Use the same aggregation helpers as the desktop Usage view (R7B), imported if they are
  free of desktop-only code; otherwise extract a pure helper **inside your scope** and test it.
- Show money only when a cost is reported.
- Show an empty state when there is no data.
- Tests at 390 px width: no overflow, and the empty state.

## Stop conditions

- Both merged, so the goal completes.
- The continuation guard blocks the goal.
- The owner pauses.
- A security boundary would be crossed.

No owner approvals are expected.
