// NEXUS product identity (docs/design/BRAND.md, DECISIONS D43). Visible names only: internal identifiers (the DCC
// runtime, `dcc` CLI, ~/.dcc data root, database and API identities) intentionally keep their DCC names.
import symbolUrl from "./nexus-symbol.png";
import wordmarkOnDarkUrl from "./nexus-wordmark-on-dark.png";
import wordmarkUrl from "./nexus-wordmark.png";

export const PRODUCT = {
  name: "NEXUS",
  subtitle: "AI Development Command Center",
  internalName: "DCC",
  windowTitle: "NEXUS — AI Development Command Center",
} as const;

export const BRAND_ASSETS = { symbolUrl, wordmarkUrl, wordmarkOnDarkUrl } as const;
