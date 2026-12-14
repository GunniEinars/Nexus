# R05 — Is Team Builder honest?

**Scope.** The only Team Builder component is `apps/desktop/src/views/TeamBuilder.tsx`. Its commands go through
`bridge.command` (`apps/desktop/src/api/bridge.ts:402-409`) and `POST /commands`
(`src/command_center/api.py:758-779`) to `commands.validate/execute` (`src/command_center/commands.py:138-413`) and
then into `orch.py`. This note checks each control against that path.

**Labels.** **CHECKED** = read directly in the cited file in this session. **NOT CHECKED** = inferred from the code,
not observed at runtime. The audit was read-only: no provider, harness or worker was launched. The folder
`research-sources/` named by the task is not present in this checkout, so no external source was used.

**Verdict.** In the shipped default team (Claude principal, Kilo/DeepSeek worker) model, effort and both capacity
controls are wired end to end. The harness section is not: an offered radio is an enabled control that sends
nothing, and the same list is shown for both roles. The "Applied" outcome and "Restore defaults" wording overstate
what happened. For a non-default Antigravity role the model Apply is a front-end-only promise.

| Control | What it sends | Honoured at the next dispatch/activation? | What the owner would believe | Recommendation |
|---|---|---|---|---|
| Principal **model** + Apply (`TeamBuilder.tsx:491-495,616-624`) | `set_model {role:"principal", model}` | **CHECKED yes.** `commands.py:35,180-184` validates it; `orch.py:2575-2603` accepts only a Claude alias/`claude-*` id and writes `architect_model`; the next activation passes it as `--model` (`orch.py:3706`) and resumes the session (`orch.py:3722-3723`). | The principal's model changes at its next activation. | Keep. |
| Worker **model** + Apply (`TeamBuilder.tsx:491-495,616-624`) | `set_model {role:"worker", model}` | **CHECKED yes for new tasks.** `commands.py:35,180-184`; `orch.py:2580-2603` requires the provider in `allowed_worker_providers` and writes `model`; dispatch reads `t.get("model", cfg["model"])` (`orch.py:3394`) and freezes it on the task (`orch.py:3423-3424`), launch adds `-m <model>` (`orch.py:2170-2172`). A task carrying its own model is unchanged. | Newly dispatched tasks use it; running work keeps its model. | Keep. Caveat: the client provider list is hard-coded (`apps/desktop/src/connections/model.ts:70`) while the server's is owner-editable (`adcc_settings.py:67`); a non-default list can be blocked client-side. Feed the server list or add a note. |
| **Reasoning effort** + Set effort (`TeamBuilder.tsx:497-502,628-647`) | `set_execution {role, control:"reasoning_effort"}`; `value` omitted for Model default | **CHECKED yes.** `commands.py:33,173-179`; `commands.py:315-341` validates the token against the manifest, stores `execution.<role>`, and removes it for Model default. Worker: resolved into argv at dispatch (`profiles.py:153-167`, `orch.py:1166-1173`). Principal: applied at activation (`orch.py:1176-1180,3720-3723`). | Effort changes for new work; running work keeps the value it was dispatched with. | Keep. Provider-effective effort is not confirmed by either harness (`config/adapters/kilo.json:44-47`, `claude-code.json:19-20`); the view does not claim it. |
| Capacity **Max workers** + Apply (`TeamBuilder.tsx:464-489,733-750,772-776`) | `set_capacity {max_workers}` (only edited fields; the current value when untouched) | **CHECKED yes.** `commands.py:36,203-209`; `orch.py:2604-2610` writes the project config; the scheduler stops at `running >= cfg["max_workers"]` (`orch.py:3328`). Running work is not stopped. | The cap applies to new dispatch. | Keep. |
| Capacity **Local max workers** + Apply (`TeamBuilder.tsx:464-489,752-770`) | `set_capacity {local_max_workers}` | **CHECKED yes, within the host policy.** `orch.py:2604-2610`; `localroute.gate` reads `cfg.get("local_max_workers", 1)`, but a host `resources.local_inference.max_concurrent` overrides it (`localroute.py:132-140`); the gate runs before each local dispatch (`orch.py:3409-3418`). | Concurrent local workers are capped. | Keep; state the host-policy precedence in the hint, or hide the field when the host sets the cap. |
| **Restore defaults** (`TeamBuilder.tsx:165-168,509-523,781-802`) | Two `set_execution` commands: principal `medium`, worker `high`, only when each token is declared; no model or capacity change | **CHECKED yes, but with explicit tokens, not "Model default".** `commands.py:315-341`; both tokens are declared (`claude-code.json:11`, `kilo.json:20-38`). | Effort returns to the owner defaults; the dialog says models are unchanged (`TeamBuilder.tsx:793`). | Keep, but rename "Restore effort defaults". D47 defines the approved defaults as passing no flag (`docs/DECISIONS.md:594-599`). |
| **Harness radios** (`TeamBuilder.tsx:669-720`) | Nothing: `readOnly`, `onChange={() => undefined}` (`:694-695`). No `set_harness` exists in `CommandKind` (`api/types.ts:394-400`) or `KINDS` (`commands.py:19-71`). | **CHECKED: not wired.** There is no backend command to apply. | Clicking an offered radio (e.g. "Kilo for principal") switches that role's harness. | It does not: the radio is inert, the same list is rendered for both roles, and the card says switching is unsupported (`TeamBuilder.tsx:664-665,720`). Disable with a note (static status, not radios) or wire an owner-only `set_harness`; R8F asks for the same (`reports/R8F.md:60-64`). |
| **Antigravity-role model Apply** (`TeamBuilder.tsx:436-454`) | `set_model {role, model}` with a listed Antigravity model | **CHECKED in code:** `execute_team_command` still accepts only Claude ids for the principal (`orch.py:2575-2578`) and a `provider/model` from the worker allow-list (`orch.py:2580-2587`), so a Gemini id is rejected. **NOT CHECKED at runtime**; R8F says this path is fixture-only (`reports/R8F.md:71`). | An Antigravity role can use its listed Gemini model. | Disable with a note until `set_model` is harness-aware, or wire it. |

**Other controls.** Retry only re-reads (`TeamBuilder.tsx:420`); the worker datalist and qualification text
(`:594-614`) and the research paths (`:710-712`) are display only. The accepted-versus-outcome split is honest: the
accepted notice names the schedule, and the view follows the command record and shows the server's refusal verbatim
(`:317-377,537-546`).

**Wording.** A succeeded command prints "Applied" (`TeamBuilder.tsx:347-351`), which means stored, not in effect;
the schedule is in the earlier accepted notice (`:22-24`). Recommended text: "Saved — applies from the next
activation/dispatch".

**Bottom line.** Model (default team), effort and both capacities are applied. The harness radios are inert,
"Restore defaults" restores only effort with explicit tokens, and the Antigravity model path is refused by the
backend — the places where the screen can make the owner believe more than the system does.
