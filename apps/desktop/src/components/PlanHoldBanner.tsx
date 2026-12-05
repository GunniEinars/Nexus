// Plan-hold banner for Mission Control (D66). Purely presentational: it renders the open plan holds derived by
// plans/holds and points the owner at the Principal workspace, where the approval actually happens. It never
// offers an Approve button itself: the supervisor only accepts the owner's approval (D66). Message ids and task
// ids come from event payloads and are untrusted display data, rendered as React text, never as HTML.
import { CircleAlert } from "lucide-react";
import type { PlanHoldState } from "../plans/holds";
import { Mono, Timestamp } from "../design/primitives";
import "./PlanHoldBanner.css";

export interface PlanHoldBannerProps {
  state: PlanHoldState;
  onOpenPrincipal: () => void;
}

/** Exact held-task count. Zero is said in words, never shown as a bare "0 held tasks". */
export function heldText(count: number): string {
  return count === 0 ? "no tasks registered yet" : `${count} held task${count === 1 ? "" : "s"}`;
}

function hasTime(iso: string): boolean {
  return iso !== "" && !Number.isNaN(Date.parse(iso));
}

export function PlanHoldBanner({ state, onOpenPrincipal }: PlanHoldBannerProps) {
  const open = Array.isArray(state?.open) ? state.open : [];
  if (open.length === 0) return null;

  const multiple = open.length > 1;
  const first = open[0];

  return (
    <section
      className="ph-banner"
      role="status"
      aria-live="polite"
      aria-label={multiple ? "Plans awaiting approval" : "Plan awaiting approval"}
    >
      <span className="ph-icon" aria-hidden>
        <CircleAlert size={18} />
      </span>
      <div className="ph-body">
        <div className="ph-title">
          {multiple ? `${open.length} plans awaiting your approval` : "Plan awaiting your approval"}
        </div>
        {multiple ? (
          <ul className="ph-list">
            {open.map((hold) => (
              <li key={hold.messageId}>
                <Mono>{hold.messageId}</Mono>
                <span className="ph-sep" aria-hidden>·</span>
                <span>{heldText(hold.heldTaskIds.length)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <>
            <div className="ph-meta">
              <Mono>{first.messageId}</Mono>
              <span className="ph-sep" aria-hidden>·</span>
              <span className="ph-held">{heldText(first.heldTaskIds.length)}</span>
              {hasTime(first.openedUtc) && (
                <>
                  <span className="ph-sep" aria-hidden>·</span>
                  <span className="ph-opened">opened <Timestamp iso={first.openedUtc} /></span>
                </>
              )}
            </div>
            <p className="ph-copy">
              Tasks registered for this plan wait until you approve it in the Principal workspace.
            </p>
          </>
        )}
        {state.windowComplete === false && (
          <p className="ph-window-note">
            Older plan history is outside the loaded window; counts may be incomplete.
          </p>
        )}
      </div>
      <button type="button" className="btn ph-open" onClick={onOpenPrincipal}>
        Open Principal workspace
      </button>
    </section>
  );
}
