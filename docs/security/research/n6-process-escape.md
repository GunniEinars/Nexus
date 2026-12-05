# N6: packaged-app activation escapes the owned job (research)

Date: 2026-12-05. Host: Windows 11 Enterprise 10.0.26200, standard user `STOFA\goe`, Medium integrity, no admin.
Context: finding N6 in `docs/security/FINDINGS_REGISTER.md`, decision D77, code `src/command_center/ownedjob.py` and
`src/command_center/lowil.py` as of commit `143a279` (the last commit to touch either file; repository HEAD was
`6d93f50` when this note was written).

Evidence labels:
- **[EXP]** verified by experiment on this host, today (exact results in section 7).
- **[DOC]** verified from vendor documentation or published source code (URL given).
- **[INF]** inferred and not verified. It must be checked before anyone relies on it.

---

## 1. Summary

- **Where the process goes [EXP].** Suppose a process in our job has no package identity (cmd.exe, powershell.exe,
  or a Medium or Low shell that our Store-Python supervisor started). If it starts `python.exe` through the App
  Execution Alias, the new process carries the PythonSoftwareFoundation package identity. It lands outside our job
  but inside some other job. Its parent pid is still the launching shell (it was not reparented). It keeps the
  launcher's integrity level, so a Low launcher gives a Low escapee. **No `JOB_OBJECT_MSG_NEW_PROCESS` is posted to
  our job's completion port for it.** Test runs from both cmd.exe and powershell.exe reproduced N6.
- **Root cause [DOC] + [INF].** `CreateProcess` meets an `IO_REPARSE_TAG_APPEXECLINK`. It asks the AppInfo service
  (`RAiGetPackageActivationToken`) for an activation token that carries the package's security attributes, then calls
  `NtCreateUserProcess` with that token. The new process is a packaged desktop app with "full trust" (Desktop Bridge /
  `packagedClassicApp`). Windows runs such a process in the package's "desktop app runtime environment", and that
  environment is built on a job. The kernel puts the new packaged tree into that package job rather than the
  creator's job, even though our job sets no breakaway limit. Microsoft does not document this placement step. We
  observed it [EXP]; the mechanism is [INF].
- **A documented control exists, and it works here [EXP].** We create the worker with `PROC_THREAD_ATTRIBUTE_DESKTOP_APP_POLICY`
  (`0x00020012`) = `PROCESS_CREATION_DESKTOP_APP_BREAKAWAY_DISABLE_PROCESS_TREE` (`0x2`). The worker then stays
  *inside* the supervisor's own package environment, which is the Store-Python package. Every alias-launched Python
  below it then **stays in our job**, from cmd and from powershell, at Medium and at Low, and also when the launching
  shell has already exited. `TerminateJobObject` kills all of them.
