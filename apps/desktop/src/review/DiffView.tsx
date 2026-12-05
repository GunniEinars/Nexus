// Task diff inspector with line-level review notes (mission W1, task W1-C; DECISIONS D41, D47).
//
// Everything in the served diff is untrusted: the patch, paths, commit subjects and branch names are rendered only
// as React text. Parsing comes from W1-A (`parseUnifiedDiff`) and the principal message from W1-B
// (`composeNotesMessage`); this view only orchestrates loading, drafting and the single submit call.

import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, TaskDiff } from "../api/types";
import { parseUnifiedDiff, type DiffFile, type DiffLine } from "./diff";
import { composeNotesMessage, type ReviewNote } from "./notes";
import "./DiffView.css";

const TRUNCATED_NOTE = "The diff was truncated at 400 kB; some files or lines are missing";
const SENT_NOTE = "Sent to the principal — accepted, not yet answered";
const NO_BRANCH = "No branch yet — this task has no changes to review";
const NO_CHANGES = "No changes against base";

type Side = "new" | "old";

interface Section {
  key: string;
  path: string;
  additions: number | null;
  deletions: number | null;
  parsed: DiffFile | null;
}

interface EditorState {
  key: string;
  path: string;
  side: Side;
  line: number;
  code: string;
  text: string;
  editingId: string | null;
}

function displayCount(additions: number | null, deletions: number | null, parsed: DiffFile | null): JSX.Element {
  if (additions === null || deletions === null) {
    return <span className="dv-count-unknown">{parsed?.status === "binary" ? "binary" : "unknown"}</span>;
  }
  return (
    <>
      <span className="dv-count-add">+{additions}</span>
      <span className="dv-count-del">−{deletions}</span>
    </>
  );
}

function marker(kind: DiffLine["kind"]): string {
  if (kind === "add") return "+";
  if (kind === "del") return "−";
  return "";
}

/** Side and line number a note on this row attaches to: `del` → old, `add`/`ctx` → new, `meta` → none. */
function noteTarget(line: DiffLine): { side: Side; number: number } | null {
  if (line.kind === "meta") return null;
  if (line.kind === "del") return line.oldNo === null ? null : { side: "old", number: line.oldNo };
  return line.newNo === null ? null : { side: "new", number: line.newNo };
}

function noteKey(path: string, side: Side, line: number): string {
  return `${path}\u0000${side}\u0000${line}`;
}

