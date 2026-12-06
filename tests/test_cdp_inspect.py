"""R2C: read-only CDP element inspection (``docs/operations/probes/cdp_inspect.py``).

The stub CDP endpoint is built from the standard library only: ``http.server`` answers ``/json/list``
and upgrades a page websocket, then a tiny frame reader answers the read-only methods with fixed JSON.
No external network, no browser, no process: threads and loopback sockets only.
"""
from __future__ import annotations

import base64
import hashlib
import json
import socket
import struct
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "operations" / "probes"))

if not (ROOT / "docs" / "operations" / "probes" / "cdp_inspect.py").is_file():  # runtime snapshots carry src/ and tests/ only
    pytest.skip("qualification probe not present (runtime snapshot)", allow_module_level=True)
import cdp_inspect as probe  # noqa: E402

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PAGE_ID = "page-1"


# ------------------------------------------------------------------------------------------ frames
def _frame_bytes(opcode: int, payload: bytes, *, final: bool = True, mask: bool = False) -> bytes:
    header = bytearray([(0x80 if final else 0) | opcode])
    length = len(payload)
    if length <= 125:
        header.append((0x80 if mask else 0) | length)
    elif length <= 0xFFFF:
        header.append((0x80 if mask else 0) | 126)
        header += struct.pack(">H", length)
    else:
        header.append((0x80 if mask else 0) | 127)
        header += struct.pack(">Q", length)
    if mask:
        key = b"\x01\x02\x03\x04"
        header += key
        payload = bytes(value ^ key[index % 4] for index, value in enumerate(payload))
    return bytes(header) + payload


