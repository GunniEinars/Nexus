

## D59 — Workstation independence, network-provider independence, multi-host path (mandate HOST)

The owner develops and operates NEXUS on more than one Windows computer. The current one is organisation-managed.
NEXUS is therefore designed for any Windows computer. The managed workstation's limits are respected but never built
into the product.

1. **Portability audit (2026-12-05).**
   - No user name, organisation or absolute path in product code.
   - The data root is already `DCC_DATA_ROOT`, else `%USERPROFILE%\.dcc`, in both Python and Rust.
   - Gaps found: harness discovery was hardcoded to two editor-extension folders (Kilo) and one folder (Claude); local
     runtimes were not discovered at all; there was no host identity or resource profile.
2. **Data-driven discovery** (`config/discovery.json`, `host.py`).
   - Tools are found from `PATH` plus `%VAR%`-relative patterns expanded on the current computer. Covered:
     - Kilo in the VS Code, Insiders, Cursor, Windsurf, VSCodium and Trae extension folders;
     - Claude, Codex, Gemini, opencode, Ollama, LM Studio `lms` and git.
   - The owner's `<data root>/config.json` `"discovery"` entries are searched first.
   - Only real `.exe` files are auto-selected. Script shims are reported, never launched, because of `.cmd` argument
     quoting hazards.
   - `dcc project init` uses the same rules.
   - Shipped patterns must start with an environment variable (enforced by a test).
3. **Host identity.**
   - `<data root>/host.json` holds `host_id` (`h-` + 20 random hex, created once and never derived from the machine,
     user or hardware), an owner-editable display name and a resource policy (worker cap, local-inference RAM/VRAM
     caps, local inference allowed).
   - An invalid id stops with an error; it is never silently regenerated, because that would orphan every pairing.
   - `dcc host show|discover` writes `host-profile.json` (hardware, tools found, versions, loopback runtime status).
   - The probes are read-only: `--version`, and GET to loopback runtime endpoints only. A non-loopback URL is refused
     by code and by tests.
   - The API health check and the gateway pairing and projects responses carry `{host_id, name}`, so a device knows
     which host it paired with.
   - Host files are never synchronized (C12); a second computer creates its own.
4. **Network-provider independence.**
   - The gateway's contract with any network front is a loopback port plus an allow-list of Host names (D56).
   - Any front that terminates TLS on a private network and forwards to that port can be used, so the provider is a
     per-host configuration, not a dependency: Tailscale Serve (the first candidate, for personal non-commercial use
     subject to verified eligibility), or NetBird or WireGuard with a local reverse proxy (FOSS alternatives in
     network-options-comparison.md).
   - On the managed workstation: no networking software, firewall or VPN change, and no remote access without the
     owner's and the organisation's authorization.
   - Remote mobile qualification (R3–R5, B12) may run on the owner's personal computer. It no longer blocks other
     work. Local mobile development and loopback qualification continue here.
5. **Multi-host.** Designed now and implemented by roadmap priority. Stage 1 is shipped: host identity and its
   exposure to paired devices. The full design (identity keys and pinning, PWA origin strategy, host selection,
   per-host credentials and policies) follows the prior-art research in
   docs/research/mobile/multi-host-prior-art.md. These hard rules apply already:
   - each host authorizes its devices independently;
   - project, credential and source isolation per host;
   - no cross-host synchronization.

### D59 §5 — multi-host design (decided from docs/research/mobile/multi-host-prior-art.md)

- **One installed app per host origin.** The research's central finding: browser storage is per origin. Each host
  serves NEXUS Mobile at its own origin. The served manifest gets a per-host `id` (`/app/?host=<host_id>`) and the
  host's display name, so a phone can install the work host's app and the personal host's app side by side. Each
  app keeps its own non-extractable device key. A single "hub" origin is rejected: it would need CORS on every
  gateway, run into browser local-network permissions, and give one origin authority over every host's keys.
  Implemented.
- **Host identity, stage 1: proven possession.**
  - Pairing returns `host_id` plus `host_proof = HMAC(pairing secret, "nexus-host-proof/1
host
device")`. Only
    the host that displayed the one-time secret can compute it. Without a valid proof the phone stores nothing.
  - Every authenticated response carries `X-Nexus-Host` and
    `X-Nexus-Response-Signature = HMAC(device key, "nexus-response/1
host
request nonce
status
sha256(body)")`.
    The phone uses a successful response only if it verifies: the right host, signed for this request (no replayed
    answers), with an untouched body. A failed check never un-pairs the device, so an impostor cannot force
    re-pairing.
  - Pairings made before this change re-pair once.
  - Shared Python/TypeScript test vectors pin the byte format.
  - Implemented.
