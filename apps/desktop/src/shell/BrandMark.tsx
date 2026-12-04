// DCC brand mark: a hexagonal command node with three converging signal paths (principal + parallel workers).
// Colours come from tokens through currentColor and the gradient stops' CSS variables.
export function BrandMark({ size = 30, animated = false }: { size?: number; animated?: boolean }) {
  return (
    <svg className={`brand-mark ${animated ? "brand-live" : ""}`} width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <defs>
        <linearGradient id="brandgrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--blue)" />
          <stop offset="0.55" stopColor="var(--violet)" />
          <stop offset="1" stopColor="var(--cyan)" />
        </linearGradient>
      </defs>
      <path d="M16 2.5 27.7 9.25v13.5L16 29.5 4.3 22.75V9.25z" fill="none" stroke="url(#brandgrad)" strokeWidth="2" strokeLinejoin="round" />
      <path d="M16 9.5v5M10.4 19.2l4.3-2.5M21.6 19.2l-4.3-2.5" stroke="url(#brandgrad)" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="16" cy="16" r="2.6" fill="url(#brandgrad)" />
      <circle cx="16" cy="8.4" r="1.5" fill="var(--blue)" />
      <circle cx="9.3" cy="19.9" r="1.5" fill="var(--violet)" />
      <circle cx="22.7" cy="19.9" r="1.5" fill="var(--cyan)" />
    </svg>
  );
}
