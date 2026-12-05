// NEXUS Mobile shared building blocks (mission R2, task R2-B).
//
// Mobile-first, not a shrunken desktop: one column, a one-handed bottom navigation and >= 44 px touch targets, with
// safe-area padding. The paired client is injected as `MobileClientLike` so every screen is testable with a fake.
// All styling comes from Signal 2 tokens (mobile.css); no colour literal is written here (V01).
//
// Untrusted gateway text is always rendered as React text. Conversation text goes through the desktop's
// `SafeMarkdown` in ConversationScreen only; nothing here uses `dangerouslySetInnerHTML`.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, ArrowLeft, Home, Loader2, MessageSquare, ShieldAlert, SlidersHorizontal, WifiOff } from "lucide-react";
import { BRAND_ASSETS, PRODUCT } from "../brand/brand";
import { MobileError, NEEDS_REPAIR_MESSAGE, type CommandReceipt, type PairResult } from "./client";
import "./mobile.css";

// ------------------------------------------------------------------------------------------------ client contract

/**
 * The slice of `MobileClient` the screens use. `MobileClient` satisfies it structurally; tests pass a fake. Keeping
 * the interface narrow lets a screen be exercised without WebCrypto or IndexedDB.
 */
export interface MobileClientLike {
  pair(secret: string): Promise<PairResult>;
  get<T>(pathWithQuery: string): Promise<T>;
  command(projectId: string, kind: string, args: Record<string, unknown>, options?: { confirmed?: boolean }): Promise<CommandReceipt>;
  checkConfirmed(): Promise<boolean>;
  /** G7/T6B: reads the persisted re-pair flag so a reload can show the notice without issuing a request. */
  needsRepair?(): Promise<boolean>;
}

/** `/r/v1/projects/{id}` with the id encoded exactly the way the signed client will sign it. */
export function projectPath(projectId: string, suffix = ""): string {
  return `/r/v1/projects/${encodeURIComponent(projectId)}${suffix}`;
}

/** `/r/v1/projects/{id}/tasks/{task}/diff`; both ids are opaque untrusted strings and are only ever encoded. */
export function taskDiffPath(projectId: string, taskId: string): string {
  return projectPath(projectId, `/tasks/${encodeURIComponent(taskId)}/diff`);
}

// ------------------------------------------------------------------------------------------------ error language

export type ErrorTone = "pending" | "revoked" | "disabled" | "forbidden" | "network" | "error";

export interface ErrorView {
  tone: ErrorTone;
  title: string;
  detail: string | null;
  retry: boolean;
  rePair: boolean;
  /** Label for the re-pair action; defaults to "Pair again" when omitted. G7/T6B uses "Re-pair". */
  rePairLabel?: string;
}

