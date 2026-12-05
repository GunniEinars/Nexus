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
}


def split_model(model: str) -> tuple[str | None, str]:
    """('ollama', 'qwen3:4b...') for a local model id; (None, model) for anything else."""
    prov, _, name = (model or "").partition("/")
    return (prov, name) if prov in PROVIDERS and name else (None, model)


def is_local(model: str) -> bool:
    return split_model(model)[0] is not None


def base_url(provider: str, cfg: dict) -> str:
    """Loopback base URL; a configured override must stay on loopback."""
    url = ((cfg.get("local_endpoints") or {}).get(provider) or PROVIDERS[provider]["base"]).rstrip("/")
    if not url.startswith(("http://127.0.0.1:", "http://localhost:", "http://[::1]:")):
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


def free_ram_gb() -> float | None:
    try:
        import host
        return host.hardware().get("ram_available_gb")
    except Exception:  # noqa: BLE001
        return None


def gate(model: str, cfg: dict, running_local: int, host_policy: dict | None = None,
         models=None, ram=None) -> str | None:
    """None when a local worker may start now; otherwise the reason it must wait. Cloud models always pass."""
    prov, name = split_model(model)
    if prov is None:
        return None
    li = ((host_policy or {}).get("resources") or {}).get("local_inference") or {}
    if li.get("allowed") is False:
        return "local inference is disabled in this host's policy (host.json resources.local_inference.allowed)"
    cap = int(cfg.get("local_max_workers", 1))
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
    return None


def kilo_config(model: str, cfg: dict) -> dict:
    """The NEXUS-owned Kilo config for one local model: only that provider is enabled (no cloud fallback)."""
    prov, name = split_model(model)
    if prov is None:
        raise ValueError(f"{model!r} is not a local model")
    ctx = int(cfg.get("local_context", 32768))
    return {
        "$schema": "https://app.kilo.ai/config.json",
        "enabled_providers": [prov],
        "provider": {prov: {
            "npm": "@ai-sdk/openai-compatible",
            "name": f"NEXUS local ({prov})",
            "options": {"baseURL": base_url(prov, cfg) + PROVIDERS[prov]["openai"]},
            "models": {name: {"name": name, "tool_call": True,
                              "limit": {"context": ctx, "output": int(cfg.get("local_max_output", 4096))}}},
        }},
    }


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
