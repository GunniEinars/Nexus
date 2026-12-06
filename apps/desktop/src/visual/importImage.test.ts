import { describe, expect, it } from "vitest";
import {
  BAD_MAGIC,
  MAX_IMPORT_BYTES,
  TOO_LARGE,
  TYPE_MISMATCH,
  WRONG_TYPE,
  sniffImageMime,
  validateImageHeader,
} from "./importImage";

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0]);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0, 0, 0, 0, 0, 0, 0]);
const NOT_AN_IMAGE = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0, 0, 0, 0, 0, 0]);

describe("imported screenshot header", () => {
  it("identifies PNG and JPEG magic bytes", () => {
    expect(sniffImageMime(PNG)).toBe("image/png");
    expect(sniffImageMime(JPEG)).toBe("image/jpeg");
    expect(sniffImageMime(NOT_AN_IMAGE)).toBeNull();
  });

  it("accepts a PNG or JPEG that agrees with its declared type (D26 legitimate path)", () => {
    expect(validateImageHeader({ type: "image/png", size: 1024, head: PNG })).toEqual({ ok: true, mime: "image/png" });
    expect(validateImageHeader({ type: "image/jpeg", size: 1024, head: JPEG })).toEqual({ ok: true, mime: "image/jpeg" });
    expect(validateImageHeader({ type: "image/png", size: MAX_IMPORT_BYTES, head: PNG }).ok).toBe(true);
  });

  it("refuses any other declared MIME type", () => {
    expect(validateImageHeader({ type: "image/gif", size: 1024, head: NOT_AN_IMAGE })).toEqual({
      ok: false, error: WRONG_TYPE,
    });
    expect(validateImageHeader({ type: "", size: 1024, head: PNG })).toEqual({ ok: false, error: WRONG_TYPE });
  });

  it("refuses bytes that are neither PNG nor JPEG", () => {
    expect(validateImageHeader({ type: "image/png", size: 1024, head: NOT_AN_IMAGE })).toEqual({
      ok: false, error: BAD_MAGIC,
    });
  });

  it("refuses a declared type that disagrees with the magic bytes", () => {
    expect(validateImageHeader({ type: "image/png", size: 1024, head: JPEG })).toEqual({
      ok: false, error: TYPE_MISMATCH,
    });
    expect(validateImageHeader({ type: "image/jpeg", size: 1024, head: PNG })).toEqual({
      ok: false, error: TYPE_MISMATCH,
    });
  });

  it("refuses a file larger than 10 MB", () => {
    expect(validateImageHeader({ type: "image/png", size: MAX_IMPORT_BYTES + 1, head: PNG })).toEqual({
      ok: false, error: TOO_LARGE,
    });
  });
});
