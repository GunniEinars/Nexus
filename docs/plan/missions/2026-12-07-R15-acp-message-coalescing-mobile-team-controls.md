Delegated mission R15 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it executes owner mandates MORN §21 and SETUI): ACP message-chunk coalescing and the mobile model and capacity controls.

Tracked by goal **G-R15-polish** (level mission, mandate SETUI). Its criteria are the merges of R15A and R15B.

The rules of mission R4 apply:
- AGENTS.md and the protected files;
- no dependency changes; Python stdlib only;
- D26 (the legitimate path and every refusal are tested);
- **never read any `state/logs/` folder**;
- no provider is called and nothing is installed.

Integration is gated by write scope (D102).

| Id | Requirement | Write scope | Depends on |
|---|---|---|---|
| **R15A** | Coalesce ACP message chunks | `src/command_center/normalize_acp.py`, `tests/test_normalize_acp.py` | — |
| **R15B** | Mobile model and capacity controls | new `apps/desktop/src/mobile/TeamScreen.tsx` with its test; `apps/desktop/src/mobile/main.tsx` (registration only); `apps/desktop/src/mobile/client.ts` | — |

## R15A

A real ACP turn (QACP1, D111) produced **334 `message.final` events**, one per streamed agent-message chunk.
Reasoning chunks are already coalesced in `normalize_acp.normalize` (the `acp_last_kind` state on `ctx`).

Apply the same treatment to consecutive `message.final` chunks from the same turn: keep one event per contiguous run
of chunks, and accumulate the text into it.
- A run of message chunks ends at any other kind of event, or at the end of the log batch. The normalizer is
  per-line, so you may hold the accumulated event on `ctx` and emit it when the run ends.
- Read `ingest.py` to see how a batch ends. If flushing at batch end needs an ingest change, report that instead of
  editing `ingest.py`, which is protected through the store path.
- Content stays clipped to `contracts.MAX_CONTENT_CHARS`.
- `payload.chars` must equal the total characters.
- Count the coalesced chunks on `ctx.acp_coalesced`.

Tests:
- five chunks followed by a tool event produce one message event with the joined text and the total chars;
- interleaved message, reasoning and message chunks produce three events;
- clipping at the contract limit;
- the existing reasoning-coalescing test still passes.

## R15B

The SETUI audit (`docs/product/SETTINGS_AUDIT.md` §2–§3) found that worker concurrency and model selection are
available on the desktop but missing on mobile. The owner commands exist:
- `set_model {role: "principal"|"worker", model}`;
- `set_capacity {max_workers?: 1..16, local_max_workers?: 0..4}`.

Build a mobile **Team** screen for the selected project:
- it shows the current principal and worker models and the capacity (from the project snapshot the mobile client
  already reads);
- it lets the owner change the worker model, choosing only from the models the snapshot lists as authorized;
- it lets the owner change `max_workers`.

Every change confirms first and shows the command's result, including a refusal (for example an unauthorized
provider). Use the mobile client's existing command submission and the remote gateway's permission tiers, exactly
as `ControlsScreen` does. If the gateway refuses a kind, show "needs the desktop" rather than failing.

Tests (vitest):
- rendering;
- each control submits exactly one command with the right arguments after confirmation;
- a refusal is shown;
- the gateway-refused case.

## Stop conditions

- Both merged, so the goal completes.
- The continuation guard or the principal breaker blocks.
- The owner pauses.
