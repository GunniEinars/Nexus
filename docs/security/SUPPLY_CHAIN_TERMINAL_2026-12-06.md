# Supply-chain record: integrated terminal dependencies (owner mandate APPR4 §1, decision #15; POL2)

Verified by the NEXUS principal engineer on 2026-12-06, before installation. All installs are project-local, pinned
exactly, and recorded in committed lockfiles. Nothing was installed globally, and `--ignore-scripts` was used for npm.

| Package | Exact version | Ecosystem | Licence | Repository | Publisher |
|---|---|---|---|---|---|
| `@xterm/xterm` | 6.0.0 | npm | MIT | github.com/xtermjs/xterm.js | `tyriar` |
| `@xterm/addon-fit` | 0.11.0 | npm | MIT | github.com/xtermjs/xterm.js (monorepo addon) | `tyriar` |
| `conpty` | =0.7.0 | crates.io | MIT | github.com/zhiburt/conpty | `zhiburt` (GitHub user matches, crates.io `github_username_matches: true`) |

`@xterm/xterm` and `@xterm/addon-fit`
- **Identity.**
  - Registry name and version match exactly.
  - The tarballs come from `registry.npmjs.org`.
  - The GitHub release `6.0.0` exists in xtermjs/xterm.js, published 2025-12-22 by `Tyriar`, the same person as the
    npm maintainer.
- **Integrity.** The lockfile `integrity` values equal the registry `dist.integrity` values:
  - `@xterm/xterm`: `sha512-TQwDdQGtwwDt+2cgKDLn0IRaSxYu1tSUjgKarSDkUM0ZNiSRXFpjxEsvc/Zgc5kq5omJ+V0a8/kIM2WD3sMOYg==`;
  - `@xterm/addon-fit`: `sha512-jYcgT6xtVYhnhgxh3QgYDnnNMYTcf8ElbxxFzX0IZo+vabQqSPAjC3c1wJrKB5E19VwQei89QCiZZP86DCPF7g==`.
- **Signatures.** `npm audit signatures` reports registry signatures verified for all 212 installed packages, these
  two included. **Neither package has a Sigstore provenance attestation**, so publication from CI cannot be proven
  cryptographically. The GitHub release cross-check is the substitute evidence.
- **Dependency tree.** No dependencies and no peer dependencies. The lockfile gained exactly two entries (17 lines),
  and `npm audit` found 0 vulnerabilities.
- **Licence.** A `LICENSE` file is present in both packages.

`conpty`
- **Identity.**
  - crates.io version 0.7.0 was published 2024-09-23 and is not yanked; it is `max_version`.
  - It has about 937k downloads.
  - The repository has no git tags, so the evidence of identity is the publisher-to-repository-owner match.
- **Integrity.** crates.io checksum `b64e80ea07c05b0216af7d81e1bba05060bf8eda00bfbcbae41ceb5d26b4c783`, equal to the
  `Cargo.lock` checksum. cargo verifies it on download.
- **Dependency tree.**
  - The only runtime dependency is `windows ^0.54` (Microsoft's windows-rs). The single dev dependency,
    `strip-ansi-escapes`, is not built for us.
  - New lockfile entries: `conpty`, `windows` 0.54.0, `windows-core` 0.54.0, `windows-result` 0.1.2, and
    `windows-targets` 0.52.6 with its per-target crates.
  - All of these are Microsoft windows-rs crates under MIT/Apache-2.0. The older `windows` version sits alongside the
    existing 0.62.2.
- **Source review.** About 1,000 lines.
  - No network calls, environment reads or file-system access beyond the pipe handles.
  - `CreateProcessW` with `bInheritHandles = false`.
  - **Findings that bind the NEXUS implementation (D90):**
    1. `build_commandline` joins arguments with spaces **without quoting**. NEXUS must launch only a fixed shell
       command line built by NEXUS, never with owner- or agent-supplied arguments.
    2. `Drop for Process` calls `ClosePseudoConsole` on the dropping thread, which can block until output is drained.
       The process must be dropped on a teardown thread while the reader keeps draining (terminal.md §6.10).
    3. The crate creates no Job Object and does not expose the process handle. NEXUS must open the process by pid
       right after spawn and assign it to a NEXUS-owned Job Object. The pid cannot be reused in that window, because
       the crate holds the process handle open.
    4. `Process::exit` calls `TerminateProcess`; NEXUS must not call it (AGENTS rule 1; D90).
- **Compatibility.** `cargo check` of `dcc-desktop` succeeds (Windows target, MSYS2 binutils on PATH).