- **That control has a significant cost [EXP].** The whole worker tree then runs with the Python package identity.
  **New files it creates under `%LOCALAPPDATA%` are virtualized** into
  `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\LocalCache\Local\`. A plain cmd
  `echo > %LOCALAPPDATA%\x` landed there and not in the real folder. According to [DOC], HKCU writes are also
  copied-on-write. Agent tools (Bun, npm, Kilo and Claude caches, git credential helpers) would silently write to a
  per-package location, and that location is deleted if the Python package is uninstalled. The control also only
  works because the supervisor *is* Store Python. It does nothing for other packaged apps [INF], and a hostile agent
  can undo it by creating a child with `ENABLE_PROCESS_TREE` (`0x1`) [DOC semantics; not tested].
- **The orphan gap can be closed without package identity [EXP].** For every job member reported by
  `JOB_OBJECT_MSG_NEW_PROCESS`, hold an open handle. A held handle stops Windows from reusing that pid. A process
  whose parent pid is a pinned member, and which is not in our job, is then an escapee, even after its launcher has
  exited. In the experiment the pinned-ppid sweep found the orphan; the current D77 parent walk found nothing.
- **Adopting the escapee into a job fails [EXP].** `AssignProcessToJobObject(freshEmptyJob, escapee)` returns
  `ERROR_ACCESS_DENIED` (5). We cannot put a job around an escapee after the fact.
- **Recommendation (section 6).** (a) Implement member pinning plus a pinned-ppid sweep, with a periodic poll as
  backstop, so the D77 gap is closed for accidental escapes. (b) Do **not** turn on `DISABLE_PROCESS_TREE` by default,
  because of the virtualization side effect. Keep it as an option the owner decides, for example for test-run
  commands only. (c) Record the residual risk honestly: a same-user agent that tries on purpose can still leave the
  job by other documented routes (WMI `Win32_Process.Create`, the Task Scheduler, COM servers, parent-pid spoofing).
  The job controls lifetime. It is not a containment boundary.

---

## 2. Root cause

### 2a. How an execution alias is started

- An alias in `%LOCALAPPDATA%\Microsoft\WindowsApps` is a 0-byte file with reparse tag `IO_REPARSE_TAG_APPEXECLINK`
  (0x8000001B). `CreateProcessInternalW` first fails with `STATUS_IO_REPARSE_TAG_NOT_HANDLED`. It then calls
  `LoadAppExecutionAliasInfoEx`, which calls the AppInfo RPC method `RAiGetPackageActivationToken(aliasPath, templateToken)`.
  The template token is "typically the current process token, or the explicit token if CreateProcessAsUser was
  called". The returned token carries package security attributes that "can't normally be modified from a user
  application, it requires TCB privilege". Finally `NtCreateUserProcess(alias.ApplicationName, …, alias.Token)` runs
  **in the calling process** [DOC: James Forshaw, "Overview of Windows Execution Aliases",
  <https://www.tiraniddo.dev/2019/09/overview-of-windows-execution-aliases.html>].
- This matches what we measured [EXP]. The escapee's `InheritedFromUniqueProcessId` (from `NtQueryInformationProcess`)
  and its toolhelp parent pid are the shell. It has the same logon session (`AuthenticationId 0x23363f`) and the same
  session (1). Its integrity level is the template token's level (`S-1-16-4096` under a Low shell). So the template
  token is used, and our Low lowering survives activation.

### 2b. Why it is not in our job

- Documented behaviour: children of a job member join the job unless the job has `JOB_OBJECT_LIMIT_BREAKAWAY_OK`
  (and the child asks with `CREATE_BREAKAWAY_FROM_JOB`) or `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`
  [DOC: <https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects>, "Managing Processes in Jobs"]. Our job
  sets neither limit, and the documented rule does not explain N6.
- `PROC_THREAD_ATTRIBUTE_DESKTOP_APP_POLICY` "is relevant only to win32 applications that have been converted to UWP
  packages by using the Desktop Bridge … The policy specifies whether descendant processes should continue to run in
  the desktop environment". The flags are `ENABLE_PROCESS_TREE` 0x1 ("will create any child processes outside of the
  desktop app runtime environment. This behavior is the default"), `DISABLE_PROCESS_TREE` 0x2 ("…inside of the desktop
  app runtime environment. This policy is inherited by the descendant processes until it is overridden…") and
  `OVERRIDE` 0x4 ("will run inside the desktop app runtime environment … only to the process being created")
  [DOC: <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute>].
  So Windows does define a per-package "desktop app runtime environment", and processes move in or out of it at
  creation time.
- `Invoke-CommandInDesktopPackage -PreventBreakaway` "Causes all child processes of the invoked process to also be
  created in the context of the AppId. By default, child processes are created without any context."
  [DOC: <https://learn.microsoft.com/en-us/powershell/module/appx/invoke-commandindesktoppackage>]
- **Inference [INF].** The runtime environment is a job (plus identity and virtualization) that Windows creates for a
  packaged tree. A process created with an activation token for package P, whose creator is *not* already inside P's
  environment, is placed into a new or existing P environment job instead of inheriting the creator's job. When the
  creator *is* inside P's environment (packaged Store-Python started another Store-Python, or our policy-0x2 shell),
  no new environment is needed and normal job inheritance applies. Every observation fits this model:
  - the escapee has `IsProcessInJob(h, NULL)` = TRUE and our job = FALSE;
  - a packaged parent's child stays in the job;
  - a shell inside the package environment (policy 0x2 or 0x4) keeps the child in the job;
  - adopting the escapee into a fresh job is refused (the environment job evidently does not allow nesting under a
    job we create).

  We found no public Microsoft document that describes the kernel placement step itself.
- Running the package's real exe (`C:\Program Files\WindowsApps\…\python.exe`) from a shell that has no identity
  fails with "Access is denied" (fact given in the brief). That fits package files being executable only with package
  identity or through activation [INF]. The supervisor's direct `CreateProcessAsUser` of the real exe works because the
  supervisor itself carries the package identity (the harness's `GetPackageFullName` returns
  `PythonSoftwareFoundation.Python.3.12_3.12.2800.0_x64__qbz5n2kfra8p0`) [EXP].

---

## 3. Candidate mitigations, with evidence

### M1. `PROC_THREAD_ATTRIBUTE_DESKTOP_APP_POLICY` on the worker

| Variant (applied when NEXUS creates the worker shell) | Shell's package | Alias-Python escapee in our job? | Killed by `TerminateJobObject`? |
|---|---|---|---|
| none (baseline), cmd | none | **no** | **no** |
| none, powershell | none | **no** | **no** |
| none, cmd at Low | none | **no** (escapee is Low) | **no** |
| none, orphan (`start /b`, shell exits first) | none | **no** | **no** |
| `0x1` ENABLE_PROCESS_TREE | none | **no** | **no** |
| `0x2` DISABLE_PROCESS_TREE, cmd | Python pkg | **yes** | yes |
| `0x2`, powershell | Python pkg | **yes** | yes |
| `0x2`, cmd at Low | Python pkg | **yes** (Low) | yes |
| `0x2`, orphan (shell exits first) | Python pkg | **yes** | yes |
| `0x4` OVERRIDE | Python pkg | **yes** (direct child of the shell) | yes |
| `0x6` DISABLE_TREE \| OVERRIDE, Medium and Low | Python pkg | **yes** | yes |

All rows are [EXP] (section 7). `UpdateProcThreadAttribute(…, 0x00020012, &DWORD, 4)` succeeded for every value,
and `CreateProcessW` / `CreateProcessAsUserW` with `EXTENDED_STARTUPINFO_PRESENT` succeeded.

- **Inheritance across the whole tree:** documented for 0x2 [DOC]. We observed it for cmd→python and
  powershell→python, at Medium and Low [EXP]. We did not test deeper chains (Bun/Node → shell → python). We tried, but
  that experiment batch was not run (section 7). Expect it to hold, because libuv and Bun do not set this attribute
  [INF].
- **Side effect: file-system virtualization [EXP].** A policy-0x2 `cmd /c echo probe> %LOCALAPPDATA%\2-…txt` created
  the file only under `…\Packages\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\LocalCache\Local\`. The
  baseline cmd wrote to the real `%LOCALAPPDATA%`. The probe files were deleted afterwards. [DOC] "New files and
  folders created under … Local, Local\Microsoft, Roaming, … are redirected to a per-user, per-package private
  location"; "All writes under HKCU are copied on write"; redirected writes are deleted at uninstall
  (<https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes>, and Python's own
  "Known issues" for the Store package: <https://docs.python.org/3.12/using/windows.html>). The whole agent tree
  would behave like D18 already describes for the supervisor. Note that `%TEMP%` is under `%LOCALAPPDATA%`; whether
  Temp is exempt was not tested.
- **Dependency:** the control works only because the supervisor runs as Store Python. If NEXUS moves to an
  unpackaged interpreter (M5), there is no environment to stay in and the policy has nothing to inherit [INF].
- **Other packages:** a shell inside the *Python* environment that starts *winget* or *wt* still needs a different
  package's activation, so the child probably still escapes [INF; not tested].
- **Not a security boundary:** any descendant can create a child with `ENABLE_PROCESS_TREE` and take the alias escape
  back [DOC semantics, INF that it works from inside the tree].

### M2. Job limits

No job limit prevents this. There is no "deny breakaway" flag beyond leaving `BREAKAWAY_OK` and `SILENT_BREAKAWAY_OK`
unset, which we already do [DOC job-objects page; EXP baseline]. `KILL_ON_JOB_CLOSE` only affects members [DOC].

### M3. Job completion-port notifications (`JOB_OBJECT_MSG_NEW_PROCESS`)

- They are not posted for the escapee [EXP]. In every baseline case the port reported the shell and one other process
  (conhost, by elimination [INF]), and never the escapee pid. In the 0x2 cases a third `NEW_PROCESS` carried exactly
  the Python pid.
- Delivery "is not guaranteed" except for `JobObjectNotificationLimitInformation` limits; pids may be recycled
  "unless you maintain an open handle to the process"
  [DOC: <https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_associate_completion_port>].
- **What the port is good for:** it lists every **member**, so we can pin them (M4).

### M4. Pin members and sweep by parent pid (closes the D77 orphan gap) — recommended

- **Mechanism.**
  1. Associate a completion port when the job is created (before the worker is resumed).
  2. On each `NEW_PROCESS`, `OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION)` and keep the handle with
     the process's creation time. A held handle keeps the process object, and therefore its pid, from being reused
     [DOC, the "unless you maintain an open handle" sentence above].
  3. At terminate time, and periodically during the run, take a process snapshot. Every process that is not in our
     job and whose parent pid is a pinned pid with creation time ≥ the pinned process's creation time is an escapee.
     Pin each escapee as well, so its own descendants are found after it exits. Recurse.
- **Result [EXP] (exp4).** The shell (pid 22800) started an alias Python with `start /b` and exited. With the shell
  pinned, the sweep found the escapee (20992, ppid 22800). The existing `OwnedJob.escaped_descendants` parent walk
  returned `[]` for the same state.
- **Backstop.** Because port delivery is not guaranteed, also poll (for example every 1–2 s) and pin any live process
  in our job that is not yet pinned. An escape whose launcher was created *and* exited between two polls, and was
  missed by the port, is then the only blind spot [INF].
- **Cost.** One handle per process the job ever contains, until the run ends. Each dead process object is kept
  (small, kernel memory) [INF]. A build that spawns thousands of short processes keeps thousands of handles. A cap
  with a warning is reasonable.
- **Limits.** Parent pid is creator-controlled. A same-user Medium process can set any parent with
  `PROC_THREAD_ATTRIBUTE_PARENT_PROCESS` ("Attributes inherited from the specified process include … the process
  token, and job object") [DOC: UpdateProcThreadAttribute]. A hostile agent can therefore both leave the job and hide
  its lineage. M4 covers accidental escapes only.

### M5. Other ways to identify ownership

- **ETW process-start events without admin:** not available. "Only users with administrative privileges, users in
  the Performance Log Users group, and services running as LocalSystem, LocalService, NetworkService can control event
  tracing sessions" [DOC: <https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-starttracew>]. The
  owner is not in Performance Log Users (privilege list in `windows-agent-isolation.md`).
- **`NtQueryInformationProcess` for the creator:** gives the same `InheritedFromUniqueProcessId` as toolhelp [EXP].
  There is no separate "creator" field that a user can read and the creator cannot spoof [INF].
- **Token markers:** a standard user cannot add groups or claims to a token. The escapee has the same logon LUID as
  everything else the user runs (`0x23363f`, the same as the harness) [EXP], so the logon session does not tell our
  processes apart. **Integrity level does survive** (Low launcher → Low escapee) [EXP]. For Low workers, "Low and
  not in our job and a pinned ppid" is a stronger selector, but other Low processes on the desktop (browser renderers)
  exist [INF].
- **Environment marker:** survives activation (`NEXUS_N6_MARKER` was visible to every escapee) [EXP]. It is only
  cooperative, because any process can strip or forge it. Reading another process's environment needs `PROCESS_VM_READ`
  and PEB parsing. It is useful as a confirming signal, never as the key.
- **Adopting the escapee into a job of ours:** `AssignProcessToJobObject(new empty job, escapee)` →
  `ERROR_ACCESS_DENIED` (5) [EXP, exp5]. Not possible.

### M6. A non-packaged interpreter (needs owner authorization; nothing was installed)

- **python.org full installer, per-user ("Install Now"):** no admin needed, unless a C runtime update or an all-users
  launcher is selected [DOC: <https://docs.python.org/3.12/using/windows.html>]. A plain Win32 process has no package
  identity and no virtualization, so its children are ordinary job members [INF from the root cause; not tested
  because nothing may be installed]. It installs software, so it **needs owner authorization**.
- **python.org embeddable zip:** "intended for acting as part of another application … (almost) fully isolated from the
  user's system"; it has no pip and no Tcl/IDLE [DOC, same page]. It is an unpackaged exe, so it should stay in the job
  [INF]. Unpacking it is also an installation of software and needs authorization.
- **`py.exe` launcher (CPython `PC/launcher2.c`, branch 3.12, head `40533a46`):** `appxSearch()` builds
  `%LOCALAPPDATA%\Microsoft\WindowsApps\<PackageFamilyName>\python.exe` (around line 1728) and runs it with
  `CreateProcessW`. So `py` → Store Python goes through the **same alias and escapes** [DOC + INF]. The launcher puts
  its child in its own job with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`
  (around lines 2573–2609) [DOC]. We did not check whether that assignment succeeds for an activated child. `py.exe`
  is not installed on this host [EXP].
