"""PNG codec and per-pixel image comparison for the WS3 visual-regression harness.

Standard library only (zlib). Supported input is 8-bit RGB or RGBA, non-interlaced PNG with filter
types 0-4; everything else is refused with a clear :class:`PngError`. Output is 8-bit RGB or RGBA
(filter type 0), which is what the harness writes for capture copies and diff images.

Comparison semantics (R1C):
- per-pixel delta is the maximum absolute channel difference (alpha is compared when both images
  carry it, and treated as 255 when an RGB image is compared with an RGBA one);
- a pixel is *changed* when its delta is greater than ``pixel_tol`` (default 16);
- the verdict is ``identical`` (0 changed), ``tolerated`` (changed / total <= ``ratio_tol``,
  default 0.001) or ``changed``.

The diff image is a dimmed copy of the baseline with every changed pixel painted in
:data:`DIFF_HIGHLIGHT`.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_SIDE = 8192
DEFAULT_PIXEL_TOL = 16
DEFAULT_RATIO_TOL = 0.001
DIFF_HIGHLIGHT = (255, 0, 255, 255)
DIFF_DIM = 0.35


class PngError(ValueError):
    """The bytes are not a PNG this harness can read, or the request is invalid."""


@dataclass(frozen=True)
class Image:
    """A decoded image: 8-bit samples, ``channels`` is 3 (RGB) or 4 (RGBA)."""

    width: int
    height: int
    pixels: bytes
    channels: int

    def __post_init__(self) -> None:
        if self.channels not in (3, 4):
            raise PngError(f"unsupported channel count {self.channels}; expected 3 (RGB) or 4 (RGBA)")
        expected = self.width * self.height * self.channels
        if len(self.pixels) != expected:
            raise PngError(f"pixel buffer is {len(self.pixels)} bytes, expected {expected}")

    @property
    def area(self) -> int:
        return self.width * self.height

    def rgba(self) -> bytes:
        """Return this image as RGBA bytes (alpha 255 when the source is RGB)."""
        if self.channels == 4:
            return self.pixels
        out = bytearray(self.area * 4)
        out[0::4] = self.pixels[0::3]
        out[1::4] = self.pixels[1::3]
        out[2::4] = self.pixels[2::3]
        out[3::4] = b"\xff" * self.area
        return bytes(out)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def encode_png(width: int, height: int, pixels: bytes | bytearray, channels: int | None = None) -> bytes:
    """Encode 8-bit RGB or RGBA samples as a non-interlaced PNG (filter type 0 on every row).

    ``channels`` may be omitted when it can be inferred from ``len(pixels)`` and the dimensions.
    """
    if width <= 0 or height <= 0 or width > MAX_SIDE or height > MAX_SIDE:
        raise PngError(f"unsupported image size {width}x{height} (1..{MAX_SIDE} per side)")
    pixels = bytes(pixels)
    if channels is None:
        if len(pixels) % (width * height):
            raise PngError("pixel buffer does not match the size")
        channels = len(pixels) // (width * height)
    if channels not in (3, 4):
        raise PngError(f"unsupported channel count {channels}; expected 3 (RGB) or 4 (RGBA)")
    if len(pixels) != width * height * channels:
        raise PngError("pixel buffer does not match the size")
    stride = width * channels
    raw = b"".join(b"\x00" + pixels[y * stride:(y + 1) * stride] for y in range(height))
    colour_type = 2 if channels == 3 else 6
    ihdr = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return (PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 6))
            + _chunk(b"IEND", b""))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter_line(kind: int, line: bytearray, prev: bytes, bpp: int) -> None:
    if kind == 0:
        return
    if kind == 1:  # Sub
        for i in range(bpp, len(line)):
            line[i] = (line[i] + line[i - bpp]) & 0xFF
    elif kind == 2:  # Up
        for i in range(len(line)):
            line[i] = (line[i] + prev[i]) & 0xFF
    elif kind == 3:  # Average
        for i in range(len(line)):
            left = line[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
    elif kind == 4:  # Paeth
        for i in range(len(line)):
            left = line[i - bpp] if i >= bpp else 0
            up_left = prev[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
    else:
        raise PngError(f"unsupported PNG filter type {kind} on a scanline")


def decode_png(data: bytes) -> Image:
    """Decode an 8-bit RGB/RGBA non-interlaced PNG into an :class:`Image`.

    Raises :class:`PngError` for anything else (palette, 16-bit, interlaced, unknown filters,
    truncated or corrupt data) with a message naming the refusal.
    """
    if data[:8] != PNG_SIGNATURE:
        raise PngError("not a PNG (bad signature)")
    pos, idat, ihdr = 8, [], None
    while pos < len(data):
        if pos + 8 > len(data):
            raise PngError("truncated PNG chunk header")
        length, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body_start, body_end = pos + 8, pos + 8 + length
        if body_end + 4 > len(data):
            raise PngError("truncated PNG chunk")
        body = data[body_start:body_end]
        if tag == b"IHDR":
            if length != 13:
                raise PngError("malformed IHDR chunk")
            ihdr = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
        pos = body_end + 4
    if ihdr is None:
        raise PngError("PNG without IHDR")
    width, height, depth, colour_type, compression, filter_method, interlace = ihdr
    if colour_type == 3:
        raise PngError("unsupported PNG: palette images are not supported; use 8-bit RGB or RGBA")
    if depth == 16:
        raise PngError("unsupported PNG: 16-bit images are not supported; use 8-bit RGB or RGBA")
    if depth != 8:
        raise PngError(f"unsupported PNG: bit depth {depth} (only 8-bit RGB or RGBA is supported)")
    if colour_type not in (2, 6):
        raise PngError(f"unsupported PNG: colour type {colour_type} (only RGB and RGBA are supported)")
    if interlace:
        raise PngError("unsupported PNG: interlaced images are not supported")
    if compression != 0 or filter_method != 0:
        raise PngError("unsupported PNG: unknown compression or filter method")
    if width <= 0 or height <= 0 or width > MAX_SIDE or height > MAX_SIDE:
        raise PngError(f"unsupported PNG size {width}x{height} (1..{MAX_SIDE} per side)")
    if not idat:
        raise PngError("PNG without IDAT data")
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error as exc:
        raise PngError(f"corrupt PNG data: {exc}") from exc
    bpp = 3 if colour_type == 2 else 4
    stride = width * bpp
    if len(raw) != height * (stride + 1):
        raise PngError("PNG data length mismatch")
    out = bytearray(height * stride)
    prev = bytes(stride)
    for y in range(height):
        offset = y * (stride + 1)
        kind = raw[offset]
        line = bytearray(raw[offset + 1:offset + 1 + stride])
        _unfilter_line(kind, line, prev, bpp)
        out[y * stride:(y + 1) * stride] = line
        prev = bytes(line)
    return Image(width, height, bytes(out), bpp)


def load_png(path) -> Image:
    with open(path, "rb") as fh:
        return decode_png(fh.read())


def save_png(path, image: Image) -> None:
    path = str(path)
    data = encode_png(image.width, image.height, image.pixels, image.channels)
    with open(path, "wb") as fh:
        fh.write(data)


def compare(baseline: Image, current: Image, pixel_tol: int = DEFAULT_PIXEL_TOL,
            ratio_tol: float = DEFAULT_RATIO_TOL) -> dict:
    """Compare two images and return the R1C verdict record.

    The result always carries ``same_size``, ``width``, ``height``, ``changed_pixels``, ``ratio``,
    ``max_delta`` and ``verdict``. A size mismatch is always ``changed`` with ``same_size: false``.
    """
    if baseline.width != current.width or baseline.height != current.height:
        return {"same_size": False, "width": baseline.width, "height": baseline.height,
                "changed_pixels": max(baseline.area, current.area), "ratio": 1.0,
                "max_delta": 255, "verdict": "changed"}
    total = baseline.area
    base = baseline.rgba()
    cur = current.rgba()
    changed = 0
    max_delta = 0
    for i in range(total):
        o = i * 4
        delta = 0
        for k in range(4):
            d = abs(base[o + k] - cur[o + k])
            if d > delta:
                delta = d
        if delta > max_delta:
            max_delta = delta
        if delta > pixel_tol:
            changed += 1
    ratio = changed / total if total else 0.0
    if changed == 0:
        verdict = "identical"
    elif ratio <= ratio_tol:
        verdict = "tolerated"
    else:
        verdict = "changed"
    return {"same_size": True, "width": baseline.width, "height": baseline.height,
            "changed_pixels": changed, "ratio": ratio, "max_delta": max_delta, "verdict": verdict}


def make_diff(baseline: Image, current: Image, pixel_tol: int = DEFAULT_PIXEL_TOL) -> Image:
    """Return an RGBA diff image: the dimmed baseline with changed pixels highlighted."""
    if baseline.width != current.width or baseline.height != current.height:
        raise PngError("cannot build a diff for images of different sizes")
    base = baseline.rgba()
    cur = current.rgba()
    out = bytearray(len(base))
    highlight = bytes(DIFF_HIGHLIGHT)
    for i in range(baseline.area):
        o = i * 4
        delta = max(abs(base[o + k] - cur[o + k]) for k in range(4))
        if delta > pixel_tol:
            out[o:o + 4] = highlight
        else:
            out[o:o + 3] = bytes(int(c * DIFF_DIM) for c in base[o:o + 3])
            out[o + 3] = 255
    return Image(baseline.width, baseline.height, bytes(out), 4)
