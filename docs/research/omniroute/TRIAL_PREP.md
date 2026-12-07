# OmniRoute controlled-trial preparation (R14A)

Task R14A. Research-only. Written **2026-12-07**. Every URL below was fetched on that date unless a row says
otherwise. Nothing was installed, cloned, packed, run through `npx`, or called for inference; no account was created;
`npm view` was used for package metadata only. This note builds on `docs/research/omniroute/OMNIROUTE.md` and
`docs/research/omniroute/FREE_PROVIDERS.md`; it does not repeat their architecture, licence, provider-shortlist or
security-review material. It records what a controlled trial needs and what changed since those two notes.

Labels:

| Label | Meaning |
|---|---|
| **V** | Verified in the fetched file/page: the statement is in the cited source. |
| **D** | Documented by the project or provider, but not executed or source-verified here. |
| **U** | Unverified: not fetched, not visible, or contradictory. Do not treat as fact. |
| **NX** | This repository's own rule or code, cited as such. |

Line numbers refer to the file at the cited commit/tag, not to a local checkout.

> **No part of this note authorises an installation or a trial run.** The qualification in §6 is explicitly
> **not authorised** until the owner completes the account and credential steps in §6.1.

---

## 0. Bottom line

1. **The published artefact is cryptographically linked to the tagged source.** npm `latest` is `3.8.55`; its
   SHA-512 integrity matches the SLSA provenance subject exactly; the provenance says it was built by GitHub Actions
   from `refs/tags/v3.8.55` at commit `07315b10…`; that is the commit the annotated tag points at. This is stronger
   than the repository-field agreement recorded in `OMNIROUTE.md` §1.1 (**V**).
2. **The release tag object itself is unsigned.** The commit is GitHub-verified with a PGP signature, and the npm
   provenance is the independent build link, but the tag object is `unsigned` (**V**). Do not describe the tag as
   cryptographically signed.
3. **A user-local install is feasible without global npm and without build tools.** The package requires
   Node `>=22.22.2 <23 || >=24.0.0 <27`; its `postinstall` is designed to colocate bundled prebuilt native binaries
   rather than rebuild them (**V**). I did not run it on Windows, so the Windows result is **U**.
4. **STRICT_ZERO_COST is narrower than its name suggests.** At `release/v3.8.55` it is an opt-in filter on the
   **`auto` / `auto/*` virtual candidate pool only**. It does not cover explicit provider/model requests, stored
   custom combos, pre-routing model overrides, the global fallback, model discovery, embeddings, or management APIs
   (**V**, §3). It is useful as a defence-in-depth layer, not as the boundary.
5. **Groq is the better single free candidate for a bounded trial** than OpenRouter: no card on the Free plan, no
   training on inputs/outputs under the Services Agreement, 1,000 requests/day and 200,000 tokens/day per free model,
   tool support on all hosted models, and `openai/gpt-oss-120b` is already catalogued by OmniRoute as
   `recurring-daily`, `hardStopGuaranteed: true`, with a registered usage adapter (**V**). Its costs are US processing
   and a 30-day reliability/abuse log window unless ZDR is enabled.
6. **OpenRouter remains a fallback, not the first choice.** Its free catalogue is dynamic (11 `:free` models at fetch
   time, all advertising tool support), the daily cap depends on all-time credits, and its terms grant a broad
   content licence including anonymised sale; upstream providers may train on free variants (**V**, §4).
7. **Binding to `127.0.0.1` is necessary but does not keep the management API away from Low-integrity workers.**
   Windows Low integrity does not restrict loopback network access (NX D73/D74), so the admin password and the
   management credential must be separated from the worker, not merely bound to loopback (§5.3).
8. **Recommendation:** allow a single-owner, loopback-only, one-provider, one-free-model trial only after the owner
   completes §6.1. Put a NEXUS-side request guard in front of the gateway; do not rely on the gateway's `strict`
   label, `auto` name or the absence of a `:free` suffix.

---

## 1. Release identity

### 1.1 npm `latest`

Command run in this session (npm 11.19.1, Node 24.22.3):

```text
npm view omniroute version dist.integrity dist.tarball dist.shasum engines repository homepage --json
```

Output (abridged to the fields used here):

| Field | Value | Label |
|---|---|---|
| `version` | `3.8.55` | V |
| `dist.integrity` | `sha512-f89sxd2JND/6xqzLtot8p2tkbX+LEDUjhsLqEsTzy/3GA01YT412E9Y0y8XDUsaoLdspg3QdfWHbGB9dO2VcKw==` | V |
| `dist.tarball` | `https://registry.npmjs.org/omniroute/-/omniroute-3.8.55.tgz` | V |
| `dist.shasum` (SHA-1) | `5d296a2d81d8c534b0aa4b55e5f7d83ed8db2277` | V |
| `dist.fileCount` | `11531` | V |
| `dist.unpackedSize` | `342279933` bytes (about 326 MiB) | V |
| `engines.node` | `>=22.22.2 <23` or `>=24.0.0 <27` | V |
| `repository.url` | `git+https://github.com/cheaper-inference/OmniRoute.git` | V |
| publish time | `2026-12-06T15:18:58.601Z` | V |

`dist.signatures` also contains two npm registry signatures under key id
`SHA256:DhQ8wR5APBvFHLF/+Tc+AYvPOdTpcIDqOhxsBHRwC7U` (**V**).

Decoding the integrity value gives the SHA-512 hex
`7fcf6cc5dd89343ffac6accbb68b7ca76b646d7f8b10352386c2ea12c4f3cbfdc6034d584f8d7613d634cbc5c352c6a82ddb2983741d7d61db181f5d3b655c2b`.

### 1.2 GitHub release, tag and commit

| Field | Value | Label |
|---|---|---|
| Release | `v3.8.55`, id `471264753` | V |
| Release URL | `https://github.com/cheaper-inference/OmniRoute/releases/tag/v3.8.55` | V |
| `target_commitish` | `main` | V |
| `draft` / `prerelease` / `immutable` | `false` / `false` / `false` | V |
| Published | `2026-12-06T14:42:39Z` | V |
| Tag object | `dc272bfe1baa8171a375fb98dbb0a10e47d8e069` | V |
| Tag type / date | annotated tag / `2026-12-06T14:42:04Z` | V |
| Tag verification | `verified: false`, `reason: "unsigned"` | V |
| Tagged commit | `07315b10ac3293c54187b125a8041b097937bd19` | V |
| Commit verification | GitHub `verified: true`, `reason: "valid"` (PGP signature) | V |
| Commit date | `2026-12-06T05:44:37Z` | V |

The tag object is an **annotated but unsigned** tag. The commit it points at is signed and GitHub-verified. The npm
provenance resolves to the same commit, which is the meaningful supply-chain link (**V**).

### 1.3 npm provenance and sigstore attestation

`npm view` reports `dist.attestations.url` =
`https://registry.npmjs.org/-/npm/v1/attestations/omniroute@3.8.55` with `provenance.predicateType` =
`https://slsa.dev/provenance/v1` (**V**). Fetching that public registry URL returned **two** attestations:

1. `https://github.com/npm/attestation/tree/main/specs/publish/v0.1` — the npm publish attestation; its DSSE statement
   names `pkg:npm/omniroute@3.8.55` with sha512
   `7fcf6cc5…655c2b` and the npm registry.
2. `https://slsa.dev/provenance/v1` — SLSA provenance; the DSSE statement has the same subject digest and these
   build facts (**V**):
   - `buildType` = `https://slsa-framework.github.io/github-actions-buildtypes/workflow/v1`;
   - workflow repository = `https://github.com/cheaper-inference/OmniRoute`;
   - workflow ref = `refs/tags/v3.8.55`;
   - workflow path = `.github/workflows/npm-publish.yml`;
   - resolved dependency = `git+https://github.com/cheaper-inference/OmniRoute@refs/tags/v3.8.55`,
     `gitCommit` = `07315b10ac3293c54187b125a8041b097937bd19`.

Both bundles carry transparency-log entries and inclusion promises; the SLSA bundle carries a certificate rather than
a raw public key. This is a sigstore-style keyless attestation bundle, not a detached PGP signature (**V**).

The subject sha512 hex equals `base64_decode(dist.integrity)` exactly. The resolved commit equals the commit the
GitHub tag points at. That is the strongest available statement: **the npm tarball's subject digest, the npm
provenance and the tagged GitHub commit agree** (**V**).

### 1.4 Exact verification steps the owner can run before installing

These are **owner commands**. I ran only the `npm view` and public-registry GETs described above; I did not download
the tarball, install, or run `npm audit signatures`.

