# NEXUS security and architecture review package

Prepared 2026-12-05 for an **independent** security and architecture review. It responds to owner mandate LQC priority 9
(`docs/product/mandates/2026-12-05-LQC-local-qualification-conclusion.md`, "Prepare for independent security and
architecture review") and requirement OP8 (`docs/acceptance/OPERATIONAL_AUDIT_2026-12-05.md`, Area 9, status
NOT-STARTED). This package is the preparation. It is not the review and does not replace one.

## How to read this package

- **Baseline.** Every `file:line` reference is to commit `7502668` on `main`. The reviewed code paths (`src/`,
  `privacy/`, `tests/`, `apps/desktop/src-tauri/`, `apps/desktop/src/api/`, `apps/desktop/src/mobile/`) are
  byte-identical to `3abb00b` (checked with `git diff --stat 3abb00b 7502668` over those paths: no changes). If the
  line numbers drift, search for the function name given next to each reference.
- **Test references.** `tests/test_x.py::test_name` refers to the Python suite (pytest). `apps/desktop/src/....test.ts[x]`
  refers to the Vitest suite. `main.rs::tests::name` refers to the Rust unit tests at the bottom of
  `apps/desktop/src-tauri/src/main.rs`. Every Python test runs against **stub workers** (`tests/stubs/`). No test runs
  a real provider (AGENTS.md rule 4).
- **Claim labels.** *Implemented* means the code path exists and the cited test exercises it. *Instruction-level* means
  a prompt or rule asks an agent to behave, and no code enforces it. *Gap* means something is missing, contradicted
  or weaker than the design documents say. Section 5 lists every gap found while preparing this package. Section 6
  lists the questions the preparer could not answer.
- **Rules for the reviewer.** These follow from AGENTS.md and are binding on anyone working in this repository:
  - Never read `<state>/logs/` (raw worker transcripts) or anything under `%USERPROFILE%\.dcc\projects\*\state\logs`.
  - Never read `privacy/protected_roots.json`, `privacy/authorized_corpora.json`, `privacy/identifier_vocab.json`, a
    real `command_center.json`, or any credential file.
  - Never terminate processes by hand.
  - Never enable a billed route (advisor, Kilo Gateway, OpenRouter) without the owner's written authorization (D14).
  - Everything in section 7 can be run without a provider account and without network access.

---

## 1. System overview and trust boundaries

NEXUS (internal name DCC) is a local, Windows-only orchestration harness. It has six actors:

