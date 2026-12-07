"""Provider normalizer registry (DCC-01 wave 1, package 7; design record §2 item 4 and §5).

One entry per provider; each normalizer is a pure ``normalize(obj, line_no, ctx) -> list[dict]`` that returns
contract-valid v1 events and never raises on odd input. The ingester (future) owns I/O and calls
:func:`normalize_line` once per complete JSON line of a provider log.
"""
from __future__ import annotations

import re
from typing import Callable

import contracts
import normalize_acp  # noqa: E402 - D95 §5 (R11B)
import normalize_agy  # noqa: E402
import normalize_claude
import normalize_codex  # noqa: E402
import normalize_kilo

Normalizer = Callable[[dict, int, contracts.RunContext], list]

_TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
#: provider-supplied enum-like payload fields that must be tokens (type names, reasons, error categories)
_ENUM_FIELDS = {"provider.unknown": "provider_type", "step.completed": "reason", "session.ended": "reason",
                "error.provider": "category"}


def _tokens_only(fn: Normalizer) -> Normalizer:
    """Principal audit (R3): ``provider.unknown.provider_type`` must be a token, not arbitrary provider text, so
    untrusted strings cannot ride into content-free payloads under the guise of a type name."""
    def wrapped(obj: dict, line_no: int, ctx: contracts.RunContext) -> list:
        out = fn(obj, line_no, ctx)
        for e in out:
            field = _ENUM_FIELDS.get(e.get("kind"))
            if field and field in e["payload"]:
                v = e["payload"][field]
                if not (isinstance(v, str) and _TOKEN.match(v)):
                    e["payload"][field] = f"<non-token len={len(v) if isinstance(v, str) else 0}>"
        return out
    wrapped.__wrapped__ = fn
    return wrapped


#: Bump when a provider's mapping changes; `dcc store reprocess` re-derives older events (D39).
NORMALIZER_VERSION: dict[str, int] = {"kilo": 2, "claude": 3, "agy": 3, "codex": 1, "acp": 2}  # acp v2: message-chunk coalescing (R15A)

NORMALIZERS: dict[str, Normalizer] = {
    "kilo": _tokens_only(normalize_kilo.normalize),
    "claude": _tokens_only(normalize_claude.normalize),
    "agy": _tokens_only(normalize_agy.normalize),  # D92 (AUTH8)
    "codex": _tokens_only(normalize_codex.normalize),  # D92: registered; dispatch waits for the owner's login
    "acp": normalize_acp.normalize,  # D95 §5: re-binds {"nexus_acp": event} lines (already contract envelopes)
}


def normalize_line(provider: str, obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Normalize one parsed provider line. Raises ``KeyError`` for an unregistered provider."""
    return NORMALIZERS[provider](obj, line_no, ctx)
