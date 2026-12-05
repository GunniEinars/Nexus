# Team configurations: cloud-first, hybrid, local-first (LAI §10; D67)

NEXUS composes an engineering team from **roles**. Each role is a harness (the coding-agent program) driving a
model through a runtime (cloud provider or local inference server), with an execution profile (effort and other
controls) and a resource policy. No model brand is architectural. The qualified default stays as it is.

## Building blocks (existing)

| Block | Where | Notes |
|---|---|---|
| Harness adapters | `config/adapters/*.json` manifests + `profiles.py` (D46/D50) | Claude Code (principal), Kilo (worker); Codex/Antigravity drafts |
| Execution profiles | global → project → task layers; requested / applied / confirmed (D46) | effort is never translated or escalated |
| Model choice per role | `set_model` (D62): principal on Claude subscription routes; workers on `allowed_worker_providers` | adding a billed provider = the owner's authorization (D14) |
| Local runtimes | `localroute.py` (D61/D64/D65): `ollama/`, `lmstudio/`, `llamacpp/` | route check, owned Kilo config, no cloud fallback, discovered endpoints |
| Discovery + qualification | `localmodels.py` (D64/D65) | per host; keyed by model, quantization, runtime, harness, profile |
| Resource policy | `host.json resources` (D59/D65) | local concurrency per host, RAM/VRAM caps, local inference allowed |
| Independent review | the principal reviews worker diffs (D41); review notes (W1) | a local reviewer is a role, below |

## Presets

| Preset | Principal | Implementation workers | Review | When |
|---|---|---|---|---|
| **Cloud-first (default)** | Claude Code + Opus 5.5, Model default (Medium) | Kilo + DeepSeek Flash, Model default (High) | principal | every host; the default on this workstation |
| Cloud-first + light local | as above | DeepSeek workers + one qualified local worker for small tasks | principal | hosts where a small model is qualified |
| **Hybrid** | Claude Code + Opus | DeepSeek workers + powerful qualified local workers (`local_max_workers` > 1 by host policy) | principal + a qualified local independent reviewer | GPU hosts |
| **Local-first** | a qualified local principal (harness with principal capabilities + a qualified local model) | qualified local workers | qualified local reviewers | strong GPU hosts with an explicit local-only policy |

A preset is just a set of role settings applied through owner commands (set_model, set_execution, set_capacity,
host policy). It is never applied automatically and never changes effort, provider or billing silently.

## What a non-Claude principal requires (not yet implemented)

The principal role has duties beyond coding. A harness can take it only once these are established:

1. **Long-lived session with exact resume.** Claude Code `--resume` today. ACP `session/load` (D48) is the
   candidate for Kilo/opencode-class harnesses.
2. **In-band interruption.** Today stream-json interrupt (D27). ACP `session/cancel` is qualified for Kilo (D48).
3. **Tool access to the supervisor CLI** (`orch` commands: add tasks, review, merge) under the same permission
   model.
4. **Answering owner messages** in the principal workspace, normalised to the event contract (D44).
5. **A qualified model:** strong planning and review, not only coding.

Plan: U1 (ACP adapter) gives a harness-neutral principal adapter. Qualification is then a principal-level scratch
project: plan a mission, dispatch, review a diff, request a correction, merge. It is recorded per host like model
qualification.

## Local-only network policy (local-first preset)

- Workers and principal get only local providers (`enabled_providers` = the local provider; D61).
- No cloud credentials in the child environment (authroute already strips and flags credential variables, D25).
- `allowed_worker_providers` restricted to local providers for the project, and a principal adapter on a local
  model.
- A visible per-project badge "local-only". An unavailable local model shows its reason and never falls back
  (D61/D64).

## Not to be done

- Do not hardcode a model or brand as a requirement.
- Do not treat this workstation's limits as product limits (D65).
- Do not enable a billed route, advisor or escalation without the owner's authorization (D14, REC §2).