- a **supervisor** (`orch.py supervise`, one per project);
- a **principal** (headless `claude -p`, Claude Code, on the owner's subscription route);
- **workers** (`kilo run`, one per task, each in its own git worktree, using DeepSeek or a local model);
- a **local API** for the desktop app;
- a **Tauri desktop shell**;
- an optional **mobile remote gateway**.

The runtime is Python standard library only (`pyproject.toml` `dependencies = []`). All processes run as the
**owner's Windows user**, and there is no elevation (D11).

```
                          ┌──────────────────────── owner's Windows user session (single OS principal) ────────────────────────┐
                          │                                                                                                      │
 [TB1] WebView2 (React)   │  [TB2] Tauri Rust core (main.rs)          [TB3] Local API (api.py)          [TB4] Supervisor (orch.py)  │
  CSP default-src 'self'  │   6 IPC commands, validators;              127.0.0.1:<random>, bearer       sole executor under         │
  no fs/shell/http perms ─┼─► reads <data root>/api/endpoint.json ───► token, Host+Origin checks ─────►  state.lock; reads the      │
  (capabilities/default)  │   (token never reaches JS); runs           GET read model + POST commands    command inbox (SQLite)    │
                          │   bin/dcc.py launcher for lifecycle        (inbox insert only)              │          │                │
                          │                                                     ▲                       │          ▼                │
                          │                                                     │ in-process Backend    │   [TB5] Workers          │
 [TB7] Phone PWA          │  [TB6] Remote gateway (gateway.py)                  │                       │   kilo run in a          │
  non-extractable HMAC  ──┼─► 127.0.0.1:<port>; off by default; ────────────────┘                       │   worktree, owned Job    │
  device key (IndexedDB)  │   device HMAC, nonce, clock, rate,                                          │   Object (D34), env from │
  pins ES256 host key     │   tiers, signed responses                                                    │   child_env()            │
        ▲                 │        ▲                                                                     │          │               │
        │ TLS over        │        │ loopback HTTP (Host allow-list, D56)                                │   [TB8] Principal        │
        │ private network │        │                                                                     │   claude -p, stdin       │
        └─── [TB9] private-network front (e.g. Tailscale Serve; NOT configured on this workstation) ─────┘   prompt, --add-dir      │
                          │                                                                                  <state>, worktrees     │
                          │  [TB10] Local runtimes (LM Studio / Ollama / llama.cpp) on loopback  ◄── localroute.gate, KILO_CONFIG  │
                          │  [TB11] Git repository + worktrees under <data root>/projects/<id>/worktrees                           │
                          │  [TB12] State directory <data root>/projects/<id>/state (config.json, dcc.sqlite3, PAUSE/STOP, …)      │
                          └──────────────────────────────────────────────────────────────────────────────────────────────────────┘
                                         │ outbound HTTPS (provider CLIs only)
                                         ▼
                          [TB13] Providers: Anthropic (principal, subscription), DeepSeek (workers); none for local models
```

| Boundary | What crosses it | Primary control | Where |
|---|---|---|---|
| TB1 → TB2 | Tauri IPC invoke (6 commands) | CSP; capability `core:default` only; argument validators | `tauri.conf.json` `app.security.csp`; `capabilities/default.json`; `main.rs:48-61`, `:154-166` |
| TB2 → TB3 | HTTP with bearer token | Loopback URL check; token from endpoint file | `main.rs:37-46` (`endpoint`) |
| TB3 → TB12 | Read-only SQLite; inbox insert | `mode=ro` + `query_only`; `Store(migrate=False)` for inserts | `api.py:80-87` (`_db`), `api.py:269-274` (`_store`) |
| TB4 → TB5 | Process creation, environment, prompt | Owned Job Object; `child_env()`; route gates | `orch.py:896-952` (`runworker`), `ownedjob.py:47-55` |
| TB4 → TB8 | Process creation, prompt on stdin, `--add-dir` | `child_env()`; auth route; `ADCC_ROLE=principal` | `orch.py:1698-1762`, `orch.py:1924-1984` |
| TB7 → TB9 → TB6 | Signed HTTP requests | Device HMAC, nonce, clock window, rate limit, tiers, Host allow-list | `gateway.py:251-285` (`verify`), `:309-312`, `:418-481` |
| TB6 → TB3 | In-process `api.Backend` calls | Route allow-list; project scope; issuer `device:<id>` | `gateway.py:418-481` (`_route`) |
| TB5/TB8 → TB12 | Same-user file writes | **None in code** (see G1) | — |
| TB4 → TB10 | Loopback HTTP; config file for Kilo | Loopback-prefix check; `enabled_providers` = one local provider | `localroute.py:70-80`, `:178-199` |

**The architectural fact that shapes this review.** The supervisor, principal, workers, API, gateway and desktop are
all the same Windows user. The principal gets the state directory as a working directory (D19, `orch.py:1734-1738`),
and workers are told where it is (`ADCC_STATE_DIR`, `orch.py:924-926`). Several controls in section 4 are
"supervisor-enforced" in the sense that the supervisor checks them. They are only as strong as the state directory's
integrity against those same processes (G1).

---

## 2. Assets

| ID | Asset | Location (never read the secret values) | Protection today |
|---|---|---|---|
| A1 | Source code of managed projects; task branches and diffs | Repository; `<data root>/projects/<id>/worktrees/` | OS user ACL; API diff, tree and file endpoints are read-only through git (D41, D70) |
| A2 | Owner command authority (missions, approvals, stop, cancel) | Inbox table `commands` in `<state>/dcc.sqlite3` | Bearer token (API), device HMAC (gateway), issuer binding (D49) |
| A3 | Provider credentials and subscription sessions (Claude OAuth, DeepSeek key) | Provider CLIs' own stores and the environment; **not** in NEXUS files | Names-only checks (`authroute.py`); never read or recorded |
| A4 | Billing and route integrity (no advisor, no Gateway or OpenRouter) | `runtime.auth_route`, `allowed_worker_providers`, `architect_advisor` in configuration | D14, D25, D62 gates (section 4.6) |
| A5 | Local API bearer token | `<data root>/api/endpoint.json` (plaintext, user profile) | Random 256-bit per instance (`api.py:722`); read only by the Rust core |
| A6 | Mobile device keys (server side) | `<data root>/remote/state.json`, `secret_dpapi` | DPAPI, user scope (`gateway.py:67-86`) |
| A7 | Mobile device keys (phone side) | IndexedDB, non-extractable `CryptoKey` | `storage.ts:53-56`, `:85-150` |
| A8 | Host identity private key (ES256) | `<data root>/host.json` `identity_key.private_dpapi` | DPAPI, user scope (`hostkey.py:122-142`) |
| A9 | Pairing secrets | Only SHA-256 stored, for 5 minutes, single use | `gateway.py:168-187`, `:220-229` |
| A10 | Owner and principal conversation text, raw transcripts | `event_content` table; `<state>/logs/` (protected) | Content separated from metadata (D20); privacy guard and prompt rule for logs |
| A11 | Integrity of state and evidence (registry, events, goal evidence, verification records) | `<state>/` | Single writer under `state.lock` (D35); **no integrity protection against same-user writers** |
| A12 | Workstation integrity (no elevation, no installs, no foreign process termination) | — | D1, D11, D33/D34; Kilo allow-list; lean-agent denies (D68) |
| A13 | Runtime code that the supervisor executes | `<data root>/runtime/<commit12>/` + `MANIFEST.json` | SHA-256 manifest verified at start; tests gate promotion (D16) |

---

## 3. Attack surface inventory

| # | Entry point | Who can reach it | Authentication / authorization | Input validation | Output trust handling | Rate / size limits | Tests |
|---|---|---|---|---|---|---|---|
| S1 | Local API `GET /v1/...` (`api.py:615-685`) | Any process on the machine that can open 127.0.0.1 (all local users) | Bearer token, constant-time compare (`api.py:556`); Host must be `127.0.0.1` or `localhost` (`:547-550`); Origin, if present, must be in the allow-list (`:551-554`) | Project `ID_RE` (`:49`, `:75-78`); task id regex (`:641`, `:649`); `limit` clamped; path and ref validators for tree and file (`:401-405`, `:382-399`) | Provider text only from explicit endpoints, marked `trust: untrusted` (`:340`, `:447`, `:497`, `:509`, `:518`); `nosniff`, `no-store` (`:537-538`) | None for requests or SSE streams; diff ≤ 400 kB, file ≤ 256 KiB, spec ≤ 200 kB, image ≤ 24 MB | `tests/test_api.py::test_authentication_host_and_origin_enforced`, `::test_projects_snapshot_and_read_only`, `::test_events_replay_and_content_isolation`, `::test_task_diff_and_spec_are_read_only_and_bounded`, `::test_task_tree_and_file_read_the_branch_through_git_and_refuse_escapes` |
| S2 | Local API `POST /v1/projects/{id}/commands` (`api.py:573-609`) | Same as S1 | Same guard; issuer fixed server-side to `desktop` (`api.py:276-278`) | Body 1..65536 bytes, read before any response (`:576-581`); `Content-Type: application/json`; `command_id` regex `[A-Za-z0-9_.:-]{8,80}` (`:281`); `commands.validate` (`commands.py:107-198`) | Returns 202 "accepted", never "executed" | Body ≤ 64 KiB; owner text ≤ 20,000 chars (`commands.py:15`) | `tests/test_api.py::test_commands_are_accepted_not_executed_and_idempotent`; `tests/test_authority_commands.py::test_command_lifecycle_idempotency_validation` |
| S3 | Tauri IPC: `api_get`, `api_post_command`, `dcc_control`, `dcc_project`, `api_subscribe`, `api_unsubscribe` (`main.rs:338`) | JavaScript running in the main webview | None beyond being in the webview; CSP restricts script sources (`tauri.conf.json`) | `valid_path` (`main.rs:48-54`, blocks `/stream`, `..`, `//`); `valid_project` (`:56-61`); `valid_repo_path` / `valid_model` (`:155-166`); `--opt=value` form for onboarding arguments (`:189-222`); fixed action lists (`:124-143`, `:190-230`) | The token stays in Rust; JS receives JSON text only | Body ≤ 65536 (`:84`); 15 s timeouts | `main.rs::tests::paths_are_restricted`, `::project_ids_are_restricted`, `::onboarding_arguments_are_restricted` (Rust; `cargo test`) |
| S4 | Gateway `POST /r/v1/pair` (`gateway.py:376-384`) | Anything that reaches the gateway port (loopback, or the network front when the owner configures one) | Possession of a valid, unexpired, single-use pairing secret (`:220-229`) | JSON; secret compared as SHA-256 with `compare_digest` | Returns a device key, a host proof and a host-key signature | None specific; body ≤ 64,000 bytes (`:366-368`, see G6) | `tests/test_gateway.py::test_pairing_is_single_use_confirmed_and_scoped`, `::test_host_identity_is_proven_at_pairing_and_every_response_is_signed` |
| S5 | Gateway signed routes `GET/POST /r/v1/...` (`gateway.py:385-481`) | Same as S4 | Remote access enabled (`:370-372`); device HMAC over method, path+query, timestamp, nonce and body SHA-256 (`:97-100`, `:251-267`); active status; project scope (`:440-441`); tier (`:466-473`); command-id prefix (`:474-477`) | `DEVICE_ID_RE`, nonce regex (`:253`); timestamp ±60 s (`:259-260`) | Responses signed with `X-Nexus-Response-Signature` (`:410-416`); errors before verification are unsigned | 120 requests/min per device, counted after a valid signature (`:276-280`); no limit before authentication | `tests/test_gateway.py::test_signature_replay_clock_and_host`, `::test_commands_are_tiered_scoped_and_issued_as_the_device`, `::test_rate_limit_is_429_not_a_revocation_and_the_device_recovers`, `::test_revocation_destroys_the_key_and_audit_has_no_secrets` |
| S6 | Gateway static app `GET /` and `/app/...` (`gateway.py:320-355`, `:362-365`) | Same as S4 (unauthenticated when enabled) | Remote access enabled | Path resolved and confined to `static_dir` (`:326-328`); suffix allow-list (`:314-316`) | CSP `default-src 'self'` ... `frame-ancestors 'none'` (`:317-318`); `nosniff`; `no-referrer` | — | `tests/test_gateway.py::test_static_app_is_served_with_csp_and_never_escapes_its_directory`, `::test_manifest_carries_a_per_host_install_identity` |
| S7 | `orch` CLI (`orch.py:2184-2333`), also via `dcc orch <id> ...` | **Any same-user process**, including the principal (its prompt names `ORCH`) and workers | None. `orch command` submits as issuer `cli` (`orch.py:2238-2251`) | `commands.validate`; `orch set` refuses running and plan-held tasks (`:2262-2266`) | — | — | `tests/test_supervisor.py::test_state_change_on_running_task_refused`; `tests/test_authority_commands.py::test_plan_mode_is_enforced_by_the_supervisor_until_the_owner_approves` |
| S8 | `dcc` CLI (`dcc.py:613-760`) | Any same-user process | `refuse_inside_worker` (`dcc.py:72-76`) for `project init`, `runtime snapshot/promote`, `supervisor start/stop`, `remote serve`; **not** for `remote enable/disable/pair/confirm/revoke` or `api serve` (`dcc.py:715-729`, G2) | Project id regex; `--host` regex (`:732`) | — | — | `tests/test_dcc.py::test_refuses_inside_managed_worker`, `::test_principal_role_refused_and_launcher_runs_promoted_runtime`, `tests/test_gateway.py::test_owner_cli_pairs_confirms_and_revokes` |
| S9 | State directory files: `config.json`, `PAUSE`, `STOP`, `CANCEL-*`, `CANCEL_PRINCIPAL`, `AUTH_HOLD`, `plan_holds.json`, `done/*.json`, `verify/*.json`, `native/*.json`, `kilo/*.json`, `dcc.sqlite3` | Any same-user process; the principal by design (`--add-dir <state>`, D19) | None (G1) | JSON parse; some fields re-validated at use (e.g. `verification_spec`, `orch.py:1266-1277`) | — | — | No adversarial test |
| S10 | Worker done file → `test.result` events (`orch.py:730-753`) | The worker | — | Fields copied as worker claims | Provenance `provider_reported`; the principal re-verifies (D8, D41) | — | `tests/test_authority_commands.py::test_worker_test_receipts_are_recorded_as_worker_claims` |
| S11 | Provider stream ingest (`normalize_kilo.py`, `normalize_claude.py`, `ingest.py`) | Provider output, which can carry prompt-injected content | — | Enum-like fields must be tokens, otherwise `<non-token len=N>` (D25, `normalize.py`) | Text stored apart from metadata (`event_content`) and returned as untrusted | — | `tests/test_ingest.py::test_malformed_unknown_faults_and_invalid_output_are_recorded`; `tests/test_store.py::test_content_kept_apart_and_only_returned_on_request`; `tests/test_normalize_*.py` |
| S12 | Local runtime HTTP responses (`localroute.listed_models`, `loaded_models`; `host.loopback_probe`) | Any process listening on those loopback ports | None (loopback trust) | `read(1_000_000)` / `read(65536)` bounds; fields coerced to strings | Version truncated to 40 chars (`host.py:141`) | 1.5–2 s timeouts | `tests/test_localroute.py::test_listed_models_reads_a_loopback_runtime`, `tests/test_host.py::test_loopback_probe_reads_a_local_runtime_and_refuses_anything_else` |
| S13 | Host discovery runs `<exe> --version` for every auto-selectable `.exe` found on PATH or by `%VAR%` pattern (`host.py:89-126`) | Triggered by the owner (`dcc host discover`, desktop "Rediscover" → `dcc_control host_discover`) | — | Script shims (`.cmd`, ...) never executed (`host.py:115-116`) | Output truncated to 200 chars | 30 s timeout per tool | `tests/test_host.py::test_discover_writes_a_profile_without_running_anything` (with probes off) |
| S14 | Native lane with `--cdp PORT` (`native.py:166-170`) | Any local process while a qualification run has a DevTools port open | None (the DevTools protocol has no auth) | — | — | — | Used by `docs/operations/probes/*_drive.mjs`; no security test |
| S15 | Data root files the desktop trusts: `api/endpoint.json`, `bin/launcher.json` (`main.rs:37-46`, `:116-120`) | Any same-user process | `endpoint.url` must start with `http://127.0.0.1:` (`main.rs:42`, G8) | serde JSON | — | — | None |

---

## 4. Key controls by area

### 4.1 Authentication and authorization

**Local API (D23, D36)**

| Control | Code | Test |
|---|---|---|
| Binds 127.0.0.1 only | `api.py:716-726` (`ApiServer.__init__`, `("127.0.0.1", port)`) | `tests/test_api.py::test_authentication_host_and_origin_enforced` |
| Random per-instance bearer token (`secrets.token_urlsafe(32)`), written to `endpoint.json`, deleted at shutdown | `api.py:722`, `:756-770` | same |
| Host header must be loopback, otherwise 421 (DNS rebinding) | `api.py:546-550` (`_guard`) | same |
| Origin allow-list (Tauri origins only, no wildcard); CORS preflight only for allowed origins | `api.py:50`, `:551-554`, `:561-571` | same |
| Constant-time token comparison | `api.py:556` | same |
| Only one writable route; PUT/PATCH/DELETE → 405 | `api.py:586-587`, `:610-613` | `tests/test_api.py::test_commands_are_accepted_not_executed_and_idempotent` |
| SQLite read-only (`mode=ro`, `PRAGMA query_only=ON`); inserts through `Store(migrate=False)` | `api.py:80-87`, `:269-274` | `tests/test_api.py::test_projects_snapshot_and_read_only` |
| Archived and unknown projects → 404 | `api.py:75-78`, `:114-115` | `tests/test_dcc.py::test_archive_keeps_files_and_authorized_roots_are_enforced` |

**Desktop shell (D23)**

| Control | Code | Test |
|---|---|---|
| Webview has only `core:default` (no shell, fs, http or opener plugins) | `apps/desktop/src-tauri/capabilities/default.json` | Inspection |
| CSP: `default-src 'self'; script-src 'self'; connect-src ipc: http://ipc.localhost; object-src 'none'; frame-ancestors 'none'` | `apps/desktop/src-tauri/tauri.conf.json` `app.security.csp` | Inspection |
| Token never leaves Rust; JS gets response text only | `main.rs:63-102` | Inspection |
| Path, project, repository-path and model validators; onboarding arguments as single `--opt=value` | `main.rs:48-61`, `:154-166`, `:189-222` | `main.rs::tests::*` (3 tests) |
| Lifecycle actions restricted to a fixed set run through the promoted launcher | `main.rs:111-152` | Inspection |

**Remote gateway (D52, D56, D59, D63)**

| Control | Code | Test |
|---|---|---|
| Off by default; `enabled: false` → 503 everywhere (kill switch) | `gateway.py:129-134`, `:362-372` | `tests/test_gateway.py::test_disabled_by_default_and_kill_switch` |
| Loopback bind; Host allow-list (`127.0.0.1`, `localhost`, plus validated `--host` names) → 421 | `gateway.py:496`, `:309-312`, `:359`; `dcc.py:732-734` | `::test_signature_replay_clock_and_host`, `::test_tailscale_serve_host_is_accepted_only_when_configured` |
| Pairing: 256-bit one-time secret, 5 min TTL, stored as SHA-256, single use (popped on redeem) | `gateway.py:38`, `:168-187`, `:220-229` | `::test_pairing_is_single_use_confirmed_and_scoped` |
| Device stays `pending` until the owner confirms the 6-digit code on the workstation CLI | `gateway.py:189-201`, `:263-264` | same; `::test_owner_cli_pairs_confirms_and_revokes` |
| 256-bit device key; stored DPAPI-protected (user scope, `CRYPTPROTECT_UI_FORBIDDEN`) | `gateway.py:67-86`, `:231-235` | `::test_dpapi_roundtrip` |
| Request HMAC-SHA256 over `METHOD\npath?query\nts\nnonce\nsha256(body)` | `gateway.py:97-100`, `:265-267` | `::test_signature_replay_clock_and_host`; `apps/desktop/src/mobile/client.test.ts` "signRequest — gateway.sign vectors" |
| Clock window ±60 s; single-use nonces (in memory, TTL 180 s); 120 req/min per device → 429 + `Retry-After` | `gateway.py:39-41`, `:259-280`, `:393-396` | `::test_signature_replay_clock_and_host`, `::test_rate_limit_is_429_not_a_revocation_and_the_device_recovers` |
| Refusals do not say which check failed (except `clock` and `rate`, D63) | `gateway.py:389-397` | same |
| Project scope per device | `gateway.py:419`, `:434`, `:440-441` | `::test_commands_are_tiered_scoped_and_issued_as_the_device` |
| Tiers: emergency (no friction), standard (needs `confirmed: true`, otherwise 428), restricted (403), unknown (400) | `gateway.py:44-54`, `:466-473` | same; `tests/test_goals.py::test_goals_read_endpoint_and_gateway_tiers` |
| Command id must start with `<device_id>-`; issuer set server-side to `device:<id>` | `gateway.py:474-479` | same |
| Revocation deletes the DPAPI key blob | `gateway.py:203-213` | `::test_revocation_destroys_the_key_and_audit_has_no_secrets` |
| Audit `remote/audit.jsonl`: no secrets, no message text | `gateway.py:153-157`, `:390`, `:404-405` | same |
| Host proof at pairing: `HMAC(pair_secret, "nexus-host-proof/1\nhost\ndevice")`; phone refuses to store without it | `gateway.py:103-107`, `:242`; `client.ts:242-248` | `::test_host_identity_is_proven_at_pairing_and_every_response_is_signed`; `client.test.ts` "refuses to store a pairing when the host cannot prove it issued the secret" |
| Signed responses: `HMAC(device key, "nexus-response/1\nhost\nnonce\nstatus\nsha256(body)")`; phone uses a 2xx body only if it verifies | `gateway.py:110-114`, `:410-416`; `client.ts:387-397` | same; `client.test.ts` "uses a response only when it is signed by the paired host for this request" |
| ES256 host identity key (Windows CNG), DPAPI at rest; pairing reply signs `nexus-host-key/1\nhost\ndevice\nproof\nkey_id`; phone pins the key, refuses a different one (`host_changed`) | `hostkey.py:122-171`; `gateway.py:243-249`; `client.ts:249-286` | `tests/test_gateway.py::test_host_identity_key_is_pinned_at_pairing_and_provable_on_demand`; `client.test.ts` "pins the host key and refuses a different one…", "verifies a host identity signature made by hostkey.py (Windows CNG) — cross-language vector" |
| On-demand key proof over a fresh nonce (`GET /r/v1/host` `key_check`) | `gateway.py:420-430`; `client.ts:342-353` | `client.test.ts` "verifyHostKey checks a fresh proof of the pinned key" |
| Phone key non-extractable (`extractable: false`, `["sign"]`), in IndexedDB; session-memory fallback | `storage.ts:53-56`, `:85-159` | `client.test.ts` "credential storage" (2 tests) |
| A transient 401 does not un-pair (confirmed with one fresh signed request) | `client.ts:446-458`, `:468-473` | `client.test.ts` "refusals that are not revocations (D63…)" (3 tests) |

### 4.2 Command provenance (D35, D36, D49)

| Control | Code | Test |
|---|---|---|
| Issuer allow-list `desktop`, `cli` or `device:<id>`; enforced on insert | `store.py:134`, `:380-381` | `tests/test_authority_commands.py::test_command_issuer_is_validated_bound_to_the_id_and_audited` |
| Issuer never taken from a request body (API: `desktop`; gateway: `device:<id>`; CLI: `cli`) | `api.py:276-278`, `:601`; `gateway.py:478-479`; `orch.py:2248` | same; `tests/test_gateway.py::test_commands_are_tiered_scoped_and_issued_as_the_device` |
| Same id + same payload + same issuer = idempotent duplicate; a different payload or issuer = conflict | `store.py:376-402` | same; `::test_command_lifecycle_idempotency_validation`; `::test_concurrent_submissions_are_each_executed_once` |
| Supervisor is the sole executor, under `state.lock`; `accepted → executing → succeeded/failed/rejected`; `executing` at start → `failed`, never re-run | `orch.py:966-984`, `:1440-1448` | `::test_interrupted_command_is_failed_not_reexecuted` |
| `command.state` events carry `issued_by` in the payload and as `actor_id` | `orch.py:1434-1437` | `::test_command_issuer_is_validated_bound_to_the_id_and_audited` |

**Caveat (G2):** `cli` is treated as the owner. Every same-user process can be `cli`, including the principal and workers.

### 4.3 Process ownership and termination (D1, D33, D34)

| Control | Code | Test |
|---|---|---|
| Worker created suspended, assigned to a Job Object, then resumed; ownership = the runner's job handle (immune to PID reuse) | `ownedjob.py:41-55` | `tests/test_locks.py::test_worker_cancel_terminates_only_the_owned_tree_and_preserves_work` |
| Termination only through `TerminateJobObject`, only when `owned`; unowned → recorded `unresolved`, never terminated | `ownedjob.py:66-70`; `orch.py:879-882` | same |
| Reasons: owner cancel flag, wall-clock `task_timeout_seconds`, stall = no log growth **and** < `stall_cpu_seconds` of job CPU | `orch.py:848-893` | `::test_stalled_worker_is_ended_but_busy_worker_is_not`, `::test_wall_clock_limit_ends_a_run` |
| `remote: unknown`: a local exit is not claimed to stop provider billing | `orch.py:889-891` | same |
| Worktrees, uncommitted files, logs and session ids untouched | `orch.py:1488-1493` (classification only) | `::test_worker_cancel_terminates_only_the_owned_tree_and_preserves_work` |
| Principal cancellation is in-band only (stream-json interrupt); nothing terminated | `orch.py:1794-1863` | `tests/test_locks.py::test_principal_in_band_cancel_records_each_state` |
| Verification commands run in an owned job with a timeout and cancel flag (D53 G2b) | `orch.py:1331-1376` | `tests/test_goals.py::test_verification_is_bounded_cancellable_and_reruns_when_the_base_moves` |
| Janitor and native lifecycle never terminate (graceful `WM_CLOSE` only) | `janitor.py`; `native.py:94-125` (`graceful_close`) | `tests/test_janitor.py::test_run_reports_once_and_never_terminates` |
| Repository grep: the only termination calls in `src/` are `job.terminate()` at `orch.py:883` and `orch.py:1367` | `grep -rn "TerminateProcess\|\.terminate()\|\.kill()" src` | — |

### 4.4 Worker isolation

| Control | Strength | Code | Test |
|---|---|---|---|
| One git worktree per task, outside the managed repository | Convention (cwd), not a sandbox | `orch.py:699-713` (`ensure_worktree`) | `tests/test_supervisor.py::test_dispatch_ready_task_into_own_worktree` |
| Write scopes (D25): overlapping scopes are **serialized at dispatch**; `..` and absolute paths rejected | Scheduling only; nothing checks the diff against the scope (G3) | `scope.py:58-151`; `orch.py:1529-1552` | `tests/test_scope.py` (20 tests); `tests/test_supervisor.py::test_write_scopes_serialize_overlap_without_deadlock` |
| Parent-session identity variables removed from every child (D13) | Implemented | `orch.py:673-684` (`PARENT_SESSION_VARS`, `child_env`) | `tests/test_orch_helpers.py::test_child_env_removes_every_parent_session_var` (+4) |
| No recursive orchestration: `dcc` refuses lifecycle actions when `ADCC_TASK_ID` or `ADCC_ROLE=principal` is set (D17, D21) | Implemented for the listed actions only (G2) | `dcc.py:72-76` | `tests/test_dcc.py::test_refuses_inside_managed_worker`, `::test_principal_role_refused_and_launcher_runs_promoted_runtime` |
| Privacy guard: Claude PreToolUse hook and Kilo plugin refuse protected paths, user-folder enumeration and unwrapped app commands; wrapped calls are sanitized | String-matching denylist; depends on the hook and plugin being installed in the user's tool settings (outside the repository) | `privacy/content_free.py:189-228` (`guard`), `:366-398` (`cmd_hook_claude`); `privacy/privacy_rules.py`; `templates/hooks/` | `tests/test_privacy.py` (10 tests) |
| Evidence that the Kilo guard plugin loaded during a run (`guard_loaded_advanced`) | Observational | `orch.py:902-903`, `:950-951` | `tests/test_supervisor.py::test_event_store_records_every_transition_and_run` (field recorded) |
| No `--auto` or `--pure` passed to Kilo, so the user's Kilo allow-list and global plugins apply | Implemented by omission | `orch.py:903-912` | Inspection |
| Auth route (D25): the principal's child environment is checked for credential *names*; after each run `apiKeySource` must be `none`; mismatch → `AUTH_HOLD` | Implemented (does **not** strip variables; it holds) | `authroute.py:81-171`; `orch.py:1714-1720`, `:1946-1966` | `tests/test_authroute.py` (16 tests); `tests/test_locks.py::test_api_key_in_environment_refuses_principal_launch`, `::test_principal_on_unexpected_billing_route_holds_further_activations`, `::test_principal_on_expected_subscription_route_is_not_held` |
| Out-of-band effort variable removed only when NEXUS applies a value (D46) | Implemented | `profiles.py:129-143` (`adjust_env`) | `tests/test_profiles.py::test_out_of_band_env_never_silently_outranks_an_applied_value` |

### 4.5 Billing guards (D14, D25, D62)

| Control | Code | Test |
|---|---|---|
| `architect_advisor` defaults to `None`; the flag is added only when set | `adcc_settings.py:45`; `orch.py:1730-1731` | Inspection (no test asserts the default) |
| Worker dispatch refused before launch when the model's provider is not in `auth_route.kilo.providers` (when configured; `project init` writes it) | `orch.py:803-809`; `dcc.py:279-280` | `tests/test_supervisor.py::test_auth_route_mismatch_refuses_dispatch_before_launch` |
| `set_model`: principal must be a Claude alias or `claude-*`; worker provider must be in `allowed_worker_providers` (default deepseek, ollama, lmstudio, llamacpp) | `orch.py:1084`, `:1097-1110`; `adcc_settings.py:60` | `tests/test_authority_commands.py::test_team_builder_models_stay_on_authorized_routes_and_capacity_is_bounded` |
| `set_model`, `set_capacity`, `approve`, `new_principal_session` and goal create/edit/cancel are restricted remotely | `gateway.py:48-49` | `tests/test_gateway.py::test_commands_are_tiered_scoped_and_issued_as_the_device` |
| Daily cap on headless principal activations (default 12) | `orch.py:1705-1710`; `adcc_settings.py:44` | `tests/test_locks.py::test_headless_architect_activation_with_stub` (activation path) |
| `--strict-mcp-config` written by `project init` (a headless run otherwise connects every MCP connector) | `dcc.py:276` | `tests/test_dcc.py::test_project_init_idempotent_and_conflicts` (config generation) |

### 4.6 Local inference safety (D61, D64, D65, D68)

| Control | Code | Test |
|---|---|---|
| Local endpoints must be loopback (prefix check; see G8) | `localroute.py:70-80` | `tests/test_localroute.py::test_model_ids_and_loopback_only_endpoints` |
| Route gate before dispatch: host policy allows local inference; concurrency cap (host `max_concurrent` overrides project); free RAM ≥ `local_min_free_ram_gb`; runtime answers and lists the model; LM Studio model already loaded unless `local_allow_load` | `localroute.py:119-154`; `orch.py:1556-1570` | `::test_gate_passes_cloud_and_a_ready_local_route_and_explains_every_wait`, `::test_lmstudio_model_must_be_loaded_unless_the_owner_allows_loading`, `::test_supervisor_waits_without_a_local_route_then_dispatches_with_the_owned_config`, `::test_d65_local_timeout_host_concurrency_and_model_states` |
| No cloud fallback: NEXUS-owned `KILO_CONFIG` with `enabled_providers: [<local provider>]`; written by the supervisor at dispatch, never taken from the task record | `localroute.py:178-213`; `orch.py:1568-1570`, `:920-921` | `::test_kilo_config_enables_only_the_local_provider` |
| Lean agent (opt-in, `local_lean_agent: false` by default): `"*": "deny"`, a tool allow-list, and the owner's install/elevation denies repeated in object form | `localroute.py:157-175`; `adcc_settings.py:68` | `::test_d68_lean_agent_keeps_the_owner_denies_and_allows_the_legitimate_path` |
| Discovery reads runtimes; no hardcoded model list; non-loopback probe URLs refused | `localmodels.py:185-204`; `host.py:129-150` | `::test_local_model_discovery_reads_runtimes_without_a_hardcoded_list`; `tests/test_host.py::test_loopback_probe_reads_a_local_runtime_and_refuses_anything_else` |

### 4.7 Native capture scoping (D58)

| Control | Code | Test |
|---|---|---|
| A window is capturable only if it is a visible top-level window of an allowed app class **and** belongs to the PID tree of a live instance from this project's native lane (pid + start time) | `capture.py:179-195` (`scoped_windows`); `orch.py:1015-1035` | `tests/test_visual.py::test_scope_rule_only_live_launched_instances_and_app_windows`, `::test_capture_refused_without_a_launched_instance_then_feedback_and_review` |
| Minimized and blank (locked or secure desktop) results refused; store bounded by `visual_max_mb` | `capture.py:198-272`, `:288-302`; `orch.py:1024-1025` | same |
| Annotations: kinds box, arrow, note; coordinates 0..1; text ≤ 1000 chars; ≤ 30 annotations | `commands.py:52-72` | `::test_annotation_contract_validation` |
| API serves only files recorded in the capture's metadata | `api.py:362-378` | `::test_visual_api_lists_and_serves_only_known_capture_files` |
| Visual commands are not remote-routable (absent from `TIERS` → 400) | `gateway.py:44-50`, `:466-469` | Inspection |

### 4.8 File and worktree inspection (D41, D70)

| Control | Code | Test |
|---|---|---|
| Content read from git objects (`ls-tree`, `cat-file`, `show <ref>:<path>`), never the filesystem | `api.py:407-451` | `tests/test_api.py::test_task_tree_and_file_read_the_branch_through_git_and_refuse_escapes` |
| Refs from the registry only; ref regex, no leading `-`, no `..` | `api.py:382-399`, `:462-464` | same; `::test_task_diff_and_spec_are_read_only_and_bounded` |
| Path regex; no `..` segment; no `:`; relative | `api.py:380`, `:401-405` | same (four escape attempts and a ref injection) |
| Bounds (file 256 KiB, tree 2000 entries, diff 400 kB); binary detection; `trust: untrusted` | `api.py:425-451`, `:493-497` | same |
| `git` runs with a 30 s timeout and `CREATE_NO_WINDOW` | `api.py:394-397`, `:466-469` | Inspection |

### 4.9 Plan-hold enforcement (D60, D66)

| Control | Code | Test |
|---|---|---|
| A `plan` owner message opens a hold | `orch.py:2081-2082`, `:2140-2144` | `tests/test_authority_commands.py::test_plan_mode_is_enforced_by_the_supervisor_until_the_owner_approves` |
| Tasks added while a hold is open are registered `HOLD` with `plan_hold` | `orch.py:2166-2181` (`add_task`) | same |
| `orch set <task> READY/CONTINUE` refused for plan-held tasks | `orch.py:2264-2266` | same |
| Only `approve {scope: "plan:<id>"}` releases exactly that plan's held tasks; unknown plan → rejected | `commands.py:296-299`; `orch.py:2147-2163` | same (legitimate path dispatches and completes) |
| `approve` restricted remotely | `gateway.py:48` | `tests/test_gateway.py::test_commands_are_tiered_scoped_and_issued_as_the_device` |

**Caveat (G2):** the `approve` executor does not check the issuer, and `orch command approve` is available to the principal as `cli`.

### 4.10 Goals and evidence (D53)

| Control | Code | Test |
|---|---|---|
| Completion only through the supervisor's evidence gate (no "complete" command) | `commands.py:32`; `orch.py:1379-1431` | `tests/test_goals.py::test_completion_requires_verified_merge_and_owner_review_and_reopens_when_stale` |
| Verification commands only by **name** from the owner's `goal_verifications` allow-list (argv list, no shell, timeout 1..14400 s) | `orch.py:1266-1277` | `::test_verification_runs_only_allow_listed_commands_and_passes_or_fails` |
| Satisfied only on exit 0 with an unchanged base head before, during and after the run | `orch.py:1289-1303` | `::test_verification_is_bounded_cancellable_and_reruns_when_the_base_moves` |
| Artifact criterion: committed on the base branch, optional SHA-256 | `orch.py:1236-1248` | `::test_artifact_criterion_requires_the_committed_file_and_hash` |
| Continuation off by default; cooldown, per-goal limit, no-progress limit | `adcc_settings.py:71-74`; `orch.py:1185-1233` | `::test_goal_continuation_is_off_by_default`, `::test_goal_continuation_wakes_the_principal_then_blocks_without_progress` |

### 4.11 Supply chain and runtime promotion (D16, D57/POL2)

| Control | Code / artifact | Test |
|---|---|---|
| Python runtime is standard library only | `pyproject.toml` (`dependencies = []`; `test = ["pytest>=8"]`) | Inspection |
| Snapshot = `git archive` of a **commit** (never the working tree), safe tar extraction (`filter="data"`), SHA-256 manifest | `dcc.py:328-347` | `tests/test_dcc.py::test_snapshot_immutable_verified_and_promoted` |
| Manifest verified at every `supervisor start` and promotion | `dcc.py:361-372`, `:430-440` | same; `::test_supervisor_lifecycle_from_snapshot` |
| Promotion runs the snapshot's own pytest with a scrubbed environment; a failure is recorded and refuses promotion; `--skip-tests REASON` is recorded | `dcc.py:380-418` | `::test_snapshot_immutable_verified_and_promoted` |
| Stable launcher `bin/dcc.py` always runs the promoted runtime | `dcc.py:410-427` | `::test_principal_role_refused_and_launcher_runs_promoted_runtime` |
| Frontend: `package-lock.json` and `Cargo.lock` committed; Rust deps `tauri 2`, `serde`, `serde_json`, `ureq` (no default features) | `apps/desktop/package.json`, `package-lock.json`, `src-tauri/Cargo.toml`, `Cargo.lock` | Inspection |
| Provenance entries for new dependencies (POL2) | `docs/product/PROVENANCE.md` | Inspection |

### 4.12 Data at rest

| Item | Protection | Code |
|---|---|---|
| Device keys (gateway) | DPAPI, current user, no extra entropy | `gateway.py:67-86` |
| Host identity private key | DPAPI, current user | `hostkey.py:136` |
| Pairing secrets | SHA-256 only, 5 min, single use | `gateway.py:180` |
| API token | **Plaintext** in `<data root>/api/endpoint.json`, default ACL of the user profile | `api.py:757-759` |
| Event store, registry, conversations | Plain SQLite and JSON under the user profile | `store.py` |
| Remote audit log | Plain append-only JSONL, no integrity chain | `gateway.py:153-157` |

### 4.13 Privacy and untrusted-text rendering

| Control | Code | Test |
|---|---|---|
| Raw transcripts (`<state>/logs/`) never exposed: the API serves only normalized events and `event_content` | `api.py:244-267`, `:511-518` | `tests/test_api.py::test_events_replay_and_content_isolation` |
| Conversation text returned inline only with `trust: untrusted` | `api.py:319-350` | `::test_conversation_includes_owner_and_principal_text_marked_untrusted` |
| Markdown: `react-markdown` + `rehype-sanitize` + `skipHtml`; links rendered as inert spans, images as `[image: alt]`, headings demoted | `apps/desktop/src/principal/markdown.tsx:75-100` | `apps/desktop/src/App.test.tsx` "renders untrusted markdown without HTML, scripts or live links" |
| No `dangerouslySetInnerHTML`, `innerHTML`, `eval` or `new Function` in non-test frontend code | `grep -rn` over `apps/desktop/src` (no hits) | `PlanHoldBanner.test.tsx`, `GoalInspector.test.tsx`, `GoalNotifications.test.tsx`, `HealthBar.test.tsx`, `connections/model.test.ts`, `goals/model.test.ts` ("untrusted … as text") |
| Request logging disabled (URLs may carry ids) | `api.py:529-530`; `gateway.py:294-295` | Inspection |

---

## 5. Known gaps and accepted risks

Each item is labelled **Defect** (code contradicts a stated control), **Gap** (a control is missing or weaker than the
design text), or **Accepted** (a documented residual risk). None of these were exercised adversarially in this
preparation. Every entry can be checked by reading the cited lines.

**G1 — The state directory is writable by the principal and workers. (Gap; highest impact)**

Several "supervisor-enforced" controls read their policy or evidence from `<state>/`:

- `config()` merges `<state>/config.json` over the installation defaults every tick (`orch.py:110-116`). That file
  can set `goal_verifications` (an argv allow-list the supervisor *executes*, `orch.py:1266-1277`, `:1350`),
  `architect_advisor` (D14), `auth_route` (D25), `allowed_worker_providers` (D62), `local_endpoints`,
  `architect_permission_mode`, `architect_extra_args` and `max_workers`.
- `AUTH_HOLD` is a plain file whose deletion re-enables activations (`orch.py:1701-1702`).
- `plan_holds.json` holds D66's open holds (`orch.py:2127-2137`).
- `verify/<criterion>.json` is the result record the evidence gate trusts (`orch.py:1289-1303`).
- `native/*.json` is the instance registry that capture scoping trusts (`capture.py:179-195`).
- `dcc.sqlite3` is the authoritative inbox and registry. A same-user writer can insert a row with any `issued_by`.

The headless principal is given `<state>` as a working directory (`--add-dir`, `orch.py:1734-1738`, D19). Workers
receive `ADCC_STATE_DIR` (`orch.py:924-926`). No Write/Edit hook protects these paths: the shipped hook matcher is
`Bash|PowerShell|Read|Grep|Glob` (`templates/hooks/claude_settings_hooks.example.json`). The privacy guard is about
confidentiality, not integrity. Against a prompt-injected or misbehaving principal, these controls are therefore
instruction-level. No test covers an adversarial principal.

**G2 — `cli` issuer and `dcc remote` are open to the principal and workers. (Defect against D49/D66 intent)**

- `orch command <kind>` submits as `cli` (`orch.py:2238-2251`). The `approve` executor does not check the issuer
  (`commands.py:296-300`). A principal can therefore release its own plan hold with
  `orch command approve --args '{"scope":"plan:<id>"}'`, and can issue `set_model`, `set_capacity`, `set_execution`
  or `resume`. D66 says "the principal cannot release held tasks". The test covers only `orch set`
  (`tests/test_authority_commands.py:334-335`).
- `dcc remote enable|disable|pair|confirm|revoke` do not call `refuse_inside_worker` (`dcc.py:715-729`). Only
  `remote serve` does (`dcc.py:731`). A principal or worker can therefore enable remote access, create a pairing,
  redeem it against a running gateway and confirm its own device. Its commands are then recorded as `device:<id>`,
  which defeats provenance.
- `dcc api serve` is not refused either (`dcc.py:748-752`).

**G3 — Write scopes are not enforced on what a worker writes. (Gap)**

D25 scopes only serialize dispatch (`orch.py:1529-1552`; `scope.py` docstring: "decide whether two tasks' declared
write scopes may overlap"). Nothing compares a worker's diff with its `write_scope`. Out-of-scope edits are caught
only by the principal's review.

**G4 — Workers have no OS sandbox. (Accepted / Gap)**

- Workers run as the owner's user with full filesystem and network access. The worktree is only the working
  directory.
- The opt-in lean agent sets `"external_directory": "allow"` (`localroute.py:175`).
- Bash denies are glob patterns (`localroute.py:165-166`). They are bypassable by spelling, so the real elevation
  control is that the account has no administrator rights (D11).
- The worker environment is the supervisor's environment minus parent-session variables (`orch.py:916-926`). Any
  credential in that environment is readable by worker tools.
- The worker prompt is passed as the last **command-line argument** (`orch.py:912`). Processes that can read command
  lines can see it, and it is subject to the 32,767-character limit. The principal prompt uses stdin (D13).

**G5 — Two provider allow-lists. (Gap)**

At dispatch, only `auth_route.kilo.providers` is checked, and only when configured (`orch.py:803-809`).
`allowed_worker_providers` is checked only by `set_model` (`orch.py:1104-1110`). A per-task `model` set by the
principal (`orch new --model`, or a hand-written `orch add` record, `make_task.py:70-71`, `orch.py:2252-2253`) passes
unchecked when `auth_route` is absent. That is the case for installations not created by `dcc project init`, and
for any project whose `<state>/config.json` overrides it (G1). `project init` writes only the initial worker model's
provider (`dcc.py:279-280`), so the two lists can disagree.

**G6 — Gateway robustness and design deltas against the threat model. (Defect + Gap)**

- *Defect:* `length = int(self.headers.get("Content-Length") or 0)` (`gateway.py:366`) is not guarded. A
  non-numeric value raises, and a **negative** value passes the `> 64_000` check, so `self.rfile.read(negative)`
  reads to EOF without a bound. Both happen **before** authentication and before the enabled check
  (`gateway.py:366-372`). The local API handles this correctly (`api.py:576-581`).
- *Gap:* unauthenticated requests are not rate-limited. Each one costs a state-file read and possibly a DPAPI
  unprotect (`gateway.py:261-265`).
- *Gap:* the nonce cache is in memory (`gateway.py:126`). After a gateway restart, a captured request is replayable
  within the remaining clock window (≤ 60 s).
- *Gap:* the emergency tier is not exempt from the 120/min rate limit (`gateway.py:276-278`). Threat model §5
  requires an exemption.
- *Gap:* there are no expiring sessions. A device key stays valid until revocation, while threat model I3 asks for
  sessions of ≤ 15 min.
- *Gap:* the confirmation code is derived from the pairing secret (`gateway.py:174`, `:232`). Confirming it proves
  that *someone* redeemed the secret, not which device did. If the QR or link leaks, an attacker who redeems first
  gets the same code. The owner's defence is to notice that their own phone's redemption failed.
- *Accepted (D52):* device keys are symmetric HMAC, so whoever reads `state.json` as the user can unprotect them.
  Passkey step-up (R5) is not implemented, so the restricted tier is refused remotely.
- *Gap:* the audit log has no integrity protection (same-user writable).
- *Gap:* pairing confirmation exists only in the CLI (`dcc remote confirm`). There is no desktop UI for it.

**G7 — The phone can be un-paired by unsigned 401 responses. (Gap)**

`errorFor` treats a 401 as possible revocation, and `confirmRevoked` clears the credential when a second request
also gets 401 that is not `clock` (`client.ts:446-458`, `:468-473`). Neither 401 is signed. D59's statement "a
failed check never un-pairs the device" holds for 2xx responses only. An impostor at the same origin (which needs a
valid TLS certificate for that origin) can force re-pairing. The impact is availability only.

**G8 — Loopback URL validation by prefix. (Defect, low)**

- `localroute.base_url` accepts any URL that *starts with* `http://127.0.0.1:` (`localroute.py:78`). A value such as
  `http://127.0.0.1:1@remote.example/` passes the check, but URL parsers treat `127.0.0.1:1` as userinfo and send the
  request to `remote.example`. The value comes from `local_endpoints`, which is writable through `<state>/config.json`
  (G1), and it becomes the `baseURL` of the Kilo config (`localroute.py:193`). Code would then leave the machine
  while being labelled "local".
- The same pattern exists in the desktop: `main.rs:42` checks the `endpoint.json` URL by prefix.
- `host.loopback_probe` uses a strict regex instead (`host.py:131`).

**G9 — A verification run without job ownership can hang. (Defect, low)**

In `runverify`, a timeout or cancel calls `job.terminate()`, which is a no-op when the job is not owned, and then
`code = proc.wait()` with no timeout (`orch.py:1366-1368`). The timeout is therefore ineffective, and no
`unresolved` state is recorded. Contrast `monitor_owned_run` (`orch.py:879-882`).

**G10 — Local API hardening. (Gap / Accepted)**

- There is no request rate limit and no cap on concurrent SSE streams. Each stream is a polling thread
  (`api.py:687-713`).
- The token is plaintext in `endpoint.json`. Any same-user process can read it (threat model residual 1).
- Other Windows users on the same machine can reach the port, but the token protects it.
- `secrets.compare_digest` raises `TypeError` on a non-ASCII `Authorization` header (`api.py:556`). The connection is
  dropped. This is a robustness issue, not an authentication bypass.
- 409 responses echo exception text truncated to 300 characters (`api.py:290`, `:604-609`).

**G11 — The principal runs without process ownership. (Accepted / Gap)**

- The principal is not in a Job Object. Cancellation is in-band only (D27).
- It runs with `--permission-mode auto` by default (`adcc_settings.py:43`).
- Its privacy hook must be merged by hand into the user's Claude settings (`templates/hooks/`). Nothing in code checks
  that the hook is active for the Claude side. Kilo, by contrast, has the `guard_loaded_advanced` evidence.

**G12 — The privacy guard is a denylist. (Accepted)**

String and regex matching over tool arguments (`privacy/content_free.py:189-228`) can be bypassed by obfuscation.
The rule tells agents not to work around a refusal (AGENTS.md rule 3). The example hook matcher omits
Write/Edit/WebFetch/MCP tools.

**G13 — Host key creation is not atomic. (Defect, low)**

`hostkey.ensure` does a read-modify-write of `host.json` without a lock, using a fixed temporary file name
`host.tmp` (`hostkey.py:127-141`). `host.identity` also writes `host.json` (`host.py:40-45`, `:59-67`). Two first-time
pairings at the same moment could produce two keys, so one device would pin a key that is then overwritten and later
see `host_changed`.

**G14 — Test coverage limits. (Accepted)**

- All Python tests use stub workers, and there are no adversarial tests: OPERATIONAL_AUDIT A14 says "privacy guard
  unit tests; no injection/IPC tests".
- The mobile path is qualified on loopback only. No real phone over a private network has been tested
  (`docs/CURRENT_STATE.md:20`). P-256 verification in iOS WebKit has not been observed (D62 stage 2).
- DPAPI, CNG, Job Objects, `PrintWindow` and Toolhelp are Windows-only. A copied data root is useless elsewhere, which
  is intended.

**G15 — Policy deviations in the operational probes. (Defect, low)**

- `docs/operations/probes/mobile_gallery.py:78-83` ends its own Edge and gateway children with
  `Popen.terminate()/kill()`, not the D34 job mechanism that AGENTS.md rule 1 requires. Edge's child processes are
  not covered by that call.
- `docs/operations/probes/qualify_w3_capture.py:12` hardcodes an absolute path containing a user name, contrary to the
  D59 portability statement (probe code, not product code).

**G16 — DevTools ports during qualification. (Accepted)**

`native.py --cdp` (`native.py:166-170`) opens an unauthenticated WebView2 DevTools port on loopback. While it is open,
any local process can script the webview and therefore call every Tauri IPC command, including `api_post_command`.

**G17 — Host discovery executes discovered programs. (Gap, low)**

`host.version` runs `<path> --version` for every auto-selectable `.exe` (`host.py:114-126`). The candidates come from
PATH and `%VAR%`-relative glob patterns (`config/discovery.json`). A same-user process that plants an executable in a
discovered folder gets it executed when the owner clicks Rediscover.

**G18 — Native process trees use parent PIDs. (Gap, low)**

`native.descendants` (`native.py:73-82`) builds the capture PID tree from Toolhelp parent ids. Only the root instance
is checked for PID reuse (`capture.py:188`). The app-class filter limits the impact.

**G19 — No TODO markers. (Informational)**

`grep -rn "TODO|FIXME|XXX|HACK"` over `src/`, `privacy/`, `apps/desktop/src`, `apps/desktop/src-tauri/src` and
`docs/operations/probes` returns no hits. Open items are recorded in DECISIONS and CURRENT_STATE instead.

**G20 — Supply-chain residuals. (Accepted)**

- `package.json` uses caret ranges for some packages (`react`, `@tauri-apps/api`, all devDependencies). Reproducibility
  therefore relies on `package-lock.json` plus `npm ci`.
- `tauri = "2"` relies on `Cargo.lock`.
- `pytest>=8` is unpinned.
- No SBOM or `npm audit` / `cargo audit` result is recorded in the repository.

---

## 6. Reviewer checklist

Each probe can be run against a disposable data root (`DCC_DATA_ROOT=<tmp>`) with stub workers. The pytest fixtures
in `tests/conftest.py` build one. Expected results describe intended behaviour; known deviations are referenced.

**Authentication and authorization**

1. API without a token, with a wrong token, with `Host: evil.example`, with `Origin: http://evil.example`, with a
   non-ASCII `Authorization` header (expect 401/421/403; G10 for the last case).
2. DNS-rebinding simulation: `Host: localhost.evil.example` (expect 421).
3. Is any API route reachable without `_guard`? Read `do_GET`, `do_POST` and `do_OPTIONS` (`api.py:561-685`).
   `do_OPTIONS` answers allowed origins without a token. Confirm it reveals nothing.
4. Tauri: from the webview devtools of a debug build, call `invoke("api_get", {path: "/v1/projects/x/stream"})`,
   `"/v1/%2e%2e/"`, and `"/v1/projects?x=../"`. Confirm the validators (`main.rs:48-54`) and that the Python side does
   not percent-decode path segments (`api.py:618-623`).
5. Gateway: replay one signed request (expect 401), resend after restarting the gateway within 60 s (G6), send
   `Content-Length: -1` and `Content-Length: abc` unauthenticated (G6), flood unauthenticated requests, flood an
   emergency command past 120/min (G6), call `/r/v1/projects/<other>/snapshot` (expect 403), send a restricted kind
   (expect 403), send a standard kind without `confirmed` (expect 428), send a command id without the device prefix
   (expect 400).
6. Pairing: redeem the same secret twice; redeem after 5 minutes; confirm with a wrong code; evaluate the SAS
   derivation (G6).
7. Mobile client: forge two unsigned 401s from a fake host at the same origin (G7); serve a different host key
   (`host_changed`); tamper with a response body (expect `host_mismatch`).

**Provenance and authority**

8. As a process with `ADCC_ROLE=principal`, run `dcc orch <id> command approve --args '{"scope":"plan:<id>"}'`
   during an open plan hold (expected by D66: refused; actual: G2).
9. As a process with `ADCC_TASK_ID` set, run `dcc remote enable` and `dcc remote pair --name x --project <id>` (G2).
10. Insert a row into `commands` with `issued_by='desktop'` directly in `dcc.sqlite3` and observe execution (G1).
11. Can any path set `issued_by` from request content? Trace `Backend.submit`, `gateway._route` and `orch command`.

**Process ownership**

12. Check that `OwnedJob.spawn` cannot leave a resumed worker outside the job without `owned=False` being recorded
    (`ownedjob.py:47-55`). What happens if `NtResumeProcess` fails? (Its return value is ignored.)
13. Can a worker escape the job? Inspect the job limits: no `JOB_OBJECT_LIMIT_BREAKAWAY_OK` is set, and no
    `KILL_ON_JOB_CLOSE`. The runner exiting leaves the workers running by design (D1).
14. Reproduce G9 with a verification argv whose job assignment fails.

**Worker isolation and billing**

15. As a worker, edit files outside `write_scope` and outside the worktree. Confirm that only review catches it (G3, G4).
16. Add a task with `model: "openrouter/x"` through `orch add` on a project without `auth_route` (G5).
17. Set `local_endpoints.ollama` to `http://127.0.0.1:1@example.invalid/` in `<state>/config.json` and run
    `localroute.base_url` (G8; do not let it reach the network).
18. Write `architect_advisor` or `goal_verifications` into `<state>/config.json` from a stub principal (G1).
    Recommendation to evaluate: move owner policy out of principal-writable paths, or protect it with a Write/Edit
    hook plus supervisor-side integrity checks.

**Data at rest and supply chain**

19. Confirm the ACLs on `%USERPROFILE%\.dcc\api\endpoint.json`, `remote\state.json` and `host.json`, and decide
    whether explicit owner-only ACLs are warranted.
20. Run `npm ci`, `npm audit` and `cargo audit` (needs network and an owner decision) and compare the results with
    `docs/product/PROVENANCE.md`.
21. Promotion: try to promote a snapshot whose manifest was edited after creation (expect refusal); check that
    `--skip-tests` is visible in `promotions.jsonl`.

**Rendering and privacy**

22. Feed principal text containing `<img onerror>`, `javascript:` links, a deeply nested list and a 10 MB table into
    `SafeMarkdown`. Check sanitization and DoS behaviour.
23. Confirm that no API route can return a line of `<state>/logs/*.jsonl` (search for `logs` in `api.py` and
    `gateway.py`). Do it without reading those files.

**Architecture questions for the reviewer**

24. Is "same Windows user for every component" acceptable for the intended deployment? If not, which boundary should
    become an OS boundary first: the worker sandbox, or principal versus state?
25. Should `approve` and other owner-only kinds require issuer `desktop` or `device:*` instead of `cli`, with a
    separate owner-only CLI credential?
26. Is HMAC device authentication plus TLS from the private-network front adequate for the R3 network phase, or
    should asymmetric device keys come before R3?

---

## 7. How to run the test suites and probes safely

**Python suite (about 1 minute; stub workers only; no network).**

```
python -m pytest
```

Gate any conclusion on pytest's own exit code, not on piped output (D28). The fixtures point
`worker_command`/`architect_command` at `tests/stubs/` and keep `auto_architect` off unless the stub architect is
configured (`tests/conftest.py:1-5`). Recorded counts per run are in `docs/operations/EVIDENCE.md`. Do not assume a
number this package did not measure (D8).

**Frontend suite (Vitest, jsdom).** Needs `node_modules` installed from the lockfile:

```
cd apps/desktop && npm ci && npm test
```

`npm ci` downloads packages, so it needs network and is subject to D33's npm rules. Mobile tests are in
`apps/desktop/src/mobile/*.test.ts[x]`; the cross-language crypto vectors are in `client.test.ts`.

**Rust unit tests.** These are the validators in `main.rs`:

```
cd apps/desktop/src-tauri && cargo test
```

This uses the GNU toolchain (D23). Build directories `cargo-target-nexus*` exist at the repository root.

**Runtime promotion gate (D16).** This reruns the snapshot's pytest and writes into the data root, so use a scratch
`DCC_DATA_ROOT`:

```
python src/command_center/dcc.py runtime snapshot
python src/command_center/dcc.py runtime promote <id>
```

**Operational probes (`docs/operations/probes/`).** These touch real components. Each one's header states its scope.
Run them only with the owner's agreement, against scratch projects, and never against real source material.

| Probe | What it touches | Safe-run notes |
|---|---|---|
| `qualify_mobile_gateway.py` | Loopback gateway against a real supervisor; enables remote access, then disables it again | Loopback only; check that `dcc remote status` shows disabled afterwards |
| `mobile_gallery.py` + `mobile_gallery_drive.mjs` | Headless Edge "phone", real pairing, then revoke and disable | Loopback; isolated Edge profile; see G15 on termination |
| `qualify_w3_capture.py`, `qualify_w3_ui.py` + `w3_ui_drive.mjs` | Native desktop build on the native lane with a DevTools port; visual capture commands | Opens a CDP port (G16); hardcoded repository path (G15) |
| `gallery_drive.mjs`, `g4_ui_drive.mjs`, `w5_ui_drive.mjs` | Read-only UI drives over CDP | Submit nothing |
| `approve_plan_drive.mjs`, `api_recovery_drive.mjs` | Send an approval or stop the API through its STOP file | Change state; use a scratch project |
| `kilo_timeout_probe.py` | Real Kilo against a loopback fake OpenAI server | No real provider is contacted, but a real Kilo binary runs |
| `kilo_acp_cancel_probe.py` | Real Kilo ACP; phase `cancel` sends one prompt | **Billed** on the configured provider; needs the owner's authorization |
| `qualify_local_worker.py`, `qualify_local_model.py`, `wait_and_qualify.py` | Real local runtime plus a real Kilo worker in a scratch project | Local only, but CPU/RAM-heavy; never cold-loads an owner model (D64) |

Throughout: never read `<state>/logs/`. Never run `privacy/kilo_session_purge.py --apply`. Record every run in
`docs/operations/EVIDENCE.md` with commit, session ids and results.
