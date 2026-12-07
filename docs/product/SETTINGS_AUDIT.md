# SETUI settings audit (R14F)

Owner mandate SETUI (2026-12-07): every operational setting the owner may reasonably need to change must be
reachable through the native application, with global defaults and project overrides, temporary overrides and
permanent defaults, validated, persisted, audited and applied without unnecessary restarts, preserving security and
authorization boundaries.

This audit takes every setting named by SETUI, records where it lives today, what the desktop and mobile app show and
can change, whether a change needs a restart, and classifies it. It proposes the smallest command and UI addition for
each gap. **It writes no code for the gaps** (R14F scope): the principal engineer adds commands for protected
settings.

## How this was audited

Read for this audit: `src/command_center/adcc_settings.py` (`DEFAULT_INSTALL`, `DEFAULT_RUNTIME`),
`src/command_center/orch.py` (`OWNER_AUTHORITY_KEYS`, `config()`, `global_cap()`, allowance and dispatch code),
`src/command_center/commands.py` (`KINDS`, `OWNER_ONLY`, `validate`, `execute`), `src/command_center/allowance.py`,
`apps/desktop/src/views/SettingsView.tsx`, `apps/desktop/src/views/ProjectsView.tsx`,
`apps/desktop/src/views/TeamBuilder.tsx`, `apps/desktop/src/views/ConnectionsView.tsx`,
`apps/desktop/src/principal/ExecutionControl.tsx`, and the mobile screens (`ControlsScreen`, `ActivityScreen`).

### Where settings live

| Layer | File | Read when | Restart needed after an edit? |
|---|---|---|---|
| Installation | `command_center.json` (owner-edited, `adcc_settings.Settings`) | Once per process | **Yes** for the supervisor/API already running |
| Project runtime defaults | the installation file's `runtime` block | Once per process (folded into `S.runtime_defaults`) | **Yes** |
| Project runtime overrides | `<state>/config.json` (written by owner commands) | Every supervisor tick (`orch.config()`) | No |
| Global cross-project | `<data root>/config.json` (`global_max_workers`) | Every dispatch (`orch.global_cap()`) | No |
| Task | the task record (`execution`, `write_scope` at creation) | At dispatch | No |

`orch.config()` deliberately **ignores** every key in `OWNER_AUTHORITY_KEYS` when it reads `<state>/config.json`:
`goal_verifications`, `allowed_worker_providers`, `architect_advisor`, `auth_route`, `local_allow_load`,
`local_endpoints`, `architect_extra_args`, `architect_permission_mode`, `worker_env_allow`, `global_max_workers`,
`security_profile`, `agents_root`, `msys_dlls`, `agent_git_root`, `agent_python`, `agy_command`, `agy_mode`,
`agy_task_allowlist`, `agy_min_remaining_pct`, `codex_command`, `codex_task_allowlist`, `codex_sandbox`.
Those keys can today be set only in the installation file (or the global file), so changing them through the app
would need a supervisor restart with the current loader.

### Classification legend

- **available** — the desktop/mobile shows the value and can change it through a command.
- **view-only** — the app shows it but has no control.
- **file-only** — no app control; it is edited in a configuration file (and, for owner-authority keys, only there).
- **missing** — no UI, no command, and not surfaced at all.

Existing owner commands referenced below: `set_activation_allowance`, `set_capacity`, `set_model`, `set_execution`
(`commands.KINDS`); `set_model`, `set_capacity`, `set_execution`, `set_activation_allowance` are also `OWNER_ONLY`.
`approve` (write scope, plan hold) is an existing per-event owner command, not a settings command, and is not
duplicated here.

## Summary

