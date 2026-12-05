// File browser for a task's committed tree (mission W6A, DECISIONS D70).
//
// Every string from the API is UNTRUSTED repository content: paths, names, notes and text are rendered as React text
// only (one row per line, no HTML construction). Content is read through the Bridge from the task's branch (After)
// or its base (Before); a missing tree/file (null) is reported as such, never invented.

import { useEffect, useMemo, useState } from "react";
import type { JSX } from "react";
import { FileText, Folder } from "lucide-react";
import type { Bridge } from "../api/bridge";
import type { TaskFile, TaskRef, TaskTree, TaskTreeEntry } from "../api/types";
import "./FileBrowser.css";

const TRUNCATED_FILE = "File truncated: only the first 256 KiB are shown";
const ROOT_LABEL = "root";

/** Human size for a listing row. A missing size is said, not guessed. */
export function formatSize(size: number | null): string {
  if (size === null) return "size unknown";
  if (size < 1024) return `${size} B`;
  const kib = size / 1024;
  return `${kib >= 100 ? Math.round(kib) : kib.toFixed(1)} KiB`;
}

/**
 * Split untrusted text into display lines. A single trailing newline is the file terminator, not an extra empty
 * line; an empty string is an empty file. Any other blank line is preserved.
 */
export function fileLines(text: string): string[] {
  if (text === "") return [];
  const body = text.endsWith("\n") ? text.slice(0, -1) : text;
  return body.split("\n");
}

