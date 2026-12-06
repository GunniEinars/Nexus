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

## 2. Codex CLI 0.174.0: READY for your ChatGPT login

**Installed** 2026-12-06 (authorized by AUTH8): `%USERPROFILE%\.nexus-tools\codex\0.174.0\codex.exe`.
- It is verified as OpenAI-signed, and its SHA-256 equals the GitHub release digest
  (`docs/security/SUPPLY_CHAIN_CODEX_2026-12-06.md`).
- It is not on PATH, so use the full path below. `codex login status` currently says "Not logged in".

In a normal PowerShell window (your own, not a NEXUS terminal):

```powershell
Remove-Item Env:OPENAI_API_KEY, Env:CODEX_API_KEY, Env:OPENAI_BASE_URL -ErrorAction SilentlyContinue
& "$HOME\.nexus-tools\codex\0.174.0\codex.exe" login
```

1. A browser window opens. Choose **Sign in with ChatGPT** and use your ChatGPT account (your existing plan).
2. **Do not** choose an API key, and do not use `--with-api-key` or `--with-access-token`.
3. When the browser says you are signed in, return to PowerShell and check:

```powershell
& "$HOME\.nexus-tools\codex\0.174.0\codex.exe" login status
```

It must report a ChatGPT sign-in, not an API key. **Do not start a Codex session or send a prompt.** Then tell the
principal engineer "codex login done".

NEXUS will:
- check the login only with `codex login status`; it never reads `~/.codex/auth.json`;
- strip `OPENAI_API_KEY`, `CODEX_API_KEY` and `OPENAI_BASE_URL` from every run;
- refuse an API-key login;
- never fall back to a paid route;
- run one small, bounded qualification task only after you confirm.

No Codex desktop app is needed or installed.
