// Mission 04 accessibility: WCAG 2.x contrast of the Signal 2 text tokens on every surface, both themes, measured
// from tokens.css itself (not from screenshots). Body text >= 4.5:1; large/bold UI accents and the faint tier >= 3:1.
import { describe, expect, it } from "vitest";
import tokensCss from "./tokens.css?raw";

function block(selector: RegExp): Record<string, string> {
  const m = tokensCss.match(selector);
  if (!m) throw new Error(`no block ${selector}`);
  const out: Record<string, string> = {};
  for (const d of m[1].matchAll(/--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\b/g)) out[d[1]] = d[2];
  return out;
}
const dark = block(/:root, :root\[data-theme="dark"\] \{([\s\S]*?)\r?\n\}/);
const light = block(/:root\[data-theme="light"\] \{([\s\S]*?)\r?\n\}/);

const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
export const contrast = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

const SURFACES = ["bg-canvas", "bg-panel", "bg-raised", "bg-overlay", "bg-sidebar"];
const BODY = ["fg-strong", "fg", "fg-muted"];                       // running text: AA 4.5
const ACCENT = ["blue", "violet", "emerald", "amber", "rose", "cyan", "brand-ink"]; // state labels, badges: 3.0 (UI)

describe.each([["dark", dark], ["light", light]] as const)("contrast — %s theme", (_name, t) => {
  it("body text tokens reach 4.5:1 on every surface", () => {
    const fails = SURFACES.flatMap((s) => BODY.map((f) => [f, s, contrast(t[f], t[s])] as const)).filter(([, , r]) => r < 4.5);
    expect(fails.map(([f, s, r]) => `${f} on ${s}: ${r.toFixed(2)}`)).toEqual([]);
  });
  it("accent and state colours reach 3:1 (non-text/large text) on every surface", () => {
    const fails = SURFACES.flatMap((s) => ACCENT.map((f) => [f, s, contrast(t[f], t[s])] as const)).filter(([, , r]) => r < 3);
    expect(fails.map(([f, s, r]) => `${f} on ${s}: ${r.toFixed(2)}`)).toEqual([]);
  });
  it("faint text (timestamps, hints) reaches 3:1", () => {
    const fails = SURFACES.map((s) => [s, contrast(t["fg-faint"], t[s])] as const).filter(([, r]) => r < 3);
    expect(fails.map(([s, r]) => `fg-faint on ${s}: ${r.toFixed(2)}`)).toEqual([]);
  });
  it("text on brand fills reaches 4.5:1", () => {
    expect(contrast(t["on-brand"], t["brand"])).toBeGreaterThanOrEqual(4.5);
  });
});
