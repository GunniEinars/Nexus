"""D183: the owner's images reach the principal (and only the principal) through the desktop: upload (PNG/JPEG, size
and signature checked), owner_message attachment ids (validated), and image blocks in the principal's user message."""
import base64
import json
import struct
import zlib

import pytest

import commands
import orch
from test_api import get, post, served  # noqa: F401 - fixture


def png_bytes():
    raw = b"\x00\xff\x00\x00" * 4
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 4, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def upload(srv, body):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    data = json.dumps(body).encode()
    c.request("POST", "/v1/projects/proj/attachments", body=data,
              headers={"Authorization": "Bearer tok-123", "Content-Type": "application/json", "Host": "127.0.0.1"})
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def test_a_png_upload_is_stored_and_a_non_image_is_refused(served):  # noqa: F811
    srv, _, state = served
    code, out = upload(srv, {"media_type": "image/png", "data_b64": base64.b64encode(png_bytes()).decode()})
    assert code == 200 and out["id"].endswith(".png") and (state / "attachments" / out["id"]).is_file()
    code, out = upload(srv, {"media_type": "image/png", "data_b64": base64.b64encode(b"not an image").decode()})
    assert code == 400 and "PNG or JPEG" in out["error"]


def test_owner_message_attachment_ids_are_validated():
    ok = "0" * 32 + ".png"
    assert not commands.validate("owner_message", {"text": "see this", "attachments": [ok]})
    assert commands.validate("owner_message", {"text": "x", "attachments": ["../secret.png"]})
    assert commands.validate("owner_message", {"text": "x", "attachments": [ok] * 5})


def test_the_principal_gets_the_owners_image_with_the_text_and_nothing_else(make_env, tmp_path):
    make_env()
    d = orch.STATE / "attachments"
    d.mkdir(parents=True, exist_ok=True)
    img = d / ("a" * 32 + ".png")
    img.write_bytes(png_bytes())
    outside = tmp_path / ("b" * 32 + ".png")
    outside.write_bytes(png_bytes())
    content = orch.principal_content("look at the screenshot", [str(img), str(outside)])
    assert content[0] == {"type": "text", "text": "look at the screenshot"}
    assert len(content) == 2 and content[1]["type"] == "image" and content[1]["source"]["media_type"] == "image/png"
    assert orch.principal_content("text only", []) == "text only"                    # D26: unchanged without images
    mid = orch.deliver_owner_text("see this", "message", "c1", attachments=[img.name, "../x.png"])
    ev = [e for e in orch.pending_events() if e.get("message_id") == mid][0]
    assert ev["attachments"] == [img.name]
    base = tmp_path / "base.md"
    base.write_text("BASE", encoding="utf-8")
    composed, ids = orch.compose_principal_prompt(base, [ev], tmp_path / "a.jsonl")
    assert json.loads((tmp_path / "a.images.json").read_text(encoding="utf-8")) == [str(img)]
