"""Harness status levels (CODEXSEC; DECISIONS D97).

Connections reports a harness on seven explicit levels and never merges them into one "ready":

    installed -> authenticated -> entitlement_verified -> execution_compatible ->
    security_profile_compatible -> operationally_qualified -> host_blocked

Pure functions only: no I/O, no environment access, no subprocesses, no printing. The caller measures the host and
passes the facts. Every fact is optional; a missing (or unrecognised) fact is ``unverified`` and is never promoted to
``yes``. A level is ``blocked`` only for a measured host limitation, and ``host_blocked`` records that limitation
separately instead of rewriting the other levels.

``facts`` keys (all optional)::

    installed          bool
    version            str
    auth_route         chatgpt | consumer | api_key | none | unknown
    entitlement        route_only | quota_verified | exhausted | unknown
    sandbox_backend    disabled | mxc | elevated | unelevated | unknown   (Codex only)
    security_profile   mode0 | restricted-workers
    qualified_profiles list of security-profile names
    qualified          bool

``chatgpt`` (the owner's Codex sign-in, D96/D97) and ``consumer`` (agy's personal Google OAuth route, AUTH8 §1) are
authorized non-API-key routes and both authenticate. An ``api_key`` route is refused with "API-key route is not
authorized" (AUTH8: API-key login is never authorized).
``entitlement == "route_only"`` stays ``unverified`` because the quota was not measured (D97: "verified only as the
route"). ``execution_compatible`` is ``yes`` only for Codex with a measured, non-disabled sandbox backend; a
non-Codex harness has no execution fact here and is therefore ``unverified``, not silently compatible.

Standard library only.
"""
from __future__ import annotations

from collections.abc import Mapping

YES = "yes"
NO = "no"
UNVERIFIED = "unverified"
BLOCKED = "blocked"
STATES = (YES, NO, UNVERIFIED, BLOCKED)

#: (key, label) in reporting order. The labels are the D97 wording.
LEVELS: tuple[tuple[str, str], ...] = (
    ("installed", "Installed"),
    ("authenticated", "Authenticated"),
    ("entitlement_verified", "Entitlement verified"),
    ("execution_compatible", "Execution compatible"),
    ("security_profile_compatible", "Security-profile compatible"),
    ("operationally_qualified", "Operationally qualified"),
    ("host_blocked", "Blocked by host limitation"),
)
_LABELS = dict(LEVELS)

DISABLED_DETAIL = "Codex sandbox backend disabled on this host"
API_KEY_DETAIL = "API-key route is not authorized"
_CODEX_BACKENDS = ("mxc", "elevated", "unelevated")


def _level(key: str, state: str, detail: str) -> dict:
    if state not in STATES:  # defensive: a caller must never see an invented state
        raise ValueError(f"unknown level state {state!r}")
    return {"key": key, "label": _LABELS[key], "state": state, "detail": detail}


def _installed(facts: Mapping) -> dict:
    value = facts.get("installed")
    version = facts.get("version")
    if value is True:
        detail = f"installed, version {version}" if isinstance(version, str) and version.strip() else "installed"
        return _level("installed", YES, detail)
    if value is False:
        return _level("installed", NO, "not installed")
    return _level("installed", UNVERIFIED, "installation not verified")


def _authenticated(facts: Mapping) -> dict:
    route = facts.get("auth_route")
    if route in ("chatgpt", "consumer"):
        return _level("authenticated", YES, f"auth route {route}")
    if route == "api_key":
        return _level("authenticated", NO, API_KEY_DETAIL)
    if route == "none":
        return _level("authenticated", NO, "no authentication route")
    return _level("authenticated", UNVERIFIED, "authentication route not reported")


def _entitlement(facts: Mapping) -> dict:
    entitlement = facts.get("entitlement")
    if entitlement == "quota_verified":
        return _level("entitlement_verified", YES, "entitlement and quota verified")
    if entitlement == "exhausted":
        return _level("entitlement_verified", NO, "entitlement exhausted")
    if entitlement == "route_only":
        return _level("entitlement_verified", UNVERIFIED,
                      "entitlement verified only as the route; quota not verified")
    return _level("entitlement_verified", UNVERIFIED, "entitlement not reported")


def _execution(harness: str, facts: Mapping) -> dict:
    if harness != "codex":
        # sandbox_backend is a Codex fact; without a fact for this harness nothing is promoted to yes.
        return _level("execution_compatible", UNVERIFIED, "no execution-compatibility fact for this harness")
    backend = facts.get("sandbox_backend")
    if backend == "disabled":
        return _level("execution_compatible", BLOCKED, DISABLED_DETAIL)
    if backend in _CODEX_BACKENDS:
        return _level("execution_compatible", YES, f"sandbox backend {backend}")
    return _level("execution_compatible", UNVERIFIED, "Codex sandbox backend not reported")


def _security_profile(facts: Mapping) -> dict:
    profile = facts.get("security_profile")
    profiles = facts.get("qualified_profiles")
    if not isinstance(profile, str) or not profile:
        return _level("security_profile_compatible", UNVERIFIED, "security profile not reported")
    if not isinstance(profiles, (list, tuple, set, frozenset)) or not all(
            isinstance(p, str) for p in profiles):
        return _level("security_profile_compatible", UNVERIFIED, "qualified security profiles not reported")
    if profile in profiles:
        return _level("security_profile_compatible", YES, f"security profile {profile} is qualified")
    return _level("security_profile_compatible", NO,
                  f"security profile {profile} is not in the qualified profiles")


def _qualified(facts: Mapping, earlier: list[dict]) -> dict:
    value = facts.get("qualified")
    if value is not True and value is not False:
        return _level("operationally_qualified", UNVERIFIED, "operational qualification not reported")
    if value is False:
        return _level("operationally_qualified", NO, "not operationally qualified")
    blocking = [level["key"] for level in earlier if level["state"] != YES]
    if blocking:
        return _level("operationally_qualified", NO,
                      "not operationally qualified: prerequisite not yes: " + ", ".join(blocking))
    return _level("operationally_qualified", YES, "operationally qualified")


def _host_blocked(harness: str, facts: Mapping) -> dict:
    if harness != "codex":
        return _level("host_blocked", NO, "not applicable to this harness")
    backend = facts.get("sandbox_backend")
    if backend == "disabled":
        return _level("host_blocked", YES, DISABLED_DETAIL)
    if backend in _CODEX_BACKENDS:
        return _level("host_blocked", NO, "no host limitation reported")
    return _level("host_blocked", UNVERIFIED, "Codex sandbox backend not reported")


def levels(harness: str, facts: dict) -> list[dict]:
    """Return the seven D97 status levels, in order, as ``{"key","label","state","detail"}`` dicts.

    ``facts`` is read-only and may be missing any key; a missing fact yields ``unverified``. There is no "ready"
    summary: callers must present every level separately.
    """
    name = harness.strip().lower() if isinstance(harness, str) else ""
    data = facts if isinstance(facts, Mapping) else {}
    earlier = [_installed(data), _authenticated(data), _entitlement(data), _execution(name, data),
               _security_profile(data)]
    return earlier + [_qualified(data, earlier), _host_blocked(name, data)]
