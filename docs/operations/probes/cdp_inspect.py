"""Read-only element inspection over the Chrome DevTools Protocol (mission R2, task R2C).

The probe talks to a **loopback** CDP endpoint (a WebView2/Chromium launched by ``native.py --cdp`` or
a qualification probe), reads the targets from ``http://127.0.0.1:<port>/json/list``, opens the page
target's websocket with a small RFC 6455 client built on the standard library, and calls only the
methods in :data:`ALLOWED_METHODS`.  There is no ``Runtime.evaluate``, no ``Input.*``, no
``DOM.set*``/``remove*`` and no ``Page.navigate``: the allow-list is checked before a message is sent.

The same transport is reused by ``visual_regression.py`` for a native WebView2 capture.  That caller
passes its own (still explicit) allow-list through :class:`CdpConnection`; ``Page.navigate`` is only
reachable through a guard that accepts a same-origin hash change.

Usage::

    python cdp_inspect.py --port 9222 --x 640 --y 360
    python cdp_inspect.py --port 9222 --target PAGE_ID --x 640 --y 360 --json
    python cdp_inspect.py --port 9222 --selector "button#save" --json

Exit codes: 0 the element was described, 2 connection/protocol/refusal error.

Design notes
------------
* The port is a **full control channel**: any local process at the same integrity level can attach and
  drive the page.  This module is a diagnostics/qualification tool, not an agent-facing capability,
  and it refuses any host other than ``127.0.0.1``/``localhost`` (a ``localhost`` that resolves
  outside loopback is refused too).
* Untrusted strings from the page (node names, attributes, accessible names, target titles) are
  truncated before they leave the module.
* The websocket client is deliberately small: handshake verification, masked client frames, text
  frames, fragmentation/continuation, ping/pong and close, with an 8 MiB message bound.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import math
import os
import socket
import struct
import sys
import urllib.parse

MAX_MESSAGE_BYTES = 8 * 1024 * 1024
MAX_HTTP_BYTES = 4 * 1024 * 1024
MAX_STRING = 2000
MAX_SELECTOR = 2000
MAX_AX_PROPERTIES = 64
MAX_ATTRIBUTES = 256
MAX_TRAVERSAL_DEPTH = 8
MAX_FRAMES = 16
MAX_SHADOW_ROOTS = 32
MAX_HANDSHAKE_BYTES = 64 * 1024
WEBSOCKET_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})

#: Methods this probe may send.  Everything else is refused before the frame is written.
ALLOWED_METHODS = frozenset(
    {
        "DOM.enable",
        "DOM.disable",
        "DOM.getDocument",
        "DOM.getNodeForLocation",
        "DOM.describeNode",
        "DOM.querySelector",
        "DOM.getBoxModel",
        "Page.getLayoutMetrics",
        "Accessibility.enable",
        "Accessibility.disable",
        "Accessibility.getPartialAXTree",
    }
)


class CdpError(RuntimeError):
    """Base class for probe failures (connection, protocol or a CDP error response)."""


class ProtocolError(CdpError):
    """The endpoint violated the websocket or CDP framing rules."""


class ConnectionClosed(CdpError):
    """The endpoint closed the connection or the websocket."""


class MethodNotAllowed(CdpError):
    """A caller tried to send a method outside :data:`ALLOWED_METHODS`."""


class SecurityError(CdpError):
    """A host or websocket URL is not loopback."""


# --------------------------------------------------------------------------------------------- strings
def _bounded_text(value, limit: int = MAX_STRING) -> str | None:
    """Convert an untrusted value to a bounded string (``None`` stays ``None``)."""
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    if len(value) > limit:
        return value[:limit] + "...[truncated]"
    return value


def _bounded_json(value, limit: int = MAX_STRING) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        text = str(value)
    return _bounded_text(text, limit) or ""


# --------------------------------------------------------------------------------------------- loopback
def _resolves_to_loopback(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    addresses = {info[4][0].split("%", 1)[0] for info in infos}
    if not addresses:
        return False
    try:
        return all(ipaddress.ip_address(address).is_loopback for address in addresses)
    except ValueError:
        return False


def validate_host(host) -> str:
    """Return a normalised loopback host or raise :class:`SecurityError`."""
    if not isinstance(host, str):
        raise SecurityError("CDP host must be a string")
    normalised = host.strip().lower()
    if normalised not in ALLOWED_HOSTS:
        raise SecurityError("CDP host must be 127.0.0.1 or localhost")
    if normalised == "localhost" and not _resolves_to_loopback(normalised):
        raise SecurityError("localhost does not resolve to loopback on this host")
    return normalised


def _validate_port(port) -> int:
    if isinstance(port, bool) or not isinstance(port, int):
        raise CdpError("CDP port must be an integer")
    if not 1 <= port <= 65535:
        raise CdpError("CDP port must be between 1 and 65535")
    return port


def validate_websocket_url(url: str):
    """Validate a CDP websocket URL: ``ws`` scheme, loopback host, no credentials/fragment."""
    if not isinstance(url, str) or not url.strip():
        raise SecurityError("CDP websocket URL is missing")
    if "\r" in url or "\n" in url:
        raise SecurityError("CDP websocket URL contains a line break")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() != "ws":
        raise SecurityError("CDP websocket URL must use the ws scheme")
    if parts.username is not None or parts.password is not None:
        raise SecurityError("CDP websocket URL must not contain credentials")
    if parts.fragment:
        raise SecurityError("CDP websocket URL must not contain a fragment")
    if not parts.hostname:
        raise SecurityError("CDP websocket URL has no host")
    validate_host(parts.hostname)
    try:
        port = parts.port
    except ValueError as exc:
        raise SecurityError("CDP websocket URL has an invalid port") from exc
    if port is not None and not 1 <= port <= 65535:
        raise SecurityError("CDP websocket URL port must be between 1 and 65535")
    return parts


# --------------------------------------------------------------------------------------------- targets
def fetch_targets(host: str = "127.0.0.1", port: int = 9222, *, timeout: float = 10.0) -> list:
    """Read ``/json/list`` from a loopback endpoint (no redirects, no proxies)."""
    host = validate_host(host)
    port = _validate_port(port)
    connection = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("GET", "/json/list", headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise CdpError(f"CDP target list returned HTTP {response.status}")
        body = response.read(MAX_HTTP_BYTES + 1)
        if len(body) > MAX_HTTP_BYTES:
            raise ProtocolError("CDP target list exceeds the size limit")
    except CdpError:
        raise
    except (OSError, http.client.HTTPException) as exc:
        raise CdpError(f"cannot read the CDP target list from {host}:{port}: {exc}") from exc
    finally:
        connection.close()
    try:
        targets = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProtocolError("CDP target list is not valid JSON") from exc
    if not isinstance(targets, list):
        raise ProtocolError("CDP target list is not a JSON array")
    return targets


def pick_target(targets, target_id: str | None = None) -> dict:
    """Pick the requested target id, or the first ``page`` target with a loopback websocket."""
    if not isinstance(targets, list):
        raise CdpError("CDP target list is not a list")
    usable = []
    for target in targets:
        if not isinstance(target, dict):
            continue
        if not isinstance(target.get("id"), str) or not isinstance(target.get("webSocketDebuggerUrl"), str):
            continue
        validate_websocket_url(target["webSocketDebuggerUrl"])
        usable.append(target)
    if target_id is not None:
        for target in usable:
            if target["id"] == target_id:
                return target
        raise CdpError(f"CDP target {target_id!r} was not found")
    for target in usable:
        if target.get("type") == "page":
            return target
    raise CdpError("no page target is available on the CDP endpoint")


def _target_view(target: dict) -> dict:
    return {
        "id": _bounded_text(target.get("id")),
        "type": _bounded_text(target.get("type")),
        "title": _bounded_text(target.get("title")),
        "url": _bounded_text(target.get("url")),
        "websocket": _bounded_text(target.get("webSocketDebuggerUrl")),
    }


# --------------------------------------------------------------------------------------------- websocket
class WebSocket:
    """Minimal RFC 6455 client: masked client frames, text, fragmentation, ping/pong, close."""

    def __init__(self, sock, *, max_message: int = MAX_MESSAGE_BYTES, timeout: float | None = None):
        if not isinstance(max_message, int) or max_message <= 0:
            raise ValueError("max_message must be a positive integer")
        self._sock = sock
        self._buffer = bytearray()
        self.max_message = max_message
        self._fragments: bytearray | None = None
        self._close_sent = False
        self._closed = False
        if timeout is not None:
            self._sock.settimeout(timeout)

    # -- construction -------------------------------------------------------------------------
    @classmethod
    def connect(cls, url: str, *, timeout: float = 10.0, max_message: int = MAX_MESSAGE_BYTES) -> "WebSocket":
        parts = validate_websocket_url(url)
        host = parts.hostname
        port = parts.port if parts.port is not None else 80
        try:
            sock = socket.create_connection((host, port), timeout=timeout)
        except OSError as exc:
            raise CdpError(f"cannot connect to the CDP websocket at {host}:{port}: {exc}") from exc
        websocket = cls(sock, max_message=max_message, timeout=timeout)
        try:
            websocket._handshake(parts)
        except Exception:
            websocket._sock.close()
            raise
        return websocket

    def _handshake(self, parts) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        host_header = parts.hostname if parts.port is None else f"{parts.hostname}:{parts.port}"
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host_header}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        try:
            self._sock.sendall(request.encode("ascii"))
        except OSError as exc:
            raise ConnectionClosed(f"cannot send the websocket handshake: {exc}") from exc
        head = self._read_http_head()
        status_line, headers = _parse_http_head(head)
        parts_line = status_line.split()
        if len(parts_line) < 2 or parts_line[1] != "101":
            raise ProtocolError(f"websocket handshake was refused: {_bounded_text(status_line, 160)}")
        if headers.get("upgrade", "").strip().lower() != "websocket":
            raise ProtocolError("websocket handshake is missing Upgrade: websocket")
        tokens = {token.strip().lower() for token in headers.get("connection", "").split(",")}
        if "upgrade" not in tokens:
            raise ProtocolError("websocket handshake is missing Connection: Upgrade")
        expected = base64.b64encode(
            hashlib.sha1((key + WEBSOCKET_GUID).encode("ascii")).digest()
        ).decode("ascii")
        if not hmac.compare_digest(headers.get("sec-websocket-accept", ""), expected):
            raise ProtocolError("websocket handshake returned a wrong Sec-WebSocket-Accept")
        if "sec-websocket-extensions" in headers:
            raise ProtocolError("websocket handshake negotiated an unsolicited extension")

    def _read_http_head(self) -> bytes:
        while b"\r\n\r\n" not in self._buffer:
            self._fill()
            if len(self._buffer) > MAX_HANDSHAKE_BYTES:
                raise ProtocolError("websocket handshake headers exceed the size limit")
        index = self._buffer.index(b"\r\n\r\n")
        head = bytes(self._buffer[:index])
        del self._buffer[: index + 4]
        return head

    # -- io -----------------------------------------------------------------------------------
    def set_timeout(self, timeout: float | None) -> None:
        self._sock.settimeout(timeout)

    def _fill(self) -> None:
        try:
            chunk = self._sock.recv(65536)
        except TimeoutError as exc:
            raise CdpError("timed out waiting for CDP data") from exc
        except OSError as exc:
            raise ConnectionClosed(f"CDP connection failed: {exc}") from exc
        if not chunk:
            raise ConnectionClosed("CDP endpoint closed the connection")
        self._buffer += chunk

    def _read_exact(self, size: int) -> bytes:
        while len(self._buffer) < size:
            self._fill()
        data = bytes(self._buffer[:size])
        del self._buffer[:size]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        if opcode >= 0x8 and len(payload) > 125:
            raise ProtocolError("websocket control frame is too long")
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length <= 125:
            header.append(0x80 | length)
        elif length <= 0xFFFF:
            header.append(0x80 | 126)
            header += struct.pack(">H", length)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", length)
        mask = os.urandom(4)
        header += mask
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        try:
            self._sock.sendall(bytes(header) + masked)
        except OSError as exc:
            raise ConnectionClosed(f"cannot write to the CDP websocket: {exc}") from exc

    def send_text(self, text: str) -> None:
        if self._closed:
            raise CdpError("websocket is closed")
        payload = text.encode("utf-8")
        if len(payload) > self.max_message:
            raise ProtocolError("outgoing websocket message exceeds the size limit")
        self._send_frame(0x1, payload)

    def _read_frame(self) -> tuple[int, bool, bytes]:
        first = self._read_exact(1)[0]
        second = self._read_exact(1)[0]
        if first & 0x70:
            raise ProtocolError("websocket frame uses reserved bits")
        opcode = first & 0x0F
        final = bool(first & 0x80)
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
            if length >> 63:
                raise ProtocolError("websocket frame length has the reserved high bit")
        if masked:
            raise ProtocolError("server websocket frames must not be masked")
        if opcode >= 0x8:
            if not final or length > 125:
                raise ProtocolError("invalid websocket control frame")
        if length > self.max_message:
            raise ProtocolError("websocket message exceeds the size limit")
        payload = self._read_exact(length) if length else b""
        return opcode, final, payload

    def recv_text(self) -> str:
        while True:
            opcode, final, payload = self._read_frame()
            if opcode == 0x8:
                self._handle_close(payload)
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x1:
                if self._fragments is not None:
                    raise ProtocolError("received a new text frame before the fragmented message ended")
                if final:
                    return self._decode_text(payload)
                self._fragments = bytearray(payload)
                continue
            if opcode == 0x0:
                if self._fragments is None:
                    raise ProtocolError("received a continuation without a first fragment")
                if len(self._fragments) + len(payload) > self.max_message:
                    raise ProtocolError("fragmented websocket message exceeds the size limit")
                self._fragments += payload
                if final:
                    data = bytes(self._fragments)
                    self._fragments = None
                    return self._decode_text(data)
                continue
            if opcode == 0x2:
                raise ProtocolError("binary websocket messages are not supported")
            raise ProtocolError(f"unexpected websocket opcode {opcode}")

    @staticmethod
    def _decode_text(payload: bytes) -> str:
        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError("websocket text frame is not valid UTF-8") from exc

    def _handle_close(self, payload: bytes) -> None:
        code = None
        reason = ""
        if len(payload) >= 2:
            code = struct.unpack(">H", payload[:2])[0]
            reason = payload[2:].decode("utf-8", "replace")[:120]
        if not self._close_sent:
            self._close_sent = True
            try:
                self._send_frame(0x8, payload[:125])
            except (CdpError, OSError):
                pass
        detail = f" (code {code}{': ' + reason if reason else ''})" if code is not None else ""
        raise ConnectionClosed(f"CDP endpoint closed the websocket{detail}")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if not self._close_sent:
            self._close_sent = True
            try:
                self._send_frame(0x8, struct.pack(">H", 1000))
            except (CdpError, OSError):
                pass
        try:
            self._sock.close()
        except OSError:
            pass


def _parse_http_head(head: bytes) -> tuple[str, dict]:
    lines = head.split(b"\r\n")
    status_line = lines[0].decode("iso-8859-1", "replace")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if b":" not in line:
            continue
        name, value = line.split(b":", 1)
        headers[name.decode("ascii", "replace").strip().lower()] = value.decode(
            "iso-8859-1", "replace"
        ).strip()
    return status_line, headers


# --------------------------------------------------------------------------------------------- CDP
def ensure_allowed(method: str, allowed=None) -> None:
    """Raise :class:`MethodNotAllowed` unless ``method`` is in the explicit allow-list.

    ``allowed`` defaults to :data:`ALLOWED_METHODS`.  ``visual_regression`` passes its own set and a
    guard for the one method (``Page.navigate``) whose parameters need a second check.
    """
    methods = ALLOWED_METHODS if allowed is None else allowed
    if not isinstance(method, str) or method not in methods:
        raise MethodNotAllowed(f"CDP method {method!r} is not in the read-only allow-list")


class CdpConnection:
    """JSON-RPC over :class:`WebSocket`, restricted to an explicit method allow-list."""

    def __init__(self, websocket: WebSocket, *, timeout: float | None = None, allowed=None, guard=None):
        self._websocket = websocket
        self._next_id = 1
        self._closed = False
        self._allowed = ALLOWED_METHODS if allowed is None else frozenset(allowed)
        self._guard = guard
        if timeout is not None:
            self._websocket.set_timeout(timeout)

    @classmethod
    def connect(cls, url: str, *, timeout: float = 10.0, max_message: int = MAX_MESSAGE_BYTES,
                allowed=None, guard=None):
        return cls(WebSocket.connect(url, timeout=timeout, max_message=max_message), timeout=timeout,
                   allowed=allowed, guard=guard)

    def build_message(self, method: str, params: dict | None = None, *, request_id: int | None = None) -> dict:
        ensure_allowed(method, self._allowed)
        if params is not None and not isinstance(params, dict):
            raise CdpError("CDP params must be a JSON object")
        if self._guard is not None:
            self._guard(method, params or {})
        return {
            "id": self._next_id if request_id is None else request_id,
            "method": method,
            "params": params or {},
        }

    def call(self, method: str, params: dict | None = None):
        request_id = self._next_id
        self._next_id += 1
        message = self.build_message(method, params, request_id=request_id)
        self._websocket.send_text(json.dumps(message, ensure_ascii=False, separators=(",", ":")))
        while True:
            text = self._websocket.recv_text()
            try:
                reply = json.loads(text)
            except ValueError as exc:
                raise ProtocolError("CDP reply is not valid JSON") from exc
            if not isinstance(reply, dict):
                raise ProtocolError("CDP reply is not a JSON object")
            if reply.get("id") != request_id:
                # Events have no id; a stale response id is ignored rather than mismatched.
                continue
            if "error" in reply:
                error = reply.get("error")
                if isinstance(error, dict):
                    detail = _bounded_text(error.get("message")) or "unknown CDP error"
                    code = error.get("code")
                    raise CdpError(f"{method} failed (code {code}): {detail}")
                raise CdpError(f"{method} failed: {_bounded_text(str(error))}")
            result = reply.get("result", {})
            if isinstance(result, dict):
                return result
            if result is None:
                return {}
            raise ProtocolError("CDP result is not a JSON object")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._websocket.close()


# --------------------------------------------------------------------------------------------- mapping
def _finite(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _viewport_dict(metrics, key: str) -> dict:
    value = metrics.get(key) if isinstance(metrics, dict) else None
    return value if isinstance(value, dict) else {}


def layout_mapping(metrics) -> dict:
    """Derive the CSS viewport size, device-pixel ratio and scroll offset from ``Page.getLayoutMetrics``.

    Chromium reports both device-pixel (``layoutViewport``/``visualViewport``) and CSS-pixel
    (``cssLayoutViewport``/``cssVisualViewport``) metrics.  The device-pixel ratio is the ratio of
    the two layout-viewport widths, which keeps this probe free of ``Runtime.evaluate``.  Older
    builds without the ``css*`` fields fall back to the legacy values and a ratio of 1.0.

    The scroll offset is the CSS page position of the visual viewport (``pageX``/``pageY``), which
    is what a screenshot of a scrolled document needs in order to map back to a page coordinate.
    """
    css_layout = _viewport_dict(metrics, "cssLayoutViewport") or _viewport_dict(metrics, "layoutViewport")
    device_layout = _viewport_dict(metrics, "layoutViewport")
    css_visual = _viewport_dict(metrics, "cssVisualViewport") or _viewport_dict(metrics, "visualViewport")

    width = _finite(css_layout.get("clientWidth"))
    height = _finite(css_layout.get("clientHeight"))
    if width is None or width <= 0 or height is None or height <= 0:
        raise CdpError("Page.getLayoutMetrics returned no usable CSS viewport size")

    ratio = 1.0
    device_width = _finite(device_layout.get("clientWidth"))
    if device_width is not None and device_width > 0:
        candidate = device_width / width
        if math.isfinite(candidate) and candidate > 0:
            ratio = candidate

    scroll_x = _finite(css_visual.get("pageX"))
    scroll_y = _finite(css_visual.get("pageY"))
    return {
        "width": width,
        "height": height,
        "device_pixel_ratio": ratio,
        "scroll_x": scroll_x if scroll_x is not None else 0.0,
        "scroll_y": scroll_y if scroll_y is not None else 0.0,
    }


def screenshot_to_viewport(x_px, y_px, *, device_pixel_ratio, scroll_x=0.0, scroll_y=0.0) -> dict:
    """Pure mapping from a screenshot pixel to a CSS point, using DPR and the scroll offset.

    Screenshot pixels are device pixels, so divide by ``device_pixel_ratio``.  ``scroll_x`` and
    ``scroll_y`` are the CSS page offsets of the capture origin (``cssVisualViewport.pageX/pageY``
    from :func:`layout_mapping`); they are added so the result is a page coordinate.  For a capture
    of the currently visible viewport that will be fed to ``DOM.getNodeForLocation`` (which takes
    viewport-relative CSS coordinates), pass zero for the scroll offsets.
    """
    x_value = _finite(x_px)
    y_value = _finite(y_px)
    scroll_x_value = _finite(scroll_x)
    scroll_y_value = _finite(scroll_y)
    ratio = _finite(device_pixel_ratio)
    if x_value is None:
        raise CdpError("screenshot x must be a finite number")
    if y_value is None:
        raise CdpError("screenshot y must be a finite number")
    if scroll_x_value is None:
        raise CdpError("scroll_x must be a finite number")
    if scroll_y_value is None:
        raise CdpError("scroll_y must be a finite number")
    if ratio is None or ratio <= 0:
        raise CdpError("device_pixel_ratio must be a positive finite number")
    return {"x": x_value / ratio + scroll_x_value, "y": y_value / ratio + scroll_y_value}


# --------------------------------------------------------------------------------------------- inspection
def _node_view(raw, fallback_backend_id, limit: int) -> dict:
    if not isinstance(raw, dict):
        raw = {}
    attributes: dict[str, str] = {}
    flat = raw.get("attributes")
    if isinstance(flat, list):
        pairs = min(len(flat) // 2, MAX_ATTRIBUTES)
        for index in range(pairs):
            name = flat[index * 2]
            value = flat[index * 2 + 1]
            if name in ("id", "class") and isinstance(value, str):
                attributes[name] = _bounded_text(value, limit) or ""
    backend_id = raw.get("backendNodeId")
    if isinstance(backend_id, bool) or not isinstance(backend_id, int):
        backend_id = fallback_backend_id if isinstance(fallback_backend_id, int) else None
    node_type = raw.get("nodeType")
    if isinstance(node_type, bool) or not isinstance(node_type, int):
        node_type = None
    return {
        "nodeName": _bounded_text(raw.get("nodeName"), limit),
        "localName": _bounded_text(raw.get("localName"), limit),
        "nodeType": node_type,
        "backendNodeId": backend_id,
        "attributes": attributes,
    }


def _quad(value) -> list | None:
    if not isinstance(value, (list, tuple)) or len(value) > 64 or not value:
        return None
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
            return None
        numbers.append(item)
    return numbers


def _box_view(model) -> dict | None:
    if not isinstance(model, dict):
        return None
    view: dict = {}
    for key in ("content", "padding", "border", "margin"):
        if key in model:
            quad = _quad(model[key])
            if quad is not None:
                view[key] = quad
    for key in ("width", "height"):
        value = model.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            view[key] = value
    return view or None


def _ax_scalar(value, limit: int):
    if isinstance(value, dict):
        return _ax_scalar(value.get("value"), limit)
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value if not isinstance(value, float) or math.isfinite(value) else None
    if isinstance(value, str):
        return _bounded_text(value, limit)
    return _bounded_json(value, limit)


def _ax_view(result, backend_id, limit: int) -> dict:
    nodes = result.get("nodes") if isinstance(result, dict) else None
    if not isinstance(nodes, list) or not nodes:
        return {"role": None, "name": None, "properties": [], "error": "no AX node returned"}
    chosen = None
    for node in nodes:
        if isinstance(node, dict) and node.get("backendDOMNodeId") == backend_id:
            chosen = node
            break
    if chosen is None:
        for node in nodes:
            if isinstance(node, dict) and not node.get("ignored"):
                chosen = node
                break
    if chosen is None:
        chosen = nodes[0] if isinstance(nodes[0], dict) else {}
    properties = []
    raw_properties = chosen.get("properties")
    if isinstance(raw_properties, list):
        for item in raw_properties[:MAX_AX_PROPERTIES]:
            if not isinstance(item, dict):
                continue
            properties.append(
                {
                    "name": _bounded_text(item.get("name"), limit),
                    "value": _ax_scalar(item.get("value"), limit),
                }
            )
    return {
        "role": _ax_scalar(chosen.get("role"), limit),
        "name": _ax_scalar(chosen.get("name"), limit),
        "description": _ax_scalar(chosen.get("description"), limit),
        "ignored": bool(chosen.get("ignored", False)),
        "properties": properties,
    }


def _node_reference(raw) -> dict | None:
    """Return the strongest node reference (backend id preferred) for a raw DOM node."""
    if not isinstance(raw, dict):
        return None
    backend_id = raw.get("backendNodeId")
    if not isinstance(backend_id, bool) and isinstance(backend_id, int):
        return {"backendNodeId": backend_id}
    node_id = raw.get("nodeId")
    if not isinstance(node_id, bool) and isinstance(node_id, int):
        return {"nodeId": node_id}
    return None


def _first_element_child(raw):
    children = raw.get("children") if isinstance(raw, dict) else None
    if not isinstance(children, list):
        return None
    for child in children:
        if isinstance(child, dict) and child.get("nodeType") == 1:
            return child
    return None


def _shadow_root_view(root) -> dict:
    shadow_type = root.get("shadowRootType")
    inspectable = shadow_type != "closed"
    view = {
        "type": _bounded_text(shadow_type) if isinstance(shadow_type, str) else None,
        "inspectable": inspectable,
        "node_name": _bounded_text(root.get("nodeName")),
    }
    if not inspectable:
        view["reason"] = "closed shadow root is not inspectable"
    return view


def _walk_context(connection, raw_node, reference, context, *, depth: int = 0, seen=None):
    """Collect iframe and shadow-root context for the node returned by the hit test.

    ``DOM.getNodeForLocation`` normally returns the deepest element Chromium exposes.  When it
    returns a container instead (a document or an open shadow root), continue through the first
    element child so the caller still receives an element.  Shadow roots below a hit host are
    described with ``pierce``; a closed root is recorded as not inspectable and is never entered.
    """
    if depth > MAX_TRAVERSAL_DEPTH or not isinstance(raw_node, dict):
        return raw_node, reference
    if seen is None:
        seen = set()

    roots = raw_node.get("shadowRoots")
    if isinstance(roots, list):
        for root in roots[:MAX_SHADOW_ROOTS]:
            if not isinstance(root, dict):
                continue
            if len(context["shadow_roots"]) < MAX_SHADOW_ROOTS:
                context["shadow_roots"].append(_shadow_root_view(root))
            if root.get("shadowRootType") == "closed":
                context["closed_shadow_root"] = True

    if raw_node.get("nodeType") == 9 and raw_node.get("documentURL") is not None:
        if len(context["frames"]) < MAX_FRAMES:
            context["frames"].append(
                {
                    "url": _bounded_text(raw_node.get("documentURL")),
                    "frame_id": _bounded_text(raw_node.get("frameId")) or context.get("frame_id"),
                    "node_name": _bounded_text(raw_node.get("nodeName")),
                }
            )
    content = raw_node.get("contentDocument")
    if isinstance(content, dict) and content:
        if len(context["frames"]) < MAX_FRAMES:
            context["frames"].append(
                {
                    "url": _bounded_text(content.get("documentURL")),
                    "frame_id": _bounded_text(content.get("frameId")),
                    "node_name": _bounded_text(content.get("nodeName")),
                }
            )

    container = raw_node.get("nodeType") in (9, 11) or raw_node.get("shadowRootType") in ("open", "closed")
    if not container or raw_node.get("shadowRootType") == "closed":
        return raw_node, reference
    child = _first_element_child(raw_node)
    if child is None:
        return raw_node, reference
    child_reference = _node_reference(child) or reference
    key = tuple(sorted(child_reference.items()))
    if key in seen:
        return raw_node, reference
    seen.add(key)
    return _walk_context(connection, child, child_reference, context, depth=depth + 1, seen=seen)


def _empty_context() -> dict:
    return {"frames": [], "shadow_roots": [], "closed_shadow_root": False}


class ElementInspector:
    """Runs the fixed read-only inspection sequence over an injectable connection."""

    def __init__(self, connection, *, max_string: int = MAX_STRING):
        self.connection = connection
        self.max_string = max_string

    def request(self, method: str, params: dict | None = None):
        """Allow-list check, then send.  Kept public for tests and callers with a fake connection."""
        ensure_allowed(method)
        return self.connection.call(method, params)

    def _quiet(self, method: str) -> None:
        try:
            self.request(method)
        except CdpError:
            pass

    def query_selector(self, selector: str) -> dict:
        """Look up one element by CSS selector with the read-only DOM methods.

        ``DOM.querySelector`` is read-only and runs against the document returned by
        ``DOM.getDocument``; a miss (nodeId 0) is reported rather than raised.  Selectors are
        bounded, and an empty selector is refused before anything is sent.
        """
        if not isinstance(selector, str):
            raise CdpError("CSS selector must be a string")
        selector = selector.strip()
        if not selector:
            raise CdpError("CSS selector must not be empty")
        if len(selector) > MAX_SELECTOR:
            raise CdpError("CSS selector exceeds the size limit")
        self.request("DOM.enable")
        try:
            document = self.request("DOM.getDocument", {"depth": 0})
            root = document.get("root") if isinstance(document, dict) else None
            root_id = root.get("nodeId") if isinstance(root, dict) else None
            if isinstance(root_id, bool) or not isinstance(root_id, int):
                raise ProtocolError("DOM.getDocument returned no root node id")
            match = self.request("DOM.querySelector", {"nodeId": root_id, "selector": selector})
            matched_id = match.get("nodeId") if isinstance(match, dict) else None
            if isinstance(matched_id, bool) or not isinstance(matched_id, int):
                matched_id = 0
            if matched_id == 0:
                return {"selector": selector, "found": False, "node": None}
            described = self.request("DOM.describeNode", {"nodeId": matched_id, "depth": 0})
            raw_node = described.get("node") if isinstance(described, dict) else None
            return {
                "selector": selector,
                "found": True,
                "node": _node_view(raw_node, matched_id, self.max_string),
            }
        finally:
            self._quiet("DOM.disable")

    def inspect(self, x: float, y: float) -> dict:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise CdpError("point x must be a finite number")
        if isinstance(y, bool) or not isinstance(y, (int, float)) or not math.isfinite(y):
            raise CdpError("point y must be a finite number")
        self.request("DOM.enable")
        accessibility_enabled = False
        try:
            self.request("Accessibility.enable")
            accessibility_enabled = True
            # Establish the document before resolving a point; node ids belong to this document.
            self.request("DOM.getDocument", {"depth": 0})
            location = self.request(
                "DOM.getNodeForLocation", {"x": x, "y": y, "includeUserAgentShadowDOM": False}
            )
            if not isinstance(location, dict):
                raise ProtocolError("DOM.getNodeForLocation returned no object")
            backend_id = location.get("backendNodeId")
            node_id = location.get("nodeId")
            if isinstance(backend_id, bool) or not isinstance(backend_id, int):
                backend_id = None
            if isinstance(node_id, bool) or not isinstance(node_id, int):
                node_id = None
            if backend_id is None and node_id is None:
                raise CdpError("DOM.getNodeForLocation returned no node")
            reference = (
                {"backendNodeId": backend_id} if backend_id is not None else {"nodeId": node_id}
            )
            described = self.request("DOM.describeNode", {**reference, "depth": 1, "pierce": True})
            raw_node = described.get("node") if isinstance(described, dict) else None
            context = _empty_context()
            context["frame_id"] = _bounded_text(location.get("frameId"))
            raw_node, reference = _walk_context(self.connection, raw_node, reference, context)
            node = _node_view(raw_node, backend_id, self.max_string)
            try:
                box_result = self.request("DOM.getBoxModel", dict(reference))
                box = _box_view(box_result.get("model"))
            except CdpError as exc:
                box = None
                box_error = _bounded_text(str(exc), self.max_string)
            else:
                box_error = None
            try:
                ax_result = self.request(
                    "Accessibility.getPartialAXTree", {**reference, "fetchRelatives": True}
                )
                accessibility = _ax_view(ax_result, node["backendNodeId"], self.max_string)
            except CdpError as exc:
                accessibility = {
                    "role": None,
                    "name": None,
                    "properties": [],
                    "error": _bounded_text(str(exc), self.max_string),
                }
            result = {
                "node": node,
                "box_model": box,
                "accessibility": accessibility,
                "context": context,
            }
            if box_error is not None:
                result["box_error"] = box_error
            return result
        finally:
            if accessibility_enabled:
                self._quiet("Accessibility.disable")
            self._quiet("DOM.disable")


def run_inspection(connection, target: dict, x: float, y: float, *, max_string: int = MAX_STRING) -> dict:
    """Inspect a point over an already-connected client (the injectable test entry point)."""
    if not isinstance(target, dict):
        raise CdpError("CDP target must be an object")
    websocket_url = target.get("webSocketDebuggerUrl")
    if websocket_url is not None:
        validate_websocket_url(websocket_url)
    facts = ElementInspector(connection, max_string=max_string).inspect(x, y)
    return {
        "target": _target_view(target),
        "point": {"x": x, "y": y},
        "node": facts["node"],
        "box_model": facts["box_model"],
        "accessibility": facts["accessibility"],
        "context": facts["context"],
        **({"box_error": facts["box_error"]} if "box_error" in facts else {}),
    }


def run_query(connection, target: dict, selector: str, *, max_string: int = MAX_STRING) -> dict:
    """Look up one element by CSS selector over an already-connected client."""
    if not isinstance(target, dict):
        raise CdpError("CDP target must be an object")
    websocket_url = target.get("webSocketDebuggerUrl")
    if websocket_url is not None:
        validate_websocket_url(websocket_url)
    facts = ElementInspector(connection, max_string=max_string).query_selector(selector)
    return {"target": _target_view(target), **facts}


def inspect_port(
    port: int,
    *,
    x: float,
    y: float,
    target_id: str | None = None,
    host: str = "127.0.0.1",
    timeout: float = 10.0,
    max_message: int = MAX_MESSAGE_BYTES,
) -> dict:
    """List targets, connect to the page target's websocket and inspect the point.

    ``host`` and the target websocket URL must be loopback; the CLI always uses 127.0.0.1.
    """
    validate_host(host)
    _validate_port(port)
    targets = fetch_targets(host, port, timeout=timeout)
    target = pick_target(targets, target_id)
    websocket = WebSocket.connect(
        target["webSocketDebuggerUrl"], timeout=timeout, max_message=max_message
    )
    connection = CdpConnection(websocket, timeout=timeout)
    try:
        return run_inspection(connection, target, x, y)
    finally:
        connection.close()


def query_port(
    port: int,
    selector: str,
    *,
    target_id: str | None = None,
    host: str = "127.0.0.1",
    timeout: float = 10.0,
    max_message: int = MAX_MESSAGE_BYTES,
) -> dict:
    """List targets, connect to the page target's websocket and look up one CSS selector."""
    validate_host(host)
    _validate_port(port)
    targets = fetch_targets(host, port, timeout=timeout)
    target = pick_target(targets, target_id)
    websocket = WebSocket.connect(
        target["webSocketDebuggerUrl"], timeout=timeout, max_message=max_message
    )
    connection = CdpConnection(websocket, timeout=timeout)
    try:
        return run_query(connection, target, selector)
    finally:
        connection.close()


