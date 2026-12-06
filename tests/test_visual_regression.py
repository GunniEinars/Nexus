"""WS3 visual-regression harness (R1C): PNG codec, comparison verdicts, diff image and the probe CLI.

All images are synthetic and written by the harness encoder. Nothing here starts Edge, Node, an app
server or any other process: the probe receives an injected capture callable.
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "operations" / "probes"))

if not (ROOT / "tools" / "visual" / "pngdiff.py").is_file():  # runtime snapshots carry src/ and tests/ only
    pytest.skip("visual-regression tool not present (runtime snapshot)", allow_module_level=True)
from tools.visual import pngdiff  # noqa: E402
import visual_regression as probe  # noqa: E402
import cdp_inspect  # noqa: E402

TESTS = ROOT / "tests"
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))
import test_cdp_inspect as cdp_stub  # noqa: E402  (the shared stub CDP server)


# ------------------------------------------------------------------------------------------- PNG helpers
def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _png(width: int, height: int, raw: bytes, *, colour_type: int = 2, depth: int = 8,
         interlace: int = 0) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, depth, colour_type, 0, 0, interlace)
    return (pngdiff.PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw))
            + _chunk(b"IEND", b""))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def _filter_row(kind: int, row: bytes, prev: bytes, bpp: int) -> bytes:
    """Forward-filter one scanline with ``kind`` (0-4), as a PNG encoder would."""
    out = bytearray(len(row))
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = prev[i] if prev else 0
        up_left = prev[i - bpp] if prev and i >= bpp else 0
        predictor = {0: 0, 1: left, 2: up, 3: (left + up) >> 1,
                     4: _paeth(left, up, up_left)}[kind]
        out[i] = (value - predictor) & 0xFF
    return bytes([kind]) + bytes(out)


def _pixels(width: int, height: int, channels: int = 3, seed: int = 1) -> bytes:
    return bytes((x * 37 + y * 11 + k * 5 + seed) % 256
                 for y in range(height) for x in range(width) for k in range(channels))


def _solid(width: int, height: int, colour, channels: int = 3) -> bytes:
    return bytes(colour[:channels]) * (width * height)


# ----------------------------------------------------------------------------------------- codec tests
def test_decode_encode_round_trip_rgb_and_rgba():
    rgb = _pixels(9, 7, 3)
    decoded = pngdiff.decode_png(pngdiff.encode_png(9, 7, rgb))
    assert (decoded.width, decoded.height, decoded.channels) == (9, 7, 3)
    assert decoded.pixels == rgb

    rgba = _pixels(6, 4, 4, seed=23)
    decoded = pngdiff.decode_png(pngdiff.encode_png(6, 4, rgba))
    assert (decoded.width, decoded.height, decoded.channels) == (6, 4, 4)
    assert decoded.pixels == rgba
    # channel count is inferred when omitted
    assert pngdiff.decode_png(pngdiff.encode_png(6, 4, rgba)).pixels == rgba


def test_all_five_filter_types_decode_to_the_expected_pixels():
    width, height, bpp = 11, 5, 3
    rows = [_pixels(width, 1, bpp, seed=y * 13) for y in range(height)]
    raw = b""
    previous = b""
    for y, row in enumerate(rows):
        raw += _filter_row(y, row, previous, bpp)  # rows use filters 0, 1, 2, 3, 4
        previous = row
    expected = b"".join(rows)
    assert pngdiff.decode_png(_png(width, height, raw)).pixels == expected


def test_rgba_filters_preserve_alpha():
    width, height, bpp = 7, 5, 4
    rows = [_pixels(width, 1, bpp, seed=y) for y in range(height)]
    raw, previous = b"", b""
    for y, row in enumerate(rows):
        raw += _filter_row(y, row, previous, bpp)
        previous = row
    decoded = pngdiff.decode_png(_png(width, height, raw, colour_type=6))
    assert decoded.channels == 4 and decoded.pixels == b"".join(rows)


@pytest.mark.parametrize("kwargs, message", [
    ({"colour_type": 3, "depth": 8}, "palette"),
    ({"colour_type": 2, "depth": 16}, "16-bit"),
    ({"colour_type": 6, "depth": 8, "interlace": 1}, "interlaced"),
])
def test_unsupported_pngs_are_refused_with_a_clear_error(kwargs, message):
    data = _png(2, 2, b"\x00" * 20, **kwargs)
    with pytest.raises(pngdiff.PngError) as excinfo:
        pngdiff.decode_png(data)
    assert message in str(excinfo.value)


def test_non_png_and_truncated_data_are_refused():
    for data in (b"not a png", pngdiff.PNG_SIGNATURE + b"\x00\x00"):
        with pytest.raises(pngdiff.PngError):
            pngdiff.decode_png(data)


# ------------------------------------------------------------------------------------ comparison tests
def test_identical_images_are_identical():
    base = pngdiff.Image(40, 30, _pixels(40, 30), 3)
    same = pngdiff.Image(40, 30, _pixels(40, 30), 3)
    result = pngdiff.compare(base, same)
    assert result == {"same_size": True, "width": 40, "height": 30, "changed_pixels": 0,
                      "ratio": 0.0, "max_delta": 0, "verdict": "identical"}


def test_noise_below_pixel_tolerance_is_identical():
    width, height = 20, 10
    pixels = bytearray(_solid(width, height, (100, 120, 140)))
    for offset in (0, 3 * 7 + 1, 3 * 50 + 2, 3 * 199):  # a few pixels a little brighter/darker
        pixels[offset] = (pixels[offset] + 9) % 256
    result = pngdiff.compare(pngdiff.Image(width, height, bytes(pixels), 3),
                             pngdiff.Image(width, height, _solid(width, height, (100, 120, 140)), 3))
    assert result["verdict"] == "identical" and result["changed_pixels"] == 0
    assert result["max_delta"] <= pngdiff.DEFAULT_PIXEL_TOL


def test_a_handful_of_changed_pixels_is_tolerated():
    width, height = 100, 100                      # 10 000 pixels; ratio_tol 0.001 allows 10
    baseline = pngdiff.Image(width, height, _solid(width, height, (10, 20, 30)), 3)
    pixels = bytearray(_solid(width, height, (10, 20, 30)))
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):  # 4 changed pixels -> ratio 0.0004
        offset = (y * width + x) * 3
        pixels[offset:offset + 3] = bytes((90, 90, 90))
    current = pngdiff.Image(width, height, bytes(pixels), 3)
    result = pngdiff.compare(baseline, current)
    assert result["verdict"] == "tolerated"
    assert result["changed_pixels"] == 4
    assert result["ratio"] == pytest.approx(4 / 10_000)
    assert result["max_delta"] == 80


def test_a_real_change_is_changed_and_the_diff_image_is_written(tmp_path):
    width, height = 40, 30
    colour = (10, 20, 30)
    baseline = pngdiff.Image(width, height, _solid(width, height, colour), 3)
    pixels = bytearray(_solid(width, height, colour))
    for y in range(5, 15):                         # a 10x10 block
        for x in range(8, 18):
            offset = (y * width + x) * 3
            pixels[offset:offset + 3] = bytes((250, 10, 10))
    current = pngdiff.Image(width, height, bytes(pixels), 3)
    result = pngdiff.compare(baseline, current)
    assert result["verdict"] == "changed" and result["changed_pixels"] == 100
    assert result["ratio"] == pytest.approx(100 / 1200)

    diff_path = tmp_path / "diff.png"
    pngdiff.save_png(diff_path, pngdiff.make_diff(baseline, current))
    diff = pngdiff.decode_png(diff_path.read_bytes())
    assert (diff.width, diff.height, diff.channels) == (width, height, 4)
    changed_px = diff.pixels[(7 * width + 9) * 4:(7 * width + 9) * 4 + 4]
    untouched_px = diff.pixels[(0 * width + 0) * 4:(0 * width + 0) * 4 + 4]
    assert tuple(changed_px) == pngdiff.DIFF_HIGHLIGHT
    assert tuple(untouched_px) != pngdiff.DIFF_HIGHLIGHT
    assert untouched_px[0] < colour[0] and untouched_px[3] == 255  # baseline dimmed, opaque


def test_size_mismatch_is_always_changed():
    base = pngdiff.Image(10, 10, _solid(10, 10, (1, 2, 3)), 3)
    bigger = pngdiff.Image(11, 10, _solid(11, 10, (1, 2, 3)), 3)
    result = pngdiff.compare(base, bigger)
    assert result["same_size"] is False and result["verdict"] == "changed"
    assert result["width"] == 10 and result["height"] == 10
    with pytest.raises(pngdiff.PngError):
        pngdiff.make_diff(base, bigger)


# --------------------------------------------------------------------------------------------- probe
TARGET = {"name": "unit-target", "width": 8, "height": 6, "path": "/", "mobile": False}


def _capture(colour=(12, 34, 56)):
    def capture(target, destination):
        Path(destination).write_bytes(
            pngdiff.encode_png(target["width"], target["height"],
                               _solid(target["width"], target["height"], colour)))
    return capture


def test_probe_missing_baseline_is_reported_and_never_created(tmp_path):
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    report, code = probe.run([TARGET], run_dir, baseline_dir, _capture())
    assert code == 1
    entry = report["targets"][0]
    assert entry["verdict"] == "missing" and entry["baseline_updated"] is False
    assert not baseline_dir.exists() and not (baseline_dir / "unit-target.png").exists()
    saved = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert saved["targets"][0]["verdict"] == "missing"
    assert saved["targets"][0]["capture"] == str(run_dir / "unit-target.png")
    assert (run_dir / "unit-target.png").is_file()


def test_probe_update_creates_the_baseline_then_a_second_run_is_identical(tmp_path):
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    report, code = probe.run([TARGET], run_dir, baseline_dir, _capture(), update=True)
    assert code == 0 and report["targets"][0]["verdict"] == "updated"
    assert report["targets"][0]["baseline_updated"] is True
    baseline = baseline_dir / "unit-target.png"
    assert baseline.is_file()
    assert pngdiff.load_png(baseline).pixels == _solid(8, 6, (12, 34, 56))

    report, code = probe.run([TARGET], run_dir, baseline_dir, _capture())
    assert code == 0 and report["targets"][0]["verdict"] == "identical"
    saved = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    entry = saved["targets"][0]
    assert entry["verdict"] == "identical" and entry["same_size"] is True
    assert entry["changed_pixels"] == 0 and entry["ratio"] == 0.0 and entry["max_delta"] == 0
    assert Path(entry["capture"]).is_file() and Path(entry["baseline"]).is_file()
    assert entry["captured_at"] and saved["generated_at"]
    assert saved["pixel_tol"] == pngdiff.DEFAULT_PIXEL_TOL
    assert saved["ratio_tol"] == pngdiff.DEFAULT_RATIO_TOL


def test_probe_changed_target_writes_a_diff_and_exits_1(tmp_path):
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    assert probe.run([TARGET], run_dir, baseline_dir, _capture(), update=True)[1] == 0
    report, code = probe.run([TARGET], run_dir, baseline_dir, _capture((200, 10, 10)))
    assert code == 1
    entry = report["targets"][0]
    assert entry["verdict"] == "changed"
    diff_path = Path(entry["diff"])
    assert diff_path.is_file() and diff_path.name == "unit-target.diff.png"
    diff = pngdiff.decode_png(diff_path.read_bytes())
    assert tuple(diff.pixels[:4]) == pngdiff.DIFF_HIGHLIGHT


def test_probe_capture_error_exits_2(tmp_path):
    def broken(target, destination):
        raise RuntimeError("no display")

    report, code = probe.run([TARGET], tmp_path / "run", tmp_path / "baselines", broken)
    assert code == 2
    assert report["targets"][0]["verdict"] == "error"
    assert "no display" in report["targets"][0]["error"]
    assert (tmp_path / "run" / "report.json").is_file()


def test_probe_main_uses_the_injected_capture_and_returns_the_exit_code(tmp_path):
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    assert probe.main(["--run-dir", str(run_dir), "--baseline-dir", str(baseline_dir),
                       "--update", "--only", TARGET["name"]], capture=_capture(),
                      targets=[TARGET]) == 0
    saved = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert [entry["name"] for entry in saved["targets"]] == [TARGET["name"]]


def test_probe_without_base_url_refuses_real_capture_without_starting_anything(tmp_path, capsys):
    code = probe.main(["--run-dir", str(tmp_path / "run"), "--baseline-dir", str(tmp_path / "b")])
    assert code == 2
    assert "base-url" in capsys.readouterr().err


# ------------------------------------------------------------------------ native CDP attach (R4F)
import pytest  # noqa: E402


@pytest.fixture
def stub_cdp():
    server, thread = cdp_stub.start_stub_cdp()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_parse_cdp_attach_accepts_only_loopback_host_port():
    assert probe.parse_cdp_attach("127.0.0.1:9222") == ("127.0.0.1", 9222)
    assert probe.parse_cdp_attach("localhost:9333") == ("localhost", 9333)
    for value in ("10.0.0.5:9222", "192.168.1.5:1", "example.com:9222", "127.0.0.1.evil:9222",
                  "http://127.0.0.1:9222", "127.0.0.1", "127.0.0.1:0", "127.0.0.1:99999",
                  "127.0.0.1:not-a-port", "", "  "):
        with pytest.raises(cdp_inspect.SecurityError):
            probe.parse_cdp_attach(value)


def test_cdp_attach_refuses_an_unsafe_target_websocket():
    evil = [{"id": "p", "type": "page", "url": "http://127.0.0.1/",
             "webSocketDebuggerUrl": "ws://10.0.0.5:9222/devtools/page/p"}]
    original = cdp_inspect.fetch_targets
    cdp_inspect.fetch_targets = lambda *args, **kwargs: evil
    try:
        with pytest.raises(cdp_inspect.SecurityError):
            probe.VisualCaptureSession.connect("127.0.0.1", 9222)
    finally:
        cdp_inspect.fetch_targets = original


def test_hash_navigation_accepts_only_a_same_origin_fragment():
    current = "http://127.0.0.1/app?x=1"
    assert probe.validate_hash_navigation(current, "http://127.0.0.1/app?x=1#visual") == "visual"
    assert probe.build_hash_url(current, "visual") == "http://127.0.0.1/app?x=1#visual"
    refused = [
        "http://10.0.0.5/app?x=1#visual",                 # different host
        "https://127.0.0.1/app?x=1#visual",               # different scheme
        "http://127.0.0.1/other?x=1#visual",              # different path
        "http://127.0.0.1/app?x=2#visual",                # different query
        "http://127.0.0.1/app?x=1",                       # no fragment
        "http://127.0.0.1/app?x=1#",                      # empty fragment
        "http://127.0.0.1/app?x=1#../evil",               # not a section token
        "http://127.0.0.1/app?x=1#Visual",                # not lower-case
        "javascript:alert(1)#visual",                     # wrong scheme
        "file:///C:/x#visual",                            # wrong scheme
        "http://user:pass@127.0.0.1/app?x=1#visual",      # credentials
        "http://127.0.0.1/app?x=1#vis ual",               # whitespace
    ]
    for target in refused:
        with pytest.raises(cdp_inspect.SecurityError):
            probe.validate_hash_navigation(current, target)
    for section in ("../evil", "vis ual", "", "Visual"):
        with pytest.raises(cdp_inspect.SecurityError):
            probe.build_hash_url(current, section)


def test_capture_uses_the_windows_css_size_and_writes_a_png(stub_cdp, tmp_path):
    stub_cdp.layout_metrics = cdp_stub._metrics(width=800, height=600, dpr=2.0)
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    code = probe.main(["--cdp-attach", f"127.0.0.1:{stub_cdp.server_address[1]}",
                       "--run-dir", str(run_dir), "--baseline-dir", str(baseline_dir), "--update"])
    assert code == 0
    image = pngdiff.load_png(run_dir / "native.png")
    assert (image.width, image.height) == (800, 600)          # CSS size, not 1600x1200 device pixels
    assert stub_cdp.capture_calls[0]["clip"] == {"x": 0, "y": 0, "width": 800, "height": 600, "scale": 1}
    assert stub_cdp.navigations == []
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert report["targets"][0]["verdict"] == "updated"
    assert report["cdp_attach"]["layout"]["device_pixel_ratio"] == pytest.approx(2.0)


def test_sections_capture_navigates_by_hash_then_captures(stub_cdp, tmp_path):
    stub_cdp.layout_metrics = cdp_stub._metrics(width=640, height=480, dpr=1.0)
    run_dir, baseline_dir = tmp_path / "run", tmp_path / "baselines"
    code = probe.main(["--cdp-attach", f"127.0.0.1:{stub_cdp.server_address[1]}",
                       "--sections", "--only", "native-visual",
                       "--run-dir", str(run_dir), "--baseline-dir", str(baseline_dir), "--update"])
    assert code == 0
    assert stub_cdp.navigations == ["http://127.0.0.1/#visual"]
    assert pngdiff.load_png(run_dir / "native-visual.png").width == 640
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert [entry["name"] for entry in report["targets"]] == ["native-visual"]
    assert report["cdp_attach"]["sections"] is True


def test_visual_allow_list_refuses_mutating_methods_before_sending(stub_cdp):
    session = probe.VisualCaptureSession.connect("127.0.0.1", stub_cdp.server_address[1], timeout=5.0)
    try:
        assert probe.VISUAL_METHODS == {
            "Page.getLayoutMetrics", "Page.captureScreenshot", "Page.navigate",
        }
        before = list(stub_cdp.methods)
        for method in ("Runtime.evaluate", "Input.dispatchKeyEvent", "DOM.setAttributeValue",
                       "DOM.removeNode"):
            with pytest.raises(cdp_inspect.MethodNotAllowed):
                session.connection.call(method, {"expression": "1"})
        assert stub_cdp.methods == before
        # Page.navigate is allow-listed only for a same-origin hash change: the guard refuses
        # the arbitrary URL before the frame is written.
        with pytest.raises(cdp_inspect.SecurityError):
            session.connection.call("Page.navigate", {"url": "http://10.0.0.5/#visual"})
        assert stub_cdp.methods == before
        assert stub_cdp.navigations == []
        session.navigate_section("visual")
        assert stub_cdp.navigations == ["http://127.0.0.1/#visual"]
    finally:
        session.close()


def test_non_loopback_attach_is_refused_by_the_cli(tmp_path, capsys):
    code = probe.main(["--cdp-attach", "10.0.0.5:9222", "--run-dir", str(tmp_path / "run"),
                       "--baseline-dir", str(tmp_path / "b")])
    assert code == 2
    assert "127.0.0.1" in capsys.readouterr().err
