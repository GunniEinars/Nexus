# R2B — NEXUS Mobile screens

Branch `r2b-mobile-screens` (from `main`, includes merged R2A). Mission R2, task R2-B.

Mobile-first React screens for the NEXUS PWA. Every screen receives a `client` prop typed as a narrow
`MobileClientLike` interface (satisfied structurally by R2A's `MobileClient`) and is tested with a fake, so no
WebCrypto, IndexedDB or network is needed in tests. R2-C owns `main.tsx` and the router; this task never creates it.

## Files added (all within the task's write scope)

| File | Purpose |
|---|---|
| `apps/desktop/src/mobile/shared.tsx` | `MobileClientLike`, path builders, typed-error language, `useFollowSystemTheme`, `MobileSurface`, `ScreenHeader`, `BrandHeader`, `BottomNav`, `Loading`/`EmptyState`/`ErrorNotice`, `ConfirmSheet`, `HoldButton` (1 s hold), `firstLine`. Imports `mobile.css`. |
| `apps/desktop/src/mobile/mobile.css` | Signal 2 tokens only; single column; fixed one-handed bottom nav; `min-height`/`min-width` 44 px touch targets; `env(safe-area-inset-*)`; dark/light via the desktop tokens, `data-theme` and `prefers-color-scheme`. |
| `apps/desktop/src/mobile/PairScreen.tsx` | Secret from `initialSecret` or a masked field; large confirmation code; polls `checkConfirmed()` every 3 s and stops on unmount; pairing-refused/disabled messages; non-persistent-store warning. |
| `apps/desktop/src/mobile/ProjectsScreen.tsx` | `GET /r/v1/projects`; name + supervisor state; tap opens the project. |
| `apps/desktop/src/mobile/ProjectHome.tsx` | Status pill (desktop `shell/status.ts`), mission headline, workers now (model), needs attention, recent integrations; hold-to-confirm emergency stop. |
| `apps/desktop/src/mobile/ConversationScreen.tsx` | Durable thread (`conversation?after&limit`), `SafeMarkdown`, Message/Mission composer, send confirmation, 20 000-char limit, accepted-not-answered. |
| `apps/desktop/src/mobile/ControlsScreen.tsx` | Pause/Drain/Stop (emergency tier, no confirmation), Resume (confirmed), emergency stop (same hold), effort control from `execution` with confirmation and no effective-value claim. |
| `apps/desktop/src/mobile/DiffScreen.tsx` | Read-only diff via `review/diff.ts` `parseUnifiedDiff`; collapsible files; +/− markers; truncated banner; 404 = "no branch yet". |
| `apps/desktop/src/mobile/*.test.tsx` | One file per screen plus `shared.test.tsx`; fake client; required scenarios below. |

No existing file was modified. `main.tsx`, `client.ts`, `storage.ts`, `package.json` and everything outside
`apps/desktop/src/mobile/` were left untouched.

## Behaviour and safety details

- **Emergency stop** (`ProjectHome`, `ControlsScreen`): `HoldButton` fires once after exactly 1 000 ms of holding and
  calls `client.command(projectId, "emergency_stop", {})` with no `confirmed` and no dialog. Pointer/keyboard release
  before 1 s (and a short tap) sends nothing. A visible fill bar is CSS-only. Tests use fake timers and assert exactly
  one call after the hold, zero after early release and zero after a short tap.
- **Tiers** (D52): pause/drain/stop/emergency_stop are sent immediately without `confirmed`; resume, owner_message
  and set_execution go through a `ConfirmSheet` and send `{ confirmed: true }` only on the confirm tap. Cancel sends
  nothing. A typed `forbidden` (restricted, 403) renders "Use the workstation for this".
- **Truth**: receipts are shown as "accepted — not yet executed" / "accepted — not yet applied"; the UI never says
  done. `set_execution` re-reads `execution` after acceptance and never presents a confirmed effective value (D50).
- **Untrusted text**: conversation goes through `SafeMarkdown`; diff paths/subjects/lines and mission headlines are
  React text. No `dangerouslySetInnerHTML`, `innerHTML` or `eval`. Tests assert no `script`/`img` elements.
- **Secrets**: the pairing secret is only in a `type="password"` field, cleared after redemption; never logged,
  rendered elsewhere, or written to a URL/storage by these files.
- **Errors everywhere**: pending 401 → "Waiting for confirmation"; revoked 401 → "This device is no longer paired" +
  "Pair again"; `disabled` → "Remote access is disabled on the workstation"; `forbidden` → "Use the workstation for
  this"; `network`/`http` → retry. Loading and empty states exist on every screen.
- **Design**: `mobile.css` uses only `var(--…)` tokens (no hex/rgb/rgba; App.test's V01 passed). Bottom nav is
  Home/Chat/Controls, ≥ 44 px. Safe-area insets are used on the shell, header, nav and main. NEXUS symbol + wordmark
  (`src/brand/brand.ts`) appear on the pair and projects screens, with the theme-appropriate wordmark.

## Decisions made alone (and why)

1. **Theme handling.** V01 forbids colour literals outside `design/tokens.css`, so the light palette cannot be
   duplicated in `mobile.css`. `useFollowSystemTheme()` sets `data-theme` from `prefers-color-scheme` only when the
   shell has not set one; `mobile.css` also sets `color-scheme` and swaps the wordmark image for the OS preference.
   An explicit `data-theme` from R2-C always wins. The desktop tokens remain the only palette source.
2. **Mission headline source.** The mission text is not in the `owner.instruction` payload (it carries `message_id`,
   `path`, `chars`, `mode`); it lives in event content. `ProjectHome` reads the recent 200 events and then one
   `conversation?after=<missionSeq-1>&limit=1` item to get the text. This is one extra read, made only when a mission
   event is present.
3. **`persistent` is a PairScreen prop.** `MobileClient` does not expose the credential store, so R2-C passes
   `store.persistent`; default `true`. When false the exact warning "This browser cannot keep the pairing; you will
   pair again next time" is shown.
4. **`initialSecret` prefills, it does not auto-pair.** R2-C reads and removes `location.hash`; the owner still taps
   "Pair", which keeps the one-time secret out of any automatic request and leaves the failure visible on the form.
5. **Bottom navigation is rendered by each project screen** (`BottomNav` with an `onNavigate` callback), so R2-C only
   supplies routing. Pair/Projects/Diff do not show it (no project context).
6. **Controls emergency stop is the same hold-to-confirm**, not a tap; the immediate emergency-tier buttons are
   Pause/Drain/Stop, and Resume is the standard-tier confirmation.
7. **`MobileClientLike` lives in `shared.tsx`**, because R2-A's files are read-only. A compile-time check in
   `shared.test.tsx` ensures the real `MobileClient` is assignable to it.
8. **Effort option buttons show the exact token plus a muted "token" label.** After choosing, a confirmation sheet
   names the role and value (or "Model default"); the command omits `value` for Model default.

## Commands and results (this session; all from `apps/desktop`)

- `npx tsc --noEmit -p .` → exit 0, no diagnostics.
- `npx vitest run src/mobile` → 8 test files passed, 65 passed, 1 skipped, exit 0. (The skip is R2-A's
  `IndexedDbCredentialStore` case that asks for a browser.)
- `npx vitest run src/App.test.tsx` → 1 file passed, 15 passed, exit 0 (includes V01, which scans the new
  `src/mobile/**` CSS/TSX for colour literals).
- `npx vitest run` → 35 test files passed, 324 passed, 1 skipped, exit 0.

The heavy-lane acquire command given in the assignment was refused by the privacy/content-free guard
("CONTENT-FREE GUARD unavailable; refusing a shell or protected-looking call"); I did not work around it. The full
suite completed in ~17 s, well under the 5-minute threshold.

## Required test coverage map

| Requirement | Test |
|---|---|
| Emergency stop: one command after 1 s hold, none early, none short tap | `ProjectHome.test.tsx` (3 tests), `ControlsScreen.test.tsx` |
| Emergency-tier controls without `confirmed` | `ControlsScreen.test.tsx` (pause/drain/stop), `ProjectHome` (emergency_stop) |
| Resume / owner_message / set_execution: `confirmed: true` only after confirmation, nothing on cancel | `ControlsScreen.test.tsx` (resume + set_execution), `ConversationScreen.test.tsx` (owner_message) |
| Pairing shows the code and calls `onPaired` once when `checkConfirmed` turns true; polling stops on unmount | `PairScreen.test.tsx` |
| Revoked (non-pending) 401 → re-pair | `ProjectsScreen.test.tsx`, `ProjectHome.test.tsx` |
| Disabled → message | `ProjectsScreen.test.tsx`, `PairScreen.test.tsx` |
| Restricted 403 → "Use the workstation" | `ControlsScreen.test.tsx`, `ConversationScreen.test.tsx` |
| Untrusted conversation/diff renders as text (no img/script) | `ConversationScreen.test.tsx`, `DiffScreen.test.tsx` |
| Touch-target class/size on primary buttons | per-screen assertions + `shared.test.tsx` (44 px CSS) |

## Limitations and open questions

- The mission headline is derived from the last 200 events by `head_seq`; a mission older than that window shows "No
  active mission". There is no mission-text field in the snapshot or event payload.
- Screens load once (and re-read `execution` after `set_execution`); there is no SSE/live refresh in R2-B. A manual
  reload/route change refreshes data.
- `DiffScreen` is exported but R2-C's listed routes do not include a diff route; the shell can mount it from a task
  selection later.
- `useFollowSystemTheme` does not react to a shell changing `data-theme` after it has taken over the OS preference;
  an explicit shell value set before the first screen mounts is respected.
- The pairing secret is masked with `type="password"` but is present in the input value until redeemed; it is cleared
  immediately after a successful pair.
- Native/browser qualification of the PWA (real phone, safe areas, hold gesture) is R2-C/R3 work; this task verified
  the component logic in jsdom only.
