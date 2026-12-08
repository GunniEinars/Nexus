"""NEXUS free-only inference guard (owner mandate GROQ §12, §14; D112).

A loopback OpenAI-compatible endpoint that stands between a NEXUS worker and an external inference provider (or an
external gateway such as OmniRoute). It is the enforcement point; upstream labels ("free", "auto", STRICT_ZERO_COST)
are never relied on.

Per request, before anything is sent upstream:
* **Caller:** a per-run token issued by NEXUS (`issue`), bound to one provider and one pinned model. Workers get the
  token, never the provider key (credstore, D112).
* **Endpoint:** only `POST /v1/chat/completions`. Every other path or method is refused (no models listing, no
  embeddings, no responses/messages endpoints, no management paths).
* **Model:** the body's `model` must equal the token's pinned model exactly. Fallback and routing fields (`models`,
  `route`, `fallbacks`, `provider`, `transforms`, `extra_body`) are refused.
* **Budget:** an estimate of the request's tokens (prompt characters / 3.5 + `max_tokens`/`max_completion_tokens`)
  must fit `max_request_tokens`; the per-minute and per-day request and token counters (with a reserve) must allow
  it. A refusal is local (429/413) and spends no provider quota.
* **Upstream:** only the configured base URL of the token's provider, with the provider key from credstore; no
  retry here (the harness decides), never another provider or model.
* **Attribution:** the response's `model` must equal the pinned model; otherwise the response is withheld (502) and
  the violation is audited. Usage tokens from the response are recorded.

The audit (`<root>/inference_guard/audit.jsonl`) is content-free: times, token id hash, provider, model, decision,
reason, sizes, usage. Prompts and completions are never written.

Policy: the universal provider usage policy (provider_policy.py, D113; `<data root>/providers.json`, changed only by
the owner command `set_provider_policy`). Each provider entry carries its usage mode (disabled / free_only /
paid_uncapped / paid_capped), billing mechanism, base URL, credential name, and per-model limits and pricing with
their sources. The guard asks `provider_policy.admit` before every upstream call:
  never_fits -> 413 (no retry), wait -> 429 + Retry-After, budget -> 402, disabled -> 403.
Free-only reserves apply only in free_only; paid_uncapped enforces technical limits only; paid_capped adds the
owner's budgets (estimates; provider billing is authoritative).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ALLOWED_PATH = "/v1/chat/completions"
FORBIDDEN_FIELDS = {"models", "route", "fallbacks", "provider", "transforms", "extra_body"}
MAX_BODY = 2_000_000


#: Groq sits behind Cloudflare, which refuses the default `Python-urllib` agent with 403 (error 1010; 2026-12-07).
USER_AGENT = "NEXUS-inference-guard/1.0"


class Policy:
    """A snapshot of providers.json (D113); `entry` is the provider_policy entry."""

    def __init__(self, data: dict):
        self.providers = data.get("providers") or {}

    def entry(self, provider: str) -> dict | None:
        return self.providers.get(provider)

    def model(self, provider: str, model: str) -> dict | None:
        return ((self.providers.get(provider) or {}).get("models") or {}).get(model)


class Counters:
    """Sliding-window request/token accounting per (provider, model); local, conservative."""

    def __init__(self):
        self.lock = threading.Lock()
        self.events: dict[tuple, deque] = {}

    def check_and_add(self, key: tuple, tokens: int, limits: dict, now: float) -> str | None:
        reserve = 1 - float(limits.get("reserve_pct", 10)) / 100.0
        with self.lock:
            q = self.events.setdefault(key, deque())
            while q and now - q[0][0] > 86400:
                q.popleft()
            minute = [t for t in q if now - t[0] <= 60]
            checks = (("rpm", len(minute) + 1), ("rpd", len(q) + 1),
                      ("tpm", sum(t[1] for t in minute) + tokens), ("tpd", sum(t[1] for t in q) + tokens))
            for name, value in checks:
                if name in limits and value > int(limits[name]) * reserve:
                    return f"{name}_reserve"
            q.append((now, tokens))
        return None


def estimate_tokens(body: dict) -> int:
    chars = len(json.dumps(body.get("messages", []), ensure_ascii=False)) + len(json.dumps(body.get("tools", [])))
    out = body.get("max_completion_tokens") or body.get("max_tokens") or 1024
    return int(chars / 3.5) + int(out)


class Guard:
    def __init__(self, root: Path, policy: Policy, secret_for, upstream_opener=None):
        self.root = Path(root)
        self.policy = policy
        self.secret_for = secret_for          # name -> key (credstore.get_secret bound to the data root)
        self.tokens: dict[str, dict] = {}
        self.counters = Counters()
        import provider_policy
        self.pp = provider_policy
        self.usage: dict[tuple, "provider_policy.Usage"] = {}
        self.lock = threading.Lock()
        self.open = upstream_opener or urllib.request.urlopen
        (self.root / "inference_guard").mkdir(parents=True, exist_ok=True)

    def issue(self, task: str, provider: str, model: str) -> str:
        if self.policy.model(provider, model) is None:
            raise ValueError(f"{provider}/{model} is not an approved route in the inference guard policy")
        tok = "ng_" + secrets.token_urlsafe(24)
        with self.lock:
            self.tokens[tok] = {"task": task, "provider": provider, "model": model}
        return tok

    def revoke(self, token: str) -> None:
        with self.lock:
            self.tokens.pop(token, None)

    def audit(self, **rec) -> None:
        rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
        with open(self.root / "inference_guard" / "audit.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def decide(self, method: str, path: str, auth: str, raw: bytes, now: float | None = None):
        """Return (status, response_dict_or_bytes, headers). Never raises for client input."""
        now = time.time() if now is None else now
        tok = auth[7:] if auth.startswith("Bearer ") else ""
        grant = self.tokens.get(tok)
        tid = hashlib.sha256(tok.encode()).hexdigest()[:12] if tok else None
        if grant is None:
            self.audit(decision="deny", reason="unknown_token", token=tid)
            return 401, {"error": "unknown or revoked NEXUS guard token"}, {}
        base = {"token": tid, "task": grant["task"], "provider": grant["provider"], "model": grant["model"]}
        if method != "POST" or path.split("?")[0] != ALLOWED_PATH:
            self.audit(decision="deny", reason="endpoint", **base)
            return 403, {"error": f"only POST {ALLOWED_PATH} is allowed through the NEXUS guard"}, {}
        if len(raw) > MAX_BODY:
            self.audit(decision="deny", reason="body_size", **base)
            return 413, {"error": "request body too large"}, {}
        try:
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            self.audit(decision="deny", reason="invalid_json", **base)
            return 400, {"error": "invalid JSON"}, {}
        if body.get("model") != grant["model"]:
            self.audit(decision="deny", reason="model_mismatch", **base)
            return 403, {"error": f"model must be exactly {grant['model']} for this token"}, {}
        bad = sorted(FORBIDDEN_FIELDS & set(body))
        if bad:
            self.audit(decision="deny", reason="routing_fields", fields=bad, **base)
            return 403, {"error": f"routing/fallback fields are not allowed: {', '.join(bad)}"}, {}
        entry = self.policy.entry(grant["provider"])
        out_req = int(body.get("max_completion_tokens") or body.get("max_tokens") or 1024)
        in_est = max(0, estimate_tokens(body) - out_req)
        est = in_est + out_req
        key2 = (grant["provider"], grant["model"])
        usage = self.usage.setdefault(key2, self.pp.Usage())
        with self.lock:
            verdict, why, after = self.pp.admit(entry, grant["model"], in_est, out_req, usage, task=grant["task"],
                                                now=now)
            if verdict == "ok":
                rid = secrets.token_hex(6)
                cost = self.pp.estimate_cost((self.policy.model(grant["provider"], grant["model"]) or {}).get("pricing"),
                                             in_est, out_req)
                usage.in_flight[rid] = (est, cost or 0.0, grant["task"])
        if verdict != "ok":
            status = {"never_fits": 413, "wait": 429, "budget": 402, "disabled": 403}.get(verdict, 403)
            self.audit(decision="deny", reason=verdict, detail=why, estimate=est,
                       mode=self.pp.effective_mode(entry), **base)
            return status, {"error": f"{verdict}: {why}; not sent"}, ({"Retry-After": str(int(after))} if after else {})
        prov = self.policy.providers[grant["provider"]]
        key = self.secret_for(prov["credential"])
        if not key:
            self.audit(decision="deny", reason="no_credential", **base)
            return 503, {"error": f"no stored credential {prov['credential']!r}; the owner sets it with "
                                  f"`dcc credentials set {prov['credential']}`"}, {}
        body["stream"] = False  # attribution and usage are checked on the full response
        req = urllib.request.Request(prov["base_url"].rstrip("/") + ALLOWED_PATH, method="POST",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": USER_AGENT})  # Cloudflare 1010 refuses Python-urllib
        try:
            with self.open(req, timeout=120) as r:
                status, data = r.status, r.read(4_000_000)
                try:
                    learned = self.pp.observe_headers(entry, grant["model"], dict(r.headers.items())) \
                        if getattr(r, "headers", None) is not None else {}
                except Exception:  # noqa: BLE001 - header learning is best effort, never blocks a response
                    learned = {}
        except urllib.error.HTTPError as exc:
            with self.lock:
                usage.in_flight.pop(rid, None)
            self.audit(decision="upstream_error", status=exc.code, estimate=est, **base)
            return exc.code, {"error": f"provider returned HTTP {exc.code}"}, {}
        except (urllib.error.URLError, OSError) as exc:
            with self.lock:
                usage.in_flight.pop(rid, None)
            self.audit(decision="upstream_unreachable", error=type(exc).__name__, **base)
            return 502, {"error": "provider unreachable"}, {}
        try:
            out = json.loads(data)
        except ValueError:
            self.audit(decision="upstream_malformed", **base)
            return 502, {"error": "provider returned a malformed response"}, {}
        if out.get("model") != grant["model"]:
            self.audit(decision="withheld", reason="attribution_mismatch", reported=str(out.get("model"))[:80], **base)
            return 502, {"error": "the provider reported a different model; response withheld"}, {}
        used = out.get("usage") or {}
        pt, ct = int(used.get("prompt_tokens") or in_est), int(used.get("completion_tokens") or 0)
        cost = self.pp.estimate_cost(self.policy.model(grant["provider"], grant["model"]).get("pricing"), pt, ct)
        with self.lock:
            usage.in_flight.pop(rid, None)
            usage.events.append((now, max(pt + ct, est)))  # conservative: the requested output budget counts
            if cost is not None:
                usage.spend.append((now, cost, grant["task"]))
        self.audit(decision="allow", mode=self.pp.effective_mode(entry), estimate=est, prompt_tokens=pt, completion_tokens=ct,
                   cost_estimate_usd=round(cost, 6) if cost is not None else None, **base)
        return status, out, {}


def make_server(guard: Guard, port: int = 0) -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def _send(self, status, payload, headers):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self, method):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, MAX_BODY + 1)) if n > 0 else b""
            status, payload, headers = guard.decide(method, self.path, self.headers.get("Authorization") or "", raw)
            self._send(status, payload, headers)

        def do_POST(self):
            self._handle("POST")

        def do_GET(self):
            self._handle("GET")

        def log_message(self, *a):  # no request lines on stderr: nothing about prompts or tokens is printed
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), H)  # loopback only
