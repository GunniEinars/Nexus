# Owner login instructions: Antigravity (`agy`) and Codex (APPR4 §2–§3)

NEXUS never authenticates on your behalf and never reads credential contents. Each harness is refused until you
have completed its login yourself and NEXUS has verified the route without running inference.

## 1. Antigravity CLI (`agy` 1.5.25): ready for your login

**Installed:** `%USERPROFILE%\.nexus-tools\agy\1.5.25\agy.exe`. It is verified Google LLC-signed, with SHA-512
matching the official manifest (`docs/security/SUPPLY_CHAIN_ANTIGRAVITY_2026-12-06.md`). It is not on PATH.

**Before you start:**
- Use your **personal Google account**, not a Workspace account; Workspace gets only a "Starter Quota".
- Make sure these variables are **not** set in the window you use: `GEMINI_API_KEY`, `GOOGLE_API_KEY`,
  `AGY_ADC_AUTH`.

In a normal PowerShell window (your own, not a NEXUS terminal):

```powershell
Remove-Item Env:GEMINI_API_KEY, Env:GOOGLE_API_KEY, Env:AGY_ADC_AUTH -ErrorAction SilentlyContinue
$env:AGY_CLI_DISABLE_AUTO_UPDATE = "true"
& "$HOME\.nexus-tools\agy\1.5.25\agy.exe"
```

1. The first interactive start opens the Google sign-in in your browser. Sign in with your personal account and
   accept only the standard consent.
2. **Do not** enable "AI Credit Overages" (leave it at **Never**), Google Cloud billing or a Gemini API key.
3. When the CLI shows its prompt, **do not send a prompt**: that would be inference. Type `/quit` (or press Ctrl+C
   twice) to leave.
4. Optional: check your quota with `& "$HOME\.nexus-tools\agy\1.5.25\agy.exe" usage`. This is not inference.

The token is stored in Windows Credential Manager by `agy` itself. NEXUS does not read it.

**Then tell the principal engineer "agy login done".** NEXUS will:
- run only `agy usage` to verify the entitlement;
- refuse every run if the route is not personal OAuth, if `useG1Credits` or overages are enabled, if an API key or
  ADC is present, or if quota is exhausted or cannot be verified;
- pass `--settings {"useG1Credits": false}` on every run;
- start the first bounded qualification run only after that check passes.

## 2. Codex CLI: needs an installation decision first

Codex is **not installed** on this host. APPR4 authorizes adapter work without authentication; DEC2 authorizes
investigating the ChatGPT-account route. **Installing Codex itself has not been authorized.** The adapter (R4D) is
built and tested against fixtures meanwhile.

To proceed, the principal engineer needs your decision:

> Authorize installation of the official OpenAI Codex CLI, version **0.174.0** (the version the research and
> fixtures are pinned to: tag `rust-v0.174.0`), user-local, after verification of publisher, source, integrity and
> signatures. No global npm install and no PATH or system changes.

After installation, the login (you, interactively):

```powershell
Remove-Item Env:OPENAI_API_KEY, Env:CODEX_API_KEY, Env:OPENAI_BASE_URL -ErrorAction SilentlyContinue
& "<install path>\codex.exe" login          # browser sign-in with your ChatGPT account (Plus/Pro)
& "<install path>\codex.exe" login status   # must say ChatGPT, not API key
```

- **Do not** use `codex login --with-api-key` or `--with-access-token`.
- NEXUS refuses an API-key login (`api_key_route_not_authorized`), strips `OPENAI_API_KEY`, `CODEX_API_KEY` and
  `OPENAI_BASE_URL` from every Codex run, and never falls back to a paid route.
- NEXUS checks the login only with `codex login status` and never reads `auth.json`.
