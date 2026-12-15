import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import type { ChangeEvent, ClipboardEvent as ReactClipboardEvent } from "react";
import type { Bridge } from "../api/bridge";

export const MAX_ATTACHMENTS = 4;
export const MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024;

type MediaType = "image/png" | "image/jpeg";
const ALLOWED_TYPES = new Set<string>(["image/png", "image/jpeg"]);

const TOO_MANY_TEXT = "You can attach up to 4 images.";
const TOO_LARGE_TEXT = "An image is larger than 5 MB and was not added.";
const WRONG_TYPE_TEXT = "Only PNG and JPEG images can be attached.";

interface PendingImage {
  key: number;
  name: string;
  preview: string;
  uploading: boolean;
  id: string | null;
}

export interface AttachImagesHandle {
  /** The workspace attaches this to its message textarea. */
  onPaste: (e: ReactClipboardEvent<HTMLElement>) => void;
  clear: () => void;
}

export interface AttachImagesProps {
  bridge: Bridge;
  projectId: string;
  onChange: (ids: string[]) => void;
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : "");
    reader.onerror = () => reject(reader.error ?? new Error("could not read the image"));
    reader.readAsDataURL(file);
  });
}

export const AttachImages = forwardRef<AttachImagesHandle, AttachImagesProps>(function AttachImages(
  { bridge, projectId, onChange }, ref
) {
  const [items, setItems] = useState<PendingImage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const itemsRef = useRef<PendingImage[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const nextKey = useRef(1);
  const generation = useRef(0);
  const mounted = useRef(true);
  const lastSig = useRef("");
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  function store(next: PendingImage[]) {
    itemsRef.current = next;
    if (mounted.current) setItems(next);
  }

  function emit(next: PendingImage[]) {
    const ids = next.filter((i) => i.id !== null).map((i) => i.id as string);
    const sig = ids.join("|");
    if (sig === lastSig.current) return;
    lastSig.current = sig;
    onChangeRef.current(ids);
  }

  async function addFiles(files: File[]) {
    if (files.length === 0) return;
    const gen = generation.current;
    if (mounted.current) setError(null);
    for (const file of files) {
      if (gen !== generation.current || !mounted.current) return;
      if (!ALLOWED_TYPES.has(file.type)) {
        setError(WRONG_TYPE_TEXT);
        continue;
      }
      if (file.size > MAX_ATTACHMENT_BYTES) {
        setError(TOO_LARGE_TEXT);
        continue;
      }
      if (itemsRef.current.length >= MAX_ATTACHMENTS) {
        setError(TOO_MANY_TEXT);
        continue;
      }
      const key = nextKey.current++;
      const placeholder: PendingImage = {
        key, name: file.name || "pasted image", preview: "", uploading: true, id: null,
      };
      store([...itemsRef.current, placeholder]);
      try {
        const dataUrl = await readAsDataUrl(file);
        const comma = dataUrl.indexOf(",");
        const dataB64 = comma >= 0 ? dataUrl.slice(comma + 1) : "";
        if (!dataB64) throw new Error("could not read the image");
        if (gen !== generation.current || !mounted.current) return;
        if (!itemsRef.current.some((i) => i.key === key)) return;
        const withPreview = itemsRef.current.map((i) => (i.key === key ? { ...i, preview: dataUrl } : i));
        store(withPreview);
        const res = await bridge.uploadAttachment(projectId, {
          mediaType: file.type as MediaType, dataB64,
        });
        if (gen !== generation.current || !mounted.current) return;
        if (!itemsRef.current.some((i) => i.key === key)) return;
        const uploaded = itemsRef.current.map((i) => (i.key === key ? { ...i, uploading: false, id: res.id } : i));
        store(uploaded);
        emit(uploaded);
      } catch (e) {
        if (gen !== generation.current || !mounted.current) return;
        const next = itemsRef.current.filter((i) => i.key !== key);
        store(next);
        emit(next);
        const message = e instanceof Error ? e.message : String(e);
        setError(`Upload failed: ${message}`.replace(/\s+/g, " "));
      }
    }
  }

  function onPick(e: ChangeEvent<HTMLInputElement>) {
    const files = e.currentTarget.files ? Array.from(e.currentTarget.files) : [];
    try { e.currentTarget.value = ""; } catch { /* ignore: some browsers refuse the reset */ }
    void addFiles(files);
  }

  function remove(key: number) {
    const next = itemsRef.current.filter((i) => i.key !== key);
    store(next);
    if (mounted.current) setError(null);
    emit(next);
  }

  function clear() {
    generation.current += 1;
    store([]);
    if (mounted.current) setError(null);
    emit([]);
  }

  function onPaste(e: ReactClipboardEvent<HTMLElement>) {
    const files = e.clipboardData?.files;
    if (!files || files.length === 0) return;
    const list = Array.from(files);
    e.preventDefault();
    void addFiles(list);
  }

  useImperativeHandle(ref, () => ({ onPaste, clear }));

  return (
    <div className="pw-attach">
      <div className="pw-attach-row">
        <button type="button" className="pw-attach-btn" onClick={() => inputRef.current?.click()}>
          Attach image
        </button>
        <input ref={inputRef} type="file" accept="image/png,image/jpeg" multiple hidden
               aria-label="Choose image files" onChange={onPick} />
        {items.length > 0 && (
          <span className="pw-attach-count">{items.length} of {MAX_ATTACHMENTS} images</span>
        )}
      </div>
      {items.length > 0 && (
        <ul className="pw-attach-list" aria-label="Attached images">
          {items.map((item) => (
            <li key={item.key} className="pw-attach-item">
              {item.preview
                ? <img className="pw-attach-preview" src={item.preview} alt="Attached image preview" />
                : <span className="pw-attach-preview pw-attach-placeholder" aria-hidden />}
              <span className="pw-attach-name">{item.name}</span>
              {item.uploading && <span className="pw-attach-status" role="status">Uploading...</span>}
              <button type="button" className="pw-attach-remove" onClick={() => remove(item.key)}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="pw-attach-error" role="alert">{error}</p>}
    </div>
  );
});
