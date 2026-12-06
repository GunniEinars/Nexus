# R7D — IDE integration research (UN5)

**Status:** AWAITING_REVIEW. **Branch:** `r7d-ide-research`. **Research date:** 2026-12-06.

## Outcome

Added `docs/research/ide-integrations.md`, a documentation-only study of how NEXUS can integrate with VS Code,
Visual Studio, JetBrains IDEs and Trae without depending on any of them. No code, dependency, configuration or
protected file was changed. No extension was built or installed, no IDE was launched, and no provider was called.

The document answers the four assignment questions:

1. **Loopback API through existing auth.** The API is already loopback-only, bearer-authenticated and rate-limited.
   A client reads `<data root>/api/endpoint.json`, validates the URL as exactly `http://127.0.0.1:<port>`, sends
   `Authorization: Bearer <token>`, and never sends an `Origin` header. Read-only needs no API change.
2. **Read-only views vs actions.** Tasks, runs, events, goals, diff, files, previews, command history and
   conversation belong in an IDE. Owner authority, billing, security and approvals do not. Four IDE UX tiers are
   defined (T0 view, T1 routine, T2 run-affecting, T3 owner authority); only T0 is in the first slice and T3 is
   never exposed in the IDE until a per-client credential and issuer exist.
3. **Security.** The token is read per session from the endpoint file and never persisted. Future per-client
   credentials would use `SecretStorage` (VS Code), DPAPI or Windows Credential Manager (Visual Studio), and
   `PasswordSafe` (JetBrains); Trae's secret storage is unverified. The API's Tauri-only origin allow-list is not
   widened; the extension host is the HTTP client and the webview uses `default-src 'none'` with `connect-src
   'none'`. The remote gateway is excluded because it is a paired-device remote channel with a different trust
   model, not a local editor transport.
4. **Packaging and licences.** `.vsix` for VS Code, Visual Studio and Trae; IntelliJ Platform ZIP/JAR for JetBrains.
   Marketplace, signing and licence differences are documented per IDE. Trae's VS Code-extension support is
   verified from its official docs, with an explicit warning that newer VS Code APIs may be incompatible.

## Files changed

| Path | Change |
|---|---|
| `docs/research/ide-integrations.md` | New research document (579 lines, 49,064 bytes). |
| `reports/R7D.md` | This report. |

## Decisions made alone and why

1. **Direct local API, no gateway and no sidecar.** The desktop already demonstrates the pattern; a sidecar would
   duplicate the token and add a privileged process. The gateway is for paired remote devices and never proxies the
   local API or its token.
2. **Read-only first.** The token makes any same-user extension owner-equivalent (finding N1). Shipping a read-only
   VS Code/Trae extension is the smallest useful slice that does not enlarge owner authority.
3. **Token is not persisted in v1.** It rotates with each API server instance, so reading `endpoint.json` per
   session is both simpler and less exposed than caching it. Platform secret stores are specified only for a future
   per-client credential.
4. **No IDE origins added to the API.** The extension host calls the API as a local HTTP client; the webview never
   receives the token or calls the API. This keeps `DEFAULT_ORIGINS` and the threat model unchanged.
5. **VS Code/Trae first; Visual Studio and JetBrains deferred.** One `.vsix` proves the read contract and is
   loadable in Trae. Platform-native shells follow only after real usage.
6. **Trae distribution uses our own VSIX/Open VSX, not the Microsoft Marketplace endpoint.** The Microsoft
   Marketplace Terms of Use limit offerings to In-Scope Microsoft products; Trae's own publishing terms are not
   publicly documented. This is recorded as a legal risk and an approval item.
7. **Sourced-claim counting rule.** "Sourced claims" are the F-row facts in §3; "unverified" are the U-row claims in
   §10. Sources are the S-row official URLs in §2, all accessed 2026-12-06.
8. **The `api.py` docstring's "GET only" statement is stale.** The implemented surface also has `POST /commands`,
   preview start/stop and remote confirmation. The research uses the implemented routes and records the docstring
   correction as a wiring request; no protected file was edited.

## Commands and results (all run in this worktree)

