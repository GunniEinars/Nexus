// NEXUS startup experience and About (docs/design/BRAND.md). The splash shows real connection progress only, stays
// at least briefly so it never flickers, never blocks longer than the first answer from the local API (or a short
// cap), and is a non-interactive overlay: the application renders underneath and is usable as soon as it fades.
import { useEffect, useState } from "react";
import { X } from "lucide-react";
import pkg from "../../package.json";
import { PRODUCT } from "../brand/brand";
import { BrandMark, Wordmark } from "./BrandMark";

export const MIN_SPLASH_MS = 900;
export const MAX_SPLASH_MS = 4000;

export function Splash({ ready, status }: { ready: boolean; status: string }) {
  const [minElapsed, setMinElapsed] = useState(false);
  const [capped, setCapped] = useState(false);
  const [gone, setGone] = useState(false);
  useEffect(() => {
    const a = setTimeout(() => setMinElapsed(true), MIN_SPLASH_MS);
    const b = setTimeout(() => setCapped(true), MAX_SPLASH_MS);
    return () => { clearTimeout(a); clearTimeout(b); };
  }, []);
  const leaving = (ready && minElapsed) || capped;
  useEffect(() => {
    if (!leaving) return;
    const t = setTimeout(() => setGone(true), 450);
    return () => clearTimeout(t);
  }, [leaving]);
  if (gone) return null;
  return (
    <div className={`splash ${leaving ? "leaving" : ""}`} aria-hidden={leaving} role="status" aria-label={`${PRODUCT.name} is starting`}>
      <div className="splash-glow" aria-hidden />
      <div className="splash-inner">
        <div className="splash-symbol"><Wordmark height={104} /></div>
        <div className="splash-sub">{PRODUCT.subtitle}</div>
        <div className="splash-status"><span className="splash-bar" aria-hidden><span /></span>{status}</div>
      </div>
    </div>
  );
}

export function AboutDialog({ open, onClose, runtime, apiReachable }: {
  open: boolean; onClose: () => void; runtime: string | null; apiReachable: boolean | null;
}) {
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="palette-layer" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <section className="about" role="dialog" aria-modal="true" aria-label={`About ${PRODUCT.name}`}>
        <button className="icon-btn about-close" onClick={onClose} aria-label="Close"><X size={16} aria-hidden /></button>
        <div className="about-hero"><Wordmark height={52} /><div className="about-sub">{PRODUCT.subtitle}</div></div>
        <dl className="kv about-kv">
          <dt>Version</dt><dd>{pkg.version} · desktop</dd>
          <dt>Runtime</dt><dd>{runtime ? <span className="mono">{runtime}</span> : "not reported by the selected project"}</dd>
          <dt>Local API</dt><dd>{apiReachable === null ? "connecting" : apiReachable ? "connected (loopback only)" : "not reachable"}</dd>
          <dt>Internal name</dt><dd>{PRODUCT.internalName} — runtime, <span className="mono">dcc</span> CLI, data root and database identities keep this name</dd>
          <dt>Installation</dt><dd>Installed for this user with Start-menu and desktop shortcuts; updated from Settings → Update NEXUS.</dd>
        </dl>
        <div className="about-foot"><BrandMark size={20} /> Principal + parallel AI workers, governed by evidence.</div>
      </section>
    </div>
  );
}
