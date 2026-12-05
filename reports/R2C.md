# R2C — NEXUS Mobile app shell, router and build

Mission R2, task R2-C. Scope: the mobile HTML entry, the history router/bootstrap, the second Vite build, the web
manifest and router tests. R2A (`client.ts`, `storage.ts`) and R2B (screens, `mobile.css`, `shared.tsx`) were used as
delivered; none of those files were edited. No Python was changed.

## Files changed

| File | Change |
|---|---|
| `apps/desktop/mobile.html` | New minimal shell: `viewport` with `viewport-fit=cover`, `theme-color`, `color-scheme`, manifest + icon + apple-touch-icon links, one root element and exactly one external module script `/src/mobile/main.tsx`. No inline script, no inline event handler. |
| `apps/desktop/src/mobile/main.tsx` | New shell and router: pure `matchRoute`, `takePairFragment`, `MobileApp`, bootstrap, click interception. Loads `design/tokens.css`, `design/base.css` (and therefore the Inter/JetBrains Mono `@fontsource` imports), `mobile.css`; creates the credential store and exactly one `MobileClient`. |
| `apps/desktop/src/mobile/main.test.tsx` | New router tests (9). |
| `apps/desktop/public/manifest.webmanifest` | New manifest: name/short_name NEXUS, `start_url`/`scope` `/app/`, standalone, brand colours, icon entry. |
| `apps/desktop/vite.mobile.config.ts` | New, independent Vite 8 build: `@vitejs/plugin-react`, root `apps/desktop`, input `mobile.html`, `base "/app/"`, `outDir dist-mobile`, `emptyOutDir`, target `es2022`, no sourcemaps. Does not import or alter `vite.config.ts`. |
| `apps/desktop/package.json` | One script added: `"build:mobile": "vite build -c vite.mobile.config.ts"`. Nothing else changed. |
| `reports/R2C.md` | This report. |

## Behaviour

- **Routes**: `/app/` (projects), `/app/pair`, `/app/p/:id` (home), `/app/p/:id/chat`, `/app/p/:id/controls`,
  `/app/p/:id/diff/:task`. Unknown paths and invalid ids resolve to the projects route and the URL is canonicalised to
  `/app/` with `history.replaceState`.
- **Validation**: project id `^[a-z0-9][a-z0-9-]{1,39}$`, task id `^[A-Za-z0-9_.-]{1,64}$`. Ids are never decoded or
  interpolated into paths except through the route matcher; screens encode them again in `shared.tsx`.
- **Navigation**: `history.pushState` + `popstate`; anchors with `href="/app/..."` are intercepted at the shell root and
  navigated client-side. Buttons use the same `navigate` helper.
- **Pairing link**: the bootstrap reads `/app/pair#<secret>`, calls `history.replaceState` to `/app/pair` *before*
  opening the credential store or rendering, and only passes the value to `PairScreen`. It is never placed in storage,
  logs or rendered text. `takePairFragment` is exported and unit-tested with real `window.history`.
- **Credential gate**: one `store.load()` decides the first screen. No credential (or an unreadable store) redirects to
  `/app/pair` with `replaceState`, so a project screen is never shown unpaired.
- **Revocation**: the shell wraps the client so any `MobileError` `unauthorized` with `pending !== true` (revoked or
  expired) navigates to `/app/pair` from `get`, `command` and `checkConfirmed`. A still-pending 401 does not redirect,
  so the pair screen can keep polling for the owner's confirmation.
- **Diff**: rendered at `/app/p/:id/diff/:task`; its back action goes to the project home (a deep link must not send the
  user out of the app).

## Decisions made alone (and why)

1. **The build renames the emitted entry to `index.html`.** The gateway is the only server contract
   (`gateway._static`): `/app/` and any unknown client route are served from `<static_dir>/index.html`. A Vite HTML
   entry named `mobile.html` would emit `mobile.html`, so `/app/` would 404. `vite.mobile.config.ts` adds a tiny
   `writeBundle` step that renames `dist-mobile/mobile.html` → `dist-mobile/index.html`. The first implementation
   mutated the bundle inside `generateBundle`; Vite 8 uses Rolldown, which rejects that and produced **no HTML at all**.
   The `writeBundle` rename is bundler-independent and was verified on disk. `config.ts` remains untouched.
