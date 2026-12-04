# Boxes.dev — competitive research

Research date: **2026-12-04**. Labels: **[verified-source]** code/spec read at the cited revision ·
**[verified-docs]** official docs · **[claim]** marketing / competitor comparison · **[inferred]** own reasoning.

## Identity & sources

| Item | Value |
|---|---|
| Product | boxes.dev — hosted cloud devboxes (full Linux VMs) per agent thread, running the user's own Claude Code / Codex subscription; YC-backed [claim home] |
| Official URLs | https://boxes.dev/ · https://boxes.dev/compare/t3-code · https://boxes.dev/help (articles: how-boxes-works, lifecycle-and-maintenance, project-urls, preview-your-app, browser-review, sleep-wake-recover, template-box-snapshots, manage-devboxes, automation-api) |
| Repository | **None public.** CLI on npm `@boxes-dev/cli` **1.0.1143**, licence **UNLICENSED**, no repository field, bins `dvb`, `dvbd` [verified-docs npm registry]. On-box helper `dvb-onbox` [verified-docs] |
| Source revision | n/a (closed); docs and npm metadata as of 2026-12-04 |
| Licence | Proprietary SaaS; Trial (20 box-hours) / Starter $19 / Pro $99 / Max $249 per user-month / Teams; box-hour = 4 vCPU/8 GiB/100 GB for 1 h; overage $0.40 [verified-docs home] |
| Platforms | Clients: desktop app (download page labelled "Download Mac"), web workbench, iOS, Android, npm CLI, SSH / IDE-over-SSH. Execution: cloud Linux only. **Windows desktop client: not found** (download page returned no content to fetch; only Mac offered on home page) [verified-docs, partial]. npm CLI is presumably cross-platform [inferred, unverified] |

## Summary

1. Each "meaningful body of work" (thread) gets its own cloud Linux VM ("devbox") cloned from a project **Template box snapshot** that includes disk *and memory* (so system services/DBs/Docker in the template keep running).
2. Isolation is by machine: own filesystem, processes, ports and database copies, so every task runs the whole app "on its usual ports".
3. Lifecycle is scripted (startup ≤120 s, teardown ≤120 s, scheduled template maintenance ≤2 h) and VMs sleep with memory preserved; recovery from saved snapshots.
4. Work starts from Slack, Linear, GitHub, cron schedules or an authenticated idempotent HTTP API; previews via port detection, stable public HTTPS project URLs and a shared remote browser streamed as video with element-level review comments.
5. NEXUS cannot adopt the hosted VM model, but per-worktree port/env allocation, per-task process ownership (already Job Objects), startup/teardown hooks, idempotent task-creation API and element-review feedback are locally realisable.

## Architecture (verified)

- **Template box → snapshot → devbox** [verified-docs how-boxes-works, template-box-snapshots, manage-devboxes]: an agent on the Template box installs dependencies "and check[s] that your app runs there"; the prepared environment is saved as a snapshot containing files (incl. git checkout), local dev data, agent settings/conversation files **and memory** ("Docker containers or a database running as a system service, will keep running"). Agents, terminals and anything started from them (e.g. a dev server) do **not** carry over. Snapshots are manual (`dvb-onbox snapshot` or status menu); new devboxes start from the latest snapshot (or a published Team Template).
- **Isolation boundary** [verified-docs manage-devboxes]: per-devbox local files and programs; devboxes can still affect one another through external databases/services or "shared project storage". Hypervisor/provider undisclosed [verified-docs: "does not specify"].
- **Agent placement**: the agent runs on the devbox and "edits files, runs commands, and tests your app on its cloud machine"; agents continue when the user disconnects [verified-docs].
- **Clients**: `dvb` CLI + `dvbd` (daemon, [inferred] local port-forward/sync agent) [verified-docs npm bins].

## Capabilities by research area

