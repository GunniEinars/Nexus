# Antigravity swarm/teamwork and the NEXUS gaps (R02)

Written 2026-12-11. Read-only research note: no code, no network, no live run.

Labels: **CHECKED** — I saw the cited text in that repository file in this session. **NOT CHECKED** — an inference, or an
external page I could not open.

## 1. Source limitation (read this first)

- **CHECKED** — `research-sources/antigravity/` is absent from this checkout. No file was staged there. The whole
  folder **needs a capture by the principal** (worktree listing and `Test-Path`).
- **NOT CHECKED** — No staged page exists, so I read no Antigravity HTML page and fetched none (no network). The
  Antigravity sentences below are second-hand from `docs/research/antigravity.md`; they are not verified here.

## 2. What is documented about Antigravity swarm/teamwork

Very little is recorded in our material.

- **NOT CHECKED** — `docs/research/antigravity.md:380` says "Antigravity has `/goal`, `/swarm`, `/teamwork` and SDK
  triggers, but any native 'complete' is a worker claim." [second-hand]
- **NOT CHECKED** — The same note calls the harness an "agent loop, tools, permissions, artifacts, subagents"
  (`docs/research/antigravity.md:73`). [second-hand]
- **NOT CHECKED** — The App is described only as a desktop "command center" for parallel local agents, Projects,
  scheduled tasks and a built-in browser (`docs/research/antigravity.md:78`). [second-hand]

No member limit, message rule, escalation path, worker board or live-agent view for `/swarm` or `/teamwork` is
recorded. I will not guess them. The staged pages are what would settle it; they are missing.

## 3. What NEXUS has today

- **One writer, done-file signalling.** `tasks.json` has one writer (`orch.py` under `state.lock`); workers signal
  completion only through the done file (`AGENTS.md:40`) and cannot start orchestration (D17,
  `docs/DECISIONS.md:170-175`). Completion is supervisor-decided from evidence, never a claim
  (`docs/DECISIONS.md:731-737`).
- **Test receipts are claims.** A done file may carry `tests`; the supervisor records them with provenance
  `provider_reported`, re-verified by the principal (`docs/DECISIONS.md:498-500`).
- **The receipt check is mechanical.** `receipt_check.py` reruns plain pytest claims, compares counts, flags a test
  that mocks the changed module, and flags a changed module that no supplied test imports
  (`src/command_center/receipt_check.py:1-14, 243-252`). Reruns go through the Low task sandbox
  (`src/command_center/receipt_cli.py:76-92`). It does not read code for meaning. [NOT CHECKED — inference: a test that
  imports the module but asserts nothing passes it.]
- **Questions.** "A worker that asks a question ends its run (`worker_stopped`); the architect answers via a continue
  prompt" (`docs/CURRENT_STATE.md:232`).
- **Live display is coarse and polled.** Team draws agent instances and relations from events
  (`apps/desktop/src/views/TeamView.tsx:1-3`). The liveness contract has `kind`, `state`, `reason`, `since_utc` and
  `resume_utc` (`apps/desktop/src/api/bridge.ts:97-103`); the panel polls it every 10 s and maps
  working/quiet/waiting_lane/parked_limit/stalled/ended (`apps/desktop/src/liveness/LivenessPanel.tsx:1-4, 13,
  34-43`). It is mounted at `apps/desktop/src/App.tsx:316`, next to the Run Inspector (`App.tsx:40`).

## 4. What NEXUS lacks (and how to build it)

These are our own gaps. Because the Antigravity capture is missing (§1), I do not claim any of them is an Antigravity
feature.

### 4.1 An independent, adversarial verifier after the receipt check

Gap: beyond the mechanical receipt check and the principal's review, nothing tries to show the change is wrong.
**NOT CHECKED — inference from §3.**

Sketch: a separate verifier task after `receipt_cli` and the gate, dispatched by the supervisor, never by a worker
(D17). It gets a fresh Low clone at the candidate commit (D81, `docs/DECISIONS.md:1585-1587`), spec, diff, receipt and
gate output, but not the author's reasoning, and is told to falsify the change: run tests, add negative tests in its
clone, inspect the diff. Low, no network, Job Object, timeout. Output: findings with `file:line` and severity, plus
"claims contradicted"; no approve or merge authority. The supervisor appends it to the principal prompt like
`review_findings` (`docs/DECISIONS.md:4175-4176`). "Claims contradicted" forces NEEDS_FIX; other findings must be
answered. One per task; a different model where configured; no effort, model or scope change. Treat its text as
untrusted data.

### 4.2 A worker board: questions between workers, and escalation

Gap: a worker can only stop and ask the architect (`docs/CURRENT_STATE.md:232`); peers cannot ask each other, and
nothing escalates on a deadline.

Sketch: a supervisor-owned append-only board (`<state>/board/<task>.jsonl` or a store table), written only by the
supervisor (single writer, `AGENTS.md:40`; D35 inbox, `docs/DECISIONS.md:408-416`). A worker cannot write it; it ends
with a structured `question` in its done file. The supervisor validates and appends it with author, task, time and
hash, then routes it as untrusted text in a principal activation or a peer's continue prompt
(`docs/DECISIONS.md:424`). An answerer returns a post; the supervisor appends it and resumes the asker with the
answer. Answers are advice, not scope: write scope, model and commands do not move. Unanswered after N ticks, or
tagged owner decision, it goes to `owner-decisions.md` and the existing panel (N44, `owner_questions.py:1-8`).
Length, depth and rate are capped; duplicates are dropped by hash; posts are data, never instructions.

### 4.3 Live agents: who is doing what, now

Gap: the liveness contract has only `state` and `reason`, polled every 10 s (`bridge.ts:97-103`;
`LivenessPanel.tsx:13`); no current step or tool, and no event push.

Sketch: the supervisor already normalizes provider events. Add `last_event_kind`, `last_tool`, `last_action_utc` and
the task title to the existing rows, and push them on the existing event stream (10 s poll as fallback). Show one line
per agent ("running pytest in tests/…") with plain labels and no raw run ids (`LivenessPanel.tsx:3`). Provider text is
untrusted and escaped; read-only; no new process or model call.

## 5. Open items

- Capture `research-sources/antigravity/` and re-run §2; the documented `/swarm` and `/teamwork` semantics remain
  unknown here.
- Decide whether the independent verifier may block (the sketch: only on "claims contradicted"), and who may answer a
  worker question: the principal only, or peer workers the supervisor names.
