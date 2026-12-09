<!-- Owner mandate LOADGATE (gates make progress on a busy machine; H1.2 plan approved), recorded verbatim from the principal session transcript (received 2026-12-08T15:19:19.466Z). Never edit. -->



<pasted_content id="db3f">
H1.2 inventory and plan approved as written.

The gate's CPU check is blocking progress: I develop on this machine all
day, so it will often be above 60%. Goal: gates must make progress on a
busy machine without hiding real failures. Your call how: e.g. adapt
instead of waiting (fewer vitest workers and longer timeouts under load),
a different threshold, or something better. Requirements:
- record the load level and the settings actually used in the gate result;
- a test that fails only under load is reported as load-related, and
  rerun once in isolation before it counts as a real failure;
- "run anyway" stays as the owner override, but shouldn't be needed in
  normal use.
Do this before H1.2's qualification runs, since those will run gates too.
</pasted_content id="db3f">