export function DiffView(props: {
  bridge: Bridge;
  projectId: string;
  taskId: string;
  submit: (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;
  /** True when the host cannot send owner commands (for example an embedded preview): drafting is still allowed. */
  sendingUnavailable?: boolean;
}): JSX.Element {
  const { bridge, projectId, taskId, submit, sendingUnavailable = false } = props;

  // undefined = loading, null = the task has no branch (the API resolves 404 to null).
  const [diff, setDiff] = useState<TaskDiff | null | undefined>(undefined);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notes, setNotes] = useState<ReviewNote[]>([]);
  const [collapsed, setCollapsed] = useState<Record<number, boolean>>({});
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const sendingRef = useRef(false);
  const noteSeq = useRef(0);
  const sectionRefs = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    let cancelled = false;
    setDiff(undefined);
    setLoadError(null);
    setNotes([]);
    setEditor(null);
    setCollapsed({});
    setSending(false);
    setSendError(null);
    setSent(false);
    sendingRef.current = false;

    bridge.taskDiff(projectId, taskId).then((result) => {
      if (!cancelled) setDiff(result);
    }).catch((err) => {
      if (!cancelled) setLoadError(String(err));
    });
    return () => { cancelled = true; };
  }, [bridge, projectId, taskId]);

  const parsed = useMemo(() => parseUnifiedDiff(diff?.patch ?? ""), [diff?.patch]);

  const sections = useMemo<Section[]>(() => {
    if (!diff) return [];
    const byPath = new Map<string, DiffFile>();
    for (const file of parsed) {
      if (file.newPath) byPath.set(file.newPath, file);
      if (file.oldPath && !byPath.has(file.oldPath)) byPath.set(file.oldPath, file);
    }
    const used = new Set<DiffFile>();
    const list: Section[] = diff.files.map((file, index) => {
      const match = byPath.get(file.path) ?? null;
      if (match) used.add(match);
      return { key: `f${index}`, path: file.path, additions: file.additions, deletions: file.deletions, parsed: match };
    });
    // A parsed file the numstat list did not name must still be visible rather than silently dropped.
    for (const file of parsed) {
      if (used.has(file)) continue;
      list.push({
        key: `p${list.length}`,
        path: file.newPath ?? file.oldPath ?? "unknown",
        additions: null,
        deletions: null,
        parsed: file,
      });
    }
    return list;
  }, [diff, parsed]);

  /** Inline key for each note target, so a note edited from the panel opens under its line. */
  const keyByNote = useMemo(() => {
    const map = new Map<string, string>();
    sections.forEach((section) => {
      section.parsed?.hunks.forEach((hunk, hunkIndex) => {
        hunk.lines.forEach((line, lineIndex) => {
          const target = noteTarget(line);
          if (target) map.set(noteKey(section.path, target.side, target.number), `${section.key}:${hunkIndex}:${lineIndex}`);
        });
      });
    });
    return map;
  }, [sections]);

  const head = diff && diff.commits.length > 0 ? diff.commits[0].sha : null;

  const jumpTo = (index: number) => {
    setCollapsed((prev) => ({ ...prev, [index]: false }));
    const el = sectionRefs.current[index];
    if (el) {
      el.scrollIntoView?.({ block: "start" });
      el.focus({ preventScroll: true });
    }
  };

  const nextNoteId = () => {
    noteSeq.current += 1;
    return `note-${noteSeq.current}`;
  };

  const openEditor = (state: Omit<EditorState, "text" | "editingId">) => {
    setEditor({ ...state, text: "", editingId: null });
    setSendError(null);
  };

  const editNote = (note: ReviewNote) => {
    const key = keyByNote.get(noteKey(note.path, note.side, note.line));
    if (key !== undefined) {
      const index = sections.findIndex((section) => section.path === note.path);
      if (index >= 0) setCollapsed((prev) => ({ ...prev, [index]: false }));
    }
    setEditor({
      key: key ?? `note:${note.id}`,
      path: note.path,
      side: note.side,
      line: note.line,
      code: note.code,
      text: note.text,
      editingId: note.id,
    });
    setSendError(null);
  };

  const saveEditor = () => {
    if (!editor) return;
    const text = editor.text;
    if (text.trim() === "") return;
    if (editor.editingId !== null) {
      setNotes((prev) => prev.map((note) => (note.id === editor.editingId ? { ...note, text } : note)));
    } else {
      setNotes((prev) => [...prev, {
        id: nextNoteId(), path: editor.path, side: editor.side, line: editor.line, code: editor.code, text,
      }]);
    }
    setEditor(null);
    setSent(false);
    setSendError(null);
  };

  const deleteNote = (id: string) => {
    setNotes((prev) => prev.filter((note) => note.id !== id));
    if (editor?.editingId === id) setEditor(null);
    setSent(false);
    setSendError(null);
  };

  const sendNotes = async () => {
    if (!diff || notes.length === 0 || sendingRef.current || sendingUnavailable) return;
    // Guard synchronously: two clicks in one tick must still produce one owner_message.
    sendingRef.current = true;
    setSending(true);
    setSendError(null);
    try {
      const text = composeNotesMessage(diff.task, diff.branch, head, notes);
      await submit("owner_message", { text, mode: "message" });
      setNotes([]);
      setEditor(null);
      setSent(true);
    } catch (err) {
      setSendError(String(err));
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  if (loadError !== null) {
    return <p role="alert" className="error">{loadError}</p>;
  }
  if (diff === undefined) {
    return <p className="dv-loading"><span className="spinner" aria-hidden /> Loading changes…</p>;
  }
  if (diff === null) {
    return <p className="dv-state">{NO_BRANCH}</p>;
  }

  const hasChanges = sections.length > 0;

  return (
    <div className="dv">
      <header className="dv-header">
        <div className="dv-meta">
          <span>Branch <span className="mono dv-branch">{diff.branch}</span></span>
          <span className="dv-sep" aria-hidden>·</span>
          <span>Base <span className="mono dv-branch">{diff.base}</span></span>
        </div>
        {diff.commits.length > 0 ? (
          <ol className="dv-commits" aria-label="Commits">
            {diff.commits.map((commit, index) => (
              <li key={`${commit.sha}-${index}`} className="dv-commit">
                <span className="mono dv-sha">{commit.sha.length > 7 ? `${commit.sha.slice(0, 7)}` : commit.sha}</span>
                <span className="dv-subject">{commit.subject}</span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="dv-muted">No commits on this branch.</p>
        )}
      </header>

      {diff.integrated && (
        <p role="status" className="dv-integrated">
          Integrated in <span className="mono">{diff.integrated.merge}</span> — showing the changes that merge brought
          in{diff.integrated.subject ? ` (“${diff.integrated.subject}”)` : ""}.
        </p>
      )}
      {diff.truncated && <p role="status" className="dv-truncated">{TRUNCATED_NOTE}</p>}

      {!hasChanges ? (
        <p className="dv-state">{NO_CHANGES}</p>
      ) : (
        <div className="dv-body">
          <div className="dv-rail">
            <nav className="dv-files" aria-label="Changed files">
              <div className="dv-files-head">Files <span className="num">{sections.length}</span></div>
              <ul className="dv-file-list">
                {sections.map((section, index) => (
                  <li key={section.key}>
                    <button type="button" className="dv-file-button" onClick={() => jumpTo(index)}
                            title={`Jump to ${section.path}`}>
                      <span className="mono dv-path">{section.path}</span>
                      <span className="dv-file-counts">{displayCount(section.additions, section.deletions, section.parsed)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </nav>

            <section className="dv-notes" aria-label="Review notes">
              <div className="dv-notes-head">
                <h3 className="dv-notes-title">Review notes</h3>
                <span className="num dv-notes-count">{notes.length}</span>
              </div>
              {notes.length === 0 ? (
                <p className="dv-muted">No notes yet.</p>
              ) : (
                <ul className="dv-notes-list">
                  {notes.map((note) => (
                    <li key={note.id} className="dv-note-item">
                      <div className="mono dv-note-ref">{note.path}:{note.line} ({note.side} side)</div>
                      <div className="dv-note-text">{note.text}</div>
                      <div className="dv-note-actions">
                        <button type="button" className="btn ghost"
                                aria-label={`Edit note for ${note.path} line ${note.line} (${note.side} side)`}
                                onClick={() => editNote(note)}>Edit</button>
                        <button type="button" className="btn ghost"
                                aria-label={`Delete note for ${note.path} line ${note.line} (${note.side} side)`}
                                onClick={() => deleteNote(note.id)}>Delete</button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <div className="dv-sendbar">
              <button type="button" className="btn primary dv-send"
                      disabled={notes.length === 0 || sending || sendingUnavailable}
                      onClick={() => void sendNotes()}>
                {sending ? "Sending…" : `Send ${notes.length} ${notes.length === 1 ? "note" : "notes"} to the principal`}
              </button>
              {sendingUnavailable && <p className="dv-muted">Sending is unavailable here.</p>}
              {sendError !== null && <p role="alert" className="error">{sendError}</p>}
              {sent && notes.length === 0 && <p role="status" className="dv-sent">{SENT_NOTE}</p>}
            </div>
          </div>

          <div className="dv-content">
            {sections.map((section, index) => {
              const isCollapsed = collapsed[index] === true;
              return (
                <section key={section.key} className="dv-section" data-file-index={index}
                         aria-label={`Changes for ${section.path}`} tabIndex={-1}
                         ref={(el) => { sectionRefs.current[index] = el; }}>
                  <button type="button" className="dv-section-toggle" aria-expanded={!isCollapsed}
                          aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${section.path}`}
                          onClick={() => setCollapsed((prev) => ({ ...prev, [index]: !isCollapsed }))}>
                    <span className="dv-caret" aria-hidden>{isCollapsed ? "▸" : "▾"}</span>
                    <span className="mono dv-path">{section.path}</span>
                    <span className="dv-status">{section.parsed?.status ?? "unknown"}</span>
                    <span className="dv-file-counts">{displayCount(section.additions, section.deletions, section.parsed)}</span>
                  </button>

                  {!isCollapsed && (
                    <div className="dv-section-body">
                      {section.parsed === null ? (
                        <p className="dv-muted dv-file-empty">No textual changes for this file.</p>
                      ) : section.parsed.status === "binary" ? (
                        <p className="dv-binary">Binary file — no text diff</p>
                      ) : section.parsed.hunks.length === 0 ? (
                        <p className="dv-muted dv-file-empty">No line changes in this file.</p>
                      ) : (
                        section.parsed.hunks.map((hunk, hunkIndex) => (
                          <div className="dv-hunk" key={`${section.key}:h${hunkIndex}`}>
                            <div className="mono dv-hunk-head">{hunk.header}</div>
                            <div className="dv-rows">
                              {hunk.lines.map((line, lineIndex) => {
                                const key = `${section.key}:${hunkIndex}:${lineIndex}`;
                                const target = noteTarget(line);
                                const open = editor?.key === key;
                                const inline = target === null ? [] : notes.filter(
                                  (note) => note.path === section.path && note.side === target.side && note.line === target.number,
                                );
                                return (
                                  <div className="dv-line-block" key={key}>
                                    <div className={`dv-row dv-row-${line.kind}`} data-kind={line.kind}>
                                      <span className="dv-no-cell">
                                        {line.kind === "del" && line.oldNo !== null && target ? (
                                          <button type="button" className="dv-no"
                                                  aria-label={`Add note to ${section.path} line ${line.oldNo} (old side)`}
                                                  onClick={() => openEditor({
                                                    key, path: section.path, side: "old", line: line.oldNo as number, code: line.text,
                                                  })}>{line.oldNo}</button>
                                        ) : line.oldNo !== null ? (
                                          <span className="dv-no-static">{line.oldNo}</span>
                                        ) : null}
                                      </span>
                                      <span className="dv-no-cell">
                                        {line.kind !== "del" && line.newNo !== null && target ? (
                                          <button type="button" className="dv-no"
                                                  aria-label={`Add note to ${section.path} line ${line.newNo} (new side)`}
                                                  onClick={() => openEditor({
                                                    key, path: section.path, side: "new", line: line.newNo as number, code: line.text,
                                                  })}>{line.newNo}</button>
                                        ) : line.newNo !== null ? (
                                          <span className="dv-no-static">{line.newNo}</span>
                                        ) : null}
                                      </span>
                                      <span className="dv-marker" aria-hidden>{marker(line.kind)}</span>
                                      <span className="mono dv-code">{line.text}</span>
                                    </div>

                                    {inline.map((note) => (
                                      <div key={note.id} className="dv-inline-note">{note.text}</div>
                                    ))}

                                    {open && editor && (
                                      <div className="dv-editor">
                                        <label className="dv-editor-label" htmlFor={`${key}-text`}>
                                          Note for {section.path} line {editor.line}
                                        </label>
                                        <textarea id={`${key}-text`} className="dv-editor-input" rows={2}
                                                  value={editor.text}
                                                  onChange={(e) => setEditor({ ...editor, text: e.currentTarget.value })} />
                                        <div className="dv-editor-actions">
                                          <button type="button" className="btn primary" disabled={editor.text.trim() === ""}
                                                  onClick={saveEditor}>Save</button>
                                          <button type="button" className="btn ghost" onClick={() => setEditor(null)}>Cancel</button>
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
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
        </div>
      )}
    </div>
  );
}
