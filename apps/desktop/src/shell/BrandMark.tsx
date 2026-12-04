// NEXUS brand rendering (docs/design/BRAND.md). The approved symbol is used for iconography; the full wordmark for
// primary branding, with a variant for dark surfaces (light letters) and the original for light surfaces.
import { BRAND_ASSETS, PRODUCT } from "../brand/brand";

export function BrandMark({ size = 30, glow = false }: { size?: number; glow?: boolean }) {
  return <img className={`brand-mark ${glow ? "brand-glow" : ""}`} src={BRAND_ASSETS.symbolUrl} width={size} height={size}
              alt="" aria-hidden draggable={false} />;
}

/** Both theme variants are in the DOM; CSS shows the one that matches the active theme (no flash on toggle). */
export function Wordmark({ height = 28, label = true }: { height?: number; label?: boolean }) {
  return (
    <span className="wordmark" role={label ? "img" : undefined} aria-label={label ? PRODUCT.name : undefined} aria-hidden={label ? undefined : true}>
      <img className="wm-on-dark" src={BRAND_ASSETS.wordmarkOnDarkUrl} style={{ height }} alt="" draggable={false} />
      <img className="wm-on-light" src={BRAND_ASSETS.wordmarkUrl} style={{ height }} alt="" draggable={false} />
    </span>
  );
}