| # | SETUI setting | Where it lives | Owner authority | Desktop | Mobile | Restart | Class |
|---|---|---|---|---|---|---|---|
| 1 | Activation limits | `architect_max_activations_per_day`, `principal_allowance_today`, `principal_paused` in project runtime; `auto_architect` | No | **R14F** Settings → Principal activity (show + change) | R14F Activity (show; Pause pending gateway tier) | No | **available** desktop / **view-only** mobile |
| 1b | Repetition prevention | `principal_breaker_repeats` project runtime; breaker file | No | Shown in R14F (breaker state); no control | Shown in R14F | No | **view-only** |
| 2 | Worker concurrency (project) | `max_workers`, `local_max_workers` project runtime | No | Team Builder → Capacity (`set_capacity`) | none | No | **available** desktop / **missing** mobile |
| 2b | Worker concurrency (global) | `<data root>/config.json` `global_max_workers` | **Yes** | Settings says "not reported by the local API" | none | No (read per dispatch) | **file-only** |
| 3 | Model selection | `model`, `architect_model` project runtime | No | Team Builder + Settings shows configured (`set_model`) | none | No | **available** desktop / **missing** mobile |
| 4 | Reasoning levels | `execution.<role>.reasoning_effort`; global/project/task levels | No | Team Builder and Execution control (`set_execution`) | Controls → Reasoning effort (`set_execution`, confirmed) | No | **available** both |
| 5 | Provider permissions | `allowed_worker_providers`, `auth_route`, `architect_advisor`, `architect_extra_args`, `architect_permission_mode`, `local_allow_load`, `local_endpoints`, `codex_sandbox`, `codex_task_allowlist`, `agy_task_allowlist`, `agy_command`, `agy_mode`, `security_profile` | **Yes** | Settings shows routes/models only (read-only) | none | **Yes** today | **file-only** |
| 6 | Quota reserves | `agy_min_remaining_pct` (owner key, install runtime only); `local_min_free_ram_gb` project runtime | Mixed | none | none | **Yes** for the agy key | **file-only** |
| 7 | Execution profiles | `execution` (global/project/task); `profiles.LEVELS` | No | Reasoning effort only (see #4) | Reasoning effort only | No | **available** (only the one declared control) |
| 8 | Retry and recovery policies | `max_auto_retries`, `fast_fail_seconds`, `retry_backoff_seconds`, `network_wait_max_seconds`, `network_probe_hosts`, `task_timeout_seconds`, `stall_seconds`, `stall_cpu_seconds`, `lease_stale_seconds`, `worker_overrun_hours`, `janitor`, `goal_continue_cooldown_s`, `goal_max_continuations`, `goal_no_progress_limit`, `housekeeping_every_ticks` | No | none (breaker/network state shown by R14F) | none | No | **file-only** |
| 9 | Autonomous engineering permissions | `auto_architect`, `goal_continuation`, `principal_paused`, `enforce_write_scopes`; owner keys `security_profile`, `worker_env_allow`, `architect_permission_mode`, `agy_task_allowlist`, `codex_task_allowlist` | Mixed | `auto_architect` view-only; `principal_paused` R14F; owner keys none | R14F Activity pause (pending tier) | Mixed | **view-only** (auto activate), **available** (pause), **file-only** (protected) |

## 1. Activation limits

- **Where.** `architect_max_activations_per_day` (permanent default, project runtime, not owner authority),
  `principal_allowance_today` (a dated temporary limit, project runtime), and `principal_paused` (project runtime)
  are the D106 allowance. `auto_architect` separately decides whether the principal activates on its own.
- **Desktop.** R14F adds Settings → Principal activity for the selected project: the effective limit, whether it is
  temporary for today, the permanent default, consumed and remaining, the reset at local midnight with its timezone
  and UTC offset, the breaker and network-wait states in plain words, and the history with trigger kinds. Controls:
  "Allow N more today" (`today`), the permanent daily default (`daily`), and Pause/Resume principal (`paused`), each
  confirmed and submitted as exactly one owner command through `bridge.command`. The command result is shown as
  accepted, not applied, and the report is re-read.
- **Mobile.** R14F adds read-only Activity showing allowance, consumed, remaining, paused, breaker and network wait.
  Pause/Resume is enabled only when the gateway's activation payload reports `remote.can_set_allowance: true`;
  otherwise it says pausing needs the desktop. The gateway route/tier itself is the principal engineer's work (see
  "Cross-cutting gaps").
- **Generation limit (repetition).** `principal_breaker_repeats` and the per-day cap are unchanged. The breaker is a
  state, not a setting, and R14F shows it in both apps; the threshold stays file-only.
- **Restart.** No: `<state>/config.json` is re-read every tick.
- **Class.** available desktop; view-only mobile (until the gateway tier is added); breaker threshold file-only.
- **Smallest addition for the mobile gap.** One gateway change: add `GET projects/:id/activations` to
  `gateway._route` returning `allowance.report(...)` plus `remote: {can_set_allowance: {"set_activation_allowance"}
  ⊆ TIERS["emergency"] ∪ TIERS["standard"]}`, and add `set_activation_allowance` to `TIERS["standard"]`. No new
  command or UI.

## 2. Worker concurrency

- **Project.** `max_workers` and `local_max_workers` are project runtime keys, not owner authority. Team Builder →
  Capacity already shows the configured values and changes them through `set_capacity` (validated 1–16 and 0–4).
- **Global.** `global_max_workers` is an owner-authority key read from `<data root>/config.json` on every dispatch.
  Settings → Workers currently says "not reported by the local API"; there is no control.
