# Supply-chain audit (finding G20), 2026-12-06

Owner mandates SEC (G20), SECDEC and PERSIST. Read-only checks only: nothing was installed, and no lockfile was
changed.

## npm (desktop app, `apps/desktop`)

- `package-lock.json` is committed. It has 236 entries, each with an `integrity` hash, and the documented build uses
  `npm ci` (README), which installs exactly the locked versions.
- `npm audit --json` (registry query): **0 vulnerabilities** (info 0, low 0, moderate 0, high 0, critical 0) across
  236 dependencies (135 production, 102 development).
- `package.json` uses caret ranges for 3 runtime and 8 development dependencies. They take effect only if the
  lockfile is regenerated. A lockfile update must therefore be a reviewed change, with `npm audit` re-run.

## Cargo (desktop shell, `apps/desktop/src-tauri`)

- `Cargo.lock` is committed. It pins 407 crates.io crates, **all with checksums**.
- OSV (osv.dev, which includes the RustSec advisory database) batch query for every locked crate and version:
  **1 advisory, informational.**
  - `chrono 0.4.45`: RUSTSEC-2026-0543 "chrono is unmaintained". It is pulled in transitively by `serde_with`, not a
    direct dependency. It is not a known vulnerability. Track it and replace it when `serde_with` or Tauri move off
    it.
- `cargo-audit` is not installed, and was not installed (no authorization needed for the OSV query).

## Python

- **Agent runtime (D83):** CPython 3.14.10, provenance-verified (Sigstore, catalogue, binary signatures). Test
  dependencies (pytest 9.1.1, pluggy, iniconfig, packaging, pygments, colorama) are hash-pinned, with SHA-256 equal to
  PyPI's published digests, and installed offline with `--require-hashes`.
- **NEXUS supervisor and API** run on the Store Python with the standard library only. Product code has no
  third-party runtime dependency. The development test runner (pytest in the Store Python) is not hash-pinned. That
  is a development-environment residual, and the dedicated runtime's test site is the pinned alternative.

## Tools copied or used

- Agent Git for Windows (D79): Authenticode-verified and byte-identical to a manifest.
- MSYS2 binutils (used only on PATH for `cargo test`, EVIDENCE 2026-12-06): a pre-existing installation whose
  provenance was not re-verified.

## Classification

G20 stays **partially mitigated**:
- **No known vulnerability** in locked npm or Cargo dependencies.
- **Residuals:**
  - caret ranges in `package.json`, controlled by the committed lockfile and `npm ci`;
  - one unmaintained transitive crate;
  - an unpinned development pytest;
  - the MSYS2 provenance not re-verified.
- **Re-run this audit on every lockfile change and before any distribution.**
