# Supply-chain record: OpenAI Codex CLI 0.174.0 (owner mandate AUTH8 §2; POL2)

Verified and installed by the NEXUS principal engineer on 2026-12-06. Research basis: `docs/research/codex.md`, which
is pinned to tag `rust-v0.174.0`.

| Check | Result |
|---|---|
| Publisher | OpenAI. The repository `github.com/openai/codex` is owned by the Organization `openai`. The release `rust-v0.174.0` ("0.174.0") was published 2026-12-04T02:05:06Z by `github-actions[bot]`; it is neither a draft nor a prerelease |
| Authoritative source | The GitHub release asset `codex-x86_64-pc-windows-msvc.exe`, the official standalone Windows x64 executable. No npm and no installer |
| Exact version | `codex --version` prints `codex-cli 0.174.0` |
| Integrity | SHA-256 `943ad74573ce3d54e8d052600ce1a43e2aeeba8b9622743915ec4505c94409c4` **equals the GitHub asset digest**. Size 377,832,240 bytes. The installed copy is identical |
| Signature | Authenticode **Valid**. Signer `CN="OpenAI OpCo, LLC", O="OpenAI OpCo, LLC", L=San Francisco, S=California, C=US`, issued by `Microsoft ID Verified CS AOC CA 03`, thumbprint `1C974B4A542713BBC06E79A2B49F8336B99D44C1`. The certificate is short-lived (until 2026-12-05) and the signature carries a Microsoft Public RSA Time Stamping Authority timestamp, so it stays valid after expiry. There is **no Sigstore bundle for the Windows binary** (bundles exist only for the Linux `bwrap` assets) |
| Licence | Apache-2.0 (repository licence). Use is subject to OpenAI's terms for ChatGPT-plan sign-in |
| Windows | Windows x64 console binary; runs on this host (Windows 11 Enterprise 26200) |
| Installation | User-local at `%USERPROFILE%\.nexus-tools\codex\0.174.0\codex.exe`, labelled Medium no-write-up (`S:AI(ML;OICI;NW;;;ME)`), so Low agents can execute it but not replace it. **No PATH, registry or shell change; no npm; no administrator rights** |
| Not installed | The Codex desktop app, `codex-windows-sandbox-setup` and `-service` (Codex's own Windows sandbox, which would need setup NEXUS does not use; NEXUS confines workers itself, D73/D78), `codex-app-server` and `codex-responses-api-proxy` |
| Run so far | `--version`, `login status` ("Not logged in") and `exec --help`, with `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL` unset. **No login and no inference** |
| Headless interface (from `exec --help`) | `--json` (JSONL events), `-m/--model`, `-s/--sandbox <mode>`, `-C/--cd <dir>`, `--skip-git-repo-check`, `--ephemeral`, `--output-schema <file>`. These match the R4D adapter's argv builder |
| Auth | The owner's interactive `codex login` (ChatGPT sign-in, browser). NEXUS classifies only through `codex login status` and **never reads `~/.codex/auth.json`**. An API-key login is refused (`api_key_route_not_authorized`) |
| Sessions and cancellation | `codex exec resume <id>` for continuation. No in-band cancel; cancellation goes through the NEXUS owned job (research §7) |
