<!-- Owner mandate MUTATE (bundle copy verified; continue H1.0 then H1.2; safety checks count as evidence only once shown to fail), recorded verbatim from the principal session transcript (received 2026-12-08T13:37:57.654Z). Never edit. -->



<pasted_content id="db3f">
Backup accepted. I have copied the bundle to an external USB drive
(D:\Forritun\Nexus bundle copy\) and verified it with Get-FileHash: the
SHA-256 matches 3f7e3e6c…6829c. Record it in the BACKUP evidence. Then
continue with the H1 order: H1.0, then H1.2.

New standard (record it; how you implement it is your call): no safety
check counts as evidence until it has been shown to FAIL against a
deliberately broken input or implementation, as D131 did for the merge
check. This applies to the existing safety tests too: privacy guard,
scope check, merge gate, credential tests, owner-only refusals, path
boundary. Find any that have never been shown to fail. That's two
vacuous checks so far (the merge check and the R22GO key check), so
assume there are more. Report what you find; fix them as part of normal
work, prioritised by risk.
</pasted_content id="db3f">