2. **No 192/512 icons.** No image tooling is available and placeholder images are forbidden. The manifest truthfully
   declares the one real asset (`/app/favicon.png`, 32×32) and `mobile.html` uses it for both `icon` and
   `apple-touch-icon`. **Missing: `nexus-192.png` (192×192), `nexus-512.png` (512×512), and an ideal 180×180
   apple-touch-icon.** Until they exist, some browsers will not offer full installability and will use the 32 px frame.
3. **Manifest colours from BRAND.md.** `theme_color` `#3df060` (`--brand`, dark) and `background_color` `#03110a`
   (`--on-brand`, dark); `mobile.html` uses the same brand green for `theme-color`. Hex is allowed outside `src/**`, and
   V01 was re-run in the whole suite (it scans non-test `src/**` only).
4. **The pairing fragment is consumed in the entry bootstrap, not in a React effect.** React StrictMode double-invokes
   effects in development; the first invocation already removes the fragment, so an effect-based reader would lose the
   secret. Doing it once before `createRoot` is StrictMode-safe and guarantees the URL is clean before anything renders.
5. **Unknown/invalid deep links are canonicalised** to `/app/` rather than rendering projects under a bogus URL.
6. **Diff back goes home**, not `history.back()`, for the deep-link case.
7. **Project home shows the project id.** The route carries only the id and R2B does not expose a project-name lookup;
   `ProjectHome` already falls back to the id. Passing a guessed name would violate the truth rule.

## Commands and results (run in this session, from `apps/desktop`)

- `npx tsc --noEmit -p .` — exit 0, no diagnostics (no counts printed).
- `npx vitest run src/mobile/main.test.tsx` — **1 file passed, 9 tests passed**, 0 failed/skipped, exit 0.
- `npx vitest run` — **36 test files passed**; **333 passed, 1 skipped (334 total)**, 0 failed, exit 0, 12.51 s.
- `npx vite build -c vite.mobile.config.ts` — exit 0, 2,481 modules transformed. `npm run build:mobile` also exited 0
  earlier in the session with the same config/script.
- Output checks on disk: `dist-mobile/index.html`, `dist-mobile/manifest.webmanifest`, `dist-mobile/favicon.png`,
  `dist-mobile/assets/` (17 files). Built HTML keeps `href="/app/manifest.webmanifest"`, `href="/app/favicon.png"` and
  emits `/app/assets/mobile-*.js` + `/app/assets/mobile-*.css`, exactly what `gateway._static` expects after stripping
  the `/app` prefix.

### Bundle (final build)

| Emitted file | Size | Gzip |
|---|---|---|
| `assets/mobile-AEK5HXop.js` | 454.05 kB | 140.66 kB |
| `assets/mobile-3O8pvvZl.css` | 37.15 kB | 8.84 kB |
| entry HTML (emitted `mobile.html`, renamed `index.html`) | 0.72 kB | 0.38 kB |

Also emitted: 12 `woff2` font subsets totalling ≈ 302.67 kB (Inter + JetBrains Mono) and 3 brand PNGs totalling
≈ 336.53 kB (`nexus-symbol` 47.57, `nexus-wordmark-on-dark` 139.53, `nexus-wordmark` 149.43); plus the copied
`favicon.png` (2.58 kB) and `manifest.webmanifest` (0.37 kB).

## Limitations / notes for the principal

- **`dist-mobile/` is not ignored.** Root `.gitignore` has no `dist-mobile` entry and `apps/desktop/.gitignore` only
  lists `dist/`. The directory is untracked and was not committed; `.gitignore` is outside R2-C's write scope.
- **Icons**: see decision 2 — 192/512 (and 180 apple-touch) PNGs are absent; no fake image was committed.
- No service worker / offline cache was added (not part of R2-C's contract).
- The build was verified statically against `gateway._static` (entry name, `/app` base, MIME-relevant suffixes); no real
  gateway session was started, because doing so is outside this task's scope.
- Desktop `vite.config.ts`, the desktop entry, `src/mobile/client.ts`, `storage.ts`, the screens, `shared.tsx`,
  `mobile.css` and all Python were left unchanged.