### Reproducible dev environments
Snapshot of a prepared Template box (disk+memory), refreshed by a **template maintenance script** (bash `set -e -o pipefail`, runs as `boxes` user in project root, timeout default 5 min/max 2 h, schedulable every 6/12 h, nightly, weekly; GitHub-triggered runs get `BOXES_TEMPLATE_MAINTENANCE_CONTEXT_FILE` JSON listing triggering repos, commits, changed watched paths) [verified-docs lifecycle-and-maintenance]. Reproducibility is image-based, **not declarative** (no devcontainer/Nix file documented) [verified-docs: no config format documented]. Environment files and secrets have a dedicated article (not inspected in detail).

### Per-task environment isolation
"every task runs on its own devbox, a full, isolated copy of that machine" vs T3 Code threads sharing host CPU, services, DBs, ports [claim compare/t3-code]; per-devbox filesystem/services/ports [verified-docs].

### Running-application validation
Template-box agent verifies the app runs before snapshot [verified-docs]. Port detection lists every detected application port ("Port discovery does not connect to your services"); clicking probes HTTPS for ≤0.5 s then falls back to HTTP [verified-docs preview-your-app]. Shared Browser runs **on the devbox**, user and agent share tabs and signed-in sessions; streamed to the user "as live video", direct or via relay; "Review page elements" mode sends comment + URL + selectors + visible text + position to the agent, with numbered markers for unsent comments [verified-docs browser-review]. How the agent itself drives the browser (CDP etc.) is not documented [could not verify]. Mobile-device testing article exists (not inspected).

### Independent databases / services / ports
Each devbox has "its own copy of your databases and services, so every task can run the whole app on its usual ports" [claim compare]; mechanism = memory+disk snapshot of the template [verified-docs]. Laptop access: "forwards the app to the same `localhost` port on your laptop and … stable `.localhost` addresses" [claim compare; mechanism not in docs]. Project URLs: stable public HTTPS, app must serve plain HTTP (TLS terminated by boxes.dev), response headers within 10 s, 2 min idle / 10 min total limits, one devbox holds the routed claim at a time ("Move traffic here…") [verified-docs project-urls].

### Environment lifecycle
Startup script (default 60 s, max 120 s, non-interactive shell in project root, before first agent turn; long-running services via `dvb-onbox terminal start` in a watchable terminal tab, non-blocking); teardown script (default 30 s, max 120 s, runs on destroy even if it fails) [verified-docs lifecycle-and-maintenance]. Sleep = "closing a laptop's lid", files and memory kept, nothing runs, no box-hours; wake takes seconds to minutes and programs may need to reconnect; failed wake → retry or reboot without memory; unexpected stop → recovery from saved snapshot with notice whether memory or only files were restored [verified-docs sleep-wake-recover]. Destroy deletes local files; shared storage and archived threads remain [verified-docs manage-devboxes]. Plan caps awake boxes (3–25) [verified-docs].

### Automated task initiation
Slack mention, Linear assignment, GitHub, cron schedules with run history, and API [verified-docs help index]. API [verified-docs automation-api]: per-automation POST endpoint, `Authorization: Bearer <secret>`, JSON (or multipart for images) body `prompt`, `threadTitle`, `execution` (agent/provider/model/reasoning/speed), `target` (`{kind: existing_devbox, devboxId}` | `{kind: existing_thread, threadId}`; omit = new devbox), `delivery` (`next` | `steer`); "fixed defaults" mode accepts only `{}`; **`Idempotency-Key`** header (same key+input → original run, different input → conflict); response **202** `{runPublicId, statusUrl, status: starting|thread_ready|failed|skipped, devboxId}`; poll `statusUrl`.

### Application previews
Ports menu with local addresses; public project URLs for sharing; shared remote browser; live shareable agent session links [verified-docs + claim home].

## Windows support
Execution is cloud Linux only by design. No Windows desktop client found (home page offers "Download Mac"; download page not fetchable). Mobile and web clients are platform-neutral. Not usable as a Windows-local runtime [verified-docs, partial].

