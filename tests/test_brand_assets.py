"""NEXUS brand assets (DECISIONS D43): the Windows icon carries every required size; masters are transparent PNGs."""
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# A runtime snapshot (D16) contains only the runtime paths, not apps/ or docs/; these are repository checks.
pytestmark = pytest.mark.skipif((ROOT / "MANIFEST.json").is_file(), reason="runtime snapshot: brand assets are not part of it")
REQUIRED = {16, 24, 32, 48, 64, 128, 256}


def ico_sizes(path: Path) -> set[int]:
    data = path.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1), "not an ICO file"
    sizes = set()
    for i in range(count):
        w, h = struct.unpack_from("<BB", data, 6 + 16 * i)
        assert w == h
        sizes.add(w or 256)                       # 0 encodes 256
    return sizes


def png_has_alpha(path: Path) -> bool:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    color_type = data[25]                         # IHDR colour type: 6 = RGBA
    return color_type == 6


def test_windows_icon_has_all_sizes():
    for ico in (ROOT / "apps/desktop/src-tauri/icons/icon.ico", ROOT / "docs/design/brand/nexus.ico"):
        assert REQUIRED <= ico_sizes(ico), ico


def test_brand_masters_are_transparent():
    for name in ("nexus-wordmark.png", "nexus-wordmark-on-dark.png", "nexus-symbol-1024.png"):
        assert png_has_alpha(ROOT / "docs/design/brand" / name), name
    for name in ("nexus-symbol.png", "nexus-wordmark.png", "nexus-wordmark-on-dark.png"):
        assert png_has_alpha(ROOT / "apps/desktop/src/brand" / name), name
