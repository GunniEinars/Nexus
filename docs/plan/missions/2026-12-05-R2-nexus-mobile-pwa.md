<!-- Delegated mission R2 (principal-authored, NOT an owner mandate; serves MOB Part B and REC §5, requirement MB3), recorded verbatim from the stored message M-20261205T011838514 (DCC command inbox, received 2026-12-05T01:18:38Z, delivered to the headless principal of dcc-auto). Never edit; interpretations go to docs/DECISIONS.md. -->

Mission R2 (delegated by the NEXUS principal; owner-approved product capability, mandate MOB Part B and REC §5):
the NEXUS Mobile web app (PWA) on top of the R1 remote gateway.

Read first: `AGENTS.md`, `docs/DECISIONS.md` D49 and D52, `src/command_center/gateway.py` (the ONLY server contract),
`docs/research/mobile/threat-model.md`, `docs/design/SIGNAL_2.md`, `docs/design/BRAND.md`. Desktop app code lives in
`apps/desktop` (React 19 + TS + Vite; `npx vitest run` and `npx tsc --noEmit -p .` from `apps/desktop`; node_modules is
linked into worktrees — never run npm install; no new dependencies).

Contract (fixed; do not change Python): the gateway serves the built app at `/app/` and the API at `/r/v1/...`, same
origin. Pairing: `POST /r/v1/pair {pairing_secret}` → `{device_id, device_key (base64url, 32 bytes), confirmation_code,
status: "pending", projects}`; the owner confirms the code on the workstation. Every other request carries headers
`X-Nexus-Device`, `X-Nexus-Timestamp` (unix ms), `X-Nexus-Nonce` (base64url, 16–64 chars, fresh per request),
`X-Nexus-Signature` = base64url(no padding) of HMAC-SHA256(device_key, METHOD + "\n" + path_with_query + "\n" + ts +
"\n" + nonce + "\n" + hex(SHA-256(body))) — exactly as `gateway.sign`. Routes: GET `/r/v1/projects`;
GET `/r/v1/projects/{id}/{snapshot|events?after&limit|conversation?after&limit|execution|commands}`;
GET `/r/v1/projects/{id}/tasks/{task}/diff`; POST `/r/v1/projects/{id}/commands {command_id: "<device_id>-<unique>",
kind, args, confirmed?}`. Tiers: emergency (emergency_stop, pause, drain, stop, cancel_task, cancel_principal) need no
confirmation; standard (resume, owner_message, set_priority, set_task_state, set_execution) need `confirmed: true`
(else 428); restricted (approve, new_principal_session) are refused (403) — show "use the workstation".
401 = not authorized (re-pair), 503 = remote access disabled on the workstation.

Plan as three tasks with non-overlapping scopes:

R2-A (no deps) — client core. Scope: `apps/desktop/src/mobile/client.ts`, `apps/desktop/src/mobile/client.test.ts`,
`apps/desktop/src/mobile/storage.ts`.
  - `signRequest(key, method, pathWithQuery, ts, nonce, body)` with WebCrypto (`crypto.subtle`, HMAC SHA-256) producing
    the same string as `gateway.sign`. Test vectors computed by the principal with Python's `gateway.sign` (embed them):
    key = bytes 0..31 = base64url `AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8`, ts = 1733360000000;
    POST `/r/v1/projects/alpha/commands`, nonce `abcdefghijklmnop`, body `{"kind":"pause"}` →
    `FIETXJSaeTg9qJPSc72VKK3dyRCmzNqsZA0-QevO9zk`; GET `/r/v1/projects?x=1`, nonce `ABCDEFGHIJKLMNOP`, empty body →
    `dqbr1jr65smDlX2BR8GnVWELjf-_-F6-J54ljcavk9w`.
  - `MobileClient` with `pair(secret)`, `get(path)`, `command(projectId, kind, args, {confirmed})` (command ids
    `${deviceId}-${timestamp}-${random}`; idempotent retry with the SAME id after a network error).
  - storage.ts: device id/key in IndexedDB (fallback: memory only — then pairing is per session); clear on 401.
  - Tests: signature vector, nonce freshness, retry keeps the command id, 401 clears credentials, 503 surfaces
    "disabled on the workstation".

R2-B (depends on R2-A) — screens. Scope: `apps/desktop/src/mobile/*.tsx`, `apps/desktop/src/mobile/mobile.css`,
`apps/desktop/src/mobile/*.test.tsx` (not client.ts/storage.ts).
  - Mobile-first (not a shrunken desktop): Pair screen (paste link fragment `#<secret>` or enter it; shows the
    confirmation code large, "Confirm this code on your workstation"); Projects; Project home (status pill, mission
    headline, workers now, needs attention, recent integrations); Conversation (durable thread, markdown via the
    desktop's `SafeMarkdown`, composer with Message/Mission, send = owner_message with `confirmed: true` after an
    explicit send tap); Controls (Pause/Resume/Drain/Stop; Emergency stop reachable in one tap from the home screen
    with hold-to-confirm 1 s, no extra dialog — mandate B9); Effort control (reuse the D50 options from `execution`;
    set_execution standard tier with confirmation sheet); Diff viewer read-only (reuse `review/diff.ts` parser).
  - Signal 2 tokens and NEXUS brand (symbol + wordmark from `src/brand`), dark/light, touch targets >= 44 px, safe-area
    insets, one-handed bottom navigation, no colour literals (V01).
  - Tests per screen with a fake client; emergency stop sends exactly one command after the hold; standard commands
    send `confirmed: true` only after the confirmation step.

R2-C (depends on R2-A and R2-B) — app shell and build. Scope: `apps/desktop/mobile.html`,
`apps/desktop/src/mobile/main.tsx`, `apps/desktop/public/manifest.webmanifest`, `apps/desktop/public/nexus-192.png`,
`apps/desktop/public/nexus-512.png` (copy/resize from `docs/design/brand/nexus-symbol-1024.png` is NOT possible
without tools — instead reference existing `public/favicon.png` and `src/brand/nexus-symbol.png` and note the missing
sizes in your report), `apps/desktop/vite.mobile.config.ts` (second Vite build: input `mobile.html`, base `/app/`,
outDir `dist-mobile`), and `apps/desktop/package.json` scripts only (`"build:mobile": "vite build -c vite.mobile.config.ts"`).
  - Router with routes `/app/`, `/app/pair`, `/app/p/:id`, `/app/p/:id/chat`, `/app/p/:id/controls` (no new
    dependency: a tiny history-based router in main.tsx).
  - `npm run build:mobile` must succeed; report the bundle size.

Every task: tsc + vitest pass in its worktree, `tests` field in the done file. Principal: review each diff, run both
commands on main after each merge, then report the merged commits and test counts.