# --------------------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only CDP element inspection for a loopback WebView2/Chromium target."
    )
    parser.add_argument("--port", type=int, required=True, help="loopback CDP port (e.g. 9222)")
    parser.add_argument("--target", help="page target id (default: first page target)")
    parser.add_argument("--x", type=float, help="CSS pixel x in the main frame viewport")
    parser.add_argument("--y", type=float, help="CSS pixel y in the main frame viewport")
    parser.add_argument("--selector", help="CSS selector to look up instead of a point")
    parser.add_argument("--json", action="store_true", help="emit compact single-line JSON")
    parser.add_argument("--timeout", type=float, default=10.0, help="connection/read timeout in seconds")
    args = parser.parse_args(argv)
    if args.selector is not None:
        if args.x is not None or args.y is not None:
            parser.error("--selector cannot be combined with --x/--y")
        action = lambda: query_port(  # noqa: E731
            args.port, args.selector, target_id=args.target, timeout=args.timeout
        )
    else:
        if args.x is None or args.y is None:
            parser.error("inspection needs --x and --y (or --selector)")
        action = lambda: inspect_port(  # noqa: E731
            args.port, x=args.x, y=args.y, target_id=args.target, timeout=args.timeout
        )
    try:
        result = action()
    except CdpError as exc:
        print(
            json.dumps(
                {"error": _bounded_text(str(exc)) or "CDP inspection failed"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
