"""Local inference route for workers (DECISIONS D61; roadmap U2; owner mandates DEC2 §2, HOST).

A worker model `ollama/<model>` or `lmstudio/<model>` runs on this computer through the same Kilo harness, Job Object,
normalizer and cancellation as cloud workers. Rules:

- **No silent cloud fallback.** The worker gets a NEXUS-owned Kilo config (`KILO_CONFIG`, verified 2026-12-05 to be
  honoured by Kilo 7.8.40) that defines only the local provider and sets `enabled_providers` to it.
- **Route check before dispatch.** The local runtime must answer on loopback and list the model; otherwise the task
  waits (READY) with a recorded reason. Nothing is started, pulled or installed by this module.
- **Resource guard.** Local inference must be allowed by the host policy (`host.json`), at most
  `local_max_workers` local runs at once (default 1), and at least `local_min_free_ram_gb` of RAM free.
- **Honesty.** The context window Kilo is told (`limit.context`) is a client-side setting; Ollama's served context
  is decided by the server (`OLLAMA_CONTEXT_LENGTH`, default 4k below 24 GiB VRAM). It is recorded as configured,
  never as confirmed.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

PROVIDERS = {
    "ollama": {"base": "http://127.0.0.1:11434", "openai": "/v1", "list": "/api/tags", "name_key": "name",
               "list_key": "models"},
    "lmstudio": {"base": "http://127.0.0.1:1234", "openai": "/v1", "list": "/v1/models", "name_key": "id",
                 "list_key": "data"},
    # D65: direct llama.cpp (llama-server, OpenAI-compatible). Started by the owner or an owned qualification run.
    "llamacpp": {"base": "http://127.0.0.1:8080", "openai": "/v1", "list": "/v1/models", "name_key": "id",
                 "list_key": "data"},
}


def split_model(model: str) -> tuple[str | None, str]:
    """('ollama', 'qwen3:4b...') for a local model id; (None, model) for anything else."""
    prov, _, name = (model or "").partition("/")
    return (prov, name) if prov in PROVIDERS and name else (None, model)


def is_local(model: str) -> bool:
    return split_model(model)[0] is not None


_LMS_PORT: dict = {}


def lmstudio_port(ttl_s: float = 60.0) -> int | None:
    """The port LM Studio's server actually listens on (`lms server status --json`; the owner may have changed it
    from 1234 — found 2026-12-05: 1235). Cached briefly; None when unknown or not running."""
    import subprocess
    import time
    now = time.time()
    if _LMS_PORT and now - _LMS_PORT["at"] < ttl_s:
        return _LMS_PORT["port"]
    port = None
    try:
        import host
        lms = next((c["path"] for c in host.candidates(host.load_rules(None)["lms"]) if c["auto_select"]), None)
        if lms:
            r = subprocess.run([lms, "server", "status", "--json"], capture_output=True, text=True, timeout=20,
                               creationflags=0x08000000)
            st = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip().startswith("{") else {}
            port = int(st["port"]) if st.get("running") and st.get("port") else None
    except Exception:  # noqa: BLE001 - discovery only
        port = None
    _LMS_PORT.update(port=port, at=now)
    return port


def base_url(provider: str, cfg: dict) -> str:
    """Loopback base URL: the owner's override, else (LM Studio) the discovered port, else the runtime default.
    Always loopback."""
    url = (cfg.get("local_endpoints") or {}).get(provider)
    if not url and provider == "lmstudio" and cfg.get("local_discover_ports", True):
        port = lmstudio_port()
        url = f"http://127.0.0.1:{port}" if port else None
    url = (url or PROVIDERS[provider]["base"]).rstrip("/")
    from urllib.parse import urlsplit
    try:
        u = urlsplit(url)  # D72 (review): parse, never prefix-match ("http://127.0.0.1:1@remote/" must fail)
        port = u.port
    except ValueError:
        u, port = None, None
    if (u is None or u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost", "::1") or u.username
            or u.password or port is None or u.path not in ("", "/") or u.query or u.fragment):
        raise ValueError(f"local endpoint for {provider} must be a loopback http URL, got {url!r}")
    return url


def listed_models(provider: str, cfg: dict, timeout: float = 2.0, opener=urllib.request.urlopen) -> list[str] | None:
    """Model names the runtime serves now, or None when it does not answer."""
    p = PROVIDERS[provider]
    try:
        with opener(base_url(provider, cfg) + p["list"], timeout=timeout) as r:
            data = json.loads(r.read(1_000_000))
    except Exception:  # noqa: BLE001 - not running is a normal, reported state
        return None
    items = data.get(p["list_key"]) if isinstance(data, dict) else None
    return [str(m.get(p["name_key"])) for m in items or [] if isinstance(m, dict) and m.get(p["name_key"])]


def loaded_models(provider: str, cfg: dict, timeout: float = 2.0, opener=urllib.request.urlopen) -> list[str] | None:
    """Models the runtime holds in memory now (LM Studio REST `/api/v0/models` state, Ollama `/api/ps`)."""
    if provider == "llamacpp":
        return listed_models(provider, cfg, timeout, opener)  # a llama-server serves exactly what it has loaded
    path = "/api/v0/models" if provider == "lmstudio" else "/api/ps"
    try:
        with opener(base_url(provider, cfg) + path, timeout=timeout) as r:
            data = json.loads(r.read(1_000_000))
    except Exception:  # noqa: BLE001
        return None
    items = data.get("data") if provider == "lmstudio" else data.get("models")
    if provider == "lmstudio":
        return [str(m.get("id")) for m in items or [] if isinstance(m, dict) and m.get("state") == "loaded"]
    return [str(m.get("name")) for m in items or [] if isinstance(m, dict)]


def free_ram_gb() -> float | None:
    try:
        import host
        return host.hardware().get("ram_available_gb")
    except Exception:  # noqa: BLE001
        return None


def gate(model: str, cfg: dict, running_local: int, host_policy: dict | None = None,
         models=None, ram=None, loaded=None) -> str | None:
    """None when a local worker may start now; otherwise the reason it must wait. Cloud models always pass."""
    prov, name = split_model(model)
    if prov is None:
        return None
    li = ((host_policy or {}).get("resources") or {}).get("local_inference") or {}
    if li.get("allowed") is False:
        return "local inference is disabled in this host's policy (host.json resources.local_inference.allowed)"
    # LAI §5: the cap is a HOST policy (host.json resources.local_inference.max_concurrent) when set, else the
    # project's local_max_workers (default 1: conservative for an unconfigured host, not a product limit).
    host_cap = li.get("max_concurrent")
    cap = int(host_cap) if isinstance(host_cap, int) and host_cap >= 0 else int(cfg.get("local_max_workers", 1))
    if running_local >= cap:
        return f"local worker limit reached ({running_local}/{cap})"
    need = float(cfg.get("local_min_free_ram_gb", 4))
    free = (ram or free_ram_gb)()
    if free is not None and free < need:
        return f"only {free} GB RAM free; local inference needs at least {need} GB (local_min_free_ram_gb)"
    try:
        listed = (models or listed_models)(prov, cfg)
    except ValueError as exc:
        return str(exc)
    if listed is None:
        return f"{prov} is not answering on {base_url(prov, cfg)}; start it (NEXUS does not start it, and never falls back to a cloud model)"
    if name not in listed:
        return f"{prov} does not serve {name!r} (listed: {', '.join(listed[:8]) or 'none'})"
    if prov == "lmstudio" and not cfg.get("local_allow_load"):
        # LM Studio loads a requested model on demand ("JIT"); a cold load of a large model behind the owner's back
        # could evict or starve a model they are using (INK: never interrupt the owner's Bionic use). Require it
        # loaded already, unless the owner allows NEXUS to load models (local_allow_load).
        held = (loaded or loaded_models)(prov, cfg)
        if held is not None and name not in held:
            return (f"lmstudio has {name!r} on disk but not loaded; load it in LM Studio (or allow NEXUS to load models: "
                    "local_allow_load) — NEXUS never cold-loads a model on its own")
    return None


LEAN_AGENT = "nexus-worker"
LEAN_PROMPT = """You are a NEXUS implementation worker running on a local model. Work only inside the task's
repository. Use the read, glob, grep and list tools to investigate, edit/write to change files, and bash to run
commands such as the project's tests. Keep changes minimal and correct, run the tests until they pass, commit with
git, and finish exactly as the task message instructs (its done-file protocol). Windows: prefer PowerShell-compatible
commands. Never install software or change system settings."""
# Bash denies repeated in object form: per-agent rules come after the global ones and the last match wins, so a plain
# "bash": "allow" would silently cancel the owner's global denies (docs/research/harnesses/lighter-local-harnesses.md).
LEAN_BASH_DENY = ("winget *", "*winget install*", "choco *", "msiexec*", "*msiexec *", "*-Verb RunAs*",
                  "*-verb runas*", "npm install -g*", "npm i -g*", "*.msi *", "Start-Process * -Verb*",
                  "tailscale*", "*tailscale *", "*tailscale.exe*")  # D133


def lean_agent() -> dict:
    """D68: a small primary agent for CPU-bound local runs — short system prompt, only the tools a coding worker
    needs (read/edit/glob/grep/list/bash), every other tool denied by default (future tools stay out)."""
    return {"description": "NEXUS lean local worker", "mode": "primary", "prompt": LEAN_PROMPT,
            "permission": {"*": "deny", "read": "allow", "edit": "allow", "glob": "allow", "grep": "allow",
                           "list": "allow", "bash": {"*": "allow", **{p: "deny" for p in LEAN_BASH_DENY}},
                           "external_directory": "allow", "doom_loop": "allow"}}


def kilo_config(model: str, cfg: dict) -> dict:
    """The NEXUS-owned Kilo config for one local model: only that provider is enabled (no cloud fallback)."""
    prov, name = split_model(model)
    if prov is None:
        raise ValueError(f"{model!r} is not a local model")
    ctx = int(cfg.get("local_context", 32768))
    lean = {"default_agent": LEAN_AGENT, "agent": {LEAN_AGENT: lean_agent()}} if cfg.get("local_lean_agent", False) else {}
    import path_boundary  # D114: the filesystem boundary plugin
    return path_boundary.with_boundary({
        "$schema": "https://app.kilo.ai/config.json",
        **lean,
        "experimental": {"continue_loop_on_deny": False, "openTelemetry": False},  # D163
        "web_search": False,
        "enabled_providers": [prov],
        "provider": {prov: {
            "npm": "@ai-sdk/openai-compatible",
            "name": f"NEXUS local ({prov})",
            # D65 (LAI §8 root cause): Kilo's default request timeout (5 min) cut every CPU prefill of its ~21k-token
            # first prompt; verified that options.timeout is honoured. Local inference gets a long, owner-tunable one.
            "options": {"baseURL": base_url(prov, cfg) + PROVIDERS[prov]["openai"],
                        "timeout": int(cfg.get("local_request_timeout_ms", 3_600_000))},
            "models": {name: {"name": name, "tool_call": True,
                              "limit": {"context": ctx, "output": int(cfg.get("local_max_output", 4096))}}},
        }},
    })


def write_kilo_config(state: Path, model: str, cfg: dict) -> Path:
    """Write <state>/kilo/<provider>-<hash>.json and return its path (given to the worker as KILO_CONFIG)."""
    import hashlib
    data = kilo_config(model, cfg)
    raw = json.dumps(data, indent=2)
    p = state / "kilo" / f"{split_model(model)[0]}-{hashlib.sha256(raw.encode()).hexdigest()[:10]}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        tmp = p.with_suffix(".tmp")
        tmp.write_text(raw, encoding="utf-8")
        os.replace(tmp, p)
    return p
