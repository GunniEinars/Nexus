<!-- Owner mandate COST (G26 gate/promote/restart/push; READY_PLAN amendments A-G restated; per-mission cost measured without reading content, a CP item and an R2 criterion; harness check for an interactive-principal assumption), recorded verbatim from the principal session transcript (received 2026-12-09T18:27:43.370Z). Never edit. -->





<pasted_content id="db3f">
Status noted. Good catch on the surviving mutation. Proceed with the G26
gate → promote → restart → push.

READY_PLAN review: approved, with the amendments below. Record them in
READY_PLAN (implementation your call, per PRINCIPLE). The CP1 harness
already exists (957c748), so extend it with these.

DEFINITION OF DONE: AMENDMENTS
A. "No principal in the loop" means NO interactive Claude Code session is
   open. In every scenario I write missions in the app's Principal view,
   and NEXUS starts the headless principal itself. State this in §1, and
   have CP8 record that no interactive session was running.
B. New R13: parallel owner work. I commit to main myself while a mission
   runs. The conflict between nexus/integration and main is detected,
   shown in the app in plain words, and resolved (the principal updates
   the integration branch, or offers me the choice) before I approve.
   Never a silent overwrite of my work.
C. New R14: laptop sleep and network loss in the middle of a worker run.
   On wake or reconnect, work resumes or is cleanly parked with the
   reason shown; nothing is half-merged and no task is falsely reported
   done.
D. New R15: Claude usage limit reached for the headless principal. Handled
   like R5: a clear alert, nothing lost, nothing looping, and resume once
   the limit resets (automatic, or one action).
E. CP9 owner trial, made measurable: at least 5 real missions over at
   least 3 days, on at least 2 projects, at least one being work I'd
   otherwise do by hand.
Extend the existing CP1 harness with A, B, C and D (as strict expected
failures where they can't pass yet) and add them to CP8. Check whether
anything already in the harness assumes an interactive principal (A) and
correct it. Everything else in the plan is approved as written, including
Mission 1 running now.

PER-MISSION COST (critical path, before CP9)
Agreed it must be fixed, and right not to read raw transcripts. Goal:
per-mission cost, measured without reading any content. Your call how;
some starting points:
- DeepSeek balance read before and after a mission (exact when missions
  don't overlap); this also delivers N3 (balance in Connections).
- Content-free token counts from Kilo's structured events, extracted by
  the normalizer (numbers only, never message text).
- Claude: the headless principal's JSON usage/cost output, labelled
  "estimated by CLI", never shown as measured.
Show it per mission in the app, with each figure marked measured or
estimated. Add a CP item for it, and add it to R2's pass criteria.

SCHEDULING
F. CP4 (the built app with a shortcut, plus Update NEXUS) depends only on
   CP1, which is done. Move it ahead of CP2 so I can open NEXUS from a
   desktop and Start-menu shortcut as early as possible. Add a desktop
   shortcut too. Argue against it if it costs more than it gains.
G. Give me your estimated calendar dates (labelled estimates) for: the app
   on a shortcut, "ready" (CP11), and the mobile app on my real phone if
   it follows right after ready. Also tell me what form the mobile app
   takes today (native app, or a web app on the home screen) and how it
   gets onto my phone.
</pasted_content id="db3f">