- **Desktop / mobile.** Project concurrency is available on the desktop; the mobile app has no capacity control.
- **Restart.** No for both (project re-read each tick; global re-read each dispatch).
- **Class.** project: available desktop, missing mobile. Global: file-only.
- **Smallest addition.** Desktop: show the global cap (add it to the snapshot/execution read) and add one owner-only
  command, e.g. `set_global_capacity {max_workers}` that writes `<data root>/config.json`, surfaced next to the
  existing Capacity card — never a second project-capacity control. Mobile: reuse `set_capacity` behind the
  standard confirmed tier if remote capacity is wanted; do not add a new command.

## 3. Model selection

- **Where.** `model` (worker) and `architect_model` (principal) are project runtime keys. `set_model` is owner-only
  and validates the model id; Team Builder applies it per role. Settings → Providers & models shows the configured
  values read-only and runs/reviews show observed models (D29).
- **Mobile.** No model control; Controls only exposes reasoning effort.
- **Restart.** No. A principal model change applies from the next activation (the session is preserved); a worker
  model change applies to newly dispatched tasks.
- **Class.** available desktop; missing mobile.
- **Smallest addition for mobile.** No new command: reuse `set_model` behind the standard confirmed tier, with the
  gateway tier extended; a read-only model line already comes from `/execution`.
- **Registration note.** `ProjectsView` sets models only at project registration. Editing them later belongs to Team
  Builder; the registration form must not be duplicated as a second model editor.

## 4. Reasoning levels

- **Where.** `execution.<role>.reasoning_effort` in the global file, project runtime, or task record. Values are exact
  harness tokens validated against `config/adapters/<harness>.json`; unsupported values are refused, never
  translated.
- **Desktop.** Team Builder per role and the principal Execution control both submit `set_execution`.
- **Mobile.** Controls → Reasoning effort lists only declared tokens and submits `set_execution` with
  `confirmed: true`; it never claims a verified effective value.
- **Restart.** No. Principal applies from the next activation; worker applies to newly dispatched tasks.
- **Class.** available both.
- **Gap.** None; do not duplicate.

## 5. Provider permissions

- **Where.** Provider permissions are the owner-authority keys: `allowed_worker_providers` (which providers a worker
  model may use without a new billing authorization), `auth_route` (the expected billing route), `architect_advisor`
  (D14), `architect_extra_args`, `architect_permission_mode`, `local_allow_load`, `local_endpoints`,
  `codex_sandbox`, `codex_task_allowlist`, `agy_task_allowlist`, `agy_command`, `agy_mode`, `security_profile`.
  They live in the installation file's `runtime` block; `orch.config()` filters them out of `<state>/config.json`.
- **Desktop.** Settings → Providers & models shows configured models and labels billed routes as needing owner
  authorization; Settings → Security & permissions states the boundaries. Connections shows discovered harnesses and
  runtimes read-only. No control changes a permission.
