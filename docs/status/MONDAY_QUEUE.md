QUEUED FOR MON 14 DEC, AFTER THE 09:00 UTC RESET. Do NOT act on any of
this now and do not go past the 99% stop. Save this message VERBATIM to
docs/status/MONDAY_QUEUE.md, commit it (local only), add a one-line
pointer to it in docs/status/HANDOFF_2026-12-11.md, and reply with just
"saved". On Monday, read that file first and work through it.

DECISIONS (record them in the plan and handoff):
- Order approved, with one change: OpenRouter and Gemini keys come
  alongside the Autopilot screen (item 6), since that's where I pick
  models.
- N72 scope approved (#48).
- Workers do NOT get REA. OpenBot is skipped.
- "While I'm working" defaults: propose exact numbers; my starting
  suggestion is at most 2 workers at once and about 10% of the weekly
  allowance held back for my own sessions.
- Providers: my personal Kilo (in Trae) already has DeepSeek, OpenRouter
  and Google (AI Studio, free tier, no Cloud billing) connected. NEXUS
  must NOT read, copy or import from that global Kilo config or its auth
  files (D151). NEXUS gets its own slots in Settings; I'll enter the
  keys there myself. Workers stay on those keys, never on Kilo Gateway
  unless I say so. Add to the plan: the Settings slots for OpenRouter and
  Google, how the isolated worker config uses them, and caps (OpenRouter
  prepaid credit; Google free tier plus what changes if I add billing).
- Verify Google's current terms on whether free-tier content is used to
  improve their products, and put the result in the plan. Until I add
  billing, Google is for AndroidControl only, never private or client
  code.

DO FIRST ON MONDAY (cheap, mostly DeepSeek):
1. With the principal on Opus, review R01 and R03 and update
   APP_VISION_GAP.md (Orca borrow list, ICM walk-test decision), marking
   what changed.
2. Check the two N39 gate failures (create_project existing-repository,
   proc_activity sleeping child) in isolation on main; report whether
   they are environmental or real, because the backup push is waiting on
   a green gate.
3. Report the AndroidControl APK signing status (automatic signing with
   my debug key?) and what the head-unit smoke test needs from me.
4. Test whether the headless principal accepts images, and add image
   attach to the console requirements.

MISSION 2 INPUT (AndroidControl; use it to propose the scope, don't
build before I approve):
- Spotify plays on my phone; Android Auto takes over and plays it from
  the phone through the head unit. The Bluetooth audio stutters. I don't
  yet know when it's worst (driving, parked, navigation, hotspot), so
  have the mission add light diagnostics that record the conditions when
  stutter happens (Wi-Fi/Bluetooth state, hotspot, what else is
  running), so we find the cause by measurement and not by guessing.
- The unit's built-in mic gives poor call quality: the other person
  can't hear me well. That's why I switch to the external mic at the
  back of the unit. The goal: calls should work well on the built-in
  mic, or switching to the external one should be easy and automatic
  during calls.
- Fixed: don't touch the H3 bubble, the mic switch or the Wi-Fi
  watchdog except where this mission requires it, and say so if it does.
  Workers can't test on the unit, so for each change say what I need to
  check on the head unit, and keep APK signing automatic if possible.
- Propose stages, what needs on-device testing, and a first small step.

STANDING (keep): record date/estimate changes as dated addenda, not
edits; ask me only what only I can do; no building before I approve
the order.

APPEND (owner, Fri 11 Dec 13:32):
OBSERVED 13:32 while the principal is parked until Mon 09:00 UTC (weekly
reserve, 98%): Mission Control shows no banner and says "Idle", "Everyone
is idle — ready for the next mission", with "Start a mission" fully
enabled. Nothing says the principal is parked or until when. A mission
sent now would sit unread. Add to the plan's silent-stall requirements
and acceptance tests: a parked principal is shown on Mission Control and
Principal as "Parked until <time> (reason)", the idle text must not say
"ready", and Start a mission / Autopilot either warns or queues
explicitly ("will start at <time>"). Also explain on Monday why R03 shows
HOLD again after its rerun handed back.