/** Directories first, then files, each group sorted by name. Never mutates the API array. */
export function sortEntries(entries: TaskTreeEntry[]): TaskTreeEntry[] {
  return [...entries].sort((a, b) => {
    if (a.type !== b.type) return a.type === "dir" ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
}

function refPhrase(ref: TaskRef): string {
  return ref === "base" ? "before this task" : "on the task branch";
}

export function FileBrowser(props: { bridge: Bridge; projectId: string; taskId: string }): JSX.Element {
  const { bridge, projectId, taskId } = props;

  // After = the task's committed branch (default); Before = its base.
  const [ref, setRef] = useState<TaskRef>("branch");
  const [path, setPath] = useState("");

  const [tree, setTree] = useState<TaskTree | null | undefined>(undefined);
  const [treeLoading, setTreeLoading] = useState(true);
  const [treeError, setTreeError] = useState<string | null>(null);
  const [treeReload, setTreeReload] = useState(0);

  const [openPath, setOpenPath] = useState<string | null>(null);
  const [file, setFile] = useState<TaskFile | null | undefined>(undefined);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [fileReload, setFileReload] = useState(0);

  // Each load is cancelled when its inputs change, so a slow response can never overwrite newer state.
  useEffect(() => {
    let cancelled = false;
    setTreeLoading(true);
    setTreeError(null);
    bridge.taskTree(projectId, taskId, path, ref).then((result) => {
      if (cancelled) return;
      setTree(result);
      setTreeLoading(false);
    }).catch((err) => {
      if (cancelled) return;
      // Keep the previous listing visible; the alert and Retry sit above it.
      setTreeError(String(err));
      setTreeLoading(false);
    });
    return () => { cancelled = true; };
  }, [bridge, projectId, taskId, path, ref, treeReload]);

  useEffect(() => {
    if (openPath === null) return;
    let cancelled = false;
    setFileLoading(true);
    setFileError(null);
    bridge.taskFile(projectId, taskId, openPath, ref).then((result) => {
      if (cancelled) return;
      setFile(result);
      setFileLoading(false);
    }).catch((err) => {
      if (cancelled) return;
      setFileError(String(err));
      setFileLoading(false);
    });
    return () => { cancelled = true; };
  }, [bridge, projectId, taskId, openPath, ref, fileReload]);

  const entries = useMemo(() => (tree ? sortEntries(tree.entries) : []), [tree]);
  const segments = useMemo(() => (path === "" ? [] : path.split("/").filter(Boolean)), [path]);
  const crumbs = useMemo(
    () => segments.map((label, index) => ({ label, path: segments.slice(0, index + 1).join("/") })),
    [segments],
  );

  const navigate = (next: string) => {
    if (next === path) return;
    setPath(next);
    setOpenPath(null);
    setFile(undefined);
    setFileError(null);
    setFileLoading(false);
  };

  const changeRef = (next: TaskRef) => {
    if (next === ref) return;
    setRef(next);
    // The directory and any open file reload on the other ref (effects keyed by ref).
  };

  const openFile = (next: string) => {
    setOpenPath(next);
    setFile(undefined);
    setFileError(null);
  };

  const lines = file && file.text !== null ? fileLines(file.text) : [];

  return (
    <div className="fb">
      <header className="fb-top">
        <div className="fb-toggle" role="group" aria-label="Reference">
          <button type="button" className="fb-toggle-btn" aria-pressed={ref === "branch"} onClick={() => changeRef("branch")}>
            After
          </button>
          <button type="button" className="fb-toggle-btn" aria-pressed={ref === "base"} onClick={() => changeRef("base")}>
            Before
          </button>
        </div>
        <span className="fb-ref-label">
          {ref === "branch" ? "task branch" : "base, before this task"}
        </span>
        {tree && <span className="fb-ref-name mono">{tree.ref_name}</span>}
      </header>

      <nav className="fb-crumbs" aria-label="Breadcrumb">
        <button type="button" className="fb-crumb" aria-current={path === "" ? "page" : undefined}
                onClick={() => navigate("")}>{ROOT_LABEL}</button>
        {crumbs.map((crumb) => (
          <span key={crumb.path} className="fb-crumb-wrap">
            <span className="fb-crumb-sep" aria-hidden>/</span>
            <button type="button" className="fb-crumb" aria-current={path === crumb.path ? "page" : undefined}
                    onClick={() => navigate(crumb.path)}>{crumb.label}</button>
          </span>
        ))}
      </nav>

      <div className="fb-body">
        <div className="fb-listing" aria-label="Directory listing">
          {treeLoading && (
            <p role="status" className="fb-status"><span className="spinner" aria-hidden /> Loading files…</p>
          )}
          {treeError !== null && (
            <div role="alert" className="fb-error">
              <span className="fb-error-text">{treeError}</span>
              <button type="button" className="btn ghost fb-retry" onClick={() => setTreeReload((n) => n + 1)}>Retry</button>
            </div>
          )}

          {tree === null && (
            <p className="fb-state">
              This directory does not exist {refPhrase(ref)}.
              {" "}
              <button type="button" className="btn ghost fb-root" onClick={() => navigate("")}>Go to root</button>
            </p>
          )}

          {tree && (
            <>
              <p className="fb-note">{tree.note}</p>
              {tree.truncated && <p role="status" className="fb-truncated">listing truncated</p>}
              {entries.length === 0 ? (
                <p className="fb-empty">This directory is empty.</p>
              ) : (
                <ul className="fb-entries">
                  {entries.map((entry) => (
                    <li key={entry.path}>
                      {entry.type === "dir" ? (
                        <button type="button" className="fb-entry fb-dir" onClick={() => navigate(entry.path)}
                                title={`Open ${entry.name}`}>
                          <Folder size={14} aria-hidden className="fb-icon" />
                          <span className="fb-name">{entry.name}</span>
                        </button>
                      ) : (
                        <button type="button" className={`fb-entry fb-file${openPath === entry.path ? " is-open" : ""}`}
                                aria-current={openPath === entry.path ? "true" : undefined}
                                onClick={() => openFile(entry.path)} title={`View ${entry.name}`}>
                          <FileText size={14} aria-hidden className="fb-icon" />
                          <span className="fb-name">{entry.name}</span>
                          <span className="fb-size num">{formatSize(entry.size)}</span>
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>

        <div className="fb-viewer">
          {fileError !== null && (
            <div role="alert" className="fb-error">
              <span className="fb-error-text">{fileError}</span>
              <button type="button" className="btn ghost fb-retry" onClick={() => setFileReload((n) => n + 1)}>Retry</button>
            </div>
          )}
          {fileLoading && (
            <p role="status" className="fb-status"><span className="spinner" aria-hidden /> Loading file…</p>
          )}

          {openPath === null ? (
            <p className="fb-empty">Select a file to view its contents.</p>
          ) : file === null ? (
            <p className="fb-state">
              {ref === "base" ? "not present before this task" : "removed by this task"}
            </p>
          ) : file ? (
            <>
              <div className="fb-file-head">
                <span className="fb-file-path mono">{file.path}</span>
                <span className="fb-file-meta">{file.ref_name} · {formatSize(file.size)}</span>
              </div>
              {file.truncated && <p role="status" className="fb-truncated">{TRUNCATED_FILE}</p>}
              {file.binary || file.text === null ? (
                <p className="fb-binary">binary file, {file.size} bytes — not shown</p>
              ) : lines.length === 0 ? (
                <p className="fb-empty">empty file</p>
              ) : (
                <div className="fb-code" role="group" aria-label={`File content: ${file.path}`}>
                  {lines.map((line, index) => (
                    <div className="fb-line" key={index}>
                      <span className="fb-line-no" aria-hidden>{index + 1}</span>
                      <span className="fb-line-text">{line}</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