- **Stage 2 (planned).** A per-host asymmetric identity key (DPAPI-protected) whose hash is the host id, pinned by
  the phone, Syncthing/SSH style. A changed identity is a hard failure that requires re-pairing from that host's
  desktop. Open: P-256 vs Ed25519 (iOS support to verify on a real device).
- **Discovery stays manual** (QR code or typed address per host). Tailnet listing would need provider credentials
  and break provider independence; announcement leaks host ids.
- **Never crosses hosts:** device keys, pairing secrets, projects, source, conversations, provider credentials,
  model and resource configuration, audit logs, push subscriptions, command state. Hosts never talk to or vouch for
  each other. No relay, no account.
- **Open (owner, real devices):** whether a phone can reach the work and personal hosts at the same time over two
  different private networks; iOS behaviour when one host's app opens the other's link.

## D60 — G4: Chat, Plan and Goal modes; goal inspector; mobile goal controls; goal notifications

Mandates GOALS and DEC2 §4 ("evidence-backed Goals mode … genuinely operational").

- **Chat** sends `owner_message` with mode `message`: the principal answers directly.
- **Plan** sends `owner_message` with mode `plan` (new). The principal receives an explicit plan-only instruction:
  - it returns tasks with write scopes, dependencies, risks, verification and the goal criteria it would use;
  - it must not add, dispatch or modify tasks or change code.
  The owner approves with one action that sends a `mission` referencing the plan's message id.
  Honest limit: plan-only is an instruction to the principal. The supervisor does not block a principal that
  dispatches anyway. If that is ever observed it is a defect to report, and enforcing it (a supervisor-side hold on
  task additions during a plan activation) is the follow-up.
- **Goal**:
  - `goal_create` with evidence criteria (task_merged / artifact / verify_command / owner_review); completion stays
    with the supervisor's evidence gate (D53);
  - then a `mission` asking the principal to work toward the goal id;
  - continuation (G3) stays off unless the owner enables `goal_continuation`;
  - no effort, model, provider or spending change.
- **Contract (principal-owned):** `Goal`, `GoalCriterion`, `CriterionSpec`, `GoalsInfo`, `OwnerMessageMode`, the
  goal command kinds, and `Bridge.goals` (Tauri + Fake). Gateway tiers are unchanged: pause/resume/review are
  standard (confirmation required); create/edit/cancel are restricted (desktop only).
- **Delegated:** the mode switcher, goal inspector and notifications on the desktop; goal controls on mobile.

## D61 — Local-model workers (U2): verified local route, NEXUS-owned Kilo config, resource guard

Mandates DEC2 §2 and HOST ("local model qualification; LM Studio and Ollama integrations").

- **Worker model ids.** `ollama/<model>` or `lmstudio/<model>` (per project, or per task via `model`). The same Kilo
  harness, Job Object, normalizer and ACP cancel are used as for cloud workers.
- **No silent cloud fallback.**
  - At dispatch the supervisor writes `<state>/kilo/<provider>-<hash>.json`, which defines only that provider (loopback
    OpenAI-compatible base URL, the model with `tool_call` and `limit.context`/`limit.output`) and sets
    `enabled_providers` to it.
  - The worker gets the file as `KILO_CONFIG`. Verified on 2026-12-05 with `kilo debug config` (Kilo 7.8.40): the
    variable is honoured (`OPENCODE_CONFIG` is not), and the user's global Kilo configuration is untouched.
- **Route check before dispatch** (`localroute.gate`). The task waits in READY with a recorded reason
  (`local_route_wait`, task history) unless all of these hold:
  - local inference is allowed by the host policy (`host.json`, D59);
  - fewer than `local_max_workers` (default 1) local runs are active;
  - at least `local_min_free_ram_gb` (default 4) of RAM is free;
  - the runtime answers on loopback and lists the model.
  Endpoints must be loopback (code and tests). NEXUS never starts, pulls or installs anything here.
- **Context honesty.** `limit.context` (default 32768) is what Kilo is told. Ollama's served context is decided by
  the server (`OLLAMA_CONTEXT_LENGTH`; the default is 4k below 24 GiB VRAM), so it is recorded as configured, not
  confirmed. Running a real local qualification needs the server started with an adequate context.


