"""G7 (N21): read the owner's DeepSeek prepaid balance through injected, read-only inputs.

:func:`fetch` is the whole interface. The principal injects the key getter (NEXUS's credential store), the HTTP
call and a UTC clock, so this module never reads a secret, opens a socket or writes anything itself.

Safety rules:

* The key is used only in the ``Authorization`` header of the injected call. It never enters the returned result,
  an exception message or a ``repr`` of anything returned; even when the caller's ``http_get`` raises an exception
  whose text contains the key, the fixed plain-English error is returned instead of that text.
* Refusals are values, not exceptions: a missing key, a 401, another status, a timeout, an unreachable server and
  a bad answer all return the contract shape with ``available`` left ``None`` (meaning "not known").
* ``checked_utc`` is when the request was attempted: ``None`` when no request was made (no key), the injected
  clock's value otherwise, including failures. ``now_utc`` may return an ISO-8601 string or a ``datetime``.

The answer shape from ``GET /user/balance`` is ``{"is_available": bool, "balance_infos": [{"currency",
"total_balance", ...}]}``; each ``total_balance`` is exposed as the string ``total``, as the API reported it.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

URL = "https://api.deepseek.com/user/balance"
TIMEOUT_S = 10

NO_KEY = "No DeepSeek key is set up"
REFUSED = "DeepSeek refused the key"
TIMED_OUT = "DeepSeek did not answer within 10 seconds"
UNREACHABLE = "The DeepSeek balance check could not reach DeepSeek"
UNREADABLE = "DeepSeek sent a balance answer NEXUS could not read"
UNREAD_KEY = "The DeepSeek key could not be read"
REDACTED = "[redacted]"


def _utc_text(now_utc) -> str | None:
    try:
        value = now_utc() if callable(now_utc) else now_utc
    except Exception:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return value if isinstance(value, str) else None


def _result(available: bool | None, balances: list[dict], checked_utc: str | None,
            error: str | None) -> dict:
    return {"available": available, "balances": balances, "checked_utc": checked_utc, "error": error}


def _scrub(value, secret: str):
    if not secret:
        return value
    if isinstance(value, str):
        return value.replace(secret, REDACTED)
    if isinstance(value, list):
        return [_scrub(item, secret) for item in value]
    if isinstance(value, dict):
        return {_scrub(key, secret): _scrub(item, secret) for key, item in value.items()}
    return value


def _balances(data: dict) -> list[dict]:
    infos = data.get("balance_infos")
    if not isinstance(infos, list):
        return []
    out = []
    for entry in infos:
        if not isinstance(entry, dict):
            continue
        currency = entry.get("currency")
        total = entry.get("total_balance")
        if not isinstance(currency, str) or isinstance(total, bool) or not isinstance(total, (str, int, float)):
            continue
        out.append({"currency": currency, "total": str(total)})
    return out


def fetch(get_key, http_get, now_utc) -> dict:
    """Read the balance once. Never raises for a key, transport, status or answer problem, and never echoes the key."""
    try:
        key = get_key()
    except Exception:
        return _result(None, [], None, UNREAD_KEY)
    if not isinstance(key, str) or not key.strip():
        return _result(None, [], None, NO_KEY)

    checked = _utc_text(now_utc)
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}

    try:
        status, body = http_get(URL, headers, TIMEOUT_S)
    except TimeoutError:
        return _scrub(_result(None, [], checked, TIMED_OUT), key)
    except Exception:
        return _scrub(_result(None, [], checked, UNREACHABLE), key)

    try:
        code = int(status)
    except (TypeError, ValueError):
        return _scrub(_result(None, [], checked, UNREADABLE), key)
    if code == 401:
        return _scrub(_result(None, [], checked, REFUSED), key)
    if code != 200:
        return _scrub(_result(None, [], checked, f"DeepSeek balance check failed (HTTP {code})"), key)

    if isinstance(body, (bytes, bytearray)):
        body = bytes(body).decode("utf-8", "replace")
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return _scrub(_result(None, [], checked, UNREADABLE), key)
    if not isinstance(data, dict) or not ("is_available" in data or "balance_infos" in data):
        return _scrub(_result(None, [], checked, UNREADABLE), key)

    available = data.get("is_available")
    if not isinstance(available, bool):
        available = None
    return _scrub(_result(available, _balances(data), checked, None), key)
