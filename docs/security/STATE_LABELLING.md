# Supervisor-state labelling: migration and recovery procedure (owner mandate ISO §3; D75)

Implementation: `src/command_center/statelabels.py` and `dcc security labels plan|apply|verify|rollback`. Tests:
`tests/test_statelabels.py` (scratch data roots only).

## What is protected, and why only this

Files without a label already carry an implicit **Medium no-write-up** label, so Low-integrity processes cannot write
the data root today. What Mode 1 adds is **no-read-up** on secrets and authoritative state. Each of the following
gets the inheritable label `S:(ML;OICI;NWNR;;;ME)`:

| Path (relative to the data root) | Contents |
|---|---|
| `api/` | API bearer token (N1) |
| `remote/` | Gateway state, DPAPI device key blobs, nonces, audit (G2, N2) |
| `host.json` | Host identity, DPAPI host key blob |
| `config.json` | Global owner configuration |
| `slots/` | Cross-project worker slots |
| `projects/*/state/` | Store, tasks, state config, plan holds, `AUTH_HOLD`, prompts, runs, logs, missions, arch-logs |
| `projects/*/command_center.json` | Owner authority for each project (routes, profile, verification commands) |
| `state/`, `command_center.json` | The same, for a single-project root |

Not labelled:
- `runtime/` (code; unreadable is not needed, and it is already not writable from Low);
- `work/` and worktrees (source code);
- `bin/` and `models/`.

The Medium owner processes keep full access: supervisor, API, gateway, desktop, CLI and principal.

## Procedure

1. **plan** (read-only): lists the protected paths and their current labels.
2. **apply --yes**:
   - writes `<root>/.nexus-labels.json` with every previous label (the rollback source);
   - then labels each path;
   - a failure part-way restores the paths already done and removes the manifest;
   - refuses when a manifest already exists.
3. **verify**: a Low-integrity probe tries to read every protected path and one file inside each protected folder.
   It exits non-zero if anything is readable. Run it only after apply: before apply, the probe would really read the
   secrets.
4. **rollback --yes**: restores the recorded labels. A path that had no label gets an empty label, which is
   equivalent. Children inherit the change, and the manifest is removed.

## Verified on scratch roots (D26, both paths)

- Before apply a Low process reads every target. After apply, every target is denied (7+ checks).
- New files and `os.replace` results in a protected folder inherit the label.
- The Medium owner reads, writes and replaces as before.
- Unprotected areas stay unlabelled.
- mode1-preview on a labelled root:
  - the Low worker is denied reading `tasks.json` and `command_center.json`;
  - the supervisor dispatches, integrates and records normally.
- A Mode 0 supervisor on a labelled root is unaffected.
- After rollback, access is restored. A double apply and a rollback without a manifest are both refused.

## Live application

- Applied only after the scratch qualification above and a green full suite.
- Medium processes are not interrupted.
- Recovery: `dcc security labels rollback --yes`. If the manifest is lost, `lowil.clear_label` on each path in the
  table has the same effect.

## Guarantees and limits

- **Guarantee, against Low-integrity processes:** they can neither read nor write the protected paths.
- **No protection against Medium processes,** which covers every Mode 0 agent and the mode1-preview principal. N1
  remains open for them until the principal runs at Low or the principal's authority goes through the broker.
- In mode1-preview, Low workers lose direct access to the state-side CLI (`orch heavy`, done files in state), by
  design. The capability broker (T2) restores the needed verbs.
