<!-- Owner mandate KILOSCOPE2 (Kilo scoping plan approved; global-state inventory; reverse leakage; plan fix; mutation), recorded verbatim from the principal session transcript (received 2026-12-09T13:12:11.431Z). Never edit. -->



<pasted_content id="db3f">
Plan approved: go ahead with steps 1, 2 and 4. No to the optional
NEXUS-repo plugin in step 3; I agree with your reasoning.

Additions (your call how):
A. Full inventory of user-level/global state NEXUS has ever written
   outside its own repo and data root: Kilo, Claude Code (~/.claude
   settings and hooks), global git config, user environment variables,
   npm, Trae, the Startup folder, scheduled tasks. List each item as
   intended (e.g. my git identity, the sign-in shortcut) or a leak. Fix
   leaks the same way: backup, minimal change, and report. Don't touch
   anything belonging to other projects. If NEXUS's Claude Code privacy
   hook is installed globally, tell me before changing it.
B. Reverse leakage: does the global plugin folder (including
   Teikningayfirferð's content-free-guard.js) load into NEXUS worker
   sessions? Has it ever caused worker refusals? Goal: NEXUS workers load
   only NEXUS's own Kilo config, not my global one (an isolated config
   dir or similar). Propose the mechanism. If Kilo can't isolate it, give
   me the options.
C. Remove or correct the LIVE_PLAN owner item "install plugin globally,
   set global external_directory to ask", so this can't recur.
D. Add a mutation entry for the new "NEXUS never writes to global Kilo
   config" test.

After the change, I'll run `kilo debug config` in the Teikningayfirferð
folder myself and restart Trae. Give me the exact expected output to
compare against.
</pasted_content id="db3f">
