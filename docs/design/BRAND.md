# NEXUS — brand identity and asset usage (approved 2026-12-04)

**Product name:** NEXUS. **Descriptive subtitle:** AI Development Command Center. The owner approved both logo designs
— the full wordmark and the standalone symbol — on 2026-12-04 (DECISIONS D43). They are used as delivered. The only
derived change is a dark-surface wordmark variant whose letters are light, for contrast.

**Internal identity is unchanged.** The DCC runtime, the `dcc` CLI and launcher, the `~/.dcc` data root, project and
database identities, the local API, command kinds, the Rust crate and binary (`dcc-desktop`) and the Tauri application
identifier (`local.dcc.desktop`) keep their names. Renaming them would add compatibility risk and give nothing visible.
No repository migration is done for branding.

## Assets

| File | Use |
|---|---|
| `docs/design/brand/approved-nexus-wordmark-original.png`, `approved-nexus-symbol-original.png` | The approved originals as delivered (transparent PNG, 2172×724 and 1254×1254). Never edited. |
| `docs/design/brand/nexus-wordmark.png` | Master wordmark for **light** surfaces: original colours, trimmed to content, transparent. |
| `docs/design/brand/nexus-wordmark-on-dark.png` | Master wordmark for **dark** surfaces. Only the neutral letters of "NEXUS" are recoloured light; the symbol and the green X are unchanged. |
| `docs/design/brand/nexus-symbol-1024.png` | Master symbol, square, transparent, 1024 px. Its own glowing outline works on both themes, so it has no variant. |
| `docs/design/brand/nexus.ico`, `nexus-icon-{16,24,32,48,64,128,256}.png` | Windows icon with all seven sizes. 48 px and up are faithful downscales of a tight crop. 16, 24 and 32 px get a small-size treatment: contrast, saturation and brightness lift plus a light unsharp mask, so the green N and the hexagon stay recognisable. The silhouette is never cropped; clipping the outer nodes was tried and rejected. |
| `apps/desktop/src-tauri/icons/*` | Application icon (`icon.ico` = `nexus.ico`), plus the Tauri PNG sizes generated from the same frames. |
| `apps/desktop/src/brand/*` | Web-sized copies used by the UI (symbol 192 px, wordmarks 900 px wide). |
| `apps/desktop/public/favicon.png` | 32 px small-size icon frame. |

The assets are reproducible: a script (kept outside the repository, using Pillow) decodes the originals, trims them
with a 1.5–3 % transparent margin, and writes the variants and the ICO. `tests/test_brand_assets.py` checks the ICO
sizes and that the PNGs are transparent.

## Usage rules

- **Wordmark** for primary branding:
  - the expanded sidebar header, with the subtitle beneath it
  - the startup splash
  - the About dialog

  Both theme variants are in the DOM, and CSS shows the one matching the theme (`.wm-on-dark` / `.wm-on-light`). Do
  not recolour, stretch, outline or re-typeset it. Minimum height is 24 px.
- **Symbol** for iconography:
  - the window and taskbar icon
  - the collapsed sidebar
  - the offline/disconnected state
  - small brand moments such as the About footer

  Minimum size is 16 px, using the ICO small-size frames.
- **Clear space:** keep at least the diameter of one node circle of the symbol around either mark.
- **Visible names:** the window title is "NEXUS — AI Development Command Center" (`tauri.conf.json`, `document.title`),
  the Tauri `productName` is NEXUS, and the About dialog uses the same names. User-facing text says NEXUS. Engineering
  documents may keep "DCC" when they mean the runtime.

## Colour: Signal 2 with the NEXUS green

The signature electric green was sampled from the approved artwork: about `#44F064` in the wordmark and `#20F848` in
the symbol. It becomes the **brand** layer of the Signal design system (`design/tokens.css`):

| Token | Dark | Light | Role |
|---|---|---|---|
| `--brand` | `#3df060` | `#12873c` | brand accent, focus ring |
| `--brand-ink` | `#4ff26f` | `#0f7a35` | brand-coloured text (eyebrows, active navigation icon) |
| `--on-brand` | `#03110a` | `#ffffff` | text on brand fills; the light fill is darkened so white text reaches ≥ 4.5:1 |
| `--grad-brand`, `--grad-brand-deep` | green gradients | darker green gradients | primary buttons, active navigation marker, project avatars |
| `--glow-brand`, `--brand-soft`, `--brand-softer` | | | glows, selection and hero tints |

Selection (`--bg-selected`), `--line-glow`, the hero and the canvas tints follow the brand.

**Semantic colours are preserved.** Agent identities (principal violet, workers blue, owner amber), operational
states and work states (active blue, reviewing violet, integrated emerald, failed rose, …) keep their tones, so green
branding never implies success. The integrated/accepted state stays emerald, which is distinct from the brand green
in hue and in usage: states always carry a glyph and a label.

## Startup experience

A non-interactive splash is shown over the application:
- the symbol with a slow breathing glow
- the wordmark and subtitle
- a real status line: "Connecting to the local API…", "Loading projects…" or "Local API not reachable"

It stays at least 900 ms so it never flickers and leaves as soon as the API answers, fading over about 450 ms. It never
stays longer than 4 s. The application renders underneath it the whole time. Reduced motion removes every animation.
