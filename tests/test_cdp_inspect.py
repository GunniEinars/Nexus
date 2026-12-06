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
def _stub_result(method: str) -> dict:
    if method == "DOM.getDocument":
        return {"root": {"nodeId": 1, "backendNodeId": 1, "nodeName": "#document", "nodeType": 9}}
    if method == "DOM.getNodeForLocation":
        return {"backendNodeId": 42, "nodeId": 4, "frameId": "STUB-FRAME"}
    if method == "DOM.describeNode":
        return {
            "node": {
                "nodeId": 4,
                "backendNodeId": 42,
                "nodeName": "DIV",
                "localName": "div",
                "nodeType": 1,
                "attributes": ["id", "save", "class", "btn primary", "data-other", "not exposed"],
            }
        }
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
            self.server.methods.append(message["method"])
            if message["method"] not in probe.ALLOWED_METHODS:
                response = {
                    "id": message["id"],
                    "error": {"code": -32601, "message": "method not in the read-only allow-list"},
                }
            else:
                response = {"id": message["id"], "result": _stub_result(message["method"])}
            self.wfile.write(_frame_bytes(0x1, json.dumps(response).encode("utf-8")))
            self.wfile.flush()


@pytest.fixture
def stub_cdp():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    server.daemon_threads = True
    server.methods = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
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
