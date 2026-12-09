<!-- Owner mandate RESUME (owner steps A-C; GUARDS additions 1-5; H1.2 decisions 6-9; order), recorded verbatim from the principal session transcript (received 2026-12-09T14:59:25.325Z). Never edit. -->



<pasted_content id="db3f">
Continue. Trae is restarted. Do the owner-side steps for me first:

OWNER STEPS (done by you, on my explicit instruction)
A. Allow rule: add exactly this entry to the permissions.allow list in
   C:\Users\goe\Build\AI Development Command Center\.claude\settings.local.json
   (create the file if missing; keep any existing entries; never commit
   this file):
       "Bash(git push backup main)"
   If Claude Code blocks you from editing it, stop and give me the exact
   file content to paste myself.
B. Kilo check: in the Teikningayfirferð folder, run only
   `kilo debug config`. Report only the plugin list and the
   permission.external_directory block, compared against your expected
   output. Read nothing else in that repository.
C. ~/.config/kilo/AGENTS.md: read it (it's my global file, not
   Teikningayfirferð's). If its rules are general agent rules, pass them
   into NEXUS worker instructions explicitly. If they're specific to one
   project, leave them out. Tell me which, in one line, without quoting
   any client or project names.

GUARDS: your design is approved, with these additions. Build them into the
integ/guards work BEFORE running its tests (implementation your call):
1. Fail closed on the list: if protected_roots.json is missing,
   unreadable or malformed at a re-read, refuse new worker dispatch and
   raise an owner alert. Never silently run without it.
2. The list file itself is a protected path for workers: refuse any
   worker read of it. Only the guard code reads it.
3. Path normalisation before matching: slashes, case, .. segments, \\?\
   and UNC prefixes, 8.3 short names, and junctions/symlinks resolved to
   real paths; markers matched after %VAR%/$env: expansion and on the raw
   text. Tests and mutation entries for each bypass form, plus legit-path
   tests that ordinary C:/ paths still pass (no repeat of the earlier
   false positives). Tests use a synthetic list only.
4. Hard boundary (approved): label the protected roots so Low-integrity
   processes cannot read them (no-read-up), applied from the list at
   runtime, including roots added later. My Medium processes and
   Teikningayfirferð's are unaffected. Never print the paths; counts only.
   Verify that a Low read is refused and that my normal access still works.
5. Copied guard files must never be committed by a worker: exclude them in
   that checkout (e.g. .git/info/exclude), and have the scope check flag
   them if they ever appear in a diff. Test it.

H1.2 DECISIONS (accepted; excellent qualification work):
6. Backup pushes: once the allow rule (A) is in place, run exactly
   `git push backup main` from the repo folder, with no flags and no
   other remote or branch, after each promotion under BACKUP2. Push after
   promoting cdf0062.
7. Label ~/Android/platform-tools and ~/Android/emulator so Low processes
   cannot read or execute them. Approved. Check the label at keeper start
   and periodically (the SDK Manager replaces these folders on update):
   re-apply it, or alert me. Test: adb by full path is refused at Low and
   still works for me at Medium. Add a mutation entry.
8. Rust at Low: no cargo-dependent tasks for Low workers until it's
   qualified. Until then you do Rust changes yourself.
9. After the guards are live: start H1.3 (project setup in the app, with
   the Git features from D136–D140). androidcontrol stays
   qualification-only until I register it from the app in H1.6.

ORDER: check services survived the restart → A, B, C → promote cdf0062
and push → guards (with 1–5) → tests, catalogue, gate, deploy → configure
my list, live check with counts only → 7 → H1.3.

LATER (not blocking): your isolated Claude config for principal-at-Low
should load only NEXUS's own hooks, not my Formatting project's global
hook in ~/.claude/settings.json. Also D149 flaky labelling and per-test
rerun-rescue tracking.
</pasted_content id="db3f">