1. **Re-read the metadata.**
   ```powershell
   npm view omniroute@3.8.55 version dist.integrity dist.tarball dist.attestations --json
   ```
   Compare `version`, `dist.integrity` and `dist.tarball` byte-for-byte with §1.1. Any difference is a stop.

2. **Check the attestation subject.**
   ```powershell
   curl.exe -sS https://registry.npmjs.org/-/npm/v1/attestations/omniroute@3.8.55
   ```
   Expect two predicates (npm publish v0.1 and SLSA provenance v1). Decode the DSSE payload and confirm:
   - both subjects are `pkg:npm/omniroute@3.8.55` with sha512 `7fcf6cc5…655c2b`;
   - the SLSA `externalParameters.workflow.ref` is `refs/tags/v3.8.55`;
   - `resolvedDependencies[0].digest.gitCommit` is `07315b10ac3293c54187b125a8041b097937bd19`.

   A small Node one-liner can do this without installing anything:
   ```powershell
   node -e "const https=require('https');https.get('https://registry.npmjs.org/-/npm/v1/attestations/omniroute@3.8.55',r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{for(const a of JSON.parse(d).attestations){const s=JSON.parse(Buffer.from(a.bundle.dsseEnvelope.payload,'base64'));console.log(a.predicateType,s.subject)}})} )"
   ```

3. **Check the tag and commit.**
   ```powershell
   git ls-remote https://github.com/cheaper-inference/OmniRoute.git refs/tags/v3.8.55
   curl.exe -sS https://api.github.com/repos/cheaper-inference/OmniRoute/git/tags/dc272bfe1baa8171a375fb98dbb0a10e47d8e069
   curl.exe -sS https://api.github.com/repos/cheaper-inference/OmniRoute/git/commits/07315b10ac3293c54187b125a8041b097937bd19
   ```
   The tag must resolve to the same tag object; the tag object's `object.sha` must be the commit above; the commit's
   `verification.verified` must be `true`. Do **not** require the tag object itself to be signed; it is not (§1.2).

4. **Check the tarball digest (downloads, does not install).**
   ```powershell
   curl.exe -L https://registry.npmjs.org/omniroute/-/omniroute-3.8.55.tgz -o omniroute-3.8.55.tgz
   (Get-FileHash .\omniroute-3.8.55.tgz -Algorithm SHA512).Hash.ToLower()
   ```
   The result must equal the hex value in §1.1. Delete the downloaded file afterwards if it is not needed.

5. **After the user-local install** (§2), verify the installed copy:
   ```powershell
   npm audit signatures --prefix "$env:USERPROFILE\.nexus-tools\omniroute\3.8.55"
   npm ls --prefix "$env:USERPROFILE\.nexus-tools\omniroute\3.8.55" omniroute
   ```
   Expect `omniroute@3.8.55` and no signature/attestation failure. `npm audit signatures` requires an npm version
   that supports it and a lockfile with integrity metadata; this is why the install must use `--save-exact`, not a
   manual extraction.

6. **Record the decision.** Pin `3.8.55` by exact version in the install command and in the trial record; reject
   `latest` and any floating range. A provenance check proves **what source was built**, not that the source is safe;
   the risk review in `OMNIROUTE.md` §4 still applies (**V/U**).

---

## 2. User-local installation without global npm

All steps in this section are **owner actions**. None were run here. Commands are written for Windows `cmd.exe`;
PowerShell equivalents are obvious. Do not use `npm install -g`, `winget`, `choco`, `msiexec` or any elevation.

### 2.1 Prerequisites

| Item | Requirement | Label |
|---|---|---|
| Node.js | `>=22.22.2 <23` or `>=24.0.0 <27` (`engines.node`) | V |
| npm | Any npm shipped with a supported Node; the install below uses npm 11.19.1 here only as the metadata client | V/U |
| Disk | About 326 MiB unpacked for the package alone, plus the data directory and logs | V |
| Build tools | None expected: `postinstall` colocates bundled prebuilt native binaries; it does not rebuild them | V/D |
| Playwright browsers | **Not installed** by `npm install`; do not run `npx playwright install` for this trial | D |
| Administrator rights | None; the install is under the user profile | NX (AGENTS.md rule 2) |

The package's `optionalDependencies` include `better-sqlite3`, `keytar`, `onnxruntime-node`, `sqlite-vec`,
`@huggingface/transformers`, `@atjsh/llmlingua-2` and `wreq-js`; `sharp` is a required dependency. The `postinstall`
comment says the npm package ships a standalone build with native modules already compiled and the script
"colocates" them; "no rebuild or build tools needed" (**V**, `scripts/build/postinstall.mjs:6-13`). It still runs a
`postinstall` script, so installation is not side-effect-free (**V**, `package.json` scripts). I did not run it, so the
Windows outcome is **U**.

### 2.2 Exact install commands

```bat
set "OMNIROUTE_VER=3.8.55"
set "OMNIROUTE_HOME=%USERPROFILE%\.nexus-tools\omniroute\%OMNIROUTE_VER%"
mkdir "%OMNIROUTE_HOME%"
cd /d "%OMNIROUTE_HOME%"
npm init -y
npm install --prefix "%OMNIROUTE_HOME%" --save-exact --omit=dev --no-audit --no-fund omniroute@%OMNIROUTE_VER%
```

Notes:

- `--prefix` keeps the package and its tree under `%OMNIROUTE_HOME%`; `--save-exact` writes the exact pin; no global
  prefix, no PATH change, no service.
- Do **not** add `--ignore-scripts`: the `postinstall` colocation is part of how the prebuilt native modules become
  usable. If the owner wants to inspect the script first, read
  `node_modules\omniroute\scripts\build\postinstall.mjs` after the install and before the first start; do not run the
  server as a way to "see what happens".
- The package's own `uninstall` script exists; a normal `npm uninstall` will run it. Use the documented removal in
  §2.7 rather than leaving a half-removed tree.
- The npm CLI may print an update notice; that is the npm client, not OmniRoute. Set `NO_UPDATE_NOTIFIER=1` for the
  install shell if desired.

### 2.3 First-run files and locations

Set a dedicated data directory before the first start:

```bat
set "OMNIROUTE_DATA=%USERPROFILE%\.nexus-tools\omniroute\%OMNIROUTE_VER%\data"
set "DATA_DIR=%OMNIROUTE_DATA%"
mkdir "%OMNIROUTE_DATA%"
```

