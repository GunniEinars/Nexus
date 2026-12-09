<!-- Owner mandate READY (plan to a finished, usable product), recorded verbatim from the principal session transcript (received 2026-12-09T16:48:01.452Z, mid-turn). Never edit. -->



<pasted_content id="db3f">
OWNER REQUEST: PLAN TO A FINISHED, USABLE PRODUCT (2026-12-09)

Don't interrupt the current guards work. Finish and deploy that batch,
then do this before starting H1.3. Docs only; no freeze needed.

GOAL
I want NEXUS built, tried and tested end to end, so I can use it for real
projects (personal and work) from the app, without you as the
intermediary and without a terminal. Give me an honest status and a
concrete plan to get there. Per PRINCIPLE, design the route yourself; the
finish line below is fixed unless you argue a better one.

1. STATUS REFRESH (update STATUS_AUDIT as v2)
   What changed since the 2026-12-08 audit, with the same status classes
   and evidence rules (D8). Highlight anything that moved, anything
   newly found broken, and every item whose evidence is now stale.

2. DEFINITION OF DONE: "NEXUS ready for daily use"
   Propose it as a set of end-to-end acceptance scenarios that I perform
   myself, from the app alone. At minimum:
   a. Register a project from the app (an existing local repo, and a
      clone from a URL) and configure it: autonomy, worker tool,
      build/test commands, integration branch.
   b. Mission → plan → Low workers → principal review → my approval in
      the app → local merge to main → my Push button.
   c. A rejection/rework cycle: I reject with a note, and it gets fixed.
   d. Pause all autonomy, then resume.
   e. Out-of-credit: alert → top-up → resume.
   f. Update NEXUS from the app (snapshot → gate → promote → restart),
      no hand-typed ids.
   g. Reboot and sign-in: everything comes back on its own, no windows.
   h. Two project types: AndroidControl, plus one other (Python or web).
   i. A project with its own guards (Teikningayfirferð-style): its
      project-level guards apply and the protected roots are refused.
   Non-functional, in all scenarios: launched from a Start-menu app (not
   a dev build), no console windows, no terminal, no you, no
   hand-editing of files. Add anything I've missed.

3. REMAINING WORK TO THAT FINISH LINE
   Every item between today and the Definition of Done, each with:
   status today, estimated size (S/M/L, labelled as an estimate),
   dependencies, and who does it (you / DeepSeek workers / me). Mark the
   critical path. Use NEXUS to build NEXUS wherever possible (LEAD):
   delegate UI and non-protected work to workers, and keep protected
   modules, wiring and security for yourself.

4. HOW IT GETS PROVEN
   a. An automated end-to-end scenario test (stub providers) in the gate,
      covering 2a–2g, and in the mutation catalogue where it guards
      safety.
   b. A real-provider qualification run of the scenarios, recorded in
      EVIDENCE.
   c. My own trial: I run the scenarios on real projects for a few days
      and keep a friction log. You triage it into must-fix-before-ready
      and later.
   d. "Ready" is declared only when (a), (b) and the must-fix items from
      (c) are done. That's a decision entry, with STATUS_AUDIT updated.

5. EARLY USE (recommended by my advisor): once the guards are live,
   propose running AndroidControl Mission 1 now, with me directing
   through you, merging only into nexus/integration (never main, no
   push), so real use starts and shapes H1.3/H1.4. H1.6's from-the-app
   proof then uses a different small mission. Give me your view; don't
   start it until I say so.

6. SCOPE DISCIPLINE
   From here to "ready", no new side work unless it is a safety problem
   or blocks the critical path. Anything else goes on a "later" list.
   If you disagree with this plan's order or finish line, say so.

7. CHECK-INS
   After each milestone on the critical path, a short report: what's
   done, the evidence, test counts, which repo, and what's next. Keep
   LIVE_PLAN and CURRENT_STATE in step.

Deliver: STATUS_AUDIT v2, the Definition of Done, and the plan, as a
document (e.g. docs/plan/READY_PLAN.md), plus a 10-line summary in your
reply.
</pasted_content id="db3f">