## D62 — Team Builder (W5) and Connections (UN6): authorized-route model choice, capacity, host view

- **`set_model {role, model}`** (owner command; restricted remotely).
  - The principal stays on the Claude subscription route: Claude aliases or `claude-*` ids only (D25).
  - A worker model must use a provider in `allowed_worker_providers`, which defaults to deepseek, ollama and
    lmstudio. Local providers never bill. Adding a billed provider to that list is itself the owner's billing
    authorization (D14).
  - An existing effort override must stay valid for the new model; it is never translated (D46).
  - Effort is not changed, so the REC §2 defaults hold.
  - The new model applies to work dispatched from now on. A local worker model still waits for its verified route
    (D61).
- **`set_capacity {max_workers 1..16, local_max_workers 0..4}`** (restricted remotely).
- **`GET /v1/host`** returns identity plus the last discovered profile. The desktop's "Rediscover" runs
  `dcc host discover` through the launcher (Tauri `dcc_control host_discover`): read-only probes.
- **Contract (principal-owned):** `HostInfo`/`HostProfile`/`HostTool`, `Bridge.host`, `ControlAction`
  (+`host_discover`), and the `set_model`/`set_capacity` kinds.
- **Delegated:** the Connections and Team Builder views (mission W5).
- **Not in v1:**
  - editing the host resource policy from the UI (needs a host-level write path);
  - a usage view of tokens and cost, which waits until runs report tokens consistently.

### D59 §5 stage 2 — host identity key (implemented 2026-12-05)

- **Key.** Each host has an ES256 (P-256) identity key generated with Windows CNG through ctypes (`hostkey.py`; no
  new dependency, POL1/POL2). The private key blob is stored only DPAPI-protected (user scope) in `host.json`. The
  public key is published as a raw uncompressed point, with `key_id = "hk-" + sha256[:20]`. Signatures are IEEE P1363
  (r‖s), which is what WebCrypto verifies natively; there is no library on the phone either.
- **Pairing.** The reply adds `host_key` and `host_key_signature` over
  `nexus-host-key/1
host
device
host_proof
key_id`. This binds the key to the proof that this host issued the
  one-time secret. The phone verifies the key id and the signature, then pins the key.
- **Changed identity.** If a later pairing at the same origin presents a different key, the phone refuses it
  (`host_changed`) and stores nothing. Because the secret is single-use, the verified new pairing travels with the
  error and is saved only through an explicit "Forget the old host and use this one".
- **On demand.** `GET /r/v1/host` adds `key_check`, a signature over a fresh request nonce. The phone checks it on
  confirmation (`verifyHostKey`).
- **Tests.** Gateway 12 (legitimate verification, tampered message, foreign key, private material never sent) and
  mobile 95, including a cross-language vector: a CNG signature verified by WebCrypto.
- **Still open (real devices):** P-256 verify in iOS WebKit is a long-standing WebCrypto feature, but it has not yet
  been observed on the owner's phone.

## D63 — Answers to the dcc-auto principal's open engineering questions (owner-decisions #7, #8, #9)

Decided by the NEXUS principal under the owner's delegation of technical judgment (HOST mandate: "Exercise
independent technical judgment").

- **#7 — a phone must not drop its pairing over a refusal that is not a revocation.**
  - The transient-read cause was already fixed (D56: retries, fail closed).
  - Gateway: rate limiting now answers `429` with `Retry-After: 30`, and clock skew answers `401 {"error": "clock",
    "server_time_ms"}`. Device, signature and replay failures stay an undisclosed `401 not authorized`.
  - Client: `rate_limited` and `clock` keep the pairing. Any other 401 for an active device is confirmed with one
    fresh signed request, and the pairing is cleared only if that request is also refused for the credential.
  - Tests: gateway 13 (clock body, 429, the device stays active and recovers), mobile 98 (transient 401 kept, real
    revocation cleared, 429 and clock kept).
- **#8 — section shortcuts beyond nine.** Alt+1…9 stays for the first nine sections. Settings gets Ctrl+, (the
  common convention). The shortcut list shows only shortcuts that work. Implemented after W5C merges, because W5C
  edits App.tsx.
- **#9 — load-sensitive desktop tests.** Approved and done by the NEXUS principal (test-only): both tests have an
  explicit 30 s budget. One of them had slipped a failure into commit c1e0e89; fixed in 6bcacd5.

## D64 — Dynamic local model discovery and controlled qualification (owner mandate INK)

