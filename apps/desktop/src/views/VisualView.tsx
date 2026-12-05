// Visual feedback workspace (W3C, D58). Gallery of native-lane captures, annotation drafting with AnnotationCanvas
// (W3B) and the shared annotation model (W3A), before/after comparison, past feedback and review.
//
// The server contract (api/types.ts, api/bridge.ts) is read-only. window_title, labels, task ids, notes and
// annotation text are untrusted: they are rendered as React text only, never as HTML. A submit means "accepted by
// NEXUS", never "done": the supervisor executes the visual commands.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CommandKind, Snapshot, VisualAnnotation, VisualCapture, VisualImage } from "../api/types";
import { Empty } from "../design/primitives";
import { AnnotationCanvas, type AnnotationTool } from "../visual/AnnotationCanvas";
import { MAX_NOTE, validateAnnotations } from "../visual/annotations";
import "./VisualView.css";

type Submit = (kind: CommandKind, args?: Record<string, unknown>) => Promise<void> | void;

export interface VisualViewProps {
  bridge: Bridge;
  projectId: string | null;
  snapshot: Snapshot | null;
  submit: Submit;
}

const POLL_MS = 5000;
const REQUESTED_NOTE =
  "Capture requested — accepted by NEXUS; it appears here when the supervisor has taken it";
const SENT_NOTE = "Sent — accepted by NEXUS, the principal will answer in the Principal workspace";
const REVIEW_NOTE = "Review sent — accepted by NEXUS";
const NO_PROJECT = "Select a project";
const IMAGE_UNAVAILABLE = "Image unavailable";
const NO_CAPTURES = "No captures yet";

/** Short source revision, or the explicit truth when the capture is not attributable. Never guessed. */
export function revisionLabel(revision: string | null | undefined): string {
  return revision ? revision.slice(0, 7) : "revision unknown";
}

export function reviewLabel(capture: VisualCapture): string {
  if (!capture.review) return "not reviewed";
  return capture.review.decision === "accept" ? "accepted" : "rejected";
}

function reviewTone(capture: VisualCapture): string {
  if (!capture.review) return "faint";
  return capture.review.decision === "accept" ? "emerald" : "rose";
}

function timeValue(iso: string): number {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? 0 : t;
}

function cacheKey(projectId: string, captureId: string, file?: string): string {
  return `${projectId}\u0000${captureId}\u0000${file ?? ""}`;
}

/**
 * Load one stored PNG. undefined = loading, null = the API resolved no image (shown as "Image unavailable").
 * The capture id is nullable for the optional before image: no id means nothing to load.
 */
function useVisualImage(
  bridge: Bridge, projectId: string, captureId: string | null, file?: string,
): VisualImage | null | undefined {
  const [image, setImage] = useState<VisualImage | null | undefined>(undefined);

  useEffect(() => {
    if (!captureId) {
      setImage(undefined);
      return;
    }
    let alive = true;
    setImage(undefined);
    bridge.visualImage(projectId, captureId, file).then((result) => {
      if (alive) setImage(result);
    }).catch(() => {
      if (alive) setImage(null);
    });
    return () => { alive = false; };
  }, [bridge, projectId, captureId, file]);

  return image;
}

/**
 * Lazily loaded, per-capture-cached image. Only cards that render request their thumbnail, and a null result is
 * shown as "Image unavailable" instead of a broken image.
 */
