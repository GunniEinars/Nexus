"""Provider normalizer registry (DCC-01 wave 1, package 7; design record §2 item 4 and §5).

One entry per provider; each normalizer is a pure ``normalize(obj, line_no, ctx) -> list[dict]`` that returns
contract-valid v1 events and never raises on odd input. The ingester (future) owns I/O and calls
:func:`normalize_line` once per complete JSON line of a provider log.
"""
from __future__ import annotations

from typing import Callable

import contracts
import normalize_claude
import normalize_kilo

Normalizer = Callable[[dict, int, contracts.RunContext], list]

NORMALIZERS: dict[str, Normalizer] = {
    "kilo": normalize_kilo.normalize,
    "claude": normalize_claude.normalize,
}


def normalize_line(provider: str, obj: dict, line_no: int, ctx: contracts.RunContext) -> list[dict]:
    """Normalize one parsed provider line. Raises ``KeyError`` for an unregistered provider."""
    return NORMALIZERS[provider](obj, line_no, ctx)