- **`uv`-managed Python (python-build-standalone):** an unpackaged exe under the user profile, so it should keep job
  membership [INF]. It needs `uv` plus a download: authorization needed. `uv` is not installed [EXP].
- **venvs made from Store Python:** the venv launcher starts the base interpreter, which is the alias path, so it
  probably escapes the same way [INF; not tested].
- **What switching implies:** if the *supervisor* also leaves Store Python, D18's virtualization goes away too, which
  is a good thing. M1 then stops being available, and M4 is the remaining defence for any packaged app an agent starts.

### M7. Restrict the PATH (supporting measure)

- Workers' `PATH` could leave out `%LOCALAPPDATA%\Microsoft\WindowsApps`, so that bare `python` / `winget` / `wt`
  invocations fail loudly instead of escaping quietly. On this host the bash and PowerShell sessions already do not
  resolve `python` from PATH [EXP]. This is advisory only, because an agent can call the alias by its full path.

---

## 4. Other packaged apps (question 4)

- Every alias in `%LOCALAPPDATA%\Microsoft\WindowsApps` is an AppExecLink for some package. This host has `winget.exe`,
  `wt.exe`, `WindowsPackageManagerServer.exe`, `WindowsPackageManagerMCPServer.exe`, `pip*.exe`, `idle*.exe`, Teams,
  Snipping Tool, Power BI, Power Automate and others [EXP: directory listing].