function VisualThumb({ bridge, projectId, captureId, file, cache, alt, className = "" }: {
  bridge: Bridge; projectId: string; captureId: string; file?: string;
  cache: Map<string, VisualImage | null>; alt: string; className?: string;
}): JSX.Element {
  const key = cacheKey(projectId, captureId, file);
  const [image, setImage] = useState<VisualImage | null | undefined>(() => cache.get(key));

  useEffect(() => {
    if (image !== undefined) return;
    let alive = true;
    bridge.visualImage(projectId, captureId, file).then((result) => {
      if (!alive) return;
      cache.set(key, result);
      setImage(result);
    }).catch(() => {
      if (!alive) return;
      cache.set(key, null);
      setImage(null);
    });
    return () => { alive = false; };
  }, [bridge, projectId, captureId, file, image, cache, key]);

  if (image === undefined) return <span className={`vv-thumb vv-thumb-loading ${className}`} aria-hidden="true" />;
  if (image === null) return <span className={`vv-thumb vv-thumb-missing ${className}`}>{IMAGE_UNAVAILABLE}</span>;
  return <img className={`vv-thumb ${className}`} src={image.data_url} alt={alt} loading="lazy" />;
}

function captureTitle(capture: VisualCapture): string {
  return capture.window_title ? capture.window_title : capture.capture_id;
}

function CaptureCard({ capture, selected, bridge, projectId, cache, onSelect }: {
  capture: VisualCapture; selected: boolean; bridge: Bridge; projectId: string;
  cache: Map<string, VisualImage | null>; onSelect: () => void;
}): JSX.Element {
  return (
    <li>
      <button type="button" className={`vv-card${selected ? " is-selected" : ""}`} aria-pressed={selected}
              data-testid="vv-capture-card" onClick={onSelect}>
        <VisualThumb bridge={bridge} projectId={projectId} captureId={capture.capture_id} cache={cache}
                     alt={`Thumbnail for capture ${capture.capture_id}`} />
        <span className="vv-card-body">
          <span className="vv-card-title">{captureTitle(capture)}</span>
          {capture.label ? <span className="vv-card-label">{capture.label}</span> : null}
          <span className="vv-card-meta">
            <time dateTime={capture.created_utc}>{capture.created_utc}</time>
            <span>package {capture.package ?? "unknown"}</span>
            <span>task {capture.task ?? "no task"}</span>
            <span className="mono">{revisionLabel(capture.source_revision)}</span>
            <span>{capture.feedback.length} feedback</span>
          </span>
          <span className={`badge vv-review tone-${reviewTone(capture)}`}>{reviewLabel(capture)}</span>
        </span>
      </button>
    </li>
  );
}

function CaptureForm({ snapshot, submit, onRequested }: {
  snapshot: Snapshot | null;
  submit: Submit;
  onRequested: () => void;
}): JSX.Element {
  const [task, setTask] = useState("");
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function request() {
    if (busy) return;
    setBusy(true);
    setError(null);
    const args: Record<string, unknown> = {};
    if (task) args.task = task;
    const trimmed = label.trim();
    if (trimmed) args.label = trimmed;
    try {
      await submit("visual_capture", args);
      onRequested();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="vv-capture" aria-label="Capture running build">
      <div className="vv-capture-head">
        <h2 className="vv-capture-title">Capture the running build</h2>
        <p className="vv-capture-hint">
          Only builds launched by NEXUS&apos;s native lane can be captured (D58). A capture request fails when no such
          build is running.
        </p>
      </div>
      <div className="vv-capture-controls">
        <label className="vv-field">
          <span className="vv-field-label">Task (optional)</span>
          <select value={task} onChange={(e) => setTask(e.target.value)} aria-label="Task (optional)">
            <option value="">No task</option>
            {(snapshot?.tasks ?? []).map((t) => (
              <option key={t.id} value={t.id}>{t.id}</option>
            ))}
          </select>
        </label>
        <label className="vv-field vv-field-grow">
          <span className="vv-field-label">Label (optional)</span>
          <input type="text" value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)}
                 aria-label="Label (optional)" placeholder="What should the capture be labelled?" />
        </label>
        <button type="button" className="btn primary" onClick={() => void request()} disabled={busy}>
          {busy ? "Requesting…" : "Capture running build"}
        </button>
      </div>
      {error !== null && <p role="alert" className="error">{error}</p>}
    </section>
  );
}

