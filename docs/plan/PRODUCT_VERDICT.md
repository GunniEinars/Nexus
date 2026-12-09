# Product verdict: does NEXUS deliver?

Owner mandate VERDICT (2026-12-09). Written by the canonical principal, NEXUS's lead engineer, at CP4's natural pause.
It is judged against the owner's vision, stated the same evening:

> Opus as an autonomous lead engineer, working for hours or all night until a goal is properly met, directing DeepSeek
> workers (and later other models), started and overseen from the app, never from an interactive Claude Code session.

Section 6 is a fresh reviewer's report, included unedited. That reviewer was asked to compare NEXUS with "one
interactive session", which is not the owner's vision; section 6 says where that changes its conclusions.
**Measured** marks numbers with a source; everything else is judgement.

## 1. Verdict

**Not yet.** NEXUS cannot today be trusted to run a goal overnight and have trustworthy work waiting in the morning.
- **What exists:**
  - the pieces of that loop: a headless principal started from the app, sandboxed parallel workers, reviewed
    merges onto an integration branch, and guarded goal continuation;
  - the safety needed to leave it alone: containment, protected locations, review and reruns at Low.
- **What is missing:**
  - the long-run reliability to survive a night: usage limits, stalls, sleep, network, budgets;
  - a morning view to approve, merge and push from;
  - any proof that it has ever done this on a real project.

**What changes my answer to yes:** R16 passing, meaning several unattended hours on a real project with no stall, no
loop and no terminal, and in the morning a review you can trust. Then it holds up across the CP9 trial.

## 2. The value test, for this vision

The honest alternative to NEXUS is **not** one Claude Code session for a small change. It is you keeping an
interactive Claude Code session alive for hours: re-prompting it, watching it, splitting work yourself, and stopping
when you go to bed.

| | NEXUS today | You driving Claude Code for hours | Verdict |
|---|---|---|---|
| **Code quality** | Workers write literal, competent code from tight specs. An independent principal review plus a Low-integrity rerun and mutation-tested gates catch real defects. **Measured:** rejection rates in EVIDENCE (R1 1/2, R2 1/2, R3 2/6, R6 0/4). Today 4 of 4 worker tasks were accepted, two with small fixes by me | One context writes and judges its own work | **NEXUS**, because of the independent review |
| **Speed, goal to merged** | Parallel workers, and work continues while you sleep, **when it runs**. Today each deploy also spends about 24 min of tests (gate, then promotion) | Limited to the hours you sit with it | **NEXUS wins by design, not yet in practice.** Nothing longer than 28 minutes of continuation has been qualified (EVIDENCE: 2026-12-06 17:49–18:17, synthetic project) |
| **Cost and usage** | Opus by design. **Measured:** workers cost cents (Mission 1 about $0.03, Kilo's estimate). Claude is about 95% of the estimated cost on earlier runs (EVIDENCE lines 41, 96: API-equivalent estimates on your subscription) | The same Opus usage, spent while you watch | **What matters is your subscription's usage limit, and nobody measures it.** Opus does all principal work, so a long run will hit the limit, and nothing handles that yet (R15) |
| **Your effort** | You set a goal and review in the morning, **by design**. Today I fill every gap by hand: 11 friction items in Mission 1 | Continuous attention | **NEXUS's whole point, not yet delivered** |
| **Bigger work** | Planning, splitting, write scopes, dependency order, parallel workers, durable missions, pause/resume; coherence comes from the principal's review | You split and hold the design in your head | **NEXUS**, shown in the R3/R5/R6 waves on NEXUS itself |
| **Confidence** | Workers at Low cannot touch your files, credentials, devices or other projects. Merges are reviewed and rerun. **Measured:** 56 mutation entries, all killed | You trust one session's self-report | **NEXUS**, clearly. This is what makes unattended work acceptable at all |

**Net.** For this vision NEXUS has the right architecture and its safety is the strongest part. What stops it is
long-run reliability and the closing of the loop, not the concept.

## 3. Can NEXUS today run a long goal autonomously and deliver trustworthy work by morning?

**No.** Exactly what stops it, in order of how surely it would break a night:

1. **The Claude usage limits (R15).** You are on Claude Pro: a 5-hour rolling window and a weekly cap, shared with your own chats. A long Opus run will reach them; that should be a normal state, but today nothing detects it,
   parks cleanly with a reason, or resumes when the window resets; the harness test is a strict expected failure.
   Nothing reduces usage either: Opus does every planning step, review and triage.
2. **Stalls (R11).** No liveness view, no stall detection, no automatic cancel. **Measured:** R4 lost about 2 h to a
   worker stuck in vitest watch mode, and Kilo's abort could not be delivered (EVIDENCE R4). F9: a worker's
   waiting is invisible.
3. **Sleep and network loss (R14).** The services survive standby (**measured**, the night of 2026-12-06/07), but
   task recovery mid-run has never been exercised; the harness test is a strict expected failure.
4. **Budgets that bind.** The DeepSeek prepaid balance is the only cap (D147: BILLMODES caps are not enforced on
   dispatch). The per-day principal activation cap (40) exists but has never been reached in a test. Claude usage is
   not measured, so it cannot bind.
5. **The goals engine and guarded continuation are stale.** They were qualified for 28 minutes on a synthetic project
   (2026-12-06). STATUS_AUDIT §C lists them for re-qualification since the runtime has changed a lot.
   **Measured:** in that run, a goal setting change only took effect after a supervisor restart.
6. **No morning view.** Nothing summarises what was done, the evidence, what was rejected or parked and why, or the
   cost; and approve, merge and Push (CP3) do not exist. Today I finish every mission by hand: identity rewrite,
   worker reports removed from your repository, MERGED set by hand.
7. **Real-project setup and parallel owner work.** Registration, the integration branch, build commands (CP2) and
   your own commits to `main` during a run (R13) are not handled in the app.
8. **Gaps I find only by accident.**
   - Today: the `orch sandbox` lane bypass (G26) and the APK signing mismatch.
   - The first real Update NEXUS (20:20 UTC) promoted the new runtime and then failed to build the app: `cargo` was not on the updater's own PATH. The status said so plainly and nothing else changed, but no test had caught it.
   - Both are fixed. But an unattended night needs NEXUS to surface such problems itself; they must not depend on
     my noticing them.

## 4. Weakest areas otherwise (developer experience, worker output, principal, codebase)

- **The app is a monitor more than a cockpit.**
  - Writing a mission and following progress work.
  - Reviewing and steering do not.
  - The Update panel sits in Settings.
  - Stale features are still shown although they need re-qualifying.
- **Waiting.** Every change pays about 24 minutes of tests. Mutation runs queued 20+ minutes behind `dcc-auto`'s own
  merge gates today.
- **Worker output** is good when the spec is tight, and literal when it is not. Today's one worker bug (C4A opening
  the app minimised) came from my spec.