/** Map a typed client failure to the fixed mobile language. Unknown errors never claim a cause. */
export function describeError(error: unknown): ErrorView {
  if (error instanceof MobileError) {
    switch (error.kind) {
      case "unauthorized":
        return error.pending
          ? {
              tone: "pending",
              title: "Waiting for confirmation",
              detail: "Confirm this device on your workstation.",
              retry: false,
              rePair: false,
            }
          : {
              tone: "revoked",
              title: "This device is no longer paired",
              detail: "Pair again to continue.",
              retry: false,
              rePair: true,
            };
      case "needs_repair":
        // G7/T6B: the workstation refused the pairing twice, but the credential is kept (never auto-deleted).
        return {
          tone: "revoked",
          title: NEEDS_REPAIR_MESSAGE,
          detail: null,
          retry: false,
          rePair: true,
          rePairLabel: "Re-pair",
        };
      case "forbidden":
        return {
          tone: "forbidden",
          title: "Use the workstation for this",
          detail: error.message || null,
          retry: false,
          rePair: false,
        };
      case "disabled":
        return {
          tone: "disabled",
          title: "Remote access is disabled on the workstation",
          detail: null,
          retry: false,
          rePair: false,
        };
      case "confirmation_required":
        return {
          tone: "error",
          title: "The command needs confirmation",
          detail: "It was not sent.",
          retry: false,
          rePair: false,
        };
      case "network":
        return {
          tone: "network",
          title: "Cannot reach the workstation",
          detail: "Check the connection and try again.",
          retry: true,
          rePair: false,
        };
      case "rate_limited":
        return {
          tone: "network",
          title: "Too many requests",
          detail: "NEXUS will accept requests again in about 30 seconds. The pairing is kept.",
          retry: true,
          rePair: false,
        };
      case "clock":
        return {
          tone: "error",
          title: "This phone's clock is off",
          detail: "Requests are signed with the time. Set the phone to automatic time and retry. The pairing is kept.",
          retry: true,
          rePair: false,
        };
      case "host_mismatch":
        return {
          tone: "forbidden",
          title: "Not your NEXUS host",
          detail: "This server could not prove it is the host this app was paired with. Nothing it sent was used. "
            + "Check the address; if the host was reinstalled, pair again from its desktop.",
          retry: false,
          rePair: false,
        };
      case "http":
        return {
          tone: "error",
          title: "The workstation returned an error",
          detail: error.message || null,
          retry: true,
          rePair: false,
        };
    }
  }
  return {
    tone: "error",
    title: "Something went wrong",
    detail: error instanceof Error ? error.message : String(error),
    retry: true,
    rePair: false,
  };
}

/** True for a typed HTTP failure with one status (used by the diff viewer's 404 = no branch). */
export function isHttpStatus(error: unknown, status: number): boolean {
  return error instanceof MobileError && error.kind === "http" && error.status === status;
}

/** First non-empty line of an untrusted text, stripped of simple markdown markers and bounded for a headline. */
export function firstLine(text: string, max = 140): string | null {
  const line = text
    .split(/\r?\n/)
    .map((l) => l.replace(/^[#>*\-\s]+/, "").trim())
    .find((l) => l.length > 0);
  if (!line) return null;
  return line.length > max ? `${line.slice(0, max - 3)}…` : line;
}

// ------------------------------------------------------------------------------------------------ theme

let systemThemeApplied = false;

/**
 * Follow `prefers-color-scheme` for a shell that did not set `data-theme`; tokens.css owns both palettes and
 * defaults to dark. An explicit `data-theme` from the shell always wins. Never throws where matchMedia is absent.
 */
export function useFollowSystemTheme(): void {
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-color-scheme: light)");
    const apply = () => {
      const root = document.documentElement;
      if (root.dataset.theme && !systemThemeApplied) return; // the shell chose explicitly
      root.dataset.theme = query.matches ? "light" : "dark";
      systemThemeApplied = true;
    };
    apply();
    const onChange = () => apply();
    if (typeof query.addEventListener === "function") {
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    }
    // Older WebKit only has addListener/removeListener.
    query.addListener(onChange);
    return () => query.removeListener(onChange);
  }, []);
}

// ------------------------------------------------------------------------------------------------ layout

/** Page wrapper: single column, token background, safe-area aware (styles in mobile.css). */
export function MobileSurface({ children, className = "" }: { children: ReactNode; className?: string }) {
  useFollowSystemTheme();
  return <div className={`mt-app ${className}`}>{children}</div>;
}

/** Sticky page header with an optional back affordance and a right-side slot. */
export function ScreenHeader({ title, subtitle, onBack, right }: {
  title: ReactNode;
  subtitle?: ReactNode;
  onBack?: () => void;
  right?: ReactNode;
}) {
  return (
    <header className="mt-header">
      <div className="mt-header-main">
        {onBack && (
          <button type="button" className="mt-icon-btn mt-touch" aria-label="Back" onClick={onBack}>
            <ArrowLeft size={20} aria-hidden />
          </button>
        )}
        <div className="mt-header-text">
          <h1 className="mt-title">{title}</h1>
          {subtitle && <p className="mt-subtitle">{subtitle}</p>}
        </div>
      </div>
      {right && <div className="mt-header-right">{right}</div>}
    </header>
  );
}