function CompareBlock({ capture, beforeCapture, beforeImage, afterImage, split, onSplit }: {
  capture: VisualCapture; beforeCapture: VisualCapture;
  beforeImage: VisualImage | null | undefined; afterImage: VisualImage | null | undefined;
  split: number; onSplit: (v: number) => void;
}): JSX.Element {
  return (
    <div className="vv-compare">
      <div className="vv-compare-head">
        <span className="vv-before-label">Before: {beforeCapture.capture_id} · {beforeCapture.created_utc}</span>
        <span className="vv-after-label">After: {capture.capture_id} · {capture.created_utc}</span>
      </div>
      <p className="vv-muted">Left of the split is the earlier capture (before); right is this capture (after).</p>
      {beforeImage === undefined || afterImage === undefined ? (
        <p className="vv-muted"><span className="spinner" aria-hidden /> Loading comparison…</p>
      ) : beforeImage === null || afterImage === null ? (
        <p className="vv-muted">{IMAGE_UNAVAILABLE}</p>
      ) : (
        <div className="vv-compare-frame">
          <img className="vv-compare-img" src={afterImage.data_url} alt={`After capture ${capture.capture_id}`} />
          <img className="vv-compare-img vv-compare-before" src={beforeImage.data_url}
               alt={`Before capture ${beforeCapture.capture_id}`}
               style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }} />
        </div>
      )}
      <label className="vv-field vv-split">
        <span className="vv-field-label">Before/after split</span>
        <input type="range" min={0} max={100} value={split} aria-label="Before/after split"
               onChange={(e) => onSplit(Number(e.target.value))} />
      </label>
    </div>
  );
}

function FeedbackRecord({ record, capture, bridge, projectId, cache, originalImage }: {
  record: VisualCapture["feedback"][number];
  capture: VisualCapture;
  bridge: Bridge;
  projectId: string;
  cache: Map<string, VisualImage | null>;
  originalImage: VisualImage | null | undefined;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <li className="vv-feedback-item">
      <VisualThumb bridge={bridge} projectId={projectId} captureId={capture.capture_id} file={record.annotated}
                   cache={cache} alt={`Annotated feedback ${record.n} for ${capture.capture_id}`}
                   className="vv-feedback-thumb" />
      <div className="vv-feedback-body">
        <div className="vv-feedback-meta">
          <span className="mono">message {record.message_id}</span>
          <span>task {record.task ?? "no task"}</span>
          <span>compare {record.compare_to ?? "none"}</span>
          <span>{record.annotations.length} annotations</span>
          <time dateTime={record.created_utc}>{record.created_utc}</time>
        </div>
        <p className="vv-feedback-note">{record.note && record.note.trim() ? record.note : "no note"}</p>
        <button type="button" className="btn ghost vv-readonly-toggle" aria-pressed={open}
                onClick={() => setOpen((v) => !v)}>
          {open ? "Close read-only" : "Open read-only"}
        </button>
        {open && (originalImage === undefined ? (
          <p className="vv-muted"><span className="spinner" aria-hidden /> Loading original…</p>
        ) : originalImage === null ? (
          <p className="vv-muted">{IMAGE_UNAVAILABLE}</p>
        ) : (
          <AnnotationCanvas src={originalImage.data_url} width={originalImage.width} height={originalImage.height}
                            annotations={record.annotations} onChange={() => undefined} tool="select" readOnly />
        ))}
      </div>
    </li>
  );
}