- The root cause concerns activation of *any* full-trust packaged desktop app from outside its environment, so the same
  escape is expected for winget, Windows Terminal and the rest [INF]. A worker tree inside the Python environment
  (M1) would still escape for those packages [INF].
- The direct test (`cmd /c winget --version`, `pip.exe --version`, Node `child_process.spawn` of the alias with and
  without policy 0x2) **was not run**. The session's tool-permission layer refused the batch that contained it, and it
  was not retried. It is still open. `wt.exe` was deliberately not run (it opens a window).
- `wt.exe` and many Store apps hand off to an already-running instance or a broker (COM or DDE activation). In those
  cases the work runs in a process that NEXUS never parented. M4 cannot see it, and only per-app knowledge helps [INF].
- [DOC] "Child processes created using Win32_Process.Create are not associated with the job" (job-objects page). WMI,
  the Task Scheduler, services and out-of-process COM servers are the same class of escape as N6 and do not depend on
  packaging.

---

## 5. What was looked for in reference implementations

- Chromium's sandbox (`sandbox/win/src/process_mitigations.cc`), libuv/Node, Bun, msys2/Cygwin and Windows Terminal:
  this research did not find a public use of `PROC_THREAD_ATTRIBUTE_DESKTOP_APP_POLICY` in them. We did not do an
  exhaustive code search, so treat it as "not found", not "absent".
