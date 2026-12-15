"""Owner credential store for NEXUS-held provider keys (owner mandate GROQ §12; D112).

A provider key entered by the owner never passes through an AI conversation, a task prompt, a worker environment,
a log or the terminal history:

* `dcc credentials set <name>` reads the secret with `getpass` (no echo, not in shell history) in the owner's own
  terminal; it is refused inside a worker or principal session.
* The secret is encrypted with Windows DPAPI (CurrentUser scope) and written to
  `<data root>/credentials/<name>.bin`; the folder is labelled Medium no-write-up + no-read-up, so Low-integrity
  workers cannot read the ciphertext (G21 pattern).
* Only NEXUS's own inference guard (inference_guard.py) reads it, to call the provider on a worker's behalf; workers
  receive a per-run guard token, never the key.
* `status` lists names and when they were set; values are never printed.

Disclosed limits: DPAPI protects against other Windows users, not against Medium-integrity processes of the same user
(N1); the key is in the guard's memory while it runs.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import time
from ctypes import wintypes
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    src, out = _blob(data), _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out))  # CRYPTPROTECT_UI_FORBIDDEN
    if not ok:
        raise OSError(ctypes.get_last_error(), "DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _dir(root: Path) -> Path:
    d = Path(root) / "credentials"
    if not d.exists():
        d.mkdir(parents=True)
        if sys.platform == "win32":
            import lowil
            lowil.set_label(d, "ME", no_read_up=True, no_write_up=True)  # Low workers cannot read the ciphertext
    return d


def _check(name: str) -> str:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError("credential name: 1-32 of [a-z0-9_-], starting with a letter or digit")
    return name


def set_secret(root: Path, name: str, secret: str) -> dict:
    _check(name)
    if not isinstance(secret, str) or not secret.strip() or len(secret) > 4096 or any(c in secret for c in "\r\n\0"):
        raise ValueError("empty, oversized or multi-line secret refused")
    d = _dir(root)
    tmp = d / f"{name}.tmp"
    tmp.write_bytes(_dpapi(secret.strip().encode("utf-8"), True))
    os.replace(tmp, d / f"{name}.bin")
    (d / f"{name}.json").write_text(json.dumps({"name": name, "set_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                   time.gmtime())}),
                                     encoding="utf-8")  # R22GO: no length or other property of the key
    return {"name": name, "stored": True}


def get_secret(root: Path, name: str) -> str | None:
    p = Path(root) / "credentials" / f"{_check(name)}.bin"
    if not p.is_file():
        return None
    return _dpapi(p.read_bytes(), False).decode("utf-8")


def status(root: Path) -> list[dict]:
    d = Path(root) / "credentials"
    out = []
    for meta in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            m = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"name": m.get("name"), "set_utc": m.get("set_utc"),
                    "present": (d / f"{m.get('name')}.bin").is_file()})
    return out


def remove(root: Path, name: str) -> bool:
    d = Path(root) / "credentials"
    hit = False
    for ext in (".bin", ".json"):
        p = d / f"{_check(name)}{ext}"
        if p.exists():
            p.unlink()
            hit = True
    return hit


#: D123 (APPCTL): the services NEXUS uses that take an owner key, for the app's key form. `env` is the variable a
#: worker harness reads for that provider route (injected per run by the runner, never inherited or logged).
SERVICES = {
    "deepseek": {"label": "DeepSeek API", "used_by": "Kilo workers on deepseek/* models", "env": "DEEPSEEK_API_KEY",
                 "url": "https://platform.deepseek.com/api_keys"},
    "groq": {"label": "Groq (GroqCloud)", "used_by": "the NEXUS inference guard (free-only policy, D113)", "env": None,
             "url": "https://console.groq.com/keys"},
    "openrouter": {"label": "OpenRouter", "used_by": "Kilo workers on openrouter/* models (off until you enable the "
                   "route; a billed route is your decision, D14)", "env": "OPENROUTER_API_KEY",
                   "url": "https://openrouter.ai/settings/keys"},
    # D194: Google AI Studio for Gemini worker models; off until the owner enables the route (billing decision, D14)
    "google": {"label": "Google AI Studio (Gemini)", "used_by": "Kilo workers on google/* models (off until you "
               "enable the route; a billed route is your decision, D14)", "env": "GOOGLE_GENERATIVE_AI_API_KEY",
               "url": "https://aistudio.google.com/apikey"},
}


def services(root: Path) -> list[dict]:
    """Every known service with whether a key is stored (names and times only, never values)."""
    have = {s["name"]: s for s in status(root)}
    return [{"name": n, **meta, "present": bool(have.get(n, {}).get("present")), "set_utc": have.get(n, {}).get("set_utc")}
            for n, meta in SERVICES.items()]
