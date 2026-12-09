<!-- Owner mandate GUARDS (a target repository project-level guards and rules apply to NEXUS workers), recorded verbatim from the principal session transcript (received 2026-12-09T13:51:51.124Z). Never edit. -->



<pasted_content id="db3f">
Context for the design: NEXUS will later work as a coding agent on
Teikningayfirferð itself. That's fine; the protected roots are client
data, not its code, and NEXUS should work on the code freely.

But when a NEXUS worker runs inside another repository, that repository's
own project-level guards (.claude/settings.json hooks, .kilo/plugin/) and
its agent rules must still apply, not be bypassed by NEXUS's isolated
config. Teikningayfirferð's guard enforces more than blocked paths:
content-free output from real sources, and "a refusal means stop, never
reroute". Design worker isolation so it keeps out other projects'
*global* settings, but loads the *target repository's own* project-level
guards. Tell me how you'll handle that, and test it.
</pasted_content id="db3f">
