# Final push — Tue 15 Dec 2026 evening → Wed 16 Dec morning

Owner's order (Tue 20:40 UTC): by morning the one-window product works end to end **in the installed app**, proven
the way the owner will use it, with an honest account of what is and is not ready. "Ready" stays the owner's decision
(CP11), and the CP9 trial (several days, real missions) cannot be replaced by one night.

Sources reconciled: READY_PLAN (R1–R16, CP list), APP_VISION_GAP (items 1–10 and addenda), the 14–15 Dec Handback,
DECISIONS D169–D188, the stall and harness lessons, the DeepSeek V4.1-Flash-1214 notes.

## Rules for tonight

- **Caps:** DeepSeek $15 (watchdog: pause at $15 spent or an estimated balance under $3); Claude reserve unchanged
  (90%). Workers: 2 while the owner is at the computer, 3 after (global, across projects).
- **Division of work:** design, protected wiring (orch, commands, store, api, gateway, src-tauri, security) and review
  stay with the canonical principal. DeepSeek workers get bigger, well-specified tasks (component, module and test
  packages) and run in parallel lanes; every task keeps the independent review, the merge gate and, for a safety
  path, a mutation. The task structure is kept as it is until it has been re-measured on 1214 (DS2, below).
- **Updates:** only in the owner's evening windows. Each update ends with its start check and a rollback proof.
- **Lessons applied:** one state-changing step per command, never chained update/rollback scripts, never truncated
  script output; every wait has a timeout and a heartbeat; nothing is called done before it has run in the installed
  app.

## What is in tonight (ordered)

| # | Item | Why it matters | Who | Proof |
|---|---|---|---|---|
| 1 | **Update window 1:** 0c4aecd (D183–D188) into the installed app; rollback and forward again; the three remaining Resume states | everything since 14 Dec reaches the app; R6 and the Resume states proven | principal + owner presses Resume | update status, start check, owner sees each state clear |
| 2 | **Console completion (item 3):** pause/resume the principal and stop the current activation from the Principal page; the live activity feed and image messages exist (D183, IA1) | the owner never needs Trae or the terminal | worker (controls UI) + principal (wiring) | installed app: message with an image, pause, resume, stop |
| 3 | **Process-aware stall detection (R11):** wire the stall policy and process activity (N63/N10) into the supervisor's stall check: a silent, idle worker is reported with its reason and a cancel recommendation; R11 becomes required | the third stall class; R11 has been an expected failure since 11 Dec | principal | R11 test passes; mutation |
| 4 | **Autopilot complete (item 6):** "budget spent" ends a run by mechanism (BG1 wired); the "While I'm working" switch (WS1 + a project worker cap as a runtime setting); the Handback report names the run (RP1) | Run until is real for every choice, not only time and "I'm back" | principal (wiring) | tests + mutations; installed app: switch on/off |
| 5 | **Ask the owner less (item 4):** questions classified (OQ1/WR1) and shown as "only you can decide" vs "the principal decides"; the principal is told to settle the rest itself | the owner sees only owner decisions | worker (UI) + principal | installed app shows the split |
| 6 | **CP13 automatic APK signing** (Mission 2 stage 0): NEXUS's trusted launcher code signs a passing build with the owner's debug key, refuses delivery without the owner's certificate, logs each signing; a worker cannot reach the keystore (test + mutation) | first real Autopilot mission can deliver an installable APK | principal (trusted code; never a worker) | signing log + certificate check; owner installs over the existing app |
| 7 | **Providers (item 7):** OpenRouter and Google AI Studio key slots in Settings (credential store, never shown), an isolated Kilo provider block per worker (never the owner's global Kilo), off by default: using either stays the owner's billing decision (D14) | model choice per role becomes real beyond DeepSeek | principal (credential + config wiring) + worker (Settings UI) | R22GO tests; key never appears; a route stays refused until the owner enables it |
| 8 | **DeepSeek 1214 follow-ups:** model version in receipts (a launcher probe records the model name DeepSeek returns; needs the key in NEXUS's store), off-peak pricing in cost estimates, image input through Kilo, the standard-task benchmark (DS2) | honest receipts and cost | worker (pricing, benchmark harness) + principal (probe) | receipts show the version; cost labelled peak/off-peak |
| 9 | **Lessons:** "Report a problem" in the app (friction log entry, CP9), agent meters on the run cards (tokens, cost, duration per worker) | the CP9 trial needs a friction channel | worker | installed app |
| 10 | **Guide and known limits** page in the app; **fresh backup bundle** next to BACKUP2 | the owner knows what is not ready | worker (page) + principal (bundle) | page present; bundle verified with `git bundle verify` |
| 11 | **Update window 2** (before the owner sleeps): everything above that has passed its gate | the night's proving runs on the installed app | principal + owner | start check, rollback proof |
| 12 | **Prove overnight in the installed app** (forwards and backwards, list below) and the **first real Autopilot run**: AndroidControl Mission 2 stage 1 (stutter diagnostics), if the owner approves stage 1 | R16 for real: a real project, real DeepSeek workers, the headless principal, unattended | Autopilot + principal watching | EVIDENCE entry with commits, sessions, cost, the Handback report |

### Proof list (installed app, after the final update)

- **Forwards:** first run; add a project; start a mission from NEXUS alone; watch it live; message the principal with
  an image; review; merge; push (the owner's push stays the owner's); an Autopilot run with chosen models; the
  Handback report.
- **Backwards:** Claude limit and resume (test park); network loss (simulated by a refused provider host; real sleep is
  dated, below); a killed supervisor and a killed app (keeper brings them back); each stall alert and each Resume
  state; update failure (a refused gate) and rollback; restore from the backup bundle (into a scratch folder); Pause
  all; budget exhaustion (a tiny budget on a test run); a dead credential and a missing file surfacing as alerts; a
  worker hold; every safety mutation still killed.

## Later (with reasons and dates)

| Item | Why later | Date |
|---|---|---|
| R14 real laptop sleep | needs the owner's laptop to sleep on battery mid-run; simulated tonight | with the owner, Wed 16 Dec evening |
| Independent verifier + planted-defect replays | costs Claude per replay; needs a design for the defect set; review findings (D169) exist | Thu 17 Dec |
| Phone route (same UI over Tailscale) | after the CP9 trial starts; the agents never run the tailscale CLI, so the owner sets it up | after CP9, about Mon 21 Dec |
| A non-Claude principal ("cheap Autopilot") | needs the provider slots (item 7) in use first | after "ready" |
| Mission 2 stages 2–5 | follow from stage 1's data; stage 5 needs the owner's yes on mic routing | from Thu 17 Dec |
| N2 Cargo at Low, installer, PORTABLE, Codex/Antigravity/local models | not needed for daily use | later list (READY_PLAN) |
| CP9 owner trial, CP11 "ready" | the owner's days and decision | from Wed 16 Dec; "ready" about Tue 22 Dec |

## What only the owner can do tonight

1. Watch update window 1 and press Resume for the three states (about 21:05 UTC).
2. Store the DeepSeek key in NEXUS (Connections → keys), so the launcher can check the balance and record the model
   version. Never in a chat.
3. Approve Mission 2 stage 1 as the night's first real Autopilot run (stage 0, signing, is NEXUS code and proceeds).
4. Update window 2 before sleeping.
5. Optionally: OpenRouter or Google keys in the same place (the routes stay off until enabled).
