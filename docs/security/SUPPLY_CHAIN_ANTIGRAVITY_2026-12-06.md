# Supply-chain record: Antigravity CLI `agy` 1.5.25 (owner mandate APPR4 §2, decision #16; POL2)

Verified and installed by the NEXUS principal engineer on 2026-12-06. Research basis: `docs/research/antigravity.md`.

| Check | Result |
|---|---|
| Publisher | Google LLC (Authenticode signer: `CN=Google LLC, O=Google LLC, L=Mountain View, S=California, C=US`, EV "Private Organization", thumbprint `607A3EDAA64933E94422FC8F0C80388E0590986C`, valid to 2027-04-10) |
| Signature | `Get-AuthenticodeSignature`: **Valid**. The chain goes to `DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1`, with a timestamp from `DigiCert SHA256 RSA4096 Timestamp Responder 2026 1` |
| Authoritative source | The official installer `https://antigravity.google/cli/install.ps1` was read but **not executed**. It names the manifest at `https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/windows_amd64.json` |
| Exact version | The manifest on 2026-12-06 says `version: "1.5.25"`, the same as the R2E research note. `agy --version` prints `1.5.25` |
| Artifact | `https://storage.googleapis.com/antigravity-public/antigravity-cli/1.5.25-4542227695927296/windows-x64/cli_windows_x64.exe`, 281,153,824 bytes |
| Integrity | SHA-512 `e1fed5a7e87a1235822a3714f898481bffa0597be98fa72bc6b1fce7e31930daf1b0d47c1d6ba949202d8853862551b3c9ab382d7c935a7af0e1d0bbc646f2e5`. It **matches** the manifest and the research note, and the installed copy is identical. SHA-256 `c6b97f2ed1745ebca73357ef7299e16f65f03dc36e60a7e1a6c26121e0d6e954` |
| Installation | User-local at `%USERPROFILE%\.nexus-tools\agy\1.5.25\agy.exe`, labelled Medium no-write-up (`S:AI(ML;OICI;NW;;;ME)`), so Low agents can execute it but cannot replace it |
| Not done | The `irm \| iex` installer and `agy install` were not run. There is no PATH change, no shell-profile edit, no registry change and no administrator elevation. Auto-update is off for every NEXUS run (`AGY_CLI_DISABLE_AUTO_UPDATE=true`); `agy update` is never called |
| Run so far | Only `agy --version` and `agy --help`, with auto-update disabled and `GEMINI_API_KEY`, `GOOGLE_API_KEY` and `AGY_ADC_AUTH` unset. **No login and no inference** |
| Licence and terms | A proprietary Google binary. Terms per research §7.1: driving the unmodified harness through headless mode or ACP is permitted; using its tokens directly or acting as a model proxy is not; data may be human-reviewed. A private install only, no redistribution |
| Windows | Windows x64 console binary; runs on this host (Windows 11 Enterprise 26200) |

## Findings from `agy --help` that bind the adapter (in addition to D90)

- **`agy usage`** ("Show account quota usage") is the **entitlement check** before any run. If it fails or shows no
  remaining quota, the adapter refuses with `entitlement_unverified` or `entitlement_exhausted`, and nothing is
  started.
- **`--settings`** takes per-session settings that are never saved. Every NEXUS run passes
  `{"useG1Credits": false}`, so AI-credit overage cannot be enabled for a NEXUS run even if the saved settings
  change.
- **Forbidden flags** (refused by the adapter):
  - `--dangerously-skip-permissions`;
  - `--remote-agent`: remote agents are a different execution and billing surface;
  - `--remote-control`, and the `remote-control` and `mic-serve` subcommands: network exposure of this machine;
  - `update` and `install`.
- **Headless:** `-p/--print` with `--output-format stream-json`, `--print-timeout`, `--effort`, `--model`, `--mode`,
  and `--conversation/--continue` for resume. ACP is available as `agy acp`.

## Auth route (APPR4 §2)

- **Allowed:** personal Google account OAuth only, completed by the owner (`docs/operations/OWNER_LOGIN_HARNESSES.md`).
- **Forbidden:** `GEMINI_API_KEY` or `GOOGLE_API_KEY`, ADC (`AGY_ADC_AUTH`), `modelProvider: gemini`, Google Cloud
  pay-as-you-go, AI-credit overages and any paid fallback.
- **Before the owner's login, NEXUS refuses every `agy` run** (`not_logged_in`).
