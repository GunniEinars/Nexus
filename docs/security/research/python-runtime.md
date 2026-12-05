# Dedicated non-packaged Python runtime for NEXUS (research)

Date: 2026-12-05. Host: Windows 11 Enterprise 10.0.26200, standard user, no admin. Mandate: N6R §2
(`docs/product/mandates/2026-12-05-N6R-n6-remediation-engineering-continuation.md`). Related: N6
(`docs/security/research/n6-process-escape.md`, M6), D18 (Store-Python write virtualization), D79 / `src/command_center/agentgit.py`
(the pattern to mirror).

**Research only.** Nothing was downloaded, installed or changed. The Store Python was only run read-only, to list its
version and packages. Labels:
- **[DOC]** verified from the publisher's documentation, release page or file listing (URL given). Web pages were
  read on 2026-12-05 through a fetch tool that summarizes pages.
- **[EXP]** observed on this host today (read-only).
- **[INF]** inferred and not verified. It must be checked before anyone relies on it.

> Hash values below were read through a summarizing fetch tool. Treat them as pointers, not as trust anchors.
> At download time, re-read them verbatim from python.org (procedure in section 5).

---

## 1. Summary and recommendation

- **Recommended runtime:** the official **python.org CPython 3.14.10 "PythonCore" x64 ZIP package**,
  `https://www.python.org/ftp/python/3.14.10/python-3.14.10-amd64.zip`. This is the full runtime, not the
  embeddable one. The PSF publishes it as the package that the Python install manager installs [DOC]. NEXUS extracts it
  **directly**, without the install manager, into `%USERPROFILE%\.nexus-tools\python\3.14.10\`. It is verified,
  labelled Medium no-write-up and recorded in a manifest, exactly like the agent Git copy (D79).
- **Why this option.**
  - Same publisher as the Store Python (PSF), and the same build pipeline [INF].
  - The binaries are Authenticode-signed "Python Software Foundation". The Store build of 3.12.10 on this host carries
    that signature [EXP], and the install manager's documented trust settings pin it for python.org indexes [DOC].
  - The release manifest is Sigstore-signed [DOC].
  - It is plain unpackaged Win32: no package identity, so no AppExecLink activation (the N6 cause) and no
    `%LOCALAPPDATA%` virtualization (D18) [INF from N6 root cause].
  - It has no installer, no registry writes and no PATH changes, because only a ZIP is extracted [DOC/INF].
  - It is the full stdlib, including `venv` and `ensurepip`, unlike the embeddable package.
  - It needs no new tool to verify: Windows' built-in `Get-AuthenticodeSignature` plus SHA-256 are enough. Sigstore is
    an optional extra.
  - Licence: PSF License (free and open source, OSI-approved).
- **Why 3.14.10.**
  - The repository needs `>=3.12`, and its code is stdlib-only plus `pytest` for tests (`pyproject.toml`; import scan
    in section 6) [EXP].
  - 3.14 is a **bugfix** branch, so it gets binary releases, with end of life planned for 2030-10. 3.12 and 3.13 are now
    **security-only** branches, and python.org does not publish Windows binaries for security-only releases.
    The newest 3.12 with installers is 3.12.10, the same build as the Store Python [DOC].
  - 3.14.10 (2026-10-25) is the current 3.14 release, and it is an expedited security release (eMudhra CA distrust,
    tarfile link filter) [DOC].
  - 3.15 (first released 2026-10-09) is also bugfix, but it is two months old. It is the planned next step, before
    3.14 leaves bugfix (expected about 2027-10, per the two-year bugfix window) [INF from the dates in the version table].
- **Not recommended as primary:**
  - **uv-managed Python:** good integrity story, but adds a second tool to authenticate and update. By default it
    writes HKCU PEP 514 registry entries and adds shims to `~/.local/bin`. Its binaries are third-party builds
    (Astral), not PSF builds, and not Authenticode-signed [INF].
  - **The traditional installer:** writes HKCU registry entries, is optionally a PATH change, and is deprecated
    since 3.14 [DOC].
  - **The embeddable ZIP:** no pip, a restrictive `._pth`, and not intended for general project code [DOC].
  - **The install manager (pymanager):** itself an **MSIX packaged app** [DOC], so its `py`/`python` aliases are
    exactly the N6 activation path [INF], and it writes HKCU.
- **What the owner must authorize:** listed in section 8.

---

## 2. Facts about the release landscape (2026-12-05)

| Branch | Status | Latest | Windows binaries | EOL |
|---|---|---|---|---|
| 3.15 | bugfix | 3.15.2 (2026-10-25) | yes | 2031-10 |
| **3.14** | **bugfix** | **3.14.10 (2026-10-25)** | **yes** (installer, embeddable, PythonCore zip) | 2030-10 |
| 3.13 | security | 3.13.18 (2026-10-25) | newest listed with installers: 3.13.17 [DOC]; 3.13.18 binaries not confirmed [INF] | 2029-10 |
| 3.12 | security | (source-only releases) | newest with installers: 3.12.10 (2025-04-08) — the Store build here | 2028-10 |

Sources [DOC]:
- <https://www.python.org/downloads/>
- <https://devguide.python.org/versions/>
- <https://www.python.org/downloads/windows/>
- <https://www.python.org/downloads/release/python-31410/>

Store Python on this host [EXP]:
- version `3.12.10 (tags/v3.12.10:0cc8128)`, package `PythonSoftwareFoundation.Python.3.12_3.12.2800.0_x64__qbz5n2kfra8p0`;
- `pytest 9.1.1` with `iniconfig 2.3.1`, `packaging 25.0`, `pluggy 1.6.0`, `Pygments 2.21.0` and `colorama 0.4.6`,
  installed in the virtualized user site `…\Packages\PythonSoftwareFoundation.Python.3.12_…\LocalCache\local-packages\Python312\site-packages`;
- `python.exe` and `python312.dll` have Authenticode status `Valid`, subject `CN=Python Software Foundation, O=Python
  Software Foundation, L=Beaverton, S=Oregon, C=US`, issuer `CN=Microsoft ID Verified CS AOC CA 01` (Microsoft's
  Trusted/Artifact Signing service);
- `vcruntime140.dll` is signed by `CN=Microsoft Windows Software Compatibility Publisher`;
- neither `py` nor `uv` is on PATH; `python` is not on the bash/PowerShell PATH (only the WindowsApps alias).

---

## 3. Comparison

| | A. python.org full installer (per-user) | B. python.org embeddable ZIP | **C. python.org PythonCore ZIP (recommended)** | D. uv-managed (`uv python install`) | E. python-build-standalone archive directly | F. NuGet `python` / WinPython |
|---|---|---|---|---|---|---|
| Publisher | PSF | PSF | PSF | Astral (uv) + Astral builds of CPython | Astral | NuGet: PSF (owners `steve.dower`, `CPython`); WinPython: community team |
| Authenticity | SHA-256 + Sigstore bundle on the release page; PGP `.asc` only for ≤3.13; Authenticode PSF on the .exe [DOC; Authenticode EXP for the Store build] | SHA-256 + Sigstore (`.sigstore`, plus `.crt`/`.sig`) for 3.12/3.13/3.14; PGP `.asc` additionally for 3.12/3.13 only (PEP 761); Authenticode PSF on the PE files inside [DOC/INF] | no `.sigstore` of its own; its SHA-256 is in **`windows-3.14.10.json`, which is Sigstore-signed**, and in `index-windows.json`, which has an **Authenticode-signed `.cat`**; plus Authenticode PSF on every PE inside [DOC; inner signatures INF until checked] | uv binary: SHA-256 files + GitHub artifact attestations (`gh attestation verify … --repo astral-sh/uv`); Python archives: SHA-256 embedded in uv's `download-metadata.json` [DOC]; no Authenticode [INF] | SHA-256 + GitHub artifact attestations (`gh attestation verify`) [DOC]; no Authenticode [INF] | NuGet: repository signature [INF]; WinPython: MD5/SHA-1/SHA-256/blake2b list, no signature [DOC] |
| Licence | PSF + bundled (OpenSSL, libffi, SQLite, Tcl/Tk…) | same | same | uv: MIT OR Apache-2.0; CPython PSF; build scripts MPL-2.0 [DOC] | MPL-2.0 build system; PSF + component licences, GPL readline/gdbm avoided [DOC] | PSF / MIT [DOC] |
| Download size (x64) | 31.9 MB | 12.0 MB | 33.0 MB (≈100 MB extracted [INF]) | uv ≈ 20 MB [INF] + archive ≈ 25–50 MB | `install_only` ≈ 45–50 MB, `_stripped` ≈ 24 MB (3.11 build sizes) [DOC] | 15.9 MB (nupkg) / hundreds of MB |
| Admin | no ("Install Now", per-user) [DOC] | no | no | no | no | no |
| Registry / PATH | **writes `HKCU\Software\Python\PythonCore\3.x`**, uninstall entry, optional PATH (`PrependPath`), optional `py` launcher — a workstation configuration change [DOC] | none [DOC: ignores registry under `._pth`] | **none**: plain extraction [INF; the install manager writes PEP 514 entries only for its own installs, and `--target` installs are untracked DOC] | **writes HKCU PEP 514 entries by default** (disable with `--no-registry` / `UV_PYTHON_INSTALL_REGISTRY=0`); installs `python3.x.exe` shims into `%USERPROFILE%\.local\bin` (disable with `--no-bin`); the uv installer may edit PATH/profiles (`UV_NO_MODIFY_PATH=1`) [DOC] | none | none (WinPython optional registration) |
| Relocatable to `.nexus-tools\python\<v>` | install dir selectable; registry still points at it [DOC] | yes [DOC: designed for embedding] | yes: CPython finds `Lib` relative to `python.exe` (landmark search) [INF, to qualify] | yes (`--install-dir` / `UV_PYTHON_INSTALL_DIR`) [DOC] | yes (designed as portable) [DOC] | yes |
| venv / pip / pytest | yes | **no pip; `._pth` disables `site` unless edited; venv not supported**; "vendor" dependencies [DOC] | yes: full stdlib with `venv` + `ensurepip` [DOC: same layout as the install manager's PythonCore runtime; pip preinstalled is INF] | yes (`uv venv`, `uv pip`); no `pip.exe` in base (use `python -m pip`) [DOC] | yes, no `pip.exe` [DOC] | yes |
| Update | rerun the new installer (rewrites registry) | replace folder | provision new version folder, switch, prune (like agentgit) | `uv python install 3.14.x` + `uv self update` (a second updatable tool) | replace folder | NuGet: `nuget install` (needs nuget.exe) |
| Inside a Job Object | unpackaged, so it should stay in the job [INF] | same [INF] | same [INF] | same [INF] | same [INF] | same [INF] |
| Low-IL fit (folder Medium NW) | fine if no writes to install dir; pyc writes fail silently | fine; stdlib is precompiled inside `python3XX.zip` [INF] | fine after **precompiling at provision** (section 6.4) | fine, same caveats | fine, same caveats | fine |

Sources [DOC]:
- installers, embeddable, registry, install manager: <https://docs.python.org/3.14/using/windows.html>
- files: <https://www.python.org/ftp/python/3.14.10/> (listing shows `python-3.14.10-amd64.zip` and its
  `.spdx.json`, without `.sigstore`; `windows-3.14.10.json` with `.sigstore`, `.crt` and `.sig`; `index-windows.json`
  and `index-windows.json.cat` in `/ftp/python/`)
- Sigstore identities: <https://www.python.org/downloads/metadata/sigstore/>
- PGP deprecation: <https://peps.python.org/pep-0761/>
- uv: <https://docs.astral.sh/uv/concepts/python-versions/>, <https://docs.astral.sh/uv/reference/storage/>,
  <https://docs.astral.sh/uv/getting-started/installation/>, <https://github.com/astral-sh/uv/releases> (0.13.13,
  2026-12-04: `uv-x86_64-pc-windows-msvc.zip` + `.sha256`, `sha256.sum`, attestations),
  <https://github.com/astral-sh/uv/blob/main/crates/uv-python/download-metadata.json>
- PBS: <https://github.com/astral-sh/python-build-standalone> (latest release `20261201`),
  <https://docs.astral.sh/python-build-standalone/running/>, <https://docs.astral.sh/python-build-standalone/quirks/>
- NuGet: <https://www.nuget.org/packages/python> (3.15.2 latest, 3.14.10 present)
- WinPython: <https://winpython.github.io/>

### Notes per option

- **A (full installer).**
  - Deprecated: "deprecated since 3.14 and will not be produced for Python 3.16 or later" [DOC].
  - Per-user default location is `%LocalAppData%\Programs\Python\Python3XX` [DOC]. That is not virtualized for an
    unpackaged installer, but it is under `%LOCALAPPDATA%`, which NEXUS avoids (D18) for anything Store-Python code
    writes [INF].
  - Leaves HKCU PEP 514 keys and an Add/Remove Programs entry. That is a workstation configuration change on every
    managed host, and enterprise policy may block or inventory MSI/EXE installers [INF].
- **B (embeddable).**
  - PSF: "intended for acting as part of another application"; "Using pip … is not supported with this distribution";
    `._pth` "will ignore paths listed in the registry and environment variables, and also ignore `site` unless
    `import site` is listed" [DOC].
  - Usable for the supervisor (stdlib-only) after editing `._pth`, but not for workers running arbitrary project
    code, venvs and pytest. That would be a fragile, unsupported setup.
- **C (PythonCore ZIP).**
  - The install manager downloads runtimes as "ZIP distributions downloaded from an online index", and
    `py install --target` "extracts runtime to specified directory … won't be tracked" [DOC]. NEXUS does the same thing
    by hand, from the same index entry, without installing the manager:
    - `windows-3.14.10.json` entry `pythoncore-3.14-64`;
    - `url` = `https://www.python.org/ftp/python/3.14.10/python-3.14.10-amd64.zip`;
    - `hash.sha256` read as `cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091` (re-verify).
  - This route also continues after 3.16, when the traditional installer stops [DOC deprecation; INF that the ZIP index
    continues, since it is the install manager's only source].
- **D (uv).**
  - uv is a second piece of software, and it would itself need authorization, authentication and updates.
  - With `--no-registry --no-bin --install-dir %USERPROFILE%\.nexus-tools\python` it would make no registry or PATH
    change [DOC flags].
  - Integrity is good: checksums are pinned in the uv binary and attestations exist. But the trust root becomes
    Astral's GitHub release pipeline, not the PSF.
  - Its distributions differ from python.org builds in small ways (linking, bundled library versions) [DOC quirks;
    details INF]. NEXUS has no need for uv's resolver, so it adds attack surface without a need.
- **E (PBS directly).** Same builds as D without uv:
  - `.tar.gz` (`install_only` / `install_only_stripped`); verify by SHA-256 plus `gh attestation verify` (needs the
    GitHub CLI, another tool) [DOC];
  - CPython 3.14+ builds need Windows 10+ [DOC];
  - no Authenticode, so the per-launch "PE is publisher-signed" check that NEXUS uses for agent Git is impossible [INF].
  - A sound fallback if the PSF route became unavailable.
- **F.**
  - NuGet `python` is an official PSF build "for use in build scenarios". It needs `nuget.exe` or a manual `.nupkg`
    unzip, and it duplicates C with a weaker verification story for us (no Sigstore found) [DOC/INF].
  - WinPython is a community bundle with many extra packages, and only has checksums that are not signed. Not suitable.

---

## 4. Behaviour inside Job Objects (applies to C, and to all unpackaged options)

- N6's cause is AppExecLink activation: an activation token with package attributes, placed in the package's desktop
  app environment job [DOC + INF, n6-process-escape.md §2]. A ZIP-extracted `python.exe` has no package identity and is
  started by an ordinary `CreateProcess`, so normal job inheritance applies: children join the job unless breakaway is
  allowed, and NEXUS's jobs allow none [DOC: <https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects>].
  That the new interpreter stays in the job is **[INF]**. It must be qualified (section 7) by rerunning the N6
  harness cases with the new `python.exe` in place of the alias.
- **venvs.** A Windows venv's `python.exe` is a redirector that starts the base interpreter as a child process [INF;
  <https://docs.python.org/3.14/library/venv.html>]. Both processes are unpackaged, so both should stay in the job
  [INF].
- **Residual risk.** The Store alias stays on the machine (the owner's Store Python is not modified). An agent can
  still call `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe` by full path and escape. M4 (member pinning plus the
  ppid sweep, N6R §1) remains the control for that. M7 (leave WindowsApps out of the worker PATH) makes a bare `python`
  resolve to the NEXUS runtime instead.
- **If the supervisor moves to C as well:**
  - D18 virtualization ends for NEXUS processes;
  - the M1 option (`DESKTOP_APP_POLICY` 0x2) disappears, which is consistent with the owner's "not by default" decision;
  - anything the Store-Python supervisor previously wrote under `%LOCALAPPDATA%` stays in the package LocalCache and is
    not visible to the new interpreter. The data root is `%USERPROFILE%\.dcc`, so it is unaffected [INF].

---

## 5. Verification procedure (recommended runtime)

Every step uses built-in Windows or stdlib tools, except the optional 5.4.

1. **Obtain the expected hashes from two python.org documents** over HTTPS:
   - the release page <https://www.python.org/downloads/release/python-31410/> (gives SHA-256 for the installer,
     the embeddable ZIP and `windows-3.14.10.json`);
   - `windows-3.14.10.json` (gives SHA-256 for `python-3.14.10-amd64.zip`).

   The SHA-256 of `windows-3.14.10.json` must equal the release page value. That value was read as
   `47eb0a77…bd680`; re-read it verbatim.
2. **Index catalogue (Authenticode, built-in).** Download `https://www.python.org/ftp/python/index-windows.json` and
   `index-windows.json.cat`. `Get-AuthenticodeSignature index-windows.json.cat` must show:
   - `Status = Valid`;
   - signer subject containing `CN=Python Software Foundation`;
   - the chain to `CN=Microsoft Identity Verification Root Certificate Authority 2020`;
   - EKU `1.3.6.1.4.1.311.97.608394634.79987812.305991749.578777327`.

   These are the values the install manager's documented `source_settings` require [DOC, windows.html §"Authenticode
   signatures", added in pymanager 26.2]. Also check that the `pythoncore-3.14-64` 3.14.10 entry in
   `index-windows.json` carries the same SHA-256 as `windows-3.14.10.json`.
   - Confirming that the catalogue contains the index's hash needs a catalogue-membership check (`signtool verify /c`,
     not installed; or the CryptCATAdmin APIs through ctypes). This is **[INF] implementable** and must be tested.
     Without it, this step only proves the catalogue is PSF-signed.
