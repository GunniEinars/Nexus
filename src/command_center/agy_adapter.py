"""Antigravity ``agy`` adapter guards (mission R4, task R4E; docs/research/antigravity.md §5-§8, D90).

The Antigravity CLI is documented as a **personal Google OAuth** consumer harness. The only non-per-token route is a
personal Google account with cached keyring sign-in; a Gemini API key, Google Cloud ADC, purchased AI credits and
AI-credit overages are separate, potentially billed routes that this adapter refuses.

This module is pure policy: it builds the documented headless argument list, strips credential-bearing variables
from a child environment, checks a settings/status **dict** passed by the caller, and classifies a process exit. It
never reads files (in particular never ``settings.json`` or the OS keyring), never reads environment values as
credentials, never starts a process and never talks to a provider. Tests use the documented shapes only; ``agy`` is
never launched.

Stable ``route_check`` refusal reasons (exactly these strings):

* ``gemini_api_route`` — a Gemini API key is in the environment, or settings select ``modelProvider: gemini`` /
  API-key authentication.
* ``adc_route`` — ``AGY_ADC_AUTH``/Application Default Credentials are selected.
* ``g1_credits_enabled`` — ``useG1Credits`` is true (purchased credits may be spent after quota runs out).
* ``overages_enabled`` — AI-credit overages are "Always"/enabled.
* ``not_logged_in`` — the settings/status explicitly say no session is signed in.
* ``entitlement_unverified`` — no verifiable personal-OAuth entitlement is present in the supplied settings/status.

``None`` is returned only when the personal OAuth route is the selected route, a login is positively indicated and a
personal entitlement is verifiable.
"""
from __future__ import annotations

import re

#: Documented ``--effort`` values (most models offer low/medium/high; Neon/Hydrogen add xhigh; max where published).
EFFORTS = ("low", "medium", "high", "xhigh", "max")

#: Documented ``--mode`` values. ``default`` is accepted as a caller value and means "omit --mode" (the docs pin the
#: flag with ``accept-edits|auto|plan`` and otherwise let ``default`` apply).
MODES = ("accept-edits", "auto", "plan", "default")

#: Forbidden by D90/APPR4: ``--dangerously-skip-permissions`` approves every tool and must never be passed.
DANGEROUS_FLAG = "--dangerously-skip-permissions"

#: Principal hardening from the verified 1.5.25 `--help` (docs/security/SUPPLY_CHAIN_ANTIGRAVITY_2026-12-06.md):
#: remote agents are a different execution and billing surface, remote control exposes this machine, and update or
#: install would change the verified binary or the owner's environment.
FORBIDDEN_FLAGS = frozenset({DANGEROUS_FLAG, "--remote-agent", "--remote-control"})
FORBIDDEN_SUBCOMMANDS = frozenset({"update", "install", "remote-control", "mic-serve"})

#: Every NEXUS run forces purchased-credit use off for the session only (`--settings` is never saved), whatever the
#: owner's saved settings say.
SESSION_SETTINGS = '{"useG1Credits": false}'

#: Auto-update opt-out documented in antigravity.md §4/§14 (the CLI otherwise self-updates in the background).
AUTO_UPDATE_ENV = "AGY_CLI_DISABLE_AUTO_UPDATE"

#: Model slugs are per-account (``agy models``); validate shape and effort overlap, never a fixed list.
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@_-]{0,127}$")
_CONVERSATION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")

#: Variables removed case-insensitively from the child environment (the three required by R4E plus the wider set in
#: docs/research/antigravity.md §8.1 that would select a billed Google Cloud route).
_STRIP_ENV = frozenset({
    "gemini_api_key",
    "google_api_key",
    "agy_adc_auth",
    "google_gemini_base_url",
    "google_cloud_project",
    "google_cloud_quota_project",
    "google_cloud_location",
})

