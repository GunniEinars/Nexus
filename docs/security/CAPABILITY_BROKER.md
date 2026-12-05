# Capability broker (track T2; owner mandates SEC §3–4 and ISO §4; D73)

**Status: prototype for workers (D76).** `broker.py` serves Low workers in mode1-preview with `status`, `report`, `heavy_acquire` and `heavy_release`, with caller authentication by job membership plus Low integrity; it is tested. Principal verbs are not implemented, and nothing here is security-qualified.

## Why it is needed

- In Mode 1, agents run at Low integrity, and supervisor data (`~\.dcc`: state, store, API token, key blobs, runtime
  snapshots) is labelled Medium no-write-up and no-read-up.
- Agents can then no longer:
  - write the store or `tasks.json`;
  - run `orch` CLI verbs that write state;
  - read the API token.
- They still need a few supervisor capabilities. The broker supplies them through a narrow, authenticated channel.
  It does not grant owner authority.

Mode 1 closes N1, N3 and N4 in the following way:

| Finding | Mode 0 (today) | Mode 1 with broker |
|---|---|---|
| N1: API token readable; API issuer is the constant `desktop` | Open | The token file is unreadable at Low. Only Medium (owner) processes can authenticate to the API, so `desktop` is then true |
| N3: issuer derived from the agent's environment | Open (cooperative) | The issuer comes from the broker connection: the caller's process must be in the agent's supervisor-owned Job Object. The environment is not consulted |
| N4: an agent can promote a runtime | Open (cooperative) | The runtime folder is no-write-up, so a Low process cannot create or promote snapshots |
| G1: agent edits supervisor state | Open | No-write-up on state; changes only through broker verbs |
| G2: agent pairs a device | Cooperative refusal | Remote state is no-read-up/no-write-up, and no broker verb exists for it |

## Channel

- **One named pipe per agent run**, created by the supervisor (Medium) with an explicit security descriptor:
  - DACL: the owner's SID only;
  - mandatory label Low with no policy flags (`S:(ML;;;;;LW)`), so Low clients can connect.
- The pipe name contains 128 random bits and reaches the agent in its environment (`ADCC_BROKER_PIPE`). The name
  is **not** the credential.
- **Caller authentication:** on each connection the broker takes the client process id
  (`GetNamedPipeClientProcessId`), opens that process, and requires `IsProcessInJob(process, agent_job)` for the Job
  Object of the run that owns this pipe.
  - Low processes of the same user can read each other's environment, so a secret passed in the environment would
    be stealable by another agent. Job membership is set by the supervisor and cannot be changed by the agent: a job
    process cannot leave its job or join another one.
  - The pipe also refuses clients whose integrity is above Low, so Medium processes use the normal owner paths.
- **Issuer:** derived from the pipe's run record, either `principal` or `worker:<task>`. It is never taken from the
  request.

## Verbs (closed set; schema-validated; no free-form execution)

| Verb | Principal | Worker | Supervisor action |
|---|---|---|---|
| `status` | yes | own task only | Read-only snapshot without secrets |
| `register_task` | yes | no | Validates the spec (id, write scope, depends, prompt text written by the supervisor into `<state>/prompts`). Held while a plan hold is open (D66) |
| `set_state` | yes, among the allowed transitions | no | Same rules as `orch set`, including the scope-violation and evidence gates. MERGED is not settable; integration uses `integrate` |
| `integrate` | yes | no | The supervisor fetches the task branch from the agent clone and merges it with hooks, fsmonitor, filters and LFS disabled (safe integration procedure). It reports the result. It runs **no** agent-provided command |
| `request_correction` | yes | no | Writes a continue prompt and requeues the task |
| `answer` / `ack` | yes | no | Marks owner messages answered and events acknowledged |
| `cancel_task` | yes | no | Owned-job termination (D34) |
| `report` | no | yes | A note attached to its own run. The supervisor still decides WORKER_DONE from the process exit and the done file in the agent clone |

**Never brokered:**
- the OWNER_ONLY kinds (approve, plan release, set_model, set_capacity, set_execution, goal decisions, new principal
  session);
- remote/device administration;
- runtime snapshot, promote and supervisor control;
- provider and auth-route settings;
- verification commands (only owner-configured `goal_verifications` run, and they run in Mode 1 at Low in a scratch
  clone);
- **any shell command, script or test run at Medium.**

## Limits

- Requests are at most 64 KB, rate-limited per pipe, and audited (verb, issuer, outcome) to the store.
- A pipe is closed when its run ends. Its name is never reused.
- The broker never follows paths supplied by agents into Medium locations. Prompts and notes are passed as content
  and written by the supervisor.

## Not covered (honest)

- A compromised principal can still:
  - register harmful tasks;
  - request bad corrections;
  - integrate bad code into the project branch.

  The owner's plan approval (D66), the write-scope check and review remain the controls for that. The broker
  ensures it cannot act **as the owner**. It does not ensure that its engineering is good.
- Network, localhost and unlabelled user files stay reachable at Low (D73).

## Mode 0

The broker can also run in Mode 0 for compatibility testing. Without Low integrity and labels it is cooperative, and
it is reported as such.
