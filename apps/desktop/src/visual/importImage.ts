// Import an external screenshot as an annotation base (R4G, D58). Pure validation plus browser decoding:
// the file must be a PNG or JPEG by both its declared MIME type and its magic bytes, and at most 10 MB.
// The image stays local: the caller renders an object URL and revokes it on replace/unmount; nothing is uploaded.

export const MAX_IMPORT_BYTES = 10 * 1024 * 1024;
export type ImportMime = "image/png" | "image/jpeg";

export const WRONG_TYPE = "Only PNG or JPEG images can be imported.";
export const TOO_LARGE = "The image is larger than 10 MB.";
export const BAD_MAGIC = "The file is not a valid PNG or JPEG image.";
export const TYPE_MISMATCH = "The file content does not match its declared PNG or JPEG type.";
export const DECODE_FAILED = "The image could not be decoded. Choose a different PNG or JPEG file.";
export const NO_OBJECT_URL = "This environment cannot display the imported image.";

const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const JPEG_MAGIC = [0xff, 0xd8, 0xff];

export interface ImportedImage {
  /** Object URL for the local file; the caller owns it and must revoke it. */
  src: string;
  width: number;
  height: number;
  mime: ImportMime;
  name: string;
}

export type ImageImportResult = { ok: true; image: ImportedImage } | { ok: false; error: string };

export interface ImageHeader {
  /** The file's declared MIME type (File.type). */
  type: string;
  size: number;
  /** The first bytes of the file; only the signature prefixes are inspected. */
  head: Uint8Array;
}

function startsWith(head: Uint8Array, magic: readonly number[]): boolean {
  if (head.length < magic.length) return false;
  return magic.every((byte, i) => head[i] === byte);
}

/** The MIME type the magic bytes identify, or null when they are neither PNG nor JPEG. */
export function sniffImageMime(head: Uint8Array): ImportMime | null {
  if (startsWith(head, PNG_MAGIC)) return "image/png";
  if (startsWith(head, JPEG_MAGIC)) return "image/jpeg";
  return null;
}

function isAllowedMime(type: string): type is ImportMime {
  return type === "image/png" || type === "image/jpeg";
}

/**
 * Validate the declared type, size and magic bytes of a candidate file. Both the MIME type and the signature
 * must say PNG or JPEG, and they must agree, so a renamed file is refused instead of decoded.
 */
export function validateImageHeader(header: ImageHeader): { ok: true; mime: ImportMime } | { ok: false; error: string } {
  if (!isAllowedMime(header.type)) return { ok: false, error: WRONG_TYPE };
  if (header.size > MAX_IMPORT_BYTES) return { ok: false, error: TOO_LARGE };
  const sniffed = sniffImageMime(header.head);
  if (!sniffed) return { ok: false, error: BAD_MAGIC };
  if (sniffed !== header.type) return { ok: false, error: TYPE_MISMATCH };
  return { ok: true, mime: sniffed };
}

async function readHead(file: Blob): Promise<Uint8Array> {
  const slice = file.slice(0, 12);
  if (typeof slice.arrayBuffer === "function") {
    return new Uint8Array(await slice.arrayBuffer());
  }
  // Very old webviews only expose FileReader; the runtime is otherwise Chromium (WebView2).
  return await new Promise<Uint8Array>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (reader.result instanceof ArrayBuffer) resolve(new Uint8Array(reader.result));
      else reject(new Error("unreadable image header"));
    };
    reader.onerror = () => reject(reader.error ?? new Error("unreadable image header"));
    reader.readAsArrayBuffer(slice);
  });
}

type DecodedSize = { width: number; height: number };
type BitmapLike = DecodedSize & { close?: () => void };
type BitmapFactory = (blob: Blob) => Promise<BitmapLike>;

function createBitmapFactory(): BitmapFactory | null {
  const candidate = (globalThis as { createImageBitmap?: BitmapFactory }).createImageBitmap;
  return typeof candidate === "function" ? candidate : null;
}

/** Decode through `<img>` when the runtime has no createImageBitmap. Rejects on a broken image. */
function decodeWithImage(src: string): Promise<DecodedSize> {
  return new Promise<DecodedSize>((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const width = image.naturalWidth || image.width;
      const height = image.naturalHeight || image.height;
      if (width > 0 && height > 0) resolve({ width, height });
      else reject(new Error("image has no dimensions"));
    };
    image.onerror = () => reject(new Error("image failed to decode"));
    image.src = src;
  });
}

async function decodeDimensions(file: Blob, src: string): Promise<DecodedSize> {
  const factory = createBitmapFactory();
  if (factory) {
    const bitmap = await factory.call(globalThis, file);
    const size = { width: bitmap.width, height: bitmap.height };
    try {
      bitmap.close?.();
    } catch {
      // a failed close must not turn a decodable image into a rejection
    }
    if (size.width > 0 && size.height > 0) return size;
    throw new Error("image has no dimensions");
  }
  return await decodeWithImage(src);
}

/**
 * Validate and decode a file, returning a local object URL plus its natural size. On any rejection the URL is
 * revoked before returning, so a refused file never leaks a URL.
 */
export async function prepareImportedImage(file: File): Promise<ImageImportResult> {
  let head: Uint8Array;
  try {
    head = await readHead(file);
  } catch {
    return { ok: false, error: BAD_MAGIC };
  }
  const verdict = validateImageHeader({ type: file.type, size: file.size, head });
  if (!verdict.ok) return verdict;

  let src: string;
  try {
    src = URL.createObjectURL(file);
  } catch {
    return { ok: false, error: NO_OBJECT_URL };
  }
  try {
    const size = await decodeDimensions(file, src);
    return { ok: true, image: { src, width: size.width, height: size.height, mime: verdict.mime, name: file.name } };
  } catch {
    URL.revokeObjectURL(src);
    return { ok: false, error: DECODE_FAILED };
  }
}

/** Revoke the object URL of an imported image; safe to call for null and on an already-revoked URL. */
export function releaseImportedImage(image: ImportedImage | null | undefined): void {
  if (!image) return;
  try {
    URL.revokeObjectURL(image.src);
  } catch {
    // revoking is best effort; there is nothing else to release
  }
}