function CaptureDetail({ capture, captures, snapshot, bridge, projectId, submit, cache, onRefresh }: {
  capture: VisualCapture; captures: VisualCapture[]; snapshot: Snapshot | null;
  bridge: Bridge; projectId: string; submit: Submit;
  cache: Map<string, VisualImage | null>; onRefresh: () => void;
}): JSX.Element {
  const image = useVisualImage(bridge, projectId, capture.capture_id);
  const [tool, setTool] = useState<AnnotationTool>("box");
  const [annotations, setAnnotations] = useState<VisualAnnotation[]>([]);
  const [note, setNote] = useState("");
  const [task, setTask] = useState(capture.task ?? "");
  const [compareTo, setCompareTo] = useState("");
  const [split, setSplit] = useState(50);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const [reviewNote, setReviewNote] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [reviewSent, setReviewSent] = useState(false);

  const sendingRef = useRef(false);
  const reviewRef = useRef(false);

  const beforeCapture = compareTo ? captures.find((c) => c.capture_id === compareTo) ?? null : null;
  const beforeImage = useVisualImage(bridge, projectId, beforeCapture?.capture_id ?? null);

  const errors = validateAnnotations(annotations);
  const noteLength = [...note].length;
  const noteTooLong = noteLength > MAX_NOTE;
  const canSend = errors.length === 0 && !noteTooLong && !sending;

  const compareOptions = captures
    .filter((c) => c.capture_id !== capture.capture_id)
    .slice()
    .sort((a, b) => timeValue(a.created_utc) - timeValue(b.created_utc));

  const taskOptions = snapshot?.tasks ?? [];
  const taskMissing = task !== "" && !taskOptions.some((t) => t.id === task);

  const changeNote = (value: string) => {
    setNote([...value].slice(0, MAX_NOTE).join(""));
  };

  async function sendFeedback() {
    if (!canSend || sendingRef.current) return;
    // Guard synchronously: two clicks in one tick must still send exactly one command.
    sendingRef.current = true;
    setSending(true);
    setSendError(null);
    const args: Record<string, unknown> = {
      capture: capture.capture_id,
      annotations,
    };
    if (note.trim()) args.note = note;
    if (task) args.task = task;
    if (compareTo) args.compare_to = compareTo;
    try {
      await submit("visual_feedback", args);
      setAnnotations([]);
      setNote("");
      setSent(true);
    } catch (err) {
      setSendError(String(err));
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  async function review(decision: "accept" | "reject") {
    if (reviewRef.current) return;
    reviewRef.current = true;
    setReviewBusy(true);
    setReviewError(null);
    const args: Record<string, unknown> = { capture: capture.capture_id, decision };
    if (reviewNote.trim()) args.note = reviewNote;
    try {
      await submit("visual_review", args);
      setReviewSent(true);
      onRefresh();
    } catch (err) {
      setReviewError(String(err));
    } finally {
      reviewRef.current = false;
      setReviewBusy(false);
    }
  }

  return (
    <section className="vv-detail" aria-label={`Capture ${capture.capture_id}`}>
      <header className="vv-detail-head">
        <div>
          <h2 className="vv-detail-title">{captureTitle(capture)}</h2>
          <p className="vv-muted mono">{capture.capture_id}</p>
        </div>
        <span className={`badge vv-review tone-${reviewTone(capture)}`}>{reviewLabel(capture)}</span>
      </header>

      <dl className="vv-facts">
        <dt>Window title (untrusted)</dt><dd>{capture.window_title ? capture.window_title : "unknown"}</dd>
        <dt>Package</dt><dd>{capture.package ?? "unknown"}</dd>
        <dt>Task</dt><dd>{capture.task ?? "no task"}</dd>
        <dt>Revision</dt><dd className="mono">{revisionLabel(capture.source_revision)}</dd>
        <dt>Size</dt><dd>{capture.width} × {capture.height} px</dd>
      </dl>

      <section className="vv-canvas-block" aria-label="Annotate the capture">
        {image === undefined ? (
          <p className="vv-muted"><span className="spinner" aria-hidden /> Loading image…</p>
        ) : image === null ? (
          <p className="vv-muted">{IMAGE_UNAVAILABLE}</p>
        ) : (
          <>
            <div className="vv-toolbar" role="toolbar" aria-label="Annotation tools">
              {(["box", "arrow", "note", "select"] as const).map((t) => (
                <button key={t} type="button" className="vv-tool" aria-pressed={tool === t}
                        onClick={() => setTool(t)}>
                  {t === "box" ? "Box" : t === "arrow" ? "Arrow" : t === "note" ? "Note" : "Select"}
                </button>
              ))}
            </div>
            <AnnotationCanvas src={image.data_url} width={image.width} height={image.height}
                              annotations={annotations} onChange={setAnnotations} tool={tool} />
          </>
        )}
      </section>

      <div className="vv-draft">
        <label className="vv-field">
          <span className="vv-field-label">Link to task</span>
          <select value={task} onChange={(e) => setTask(e.target.value)} aria-label="Link to task">
            <option value="">No task</option>
            {taskOptions.map((t) => <option key={t.id} value={t.id}>{t.id}</option>)}
            {taskMissing ? <option value={task}>{task}</option> : null}
          </select>
        </label>

        <label className="vv-field">
          <span className="vv-field-label">Compare with…</span>
          <select value={compareTo} onChange={(e) => setCompareTo(e.target.value)} aria-label="Compare with…">
            <option value="">None</option>
            {compareOptions.map((c) => (
              <option key={c.capture_id} value={c.capture_id}>
                {c.capture_id} — {c.created_utc}
              </option>
            ))}
          </select>
        </label>

        <label className="vv-field vv-field-grow">
          <span className="vv-field-label">Owner note (optional) <span className="vv-counter">{noteLength} / {MAX_NOTE}</span></span>
          <textarea value={note} maxLength={MAX_NOTE} rows={3} aria-label="Owner note (optional)"
                    onChange={(e) => changeNote(e.target.value)} />
        </label>

        {compareTo && beforeCapture ? (
          <CompareBlock capture={capture} beforeCapture={beforeCapture} beforeImage={beforeImage}
                        afterImage={image} split={split} onSplit={setSplit} />
        ) : null}

        {/* An empty draft is not an error (found in the native end-to-end run): the Send button is simply disabled. */}
        {annotations.length > 0 && errors.length > 0 && (
          <ul className="vv-errors" aria-label="Annotation errors">
            {errors.map((e) => <li key={e}>{e}</li>)}
          </ul>
        )}
        {noteTooLong && <p className="error">The owner note is at most {MAX_NOTE} characters.</p>}
        {sendError !== null && <p role="alert" className="error">{sendError}</p>}
        {sent && <p role="status" className="vv-sent">{SENT_NOTE}</p>}

        <button type="button" className="btn primary vv-send" disabled={!canSend}
                onClick={() => void sendFeedback()}>
          {sending ? "Sending…" : `Send to the principal (${annotations.length} annotations)`}
        </button>
      </div>

      <section className="vv-review" aria-label="Review this capture">
        <h3 className="vv-section-title">Review</h3>
        <p className="vv-muted">
          Current review: {reviewLabel(capture)}
          {capture.review ? ` · ${capture.review.at}` : ""}
        </p>
        {capture.review?.note ? <p className="vv-note-text">{capture.review.note}</p> : null}
        <label className="vv-field vv-field-grow">
          <span className="vv-field-label">Review note (optional)</span>
          <textarea value={reviewNote} rows={2} aria-label="Review note (optional)"
                    onChange={(e) => setReviewNote(e.target.value)} />
        </label>
        {reviewError !== null && <p role="alert" className="error">{reviewError}</p>}
        {reviewSent && <p role="status" className="vv-sent">{REVIEW_NOTE}</p>}
        <div className="vv-review-actions">
          <button type="button" className="btn" disabled={reviewBusy} onClick={() => void review("accept")}>Accept</button>
          <button type="button" className="btn danger" disabled={reviewBusy} onClick={() => void review("reject")}>Reject</button>
        </div>
      </section>

      <section className="vv-past" aria-label="Past feedback">
        <h3 className="vv-section-title">Past feedback</h3>
        {capture.feedback.length === 0 ? (
          <p className="vv-muted">No feedback sent for this capture yet.</p>
        ) : (
          <ul className="vv-feedback-list">
            {capture.feedback.map((record) => (
              <FeedbackRecord key={`${record.n}-${record.created_utc}`} record={record} capture={capture}
                              bridge={bridge} projectId={projectId} cache={cache} originalImage={image} />
            ))}
          </ul>
        )}
      </section>
    </section>
  );
}

export function VisualView({ bridge, projectId, snapshot, submit }: VisualViewProps): JSX.Element {
  const [captures, setCaptures] = useState<VisualCapture[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const pendingCount = useRef<number | null>(null);
  const cache = useRef(new Map<string, VisualImage | null>());

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), []);
  const requestRefresh = useCallback(() => {
    pendingCount.current = captures?.length ?? 0;
    setNotice(REQUESTED_NOTE);
    refresh();
  }, [captures, refresh]);

  // A different project is a different gallery: clear the stale view immediately.
  useEffect(() => {
    setCaptures(null);
    setLoadError(null);
    setSelectedId(null);
    setNotice(null);
    pendingCount.current = null;
  }, [projectId]);

  useEffect(() => {
    if (!projectId) {
      setCaptures([]);
      setLoadError(null);
      return;
    }
    let alive = true;
    const load = () => bridge.visualCaptures(projectId).then((list) => {
      if (!alive) return;
      setCaptures(list);
      setLoadError(null);
      const before = pendingCount.current;
      if (before !== null && list.length > before) {
        pendingCount.current = null;
        const added = list.length - before;
        setNotice(`Capture received — ${added} new ${added === 1 ? "capture" : "captures"} added to the gallery.`);
      }
    }).catch((err) => {
      if (alive) setLoadError(String(err));
    });
    void load();
    const timer = setInterval(load, POLL_MS);
    return () => { alive = false; clearInterval(timer); };
  }, [bridge, projectId, refreshKey]);

  if (!projectId) {
    return (
      <div className="vv">
        <Empty title={NO_PROJECT} detail="Choose a project to see and annotate its native captures." />
      </div>
    );
  }

  if (loadError !== null && captures === null) {
    return (
      <div className="vv">
        <p role="alert" className="error">{loadError}</p>
        <button type="button" className="btn" onClick={refresh}>Retry</button>
      </div>
    );
  }

  if (captures === null) {
    return (
      <div className="vv">
        <p className="vv-muted"><span className="spinner" aria-hidden /> Loading captures…</p>
      </div>
    );
  }

  const selected = captures.find((c) => c.capture_id === selectedId) ?? null;

  return (
    <div className="vv">
      <CaptureForm snapshot={snapshot} submit={submit} onRequested={requestRefresh} />
      {notice !== null && <p role="status" className="vv-notice">{notice}</p>}
      {loadError !== null && <p role="alert" className="error">{loadError}</p>}

      <section className="vv-gallery" aria-label="Captures">
        <header className="vv-gallery-head">
          <h2 className="vv-gallery-title">Captures <span className="num">{captures.length}</span></h2>
          <button type="button" className="btn" onClick={refresh}>Refresh</button>
        </header>
        {captures.length === 0 ? (
          <Empty title={NO_CAPTURES}
                 detail={<>Only builds launched by NEXUS&apos;s native lane can be captured (D58). A capture request
                   fails when no such build is running.</>} />
        ) : (
          <ul className="vv-grid">
            {captures.map((c) => (
              <CaptureCard key={c.capture_id} capture={c} selected={c.capture_id === selectedId}
                           bridge={bridge} projectId={projectId} cache={cache.current}
                           onSelect={() => setSelectedId(c.capture_id)} />
            ))}
          </ul>
        )}
      </section>

      {selected && (
        <CaptureDetail key={selected.capture_id} capture={selected} captures={captures} snapshot={snapshot}
                       bridge={bridge} projectId={projectId} submit={submit} cache={cache.current}
                       onRefresh={refresh} />
      )}
    </div>
  );
}
