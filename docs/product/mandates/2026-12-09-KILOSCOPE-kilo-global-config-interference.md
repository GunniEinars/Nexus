<!-- Owner mandate KILOSCOPE (NEXUS interference with another project via the global Kilo config), recorded verbatim from the principal session transcript (received 2026-12-09T13:02:39.254Z). Never edit. -->



<pasted_content id="db3f">
I need you to investigate and fix an interference between NEXUS and
another project of mine.

The situation: in a separate Trae/Kilo window I run DeepSeek sessions for
a different project (Teikningayfirferð, a drawing-review app). Since NEXUS
work started, those sessions are being affected:

1. A NEXUS path-boundary plugin is refusing commands in Teikningayfirferð's
   DeepSeek sessions. That project has its own guard (a content-free
   wrapper plus its own Kilo guard plugin), so it now has two guards with
   different rules. The NEXUS one produces confusing refusals there,
   apparently false positives on inline commands that name a C:/ path.
2. DeepSeek sessions in that project now ask me to approve actions, even
   though auto-approve is enabled. This never happened before.

The likely cause: Kilo's configuration is global per Windows user, not
per project, so whatever NEXUS installs or changes there applies to every
Kilo session on this machine. The other project recorded on 7 December
that Kilo's global config is shared with NEXUS.

What I want:
- Find exactly what NEXUS has installed or changed in Kilo's global
  configuration (plugins, hooks, permission or approval settings) and
  explain why each is there.
- Scope NEXUS's plugins and settings to the NEXUS project only, so they
  have no effect on other projects' Kilo sessions. Find the right
  mechanism; if Kilo can't scope something per project, tell me the
  options.
- Find out why auto-approve is being overridden, and restore normal
  behaviour for other projects.
- Do not modify or remove Teikningayfirferð's own guard plugin or its
  rules, and don't read that project's repository or data. If its guard
  lives in the same global config, leave it exactly as it is.
- Make sure NEXUS still works and stays protected after the change.

Before changing anything, tell me what you found and what you plan to
change. After, tell me exactly what changed and how I can confirm the
other project's sessions are back to normal.
</pasted_content id="db3f">
