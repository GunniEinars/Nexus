<!-- Owner mandate SIGN (Mission 1 accepted; NEXUS signs Android builds with the owner's debug key in trusted code; sign mission1 now; Gradle wrapper fix to the later list; CLAUDE.md line 26; app folder not writable by Low; install route), recorded verbatim from the principal session transcript (received 2026-12-09T19:32:31.462Z, mid-turn). Never edit. -->



Mission 1 accepted. I'll install and smoke-test it once it's signed.

1. APK SIGNING IS NOT MY JOB, it's the developer's. From now on NEXUS
   signs every Android build automatically with my debug key, and I only
   receive a ready-to-install file. Goal (your call how):
   - signing is done by NEXUS's own trusted code (supervisor/launcher at
     my integrity level) after the build passes; never by a worker, and
     the keystore never enters a worker's folder or prompt;
   - verify that the signed APK carries my certificate (d4bcf96f…) before
     delivering it; refuse and alert otherwise;
   - log each signing (which build, which hash; never the password);
   - output: <project>-builds\<mission>\<name>-signed.apk;
   - a test that a worker can't reach the keystore, plus a mutation entry.
   It's small and on the critical path before CP9.
   For THIS build (mission1-23d4de2): I authorize you to sign it now with
   my debug key (apksigner, as in your instructions) and verify the
   certificate. If your permission check still refuses, don't work around
   it: build the automatic signing step first and let it sign this APK.
   Tell me the path of the signed file.
2. "Gradle wrapper fix" (from my advisor; the message never reached you):
   AndroidControl's gradle-wrapper.jar is the 8.9 jar while the
   properties file says 8.11.1. Regenerate the wrapper for 8.11.1 and add
   distributionSha256Sum. Later list; not now.
3. CLAUDE.md line 26 ("No unit tests exist"): authorized. Update it to
   reflect the new tests, as an owner edit on nexus/integration, like
   line 70. Nothing else in that file.
4. CP4 security requirement: the folder holding the built app
   (<data root>\app\) and its shortcuts must NOT be writable by Low
   processes. Otherwise a worker could replace the exe I launch. Add a
   test that a Low process cannot write there, plus a mutation entry.
   The update step installs only a build that passed the gate, checking
   its hash before replacing the running app.
5. Proceed with CP4 as planned.
6. My install route (use it in all future instructions): I copy the APK
   to my phone over USB, send it to the head unit with KDE Connect, and
   install it from the head unit's file manager. No adb needed.