/** NEXUS brand: the symbol plus the theme-appropriate wordmark. Both are plain images, never recoloured. */
export function BrandHeader({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`mt-brand ${compact ? "is-compact" : ""}`}>
      <img className="mt-brand-symbol" src={BRAND_ASSETS.symbolUrl} alt="" width={compact ? 28 : 40} height={compact ? 28 : 40} />
      <div className="mt-brand-text">
        <img className="mt-wm-on-dark" src={BRAND_ASSETS.wordmarkOnDarkUrl} alt={PRODUCT.name} />
        <img className="mt-wm-on-light" src={BRAND_ASSETS.wordmarkUrl} alt={PRODUCT.name} />
        {!compact && <span className="mt-brand-sub">{PRODUCT.subtitle}</span>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ navigation

export type NavTarget = "home" | "chat" | "controls";

/** One-handed bottom navigation. Every item is a >= 44 px touch target. */
export function BottomNav({ active, onNavigate }: { active: NavTarget; onNavigate: (target: NavTarget) => void }) {
  const items: { target: NavTarget; label: string; icon: ReactNode }[] = [
    { target: "home", label: "Home", icon: <Home size={20} aria-hidden /> },
    { target: "chat", label: "Chat", icon: <MessageSquare size={20} aria-hidden /> },
    { target: "controls", label: "Controls", icon: <SlidersHorizontal size={20} aria-hidden /> },
  ];
  return (
    <nav className="mt-nav" aria-label="Project sections">
      {items.map((item) => (
        <button
          key={item.target}
          type="button"
          className={`mt-nav-item mt-touch ${active === item.target ? "is-active" : ""}`}
          aria-current={active === item.target ? "page" : undefined}
          onClick={() => onNavigate(item.target)}
        >
          {item.icon}
          <span>{item.label}</span>
        </button>
      ))}
    </nav>
  );
}

// ------------------------------------------------------------------------------------------------ states

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p className="mt-loading" role="status">
      <Loader2 size={18} className="mt-spin" aria-hidden />
      {label}
    </p>
  );
}

export function EmptyState({ title, detail }: { title: string; detail?: ReactNode }) {
  return (
    <div className="mt-empty" role="status">
      <p className="mt-empty-title">{title}</p>
      {detail && <p className="mt-empty-detail">{detail}</p>}
    </div>
  );
}

/** Fixed mobile language for a typed failure, with retry/re-pair affordances where they help. */
export function ErrorNotice({ error, onRetry, onPairAgain }: {
  error: unknown;
  onRetry?: () => void;
  onPairAgain?: () => void;
}) {
  const view = describeError(error);
  const icon = view.tone === "network" ? <WifiOff size={18} aria-hidden /> : <AlertTriangle size={18} aria-hidden />;
  return (
    <div className={`mt-error mt-error-${view.tone}`} role="alert">
      <div className="mt-error-head">
        {icon}
        <span>{view.title}</span>
      </div>
      {view.detail && <p className="mt-error-detail">{view.detail}</p>}
      <div className="mt-error-actions">
        {view.retry && onRetry && (
          <button type="button" className="mt-btn mt-touch" onClick={onRetry}>Retry</button>
        )}
        {view.rePair && onPairAgain && (
          <button type="button" className="mt-btn mt-touch mt-primary" onClick={onPairAgain}>
            {view.rePairLabel ?? "Pair again"}
          </button>
        )}
      </div>
    </div>
  );
}

/**
 * G7/T6B: show the persisted re-pair notice on load. The client keeps the credential and records `needsRepair`;
 * this reads it once on mount so a reload still shows the way back to pairing even before a request is made.
 * `onPairAgain` is the app's existing pairing navigation (the same `goPair` the screens already pass).
 */