_PERSONAL_TOKENS = frozenset({
    "oauth-personal", "oauth_personal", "personal-oauth", "personal_oauth", "personal",
    "consumer", "personal-google-oauth", "google-oauth-personal",
})
_NON_PERSONAL_ROUTE_TOKENS = frozenset({
    "oauth-business", "oauth_business", "workspace", "enterprise", "business", "agent-platform",
    "google-cloud", "google_cloud", "adc", "service-account",
})
_GEMINI_ROUTE_TOKENS = frozenset({
    "gemini", "api-key", "api_key", "apikey", "gemini-api-key", "gemini_api_key", "api", "key",
})
_ADC_ROUTE_TOKENS = frozenset({
    "adc", "application-default-credentials", "application_default_credentials",
    "google-cloud", "google_cloud", "gcloud", "service-account",
})
_LOGGED_OUT_TOKENS = frozenset({
    "logged_out", "logged-out", "signed_out", "signed-out", "not_logged_in", "not-logged-in",
    "unauthenticated", "no_session", "no-session", "none", "missing", "loggedout", "signedout",
})
_LOGGED_IN_TOKENS = frozenset({
    "logged_in", "logged-in", "signed_in", "signed-in", "authenticated", "ok", "active", "valid",
})
_TRUE_STRINGS = frozenset({"true", "1", "yes", "on", "enabled", "always"})
_FALSE_STRINGS = frozenset({"false", "0", "no", "off", "disabled", "never", ""})


# -------------------------------------------------------------------------------------------------------- argv


def build_argv(model: str, effort: str, *, mode: str = "accept-edits", print_timeout_s: int = 900,
               prompt: str | None = None, resume: str | None = None) -> list[str]:
    """Build a documented headless invocation.

    Always emits ``--output-format stream-json`` and ``--print-timeout <n>s``; never emits
    ``--dangerously-skip-permissions``. ``model`` is a per-account slug whose shape is validated (and whose embedded
    effort, if any, must not conflict with ``effort``). ``mode="default"`` omits ``--mode`` because that is how the
    docs select the default permission mode.
    """
    model = _valid_model(model, effort)
    if effort not in EFFORTS:
        raise ValueError(f"effort {effort!r} is not a documented value; expected one of {', '.join(EFFORTS)}")
    if mode not in MODES:
        raise ValueError(f"mode {mode!r} is not documented; expected one of {', '.join(MODES)}")
    if isinstance(print_timeout_s, bool) or not isinstance(print_timeout_s, int) or not 1 <= print_timeout_s <= 86_400:
        raise ValueError("print_timeout_s must be an integer between 1 and 86400 seconds")
    if prompt is not None and not isinstance(prompt, str):
        raise ValueError("prompt must be a string or None")
    if resume is not None and (not isinstance(resume, str) or not _CONVERSATION_RE.match(resume)):
        raise ValueError("resume must be a documented conversation id")

    argv = ["agy"]
    if prompt is not None:
        _reject_dangerous_value(prompt)
        argv += ["-p", prompt]
    if resume is not None:
        argv += ["--conversation", resume]
    argv += ["--output-format", "stream-json", "--model", model, "--effort", effort]
    if mode != "default":
        argv += ["--mode", mode]
    argv += ["--print-timeout", f"{print_timeout_s}s", "--settings", SESSION_SETTINGS]
    _assert_no_dangerous_flag(argv)
    return argv


def _valid_model(model: object, effort: str) -> str:
    if not isinstance(model, str) or not _MODEL_RE.match(model):
        raise ValueError("model must be a documented per-account slug (letters, digits and ._:/@-, no spaces)")
    _reject_dangerous_value(model)
    embedded = _embedded_effort(model)
    if embedded is not None and embedded != effort:
        raise ValueError(f"model {model!r} embeds effort {embedded!r}, which conflicts with effort {effort!r}")
    return model


def _embedded_effort(model: str) -> str | None:
    lower = model.lower()
    for level in sorted(EFFORTS, key=len, reverse=True):
        if lower.endswith("-" + level) or lower.endswith("_" + level):
            return level
    return None


def _reject_dangerous_value(value: str) -> None:
    if value.split("=", 1)[0] in FORBIDDEN_FLAGS:
        raise ValueError(f"{value.split('=', 1)[0]} may never be passed to agy")