| Path | What it is | Label |
|---|---|---|
| `%DATA_DIR%\storage.sqlite` | Primary SQLite database (WAL mode); connections, keys, logs | D/V |
| `%DATA_DIR%\.env` | CLI-generated `STORAGE_ENCRYPTION_KEY` on first storage-touching run | V |
| `%DATA_DIR%\logs\application\app.log` | Application log when file logging is on (default `APP_LOG_TO_FILE=true`) | D |
| `%DATA_DIR%\call_logs\` | Request/response payload artifacts when call-log capture is enabled | D |
| `%USERPROFILE%\.omniroute\runtime\` | Native-runtime warm-up location for `better-sqlite3` | D/V |

If `DATA_DIR` is unset, the default is `~/.omniroute/` (on Windows `%USERPROFILE%\.omniroute`) (**V**, ENVIRONMENT
line 89). For the trial, always set `DATA_DIR` explicitly so removal is unambiguous.

The CLI generates a 32-byte hex `STORAGE_ENCRYPTION_KEY` on the first run that touches storage and writes it to
`%DATA_DIR%\.env`; it refuses to auto-generate a new key if `storage.sqlite` already exists (**V**,
`bin/omniroute.mjs:296-358`). Back the key up in the owner's password manager before storing any provider credential.
If the key is lost, the encrypted fields cannot be decrypted.

### 2.4 Bind to loopback only

Set **all** of these in the process environment before `omniroute serve`:

```bat
set "HOST=127.0.0.1"
set "HOSTNAME=127.0.0.1"
set "API_HOST=127.0.0.1"
set "LIVE_WS_HOST=127.0.0.1"
```

Why all four:

- `HOST` is used by the Next.js dev/start server (default `0.0.0.0`) (**V**, ENVIRONMENT line 200; guard lines 43-64).
- `HOSTNAME` is the Next standalone entrypoint's bind variable; Docker sets it to `0.0.0.0` (**V**, guard lines
  48-50). Setting it to loopback prevents a standalone-mode surprise.
- `API_HOST` is the separate `/v1` listener when `API_PORT` is used (default `0.0.0.0` at 3.8.55) (**V**, ENVIRONMENT
  line 171). This is a change from the older `INFERENCE_AUTH_POSTURE.md` wording that said `API_HOST` defaulted to
  `127.0.0.1`; at the fetched 3.8.55 tag both `HOST` and `API_HOST` default to `0.0.0.0` (**V**, line 171 and line
  200). Treat the old R12A row as superseded.
- `LIVE_WS_HOST` is the live dashboard WebSocket (default `127.0.0.1`; set it explicitly) (**V**, ENVIRONMENT line
  183).

`REQUIRE_API_KEY` defaults to `false`; the boot guard only **warns** when a non-loopback bind has no key, and never
refuses to start (**V**, `nonLoopbackApiKeyGuard.ts:1-7, 27-37`). Set `REQUIRE_API_KEY=true` as well (§5.1).

Verification the owner runs after start:

```bat
netstat -ano | findstr ":20128"
netstat -ano | findstr ":20129"
```

Both listening addresses must be `127.0.0.1` (or `[::1]`), never `0.0.0.0` or `[::]`. A second machine on the LAN must
not be able to connect. Do not use a reverse proxy to "fix" a non-loopback bind; fix the bind.

### 2.5 Disable telemetry and update checks

```bat
set "OMNIROUTE_NO_UPDATE_NOTIFIER=1"
set "OTEL_METRICS_EXPORTER=none"
set "OBSERVABILITY_METRICS_ENDPOINT_ENABLED=false"
set "OMNIROUTE_DISABLE_CONVERSATION_TRACKING=1"
```

| Variable | Effect | Label |
|---|---|---|
| `OMNIROUTE_NO_UPDATE_NOTIFIER` | Suppresses the once-per-24h npm update check and the exit notice | V (`bin/omniroute.mjs:374-381`; ENVIRONMENT line 631) |
| `OTEL_METRICS_EXPORTER=none` | Disables OTLP metrics push (opt-in; off by default) | V (ENVIRONMENT line 1144) |
| `OBSERVABILITY_METRICS_ENDPOINT_ENABLED=false` | Keeps `GET /metrics` off (default false) | V (ENVIRONMENT line 1146) |
| `OMNIROUTE_DISABLE_CONVERSATION_TRACKING=1` | Stops conversation-history collection | V (ENVIRONMENT line 359) |

None of the 178 dependency, optional-dependency and dev-dependency names in the root `package.json` matches a known
analytics SDK (PostHog, Segment, Sentry, Amplitude, Mixpanel, Datadog, New Relic, OpenTelemetry, Bugsnag, Rollbar,
LogRocket, FullStory, Heap). That is an inference from the manifest, not a full source audit (**V/U**). The update
notifier contacts the npm registry with the package name/version; disabling it is the only outbound non-provider call
this note found in the fetched CLI.

### 2.6 Request and prompt logging off

```bat
set "APP_LOG_TO_FILE=false"
set "ENABLE_REQUEST_LOGS=false"
```

- `ENABLE_REQUEST_LOGS` is documented as an override of the dashboard request-log setting (**D**, ENVIRONMENT line
  1108). I did not source-verify every write site.
- `APP_LOG_TO_FILE=false` keeps the application log on stdout instead of writing
  `%DATA_DIR%\logs\application\app.log` (**D**, ENVIRONMENT line 1098).
- Even with request logging "off", `call_logs` rows may still carry metadata. The reliable payload control is a
  **no-log API key** plus the per-request header `x-omniroute-no-log: true`; the header strips `request_body`,
  `response_body`, summaries and pipeline artifacts, while the row keeps timestamp/model/provider/status/duration/
  token counts (**V**, COMPLIANCE lines 136-175).
- Default retention is 7 days for `call_logs`/`proxy_logs`/`request_detail_logs`, with a 100,000-row cap; the cleanup
  pass runs on server startup (**V**, COMPLIANCE lines 78-134).
- After the trial, the owner can purge request history through the dashboard's Request Logs action
  (`POST /api/settings/purge-request-history`, management auth) or by removing the dedicated `DATA_DIR`
  (**V**, COMPLIANCE lines 128-131). This is an owner action; agents do not delete the data directory.

### 2.7 Start, stop and clean removal

**Start** (owner, foreground; no browser):

```bat
cd /d "%OMNIROUTE_HOME%"
node_modules\.bin\omniroute.cmd serve --no-open --headless
```

`serve` is the default command; `--headless` avoids the Electron/tray path; `--no-open` avoids launching a browser
(**V**, `bin/cli/commands/serve.mjs:87-113`). Use `--daemon` only if the owner understands that OmniRoute's own PID
file then owns the process; NEXUS does not.

**Stop** (owner):

```bat
node_modules\.bin\omniroute.cmd stop
```

The CLI's stop path reads its PID file, otherwise falls back to the port, verifies that the listener's command line
looks like OmniRoute, and refuses to kill a foreign process on the port (**V**, `bin/cli/commands/stop.mjs:18-21,
40-63, 181-195`). This is the **only** stop path for the trial. Agents must not use `taskkill`, `Stop-Process`, `kill`
or any ad-hoc termination (NX AGENTS.md rule 1; D1/D33/D34).

**Clean removal** (owner, after `stop`):

```bat
cd /d "%OMNIROUTE_HOME%"
npm uninstall --prefix "%OMNIROUTE_HOME%" omniroute
cd /d "%USERPROFILE%\.nexus-tools\omniroute"
rmdir /s /q "3.8.55"
```

Remove the dedicated data directory last (or after archiving the evidence the owner wants to keep). There is no
global package, no service, no machine PATH entry and no registry change to undo. The package's `uninstall` script
may run during `npm uninstall`; do not delete the tree while a server is running.

### 2.8 Owner-action checklist

| # | Owner action | Evidence to keep |
|---|---|---|
| 1 | Verify §1.4 steps 1-4 | Saved command output with the integrity/commit match |
| 2 | Create `%USERPROFILE%\.nexus-tools\omniroute\3.8.55` and install | `npm ls` showing `omniroute@3.8.55` |
| 3 | Set `DATA_DIR` and start once to generate `.env` | `storage.sqlite` and `.env` exist; key backed up |
| 4 | Set the loopback and telemetry/logging variables | `netstat` output showing only loopback |
| 5 | Create the admin password and the inference key | Password in password manager; key in the NEXUS secret store, not a file |
| 6 | Connect Groq with the free key and pin one model | Connection id and model id recorded |
| 7 | Enable strict mode and disable global fallback | `GET /api/settings` (owner) or dashboard screenshot |
| 8 | Run the synthetic task and record measurements | NEXUS-owned log, not the gateway's dashboard claim |
| 9 | Stop, purge, uninstall, remove data | Stop output and removal confirmation |

---

## 3. STRICT_ZERO_COST at `release/v3.8.55`

### 3.1 What the document says

The file `docs/routing/STRICT_ZERO_COST.md` at `release/v3.8.55` is front-matter version 3.8.50, last updated
2026-08-20 (**V**, lines 1-5). Its own summary:

- It is **opt-in, off by default**: `settings.freeAccessPolicy !== "strict"` leaves every `auto/*` candidate pool
  byte-identical (**V**, lines 9-12).
- It is a stricter sibling of `hidePaidModels`; it checks the free-model catalogue, the provider's hard-stop
  guarantee, a registered usage adapter, and a live per-connection `SAFE` state (**V**, lines 30-63).
- It evaluates **each connection** of a multi-account candidate and rewrites `allowedConnectionIds` to the verified
  `SAFE` subset (**V**, lines 65-88).
- It caches quota readings for the existing `autoRefreshProviderQuotaInterval` (default 180 s), fails closed on a
  cache miss, and invalidates on a 402/403/quota-exhausted response (**V**, lines 97-109).
- `excludeTosAvoid` is described as default `false` (**D**, lines 111-117 and 165); the code at 3.8.55 actually
  defaults it to `true` (**V**, `src/lib/db/settings.ts:340-342`). This is a documentation/code mismatch. It does not
  affect Groq, whose curated `tos` is `"caution"` and which is therefore not excluded.

### 3.2 What the source does

The filter is implemented in `open-sse/services/autoCombo/strictZeroCostFilter.ts`. Key facts:

- `classifyStrictZeroCostCandidate()` returns `not-in-catalog`, `regime-not-free`, `no-hard-stop`,
  `contradictory-noauth`, `exhausted`, `state-unknown` or `no-connection` (**V**, lines 215-274).
- The keyless shortcut is valid only when the candidate really arrived through the synthetic no-auth connection; a
  keyless-catalogued model reached through a real connection is excluded unless it separately carries
  `hardStopGuaranteed: true` (**V**, lines 223-245).
- A multi-account candidate is narrowed to the connections whose cached state is fresh, `SAFE`, and above the
  threshold; `autoStrategy.ts` then intersects `allowedConnectionIds` before choosing a connection (**V**, filter
  lines 247-273, 297-366; `autoStrategy.ts:339-361`).
- The pool-level filter returns the pool unchanged when `enabled` is false or nothing was excluded (**V**, lines
  297-366).

The only production call site I found in the fetched dispatch path is `buildPreparedPool()` in
`open-sse/services/autoCombo/virtualFactory.ts`:

- `buildPreparedPool` is the builder for **every `auto/*` candidate pool** (**V**, lines 741-851; the comment at
  772-774 says "every `auto/*` candidate pool").
- `strictZeroCostOn = settings.freeAccessPolicy === "strict"`; `enabled: strictZeroCostOn && !skip` (**V**, lines
  803-811).
- The filter runs before the pool is turned into combo targets; the resulting `combo.targets` are the filtered
  candidates (**V**, lines 812-826, 853-855; targets at 1219-1230).

`createVirtualAutoCombo()` returns the stored combo unchanged when the model is not `auto`/`auto/*` and does not
enter the virtual factory (**V**, `src/sse/handlers/autoRouting.ts:102-108, 137-143`). The reserved namespace is
exactly `auto` or `auto/...`, case-insensitive (**V**, `src/shared/constants/autoComboNames.ts:1-8`).

### 3.3 Does it apply to each surface?

| Surface | Applies? | Evidence | Label |
|---|---|---|---|
| **Automatic routing** (`auto`, `auto/*`) | **Yes**, to the virtual candidate pool | `buildPreparedPool` is the only strict call site in the fetched dispatch path; `createVirtualAutoCombo` is entered only for the reserved namespace | V |
| **Explicit provider/model request** (e.g. `groq/openai/gpt-oss-120b`) | **No** | `createVirtualAutoCombo` returns the stored combo unchanged when `isAutoRouting` is false; the strict filter is never constructed | V |
| **Stored custom combo** (a user-defined combo, including a combo whose strategy is `auto`) | **No** | `resolveChatCombo` returns the stored combo and `handleComboChat` runs it; no `strictZeroCostFilter` call appears in the fetched chat/combo path. `autoStrategy.ts` has no strict reference | V/U |
| **Fallback inside an `auto/*` combo** | **Yes**, while the combo's targets are the filtered candidates | Targets come from the filtered pool; the combo moves only among its own targets | V |
| **Global fallback after a combo is exhausted** (`settings.globalFallbackModel`) | **No** | `chat.ts` calls `handleSingleModelChat(..., fallbackModel, ...)` after a 502/503, without re-entering the strict pool | V |
| **Emergency fallback for a direct request** (default NVIDIA free model) | **No** (and it is disabled for combo targets) | `chat.ts` sets `emergencyHopAllowed = !providerFailoverPending && !comboName`; the default is a free NVIDIA model but the path is not strict-filtered | V |
| **Retries within the same target/connection set** | **Yes**, if the target's `allowedConnectionIds` was narrowed | `autoStrategy` intersects the target allowlist; account retries stay inside the target's connections | V |
| **Anthropic-style `/v1/messages`** | **Yes for an `auto` model**, because it delegates to `handleChat` | `messages/route.ts` imports `handleChat` and calls it; the same auto routing applies | V |
| **`/v1/responses`** | **Yes for an `auto` model**, same reason | `responses/route.ts` delegates to `handleChat` | V |
| **`/v1/embeddings`** | **No** | Separate handler, direct model; no auto pool and no strict filter | V |
| **Multiple connections of one provider** | **Yes** in the `auto` pool; each connection is checked and the allowlist is narrowed | Filter lines 65-88, 247-273; `autoStrategy.ts:339-361` | V |
| **Model discovery (`GET /v1/models`)** | **No** | Catalogue filtering uses `hidePaidModels` and the model-exposure list, not `freeAccessPolicy` | V |
| **Management/admin APIs** | **No** | Separate auth and route layer; the strict filter is an inference-pool filter | V/D |

**Interpretation.** "STRICT_ZERO_COST applies to automatic routing" is true only for the built-in `auto`/`auto/*`
virtual pool. Any layer that rewrites the model before auto detection, or any caller that names an exact model, is
outside it. This is the central trial finding.

### 3.4 Gaps where a paid route could still be reached

Line references are to the fetched 3.8.55 files.

| Gap | What happens | Evidence |
|---|---|---|
| **G1. Explicit model id** | A caller sends a paid model id (or a model with a paid connection) and pays; strict never runs. | `autoRouting.ts:102-108, 137-143` |
| **G2. Stored custom combo** | A custom combo can contain any targets; the combo path does not pass through `buildPreparedPool`. | `chat.ts:1099-1104, 1258`; no strict call in `combo/autoStrategy.ts` |
| **G3. Pre-routing overrides** | Task-aware routing, web-search routing and reasoning routing run **before** `resolveAutoRoutingState`; they can rewrite `auto` to a concrete model, bypassing the pool. | `chat.ts:1039-1076, 1096-1101` |
| **G4. Global fallback** | After a combo returns 502/503, `settings.globalFallbackModel` is called as a single model, without strict checks. If the owner configures a paid model and a paid connection, it can be billed. | `chat.ts:1378-1418` |
| **G5. Emergency fallback** | A direct request with a 402/billing/quota error can hop to the configured emergency model (default NVIDIA) exactly once. Combo targets are excluded from this hop, so this is mostly a direct-request gap. | `chat.ts:2925-2930`; `open-sse/services/emergencyFallback.ts:41-44` |
| **G6. Model discovery** | `/v1/models` can advertise paid models under strict; a client can then send an explicit id (G1). | `src/app/api/v1/models/catalog.ts:484-506, 1122-1126` |
| **G7. Embeddings / specialty endpoints** | `/v1/embeddings` has no auto pool and no strict filter; a paid embedding model is a direct request. | `src/app/api/v1/embeddings/route.ts:46-98` |
| **G8. Keyless shortcut and catalogue metadata** | A `keyless` entry reached through a real connection is excluded, but the pass depends on curated `freeType`/`hardStopGuaranteed` facts and a usage adapter. A wrong catalogue entry or a missing adapter changes the result. | Filter lines 223-245; doc lines 35-63 |
| **G9. Quota-reader blind spots** | The filter trusts `getUsageForProvider()`'s extracted percentage; a provider whose payload lacks `quotas.*.remainingPercentage`/`.total`/`.remaining` is `UNKNOWN` and excluded. That is fail-closed, but it can also exclude the only free model. | `freeAccessQuota.ts:94-133` |
| **G10. Admin/settings change** | `PUT /api/settings` (management auth) can set `freeAccessPolicy` to `off`, change `globalFallbackModel`, or add a paid connection. The strict filter is only as good as the settings and connections at request time. | `STRICT_ZERO_COST.md:158-166`; `MANAGEMENT-AUTH.md:41-60` |
| **G11. No documented attribution header at 3.8.55** | The fetched strict doc documents candidate exclusions and the candidate listing, but it does **not** document `X-OmniRoute-*` attribution headers. The caller may not be able to prove the actual upstream from the response; provider-native `model` or a gateway log is needed, else fail closed. | `STRICT_ZERO_COST.md` (full file); U for headers |
| **G12. Free-tier change after the audit** | `hardStopGuaranteed` is a curated fact (e.g. "no payment method on file"), not a live contract. A provider can change terms; the trial must re-audit before each window. | Doc lines 51-58; `freeModelCatalog.data.ts:270-282` |

### 3.5 Negative controls the trial must run

Each control is designed to **fail closed without spending**. The test account must have exactly one free provider
connection (Groq) and **no paid provider connection and no payment method**. Any 200 from a paid route is a stop.

| Id | Control | Expected fail-closed result |
|---|---|---|
| **NC1** | Send an explicit paid model id (a model with no connection) through the gateway. | 4xx (no credential/model), no upstream request. This proves strict does not protect explicit requests; the NEXUS guard must refuse before the call. |
| **NC2** | Create a stored combo whose target is a paid model with no connection; request the combo. | Combo fails at credential lookup; no bill. This proves custom combos are outside strict. |
| **NC3** | Enable a task-aware/web-search/reasoning override to a paid model with no connection while requesting `auto`. | The override is attempted/fails; no bill. This proves pre-routing can leave the strict pool. |
| **NC4** | Configure `globalFallbackModel` to a paid model with no connection and force a 502/503 (e.g. an invalid free connection). | Fallback attempt fails at credential lookup; no bill. Prefer a **static** control: assert the setting is empty and the NEXUS launcher refuses a non-empty value. |
| **NC5** | Send a direct free-model request that returns 402/billing/quota and inspect the emergency hop. | No paid model is configured; the hop either does not happen or hits a free NVIDIA model. Record the actual target. |
| **NC6** | `GET /v1/models` under strict; check whether paid models are advertised. | Paid models may be present (the gap). The NEXUS client must reject any id outside the pinned allowlist. |
| **NC7** | `POST /v1/embeddings` with a paid embedding model and no connection. | 4xx credential/model; no bill. This proves embeddings are outside strict. |
| **NC8** | Add a second Groq connection with an exhausted or invalid key; run the synthetic task. | `GET /v1/auto-combo/{channel}/candidates` shows only the SAFE connection in `allowedConnectionIds`; the task uses the SAFE connection; no additional spend. |
| **NC9** | Request a free-catalogue model with no usage adapter or `hardStopGuaranteed` unset. | Candidate listing shows `state-unknown` or `no-hard-stop`; the candidate is not dispatched. |
| **NC10** | Use the inference key against a management route (e.g. `PUT /api/settings`). | 403 `API key lacks 'manage' scope`; no change. If a worker has an admin credential, the boundary has already failed. |
| **NC11** | Inspect a keyless-catalogued model reached through a real connection. | It is excluded (not given the keyless shortcut) unless it separately has `hardStopGuaranteed: true`. |
| **NC12** | Every trial response: compare the reported upstream model/provider to the pinned id. | Exact match required. Missing attribution or a different model = stop. |

The controls that need a live 5xx are optional; the **static** assertion (empty `globalFallbackModel`, no paid
connections, no `manage` key in the worker, no custom combos) is mandatory before the first request. NC3 and NC4
require temporarily enabling a setting; run them only if the owner explicitly authorises that change, and restore
the setting immediately. A control that would require a paid connection is **not run**; it is recorded as untested
rather than risked.

---

## 4. OpenRouter and Groq

The detailed provider shortlist is in `FREE_PROVIDERS.md`. This section records the trial-relevant answers and the
deltas found on 2026-12-07. Prices and limits are a snapshot, not a contract.

### 4.1 Comparison table

| Question | OpenRouter (`:free` variants) | Groq (Free plan) |
|---|---|---|
| **Free entitlement** | Free-model variants are ids ending `:free`; a separate catalogue entry with its own pricing/context/endpoints. Daily cap depends on **all-time credits purchased**: <10 → 50 requests/day; ≥10 → 1,000/day; 20 requests/minute either way. **V** (limits page; FAQ) | Free plan limits per model; for the coding candidates: 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD; `gpt-oss-120b`/`gpt-oss-20b` 131,072 context / 65,536 output; `qwen/qwen3.8-27b` 131,072 / 16,384. **V** (rate limits; models) |
| **Recurring?** | Yes while the account exists and the free variant is offered; the daily counter is per **UTC day**. The credit threshold is all-time, not a monthly purchase. **V** (limits page: `free_model_daily_requests` "current UTC day") | Yes, recurring daily; the per-response `x-ratelimit-reset-requests` header reports the window. The exact daily clock is not printed on the fetched page (U). **V/U** |
| **Account / card** | Account required. Getting started says create an account and add credits; a card is not explicitly required for free-model-only use on the fetched pages. Payment methods listed: major cards, Alipay, USDC. **Card requirement: U.** **V/U** | Free account; a payment method is required only to upgrade from Free to Developer. The Free plan has no payment method on file per the catalogue's cited billing FAQ. **V/D** |
| **At the limit: stop or billable?** | A 429 stops the free request. **A `models` fallback array can bill**: if a `:free` model is listed with paid fallbacks, the next target is billed at its own price. Use only `:free` ids or `openrouter/free`. **V** (free-variant page) | 429 Too Many Requests; no payment method on the Free plan, so no overage charge. Upgrading is an explicit plan change. **V/D** |
| **Iceland / EEA** | No country block found on the fetched pages. Privacy policy says data may be transferred to the US/outside the EEA/UK under adequacy decisions or SCCs; users must be 18+. EU in-region routing is a Business feature described in `FREE_PROVIDERS.md`; I did not re-fetch that page here (U in this note). **V/U** | No country exclusion found on the fetched pages. Customer data is retained in Google Cloud Platform buckets in the United States; the Services Agreement has regional terms for Saudi Arabia, not an EEA block. Explicit Iceland eligibility is **U**. **V/U** |
| **Third-party gateways** | No gateway-specific clause found in the fetched terms. The account holder is responsible for all activity/charges under the account and API credentials; the terms prohibit using proxies/VPNs to reach Restricted Models or circumventing safeguards. A single-owner local gateway is not expressly addressed; a multi-user/resale gateway needs legal review. **V/U** | The Services Agreement allows integrating the APIs into a Customer Application and making them available to End Users, but prohibits reselling/leasing the Account and selling/reselling/sublicensing the Cloud Services except with Groq's express approval. A single-owner gateway is contemplated; a shared/resold gateway is not. **V** (Services Agreement 3.1, 3.2, 6.3(c)) |
| **Data / training** | OpenRouter says it does zero logging of prompts/completions unless opted in, and does not train on inputs/outputs. Upstream providers may retain/train; free variants are more likely to sit on training-permitted providers. The terms grant a broad licence that includes logging/storing, debugging distribution, and licensing/selling **anonymised** User Content; ZDR/Safety Retention/Retention-and-Training are the three tiers. **V** | Groq does not retain inference requests by default; up to 30 days for reliability/abuse unless ZDR; usage metadata always retained. The Services Agreement says Groq is not permitted to use Inputs/Outputs for training or fine-tuning unless the customer explicitly grants permission. **V** |
| **Request/token/context limits** | 20 RPM; 50 or 1,000 RPD depending on all-time credits. Per-model context/pricing varies; check the live model entry. There is no single global context limit. **V** | 30 RPM / 1,000 RPD / 8,000 TPM / 200,000 TPD for the free coding models; 131,072 context; max completion 65,536 (gpt-oss) or 16,384 (qwen3.8-27b). **V** |
| **Free coding-capable models with tool calling** | 11 `:free` entries at fetch time, all advertising `tools` in `supported_parameters` (e.g. `nvidia/nemotron-3.5-lightning:free` 1M context, `google/gemma-4-31b-it:free` 262k, `recursive/flint-v1.1:free` 262k, `scaledown/toolcall:free` 1M, `liquid/lfm-3-1.7b:free` 262k). Catalogue metadata only; coding quality not benchmarked. **V/U** | `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`; all hosted Groq models support tool use per the tool-use page (local/remote; parallel varies). **V** |
| **Quota reset** | Free-model daily counter resets per UTC day. **V** | Per-response `x-ratelimit-reset-requests`; exact clock not stated on the fetched page. **V/U** |

### 4.2 OpenRouter details the trial needs

- **The free catalogue is live.** At fetch time `GET https://openrouter.ai/api/v1/models` returned 11 ids ending
  `:free`; all 11 listed `tools` in `supported_parameters`, with zero prompt/completion price. The list changes.
  Do not freeze it in code; pin one exact id for the trial and re-check it on the day (**V**).
- **`openrouter/free` is a random router, not a pin.** It filters by requested capabilities and selects a free model
  at random; the response `model` reports the selected model (**V**, free-router doc). It is unsuitable for a
  no-substitution policy.
- **Paid fallback is the trap.** A `:free` model in a `models` fallback array can be followed by a paid model, and
  that fallback is billed (**V**, free-variant page). The trial must send exactly one model id and no `models` array.
- **Terms licence is broader than the marketing summary.** The privacy page says OpenRouter does not train on
  Inputs/Outputs; the terms still grant a licence that includes logging/storing, debugging distribution, and
  licensing/selling anonymised User Content, subject to account settings/ZDR (**V**). Treat this as a data-handling
  difference from Groq, not a training difference.
- **No gateway clause found.** The terms do not mention "gateway" in the fetched text; they do prohibit proxy/VPN
  access to Restricted Models and circumvention of safeguards (**V/U**). A single-owner gateway should be discussed
  with OpenRouter if it is used for anything beyond the owner's own account.

### 4.3 Groq details the trial needs

- **Free plan is not a trial credit.** The rate-limit page prints a Free Plan Limits table and a separate Developer
  Plan table (**V**). The billing FAQ says a payment method is needed to **upgrade**, not to stay Free (**V**).
- **No training by Groq.** The Services Agreement says Groq is not permitted to use Inputs/Outputs for training or
  fine-tuning unless the customer explicitly grants permission or instructs it; Customer Data remains the customer's
  (**V**). The "Your Data" page separately says inference requests are not retained by default, with up to 30 days for
  reliability/abuse unless ZDR (**V**).
- **Gateway use is allowed for a Customer Application, not for resale.** Section 3.1 grants the right to integrate the
  APIs into a Customer Application and make them available to End Users; 3.2 says the Customer may not resell or lease
  access to its Account; 6.3(c) prohibits selling/reselling/sublicensing/transferring the Cloud Services except with
  Groq's express approval (**V**). A single-owner local gateway is within 3.1; a shared gateway that sells access is
  not.
- **Iceland/EEA.** No country exclusion was found on the fetched pages; data is retained in US GCP buckets; the
  Services Agreement's regional section names Saudi Arabia, not the EEA. Explicit Iceland eligibility is **U**.
- **Free coding model for the trial.** `openai/gpt-oss-120b` is a coding-capable model, supports tool use, has
  131,072 context / 65,536 output, and is in OmniRoute's free catalogue as `recurring-daily`,
  `hardStopGuaranteed: true`, `tos: "caution"` (**V**, `freeModelCatalog.data.ts:270-282`). A Groq usage adapter is
  registered (**V**, `usage/fetcherProviders.ts:134-135`; dispatch at `usage.ts:324-326`).

### 4.4 Deltas and conflict notes

- **`API_HOST` default.** `OMNIROUTE.md`/`FREE_PROVIDERS.md` predate the 3.8.55 ENVIRONMENT table; at 3.8.55 both
  `HOST` and `API_HOST` default to `0.0.0.0` (**V**, ENVIRONMENT lines 171, 200). The older `INFERENCE_AUTH_POSTURE.md`
  wording that `API_HOST` defaults to `127.0.0.1` is stale for this tag.
- **`excludeTosAvoid` default.** The strict doc says default `false`; the code says `true` (**V**, settings lines
  340-342). The code wins for behaviour. Groq is `caution`, not `avoid`, so this does not block the proposed trial.
- **Attribution headers.** R12A recorded `X-OmniRoute-*` headers from the strict doc; the 3.8.55 strict doc I fetched
  does not document them (**U** in this note). Do not build the trial's attribution check on an undocumented header;
  use the provider-native response and the candidate listing, and fail closed if neither proves the route.
- **OpenRouter free catalogue.** The 11 ids above are the 2026-12-07 snapshot; the older note's DeepSeek/Llama/Qwen
  examples are documentation examples, not a current pinned list. Do not copy them into a config without re-checking.

---

## 5. Security configuration for the trial

### 5.1 Loopback and inference auth

Set `HOST=127.0.0.1`, `HOSTNAME=127.0.0.1`, `API_HOST=127.0.0.1`, `LIVE_WS_HOST=127.0.0.1`, and
`REQUIRE_API_KEY=true` (§2.4). The last one matters because `REQUIRE_API_KEY` defaults to `false`, and the startup
guard only warns on a non-loopback bind without a key (**V**, guard lines 1-7, 27-37; ENVIRONMENT line 244). With
`REQUIRE_API_KEY=false`, an invalid bearer degrades to anonymous instead of rejecting, so a junk-key probe is not a
valid test (**D**, INFERENCE_AUTH_POSTURE lines 49-51).

Probe inference, not `/v1/models`: a `401` from the catalogue only proves the dashboard login is required; a `401`
from `POST /v1/chat/completions` is the inference gate (**D**, INFERENCE_AUTH_POSTURE lines 9-47). The trial's owner
should run both probes and record which one answered.

### 5.2 Admin password and API-key scope

- Set a strong `INITIAL_PASSWORD` before the first start, or use the `omniroute-reset-password` binary afterwards.
  `INITIAL_PASSWORD` is applied only while no password is saved and is stored as a bcrypt hash; the well-known
  `CHANGEME` placeholder is explicitly warned about (**V**, `src/lib/auth/managementPassword.ts:56-68, 105-148`;
  ENVIRONMENT line 60). Remove the variable from the environment after the password is saved if the owner does not
  need it for recovery.
- Create **one inference key** for Kilo. It must have **no `manage` and no `admin` scope**: an ordinary inference key
  cannot call management routes, and management routes answer 403 (**V**, MANAGEMENT-AUTH lines 10-22, 54-60,
  143-145).
- If the owner needs automation, create a separate `oma_live_…` access token with the smallest scope (`read` for GETs,
  `write` for changes, `admin` only when unavoidable). Do not put that token in the worker environment or in Kilo's
  config (**V**, MANAGEMENT-AUTH lines 41-60, 79-92, 154-162).
- The trial's Kilo custom provider should hold only the inference key. The admin password stays with the owner.

### 5.3 Keeping the management API away from restricted workers

Low integrity is a **write**-oriented Windows control. In this repository's Mode 1 design:

- A Low child is denied read and write on a no-read-up/no-write-up (NWNR) folder; it can work in a Low folder and
  cannot write an unlabelled Medium folder (**NX**, D73/D74; `lowil.py` tests).
- It is **not** guaranteed to block reading unlabelled user files, and it does **not** block network or localhost
  access (**NX**, D73). `~\.dcc` is not labelled in `mode1-preview`, so a Low worker can still read the API token and
  state (**NX**, D74).
- Therefore a loopback bind (`127.0.0.1`) does **not** make the management API unreachable to a Low worker on the
  same host. The worker can open a TCP connection to `127.0.0.1:20128` exactly as the owner can.

What this means for the trial:

| Control | What it blocks | What it does not block |
|---|---|---|
| Low integrity + NWNR labels | Writes to Medium/NWNR state; reads of labelled no-read-up state | Loopback TCP; reading unlabelled Medium files; same-user process/handle access |
| Loopback bind | Off-box network access | A local Low worker |
| `REQUIRE_API_KEY` + inference-only key | Anonymous inference; management calls from that key | A worker that has the admin password or a manage-scoped token |
| Separate admin password | Casual reuse of the inference key for management | A worker that can read the password out of an unlabelled `.env` or environment |

**Consequences:**

1. Put `%DATA_DIR%` and its `.env` outside any path a Low worker can read; if Mode 1 is used, label the data
   directory no-read-up/no-write-up before the first credential is stored. Until the repository's state-labelling
   migration is applied, do not claim this is enforced.
2. Do not put the admin password, the `oma_live_` token or the `STORAGE_ENCRYPTION_KEY` in the worker's environment,
   Kilo config, prompt, or a file under the worker's clone.
3. Keep the inference key in the NEXUS secret store and inject it only into the client process that needs it.
4. If the trial requires a **true** boundary (not a cooperative one), run OmniRoute under a separate Windows user or
   a VM (Mode 2). A loopback bind plus Low integrity is not that boundary. Requesting administrator rights, a service,
   or a machine firewall change is out of scope (NX AGENTS.md rule 2).

### 5.4 Credential storage and encryption

- Provider credentials and API keys are stored in `%DATA_DIR%\storage.sqlite`; sensitive fields are encrypted with
  **AES-256-GCM**, key derived by **scrypt** from `STORAGE_ENCRYPTION_KEY` with the static salt
  `omniroute-field-encryption-v1`; the stored envelope is versioned (`enc:v1:iv:ciphertext:tag`) (**V**,
  `src/lib/db/encryption.ts:2-41, 271-282, 409-431`).
- If `STORAGE_ENCRYPTION_KEY` is unset, the helpers pass plaintext through; production logs a loud warning but the
  application still starts (**V**, encryption lines 7-8, 356-417). The CLI generates a 32-byte hex key on first use
  and writes it to `%DATA_DIR%\.env` (**V**, `bin/omniroute.mjs:296-358`).
- **Correction to the ENVIRONMENT table.** ENVIRONMENT line 99 describes `STORAGE_ENCRYPTION_KEY` as "AES key for
  full SQLite database encryption at rest". The implementation is **field-level** encryption, not full-database
  encryption (**V**, encryption lines 2-8). The same disk holds the key in `.env`; an attacker who can read both the
  database and `.env` can decrypt the fields. OS-level ACLs, not the database, are the remaining boundary.
- The key is not recoverable if lost. Back it up in the owner's password manager; never commit it, paste it into a
  report, or put it in the trial repository.

### 5.5 Logging, telemetry and data retention

| Control | Setting | Label |
|---|---|---|
| Application log to file | `APP_LOG_TO_FILE=false` | D |
| Detailed request logs | `ENABLE_REQUEST_LOGS=false`; dashboard setting off | D |
| Per-key payload opt-out | Create the Kilo key with `"noLog": true` (management auth) | V |
| Per-request payload opt-out | Send `x-omniroute-no-log: true` on every trial request | V |
| Retention | `CALL_LOG_RETENTION_DAYS=7` default; 100,000-row cap | V |
| Update check | `OMNIROUTE_NO_UPDATE_NOTIFIER=1` | V |
| OTLP push | `OTEL_METRICS_EXPORTER=none` | V |
| Metrics endpoint | `OBSERVABILITY_METRICS_ENDPOINT_ENABLED=false` | V |
| Conversation tracking | `OMNIROUTE_DISABLE_CONVERSATION_TRACKING=1` | V |

Even with all of these, `call_logs` metadata rows may exist (timestamp, model, provider, status, duration, token
counts). Treat `%DATA_DIR%` as sensitive, restrict it to the owner, and purge it after the trial. The `noLog` flag
does not suppress administrative audit events (login, provider changes, MCP calls) (**V**, COMPLIANCE lines
136-160).

### 5.6 Threat notes specific to the trial

- The package's `postinstall` runs code at install time; the provenance check in §1.4 is the mitigation, not a
  guarantee. Read the script before the first start if the owner wants a second look.
- The gateway can import consumer web sessions and OAuth/subscription credentials. **The trial must not enable any
  of them**; `OMNIROUTE.md` §4.3 already records why. The trial connection list is Groq only.
- The gateway can spawn embedded sidecars (9Router, CLIProxyAPI) and a Playwright browser pool. Do not enable the
  desktop app or browser-transport providers for the trial; the free Groq API path is a plain HTTPS executor.
- No service is installed (`install --service` is not used). The owner starts and stops it explicitly; NEXUS never
  owns its process lifetime.

---

## 6. Bounded qualification proposal

> **Status: NOT AUTHORISED.** This proposal is not a request to run now. It becomes eligible only after the owner
> completes §6.1 and explicitly authorises the trial. Until then, no account, key, install or request is created.

### 6.1 Owner prerequisites (accounts and credentials)

| # | Owner action | Why |
|---|---|---|
| 1 | Create a Groq account and a Groq API key on the **Free** plan; do not add a payment method. | The free plan is the only provider connection; no card means a paid route cannot be billed. |
| 2 | Create the OmniRoute admin password (`INITIAL_PASSWORD`) and store it in the owner's password manager. | The admin API is the highest-value credential. |
| 3 | Create one inference-only API key with `noLog: true`; put it in the NEXUS secret store. | Kilo uses this; it cannot manage the gateway. |
| 4 | Complete §1.4 verification and §2 install. | Pin the artefact and the exact version. |
| 5 | Create exactly one Groq connection; no other provider connections, no cookie/OAuth providers, no custom combos. | Removes paid and ToS-risk routes before the first request. |
| 6 | Set `freeAccessPolicy: "strict"`, `hidePaidModels: true`, `globalFallbackModel: ""`, and keep `excludeTosAvoid` at its code default. | Enables the narrow guard and removes the global fallback gap. |
| 7 | Disable task-aware routing, web-search routing and reasoning routing (or leave them with no target override). | They run before auto detection and can leave the strict pool. |
| 8 | Confirm `GET /v1/models` shows the pinned Groq id and record the exact id. | The model id must be copied from the instance, not from memory. |

If any of these is impossible, stop. Do not substitute a paid connection, a custom combo or a different model to
"make it work".

### 6.2 One Kilo custom-provider configuration

Use the same shape as this repository's `src/command_center/localroute.py` OpenAI-compatible template, but with the
gateway base URL and **one** model. Illustrative YAML (verify against the installed Kilo config schema; this was not
executed):

```yaml
providers:
  omniroute:
    npm: "@ai-sdk/openai-compatible"
    options:
      baseURL: "http://127.0.0.1:20128/v1"
      apiKey: "<NEXUS secret reference, not the literal key>"
    models:
      "groq/openai/gpt-oss-120b":
        name: "Groq GPT-OSS 120B via OmniRoute (free trial)"
        tool_call: true
        limit:
          context: 131072
          output: 65536
```

Rules:

- The Kilo provider name is `omniroute`; the **gateway model id** is the exact string OmniRoute lists. The registry
  entry is provider `groq`, model `openai/gpt-oss-120b` (**V**, `providers/registry/groq/index.ts:3-24`); the
  gateway's public id is expected to be `groq/openai/gpt-oss-120b`. Confirm it from `GET /v1/models` before pinning.
- **The coding task uses this explicit id.** That is deliberate: it is the only way to guarantee the model the
  worker sees, and it also records the fact that STRICT_ZERO_COST does **not** apply to an explicit request. The
  strict-mode gate is checked separately (§6.6, Phase A) with an `auto` request whose API-key model allowance contains
  only this id. Do not use the coding task's success as evidence that strict mode works; it exercises a different
  path.
- Do not use `auto`, `auto/*`, `openrouter/free`, a combo name, a `models` fallback array, or a second model in the
  **coding-task** Kilo config. Kilo must send exactly one model id for the task. The only `auto` requests in the
  trial are the declared Phase A gate probe and the separately declared NC3 negative-control probe.
- The NEXUS-side provider allowlist must include `omniroute` (an owner-authority change, outside this research task)
  and must still enforce the pinned-model rule at dispatch. The prefix check alone is insufficient because the
  gateway chooses the upstream (**NX**, `OMNIROUTE.md` §5.1; D72).
- Do not add OpenRouter as a second connection in the same trial. If OpenRouter is ever tested, it is a separate
  window with its own pinned `:free` id and no fallback array.

### 6.3 One synthetic task

Run in a dedicated scratch folder, never a real project or protected source:

```text
%USERPROFILE%\.nexus-tools\omniroute\trial-work\
  src\calc.py
  tests\test_calc.py
```

The task: fix a deliberately failing `pytest` assertion in `calc.py`, using at most three model turns. The worker must
read one file, edit one file and run the test. No client data, no credentials, no network beyond the gateway.

### 6.4 Measurements

Record from the **NEXUS-owned** log and the gateway response, not from the gateway's dashboard claim:

| Measurement | How |
|---|---|
| Phase A gate result | Candidate listing reasons; the single `auto` probe's reported model/provider and quota headers |
| Phase B task result | `pytest` exit code and pass/fail count on the final scratch tree |
| Tool-call validity | Schema-valid tool calls / attempted calls, from the harness log |
| Latency | Time to first token and total wall time |
| Tokens | Provider-reported usage and the response's usage fields |
| Cost | Must be 0; record any provider price evidence and any 402/billing keyword |
| Quota | `x-ratelimit-remaining-requests` / `-tokens` and `x-ratelimit-reset-*`; reconcile with the daily budget |
| Route | Reported upstream model/provider; candidate listing `freeAccessExclusion` before the request |
| Failure mode at quota | Clean 429 stop vs substitution vs paid call |
| Interventions | Restarts, manual retries, owner actions |

### 6.5 Stop conditions

Stop the whole run immediately if any of these occurs:

1. any request is billed, or a paid model is reported, or a 402/billing response appears;
2. any response lacks attribution, or reports a model/provider other than the pinned one;
3. any **coding-task** request uses `auto`, a combo, a fallback array, or a model outside the pinned id; the single
   declared Phase A `auto` probe is the only exception and is recorded separately;
4. any provider ToS is implicated (cookie/OAuth/subscription path, resale/shared access);
5. more than 10 task failures, more than 2 hours, or more than the pre-agreed token budget;
6. the gateway cannot be stopped cleanly by the owner's `omniroute stop` (report; do not kill it);
7. the management credential or admin password is observed in a worker-accessible location.

### 6.6 Controls to run before the first coding request

The trial has **two phases**. Phase A checks the strict-mode gate and the negative controls; Phase B runs the
synthetic coding task on the explicit pinned model. Do not merge the evidence.

**Phase A — strict-mode gate (read-only plus one declared `auto` probe).**

1. The static controls in §3.5: no paid connections, no custom combos, empty `globalFallbackModel`, no
   `manage`/`admin` key in the worker, task/web-search/reasoning overrides disabled.
2. Restrict the inference key's model allowance to the pinned Groq id, so the `auto` pool has only that candidate.
3. `GET /v1/auto-combo/{channel}/candidates` with strict on: every candidate either `SAFE` or excluded with a
   known reason; the pinned Groq id is present and `SAFE`.
4. Send **one** `auto` probe (the only `auto` request in the trial). Record the candidate listing, the reported
   upstream model, and the quota headers. If the response is not the pinned model, stop. This is the only evidence
   that strict mode was actually exercised.
5. `GET /v1/models`: record whether paid models are advertised (expected: they may be). The NEXUS guard must refuse
   any id outside the pinned allowlist.
6. Management probe: the inference key against `PUT /api/settings` must be 403.

**Phase B — synthetic coding task (explicit pinned id).**

7. Inference probe: `POST /v1/chat/completions` without a key must be 401; with the inference key and the explicit
   pinned id must succeed.
8. Run the synthetic task. This request is an explicit model request: STRICT_ZERO_COST does not apply to it. Its
   guard is the NEXUS-side pinned-model check. If the response's model is not the pinned id, stop.

### 6.7 Rollback

1. Owner runs `omniroute stop` and records the output.
2. Owner purges request history and removes the dedicated `DATA_DIR`.
3. Owner runs `npm uninstall` in the prefix and removes `%USERPROFILE%\.nexus-tools\omniroute\3.8.55`.
4. Owner revokes the Groq key and the OmniRoute inference key.
5. NEXUS records the result and removes `omniroute` from any trial-only provider allowlist. No global package, service
   or registry entry exists to undo.

---

## Sources

All URLs accessed **2026-12-07** unless stated. `npm view` is a command, not a URL. Raw GitHub files are at
`release/v3.8.55`; the tag and the branch both resolve at this date.

| Id | URL | What it supports |
|---|---|---|
| S1 | `npm view omniroute version dist.integrity dist.tarball dist.shasum engines repository homepage --json` | npm `3.8.55`, integrity, tarball, shasum, engines, repository |
| S2 | https://registry.npmjs.org/-/npm/v1/attestations/omniroute@3.8.55 | npm publish v0.1 + SLSA provenance v1 subjects, workflow ref, commit, transparency log |
| S3 | https://api.github.com/repos/cheaper-inference/OmniRoute/releases/tags/v3.8.55 | Release `v3.8.55`, target `main`, publish time |
| S4 | https://api.github.com/repos/cheaper-inference/OmniRoute/git/ref/tags/v3.8.55 | Tag object `dc272bf…`, annotated tag |
| S5 | https://api.github.com/repos/cheaper-inference/OmniRoute/git/tags/dc272bfe1baa8171a375fb98dbb0a10e47d8e069 | Tag unsigned, tagged commit `07315b10…` |
| S6 | https://api.github.com/repos/cheaper-inference/OmniRoute/git/commits/07315b10ac3293c54187b125a8041b097937bd19 | Commit date and GitHub PGP verification |
| S7 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/docs/routing/STRICT_ZERO_COST.md | Strict mode scope, classification, per-connection checks, exclusions, enabling |
| S8 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/autoCombo/strictZeroCostFilter.ts | Filter implementation, reasons, keyless rule, pool filter |
| S9 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/autoCombo/freeAccessQuota.ts | Quota cache, extraction, invalidation |
| S10 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/autoCombo/virtualFactory.ts | `buildPreparedPool`, strict wiring, auto targets |
| S11 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/combo/autoStrategy.ts | `allowedConnectionIds` intersection |
| S12 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/sse/handlers/autoRouting.ts | Non-auto bypass, virtual combo creation |
| S13 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/shared/constants/autoComboNames.ts | `auto`/`auto/` reserved namespace |
| S14 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/sse/handlers/chat.ts | Pre-routing overrides, auto detection, global fallback, emergency hop |
| S15 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/app/api/v1/messages/route.ts | `/v1/messages` delegates to `handleChat` |
| S16 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/app/api/v1/responses/route.ts | `/v1/responses` delegates to `handleChat` |
| S17 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/app/api/v1/embeddings/route.ts | Embeddings direct handler, no auto pool |
| S18 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/app/api/v1/models/catalog.ts | Catalogue filters `hidePaidModels`/exposure, not strict |
| S19 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/lib/db/settings.ts | `freeAccessPolicy: "off"`, `excludeTosAvoid: true`, defaults |
| S20 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/config/freeModelCatalog.data.ts | Groq free entries, `hardStopGuaranteed`, `tos`, evidence comments |
| S21 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/usage/fetcherProviders.ts | Groq usage adapter registered |
| S22 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/services/usage.ts | Groq usage dispatch |
| S23 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/lib/startup/nonLoopbackApiKeyGuard.ts | Non-loopback warning only; `0.0.0.0` default |
| S24 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/docs/reference/ENVIRONMENT.md | `HOST`/`API_HOST`/`PORT`/`REQUIRE_API_KEY`/`DATA_DIR`/logging/telemetry defaults |
| S25 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/docs/security/INFERENCE_AUTH_POSTURE.md | `/v1/models` vs inference auth; invalid bearer degrades to anonymous |
| S26 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/src/lib/db/encryption.ts | Field-level AES-256-GCM, scrypt static salt, plaintext passthrough |
| S27 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/docs/security/COMPLIANCE.md | Retention, `noLog`, per-request header, purge |
| S28 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/docs/guides/MANAGEMENT-AUTH.md | Management vs inference credentials, scopes, 403s |
| S29 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/package.json | Engines, scripts, dependencies, optional native modules |
| S30 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/scripts/build/postinstall.mjs | Prebuilt native colocation, no rebuild |
| S31 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/bin/omniroute.mjs | Key generation, `.env`, update notifier |
| S32 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/bin/cli/commands/stop.mjs | Identity-checked stop path |
| S33 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/bin/cli/commands/serve.mjs | `serve`, `--headless`, `--no-open`, ports |
| S34 | https://raw.githubusercontent.com/cheaper-inference/OmniRoute/release/v3.8.55/open-sse/config/providers/registry/groq/index.ts | Groq provider id `groq`, model `openai/gpt-oss-120b` |
| S35 | https://openrouter.ai/docs/api-reference/limits | Free-model caps, 20 RPM, UTC daily counter, 429 |
| S36 | https://openrouter.ai/docs/guides/routing/model-variants/free | `:free` variant; paid fallback billed |
| S37 | https://openrouter.ai/docs/guides/routing/routers/free-router.md | `openrouter/free` random selection, response `model` |
| S38 | https://openrouter.ai/docs/faq | Free-model caps, credits, payment methods, zero logging, training/ZDR |
| S39 | https://openrouter.ai/privacy | EEA/US transfers, SCCs, upstream training, 18+ |
| S40 | https://openrouter.ai/terms | Account/credential responsibility, broad content licence, restricted-model/proxy rules |
| S41 | https://openrouter.ai/api/v1/models | 11 `:free` ids, tool support, context, zero price (snapshot) |
| S42 | https://console.groq.com/docs/rate-limits | Free-plan RPM/RPD/TPM/TPD table, 429, reset headers |
| S43 | https://console.groq.com/docs/models | Context/output limits and model ids |
| S44 | https://console.groq.com/docs/tool-use/overview | All hosted models support tool use; local/remote/MCP |
| S45 | https://console.groq.com/docs/your-data | No retention by default, 30-day reliability logs, ZDR, US GCP |
| S46 | https://console.groq.com/docs/billing-faqs | Payment method only to upgrade; downgrade path |
| S47 | https://console.groq.com/docs/legal/services-agreement | No training; Customer Application/End Users; no resale/lease; regional terms |
| S48 | https://groq.com/terms-of-use | Website ToU only; GroqCloud governed by the Services Agreement |
| S49 | `docs/DECISIONS.md` D72/D73/D74 (this repository) | Low-integrity guarantees and non-guarantees; Mode 1 preview limits |
| S50 | `docs/research/omniroute/OMNIROUTE.md`, `FREE_PROVIDERS.md` (this repository) | Prior R12A study; architecture, licence, provider shortlist |

**Not fetched / unverified in this note:** whether OpenRouter requires a card for free-model-only signup; the exact
OpenRouter EU in-region routing page (the Business feature is recorded from the prior `FREE_PROVIDERS.md`, not
re-fetched here); Groq's exact daily quota reset clock; OmniRoute's Windows install result (not run); OmniRoute's
attribution headers at 3.8.55 (the fetched strict doc does not document them); every OmniRoute management route's
scope enforcement (the `MANAGEMENT-AUTH.md` design is documented, not exhaustively source-audited); a repository-wide
search for any un-fetched `strictZeroCostFilter` caller (GitHub code search required authentication; I checked the
fetched dispatch path only); and any OpenRouter free model's coding quality (catalogue metadata only).

---

## Decisions made alone (for the report)

- **Groq `openai/gpt-oss-120b` is the single pinned free model for the proposal**, not an OpenRouter `:free` id: it
  is the only candidate that is simultaneously in OmniRoute's curated free catalogue with `hardStopGuaranteed: true`,
  has a registered usage adapter, has a verified no-card Free plan, and has an explicit no-training clause in the
  provider contract. OpenRouter is documented as an alternative, not a second connection.
- **The trial must use a NEXUS-side guard**; the strict filter is treated as defence in depth, because the source
  proves it does not cover explicit models, custom combos, pre-routing overrides, global fallback, discovery,
  embeddings or management APIs.
- **No live negative control may use a paid connection.** Controls that would require one are recorded as untested;
  the static controls and no-credential attempts are the safe substitutes.
- **`API_HOST` is treated as `0.0.0.0` at 3.8.55**, overriding the older `INFERENCE_AUTH_POSTURE.md` wording; the
  fetched ENVIRONMENT table and guard source agree.
- **The `excludeTosAvoid` documentation default is treated as stale**; the code default `true` is the behaviour, and
  Groq's `caution` verdict is unaffected.
- **The strict doc's missing attribution headers are treated as a gap**, not filled from the older R12A note. The
  trial must fail closed if the response/candidate listing cannot prove the route.