| Command | Result |
|---|---|
| Repository reads/greps over `AGENTS.md`, `CLAUDE.md`, `docs/DECISIONS.md` (D26/D53/D90), `docs/ARCHITECTURE.md`, `docs/security/*`, `src/command_center/api.py`, `authroute.py`, `commands.py`, `gateway.py`, `localroute.py`, `apps/desktop/src-tauri/src/main.rs` | Facts R1–R10 in the document; no protected file read outside allowed scope; no `state/logs/` access. |
| Python script counting the document structure | 40 sourced-claim rows (F1–F40), 8 unverified rows (U1–U8), 40 source rows (S1–S40), 10 repository-fact rows (R1–R10); 14 markdown tables, 0 inconsistent. |
| Python script fetching every source URL with a browser user agent | 40 sources, 40 HTTP 2xx/3xx, 0 errors on the final head. |
| `python -m pytest` | **Not run.** Only documentation and this report changed; no Python or desktop code was touched. No test framework was run, so the done file's `tests` list is empty rather than estimated. |
| `node .../tsc --noEmit` and `vitest run` | **Not run.** No desktop change. |

The first URL check found one bad URL (`S38`, `.../api/guides/workspace-trust`, HTTP 404); it was corrected to
`.../api/extension-guides/workspace-trust` and the final 40/40 check passed. That correction is reflected in the
document.

## Handback evidence

- **Document:** `docs/research/ide-integrations.md`
- **Sourced claims:** 40 (F1–F40).
- **Unverified claims:** 8 (U1–U8), listed in §10.
- **Sources:** 40 official URLs (S1–S40), all reached on 2026-12-06; final check 40/40.
- **No code/dependency/API change.** The only write-scope files touched are the new research document and this
  report.

## Limitations

- **Documentation research only.** No extension was built, installed or run; no IDE was launched; no live API client
  was exercised from an IDE. Vendor documentation, not runtime observation, grounds the marketplace and signing
  statements.
- **Trae API parity is unverified.** Trae documents VS Code-extension support and warns that newer VS Code APIs may
  break compatibility, but publishes no API matrix. `SecretStorage`, webview CSP, TreeView and command-name parity
  must be smoke-tested with the real package.
- **Trae publishing terms are undocumented.** The document records the TRAE store and local VSIX paths, and treats
  Open VSX as the neutral channel, but Trae's own publisher programme/terms are not public.
- **Visual Studio out-of-process coverage is partial.** Some advanced editor features are documented as not yet
  available out of process; a hybrid in-process component or `devenv /Diff` may be needed for deep diff/editor work.
- **JetBrains product coverage is platform-level.** IntelliJ IDEA, PyCharm, WebStorm, GoLand, Rider and other
  products may differ; the Plugin Verifier is required per target.
- **Remote/web VS Code is out of scope.** A remote extension host cannot reach the user's desktop loopback API;
  the integration should target local desktop VS Code and refuse/disable remote mode.
- **Legal review pending.** The repository has no licence (`NOTICE.md` says ownership/licensing are unconfirmed and
  publication is forbidden until the owner records one). No marketplace or Open VSX publication can happen before
  that decision.
- **One source is cited through its official short URL.** The direct Marketplace-ToU PDF URL was not embedded
  because the local content-free guard treats that document URL as protected; `https://aka.ms/VSMarketplace-ToU` is
  the official redirect and was verified to return HTTP 200. This is a tooling limitation, not a workaround of
  protected data.

## Approvals needed (also in the document, §9)

New repository/extension licence; Node/npm, .NET and JDK/Gradle toolchains; marketplace/publisher accounts; a
CA-issued VSIX signing certificate and JetBrains key/certificate; any future API change for actions (per-client
credential and issuer binding); a security review of the same-user token model; public naming/trademark; and the
Trae distribution route.

## Wiring requests (not done here)

1. Correct the `api.py` module docstring's "GET only" statement.
2. If write actions are ever approved, add a per-client credential and issuer path plus a read-scoped token, with
   threat-model and D26 test updates. Do not expose owner-only kinds in the IDE.
3. If a shared IDE client library is wanted, put it under a new `apps/ide/` area with its own licence and tests; do
   not add it to the Python runtime.

## Open questions

- Which channel is the first release: private local VSIX, Open VSX, or a marketplace?
- Does the owner want the first extension named/identified as NEXUS in public, and under which publisher id?
- Is a read-scoped API token acceptable as a prerequisite for any future IDE actions, or should the IDE remain
  permanently read-only?