def _assert_no_dangerous_flag(argv: list[str]) -> None:
    for i, a in enumerate(argv):
        if i > 0 and argv[i - 1] == "-p":
            continue  # the prompt itself is a value, already checked by _reject_dangerous_value
        if a.split("=", 1)[0] in FORBIDDEN_FLAGS:
            raise ValueError(f"{a.split('=', 1)[0]} may never be passed to agy")
    if len(argv) > 1 and argv[1] in FORBIDDEN_SUBCOMMANDS:
        raise ValueError(f"agy {argv[1]} is never run by NEXUS")


def entitlement_check(run) -> str | None:
    """`agy usage` (no inference) through an injected runner `run(argv) -> (returncode, stdout)`. Fails closed: the
    run is refused unless the output positively shows remaining quota. The 1.5.25 output format has not been seen
    is verified against real output (`_usage_remaining`); any other shape is `entitlement_unverified` (APPR4 §2:
    refuse when entitlements cannot be verified)."""
    try:
        code, out = run(["agy", "usage"])
    except Exception:  # noqa: BLE001 - any failure to verify is a refusal
        return "entitlement_unverified"
    if code != 0:
        low = (out or "").lower()
        if "authentication required" in low or "not logged in" in low or "sign in" in low:
            return "not_logged_in"
        return "entitlement_unverified"
    remaining = _usage_remaining(out or "")
    if remaining is None:
        return "entitlement_unverified"
    return None if remaining > 0 else "entitlement_exhausted"


def auth_evidence_refusal(stderr: str) -> str | None:
    """The personal-route evidence agy 1.5.25 itself logs on `agy usage` (verified 2026-12-06): `authMethod=consumer`
    (personal Google OAuth) and an empty `quotaProject=` (no Google Cloud project, so no Cloud billing). Anything else
    refuses: `non_personal_route`, `cloud_project_route` or `entitlement_unverified` when the lines are absent. Only
    these two fields are inspected; the account e-mail on the same line is never returned or stored."""
    m = re.search(r"authMethod=([A-Za-z_-]+),\s*quotaProject=([^\s,]*)", stderr or "")
    if not m:
        return "entitlement_unverified"
    if m.group(1).lower() != "consumer":
        return "non_personal_route"
    if m.group(2):
        return "cloud_project_route"
    return None


def _usage_remaining(text: str) -> float | None:
    """Lowest remaining quota (percent) in `agy usage` output, or None when the output is not in the verified shape.

    Verified 1.5.25 shape (2026-12-06, after the owner's personal Google login), one tab-separated row per pool:
    `Gemini Models<TAB>Weekly Limit Remaining<TAB>100%<TAB>2026-12-13T17:37:53Z`. Every non-empty line must match;
    anything unexpected (a new column, prose, an error) is unverified, so the run is refused (fail closed)."""
    rows = [ln for ln in text.splitlines() if ln.strip()]
    if not rows:
        return None
    values = []
    for ln in rows:
        m = _USAGE_ROW.match(ln.strip())
        if not m:
            return None
        values.append(float(m.group(1)))
    return min(values)


_USAGE_ROW = re.compile(r"^[^\t]+\t[^\t]*Limit Remaining\t(\d{1,3}(?:\.\d+)?)%\t\d{4}-\d{2}-\d{2}T[\d:]{8}Z$")


# ----------------------------------------------------------------------------------------------------- child_env


def child_env(base_env: dict) -> dict:
    """Return a copy of ``base_env`` without every credential-bearing route variable, with auto-update disabled.

    Removal is case-insensitive. The input mapping is not mutated.
    """
    out: dict = {}
    for key, value in base_env.items():
        name = key if isinstance(key, str) else str(key)
        if name.lower() in _STRIP_ENV or name.lower() == AUTO_UPDATE_ENV.lower():
            continue
        out[key] = value
    out[AUTO_UPDATE_ENV] = "true"
    return out


# ---------------------------------------------------------------------------------------------------- route check


