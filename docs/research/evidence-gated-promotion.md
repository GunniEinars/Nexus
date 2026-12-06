# Evidence-gated integration and promotion for NEXUS-managed development (APPR4 §6)

Research note by the NEXUS principal engineer, 2026-12-06. **Nothing here is implemented or authorized.** APPR4 §6:
"Investigate a controlled, evidence-gated integration and promotion architecture for future NEXUS-managed development.
Do not authorize unrestricted automatic deployment."

## Today (observed in missions R1–R4)

| Stage | Who | Automatic? | Gate |
|---|---|---|---|
| Worker implements on a task branch | DeepSeek worker (Low, restricted-workers) | yes | write scope, tests reported in the done file |
| Review and merge into the managed project's main (dcc-auto) | dcc-auto principal (Opus, Medium) | yes, inside the supervisor | principal review, safe integration (D73), the project's tests |
| Integration into canonical | principal engineer (this conversation) | **no** | diff review, reproduced pytest, vitest, tsc and cargo (D28) |
| Runtime snapshot and promotion | principal engineer | **no** | `dcc runtime promote` runs the snapshot's full pytest |
| Supervisor and API restart onto the runtime | principal engineer | **no** | work in flight checked; adoption makes a restart safe for workers |
| Desktop rebuild (vite, cargo release) and mobile bundle | principal engineer | **no** | build success; native gallery when visual |

The manual stages are why R1–R3 work reached canonical only while a conversation was active. Continuation itself
did not depend on it.

## Proposed architecture (staged, each stage separately authorizable)

1. **Integration candidate (automatic, no deployment).**
   - When a mission goal completes, the supervisor creates an *integration candidate*: a branch in canonical,
     `nexus/candidate/<goal>`, holding the merge of the managed project's main.
   - It is never merged into canonical `main` automatically.
   - Evidence is attached to the candidate as a signed-off record in the store:
     - the full pytest, vitest, tsc and cargo results, run at **Low** in a clean clone (D81);
     - a write-scope audit against the mission's declared scopes;
     - a protected-file diff report (`orch.py`, `commands.py`, `store.py`, `gateway.py`, `lowil.py` and the others in
       THREAT_MODEL §6a);
     - dependency-file changes (`package*.json`, `Cargo.*`, `pyproject.toml`), which **always** need the owner.
2. **Gate policy (data, owner-owned).**
   - A policy file states which candidates may be integrated without the principal engineer, for example
     "desktop-only changes, no protected files, no dependency changes, all suites green, at least two reviewer
     passes".
   - Anything touching security boundaries, protected files, dependencies, credentials, billing or profiles is
     always **owner or principal-engineer only**.
3. **Promotion (evidence-gated, never silent).**
   - Promotion of a runtime remains `dcc runtime promote` with its test gate.
   - An automatic promotion would additionally require:
     - an integrated candidate that passed stage 2;
     - a soak period with the candidate runtime on a **canary project** (for example `nexus-r6-units`) completing
       one bounded mission without supervisor errors;
     - a rollback point (the previous runtime stays installed; `dcc runtime promote <previous>` restores it).
4. **Restart policy.**
   - Supervisors restart onto a new runtime only between ticks with no dispatch in progress. Runner adoption (D86)
     makes this safe for workers.
   - The API restarts only when no remote session is active.
   - The desktop and mobile bundles are rebuilt but **never** replaced while the owner's app is running. The owner
     restarts the app.
5. **Audit and stop.**
   - Every automatic step emits a durable event with the evidence ids.
   - The owner's pause or emergency stop halts candidates and promotions as well as workers.
   - A failed soak automatically rolls back to the previous runtime and blocks further promotion until the owner
     acknowledges.

## What it would take

- Store schema additions (candidates, evidence records).
- A candidate builder in the supervisor (Medium, the principal-side broker verb), and a Low verification runner,
  which exists (`run_low`, D81).
- An owner-editable gate policy file, and desktop UI for candidates.
- Tests for each gate, including the legitimate path (D26).

## Risks and limits

- Automatic integration widens what a compromised or mistaken principal can push into canonical. Hence the hard
  exclusions in stage 2 and the separate owner approval for stages 3 and 4.
- Test green is not correctness: visual and native behaviour still needs the native galleries, which require the
  desktop lane.
- Recommendation: implement stage 1 (candidates with evidence, no deployment) first, as a principal-engineer
  package, and ask the owner before stages 2–4.