- **Discovery** (`localmodels.py`, part of `dcc host discover` and `GET /v1/host` as `local_models`). Every runtime is
  asked what it has on this computer; no model list is hardcoded.
  - LM Studio through `lms ls/ps --json`: architecture, parameters, quantization, size, vision, tool-use training,
    maximum context, loaded or not.
  - Ollama through its manifests and config on disk, or its API: family, size, quantization, and a `.Tools` template
    meaning it can tool-call. Embedding models are excluded.
  - Each record has a memory estimate (labelled as an estimate), `fits_now` against the RAM free now, and the
    host-specific qualification (`<data root>/models/qualifications.json`: qualified / not_qualified / untested,
    with evidence).
  - Future runtimes add one discoverer.
- **Owner protection.**
  - An LM Studio worker model must already be loaded. NEXUS never cold-loads a model on its own: LM Studio would load
    it on demand and could starve a model the owner is using (`local_allow_load` is an owner opt-in).
  - The LM Studio port is discovered with `lms server status --json`; the owner's server runs on 1235, not the
    default 1234.
  - The qualification harness refuses when any model is loaded by anyone else, the candidate included. It loads only
    when the model fits in free RAM, with a TTL so LM Studio unloads it itself if the probe dies. It aborts if another
    model appears mid-run, and it unloads or stops only what it loaded or started.
- **First harness run (found and fixed).** The owner had Inkling 2 Mini loaded and busy in Bionic (77k context). The
  harness accepted that load as usable. It sent nothing — its task waited because LM Studio was not on 1234 — and it
  was stopped at once. No process remained and nothing was loaded or unloaded by NEXUS. The rules above are the fix.
- **Qualification** (`docs/operations/probes/qualify_local_model.py <worker model>`), for any discovered model:
  1. a planted bug to investigate and fix, plus a function and a test; tests run and committed; handback;
  2. a supervisor correction (CONTINUE) leading to a second handback;
  3. cancellation of a running worker through the owned Job Object.
  Plus: the observed model is the local one, tool calls are recorded, only the local provider is enabled, and the
  tests pass when re-run independently. The result is recorded per host.
- **Selectable** in Team Builder through `set_model` with `lmstudio/<key>` or `ollama/<name>` (D62). A model is shown
  as recommended only once it is qualified on this host.
- **Inkling 2 Mini facts** (docs/research/local-models/inkling-2-mini.md, verified):
  - genuine Thinking Machines Lab repository, Apache 2.0;
  - 26.4B mixture-of-experts with 3.4B active; tool calling with a custom template (LM Studio ≥0.4.29 / Bionic 1.2.3
    parse it; the installed LM Studio app is 0.4.21);
  - vision through the mmproj file; reasoning effort none…max through a template variable;
  - up to 1M context; the local Q4_K_M sha256 matches Hugging Face; one shared file serves Bionic and LM Studio, so
    there is no duplicate download.
  - Qwen3 4B is recorded as not_qualified on this host (D61 evidence).

## D65 — Scalable local AI architecture (owner mandate LAI; supersedes INK's pending qualification)

**Committed product position:**
- Powerful local AI is a committed NEXUS capability.
- Local model performance on this workstation is not a release gate. This workstation stays cloud-first: the
  default Claude Code + Opus 5.5 Medium principal and Kilo + DeepSeek Flash High workers are unchanged.
- Stronger hosts may run hybrid or fully local teams.
- Hardware limits are host facts, never product restrictions.

**Inkling.**
- The owner deleted it as too resource-intensive for this workstation. It was never coding-qualified or failed.
- The watcher had already ended at 14:38: an `lms ps` call timed out during the LM Studio update. It never started a
  run. No process remains.
- Research and compatibility evidence are retained. It is not to be re-downloaded here.

**LM Studio verified (2026-12-05):**
- LM Studio 0.4.30 (≥ 0.4.29, the Inkling tool-call parser) and Bionic 1.2.5.
- Selected engine: llama.cpp CPU AVX2 2.86.0. CUDA and Vulkan llama.cpp engines are installed but unverified here
  (no NVIDIA GPU; Intel graphics only).
- Server on port 1235.

**Qwen3 4B root cause (LAI §8): infrastructure, not the model.**
- From the retained Ollama server log, not worker transcripts: Kilo's first request was 21,003 tokens (its system
  prompt plus tool schemas). The CPU prefilled about 8,192 tokens per 5 minutes (~27 tok/s).