def route_check(settings: dict, env: dict) -> str | None:
    """Refuse a non-personal-OAuth Antigravity route, or return ``None`` for the one approved route.

    ``settings`` is a dict supplied by the caller (never read from disk). Recognised keys are read case-insensitively;
    an ``auth``/``status`` object is flattened as well. Values are inspected for route/enum/bool meaning only.
    """
    view = _flatten(settings)
    env_lower = _lower_env(env)

    if _gemini_route_selected(view, env_lower):
        return "gemini_api_route"
    if _adc_route_selected(view, env_lower):
        return "adc_route"
    if _g1_credits_enabled(view):
        return "g1_credits_enabled"
    if _overages_enabled(view):
        return "overages_enabled"

    logged_in = _logged_in(view)
    if logged_in is False:
        return "not_logged_in"
    if logged_in is not True or not _personal_oauth_evidence(view):
        return "entitlement_unverified"
    return None


def _flatten(settings: object) -> dict:
    """A lower-case key view; nested route/status objects are merged so callers may pass either shape."""
    view: dict = {}
    if not isinstance(settings, dict):
        return view
    for key, value in settings.items():
        if isinstance(key, str):
            view[key.lower()] = value
    for nested_key in ("auth", "authentication", "status", "auth_status", "account"):
        nested = settings.get(nested_key)
        if isinstance(nested, dict):
            for key, value in nested.items():
                if isinstance(key, str):
                    view.setdefault(key.lower(), value)
    return view


def _lower_env(env: object) -> dict:
    if not isinstance(env, dict):
        return {}
    return {str(key).lower(): value for key, value in env.items()}


def _first(view: dict, *keys: str) -> object:
    for key in keys:
        if key in view:
            return view[key]
    return None


def _as_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE_STRINGS:
            return True
        if text in _FALSE_STRINGS:
            return False
    return None


def _text(value: object) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _route_texts(view: dict) -> set[str]:
    """Every textual route selector present; a guard refuses if **any** selector names a forbidden route."""
    out: set[str] = set()
    for key in ("auth_route", "authroute", "auth_mode", "authmode", "route", "login_type", "provider_mode",
                "mode", "method", "auth"):
        value = view.get(key)
        if isinstance(value, str):
            text = value.strip().lower()
            if text:
                out.add(text)
    return out


def _gemini_route_selected(view: dict, env: dict) -> bool:
    if "gemini_api_key" in env or "google_api_key" in env:
        return True
    for key in ("modelprovider", "model_provider", "provider", "modelproviderid"):
        if _text(view.get(key)) == "gemini":
            return True
    if _as_bool(_first(view, "api_key_auth", "apikey_auth", "use_gemini_api", "usegeminiapi")) is True:
        return True
    for key in ("api_key", "apikey", "gemini_api_key"):
        api_key = view.get(key)
        if api_key is True or (isinstance(api_key, str) and bool(api_key.strip())) \
                or (isinstance(api_key, (dict, list)) and bool(api_key)):
            return True
    return bool(_route_texts(view) & _GEMINI_ROUTE_TOKENS)


def _adc_route_selected(view: dict, env: dict) -> bool:
    if "agy_adc_auth" in env and _as_bool(env["agy_adc_auth"]) is not False:
        return True
    if any(_as_bool(view.get(key)) is True for key in ("agy_adc_auth", "adc", "use_adc", "useadc")):
        return True
    return bool(_route_texts(view) & _ADC_ROUTE_TOKENS)


def _g1_credits_enabled(view: dict) -> bool:
    return any(_as_bool(view.get(key)) is True
               for key in ("useg1credits", "use_g1_credits", "g1_credits", "g1credits"))


def _overages_enabled(view: dict) -> bool:
    return any(_overage_value_enabled(view.get(key))
               for key in ("aicreditoverages", "ai_credit_overages", "credit_overages", "overages", "overage"))


