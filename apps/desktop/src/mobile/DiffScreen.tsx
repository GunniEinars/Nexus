// Read-only task diff (mission R2, task R2-B). Parsing reuses the desktop's `review/diff.ts`; every path, commit
// subject and patch line is untrusted and rendered as React text. Files collapse; add/del/context rows carry their
// line numbers and a marker. A 404 means the task has no branch yet. No notes on mobile in R2.
import { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { TaskDiff } from "../api/types";
import { parseUnifiedDiff, type DiffFile, type DiffLine } from "../review/diff";
import {
  ErrorNotice, Loading, MobileSurface, ScreenHeader, isHttpStatus, taskDiffPath,
  type MobileClientLike,
} from "./shared";

interface Section {
  key: string;
  path: string;
  additions: number | null;
  deletions: number | null;
  parsed: DiffFile | null;
}

function marker(line: DiffLine): string {
  if (line.kind === "add") return "+";
  if (line.kind === "del") return "−";
  if (line.kind === "meta") return "\\";
  return "";
}

function buildSections(diff: TaskDiff): Section[] {
  const parsed = parseUnifiedDiff(diff.patch ?? "");
  const byPath = new Map<string, DiffFile>();
  for (const file of parsed) {
    if (file.newPath) byPath.set(file.newPath, file);
    if (file.oldPath && !byPath.has(file.oldPath)) byPath.set(file.oldPath, file);
  }
  const used = new Set<DiffFile>();
  const sections: Section[] = (diff.files ?? []).map((file, index) => {
    const match = byPath.get(file.path) ?? null;
    if (match) used.add(match);
    return { key: `f${index}`, path: file.path, additions: file.additions, deletions: file.deletions, parsed: match };
  });
  for (const file of parsed) {
    if (used.has(file)) continue;
    sections.push({
      key: `p${sections.length}`,
      path: file.newPath ?? file.oldPath ?? "unknown",
      additions: null,
      deletions: null,
      parsed: file,
    });
  }
  return sections;
}

function countLabel(additions: number | null, deletions: number | null, parsed: DiffFile | null): string {
  if (additions === null || deletions === null) return parsed?.status === "binary" ? "binary" : "unknown";
  return `+${additions} −${deletions}`;
}

export function DiffScreen({ client, projectId, taskId, onBack, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  taskId: string;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  // undefined = loading, null = no branch yet.
  const [diff, setDiff] = useState<TaskDiff | null | undefined>(undefined);
  const [error, setError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  useEffect(() => {
    let alive = true;
    setDiff(undefined);
    setError(null);
    setCollapsed({});
    client.get<TaskDiff>(taskDiffPath(projectId, taskId))
      .then((result) => { if (alive) setDiff(result); })
      .catch((e) => {
        if (!alive) return;
        if (isHttpStatus(e, 404)) setDiff(null);
        else setError(e);
      });
    return () => { alive = false; };
  }, [client, projectId, taskId, reload]);

  const sections = useMemo(() => (diff ? buildSections(diff) : []), [diff]);

  return (
    <MobileSurface>
      <ScreenHeader title="Changes" subtitle={taskId} onBack={onBack} />
      <div className="mt-main is-notabbed">
        {error != null ? (
          <ErrorNotice error={error} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : diff === undefined ? (
          <Loading label="Loading changes…" />
        ) : diff === null ? (
          <p className="mt-empty" role="status">No branch yet — this task has no changes to review.</p>
        ) : (
          <>
            <div className="mt-card">
              <div className="mt-card-head">
                <h2 className="mt-card-title">Branch</h2>
                <span className="mt-card-sub">read-only</span>
              </div>
              <p className="mt-mono mt-muted">
                {diff.branch} ← {diff.base}
              </p>
              {diff.commits.length > 0 ? (
                <ul className="mt-rows" aria-label="Commits">
                  {diff.commits.map((commit, index) => (
                    <li key={`${commit.sha}-${index}`} className="mt-row">
                      <span className="mt-row-tail mt-mono">{commit.sha.slice(0, 7)}</span>
                      <span className="mt-row-main">{commit.subject}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-muted mt-small">No commits on this branch.</p>
              )}
            </div>

            {diff.truncated && (
              <p role="status" className="mt-truncated">
                The diff was truncated at 400 kB; some files or lines are missing.
              </p>
            )}

            {sections.length === 0 ? (
              <p className="mt-empty" role="status">No changes against base.</p>
            ) : (
              <div aria-label="Changed files">
                {sections.map((section) => {
                  const isCollapsed = collapsed[section.key] === true;
                  const parsed = section.parsed;
                  return (
                    <section key={section.key} className="mt-file" aria-label={`Changes for ${section.path}`}>
                      <button
                        type="button"
                        className="mt-file-toggle mt-touch"
                        aria-expanded={!isCollapsed}
                        aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${section.path}`}
                        onClick={() => setCollapsed((prev) => ({ ...prev, [section.key]: !isCollapsed }))}
                      >
                        {isCollapsed ? <ChevronRight size={16} aria-hidden /> : <ChevronDown size={16} aria-hidden />}
                        <span className="mt-file-path">{section.path}</span>
                        <span className="mt-file-count">{countLabel(section.additions, section.deletions, parsed)}</span>
                      </button>

                      {!isCollapsed && (
                        <div>
                          {parsed === null ? (
                            <p className="mt-muted mt-small" style={{ padding: "var(--s-3)" }}>
                              No textual changes for this file.
                            </p>
                          ) : parsed.status === "binary" ? (
                            <p className="mt-muted mt-small" style={{ padding: "var(--s-3)" }}>Binary file — no text diff.</p>
                          ) : parsed.hunks.length === 0 ? (
                            <p className="mt-muted mt-small" style={{ padding: "var(--s-3)" }}>No line changes in this file.</p>
                          ) : (
                            parsed.hunks.map((hunk, hunkIndex) => (
                              <div key={`${section.key}:h${hunkIndex}`}>
                                <div className="mt-hunk-head">{hunk.header}</div>
                                <div className="mt-diff-rows">
                                  {hunk.lines.map((line, lineIndex) => (
                                    <div key={`${section.key}:${hunkIndex}:${lineIndex}`}
                                         className={`mt-diff-row is-${line.kind}`} data-kind={line.kind}>
                                      <span className="mt-diff-no">{line.oldNo ?? ""}</span>
                                      <span className="mt-diff-no">{line.newNo ?? ""}</span>
                                      <span className="mt-diff-marker" aria-hidden>{marker(line)}</span>
                                      <span className="mt-diff-text">{line.text}</span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            ))
                          )}
                        </div>
                      )}
                    </section>
                  );
                })}
              </div>
            )}
          </>
        )}
      </div>
    </MobileSurface>
  );
}
