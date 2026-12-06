<!-- Owner mandate PYRT, recorded verbatim from the principal session (received 2026-12-06). Never edit; interpretations go to docs/DECISIONS.md. -->

# NEXUS — Dedicated Python Runtime Authorization and Security Completion

The latest checkpoint and promoted runtime `3ff18e55fd5b` are accepted for continued development.

I approve your proposed dedicated CPython runtime, subject to the verification and qualification requirements below.

## 1. Authorized Python runtime

I authorize:

- Downloading the official CPython 3.14.10 Windows x64 full runtime ZIP directly from python.org.
- Downloading the associated official release manifest, signatures and verification files.
- Extracting the runtime into the protected NEXUS-managed tools directory.
- Downloading the six required hash-pinned pytest dependencies from PyPI.

Proposed runtime:

`python-3.14.10-amd64.zip`

Official distribution directory:

https://www.python.org/ftp/python/3.14.10/

Proposed managed location:

`~\.nexus-tools\python\3.14.10`

Use the full runtime distribution, not the embeddable package.

Verify the exact artifact identity and current security suitability before deployment.

Retrieve the SHA-256 values directly from the authoritative release manifest at download time. Do not rely on summarized or previously transcribed checksum values.

Verify appropriate Sigstore provenance, publisher signatures, dependency hashes and extracted binary integrity.

No administrator elevation, system PATH modification, registry modification or modification of my existing Store Python installation is authorized.

## 2. Runtime qualification

Qualify the dedicated runtime in an isolated scratch environment before adopting it for NEXUS-managed execution.

Verify:

- Python execution at Medium and Low integrity.
- Reliable Job Object membership.
- Child and nested process ownership.
- Cancellation.
- Emergency stop.
- Supervisor recovery.
- Restricted-worker execution.
- Test execution.
- Dependency compatibility.
- Broker communication.
- Runtime directory protection.
- Host-independent discovery.

Explicitly reproduce the previously demonstrated N6 scenarios using the new runtime.

Determine whether the non-packaged interpreter prevents the observed Store Python escape mechanism.

Do not claim that this resolves all possible process escapes or provides complete process containment.

Preserve the existing process pinning and escaped-process cleanup protections.

If qualification succeeds, adopt the managed runtime for appropriate NEXUS-controlled Python execution.

Preserve a tested rollback path.

## 3. Portable runtime management

Integrate the dedicated Python runtime into our permanent host-independent architecture.

The runtime must be independently discoverable, verifiable, maintainable and replaceable.

Use the protected Git runtime management approach where appropriate.

Maintain:

- Version identity.
- Source provenance.
- Licence information.
- Integrity records.
- Dependency manifest.
- Qualification evidence.
- Update and rollback procedures.

Do not hardcode assumptions specific to this workstation.

Do not introduce automatic runtime updates without appropriate authorization and compatibility verification.

## 4. Complete the security remediation mission

Proceed with the remaining gateway and security requirements:

- G6f device-bound pairing confirmation.
- G6h desktop pairing confirmation.
- Device renewal CLI.
- Outstanding adversarial regression tests.
- Independent security and architecture re-review package.
- Security findings register reconciliation.
- Operational audit updates.

Preserve the original independent review package unchanged.

For each finding, distinguish:

- Fully remediated.
- Remediated for restricted workers only.
- Partially mitigated.
- Outstanding.
- Deferred to appropriately provisioned Mode 2 hosts.

N1 remains open against Medium-integrity agents.

The restricted-workers profile must not be represented as fully qualified Mode 1.

Do not weaken security or silently downgrade requested execution profiles.

## 5. Close remaining runtime qualification gaps

Verify actual desktop-owned API startup and service recovery.

Establish whether NEXUS services survive the real termination of a development session when an appropriate opportunity arises.

Do not terminate healthy development sessions solely to manufacture this test.

Investigate the missing dlltool.exe Rust toolchain limitation using our research-first policy.

Determine whether an existing authorized toolchain component can resolve it.

Report any additional installation requirement before proceeding.

## 6. Resume the full NEXUS development roadmap

After completing the immediate security remediation and preparing the re-review package, resume the remaining product development and operational qualification.

Prioritize:

- Real Plan-mode approval.
- Real autonomous Goal completion.
- Supervisor and API recovery.
- Multi-project concurrency.
- Global worker capacity enforcement.
- Universal coding harness integration.
- ACP.
- Codex.
- Antigravity.
- Lightweight harness research, including Pi.
- Scalable local AI integration.
- Integrated engineering workspace.
- Native desktop and mobile visual acceptance.
- Remaining operational audit requirements.

Use the operational audit and expanded security requirements as the authoritative development scoreboard.

Resume effective parallel engineering with DeepSeek workers wherever appropriate.

Maintain non-overlapping assignments, principal review and evidence-based acceptance.

## 7. Permanent configuration

Preserve:

- Claude Opus 5.5: native Medium.
- DeepSeek Flash: native High.
- Existing authorized provider and authentication routes.
- Automatic reasoning escalation disabled.
- Fable disabled.
- Cloud-first development on this workstation.
- Hardware-independent local AI support for stronger computers.

Record this runtime authorization in the permanent owner mandate registry.

Continue autonomous development using independent technical judgment.

The Python runtime and specified dependencies are explicitly authorized. No NEXUS installer, push, distribution, administrator elevation, unrelated software installation, networking change or additional expenditure is authorized.