- **The principal (me).**
  - My planning and review are thorough.
  - My mechanical slips today: shell escapes mangled text four times, a test control that did not work at first, a
    wrong line number, a commit made while mutation runs were queued.
  - The gates caught all of them, but each cost time.
- **The codebase.**
  - `orch.py` is a 4,000-line supervisor; `dcc.py` is about 2,000 lines.
  - Hundreds of D-number comments.
  - Two copies of the code (canonical and `dcc-auto`) that need sync merges.
  - The tests (about 1,990 pytest, 1,060 vitest) and the mutation catalogue are strong.
- **Paperwork.** It was far beyond what a one-person tool needs. You have now cut it: no verbatim mandate per
  message, and decisions only for real behaviour or safety changes.

## 5. Recommendations

Proposals for you to decide on, ranked by value against effort. They are not added to the plan.

| # | Proposal | Value | Effort |
|---|---|---|---|
| 1 | **Model mix per role** (your point 4): Opus for planning and hard reviews (rejections, security, design); Sonnet for routine reviews (tests pass, small diff, in scope); Haiku for triage (classifying events, deciding whether a continuation is worth an Opus activation) and tiny tasks. Configurable per project, with the routing visible in the morning report | Very high (usage limits) | S–M |
| 2 | **A morning report** as the app's home screen after a run: goal, tasks done, evidence, rejected and parked with reasons, usage and cost, then Approve, Merge, Push | Very high | M (with CP3) |
| 3 | **Usage-limit handling** like out-of-credit: detect, park, alert, resume at reset; plus a "reserve" so a run stops cleanly before the limit, not at it | Very high | S–M |
| 4 | **Stall detector:** last activity per worker and principal, automatic cancel and retry with the reason recorded | High | S |
| 5 | **A night budget** per goal: maximum principal activations, worker hours, DeepSeek spend; parks with a reason when reached | High | S |
| 6 | **Promotion reuses the passing gate** of the same commit, halving deploy time | High | S |
| 7 | **Hide stale features** until they are re-qualified | Medium | S |
| 8 | **Automatic `dcc-auto` sync** with canonical | Medium | S |
| 9 | **Split `orch.py`** behind the existing tests | Medium | M |
| 10 | **A fast path for small changes** (your call: later) | Medium | S |