export function NeedsRepairNotice({ client, onPairAgain }: {
  client: Pick<MobileClientLike, "needsRepair">;
  onPairAgain?: () => void;
}) {
  const [needsRepair, setNeedsRepair] = useState(false);
  useEffect(() => {
    let alive = true;
    if (typeof client.needsRepair !== "function") return;
    client.needsRepair().then((value) => {
      if (alive) setNeedsRepair(value);
    }).catch(() => {
      // A store read failure is treated as "no flag": the next request still reports the truth.
    });
    return () => {
      alive = false;
    };
  }, [client]);
  if (!needsRepair) return null;
  return <ErrorNotice error={new MobileError("needs_repair", NEEDS_REPAIR_MESSAGE)} onPairAgain={onPairAgain} />;
}

// ------------------------------------------------------------------------------------------------ confirmation

/**
 * A short confirmation sheet for the standard command tier (D52). It never submits by itself; the caller sends only
 * from `onConfirm`. Emergency-tier controls never use this.
 */
export function ConfirmSheet({ open, title, body, confirmLabel = "Confirm", danger = false, busy = false, onConfirm, onCancel }: {
  open: boolean;
  title: string;
  body?: ReactNode;
  confirmLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div className="mt-sheet-backdrop" role="presentation" onClick={() => { if (!busy) onCancel(); }}>
      <div className="mt-sheet" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <h2 className="mt-sheet-title">{title}</h2>
        {body && <div className="mt-sheet-body">{body}</div>}
        <div className="mt-sheet-actions">
          <button type="button" className="mt-btn mt-touch mt-ghost" onClick={onCancel} disabled={busy}>Cancel</button>
          <button type="button" className={`mt-btn mt-touch ${danger ? "mt-danger" : "mt-primary"}`} onClick={onConfirm} disabled={busy}>
            {busy ? "Sending…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ hold to confirm

/** How long the emergency stop must be held before it fires (mandate B9: one tap, no dialog). */
export const HOLD_MS = 1000;

/**
 * Press-and-hold button: it fires exactly once after `HOLD_MS`; releasing early or a short tap cancels. The visible
 * fill is CSS only. There is deliberately no confirmation dialog for the emergency tier.
 */
export function HoldButton({ label, holdingLabel = "Keep holding…", onConfirm, disabled = false, className = "" }: {
  label: string;
  holdingLabel?: string;
  onConfirm: () => void | Promise<void>;
  disabled?: boolean;
  className?: string;
}) {
  const [holding, setHolding] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fired = useRef(false);

  const clear = () => {
    if (timer.current !== null) {
      clearTimeout(timer.current);
      timer.current = null;
    }
  };

  useEffect(() => clear, []);

  const start = () => {
    if (disabled || timer.current !== null) return;
    fired.current = false;
    setHolding(true);
    timer.current = setTimeout(() => {
      timer.current = null;
      fired.current = true;
      setHolding(false);
      void onConfirm();
    }, HOLD_MS);
  };

  const release = () => {
    if (fired.current) {
      fired.current = false;
      return;
    }
    clear();
    setHolding(false);
  };

  return (
    <button
      type="button"
      className={`mt-btn mt-touch mt-hold ${holding ? "is-holding" : ""} ${className}`.trim()}
      aria-label={label}
      data-holding={holding ? "true" : "false"}
      disabled={disabled}
      onPointerDown={(e) => { e.preventDefault(); start(); }}
      onPointerUp={release}
      onPointerLeave={release}
      onPointerCancel={release}
      onKeyDown={(e) => {
        if (e.key === " " || e.key === "Enter") { e.preventDefault(); start(); }
      }}
      onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") release(); }}
    >
      <span className="mt-hold-label">
        <ShieldAlert size={18} aria-hidden />
        {holding ? holdingLabel : label}
      </span>
      <span className="mt-hold-track" aria-hidden>
        <span className="mt-hold-fill" />
      </span>
    </button>
  );
}
