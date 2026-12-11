// G4: the repository state card. It renders exactly the read-only `GET /v1/projects/{id}/git-state` contract in
// plain words: the current branch, uncommitted files, the remote and its upstream, how main and the team branch
// differ, the last fetch, and any git errors as calm notes. Commit ids never reach the owner here.
import { useEffect, useState } from "react";
import type { JSX } from "react";
import type { Bridge, GitState } from "../../api/bridge";
import { Panel } from "../../design/primitives";
import "./GitCard.css";

/** Shown when the API has no git-state route (an older NEXUS). */
export const GIT_STATE_UNAVAILABLE = "Repository details need a newer NEXUS";
/** Shown when the read itself failed; the card stays calm and never pretends the repository is clean. */
export const GIT_STATE_READ_FAILED = "The repository state could not be read just now.";

export function fileChangesText(n: number): string {
  if (n <= 0) return "clean";
  return n === 1 ? "1 uncommitted file" : `${n} uncommitted files`;
}

export function commitsText(n: number): string {
  return n === 1 ? "1 commit" : `${n} commits`;
}

function changesText(n: number): string {
  return n === 1 ? "1 change" : `${n} changes`;
}

/** `null` means no fetch has been recorded yet; an unreadable time is said, never echoed raw. */
export function lastFetchText(iso: string | null): string {
  if (!iso) return "never";
  const t = Date.parse(iso);
  return Number.isNaN(t) ? "at an unknown time" : new Date(t).toLocaleString();
}

export function remoteText(state: GitState): string {
  const { name, url } = state.remote;
  if (name && url) return `${name} (${url})`;
  if (name) return `${name} (no address recorded)`;
  if (url) return url;
  return "No remote is set up.";
}

export function upstreamText(state: GitState): string {
  const upstream = state.upstream;
  if (!upstream) return "No upstream is set up.";
  const { ahead, behind } = state;
  if (ahead === null && behind === null) return `Upstream is ${upstream}.`;
  if (ahead === 0 && behind === 0) return `Up to date with ${upstream}.`;
  const parts: string[] = [];
  if (ahead !== null && ahead !== 0) parts.push(`${commitsText(ahead)} ahead of ${upstream}`);
  if (behind !== null && behind !== 0) parts.push(`${commitsText(behind)} behind ${upstream}`);
  return parts.length ? `${parts.join(" and ")}.` : `Upstream is ${upstream}.`;
}

/** The main branch against the team's integration branch, in the owner's words. `main.behind_integration` is the
 *  team's work waiting for main; `main.ahead_of_integration` is the owner's own work main has and the team has not
 *  seen. The integration branch's own counters are the fallback when main's are unknown. */
export function comparisonLines(state: GitState): string[] {
  if (!state.main.exists && !state.integration.exists) {
    return ["Neither a main branch nor a team branch exists yet."];
  }
  if (!state.main.exists) return ["There is no main branch yet."];
  if (!state.integration.exists) return ["There is no team integration branch yet."];
  const waiting = state.main.behind_integration ?? state.integration.ahead;
  const unseen = state.main.ahead_of_integration ?? state.integration.behind;
  const lines: string[] = [];
  if (waiting === null) lines.push("How the team branch compares with main is not known.");
  else if (waiting <= 0) lines.push("The team has no changes waiting.");
  else lines.push(`The team has ${changesText(waiting)} waiting.`);
  if (unseen === null) lines.push("How main compares with the team branch is not known.");
  else if (unseen <= 0) lines.push("Main has nothing the team has not seen.");
  else lines.push(`Main has ${commitsText(unseen)} the team has not seen.`);
  return lines;
}

export function GitCard({ bridge, projectId }: { bridge: Bridge; projectId: string }): JSX.Element {
  const [info, setInfo] = useState<GitState | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    setLoaded(false);
    setFailed(false);
    setInfo(null);
    void (async () => {
      try {
        const next = await bridge.gitState(projectId);
        if (active) setInfo(next);
      } catch {
        if (active) setFailed(true);
      } finally {
        if (active) setLoaded(true);
      }
    })();
    return () => { active = false; };
  }, [bridge, projectId]);

  if (!loaded) {
    return (
      <Panel title="Repository state" className="git-card">
        <p className="muted">Checking the repository…</p>
      </Panel>
    );
  }

  if (failed) {
    return (
      <Panel title="Repository state" className="git-card">
        <p className="warn" role="status">{GIT_STATE_READ_FAILED}</p>
      </Panel>
    );
  }

  if (!info) {
    return (
      <Panel title="Repository state" className="git-card">
        <p>{GIT_STATE_UNAVAILABLE}</p>
      </Panel>
    );
  }

  const lines = comparisonLines(info);
  return (
    <Panel title="Repository state" className="git-card">
      <dl className="kv">
        <dt>Branch</dt>
        <dd>{info.branch ?? "No branch checked out"}</dd>
        <dt>Changes</dt>
        <dd>{fileChangesText(info.dirty_files)}</dd>
        <dt>Remote</dt>
        <dd>{remoteText(info)}</dd>
        <dt>Upstream</dt>
        <dd>{upstreamText(info)}</dd>
        <dt>Last fetch</dt>
        <dd>{lastFetchText(info.last_fetch_utc)}</dd>
      </dl>

      <div className="git-compare">
        <h3>Compared with main</h3>
        <ul>
          {lines.map((line) => <li key={line}>{line}</li>)}
        </ul>
      </div>

      {info.errors.length > 0 && (
        <div className="banner banner-amber" role="status" aria-label="Repository warnings">
          <div>
            <strong>Some repository details could not be read</strong>
            <ul>{info.errors.map((error, index) => <li key={index}>{error}</li>)}</ul>
          </div>
        </div>
      )}
    </Panel>
  );
}
