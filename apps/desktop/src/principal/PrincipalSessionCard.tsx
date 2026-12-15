// APP_VISION_GAP §4 "Interim" (plan item LS1): a small read-only card answering "who is acting as the principal
// right now?" from the existing `HonestStatus` contract. Interactive sessions are named as such and never presented
// as NEXUS's own principal; task ids and other raw identifiers never reach the owner here.
import type { JSX } from "react";
import type { HonestStatus } from "../api/bridge";

/** The muted worker-count line under the headline. */
export function workerCountText(count: number): string {
  if (count <= 0) return "No workers running";
  if (count === 1) return "1 worker running";
  return `${count} workers running`;
}

function accountText(account: string | null): string {
  const trimmed = account?.trim();
  return trimmed ? trimmed : "not reported";
}

export function PrincipalSessionCard({ status }: { status: HonestStatus | null }): JSX.Element {
  if (!status) {
    return (
      <section className="principal-session-card panel" aria-label="Who is acting as the principal">
        <p className="principal-session-detail" style={{ margin: 0 }}>
          This NEXUS cannot show who is acting as the principal yet.
        </p>
      </section>
    );
  }

  const principal = status.who.principal;
  const workers = workerCountText(status.who.workers.length);

  if (!principal) {
    return (
      <section className="principal-session-card panel" aria-label="Who is acting as the principal">
        <p className="principal-session-headline" style={{ margin: 0, fontWeight: 600 }}>
          The principal is not running right now.
        </p>
        <p className="muted small principal-session-workers" style={{ margin: 0 }}>{workers}</p>
      </section>
    );
  }

  const interactive = principal.kind === "interactive";
  const headline = interactive
    ? "An interactive session is acting as the principal"
    : "NEXUS's own principal is working";
  const account = accountText(principal.account);
  const detail = interactive
    ? `Model ${principal.model}, account ${account}. NEXUS does not start its own principal while it works.`
    : `Model ${principal.model}, account ${account}.`;

  return (
    <section className="principal-session-card panel" aria-label="Who is acting as the principal">
      <p className="principal-session-headline" style={{ margin: 0, fontWeight: 600 }}>{headline}</p>
      <p className="principal-session-detail" style={{ margin: 0 }}>{detail}</p>
      <p className="muted small principal-session-workers" style={{ margin: 0 }}>{workers}</p>
    </section>
  );
}
