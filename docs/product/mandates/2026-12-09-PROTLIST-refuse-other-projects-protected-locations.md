<!-- Owner mandate PROTLIST (NEXUS workers refuse the locations in another project protected-locations list), recorded verbatim from the principal session transcript (received 2026-12-09T13:46:04.490Z). Never edit. -->



<pasted_content id="db3f">
Teikningayfirferð is moving its guards to project level, so its global
guard will soon stop protecting its client data from other projects'
sessions. Please make NEXUS's own guard refuse those locations.

The list is in one file, which you may read (this is the only file in
that repository you may open):
C:\Users\goe\Build\Formatting\Yfirferð teikninga númera sniða\tools\privacy\protected_roots.json

- "roots": folder paths. Refuse any path under them.
- "markers": lower-case path fragments, including %VAR% and $env:
  spellings. Refuse any path containing one, wherever it appears.

Read the paths from the file at runtime and don't copy or print them,
since some folder names may name clients or projects. Re-read the file
periodically, because that project adds locations before working on
them. Add a test that a NEXUS worker is refused on a path from that list,
and tell me when it's in place.
</pasted_content id="db3f">
