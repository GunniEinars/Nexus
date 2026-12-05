"""Dynamic discovery of locally available models (DECISIONS D64; owner mandate INK).

No model list is hardcoded: every runtime is asked what it has on THIS computer.

- **LM Studio:** `lms ls --json` (models on disk, with architecture, parameters, quantization, vision, tool-use training
  and maximum context) and `lms ps --json` (what is loaded now). Read-only CLI calls; nothing is loaded or unloaded.
- **Ollama:** the HTTP API when the server runs (`/api/tags`, `/api/ps`); otherwise the manifests on disk
  (`~/.ollama/models` or `OLLAMA_MODELS`), parsed read-only: model layer size, config blob (family, parameter size,
  quantization) and the chat template (a `.Tools` section means it can tool-call).
- **Future runtimes** add one discoverer function returning the same record shape.

Each record carries a memory estimate and whether it fits in the RAM free *now*. Fitting is not qualification:
qualification is recorded separately per host (`<data root>/models/qualifications.json`) from controlled runs.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# LAI §6: a resource limit is not a failure. not_qualified is kept for older records (treated as "failed").
# "candidate": demonstrated in a controlled run but not every qualification step passed (LQC, D69).
QUAL_STATES = ("qualified", "candidate", "failed", "resource_constrained", "untested", "not_qualified")


def _run_json(argv: list[str], timeout: float = 30):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    try:
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None
    except ValueError:
        return None


def memory_estimate_gb(size_bytes: int | None, context: int = 32768) -> float | None:
    """Weights + a conservative allowance for the KV cache and runtime buffers at `context` tokens. An estimate
    (labelled as such), never a measurement."""
    if not size_bytes:
        return None
    return round(size_bytes / 2**30 * 1.08 + 0.5 + context / 32768 * 2.0, 1)


# ------------------------------------------------------------------------------------------------- LM Studio
def lmstudio(lms_path: str | None, run=_run_json) -> list[dict]:
    if not lms_path:
        return []
    on_disk = run([lms_path, "ls", "--json"]) or []
    loaded = run([lms_path, "ps", "--json"]) or []
    loaded_keys = {str(m.get("modelKey") or m.get("path") or m.get("identifier")) for m in loaded if isinstance(m, dict)}
    out = []
    for m in on_disk:
        if not isinstance(m, dict) or m.get("type") != "llm":
            continue
        key = str(m.get("modelKey"))
        q = m.get("quantization") or {}
        out.append({
            "runtime": "lmstudio", "model": key, "worker_model": f"lmstudio/{key}",
            "display": m.get("displayName") or key, "publisher": m.get("publisher"),
            "params": m.get("paramsString"), "architecture": m.get("architecture"),
            "quantization": q.get("name") if isinstance(q, dict) else q, "format": m.get("format"),
            "size_bytes": m.get("sizeBytes"), "vision": bool(m.get("vision")),
            "tool_use": bool(m.get("trainedForToolUse")), "max_context": m.get("maxContextLength"),
            "variant": m.get("selectedVariant"), "loaded": key in loaded_keys,
            "facts_source": "lms ls --json (LM Studio metadata)",
        })
    return out


# ----------------------------------------------------------------------------------------------------- Ollama
def _ollama_dir() -> Path:
    v = os.environ.get("OLLAMA_MODELS")
    return Path(v) if v else Path.home() / ".ollama" / "models"


def ollama_from_disk(models_dir: Path | None = None) -> list[dict]:
    root = models_dir or _ollama_dir()
    man = root / "manifests"
    out = []
    if not man.is_dir():
        return out
    for f in man.rglob("*"):
        if not f.is_file():
            continue
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rel = f.relative_to(man).parts  # registry / namespace / name / tag
        if len(rel) < 4:
            continue
        ns, name, tag = rel[-3], rel[-2], rel[-1]
        model = (f"{name}:{tag}" if ns == "library" else f"{ns}/{name}:{tag}")
        layers = {l.get("mediaType", "").rsplit(".", 1)[-1]: l for l in m.get("layers", []) if isinstance(l, dict)}
        size = (layers.get("model") or {}).get("size")
        cfg, template = {}, ""
        try:
            d = (m.get("config") or {}).get("digest", "").replace(":", "-")
            cfg = json.loads((root / "blobs" / d).read_text(encoding="utf-8")) if d else {}
        except (OSError, ValueError):
            cfg = {}
        try:
            td = (layers.get("template") or {}).get("digest", "").replace(":", "-")
            template = (root / "blobs" / td).read_text(encoding="utf-8", errors="replace")[:20000] if td else ""
        except OSError:
            template = ""
        family = cfg.get("model_family") or (cfg.get("model_families") or [None])[0]
        if family and re.search(r"bert|embed", str(family), re.I) or re.search(r"embed", model, re.I):
            continue  # embedding models cannot be coding workers
        out.append({
            "runtime": "ollama", "model": model, "worker_model": f"ollama/{model}", "display": model,
            "publisher": ns if ns != "library" else None, "params": cfg.get("model_type"),
            "architecture": family, "quantization": cfg.get("file_type"), "format": cfg.get("model_format"),
            "size_bytes": size, "vision": "projector" in layers or bool(re.search(r"vl\b|vision", model, re.I)),
            "tool_use": ".Tools" in template, "max_context": None, "variant": tag, "loaded": False,
            "facts_source": "Ollama manifest and config on disk (server not queried)",
        })
    return out


def ollama_loaded(base: str = "http://127.0.0.1:11434") -> set[str] | None:
    import urllib.request
    try:
        with urllib.request.urlopen(base + "/api/ps", timeout=1.5) as r:
            return {m.get("name") for m in json.loads(r.read()).get("models", [])}
    except Exception:  # noqa: BLE001 - not running
        return None


# ---------------------------------------------------------------------------------------------- qualification
def qual_file(data_root: Path) -> Path:
    return data_root / "models" / "qualifications.json"


def qualifications(data_root: Path) -> dict:
    p = qual_file(data_root)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (OSError, ValueError):
        return {}


def record_qualification(data_root: Path, worker_model: str, status: str, evidence: str, details: dict,
                         context: dict | None = None) -> dict:
    """Host-specific result of a controlled qualification run (HOST). `context` keys the result (LAI §6): model,
    quantization, runtime, harness + version, execution profile; the host is the file's own data root."""
    if status not in QUAL_STATES:
        raise ValueError(f"status must be one of {QUAL_STATES}")
    q = qualifications(data_root)
    q[worker_model] = {"status": status, "evidence": evidence, "details": details, "context": context or {},
                       "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    p = qual_file(data_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(q, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return q[worker_model]


def model_states(m: dict) -> list[str]:
    """LAI §6 state flags for one discovered model on this host (several can hold at once)."""
    st = ["installed"]
    if m.get("loaded"):
        st.append("loaded")
    if m.get("tool_use"):
        st.append("tool_compatible")
    q = (m.get("qualification") or {}).get("status", "untested")
    if m.get("fits_now") is False or q == "resource_constrained":
        st.append("resource_constrained")
    elif m.get("fits_now"):
        st.append("loadable")
    st.append({"qualified": "qualified", "candidate": "qualification_partial", "failed": "qualification_failed",
               "not_qualified": "qualification_failed",
               "resource_constrained": "untested_resource_limited"}.get(q, "untested"))
    return st


# ------------------------------------------------------------------------------------------------ discovery
def discover(data_root: Path, lms_path: str | None, ram_available_gb: float | None, context: int = 32768) -> list[dict]:
    """Every local model on this computer, with fit and qualification state. Never loads or unloads anything."""
    models = lmstudio(lms_path)
    oll = ollama_from_disk()
    running = ollama_loaded()
    for m in oll:
        m["loaded"] = bool(running and m["model"] in running)
    models += oll
    quals = qualifications(data_root)
    for m in models:
        need = memory_estimate_gb(m.get("size_bytes"), context)
        m["memory_estimate_gb"] = need
        m["fits_now"] = None if need is None or ram_available_gb is None else (m["loaded"] or need <= ram_available_gb)
        q = quals.get(m["worker_model"], {"status": "untested"})
        ctx = q.get("context") or {}
        if ctx.get("quantization") and m.get("quantization") and ctx["quantization"] != m["quantization"]:
            q = {"status": "untested", "note": f"qualified result is for {ctx['quantization']}, not {m['quantization']}"}
        m["qualification"] = q
        m["states"] = model_states(m)
    return sorted(models, key=lambda m: (m["qualification"]["status"] != "qualified", m["runtime"], m["model"]))