3. **Archive.** Compute the SHA-256 of `python-3.14.10-amd64.zip` with stdlib `hashlib` and compare it with step 1.
   The provisioner must refuse on mismatch.
4. **Optional, strongest provenance: Sigstore.** Verify `windows-3.14.10.json` against
   `windows-3.14.10.json.sigstore`. The identity for 3.14 is listed as `hugo@python.org`, issuer
   `https://github.com/login/oauth` [DOC].
   - Whether Windows artifacts are signed by the release manager or by the Windows build owner is **not stated** on
     that page. Read the certificate SAN from the bundle and record it before pinning an identity [INF].
   - This needs `sigstore-python` or `cosign`, which is new software. It can be installed into a throwaway venv
     *of the newly verified runtime*, after steps 1–3 and 5, with hash-pinned wheels from PyPI.
5. **Contents (Authenticode, built-in; mirrors `agentgit.check_source`).** After extracting to a staging folder:
   - every `*.exe`, `*.dll` and `*.pyd` must be `Valid`;
   - all CPython binaries must have the single subject `CN=Python Software Foundation, …`;
   - Microsoft runtime DLLs (`vcruntime140*.dll`) must be signed by a Microsoft subject;
   - any unsigned PE fails the check [INF that every PE is signed; the Store build's `python.exe`, `python312.dll` and
     `vcruntime140.dll` are, EXP].
   - **Pin subject and issuer chain, not thumbprints.** Trusted Signing certificates are short-lived and change
     between releases [INF].

   Also check:
   - `python.exe -VV` must report `3.14.10`;
   - `LICENSE.txt` must be present;
   - record the SPDX SBOM (`python-3.14.10-amd64.zip.spdx.json`) next to the manifest [DOC: the file exists].

