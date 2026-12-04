# Implementation baseline (2026-12-04)

**Product plan:** `docs/product/AI_Development_Command_Center_Product_and_Build_Plan.md` (version 1.0, 3 December 2026,
SHA-256 `3294fef154da2b9af3bfd3b0604bddd0af3ae3835447bf8a1f168e1879e484a1`). It is the product baseline. Keep it
verbatim and record changes as ADRs (plan, "How to use this document").

**Status:** product development has **not started**. This repository contains only the harness extracted on
2026-12-03/04 from the Teikningayfirferð project, generalised behind one configuration file. There is no desktop
application, local API, adapter layer, dashboard or packaging. Nothing below claims progress on plan packages beyond
what is listed.

## What the extraction covers, mapped to the plan (§13–§14)

| Plan item | State in this repository |
|---|---|
| DCC-00: preserve the existing harness, inventory | **Partly done.** The original harness was preserved in the source project's recovery snapshot and protected store. The reusable core was copied and generalised here. Hardcoded paths and model ids moved to configuration. A classification of the app-specific scripts that were not copied is in `docs/DECISIONS.md`. **Not done:** provider/auth spike (§5, §14 item 4), ADRs in the plan's form, dependency/licence review (NOTICE.md). |
| DCC-02: extract scheduler/worktree/retry/process broker, compatibility tests | **Initial extraction only.** `src/command_center/orch.py` (supervisor, dispatch, worktrees, retries, events, lease, lock lanes), `janitor.py`, `native.py`, `orphans.py`; 49 tests with stand-in workers. It is still the original CLI design, not the versioned core/adapter split of §4. |
| DCC-05: policy enforcement | **Existing guard extracted, not integrated as product policy.** `privacy/content_free.py` plus hook and plugin templates. |
| DCC-01, 03, 04, 06–10 | **Not started.** No contracts/schemas, no Claude or Kilo adapters, no API/event replay, no UI, no daemon lifecycle, no packaging. |

## Verification levels (do not conflate)

| Level | What it covers | Evidence |
|---|---|---|
| **Verified with stand-in workers** | Supervisor dispatch into own worktree, dependency sequencing, exactly-once events, bounded retry/backoff, worker_stopped/failed, pause/resume/stop, state lock, duplicate-supervisor refusal, architect lease, heavy/native lanes and orphaned-lock clearing, janitor selection rules (pure function and one faked pass), privacy-guard rules, configuration loading, headless-architect *mechanism* with a stub | `python -m pytest`: **49 passed** (re-run independently on 2026-12-04); one end-to-end CLI run with a stub worker on a throwaway repository |
| **Verified only in the source project (2026-12-02/03), not re-verified here** | Real Kilo/DeepSeek worker dispatch and session resume, Kilo privacy plugin refusing inside Kilo, real headless `claude -p` activation, native app launch/WebView2 check/graceful close, janitor on real orphans | source project's orchestration README (now in its protected store) |
| **Never verified** | Long-running behaviour at real timescales, many parallel workers, `kilo_session_purge.py`, installation of the hook template from this repository | none |

Before any product work, run plan §14 (phase-zero discovery) against this repository. Re-verify the
"source project only" rows with real providers on a toy repository (§14 item 4); that run costs paid usage and needs the
owner's go-ahead.
