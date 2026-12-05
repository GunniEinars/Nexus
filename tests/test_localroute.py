"""D61 (U2): local-model workers — route check before dispatch, NEXUS-owned Kilo config with only the local provider
(no cloud fallback), resource guard. Hermetic: a fake Ollama on loopback; stub workers; nothing real is started."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import localroute as lr


def fake_runtime(models):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/tags":
                body = json.dumps({"models": [{"name": m} for m in models]}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_model_ids_and_loopback_only_endpoints():
    assert lr.split_model("ollama/qwen3:4b-instruct-2507-q4_K_M") == ("ollama", "qwen3:4b-instruct-2507-q4_K_M")
    assert lr.split_model("deepseek/deepseek-flash") == (None, "deepseek/deepseek-flash")
    assert lr.base_url("ollama", {}) == "http://127.0.0.1:11434"
    with pytest.raises(ValueError):
        lr.base_url("ollama", {"local_endpoints": {"ollama": "http://192.168.1.20:11434"}})
    with pytest.raises(ValueError):
        lr.base_url("lmstudio", {"local_endpoints": {"lmstudio": "https://api.example.com"}})


def test_gate_passes_cloud_and_a_ready_local_route_and_explains_every_wait():
    ok = lambda prov, cfg: ["qwen3:4b"]  # noqa: E731
    plenty = lambda: 16.0  # noqa: E731
    assert lr.gate("deepseek/deepseek-flash", {}, 5) is None                                   # cloud: untouched
    assert lr.gate("ollama/qwen3:4b", {}, 0, {}, ok, plenty) is None                            # legitimate local
    assert "disabled in this host's policy" in lr.gate(
        "ollama/qwen3:4b", {}, 0, {"resources": {"local_inference": {"allowed": False}}}, ok, plenty)
    assert "limit reached (1/1)" in lr.gate("ollama/qwen3:4b", {}, 1, {}, ok, plenty)
    assert "RAM free" in lr.gate("ollama/qwen3:4b", {}, 0, {}, ok, lambda: 1.5)
    assert "not answering" in lr.gate("ollama/qwen3:4b", {}, 0, {}, lambda p, c: None, plenty)
    assert "does not serve" in lr.gate("ollama/qwen3:8b", {}, 0, {}, ok, plenty)


def test_listed_models_reads_a_loopback_runtime():
    srv = fake_runtime(["qwen3:4b-instruct-2507-q4_K_M", "nomic-embed-text:latest"])
    try:
        cfg = {"local_endpoints": {"ollama": f"http://127.0.0.1:{srv.server_address[1]}"}}
        assert lr.listed_models("ollama", cfg) == ["qwen3:4b-instruct-2507-q4_K_M", "nomic-embed-text:latest"]
    finally:
        srv.shutdown()
        srv.server_close()
    assert lr.listed_models("ollama", {"local_endpoints": {"ollama": "http://127.0.0.1:9"}}, timeout=0.5) is None


def test_kilo_config_enables_only_the_local_provider(tmp_path):
    c = lr.kilo_config("ollama/qwen3:4b-instruct-2507-q4_K_M", {"local_context": 32768})
    assert c["enabled_providers"] == ["ollama"]                                                # no cloud fallback
    p = c["provider"]["ollama"]
    assert p["options"]["baseURL"] == "http://127.0.0.1:11434/v1"
    m = p["models"]["qwen3:4b-instruct-2507-q4_K_M"]
    assert m["tool_call"] is True and m["limit"] == {"context": 32768, "output": 4096}
    path = lr.write_kilo_config(tmp_path, "ollama/qwen3:4b-instruct-2507-q4_K_M", {})
    assert path.parent == tmp_path / "kilo" and json.loads(path.read_text(encoding="utf-8"))["enabled_providers"] == ["ollama"]
    with pytest.raises(ValueError):
        lr.kilo_config("deepseek/deepseek-flash", {})


def test_supervisor_waits_without_a_local_route_then_dispatches_with_the_owned_config(make_env):
    srv = fake_runtime([])                                       # runtime up, model not served yet
    port = srv.server_address[1]
    try:
        e = make_env(runtime={"local_endpoints": {"ollama": f"http://127.0.0.1:{port}"}, "local_min_free_ram_gb": 0})
        e.add(e.task("L1", "done", model="ollama/qwen3:4b"))
        import orch
        orch.tick(orch.config())
        t = e.tasks()["L1"]
        assert t["state"] == "READY" and "does not serve 'qwen3:4b'" in t["local_wait"]       # waits; no fallback
        assert e.events("local_route_wait", "L1")
    finally:
        srv.shutdown()
        srv.server_close()
    srv = fake_runtime(["qwen3:4b"])
    try:
        data = json.loads(orch.CONFIG.read_text(encoding="utf-8")) if orch.CONFIG.exists() else {}
        data["local_endpoints"] = {"ollama": f"http://127.0.0.1:{srv.server_address[1]}"}
        orch.CONFIG.write_text(json.dumps(data), encoding="utf-8")   # the owner's runtime override (state config)
        e.drive(lambda: e.state_of("L1") == "WORKER_DONE")
        t = e.tasks()["L1"]
        assert "local_wait" not in t
        owned = json.loads(open(t["kilo_config"], encoding="utf-8").read())
        assert owned["enabled_providers"] == ["ollama"] and "qwen3:4b" in owned["provider"]["ollama"]["models"]
    finally:
        srv.shutdown()
        srv.server_close()