---

## 6. Implementation approach for NEXUS (after authorization)

### 6.1 Module and layout (mirrors `agentgit.py`)

New module `src/command_center/agentpython.py`:
- `tools_root()` = `%USERPROFILE%\.nexus-tools\python`. It is outside `%LOCALAPPDATA%` (D18) and outside the labelled
  data root.
- `provision(archive, expected_sha256, version)`:
  1. verify (section 5, steps 3 and 5);
  2. extract with `zipfile` into `.staging-<v>-<pid>`, refusing absolute, `..` and reparse members;
  3. precompile (6.4);
  4. write `nexus-agent-python.json` (version, source URL, the hashes and the documents they came from, signer,
     per-file SHA-256 manifest, key files, licence note);
  5. `os.replace` to `<root>\3.14.10`;
  6. `lowil.set_label(dest, "ME", no_write_up=True)`. Low workers can then read and execute but never modify it.
- The download itself is a separate, owner-authorized step (or a file the owner places). The provisioner never fetches
  silently.
- `verify(dest, full=False)`: quick key-file hashes on every launch, and a full re-hash on demand. Unlike agent Git,
  this copy **may** be run at Medium by the supervisor, because nothing creates Low-writable state inside it. That
  holds because there is no msys namespace and the folder is NW-labelled [INF].