## 6. Must-fix (added to READY_PLAN)

| | Gap | Why it is must-fix |
|---|---|---|
| MF1 | The thin slice: app → headless principal → workers → morning review → approve, merge, push, with no interactive session (CP2, CP3) | Without it every result needs the principal to finish it by hand |
| MF2 | Long-run reliability: stall detection (R11), Claude usage limits (R15), sleep and network (R14), budgets that bind, clean parking with reasons | Any one of these ends an unattended night silently |
| MF3 | Goals engine and guarded continuation re-qualified on a real project, ending in R16 | They are the mechanism of overnight autonomy and are stale |
| MF4 | Per-mission usage and cost, principal included (CP12) | On a subscription, usage limits are what a long run must manage |
| MF5 | Model mix per role (proposal 1), configurable per project | Without it Opus usage limits cap how long NEXUS can work |

MF5 is your point 4. I list it as must-fix because, for your vision, I cannot sign the statement in section 8 without
it.

## 7. Independent view

A fresh reviewer with no prior context, working read-only from the code, docs and evidence. Its report, unedited:

> # NEXUS independent review: value, robustness, recommendations
>
> ## Q2. The value test: NEXUS compared with one interactive Claude Code or Kilo session
>
> **Measured facts**
> - **AndroidControl Mission 1** (`docs/operations/FRICTION_LOG.md` lines 14–19; AndroidControl `nexus/integration`):
>   - M1-A (`d5f7e31`): +143/−45 lines, a pure-function extraction with 6 tests.
>   - M1-B (`e0efbdb`): +41/−3 lines, a timestamped file name with 3 tests, README and CHANGELOG.
>   - Worker time was 3.5 min and 17.5 min. The 17.5 min is unexplained (F9).
>   - Worker cost was $0.0305, estimated from Kilo's price table. Principal (Claude) usage was "not measured".
>   - The first dispatch was at 18:05:55Z and the last merge at 18:54Z, about 50 minutes of wall time. READY_PLAN §5 line 137 budgets "about a day of principal time".
>   - NEXUS could not carry the mission on its own; 11 friction items were logged (F1–F11). Among them:
>     - wrong commit identity, so the principal rebuilt the commits by hand with `git commit-tree`;
>     - a worker report committed into the owner's repository;
>     - no merge path;
>     - tasks registered and watched from the terminal;
>     - a dependency satisfied by hand.
>   - The headless principal was not used: the canonical interactive principal directed the mission (READY_PLAN line 128).
> - **Principal vs worker cost** (both are estimates; `docs/operations/EVIDENCE.md`):
>   - Toy run R1: Claude about 2.135 vs DeepSeek 0.014 (line 41).
>   - R3: Claude 5.16 vs DeepSeek 0.235 (lines 96–97).
>   - The principal is about 95% of spend.
> - **Rework caught by principal review** (EVIDENCE):
>   - R1: 1 of 2 tasks rejected (line 30).
>   - R2: 1 of 2 (line 70).
>   - R3: 2 of 6, found by the principal's adversarial probing (line 90).
>   - R5: Q3 rejected; the Team graph view was rejected after it had been merged (lines 167, 179).
>   - R6: 0 of 4, 13 minutes end to end on a synthetic units converter (lines 203–212).
>   - R4: lost about 2 h to a false `AUTH_HOLD` and another about 2 h to a worker leaving vitest in watch mode (lines 103–109).
>
> **Judgement**
> - **Quality: roughly even, and the principal's review is the real asset.** The worker code I read (`ReportFormat.kt`) is competent and literal. Its quality comes from tight specs plus the principal re-running tests and probing adversarially; the R1–R5 rejections are real defects caught. A disciplined single Claude Code session produces comparable code without a handoff.
> - **Speed: NEXUS loses on small work.** Mission 1 was about 190 changed lines. One interactive Claude Code session does that in roughly 10–20 minutes with no merge surgery. Parallelism only helps when a mission splits cleanly into independent modules (R6: 3 parallel tasks, then one dependent task, 13 min).
> - **Cost: the "cheap workers" pitch is mostly illusory today.** Workers cost cents; the Opus principal that writes specs, hidden acceptance files and reviews costs dollars per mission, which is about what it would cost Opus to write the small change itself. The savings appear only when worker output is large compared with the spec and review effort, and nothing measured shows that yet.
> - **Owner effort: higher today.** The owner still relies on the principal for merges, task registration and the APK handover (F3, F4, F11). Reviewing in the app ends at the diff; approve/merge (CP3) is NOT STARTED.
> - **Bigger work: this is where NEXUS could win.** It has enforced write scopes, dependency ordering, durable missions and pause/resume, and the R3/R5 autonomous waves show it working. Design coherence still depends on the principal doing its own integration commits (EVIDENCE 92, 111, 174).
> - **Confidence: better than a lone session in principle.** It has hidden acceptance files, independent re-runs, 55 catalogued mutations and Low-integrity containment. But every real run so far was re-verified by an interactive principal, so trust has not been shown without that babysitter.
>
> ## Q3. Does it work as built? Weakest areas first
>
> 1. **The core loop is not closed in the product.**
>    - **Measured:** READY_PLAN lines 57–58: CP2 (project setup) is PARTIAL/stale and CP3 (approve → merge → push) is NOT STARTED.
>    - **Measured:** the scenario harness has 5 required scenarios and 8 strict expected failures (`tests/test_ready_scenarios.py`, 8 `xfail(` markers).
>    - **Measured:** the one real-project mission needed the principal at every boundary (F1–F11).
>    - **Judgement:** today NEXUS works because the principal nurses it along.
> 2. **Process overhead far exceeds the product's maturity.**
>    - **Measured:** 731 commits since 2026-12-03, with 224 and 222 on 12-05 and 12-06.
>    - **Measured:** 154 decisions in a 3,877-line `DECISIONS.md`, 48 verbatim mandate files, and 81 research files.
>    - **Measured:** 221 markdown docs (about 3.3 MB), and 260 `D###` references inside `orch.py`.
>    - **Judgement:** this is the paperwork of a regulated multi-team organisation, applied to a one-person tool in its first week. Much of the principal's time goes into recording, not shipping. The owner cannot realistically read it, so it gives little real assurance to the person it is for.
> 3. **Code size and concentration.**
>    - **Measured:** 22.3k lines of Python in 71 modules, 18.3k lines of tests, and 40k lines of TypeScript.
>    - **Measured:** `orch.py` is 4,043 lines with 192 functions; `dcc.py` is 1,719 lines; `api.py` is 1,309 lines.
>    - **Measured:** `ConnectionsView.tsx` is 1,056 lines and `bridge.ts` 1,034 lines.
>    - **Judgement:** a 4k-line supervisor god-module is what I would be embarrassed to show another engineer. The frontend has wide surface area (Goals, Visual, TeamBuilder, mobile PWA, brand assets) ahead of the merge button the owner actually needs.
> 4. **Scope sprawl ahead of the critical path.**
>    - **Measured:** much of the evidence is stale and must be re-run before "ready" (STATUS_AUDIT §C): goals and modes, the capability broker, ACP, the visual checkpoint and Medium workers.
>    - **Measured:** a mobile PWA is tested only on loopback, and the Android signing pipeline (CP13) was added to the critical path (READY_PLAN 62, 116–122).
> 5. **Deploy friction.**
>    - **Measured:** every change goes commit → snapshot → promote (runs the full gate) → supervisor stop/start → API restart, or the API returns stale 404s (`CLAUDE.md`).
>    - **Measured:** gates are load-sensitive (G24, EVIDENCE 49–52, 138–143), and Rust tasks are refused at Low (STATUS_AUDIT 49).
> 6. **Observability gaps.**
>    - **Measured:** a worker's waiting time is invisible (F9).
>    - **Measured:** cost per mission is not aggregated (F5/CP12), and principal usage is not attributed at all.
>    - **Measured:** `orch status` did not show dependencies until R2.
> 7. **Fragile live integrations.**
>    - **Measured:** two incidents of about 2 h each in R4.
>    - **Measured:** Kilo abort could not be delivered (EVIDENCE 123–125).
>    - **Measured:** adb by full path ran at Low until D154, which is not yet deployed (STATUS_AUDIT 36).
>    - **Judgement:** security engineering is serious and above average: Low integrity, labels, mutation testing and honest vacuous-check findings. But it absorbs a disproportionate share of effort compared with the developer experience.
> 8. **Developer experience in the app.**
>    - **Measured:** a mission can be written in the Principal workspace and the principal answers in about 35 s (EVIDENCE 151–157). Pause, resume and cancel work from the desktop (EVIDENCE 158–163).
>    - **Judgement:** following progress is reasonable, but reviewing and steering (reject with a note, approve, merge) are not there, so the app is a monitor more than a cockpit.
>
> ## Q4. Recommendations, ranked by value to the owner vs effort
>
> 1. **Close the loop before anything else (CP3 alone, M).**
>    - Add diff → approve/reject with a note → merge into the integration branch → Push.
>    - Fix F1 (commit identity) and F2 (reports out of the owner's repository) as part of it.
>    - Stop CP13 signing, mobile, goals and visual work until one mission runs from the app with no principal in the loop.
> 2. **Make cost honest and visible now (S).**
>    - Show the principal's estimated cost from the CLI JSON next to the worker tokens on every mission.
>    - If the principal stays above 90% of spend, rethink the design:
>      - use a cheaper reviewer model (Sonnet) for routine reviews;
>      - keep Opus for planning and rejections;
>      - or let the principal write small tasks directly.
> 3. **Add a "direct mode" threshold (S).** Missions under roughly 200 lines or single-file go to a single agent, either the principal or one worker, with no spec or hidden-acceptance ceremony. Use fan-out only for splittable work. This removes the Mission-1 overhead pattern.
> 4. **Cut the paperwork by about 80% (S, high enjoyment value).**
>    - Replace verbatim mandate files and the register with one `OWNER_LOG.md`.
>    - Freeze `DECISIONS.md` into an archive and keep a 1-page "current rules" doc.
>    - Stop putting D-numbers in code comments.
>    - Keep EVIDENCE only for real-provider runs.
> 5. **Split `orch.py` (M).** Separate dispatch, review/merge, process lifecycle, state and events, behind the existing tests. Do the same for `dcc.py` command groups.
> 6. **One-click "apply my change" deploy (S–M).** Make the snapshot/promote/restart cycle a single command with an incremental gate (affected tests first). The R6 Update panel is a start.
> 7. **Show worker liveness (S).** Display lane waits, the last tool activity time and a stall detector (it would have caught R4's 2 h vitest watch). Auto-cancel on no output.
> 8. **Make the R13 conflict scenario a real merge strategy (M).** Rebase `nexus/integration` onto `main` before review, done automatically by trusted code.
> 9. **Defer (L, low current value):** the mobile PWA over Tailscale, Codex/Antigravity/local models, the inference guard, and the goals engine. Remove the stale features from the UI until they are re-qualified.
>
> ## Verdict
>
> **Not yet.** Today NEXUS is a well-secured, heavily documented orchestration engine that still needs its principal at every boundary. For small missions it is slower and no cheaper than one Claude Code session.
>
> What would change my answer is the CP9 trial: 5 real missions run from the app with no interactive session, merged without hand-fixing, with measured total cost (principal included) and owner time at or below doing the same work directly, and at least one mission large enough for parallel workers to win.

**Where it differs from this verdict:**
- **Framing.** It compared NEXUS with one Claude Code session for a small change, and concluded that NEXUS is slower
  and no cheaper. For your vision that comparison does not apply: NEXUS's value is the hours you are not there.
  Its measured facts stand.
- **Cost.** It treats the Claude figures as spend. They are API-equivalent estimates on your subscription; the limit
  is what binds. We agree the principal dominates.
- **"Defer the goals engine"** (its no. 9) is the opposite of what your vision needs: the goals engine is core for
  R16 (MF3).
- **"Direct mode" as a top priority** (its no. 3): you have placed the fast path for small changes on the later list.
- **Paperwork** (its no. 4): you have now cut it, largely as it proposed.
- **Agreed:**
  - not yet;
  - the loop must close first (its no. 1, my MF1);
  - cost visibility (MF4);
  - the stall detector (MF2);
  - splitting `orch.py`;
  - its proposal of Sonnet for routine reviews, which matches your model mix.

## 8. The lead engineer's statement (now part of CP11)

CP11 "ready" requires, alongside your decision, my signed statement: **"NEXUS delivers its value and I would choose
to use it for real projects."**

**Today I cannot sign it.** NEXUS has never run a goal unattended for hours on a real project (R16). A long run would
fail on the first usage limit, stall or network loss (MF2). And every result still needs me to finish it (MF1). I
expect to be able to sign once MF1–MF5 are done, R16 has passed on a real project, and the CP9 trial has measured
the result.