def _recv_exact_sock(sock: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError
        data += chunk
    return bytes(data)


def _read_client_frame_sock(sock: socket.socket):
    first, second = _recv_exact_sock(sock, 2)
    length = second & 0x7F
    if length == 126:
        length = struct.unpack(">H", _recv_exact_sock(sock, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", _recv_exact_sock(sock, 8))[0]
    if not second & 0x80:
        raise ValueError("client frame was not masked")
    key = _recv_exact_sock(sock, 4)
    payload = bytearray(_recv_exact_sock(sock, length))
    for index in range(length):
        payload[index] ^= key[index % 4]
    return first & 0x0F, bool(first & 0x80), bytes(payload)


def _read_client_frame_reader(reader):
    def exact(size):
        data = b""
        while len(data) < size:
            chunk = reader.read(size - len(data))
            if not chunk:
                raise EOFError
            data += chunk
        return data

    first, second = exact(2)
    length = second & 0x7F
    if length == 126:
        length = struct.unpack(">H", exact(2))[0]
    elif length == 127:
        length = struct.unpack(">Q", exact(8))[0]
    if not second & 0x80:
        raise ValueError("client frame was not masked")
    key = exact(4)
    payload = bytearray(exact(length))
    for index in range(length):
        payload[index] ^= key[index % 4]
    return first & 0x0F, bool(first & 0x80), bytes(payload)


# ------------------------------------------------------------------------------------------ stub CDP
STUB_ALLOWED = probe.ALLOWED_METHODS | {
    "Page.getLayoutMetrics",
    "Page.captureScreenshot",
    "Page.navigate",
}


def _png_bytes(width: int, height: int) -> bytes:
    """A tiny valid RGB PNG for the capture stub (no dependency on tools/visual)."""
    width, height = max(1, int(width)), max(1, int(height))
    raw = b"".join(b"\x00" + bytes((30, 60, 90)) * width for _ in range(height))
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def _metrics(width: int = 1024, height: int = 768, dpr: float = 1.0,
             scroll_x: float = 0.0, scroll_y: float = 0.0) -> dict:
    return {
        "layoutViewport": {"pageX": 0, "pageY": 0, "clientWidth": int(round(width * dpr)),
                           "clientHeight": int(round(height * dpr))},
        "visualViewport": {"offsetX": 0, "offsetY": 0, "pageX": scroll_x, "pageY": scroll_y,
                           "clientWidth": int(round(width * dpr)), "clientHeight": int(round(height * dpr)),
                           "scale": 1},
        "cssLayoutViewport": {"pageX": 0, "pageY": 0, "clientWidth": width, "clientHeight": height},
        "cssVisualViewport": {"offsetX": 0, "offsetY": 0, "pageX": scroll_x, "pageY": scroll_y,
                              "clientWidth": width, "clientHeight": height, "scale": 1},
        "contentSize": {"x": 0, "y": 0, "width": width, "height": height},
        "cssContentSize": {"x": 0, "y": 0, "width": width, "height": height},
    }


def _fake_node(node_id: int, backend_id: int, name: str, **extra) -> dict:
    node = {"nodeId": node_id, "backendNodeId": backend_id, "nodeName": name,
            "localName": name.lower(), "nodeType": 1}
    node.update(extra)
    return node


def _stub_result(method: str, params: dict, server) -> dict:
    if method == "DOM.getDocument":
        return {"root": {"nodeId": 1, "backendNodeId": 1, "nodeName": "#document", "nodeType": 9}}
    if method == "DOM.getNodeForLocation":
        x = params.get("x")
        if x == 50:
            return {"backendNodeId": 50, "nodeId": 50, "frameId": "STUB-FRAME"}
        if x == 51:
            return {"backendNodeId": 51, "nodeId": 51, "frameId": "STUB-FRAME"}
        if x == 60:
            return {"backendNodeId": 60, "nodeId": 60, "frameId": "CHILD-FRAME"}
        if x == 70:
            return {"backendNodeId": 70, "nodeId": 70, "frameId": "STUB-FRAME"}
        if x == 99:
            return {}
        return {"backendNodeId": 42, "nodeId": 4, "frameId": "STUB-FRAME"}
    if method == "DOM.querySelector":
        selector = params.get("selector")
        return {"nodeId": 0 if selector == "#missing" else 7}
    if method == "DOM.describeNode":
        reference = params.get("backendNodeId", params.get("nodeId"))
        if reference == 7:
            return {"node": _fake_node(7, 70, "BUTTON", attributes=["id", "save", "class", "primary"])}
        if reference == 50:
            return {"node": _fake_node(
                50, 50, "DIV",
                shadowRoots=[{"nodeId": 501, "backendNodeId": 501, "nodeType": 11,
                              "nodeName": "#shadow-root", "shadowRootType": "open",
                              "children": [_fake_node(502, 502, "SPAN")]}] ,
            )}
        if reference == 51:
            return {"node": _fake_node(
                51, 51, "DIV",
                shadowRoots=[{"nodeId": 511, "backendNodeId": 511, "nodeType": 11,
                              "nodeName": "#shadow-root", "shadowRootType": "closed"}],
            )}
        if reference == 60:
            return {"node": {"nodeId": 60, "backendNodeId": 60, "nodeName": "#document", "nodeType": 9,
                             "documentURL": "http://127.0.0.1/frame",
                             "children": [_fake_node(61, 61, "BUTTON")]}}
        if reference == 70:
            return {"node": {"nodeId": 70, "backendNodeId": 70, "nodeName": "#shadow-root",
                             "nodeType": 11, "shadowRootType": "open",
                             "children": [_fake_node(71, 71, "SPAN")]}}
        return {"node": {
            "nodeId": 4,
            "backendNodeId": 42,
            "nodeName": "DIV",
            "localName": "div",
            "nodeType": 1,
            "attributes": ["id", "save", "class", "btn primary", "data-other", "not exposed"],
        }}
    if method == "DOM.getBoxModel":
        return {
            "model": {
                "content": [10, 20, 110, 20, 110, 60, 10, 60],
                "padding": [8, 18, 112, 18, 112, 62, 8, 62],
                "border": [7, 17, 113, 17, 113, 63, 7, 63],
                "margin": [0, 0, 120, 0, 120, 70, 0, 70],
                "width": 100,
                "height": 40,
            }
        }
    if method == "Accessibility.getPartialAXTree":
        return {
            "nodes": [
                {
                    "backendDOMNodeId": 42,
                    "ignored": False,
                    "role": {"type": "role", "value": "button"},
                    "name": {"type": "computedString", "value": "Save"},
                    "description": {"type": "computedString", "value": "Saves the form"},
                    "properties": [
                        {"name": "focusable", "value": {"type": "boolean", "value": True}},
                        {"name": "url", "value": {"type": "string", "value": "http://127.0.0.1/"}},
                    ],
                }
            ]
        }
    if method == "Page.getLayoutMetrics":
        return server.layout_metrics
    if method == "Page.captureScreenshot":
        clip = params.get("clip") or {}
        server.capture_calls.append({"clip": dict(clip)})
        width = int(round(clip.get("width", 1)))
        height = int(round(clip.get("height", 1)))
        return {"data": base64.b64encode(_png_bytes(width, height)).decode("ascii")}
    if method == "Page.navigate":
        server.navigations.append(params.get("url"))
        return {"frameId": "STUB-FRAME"}
    if method in ("DOM.enable", "DOM.disable", "Accessibility.enable", "Accessibility.disable"):
        return {}
    raise AssertionError(f"stub received an unexpected method {method!r}")


class _StubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep pytest output clean
        pass

    def do_GET(self):
        if self.path == "/json/list":
            port = self.server.server_address[1]
            body = json.dumps(
                [
                    {
                        "id": "browser-1",
                        "type": "browser",
                        "title": "browser",
                        "url": "",
                        "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/browser/browser-1",
                    },
                    {
                        "id": PAGE_ID,
                        "type": "page",
                        "title": "NEXUS stub page",
                        "url": "http://127.0.0.1/",
                        "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/{PAGE_ID}",
                    },
                ]
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/devtools/page/"):
            self._upgrade()
            return
        self.send_error(404)

    def _upgrade(self):
        key = self.headers.get("Sec-WebSocket-Key", "")
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        try:
            self._serve_frames()
        except (EOFError, OSError, ValueError, json.JSONDecodeError):
            return

    def _serve_frames(self):
        while True:
            opcode, final, payload = _read_client_frame_reader(self.rfile)
            if not final:
                raise ValueError("stub expects unfragmented client messages")
            if opcode == 0x8:
                self.wfile.write(_frame_bytes(0x8, payload[:125]))
                self.wfile.flush()
                return
            if opcode == 0x9:
                self.wfile.write(_frame_bytes(0xA, payload))
                self.wfile.flush()
                continue
            if opcode == 0xA:
                continue
            if opcode != 0x1:
                raise ValueError(f"unexpected client opcode {opcode}")
            message = json.loads(payload.decode("utf-8"))
            method = message["method"]
            params = message.get("params") or {}
            self.server.methods.append(method)
            if method not in STUB_ALLOWED:
                response = {
                    "id": message["id"],
                    "error": {"code": -32601, "message": "method not in the read-only allow-list"},
                }
            else:
                response = {"id": message["id"], "result": _stub_result(method, params, self.server)}
            self.wfile.write(_frame_bytes(0x1, json.dumps(response).encode("utf-8")))
            self.wfile.flush()


def start_stub_cdp(*, layout_metrics: dict | None = None):
    """Start the stub CDP server and return ``(server, thread)`` (the injectable test entry point)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    server.daemon_threads = True
    server.methods = []
    server.navigations = []
    server.capture_calls = []
    server.layout_metrics = layout_metrics or _metrics()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


@pytest.fixture
def stub_cdp():
    server, thread = start_stub_cdp()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# ------------------------------------------------------------------------------------------ e2e
def test_legitimate_inspection_end_to_end(stub_cdp):
    port = stub_cdp.server_address[1]
    result = probe.inspect_port(port, x=12, y=34, timeout=5.0)

    assert result["target"]["id"] == PAGE_ID
    assert result["target"]["type"] == "page"
    assert result["target"]["websocket"].startswith("ws://127.0.0.1:")
    assert result["point"] == {"x": 12, "y": 34}

    assert result["node"]["nodeName"] == "DIV"
    assert result["node"]["localName"] == "div"
    assert result["node"]["nodeType"] == 1
    assert result["node"]["backendNodeId"] == 42
    assert result["node"]["attributes"] == {"id": "save", "class": "btn primary"}

    assert result["box_model"]["width"] == 100
    assert result["box_model"]["height"] == 40
    assert result["box_model"]["content"] == [10, 20, 110, 20, 110, 60, 10, 60]

    accessibility = result["accessibility"]
    assert accessibility["role"] == "button"
    assert accessibility["name"] == "Save"
    assert accessibility["ignored"] is False
    assert accessibility["properties"] == [
        {"name": "focusable", "value": True},
        {"name": "url", "value": "http://127.0.0.1/"},
    ]

    methods = stub_cdp.methods
    assert methods[:4] == [
        "DOM.enable",
        "Accessibility.enable",
        "DOM.getDocument",
        "DOM.getNodeForLocation",
    ]
    assert methods[-2:] == ["Accessibility.disable", "DOM.disable"]
    assert all(method in probe.ALLOWED_METHODS for method in methods)
    assert "Runtime.evaluate" not in methods
    assert "Input.dispatchMouseEvent" not in methods


def test_explicit_target_selection(stub_cdp):
    port = stub_cdp.server_address[1]
    result = probe.inspect_port(port, x=1, y=2, target_id=PAGE_ID, timeout=5.0)
    assert result["target"]["id"] == PAGE_ID


def test_pick_target_prefers_page_and_honours_target_id():
    targets = [
        {"id": "browser", "type": "browser", "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/browser/b"},
        {"id": "page", "type": "page", "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/p"},
    ]
    assert probe.pick_target(targets)["id"] == "page"
    assert probe.pick_target(targets, "browser")["id"] == "browser"
    with pytest.raises(probe.CdpError):
        probe.pick_target(targets, "missing")


# ------------------------------------------------------------------------------------------ allow-list
class _RecordingConnection:
    def __init__(self):
        self.calls = []

    def call(self, method, params=None):
        self.calls.append((method, params))
        return {}


def test_allow_list_refuses_mutating_methods_before_sending():
    connection = _RecordingConnection()
    inspector = probe.ElementInspector(connection)
    for method in (
        "Runtime.evaluate",
        "Input.dispatchMouseEvent",
        "DOM.setAttributeValue",
        "DOM.removeNode",
        "Page.navigate",
        "DOM.getDocumentExtra",
    ):
        with pytest.raises(probe.MethodNotAllowed):
            inspector.request(method, {"expression": "1"})
    assert connection.calls == []

    inspector.request("DOM.getDocument", {"depth": 0})
    assert connection.calls == [("DOM.getDocument", {"depth": 0})]


def test_transport_allow_list_is_independent_of_the_inspector():
    connection = probe.CdpConnection(None)
    with pytest.raises(probe.MethodNotAllowed):
        connection.build_message("Runtime.evaluate", {"expression": "1"})
    message = connection.build_message("DOM.getDocument", {"depth": 0})
    assert message["method"] == "DOM.getDocument"


# ------------------------------------------------------------------------------------------ loopback
@pytest.mark.parametrize(
    "host", ["10.0.0.5", "192.168.1.5", "example.com", "127.0.0.1.evil.test", "localhost.evil.test", ""]
)
def test_non_loopback_host_is_refused(host):
    with pytest.raises(probe.SecurityError):
        probe.validate_host(host)
    with pytest.raises(probe.SecurityError):
        probe.fetch_targets(host, 9222, timeout=0.1)


@pytest.mark.parametrize(
    "url",
    [
        "ws://10.0.0.5:9222/devtools/page/x",
        "ws://192.168.1.5:9222/devtools/page/x",
        "ws://example.com/devtools/page/x",
        "ws://user:pass@127.0.0.1:9222/devtools/page/x",
        "wss://127.0.0.1:9222/devtools/page/x",
        "ws://127.0.0.1:9222/devtools/page/x#fragment",
        "ws://127.0.0.1:99999/devtools/page/x",
        "ws://127.0.0.1:0/devtools/page/x",
    ],
)
def test_non_loopback_or_unsafe_websocket_url_is_refused(url):
    with pytest.raises(probe.SecurityError):
        probe.validate_websocket_url(url)


def test_loopback_websocket_url_is_accepted():
    parts = probe.validate_websocket_url("ws://127.0.0.1:9222/devtools/page/x")
    assert parts.hostname == "127.0.0.1" and parts.port == 9222


# ------------------------------------------------------------------------------------------ framing
def test_oversize_message_is_refused():
    left, right = socket.socketpair()
    try:
        websocket = probe.WebSocket(left, max_message=32)
        right.sendall(_frame_bytes(0x1, b"x" * 64))
        with pytest.raises(probe.ProtocolError):
            websocket.recv_text()
        with pytest.raises(probe.ProtocolError):
            websocket.send_text("y" * 64)
    finally:
        left.close()
        right.close()


def test_server_close_is_reported():
    left, right = socket.socketpair()
    try:
        websocket = probe.WebSocket(left, timeout=5.0)
        right.close()
        with pytest.raises(probe.ConnectionClosed):
            websocket.recv_text()
    finally:
        left.close()


def test_close_frame_is_reported_and_answered():
    left, right = socket.socketpair()
    right.settimeout(5.0)
    try:
        websocket = probe.WebSocket(left, timeout=5.0)
        right.sendall(_frame_bytes(0x8, struct.pack(">H", 1001) + b"going away"))
        with pytest.raises(probe.ConnectionClosed) as error:
            websocket.recv_text()
        assert "1001" in str(error.value)
        opcode, final, payload = _read_client_frame_sock(right)
        assert (opcode, final) == (0x8, True)
    finally:
        left.close()
        right.close()


def test_fragmented_message_reassembled_and_ping_answered():
    left, right = socket.socketpair()
    right.settimeout(5.0)
    try:
        websocket = probe.WebSocket(left, timeout=5.0)
        payload = b'{"id":1,"result":{"ok":true}}'
        right.sendall(_frame_bytes(0x1, payload[:5], final=False))
        right.sendall(_frame_bytes(0x9, b"ping"))
        right.sendall(_frame_bytes(0x0, payload[5:16], final=False))
        right.sendall(_frame_bytes(0x0, payload[16:29], final=False))
        right.sendall(_frame_bytes(0x0, payload[29:], final=True))
        assert websocket.recv_text() == payload.decode("utf-8")
        opcode, final, pong = _read_client_frame_sock(right)
        assert (opcode, final, pong) == (0xA, True, b"ping")
    finally:
        left.close()
        right.close()


# ------------------------------------------------------------------------------------------ bounds
class _FixedConnection:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def call(self, method, params=None):
        self.calls.append(method)
        return self.responses.get(method, {})


def test_untrusted_strings_are_bounded_and_only_allowed_methods_are_sent():
    long_text = "x" * (probe.MAX_STRING * 3)
    connection = _FixedConnection(
        {
            "DOM.getNodeForLocation": {"backendNodeId": 7, "nodeId": 2},
            "DOM.describeNode": {
                "node": {
                    "nodeName": "A",
                    "localName": "a",
                    "nodeType": 1,
                    "backendNodeId": 7,
                    "attributes": ["id", long_text, "class", long_text],
                }
            },
            "DOM.getBoxModel": {
                "model": {"content": [0, 0, 10, 0, 10, 10, 0, 10], "width": 10, "height": 10}
            },
            "Accessibility.getPartialAXTree": {
                "nodes": [
                    {
                        "backendDOMNodeId": 7,
                        "role": {"type": "role", "value": "link"},
                        "name": {"type": "computedString", "value": long_text},
                        "properties": [{"name": "url", "value": {"type": "string", "value": long_text}}],
                    }
                ]
            },
        }
    )
    target = {
        "id": "p",
        "type": "page",
        "title": long_text,
        "url": long_text,
        "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/p",
    }
    result = probe.run_inspection(connection, target, 1, 2)

    limit = probe.MAX_STRING + len("...[truncated]")
    assert len(result["target"]["title"]) == limit
    assert len(result["node"]["attributes"]["id"]) == limit
    assert len(result["node"]["attributes"]["class"]) == limit
    assert len(result["accessibility"]["name"]) == limit
    assert len(result["accessibility"]["properties"][0]["value"]) == limit
    assert set(connection.calls) <= probe.ALLOWED_METHODS
    assert "DOM.getDocument" in connection.calls
    assert "Runtime.evaluate" not in connection.calls


# ---------------------------------------------------------------------------------------- mapping
@pytest.mark.parametrize("dpr", [1.0, 1.25, 1.5, 2.0, 3.0])
def test_layout_mapping_derives_dpr_and_scroll(dpr):
    metrics = _metrics(width=800, height=600, dpr=dpr, scroll_x=12, scroll_y=34)
    mapping = probe.layout_mapping(metrics)
    assert mapping["width"] == 800 and mapping["height"] == 600
    assert mapping["device_pixel_ratio"] == pytest.approx(dpr)
    assert mapping["scroll_x"] == pytest.approx(12)
    assert mapping["scroll_y"] == pytest.approx(34)


@pytest.mark.parametrize(
    "dpr,scroll,expected",
    [
        (1.0, (0, 0), (100, 200)),
        (1.25, (0, 0), (80, 160)),
        (1.5, (10, 20), (100 / 1.5 + 10, 200 / 1.5 + 20)),
        (2.0, (-5, 7), (45, 107)),
        (3.0, (0, 0), (100 / 3, 200 / 3)),
    ],
)
def test_screenshot_to_viewport_uses_dpr_and_scroll(dpr, scroll, expected):
    point = probe.screenshot_to_viewport(100, 200, device_pixel_ratio=dpr,
                                         scroll_x=scroll[0], scroll_y=scroll[1])
    assert point["x"] == pytest.approx(expected[0])
    assert point["y"] == pytest.approx(expected[1])


def test_screenshot_to_viewport_refuses_non_positive_dpr_and_non_finite_values():
    for ratio in (0, -1, float("nan"), float("inf")):
        with pytest.raises(probe.CdpError):
            probe.screenshot_to_viewport(1, 2, device_pixel_ratio=ratio)
    with pytest.raises(probe.CdpError):
        probe.screenshot_to_viewport(float("nan"), 2, device_pixel_ratio=1)


# ---------------------------------------------------------------------------------------- selector
def test_selector_lookup_end_to_end(stub_cdp):
    port = stub_cdp.server_address[1]
    result = probe.query_port(port, "#save", timeout=5.0)
    assert result["selector"] == "#save" and result["found"] is True
    assert result["node"]["nodeName"] == "BUTTON"
    assert result["node"]["attributes"] == {"id": "save", "class": "primary"}
    assert stub_cdp.methods == [
        "DOM.enable", "DOM.getDocument", "DOM.querySelector", "DOM.describeNode", "DOM.disable",
    ]

    missing = probe.query_port(port, "#missing", timeout=5.0)
    assert missing["found"] is False and missing["node"] is None


def test_selector_is_bounded_and_refused_before_sending():
    connection = _RecordingConnection()
    inspector = probe.ElementInspector(connection)
    for selector in ("", "   ", "x" * (probe.MAX_SELECTOR + 1), None):
        with pytest.raises(probe.CdpError):
            inspector.query_selector(selector)
    assert connection.calls == []


# --------------------------------------------------------------------------------------- traversal
def test_iframe_traversal_resolves_the_inner_element(stub_cdp):
    port = stub_cdp.server_address[1]
    result = probe.inspect_port(port, x=60, y=10, timeout=5.0)
    assert result["node"]["nodeName"] == "BUTTON"
    assert result["context"]["frame_id"] == "CHILD-FRAME"
    assert result["context"]["frames"][0]["url"] == "http://127.0.0.1/frame"
    assert stub_cdp.methods[:4] == [
        "DOM.enable", "Accessibility.enable", "DOM.getDocument", "DOM.getNodeForLocation",
    ]


def test_open_shadow_root_is_reported_and_can_be_traversed(stub_cdp):
    port = stub_cdp.server_address[1]
    host_result = probe.inspect_port(port, x=50, y=10, timeout=5.0)
    assert host_result["node"]["nodeName"] == "DIV"
    assert host_result["context"]["shadow_roots"] == [
        {"type": "open", "inspectable": True, "node_name": "#shadow-root"},
    ]
    assert host_result["context"]["closed_shadow_root"] is False

    container = probe.inspect_port(port, x=70, y=10, timeout=5.0)
    assert container["node"]["nodeName"] == "SPAN"


def test_closed_shadow_root_is_reported_as_not_inspectable(stub_cdp):
    port = stub_cdp.server_address[1]
    result = probe.inspect_port(port, x=51, y=10, timeout=5.0)
    assert result["context"]["closed_shadow_root"] is True
    assert result["context"]["shadow_roots"] == [
        {
            "type": "closed",
            "inspectable": False,
            "node_name": "#shadow-root",
            "reason": "closed shadow root is not inspectable",
        },
    ]
    assert result["node"]["nodeName"] == "DIV"


def test_missing_hit_node_is_an_error(stub_cdp):
    port = stub_cdp.server_address[1]
    with pytest.raises(probe.CdpError):
        probe.inspect_port(port, x=99, y=10, timeout=5.0)


def test_read_only_methods_are_allow_listed_and_mutating_methods_are_not():
    assert "DOM.querySelector" in probe.ALLOWED_METHODS
    assert "Page.getLayoutMetrics" in probe.ALLOWED_METHODS
    assert "Page.navigate" not in probe.ALLOWED_METHODS
    for method in ("Runtime.evaluate", "Input.dispatchKeyEvent", "DOM.setAttributeValue",
                   "DOM.removeNode", "Page.captureScreenshot"):
        assert method not in probe.ALLOWED_METHODS