def _overage_value_enabled(value: object) -> bool:
    if isinstance(value, dict):
        nested = {str(key).lower(): item for key, item in value.items()}
        mode = _text(nested.get("mode") or nested.get("setting") or nested.get("value"))
        if mode in ("always", "enabled", "on", "true"):
            return True
        return _as_bool(nested.get("enabled")) is True
    if isinstance(value, str):
        return value.strip().lower() in ("always", "enabled", "on", "true")
    return _as_bool(value) is True


def _logged_in(view: dict) -> bool | None:
    explicit = [_as_bool(view.get(key)) for key in
                ("logged_in", "loggedin", "authenticated", "signed_in", "is_logged_in", "is_loggedin")]
    if any(value is False for value in explicit):
        return False
    statuses = {_text(view.get(key)) for key in
                ("auth_status", "login_status", "status", "state", "account_status", "session")}
    # A logged-out status anywhere is a refusal even if another field says logged in: the guard is conservative.
    if statuses & _LOGGED_OUT_TOKENS:
        return False
    if any(value is True for value in explicit):
        return True
    if statuses & _LOGGED_IN_TOKENS:
        return True
    if any(_as_bool(view.get(key)) is True for key in ("login_required", "authentication_required")):
        return False
    return None


def _personal_oauth_evidence(view: dict) -> bool:
    routes = _route_texts(view)
    if routes & _NON_PERSONAL_ROUTE_TOKENS:
        return False
    if routes & _PERSONAL_TOKENS:
        return True
    if any(_as_bool(view.get(key)) is True for key in ("personal_oauth", "oauth_personal", "oauthpersonal")):
        return True
    for key in ("entitlement", "entitlement_mode", "account_type", "plan_type"):
        if _text(view.get(key)) in _PERSONAL_TOKENS:
            return True
    return False


# --------------------------------------------------------------------------------------------------- exit class


def classify_exit(returncode: int, stderr_tail: str, result_obj: dict | None = None) -> dict:
    """Classify a finished ``agy`` run from its exit code, bounded stderr tail and optional ``result`` event.

    Returns ``{"refusal": str|None, "exit_code", "status", "soft_denied", "matched", "stderr_chars"}``. Refusal
    strings: ``authentication_required``, ``quota_exhausted``, ``entitlement_exhausted``, ``permission_soft_denied``
    (exit 0), ``permission_denied`` (non-zero), ``in_band_control_rejected``. Unknown failures keep ``refusal``
    ``None`` and the exit code so the caller can still surface a plain failure. The stderr text itself is not copied;
    only its bounded length is reported.
    """
    tail = stderr_tail if isinstance(stderr_tail, str) else ""
    scanned = tail[:4000].lower()
    status = result_obj.get("status") if isinstance(result_obj, dict) else None

    refusal, matched = _classify_message(returncode, scanned)
    return {
        "refusal": refusal,
        "exit_code": returncode,
        "status": status if isinstance(status, str) else None,
        "soft_denied": refusal == "permission_soft_denied",
        "matched": matched,
        "stderr_chars": len(tail),
    }


def _classify_message(returncode: int, text: str) -> tuple[str | None, str | None]:
    for needle in ("authentication required", "not authenticated", "login required", "please sign in",
                   "sign in required", "unauthenticated", "no cached credentials"):
        if needle in text:
            return "authentication_required", "authentication"
    for needle in ("quota exceeded", "quota exhausted", "rate limit", "rate-limit", "too many requests",
                   " 429", "status: 429"):
        if needle in text:
            return "quota_exhausted", "quota"
    for needle in ("credits exhausted", "out of credits", "insufficient credits", "no credits", "credit balance",
                   "entitlement exhausted", "usage limit", "capacity exhausted", "exhausted"):
        if needle in text:
            return "entitlement_exhausted", "entitlement"
    if "control_request" in text or "control response" in text or "slash command" in text:
        return "in_band_control_rejected", "control"
    for needle in ("soft-denied", "soft denied", "approval required", "permission not granted",
                   "permission denied", "tool approval"):
        if needle in text:
            if returncode == 0:
                return "permission_soft_denied", "permission"
            return "permission_denied", "permission"
    return None, None
