"""Native visual feedback, W3 (DECISIONS D58): scoped window capture, image store, annotation rendering.

Scope rule (enforced here, not by callers): a window may be captured only when it is a visible top-level window owned
by a process in the PID tree of a LIVE instance that this project's native lane launched (`<state>/native/*.json`,
pid AND process start time must match, D34). Never the desktop, never another application, never a window found by
title, never an instance that was closed. Pixels only: nothing here inspects a UI tree or claims element identity.

The supervisor is the only writer of `<state>/visual/` (single writer, D35); the local API only reads it.
Stdlib only: PNG is encoded/decoded with zlib (8-bit RGB/RGBA, non-interlaced, all five filters).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

MAX_SIDE = 8192
CAPTURE_ID_RE = r"V-\d{8}T\d{6}-[0-9a-f]{4}"
ANNOTATION_KINDS = ("box", "arrow", "note")
STROKE = (255, 45, 120)       # annotation colour: vivid pink, distinct from app UIs and from semantic status colours
OUTLINE = (255, 255, 255)


class CaptureError(Exception):
    """A capture was refused or produced no usable pixels; the message is shown to the owner."""


# ------------------------------------------------------------------------------------------------------------ PNG
def encode_png(w: int, h: int, rgb: bytes | bytearray) -> bytes:
    if len(rgb) != w * h * 3:
        raise ValueError("pixel buffer does not match the size")
    stride = w * 3
    raw = b"".join(b"\x00" + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def decode_png(data: bytes) -> tuple[int, int, bytearray]:
    """(width, height, RGB bytes) of an 8-bit RGB or RGBA non-interlaced PNG (alpha is dropped)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, ihdr = 8, [], None
    while pos + 8 <= len(data):
        n, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
        pos += 12 + n
    if ihdr is None:
        raise ValueError("PNG without IHDR")
    w, h, depth, ctype, _, _, interlace = ihdr
    if depth != 8 or ctype not in (2, 6) or interlace or not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
        raise ValueError("unsupported PNG (8-bit RGB/RGBA, non-interlaced, at most 8192 px per side)")
    bpp = 3 if ctype == 2 else 4
    stride = w * bpp
    raw = zlib.decompress(b"".join(idat))
    if len(raw) != h * (stride + 1):
        raise ValueError("PNG data length mismatch")
    out, prev = bytearray(h * stride), bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                line[i] = (line[i] + ((line[i - bpp] if i >= bpp else 0) + prev[i]) // 2) & 0xFF
        elif f == 4:
            for i in range(stride):
                a, b, c = (line[i - bpp] if i >= bpp else 0), prev[i], (prev[i - bpp] if i >= bpp else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
        elif f != 0:
            raise ValueError("bad PNG filter")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    if bpp == 4:
        rgb = bytearray(w * h * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = out[0::4], out[1::4], out[2::4]
        return w, h, rgb
    return w, h, out


# ---------------------------------------------------------------------------------------------------- annotation
_DIGITS = ["111101101101111", "010110010010111", "111001111100111", "111001111001111", "101101111001001",
           "111100111001111", "111100111101111", "111001001001001", "111101111101111", "111101111001111"]


class Canvas:
    def __init__(self, w: int, h: int, rgb: bytearray):
        self.w, self.h, self.px = w, h, rgb

    def dot(self, x: int, y: int, c: tuple[int, int, int]) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def disc(self, cx: int, cy: int, r: int, c) -> None:
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    self.dot(cx + dx, cy + dy, c)

    def line(self, x0: int, y0: int, x1: int, y1: int, r: int, c) -> None:
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for s in range(0, n + 1, max(1, r // 2)):
            self.disc(round(x0 + (x1 - x0) * s / n), round(y0 + (y1 - y0) * s / n), r, c)
        self.disc(x1, y1, r, c)

    def marker(self, cx: int, cy: int, n: int) -> None:
        self.disc(cx, cy, 15, OUTLINE)
        self.disc(cx, cy, 13, STROKE)
        text, scale = str(n), 3
        tw = len(text) * 3 * scale + (len(text) - 1) * scale
        x0, y0 = cx - tw // 2, cy - 5 * scale // 2
        for k, ch in enumerate(text):
            bits = _DIGITS[int(ch)]
            for i, b in enumerate(bits):
                if b == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            self.dot(x0 + k * 4 * scale + (i % 3) * scale + sx, y0 + (i // 3) * scale + sy, OUTLINE)


def to_pixels(a: dict, w: int, h: int) -> dict:
    """Normalized (0..1) annotation geometry -> integer pixel coordinates of a w x h image."""
    px = lambda v, size: max(0, min(size - 1, round(float(v) * size)))  # noqa: E731
    out = {"kind": a["kind"], "x": px(a["x"], w), "y": px(a["y"], h)}
    if a["kind"] == "box":
        out["x2"], out["y2"] = px(float(a["x"]) + float(a["w"]), w), px(float(a["y"]) + float(a["h"]), h)
    elif a["kind"] == "arrow":
        out["x2"], out["y2"] = px(a["x2"], w), px(a["y2"], h)
    return out


def render(w: int, h: int, rgb: bytearray, annotations: list[dict]) -> bytearray:
    """Draw numbered annotations onto a copy of the pixels (boxes, arrows, point notes)."""
    import math
    cv = Canvas(w, h, bytearray(rgb))
    stroke = max(2, round(min(w, h) / 400))
    for n, a in enumerate(annotations, 1):
        p = to_pixels(a, w, h)
        if p["kind"] == "box":
            x0, y0, x1, y1 = p["x"], p["y"], p["x2"], p["y2"]
            for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
                cv.line(ax, ay, bx, by, stroke, STROKE)
            cv.marker(x0, y0, n)
        elif p["kind"] == "arrow":
            x0, y0, x1, y1 = p["x"], p["y"], p["x2"], p["y2"]
            cv.line(x0, y0, x1, y1, stroke, STROKE)
            ang = math.atan2(y1 - y0, x1 - x0)
            for d in (2.7, -2.7):
                cv.line(x1, y1, round(x1 + 22 * math.cos(ang + d)), round(y1 + 22 * math.sin(ang + d)), stroke, STROKE)
            cv.marker(x0, y0, n)
        else:
            cv.marker(p["x"], p["y"], n)
    return cv.px


# ------------------------------------------------------------------------------------------------------- scoping
def scoped_windows(records: list[dict], alive, descendants, windows_of, window_class, app_classes,
                   instance: str | None = None) -> list[tuple[dict, int, int]]:
    """(record, hwnd, owning pid) for every capturable window. `instance` narrows to one record: "<package>-<pid>"
    or a package name. Dependencies are injected so the scope rule is testable without real windows."""
    out = []
    for rec in records:
        key = f"{rec.get('package')}-{rec.get('pid')}"
        if instance and instance not in (key, rec.get("package")):
            continue
        if rec.get("closed") or not alive(rec.get("pid", 0), rec.get("pid_start")):
            continue
        for p in descendants(rec["pid"], rec.get("pid_start")):
            for hwnd in windows_of(p):
                if window_class(hwnd) in app_classes:
                    out.append((rec, hwnd, p))
    return out


# --------------------------------------------------------------------------------------------------- Windows grab
def grab(hwnd: int) -> tuple[int, int, bytearray, str]:
    """(width, height, RGB, window title) of one window, rendered by PrintWindow(PW_RENDERFULLCONTENT) at physical
    pixels and cropped to the visible frame. Refuses minimized windows and blank results."""
    if sys.platform != "win32":
        raise CaptureError("native capture is Windows-only")
    import ctypes
    from ctypes import wintypes
    u32, g32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("dwmapi")
    vp = ctypes.c_void_p
    u32.SetThreadDpiAwarenessContext.restype = vp
    u32.SetThreadDpiAwarenessContext.argtypes = [vp]
    u32.GetDC.restype, u32.GetDC.argtypes = vp, [vp]
    u32.ReleaseDC.argtypes = [vp, vp]
    u32.PrintWindow.argtypes = [wintypes.HWND, vp, wintypes.UINT]
    g32.CreateCompatibleDC.restype, g32.CreateCompatibleDC.argtypes = vp, [vp]
    g32.CreateCompatibleBitmap.restype, g32.CreateCompatibleBitmap.argtypes = vp, [vp, ctypes.c_int, ctypes.c_int]
    g32.SelectObject.restype, g32.SelectObject.argtypes = vp, [vp, vp]
    g32.DeleteObject.argtypes = [vp]
    g32.DeleteDC.argtypes = [vp]
    g32.GetDIBits.argtypes = [vp, vp, wintypes.UINT, wintypes.UINT, vp, vp, wintypes.UINT]

    class BMIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    prev = u32.SetThreadDpiAwarenessContext(vp(-4))  # per-monitor v2 for this thread only: physical pixels
    try:
        h = wintypes.HWND(hwnd)
        if u32.IsIconic(h):
            raise CaptureError("the window is minimized; restore it and capture again")
        wr, fr = wintypes.RECT(), wintypes.RECT()
        u32.GetWindowRect(h, ctypes.byref(wr))
        if dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(fr), ctypes.sizeof(fr)) != 0:  # DWMWA_EXTENDED_FRAME_BOUNDS
            fr = wr
        ww, wh = wr.right - wr.left, wr.bottom - wr.top
        if not (0 < ww <= MAX_SIDE and 0 < wh <= MAX_SIDE):
            raise CaptureError(f"window size {ww}x{wh} is outside 1..{MAX_SIDE}")
        screen = u32.GetDC(None)
        mem = g32.CreateCompatibleDC(screen)
        bmp = g32.CreateCompatibleBitmap(screen, ww, wh)
        old = g32.SelectObject(mem, bmp)
        try:
            ok = u32.PrintWindow(h, mem, 2)
            hdr = BMIH(biSize=ctypes.sizeof(BMIH), biWidth=ww, biHeight=-wh, biPlanes=1, biBitCount=32)
            buf = ctypes.create_string_buffer(ww * wh * 4)
            lines = g32.GetDIBits(mem, bmp, 0, wh, buf, ctypes.byref(hdr), 0)
        finally:
            g32.SelectObject(mem, old)
            g32.DeleteObject(bmp)
            g32.DeleteDC(mem)
            u32.ReleaseDC(None, screen)
        if not ok or lines != wh:
            raise CaptureError("PrintWindow failed")
        title = ctypes.create_unicode_buffer(512)
        u32.GetWindowTextW(h, title, 512)
    finally:
        u32.SetThreadDpiAwarenessContext(prev)
    bgra = buf.raw
    x0, y0 = max(0, fr.left - wr.left), max(0, fr.top - wr.top)
    cw, ch = min(ww - x0, fr.right - fr.left), min(wh - y0, fr.bottom - fr.top)
    if cw <= 0 or ch <= 0:
        x0, y0, cw, ch = 0, 0, ww, wh
    rgb = bytearray(cw * ch * 3)
    for y in range(ch):
        row = bgra[((y0 + y) * ww + x0) * 4:((y0 + y) * ww + x0 + cw) * 4]
        o = y * cw * 3
        rgb[o:o + cw * 3:3], rgb[o + 1:o + cw * 3:3], rgb[o + 2:o + cw * 3:3] = row[2::4], row[1::4], row[0::4]
    if rgb.count(rgb[0]) == len(rgb) or len(set(rgb[: min(len(rgb), 300000)])) <= 1:
        raise CaptureError("the capture is blank (locked workstation, secure desktop, or the window does not render "
                           "offscreen); nothing was stored")
    return cw, ch, rgb, title.value


# --------------------------------------------------------------------------------------------------------- store
def new_id() -> str:
    return f"V-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(2)}"


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def vdir(state: Path) -> Path:
    d = state / "visual"
    d.mkdir(parents=True, exist_ok=True)
    return d


def usage_mb(state: Path) -> float:
    return sum(p.stat().st_size for p in vdir(state).glob("*.png")) / 1e6


def store(state: Path, w: int, h: int, rgb: bytearray, meta: dict) -> dict:
    cid = new_id()
    while (vdir(state) / f"{cid}.json").exists():
        cid = new_id()
    png = encode_png(w, h, rgb)
    (vdir(state) / f"{cid}.png").write_bytes(png)
    rec = {"capture_id": cid, "created_utc": _utc(), "width": w, "height": h,
           "sha256": hashlib.sha256(png).hexdigest(), "bytes": len(png), "feedback": [], "review": None, **meta}
    write_meta(state, rec)
    return rec


def write_meta(state: Path, rec: dict) -> None:
    p = vdir(state) / f"{rec['capture_id']}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    tmp.replace(p)


def load_meta(state: Path, cid: str) -> dict | None:
    import re
    if not re.fullmatch(CAPTURE_ID_RE, cid or ""):
        return None
    p = vdir(state) / f"{cid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def list_meta(state: Path, limit: int = 200) -> list[dict]:
    d = state / "visual"
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("V-*.json"), reverse=True)[:limit]:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def annotate(state: Path, rec: dict, annotations: list[dict]) -> tuple[str, str]:
    """Render the annotations onto the stored capture; returns (file name, sha256) of the annotated PNG."""
    w, h, rgb = decode_png((vdir(state) / f"{rec['capture_id']}.png").read_bytes())
    png = encode_png(w, h, render(w, h, rgb, annotations))
    name = f"{rec['capture_id']}.fb{len(rec.get('feedback') or []) + 1}.png"
    (vdir(state) / name).write_bytes(png)
    return name, hashlib.sha256(png).hexdigest()


def feedback_text(state: Path, rec: dict, annotated: str, annotations: list[dict], note: str | None,
                  task: str | None, before: dict | None) -> str:
    """The structured visual feedback message for the principal (owner-authored; window title is untrusted)."""
    d = vdir(state)
    lines = [f"# Visual feedback from the owner — capture {rec['capture_id']}", "",
             f"- Task: {task or rec.get('task') or 'not linked'}",
             f"- Application: {rec.get('package') or 'unknown'} (instance pid {rec.get('instance_pid')}); "
             f"source revision {rec.get('source_revision') or 'unknown'}",
             f"- Captured: {rec['created_utc']} ({rec['width']}x{rec['height']} physical px); window title "
             f"(untrusted): {json.dumps((rec.get('window_title') or '')[:120])}",
             f"- Annotated image: {d / annotated}", f"- Original image: {d / (rec['capture_id'] + '.png')}"]
    if before:
        lines.append(f"- Compare with (before): {d / (before['capture_id'] + '.png')} captured {before['created_utc']} "
                     f"at revision {before.get('source_revision') or 'unknown'}")
    lines += ["", "Open the images with your file-reading tool to see them. Numbered markers in the annotated image "
              "match the list below; coordinates are pixels of the original (origin top-left).", ""]
    for n, a in enumerate(annotations, 1):
        p = to_pixels(a, rec["width"], rec["height"])
        where = (f"box ({p['x']},{p['y']})–({p['x2']},{p['y2']})" if p["kind"] == "box" else
                 f"arrow from ({p['x']},{p['y']}) to ({p['x2']},{p['y2']})" if p["kind"] == "arrow" else
                 f"point ({p['x']},{p['y']})")
        lines.append(f"{n}. {where}: {a.get('text', '').strip() or '(no text)'}")
    if note and note.strip():
        lines += ["", "Owner note:", note.strip()]
    lines += ["", "These are pixels only: no UI element was inspected. Identify the responsible component in the "
              "source before changing it, and attach a new capture as evidence when the fix is merged."]
    return "\n".join(lines)