- Every request ended at exactly 5 minutes (HTTP 500 at 5m0s). Each retry reused the cache and progressed further:
  8,192 → 13,312 → 17,408 → 20,480 tokens. The run's 25-minute limit ended before the first token was generated.
- Verified locally against a fake OpenAI-compatible server that delays its response: Kilo honours
  `provider.options.timeout` (4 s gave 13 retries and no reply; 30 s gave one request and the reply). So the 5
  minutes was the harness's request timeout.
- **Fix:** NEXUS-owned local Kilo configs set `options.timeout = local_request_timeout_ms` (default 60 min).
- Qwen3 4B is reclassified **resource_constrained** on this host (`untested_resource_limited`); its coding ability
  was never evaluated.

**Architecture:**
1. **Runtimes vs harnesses.**
   - Runtimes: LM Studio, Ollama, and direct llama.cpp (`llamacpp/<model>` provider; `llama-server` standalone or
     the build bundled with LM Studio or Ollama).
   - Bionic: only where an external agent-control interface exists; none is documented.
   - Harnesses are separate adapters (Kilo today). Lighter harnesses are a research item, because Kilo's 21k-token
     first prompt dominates CPU runs.
2. **Hardware discovery.** CPU identity and AVX/AVX2/AVX-512 features; RAM total and free; GPUs with 64-bit driver
   memory from the registry (integrated carve-out labelled as such); live NVIDIA memory and utilisation via
   `nvidia-smi` when present; inference backends each runtime has installed, labelled "installed, not verified"
   until a run on this host uses them.
3. **Host-specific concurrency.** `host.json resources.local_inference.max_concurrent` overrides the project's
   `local_max_workers`. The default of 1 is conservative for an unconfigured host, not a product limit.
4. **Model states and keyed qualification.**
   - Each discovered model carries state flags: installed, loaded, loadable, tool_compatible,
     resource_constrained, untested, untested_resource_limited, qualification_failed, qualified.
   - Qualification statuses: qualified, failed, resource_constrained, untested.
   - Records carry their context (quantization, runtime, harness and version, profile; the host is implicit). A
     result for another quantization does not apply.
   - A resource-constrained model is never globally rejected.
5. **Safety (D64) retained.** Explicit ownership, own instance identifier, no cold loads, discovered endpoints,
   cleanup, TTL, abort on owner activity, no cloud fallback, visible reasons. A waiting qualification never blocks
   other work: it is a separate probe, not supervisor state.

## D66 — Supervisor-enforced Plan approval (LAI LA12; completes D60)

D60's Plan mode was instruction-level only. It is now enforced by the supervisor:
- A `plan` owner message opens a **plan hold** (`<state>/plan_holds.json`, event `plan_hold_opened`).
- While any hold is open, every task added in a dispatchable state is registered **HOLD** with `plan_hold=<message
  id>`, so it cannot be dispatched. Work dispatched earlier is unaffected.
- The principal cannot release held tasks: `orch set <task> READY|CONTINUE` is refused for a plan-held task.
- **Only the owner's `approve {scope: "plan:<message id>"}`** closes the hold and returns exactly that plan's held
  tasks to READY (event `plan_hold_released`). An unknown plan is rejected.
- The desktop's "Approve plan" now sends that approval, then the mission that tells the principal to execute.
- `approve` stays restricted remotely, so a plan cannot be approved from a phone in v1.
- The owner can still change a single task with `set_task_state`, which is an explicit owner override.
- Tests:
  - the hold is applied;
  - the principal's release is refused;
  - a held task is not dispatched over three ticks;
  - an unknown approval is rejected;
  - the owner's approval releases exactly the held task, which then dispatches and completes (the legitimate path,
    D26).

## D67 — Team configurations: cloud-first (default), hybrid, local-first (LAI §10)

Recorded in docs/architecture/TEAM_CONFIGURATIONS.md.
- Teams are roles: harness + model + runtime + execution profile + resource policy. No brand is architectural.
- Presets (cloud-first default; cloud-first plus a light local worker; hybrid with powerful local workers and a local
  reviewer; local-first with a local-only network policy) are sets of owner commands. They are never applied
  automatically and never change effort, provider or billing silently.
- A non-Claude principal needs:
  - exact session resume;
  - in-band interruption;
  - supervisor CLI tool access;
  - owner-message answers normalised to the event contract;
  - a model qualified for planning and review.
  The ACP adapter (U1) is the path, followed by a principal-level qualification recorded per host.
- The default (Claude Code + Opus 5.5 Medium; Kilo + DeepSeek Flash High) is unchanged.
