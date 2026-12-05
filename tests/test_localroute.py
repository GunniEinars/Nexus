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


def test_lmstudio_model_must_be_loaded_unless_the_owner_allows_loading():
    """D64 (INK): never cold-load a large model behind the owner's back; the legitimate path passes."""
    on_disk = lambda prov, cfg: ["thinkingmachines/inkling-2-mini"]  # noqa: E731
    plenty = lambda: 32.0  # noqa: E731
    m = "lmstudio/thinkingmachines/inkling-2-mini"
    assert "not loaded" in lr.gate(m, {}, 0, {}, on_disk, plenty, loaded=lambda p, c: [])
    assert lr.gate(m, {}, 0, {}, on_disk, plenty, loaded=lambda p, c: ["thinkingmachines/inkling-2-mini"]) is None
    assert lr.gate(m, {"local_allow_load": True}, 0, {}, on_disk, plenty, loaded=lambda p, c: []) is None


def test_local_model_discovery_reads_runtimes_without_a_hardcoded_list(tmp_path):
    """D64: LM Studio via `lms ls/ps --json`; Ollama from manifests on disk; embeddings excluded; per-host qualification."""
    import localmodels as lm
    fake = {("ls",): [{"type": "llm", "modelKey": "pub/model-a", "displayName": "Model A", "paramsString": "7B",
                       "architecture": "x", "quantization": {"name": "Q4_K_M"}, "sizeBytes": 4 * 2**30,
                       "vision": False, "trainedForToolUse": True, "maxContextLength": 131072},
                      {"type": "embedding", "modelKey": "emb"}],
            ("ps",): [{"modelKey": "pub/model-a"}]}
    rows = lm.lmstudio("lms.exe", run=lambda argv: fake[(argv[1],)])
    assert [r["worker_model"] for r in rows] == ["lmstudio/pub/model-a"] and rows[0]["loaded"] and rows[0]["tool_use"]
    root = tmp_path / "ollama"
    (root / "manifests" / "registry.ollama.ai" / "library" / "coder").mkdir(parents=True)
    (root / "blobs").mkdir()
    (root / "blobs" / "sha256-cfg").write_text(json.dumps({"model_family": "qwen3", "model_type": "4.0B",
                                                            "file_type": "Q4_K_M"}), encoding="utf-8")
    (root / "blobs" / "sha256-tpl").write_text("{{ if .Tools }}tools{{ end }}", encoding="utf-8")
    (root / "manifests" / "registry.ollama.ai" / "library" / "coder" / "latest").write_text(json.dumps({
        "config": {"digest": "sha256:cfg"},
        "layers": [{"mediaType": "application/vnd.ollama.image.model", "size": 2 * 2**30},
                   {"mediaType": "application/vnd.ollama.image.template", "digest": "sha256:tpl"}]}), encoding="utf-8")
    o = lm.ollama_from_disk(root)
    assert [(r["worker_model"], r["tool_use"], r["quantization"]) for r in o] == [("ollama/coder:latest", True, "Q4_K_M")]
    assert lm.memory_estimate_gb(4 * 2**30) > 4
    lm.record_qualification(tmp_path, "ollama/coder:latest", "not_qualified", "EVIDENCE x", {"duration_s": 1})
    assert lm.qualifications(tmp_path)["ollama/coder:latest"]["status"] == "not_qualified"
    with pytest.raises(ValueError):
        lm.record_qualification(tmp_path, "m", "great", "", {})


def test_d65_local_timeout_host_concurrency_and_model_states(tmp_path):
    """D65 (LAI): the Kilo request timeout for local runtimes is long and owner-tunable (root cause of the Qwen3 4B
    run); the local concurrency cap is a host policy when set; resource limits are not failures; a qualification for
    one quantization does not carry over to another."""
    import localmodels as lm
    assert lr.kilo_config("ollama/m", {})["provider"]["ollama"]["options"]["timeout"] == 3_600_000
    assert lr.kilo_config("llamacpp/m.gguf", {"local_request_timeout_ms": 900_000})["provider"]["llamacpp"]["options"]["timeout"] == 900_000
    ok = lambda prov, cfg: ["m"]  # noqa: E731
    plenty = lambda: 64.0  # noqa: E731
    strong_host = {"resources": {"local_inference": {"allowed": True, "max_concurrent": 4}}}
    assert lr.gate("ollama/m", {}, 3, strong_host, ok, plenty) is None                    # a capable host runs 4
    assert "limit reached (1/1)" in lr.gate("ollama/m", {}, 1, {}, ok, plenty)            # unconfigured host: 1
    m = {"loaded": False, "tool_use": True, "fits_now": True, "qualification": {"status": "resource_constrained"}}
    assert lm.model_states(m) == ["installed", "tool_compatible", "resource_constrained", "untested_resource_limited"]
    assert "qualification_failed" in lm.model_states({**m, "qualification": {"status": "failed"}})
    assert "qualified" in lm.model_states({**m, "qualification": {"status": "qualified"}})
    lm.record_qualification(tmp_path, "ollama/x", "qualified", "e", {}, {"quantization": "Q8_0"})
    assert lm.qualifications(tmp_path)["ollama/x"]["context"]["quantization"] == "Q8_0"


def test_d68_lean_agent_keeps_the_owner_denies_and_allows_the_legitimate_path():
    """D68: the lean local agent denies every tool by default, allows the coding tools, and its bash rules repeat the
    owner's global denies (Kilo: per-agent rules come last and the last match wins). Legitimate commands still run."""
    from fnmatch import fnmatchcase
    assert "agent" not in lr.kilo_config("ollama/m", {})                         # D69: opt-in, off by default
    c = lr.kilo_config("lmstudio/qwen/qwen3.5-4b", {"local_discover_ports": False, "local_lean_agent": True})
    assert c["default_agent"] == lr.LEAN_AGENT
    perm = c["agent"][lr.LEAN_AGENT]["permission"]
    assert perm["*"] == "deny" and all(perm[t] == "allow" for t in ("read", "edit", "glob", "grep", "list"))

    def bash(cmd):  # last matching rule wins, as Kilo resolves them (wildcard approximation)
        verdict = None
        for pattern, action in perm["bash"].items():
            if fnmatchcase(cmd, pattern):
                verdict = action
        return verdict
    assert bash("python -m pytest -q") == "allow" and bash("git commit -m fix") == "allow"   # legitimate path
    for bad in ("winget install foo", "msiexec /i x.msi", "Start-Process pwsh -Verb RunAs", "npm install -g x"):
        assert bash(bad) == "deny", bad
