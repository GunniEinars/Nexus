// AP3 (plan APP_VISION_GAP §7.1 "At the end"): a small read-only card for the last ended Autopilot run.
// Active runs are shown by the app itself, so this card renders nothing for a missing or active run.
import type { JSX } from "react";
import type { AutopilotRun } from "../api/bridge";

const NOT_RECORDED = "not recorded";

const TIME_OPTIONS: Intl.DateTimeFormatOptions = { weekday: "short", hour: "2-digit", minute: "2-digit" };

function formatTime(value: string | null | undefined): string {
  if (!value) return NOT_RECORDED;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return NOT_RECORDED;
  return date.toLocaleString(undefined, TIME_OPTIONS);
}

export function LastRunCard({ run }: { run: AutopilotRun | null | undefined }): JSX.Element | null {
  if (!run || run.active) return null;

  const started = formatTime(run.started_utc);
  const ended = formatTime(run.ended_utc);
  const reason = run.end_reason && run.end_reason.trim() ? run.end_reason : NOT_RECORDED;
  const limit = run.limit && run.limit.trim() ? run.limit : NOT_RECORDED;

  return (
    <section className="autopilot-last-run" aria-label="Last Autopilot run">
      <h3>Last Autopilot run</h3>
      <p>Started {started}</p>
      <p>Ended {ended}, {reason}</p>
      <p>Run limit: {limit}</p>
      <p>The Handback report is on the Handback page.</p>
    </section>
  );
}
