Delegated mission W5 (principal-authored by the NEXUS principal engineer; this is NOT an owner mandate — it implements owner mandates REC §6 / HOST and roadmap items W5 and UN6): the Connections workspace and the Team Builder in the desktop app.

Context: NEXUS desktop, `apps/desktop` (React 19 + TypeScript + Vite; tests `npx vitest run`, types `npx tsc --noEmit -p .`,
both from `apps/desktop`; `node_modules` is linked into every worktree, never run npm install). Read `AGENTS.md`,
`docs/design/SIGNAL_2.md`, and `docs/DECISIONS.md` D46, D50, D59, D61 and D62 first. TypeScript only: no Python,
no Rust, no new npm dependency.

## Fixed contract (already merged; do NOT change)

- **`Bridge.host()`** returns `HostInfo` (`identity`, `profile`, `stale_hint`; types in `api/types.ts`). `profile`
  may be null (not discovered yet) or stale (show `discovered_utc` relative time).
- **`Bridge.control("host_discover")`** re-runs read-only discovery and resolves with JSON text. Reload `host()`
  afterwards.
- **`Bridge.execution(projectId)`** (existing, D50) returns roles `principal`/`worker`, each with the configured
  model, effort options and current effort.
- **Commands** via the App's `submit(kind, args)`:
  - `set_model {role: "principal"|"worker", model}`: the server refuses unauthorized routes and says why; show its
    rejection text.
  - `set_capacity {max_workers? 1..16, local_max_workers? 0..4}`.
  - `set_execution {role, control: "reasoning_effort", value?}` (existing; no value = Model default).
- **Owner-approved defaults:** principal Opus native Medium, worker DeepSeek Flash native High. The UI never changes
  effort unless the owner explicitly picks a value, and never suggests "escalating" effort.
- **Untrusted text:** paths and versions from discovery are plain text only.

## Plan

Three worker tasks with these exact, non-overlapping write scopes.

### W5A (no dependencies) — connection and team model helpers

Scope: `apps/desktop/src/connections/model.ts`, `apps/desktop/src/connections/model.test.ts`.

Pure functions:
- `harnessRows(profile)`: one row per harness, with name, found or not, the selected path, version, whether an
  adapter exists ("NEXUS can drive it" vs "no adapter yet"), and shims flagged.
- `runtimeRows(profile)`: Ollama and LM Studio rows, with installed, service reachable or not, version and models
  listed.
- `hardwareSummary(profile)`: CPU, RAM total and free, and GPUs, with the gpu_note caveat kept.
- `validateModelId(role, model)`: the client-side mirror of the server rules. A principal model is a Claude alias
  (opus, sonnet, haiku) or `claude-*`. A worker model is `provider/model` with provider deepseek, ollama or
  lmstudio. Anything else gets an explanation that the server would refuse it as an unauthorized route.
- `staleness(discovered_utc, now)`.

Tests cover each function.

### W5B (depends on W5A) — Connections view

Scope: `apps/desktop/src/views/ConnectionsView.tsx`, `apps/desktop/src/views/ConnectionsView.css`,
`apps/desktop/src/views/ConnectionsView.test.tsx`.

- **"This computer" card:** host name, a short host id, hardware summary, and the data root.
- **Harnesses table:** Claude Code, Kilo, Codex, Gemini, opencode.
- **Local runtimes:** Ollama and LM Studio. Explain that NEXUS never starts them, and that a local worker waits until
  its runtime serves the model, with no cloud fallback.
- **Tools:** git.
- **"Rediscover" button:** `control("host_discover")`, then reload. Show a busy state and errors.
- **Empty state** when the profile is null: "This computer has not been discovered yet" plus the Rediscover button.
- Colours only from Signal 2 tokens (test V01 must pass).

### W5C (depends on W5A, W5B and G4C) — Team Builder and integration

Scope: `apps/desktop/src/views/TeamBuilder.tsx`, `apps/desktop/src/views/TeamBuilder.css`,
`apps/desktop/src/views/TeamBuilder.test.tsx`. In `apps/desktop/src/App.tsx`, ONLY:
- two SECTIONS entries, placed after "projects":
  - `{ id: "connections", label: "Connections", icon: <an existing lucide-react icon such as Plug>, group: "Workspace", subtitle: "Harnesses, local runtimes and this computer" }`
  - `{ id: "teambuilder", label: "Team Builder", icon: <e.g. UsersRound>, group: "Workspace", subtitle: "Models, effort and capacity per role" }`
- their two render lines:
  - `{section === "connections" && <ConnectionsView bridge={bridge} />}`
  - `{section === "teambuilder" && selected && <TeamBuilder bridge={bridge} projectId={selected} submit={submit} />}`

Nothing else in App.tsx.

- **TeamBuilder per project:**
  - **Principal card:** current model (from `execution`), a model field validated by `validateModelId`, and
    "Apply", which calls `set_model`. Effort select from the manifest options plus "Model default", which calls
    `set_execution`.
  - **Worker card:** the same, plus the local model hint ("dispatch waits for the local runtime; no cloud
    fallback").
  - **Capacity card:** max workers and local max workers, which call `set_capacity`.
  - Every submit shows "accepted by NEXUS — applies from the next activation / to newly dispatched tasks". After the
    command settles, re-read `execution` to show the new value.
  - A visible note shows the owner-approved defaults (Opus Medium, DeepSeek High). "Restore defaults" sets effort
    medium and high through `set_execution`, and only when the owner clicks it.
- **Tests:**
  - an invalid model is blocked client-side;
  - Apply submits `set_model` exactly once;
  - capacity submits `set_capacity`;
  - effort "Model default" submits `set_execution` without a value;
  - an untrusted path renders as text.

## Acceptance

- `npx tsc --noEmit -p .` is clean.
- `npx vitest run` passes fully on the integrated main, including V01.
- Each task is merged by the normal review lifecycle.