- CPython's `py.exe` launcher (above) is the one proven open-source implementation that both resolves Store
  execution aliases and uses a job. It deliberately sets `SILENT_BREAKAWAY_OK`, so it does not try to contain the
  activated tree [DOC].

---

## 6. Recommendation

1. **Implement M4 in `ownedjob.OwnedJob` (closes the documented D77 gap for accidental escapes).**
   - Associate a completion port before the worker is resumed (in `spawn`/`spawn_low`, before `NtResumeProcess` or
     `resume`).
   - Run a reader thread that pins every `NEW_PROCESS` pid with a `SYNCHRONIZE | QUERY_LIMITED` handle plus its creation
     time.
   - Poll every 1–2 s as a backstop. In each poll, pin new in-job processes that are not yet pinned and discover
     escapees (parent pid in the pinned set, creation time ≥ the parent's, not in the job). Pin escapees too, and recurse.
   - At terminate: `TerminateJobObject`, then terminate each live escapee, re-checking its creation time. Close all
     pins only after that.
   - Tests (D26), using stub processes only:
     - legitimate path: a member's ordinary child is never reported as an escapee;
     - a member's alias-Python child, whose launcher has exited, is found and terminated;
     - a process whose ppid matches a *reused* pid (created before the pinned parent) is not touched.
2. **Do not enable `DESKTOP_APP_POLICY = 0x2` by default.** It works [EXP], but it silently virtualizes the agent's
   `%LOCALAPPDATA%` and HKCU writes into the Python package's LocalCache [EXP/DOC]. It ties containment to the
   supervisor being Store Python, and it does not help with other packages [INF]. It could be offered as an owner-chosen
   option for narrow runs, for example broker-run test commands whose writes stay inside the workspace. That needs an
   owner decision (a DECISIONS entry) first.
3. **Treat a non-packaged interpreter (M6) as the structural fix** for both N6 (for Python) and D18. It needs the
   owner's explicit authorization to install software. Not done.
4. **Residual risk to record in the threat model:**
   - escapes through other packaged apps (winget, wt) are expected [INF] and still untested;
   - an escape created and finished between two polls whose `NEW_PROCESS` message was lost is not caught;
   - a deliberately hostile same-user agent can leave the job and hide its lineage (WMI, the Task Scheduler, COM,
     `PARENT_PROCESS` spoofing, `ENABLE_PROCESS_TREE`).

   The job and M4 give lifetime cleanup for cooperative and accidental cases. Containment against a hostile agent needs
   a real boundary: Low integrity plus labels (Mode 1), an AppContainer, or a separate account. Escapees keep the
   launcher's Low integrity [EXP], so Mode 1's integrity boundary is not weakened by N6.

---

## 7. Experiment record (exact results)

Setup: the harness ran under the Store Python 3.12.10 (`…\WindowsApps\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\python.exe`,
package `PythonSoftwareFoundation.Python.3.12_3.12.2800.0_x64__qbz5n2kfra8p0`, Medium, logon LUID `0x23363f`, itself
`IsProcessInJob(NULL)` = TRUE). It imported `ownedjob` and `lowil` from `src/command_center` through `sys.path`.

For each case it:
1. created a fresh job with a completion port (key `0x4E36`);
2. created the shell suspended with `CREATE_NO_WINDOW` (optionally `EXTENDED_STARTUPINFO_PRESENT` with a one-entry
   attribute list holding `0x00020012` and a DWORD value; optionally `CreateProcessAsUserW` with `lowil.low_token()`);
3. assigned the shell, then resumed it.

The shell ran `cmd.exe /s /c ""%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" child.py out.json"`, or the
powershell equivalent, or `start "" /b …` for the orphan cases. `child.py` recorded its pid, ppid, creation time and
the `NEXUS_N6_MARKER` variable, then slept 25 s. Low cases wrote to a subfolder labelled `S:(ML;OICI;NW;;;LW)`.

| Case | Shell pkg / IL | Escapee pid (ppid) | Escapee in our job | `IsProcessInJob(NULL)` | Escapee pkg / IL | Port `NEW_PROCESS` pids | Alive after `TerminateJobObject` |
|---|---|---|---|---|---|---|---|
| baseline_cmd | – / ME | 13756 (21732 = shell) | False | True | Python / ME | 21732, 10160 | **True** |
| powershell_baseline | – / ME | 31968 (25172 = shell) | False | True | Python / ME | 25172, 26712 | **True** |
| orphan_baseline (shell exited) | – / ME | 16816 (5376) | False | True | Python / ME | 5376, 28948 (+EXIT 5376) | **True** |
| baseline_cmd_low | – / LW | 19184 (28068) | False | True | Python / **LW** | 28068, 16652 | **True** |
| policy1_enable_tree | – / ME | 10072 | False | – | Python | 6908, 20892 | **True** |
| policy2_disable_tree | Python / ME | 25452 | **True** | – | Python | 22516, 27712, **25452** | False |
| policy4_override | Python / ME | 10160 | **True** | – | Python | 21668, **10160** | False |
| policy6_disable_override | Python / ME | 29328 | **True** | – | Python | 8396, 5376, **29328** | False |
| orphan_policy2 (shell exited) | Python / ME | 20696 | **True** | – | Python | 25848, 31308, **20696** (+EXIT 25848) | False |
| powershell_policy2 | Python / ME | 29700 | **True** | – | Python | 31400, 4428, **29700** | False |
| policy2_disable_tree_low | Python / LW | 2392 | **True** | – | Python / LW | 15412, 30244, **2392** | False |
| policy6_low | Python / LW | 21388 | **True** | – | Python / LW | 12268, 8680, **21388** | False |
| direct_alias (alias assigned by us, packaged parent) | Python / ME | 27256 (is the assigned process) | True | True | Python | 27256 | False |

Every escapee saw `NEXUS_N6_MARKER`. Every escapee that survived termination was then ended by the harness, after a
creation-time check, with `TerminateProcess` on its own pid.

Further results:
- **Virtualization (exp3):**
  - baseline cmd `echo probe> %LOCALAPPDATA%\None-nexus-n6-virt-probe.txt` → the file existed in the real
    `%LOCALAPPDATA%`;
  - policy-0x2 cmd `…\2-nexus-n6-virt-probe.txt` → it was absent from the real folder and present at
    `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\LocalCache\Local\2-nexus-n6-virt-probe.txt`.

  Both files were deleted.
- **Pinning (exp4):**
  - the shell 22800 ran `start /b` alias-python and exited (`shell_alive=false`); pins = {22800, 18248};
  - the escapee 20992 had ppid 22800;
  - `found_by_pinned_ppid = [[20992, 22800, 134409816677788797]]`;
  - `found_by_current_parent_walk = []` (D77 `escaped_descendants` logic).
- **Adoption (exp5):** escapee 28020 (in our job False, in a job True). `AssignProcessToJobObject(fresh empty job,
  OpenProcess(SET_QUOTA|TERMINATE|QUERY_LIMITED))` → FALSE, `GetLastError` = 5. The process was then ended by the
  harness.
- **Not run:** a batch with `winget --version`, `pip.exe --version`, and Node `child_process.spawn` of the alias
  (baseline, policy 0x2, and a detached orphan under policy 0x2) was refused by the session's tool-permission layer
  before it started, and it was not retried.

Clean-up: after each run, `Win32_Process` was checked for any command line containing `nexus-n6-exp`, and none remained.
The scratch folder `%TEMP%\nexus-n6-exp` was deleted. Nothing was installed, no privilege was used, no `state/logs/`
or credential file was read, and no process that the experiments had not started was touched.
