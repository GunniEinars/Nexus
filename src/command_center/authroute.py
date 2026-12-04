"""Auth-route check: is each provider running on the billing route the project expects? (DECISIONS D14)

Pure functions only: no I/O, no environment access, no printing, no logging. Environment *values* are never
accepted, stored or returned -- :func:`credential_names` keeps the names, and :func:`check` compares names only --
so a paid route is reported instead of being used silently.

Contract
--------
``expected`` may carry either section; a missing section means that side is not checked::

    {"claude": {"auth": "subscription"}, "kilo": {"providers": ["deepseek"]}}

``observed`` keys are all optional: ``claude_api_key_source`` (str), ``kilo_model`` (str), ``credential_env``
(list of names). The result is ``{"status", "reasons", "checked"}`` with ``status`` one of ``ok`` / ``mismatch`` /
``unknown`` and ``checked`` per side one of ``ok`` / ``mismatch`` / ``unknown`` / ``skipped``.

Standard library only.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

#: Environment variables that select a paid or non-subscription Claude route. Presence alone is a mismatch.
CLAUDE_CREDENTIAL_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                         "CLAUDE_CODE_USE_VERTEX")

OK = "ok"
MISMATCH = "mismatch"
UNKNOWN = "unknown"
SKIPPED = "skipped"


def kilo_provider(model_id: str | None) -> str | None:
    """Provider prefix of a Kilo model id (``"deepseek/deepseek-flash"`` -> ``"deepseek"``).

    Returns ``None`` for a missing/empty id, an id without a ``/``, or an empty prefix (``"/x"``). The prefix is
    returned as written; callers compare case-insensitively.
    """
    if not isinstance(model_id, str):
        return None
    model = model_id.strip()
    if not model or "/" not in model:
        return None
    provider = model.split("/", 1)[0]
    return provider or None


def observe_claude_init(obj: dict) -> dict:
    """Extract the auth-relevant fields from a Claude stream-json ``system/init`` line.

    Returns ``{"claude_api_key_source": ..., "model": ...}`` (the keys :func:`check` reads) for the init line (the wire field is ``apiKeySource``) and
    ``{}`` for any other line, so a non-init event can never be mistaken for route evidence.
    """
    if not isinstance(obj, Mapping):
        return {}
    if obj.get("type") != "system" or obj.get("subtype") != "init":
        return {}
    return {"claude_api_key_source": obj.get("apiKeySource"), "model": obj.get("model")}


def credential_names(env_or_names: Mapping | Iterable[str] | None) -> list[str]:
    """Sorted, de-duplicated *names* from an environment mapping or an iterable of names.

    A mapping contributes its keys only; its values are never read into the result. A bare string is treated as a
    single name, not as an iterable of characters.
    """
    if env_or_names is None:
        return []
    if isinstance(env_or_names, Mapping):
        names: Iterable = env_or_names.keys()
    elif isinstance(env_or_names, str):
        names = (env_or_names,)
    else:
        try:
            names = list(env_or_names)
        except TypeError:
            return []
    return sorted({name for name in names if isinstance(name, str) and name})


def _check_claude(expected: Mapping, observed: Mapping, reasons: list[str]) -> str:
    auth = expected.get("auth")
    if auth is None:
        return SKIPPED

    source = observed.get("claude_api_key_source")
    state = OK
    if auth == "subscription":
        if source is None or source == "":
            reasons.append("claude: api key source was not observed (subscription expects 'none')")
            state = UNKNOWN
        elif source == "none":
            pass
        elif isinstance(source, str):
            reasons.append(f"claude: api key source {source!r} does not match the subscription route ('none')")
            state = MISMATCH
        else:
            reasons.append("claude: api key source was not a string")
            state = UNKNOWN
    else:
        if source is None or source == "":
            reasons.append(f"claude: api key source was not observed for expected auth {auth!r}")
        else:
            reasons.append(f"claude: expected auth {auth!r} is not evaluated by this check")
        state = UNKNOWN

    present = set(credential_names(observed.get("credential_env"))) & set(CLAUDE_CREDENTIAL_ENV)
    for name in sorted(present):
        reasons.append(f"claude: credential environment variable {name} is present")
    if present:
        state = MISMATCH
    return state


def _check_kilo(expected: Mapping, observed: Mapping, reasons: list[str]) -> str:
    providers = expected.get("providers")
    if providers is None:
        return SKIPPED
    if isinstance(providers, str):
        allowed = [providers.lower()]
    else:
        try:
            allowed = [p.lower() for p in providers if isinstance(p, str)]
        except TypeError:
            reasons.append("kilo: expected providers is not a list of names")
            return UNKNOWN

    model = observed.get("kilo_model")
    if not isinstance(model, str) or not model.strip():
        reasons.append("kilo: model was not observed")
        return UNKNOWN
    provider = kilo_provider(model)
    if provider is None:
        reasons.append(f"kilo: model {model!r} has no provider prefix")
        return UNKNOWN
    if provider.lower() in allowed:
        return OK
    reasons.append(f"kilo: model {model!r} routes via {provider!r}; expected one of {sorted(set(allowed))}")
    return MISMATCH


def check(expected: dict, observed: dict) -> dict:
    """Compare the expected billing/auth route with what was observed (see module docstring).

    Never reads the environment and never accepts credential values; only names from ``credential_env`` are used.
    """
    expected = expected if isinstance(expected, Mapping) else {}
    observed = observed if isinstance(observed, Mapping) else {}
    reasons: list[str] = []
    checked: dict[str, str] = {}

    claude_expected = expected.get("claude")
    checked["claude"] = (_check_claude(claude_expected, observed, reasons)
                         if isinstance(claude_expected, Mapping) else SKIPPED)

    kilo_expected = expected.get("kilo")
    checked["kilo"] = (_check_kilo(kilo_expected, observed, reasons)
                       if isinstance(kilo_expected, Mapping) else SKIPPED)

    states = list(checked.values())
    if MISMATCH in states:
        status = MISMATCH
    elif UNKNOWN in states:
        status = UNKNOWN
    elif all(state == SKIPPED for state in states):
        status = UNKNOWN
        reasons.append("nothing to check: expected has neither claude.auth nor kilo.providers")
    else:
        status = OK

    return {"status": status, "reasons": reasons, "checked": checked}