- `current(cfg)` uses the config key `agent_python_root` or the pinned version `python_runtime: "3.14.10"`.
  `prune(keep)` removes other verified versions, as in agentgit.

### 6.2 Test environment (pytest) for NEXUS's own suite and for workers

- Lock file `requirements/test-3.14.lock` with `--require-hashes`, pinning `pytest==9.1.1`, `iniconfig==2.3.1`,
  `packaging==25.0`, `pluggy==1.6.0`, `pygments==2.21.0` and `colorama==0.4.6` (the versions already in use [EXP]).
  Hashes are taken from PyPI's JSON API at lock time. Check pytest 9.1.1's Python 3.14 support from its changelog
  before locking [INF].
- `%USERPROFILE%\.nexus-tools\python-envs\3.14.10-<lockhash>\` is created at Medium:
  1. `python -m venv` (pip comes from the runtime's `ensurepip`, which bundles a pip wheel [DOC stdlib]);
  2. `python -m pip install --no-deps --require-hashes -r test-3.14.lock`, or `--no-index --find-links <wheelhouse>`
     for offline hosts;
  3. compileall, manifest and label `ME`/NW;
  4. use it read-only.
- Per-project dependencies of registered projects: the worker creates its own venv **inside its worktree**, which is
  Low-writable, from the protected base. A base readable at Low is enough [INF]. Network pip access goes through the
  existing gateway policy; the hash-pinned wheelhouse is the offline path.

### 6.3 Worker launch environment

- Prepend `<venv>\Scripts;<runtime>;<runtime>\Scripts` to PATH.
- **Drop `%LOCALAPPDATA%\Microsoft\WindowsApps`** (M7).
- Set `PYTHONNOUSERSITE=1`. The owner's `%APPDATA%\Python\Python314\site-packages` must not leak into workers.
- Set `PYTHONDONTWRITEBYTECODE=1` (6.4).
- Strip inherited `PYTHONHOME` and `PYTHONPATH` unless the project config sets them. Optional hardening: a NEXUS
  `python314._pth` added at provision time and included in the manifest. It pins `sys.path` but also changes `site`
  semantics, so test it before adopting it [DOC `._pth` semantics].
- `orch.py`, `lowil.spawn_low` and `safeint` already take an interpreter path (`S.python or sys.executable`), so the
  worker side is a configuration value plus `agentpython.verify` before launch, as `agentgit` does [EXP from code].

### 6.4 Low-integrity and bytecode

- The runtime folder is Medium NW, so a Low process cannot write `__pycache__` there. CPython silently skips the write,
  and pytest's assertion rewriting "will silently skip caching if it cannot write new .pyc files" [DOC:
  <https://docs.pytest.org/en/stable/how-to/assert.html>]. This is correct but slower.
- **Precompile at provision** with `python -m compileall -q -j 0 --invalidation-mode checked-hash <root>\Lib`, at
  Medium in staging, before the manifest is taken.
  - `checked-hash` validates each pyc against the source hash rather than mtime, so a copy that changes mtimes does not
    invalidate it, and an edited source (impossible under NW, but in principle) is still detected [DOC compileall/PEP
    552; INF on cost].
  - Do the same for the test venv.
- Workers: `PYTHONDONTWRITEBYTECODE=1` [DOC sys.dont_write_bytecode]. **Do not** use `PYTHONPYCACHEPREFIX` for workers.
  With a prefix set, "Any `__pycache__` directories in the source code tree will be ignored", so the precompiled stdlib
  would be bypassed [DOC: <https://docs.python.org/3.14/library/sys.html#sys.pycache_prefix>]. If project-level
  caching is wanted, a per-worker Low-writable prefix is possible, at the cost of recompiling the stdlib once per worker.

### 6.5 Supervisor, API and CLI (optional phase 2)

1. After worker qualification, set `launcher.json`'s `python` (written by `dcc.py` from `sys.executable`, read by the
   desktop app) to `<runtime>\python.exe`. Start the supervisor and API from it.
2. `dcc runtime promote` must run the snapshot tests with the new interpreter and the test venv.
3. Record a DECISIONS entry that revisits D18 and M1.
4. Keep the Store Python untouched as the owner's own tool.

### 6.6 Update and prune (mirrors agentgit)

1. Watch python.org for 3.14.x releases (roughly every two months, plus expedited security releases) and the PSF
   security announcements.
2. For a new version: download → section 5 checks → `provision` into a new version folder → rebuild the test venv →
   run the full NEXUS `python -m pytest` with it → switch the pinned version in config → restart the supervisor and API
   per the D16 procedure if phase 2 is active.
3. `prune(keep=<new>)` once no running worker references the old folder.
4. Planned branch move: 3.14 → 3.15 before 3.14 leaves bugfix (about 2027-10 [INF]), because security-only branches get
   no Windows binaries.

### 6.7 Compatibility

- Repository imports are stdlib plus `pytest` only [EXP: import scan of `src/` and `tests/`].
- `tarfile.extractall(..., filter="data")` is already used (`dcc.py`), and that matches 3.14's default filter [DOC
  3.14 What's New; INF on the details].
- No uses were found of APIs removed in 3.13/3.14 (`asyncore`, `imp`, `ast.Num`, `pkgutil.find_loader`, `cgi`,
  `telnetlib`, `getdefaultlocale`) [EXP grep].
- The full suite must still pass under 3.14.10 before adoption [INF until run].

---

## 7. Qualification plan after authorization (no stub run counted as real)

1. Run section 5 in full and record hashes, signer, catalogue result and the Sigstore identity in EVIDENCE.
2. Take a registry snapshot of `HKCU\Software\Python` and the user PATH before and after provisioning. Expected: no
   change.
3. N6 harness cases with `<runtime>\python.exe` as the launched target, from cmd and powershell, at Medium and Low,
   including the orphan case (shell exits first). Expected: in our job, `NEW_PROCESS` posted, killed by
   `TerminateJobObject`. Repeat through a venv redirector.
4. A Low worker running `python -m pytest` from the protected venv. Expected: passes, and nothing is written into
   `.nexus-tools`, checked with `verify(full=True)`.
5. The full NEXUS `python -m pytest` under 3.14.10, gated on pytest's own exit code (D28). Add D26-style tests to the
   new module, covering both sides:
   - legitimate path: a verified copy is accepted;
   - refusal path: a tampered file, a wrong hash, an unsigned PE or a wrong label is refused.

---

## 8. What the owner must authorize

1. **Download** (network reads) of these files from `https://www.python.org/ftp/python/`:
   - `3.14.10/python-3.14.10-amd64.zip`;
   - `3.14.10/windows-3.14.10.json` and its `.sigstore`;
   - `index-windows.json` and its `.cat`;
   - the `.spdx.json` SBOM.
2. **Installation by extraction** of that runtime (≈100 MB) into `%USERPROFILE%\.nexus-tools\python\3.14.10\`, labelled
   Medium no-write-up. No registry, PATH, installer or admin. Repeat on each workstation using the same verification.
3. **Download of the pytest wheel set** from PyPI (hash-pinned, the six packages in 6.2) into a Medium-protected test
   venv `%USERPROFILE%\.nexus-tools\python-envs\…`.
4. **Optional:** a Sigstore verifier (`sigstore` from PyPI in a throwaway venv, or `cosign`) for step 5.4. Without it,
   verification rests on python.org HTTPS hashes plus PSF Authenticode.
5. **Policy choices:**
   - workers use this runtime by default, with WindowsApps removed from the worker PATH;
   - whether phase 2 (the supervisor, API and CLI on the new runtime, revisiting D18) follows after qualification;
   - the update cadence and the 3.15 migration timing.
6. Not requested: modifying or removing the Store Python, installing the Python install manager, the traditional
   installer, uv, or the GitHub CLI.