- **Mobile.** None (correctly: these are owner/security decisions; the gateway's restricted tier refuses them).
- **Restart.** Yes today: the installation file is loaded once per process. The global cross-project cap is the
  exception (read per dispatch).
- **Class.** file-only.
- **Smallest addition (principal engineer adds the command).** One owner-only, audited command
  `set_provider_permission {key, value}` restricted to an allow-list of permission keys, validated per key (provider
  names, booleans, argv arrays), writing an owner-authority overlay that `orch.config()` re-reads each tick (so the
  restart requirement disappears), refusing callers other than the owner. UI: the existing Settings → Security &
  permissions category, showing each permission with its current value and a confirmed change. Do not add a second
  "provider routes" editor in Team Builder.

## 6. Quota reserves

- **Where.** `agy_min_remaining_pct` is an owner-authority key (default 50, applied in `orch.guard_agy_entitlement`:
  an Antigravity assignment is refused below the reserve). It is **not** in `adcc_settings.DEFAULT_RUNTIME` or the
  example config, so it can only be supplied through the installation `runtime` block and is effectively hidden.
  `local_min_free_ram_gb` (project runtime, default 4) is a local resource reserve.
- **Desktop / mobile.** No control; nothing is surfaced.
- **Restart.** `agy_min_remaining_pct`: yes today (installation file). `local_min_free_ram_gb`: no.
- **Class.** file-only; `agy_min_remaining_pct` is also a hidden default (add it to `DEFAULT_RUNTIME` and the example
  as its own small fix).
- **Smallest addition.** One owner-only protected command (the same `set_provider_permission` family or a
  `set_quota_reserve {agy_min_remaining_pct?, local_min_free_ram_gb?}`), validated to 0–100 and 0–64; UI in
  Settings → Providers & models (the antigravity reserve) and Runtime & resources (local RAM). Per-goal token, run and
  wall quotas already exist as `goal.limits` at `goal_create`; they are per-goal, not global settings, and are not
  duplicated here.

## 7. Execution profiles

- **Where.** `execution` is resolved global → project → task with `profiles.LEVELS`; only the `reasoning_effort`
  control is declared by the adapter manifests today (`config/adapters/{claude-code,kilo,...}.json`). No other
  profile control exists to expose.
- **Desktop / mobile.** The reasoning-effort slice is available on both (see #4). `set_execution` currently accepts
  only `control: "reasoning_effort"`; that is honest, not a gap.
- **Restart.** No.
- **Class.** available (the one declared control).
- **Smallest addition.** None now. When a manifest declares another control, extend `set_execution`'s validation to
  the declared `controls` map and let Team Builder render the declared values; do not add a parallel command.

## 8. Retry and recovery policies

- **Where.** Project runtime keys: `max_auto_retries`, `fast_fail_seconds`, `retry_backoff_seconds`,
  `network_wait_max_seconds`, `network_probe_hosts`, `task_timeout_seconds`, `stall_seconds`, `stall_cpu_seconds`,
  `lease_stale_seconds`, `worker_overrun_hours`, `janitor`, `goal_continue_cooldown_s`, `goal_max_continuations`,
  `goal_no_progress_limit`, `housekeeping_every_ticks`; plus `principal_breaker_repeats`.
- **Desktop / mobile.** No control. R14F shows the current breaker and network-wait states (plain words) but not the
  thresholds. Settings → Runtime & resources is the natural home.
- **Restart.** No (re-read every tick).
- **Class.** file-only.
- **Smallest addition.** One owner-only command `set_recovery_policy` with an allow-list of these keys, typed ranges
  (for example `max_auto_retries` 0–10, `network_wait_max_seconds` 0–86400, backoff arrays bounded), writing project
  runtime and audited. UI: Runtime & resources, next to the current breaker/network readouts, with a confirmation.
  Never expose a free-form JSON editor.

## 9. Autonomous engineering permissions

- **What is separate.** `auto_architect` (whether the principal activates by itself), `goal_continuation` (whether
  active goals wake the principal), `principal_paused` (stop autonomous activation), `enforce_write_scopes` (serialize
  overlapping scopes), plus the owner-authority security keys (`security_profile`, `worker_env_allow`,
  `architect_permission_mode`, `agy_task_allowlist`, `codex_task_allowlist`).
- **Desktop.** Settings → Principal shows `auto_architect` (configured, no control). R14F adds the `principal_paused`
  control. Write-scope acceptance and plan release remain the existing per-event `approve` command (Owner controls),
  not a settings toggle.
- **Mobile.** R14F's Pause/Resume is the one autonomy control; it is gated by the gateway tier.
- **Restart.** `auto_architect`, `goal_continuation`, `principal_paused`, `enforce_write_scopes`: no (project runtime).
  The owner-authority security keys: yes today.
- **Class.** `auto_architect`/`goal_continuation`: view-only/file-only; `principal_paused`: available desktop,
  view-only mobile; protected security keys: file-only.
- **Smallest addition.** One owner-only `set_autonomy {auto_architect?, goal_continuation?, enforce_write_scopes?}`
  command with booleans, writing project runtime, surfaced as toggles in Settings → Principal (one group, not
  duplicated in Team Builder). Protected security keys use the same protected-settings command proposed in #5.

## Cross-cutting gaps (for the principal engineer)

1. **No settings screen on mobile.** Mobile has Controls, Goals and now Activity, but no general settings surface.
   The smallest addition is to route the new Activity screen (done) and expose only the settings that are safe on a
   paired device through the gateway tiers; everything else honestly says "needs the desktop".
2. **Owner-authority keys need a per-tick overlay.** They are filtered out of `<state>/config.json`, and the
   installation file is read once per process, so an app control cannot apply them without a restart. Add one
   owner-only protected-settings overlay re-read by `orch.config()`; then provider permissions, quota reserves and
   security toggles can be changed without a restart while remaining owner-only and audited.
3. **Global worker cap is not in any read model.** Add it to the execution/snapshot read before adding its control.
4. **`agy_min_remaining_pct` is a hidden default.** Add it to `DEFAULT_RUNTIME` and the example config; otherwise the
   audit's "default 50" is only visible in code.
5. **Temporary overrides exist only for activation limits.** SETUI asks for temporary overrides generally. The
   activation `today` limit is the model to copy; do not invent a second temporary store — extend the same dated
   override pattern per key if the owner needs it.