## Licence & reuse assessment
Entirely proprietary (CLI `UNLICENSED`). **Pattern reuse only**; no code to adapt. Hosted-only model is incompatible with NEXUS local-first constraints and with D14 (no billed routes without owner authorisation).

## Relevance to NEXUS — local realisation without hosted infrastructure

NEXUS today: each task has its own git worktree; workers run in an owned Windows **Job Object** (D34); per-task `CARGO_TARGET_DIR` from a pool of non-poisoned build dirs (D1); `native.py` launches app builds with an isolated WebView2 data dir and optional `--cdp PORT`, and tasks may carry a manually chosen `cdp_port` (`src/command_center/make_task.py:28,68`, `src/command_center/native.py:143-193`).

| Idea | Decision | Local realisation / reason |
|---|---|---|
| Per-task port isolation ("usual ports" per task) | **Implement independently** | Deterministic per-task port block allocated by the supervisor (e.g. base + slot×stride), exclusive-create allocation file like the D40 global slots, exported to the worker as `ADCC_PORT_BASE`/`PORT`/`ADCC_CDP_PORT`; probe with a bind test before dispatch; released by the runner. "Same port on every task" is impossible on one host without VMs/containers — accept per-task offsets. |
| Per-task process group | **Already have (adopt naming)** | Job Object ownership = boxes' per-machine process boundary. Add: services started by a task (dev servers, DBs) must live inside the job so cancel/teardown reaches them. |
| Startup / teardown / maintenance scripts with hard timeouts | **Adopt pattern** | Optional per-project `task_setup` / `task_teardown` commands run by the runner inside the job with timeouts (boxes: 60/30 s defaults, 120 s max); teardown always runs, even after failure; never deletes worktrees (D1/D34 spirit). |
| Independent databases per task | **Implement independently (defer)** | Locally: per-worktree SQLite files or per-task DB name/schema prefix via env; heavy servers (Postgres, Docker) are out of scope on a no-admin workstation (D11; Docker Desktop needs admin). |
| Reproducible template snapshot (disk+memory) | **Reject** | Needs hypervisor/VM snapshots; not available user-space on managed Windows. Closest local analogue: a pre-warmed "template worktree" (installed deps, built cache) copied/linked into new worktrees — NEXUS already links configured dirs into worktrees. |
| Running-app validation before merge | **Adopt pattern** | Principal/worker launches the built app via `native.py --cdp` (isolated WebView2 profile), checks readiness and screenshots via CDP, then closes it (D2/D6). Record as a `test.result`-like receipt (D41). |
| Preview of a built app for the owner | **Implement independently** | Desktop "Open preview" action that runs `native.py launch` for the task's worktree build with its allocated ports; loopback only, no public URLs. |
| Element-level review comments (selector, text, position → agent) | **Adopt pattern (defer)** | Structured owner feedback into the command inbox (D36) as a `continue` prompt attachment; capture via CDP DOM query. |
| Idempotent task-creation API (Idempotency-Key, 202 + status URL, `delivery: next|steer`, target existing thread) | **Adopt pattern** | Maps onto Command API v1 (D36): idempotency keys for owner commands and an explicit "steer vs queue next" delivery field are directly useful. |
| Slack/Linear/schedule triggers | **Defer** | Requires external connectors; local schedules (cron-like) feasible later. |
| Sleep/wake with memory | **Reject** | VM-only. |
| Public project URLs / relay / shared remote browser streamed as video | **Reject** | Hosted infrastructure; violates local-first/privacy guard. |

## Open questions
- Hypervisor/provider and how DB copies are produced (memory snapshot vs per-devbox restore) — undocumented.
- Exact mechanism of "same localhost port on your laptop" when several devboxes use the same port (likely only one forwarded at a time, or `.localhost` hostnames) — only a competitor-comparison claim found.
- Whether a Windows desktop client exists; `dvb` CLI behaviour on Windows not checked (no install permitted).
- How the agent drives the shared browser (CDP/Playwright?) — not documented.
