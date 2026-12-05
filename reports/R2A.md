# R2A — NEXUS Mobile client core: signing, client, credential storage

Mission R2, task R2-A. Implemented against `src/command_center/gateway.py` (read only, no Python change) and D49/D52.
The mobile directory did not exist before this task; all three files are new.

## Files changed

- `apps/desktop/src/mobile/storage.ts` (new)
  - `Credential` / `CredentialStore` (`load`, `save`, `clear`, `persistent`).
  - `importDeviceKey(base64url)` imports the gateway's raw device key as a **non-extractable** HMAC-SHA-256
    `CryptoKey` (`extractable: false`, usages `["sign"]`); the raw bytes are discarded.
  - `IndexedDbCredentialStore` (`nexus-mobile` / `credentials`, one record keyed `{id: 1, credential}`) stores the
    `CryptoKey` object through structured clone, never a raw key string.
  - `MemoryCredentialStore` (`persistent: false`) and `createCredentialStore()` which probes IndexedDB and falls
    back to memory when it is unavailable or fails to open. No `localStorage`/`sessionStorage` anywhere.
- `apps/desktop/src/mobile/client.ts` (new)
  - `signRequest(key, method, pathWithQuery, ts, nonce, body)` using WebCrypto only: SHA-256 body digest, message
    `METHOD\npath?query\nts\nnonce\nhex`, HMAC-SHA-256, base64url without padding. Accepts a `CryptoKey` or raw
    `Uint8Array`/`ArrayBuffer`.
  - `MobileClient` with injectable `baseUrl`, `fetch`, `storage`, `now`, `random`.
    - `pair(secret)`: unsigned `POST /r/v1/pair`, stores `{deviceId, key, projects, status:"pending"}`, returns
      `{deviceId, confirmationCode, projects, status}`; the confirmation code is returned but never stored.
    - `get<T>(path)`: signed GET, promotes a pending credential to active on success.
    - `command(projectId, kind, args, {confirmed}?)`: signed POST with `{command_id, kind, args, confirmed?}`
      (`confirmed` only when true) and the command id `${deviceId}-${timestamp}-${hex(random 6 bytes)}`.
      Retries only a rejected `fetch`, at most 3 total attempts, with the same command id and byte-identical body
      and a fresh timestamp/nonce/signature each attempt. Any HTTP response is final.
    - `checkConfirmed()`: true on 200, false on the pending 401, other failures rethrown.
  - Typed `MobileError` with `kind` `unauthorized | forbidden | confirmation_required | disabled | http | network`,
    plus `status` and `pending`. 401 while pending keeps the credential (`pending: true`); 401 while active clears it
    (`pending: false`). 503 always says "Remote access is disabled on the workstation". 403 keeps the server's
    `error` text.
- `apps/desktop/src/mobile/client.test.ts` (new) — 22 cases (21 run, 1 skipped), node environment.
- `reports/R2A.md` (this report).

## Decisions taken alone and why

- **Credential shape stores a `CryptoKey`, not the key string.** `Credential.key` is the imported key, so the raw
  secret is never held in a store or variable that could be serialised; pairing imports it immediately and drops the
  input string. `importDeviceKey` is exported so tests and the pair screen can reuse one import path.
- **`createCredentialStore()` is async.** Determining whether IndexedDB "opens" is inherently asynchronous, so it
  probes `IndexedDbCredentialStore.open()` and returns `MemoryCredentialStore` on any failure.
- **Retry boundary is the rejected `fetch` only.** The internal `signedFetch` returns `{response}` or
  `{networkError}`; `command` retries only the latter. HTTP responses (including 5xx) and response-body parsing are
  not retried, matching the contract's "Never retry on an HTTP response".
- **Command-id suffix is lowercase hex of 6 random bytes.** Hex is a subset of the required `[A-Za-z0-9-]`, while
  base64url would introduce `_`; the resulting id is ~40 characters (well inside the 8–80 limit) and starts with
  the device id as the gateway requires.
- **Nonce is 24 random bytes → 32 base64url characters.** The server accepts `[A-Za-z0-9_-]{16,64}`; 32 is the
  middle of that range and matches the task text.
- **A 401 with no loaded credential is treated as non-pending** (the clear is a no-op) so the screen still receives a
  typed `unauthorized` rather than an unhandled error.
- **Pair uses the same HTTP error mapping** for non-200/403 responses (e.g. 503 when the kill switch is off), so the
  pair screen can switch on `kind` too.
- **IndexedDB is skipped in tests, not faked.** Node has no IndexedDB and the task forbids adding `fake-indexeddb`;
  the object-store round trip carries an explicit `it.skip` reason in the test file and is listed under Limitations.

## Commands and results (run in this worktree, final head)

From `apps/desktop`:

```
$ npx tsc --noEmit -p .
(no output; exit 0)

$ npx vitest run src/mobile/client.test.ts
 Test Files  1 passed (1)
      Tests  21 passed | 1 skipped (22)

$ npx vitest run
 Test Files  28 passed (28)
      Tests  280 passed | 1 skipped (281)
```

Additional signature cross-check in this session (not a test runner): the Python form of `gateway.sign` produced
exactly the two contract vectors with key bytes 0..31, ts 1733360000000:

```
FIETXJSaeTg9qJPSc72VKK3dyRCmzNqsZA0-QevO9zk   (POST /r/v1/projects/alpha/commands, nonce abcdefghijklmnop, body {"kind":"pause"})
dqbr1jr65smDlX2BR8GnVWELjf-_-F6-J54ljcavk9w   (GET /r/v1/projects?x=1, nonce ABCDEFGHIJKLMNOP, empty body)
```

The vitest suite embeds both vectors and checks them with raw bytes and with an imported `CryptoKey`.

## Test coverage in `client.test.ts`

Both vectors; header set and signed path/body equal to what is sent; fresh nonce per request (two requests,
32 chars of the allowed alphabet); retry keeps the same command id and byte-identical body with new
timestamp/nonce/signature over exactly 3 attempts; give-up after 3 rejected fetches; no retry on HTTP 500; command-id
format/length; `confirmed` only when requested; pending 401 keeps credentials; active 401 clears them; 503 fixed
message; 428 and 403 mapping; `checkConfirmed` true/false; pair posts unsigned, stores pending credentials and
returns the code without persisting it; pair 403 exact message; memory-store fallback and round-trip.

## Limitations / open questions

- **IndexedDB round trip is not executed here.** The Node test environment has no IndexedDB and adding
  `fake-indexeddb` was forbidden. The implementation stores the `CryptoKey` object via structured clone (per spec);
  a browser/manual check is still needed to confirm the browser accepts a non-extractable `CryptoKey` in IndexedDB.
- **No live gateway was contacted.** Tests use injected fetch and the embedded vectors; end-to-end behaviour against
  a running `dcc remote serve` (clock window, replay cache, rate limit, real 202 receipts) is not exercised here.
- **A non-JSON 2xx body** from `get`/`command` propagates the raw `response.json()` error rather than a `MobileError`.
  The gateway always returns JSON, so this is outside the stated contract; a future task could map it to `http`.
- The app shell, pair screen and UI wiring are out of scope for R2-A; only the client/storage core is provided.
