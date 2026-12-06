"""Pi coding-agent adapter groundwork without installation (mission R7, task R7A; D90, D71).

The pinned research note is ``docs/research/lightweight-harnesses.md`` (Pi ``earendil-works/pi`` v1.8.0, tag
``v1.8.0``, commit ``867444aa64f64a5dd69efe74a620530fa5fd37ea``). The upstream interface used here is the documented
one-shot JSON mode (``pi --mode json``) described at
``https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/cli.md`` and the JSONL event
stream at ``https://raw.githubusercontent.com/earendil-works/pi/v1.8.0/packages/coding-agent/docs/json.md``.

This module is deliberately small and side-effect free:

* :func:`build_argv` builds a non-interactive ``pi --mode json`` command line, validates every value that enters
  argv, and never emits an approval/bypass flag. The task prompt is never an argv element: Pi reads piped stdin as
  the first prompt (documented under "Invocation and output"). :func:`prompt_text` returns the text a caller writes
  to stdin, reading a caller-supplied path only when a path-like object is given.
* :func:`child_env` returns a copy of the caller's environment with every documented provider-key variable removed,
  case-insensitively. It never reads the process environment and never adds a key.
* :func:`route_check` refuses a model with no NEXUS-authorized route. Pi may use only DeepSeek through the existing
  route, or a local OpenAI-compatible runtime (Ollama, LM Studio, llama.cpp). Any other provider is refused.
* :func:`detect` locates ``pi`` with an injected ``which`` callable and reads the version with an injected runner.

No test launches Pi. No provider is called and no credential value is accepted, stored or returned. This adapter is
not registered in ``profiles.py`` or ``normalize.py`` (the task forbids that); see ``reports/R7A.md`` for the wiring
request.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

#: Documented ``--thinking`` values (docs/cli.md, "Models"). ``None`` means "omit the flag".
THINKING_LEVELS = ("off", "minimal", "low", "medium", "high", "xhigh", "max")

#: Documented built-in tools (docs/cli.md, "Tools"). Extensions/MCP may add more; this adapter accepts only the
#: built-ins it documents so an arbitrary token cannot enter the allowlist.
TOOLS = frozenset({"read", "bash", "powershell", "edit", "write", "grep", "find", "ls", "codemode",
                   "tool_search"})

#: Default tool selection: Pi's documented default set, minus anything that needs a runtime this adapter does not
#: assume. The research note's launch sketch uses the same four.
DEFAULT_TOOLS = ("read", "bash", "edit", "write")

#: Local OpenAI-compatible providers NEXUS already authorizes (``localroute.PROVIDERS`` plus common aliases).
LOCAL_PROVIDERS = frozenset({"ollama", "lmstudio", "llamacpp", "llama.cpp", "local"})

#: The only authorized cloud provider for Pi: DeepSeek through the existing route.
AUTHORIZED_CLOUD_PROVIDERS = frozenset({"deepseek"})

#: Stable ``route_check`` refusal reasons.
REASON_MISSING_MODEL = "missing_model"
REASON_PROVIDER_REQUIRED = "provider_required"
REASON_MISSING_ROUTE = "missing_route"
REASON_ROUTE_NOT_AUTHORIZED = "route_not_authorized"

#: Flags the adapter must never emit. ``-a``/``--approve`` trusts project-local resources for the process, which is
#: an approval decision NEXUS makes as part of dispatch, never a flag the adapter adds on its own. ``--no-approve``
#: is its documented opposite and is safe.
DANGER_FLAGS = frozenset({
    "-a",
    "--approve",
    "--yolo",
    "--auto-approve",
    "--always-approve",
    "--dangerously-skip-permissions",
    "--dangerously-bypass-approvals-and-sandbox",
    "--danger-full-access",
    "--full-auto",
    "--allow-all",
    "--no-permission",
})

#: Credential selectors removed from every Pi child environment. The common NEXUS list is first, then the provider
#: table in ``docs/providers.md`` at v1.8.0 plus the ambient cloud credential families Pi documents. Names only;
#: values are never inspected.
COMMON_CREDENTIAL_ENV = (
    "OPENAI_API_KEY",
    "CODEX_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "ANTHROPIC_API_KEY",
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "AGY_ADC_AUTH",
)

PI_PROVIDER_ENV = (
    "ANT_LING_API_KEY",
    "NVIDIA_API_KEY",
    "COPILOT_GITHUB_TOKEN",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "XAI_API_KEY",
    "AI_GATEWAY_API_KEY",
    "ZAI_API_KEY",
    "ZAI_CODING_CN_API_KEY",
    "OPENCODE_API_KEY",
    "RADIUS_API_KEY",
    "TYPESAFE_API_KEY",
    "HF_TOKEN",
    "FIREWORKS_API_KEY",
    "TOGETHER_API_KEY",
    "BASETEN_API_KEY",
    "KIMI_API_KEY",
    "META_API_KEY",
    "MINIMAX_API_KEY",
    "MINIMAX_CN_API_KEY",
    "MOONSHOT_API_KEY",
    "QWEN_TOKEN_PLAN_TEAM_API_KEY",
    "QWEN_TOKEN_PLAN_TEAM_CN_API_KEY",
    "QWEN_TOKEN_PLAN_INDIVIDUAL_API_KEY",
    "QWEN_TOKEN_PLAN_INDIVIDUAL_CN_API_KEY",
    "XIAOMI_API_KEY",
    "XIAOMI_TOKEN_PLAN_CN_API_KEY",
    "XIAOMI_TOKEN_PLAN_AMS_API_KEY",
    "XIAOMI_TOKEN_PLAN_SGP_API_KEY",
    "ANTHROPIC_OAUTH_TOKEN",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FEDERATION_RULE_ID",
    "ANTHROPIC_ORGANIZATION_ID",
    "ANTHROPIC_IDENTITY_TOKEN_FILE",
    "ANTHROPIC_SERVICE_ACCOUNT_ID",
    "ANTHROPIC_WORKSPACE_ID",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_BASE_URL",
    "AZURE_OPENAI_RESOURCE_NAME",
    "AZURE_OPENAI_DEPLOYMENT_NAME_MAP",
    "AZURE_OPENAI_API_VERSION",
    "AWS_PROFILE",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_BEARER_TOKEN_BEDROCK",
    "AWS_REGION",
    "AWS_DEFAULT_REGION",
    "AWS_WEB_IDENTITY_TOKEN_FILE",
    "CLOUDFLARE_API_KEY",
    "CLOUDFLARE_ACCOUNT_ID",
    "CLOUDFLARE_GATEWAY_ID",
    "GOOGLE_CLOUD_API_KEY",
    "GOOGLE_CLOUD_PROJECT",
    "GCLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "OPENAI_BASE_URL",
    "ANTHROPIC_BASE_URL",
)

CREDENTIAL_ENV = COMMON_CREDENTIAL_ENV + PI_PROVIDER_ENV

#: Environment variable *families* removed by prefix (AWS container/instance credential sources).
_STRIP_PREFIXES = ("AWS_CONTAINER_CREDENTIALS_",)
_STRIP_UPPER = frozenset(name.upper() for name in CREDENTIAL_ENV)

# A model id is one argv token and never begins with a dash. Pi accepts ``provider/id`` and an optional
# ``:thinking`` suffix; lexical validation keeps an invalid or flag-injecting value out of argv.
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/+\-]{0,159}$")
_PROVIDER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,63}$")
# Session ids: letters, numbers, ``.``, ``_`` and ``-``; must start and end with a letter or number (docs/cli.md).
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._\-]{0,198}[A-Za-z0-9])?$")
_VERSION_RE = re.compile(r"(?<![0-9A-Za-z._-])(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)")

Run = Callable[[list[str]], tuple[int, str, str]]


# --------------------------------------------------------------------------------------------------------- prompt


def prompt_text(prompt_path_or_text: str | os.PathLike[str]) -> str:
    """Return the text to write to Pi's stdin.

    A path-like object is read as UTF-8 (documentation says ``@path`` includes a text file in the first prompt; this
    adapter instead passes the contents on stdin so no prompt/path is an argv element). A plain ``str`` is the prompt
    text. A missing/empty prompt is refused.
    """
    if isinstance(prompt_path_or_text, os.PathLike):
        path = os.fspath(prompt_path_or_text)
        if not isinstance(path, str) or not path:
            raise ValueError(f"invalid prompt path {prompt_path_or_text!r}")
        text = Path(path).read_text(encoding="utf-8")
    elif isinstance(prompt_path_or_text, str):
        text = prompt_path_or_text
    else:
        raise ValueError(f"prompt must be text or a path, got {type(prompt_path_or_text).__name__}")
    if not text.strip():
        raise ValueError("prompt is empty")
    return text


def _validate_prompt(prompt: object) -> str:
    """Validate the prompt source without putting it (or its path) in argv."""
    if isinstance(prompt, os.PathLike):
        value = os.fspath(prompt)
        if not isinstance(value, str) or not value or value.startswith("-"):
            raise ValueError(f"invalid prompt path {prompt!r}")
        return value
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be non-empty text or a path")
    return prompt


# ----------------------------------------------------------------------------------------------------------- argv


def build_argv(prompt_path_or_text: str | os.PathLike[str], *, model: str, cwd: str | os.PathLike[str],
               provider: str | None = None, thinking: str | None = None, system_prompt_path: str | os.PathLike[str] | None = None,
               agent_dir: str | os.PathLike[str] | None = None, session_dir: str | os.PathLike[str] | None = None,
               session_id: str | None = None, tools: tuple[str, ...] | list[str] = DEFAULT_TOOLS,
               offline: bool = True, no_session: bool = False, no_mcp: bool = True, no_approve: bool = True,
               no_context_files: bool = True, no_skills: bool = True, no_prompt_templates: bool = True,
               no_extensions: bool = True, no_themes: bool = True) -> list[str]:
    """Build the documented one-shot ``pi --mode json`` argv for one non-interactive run.

    The task prompt is **not** in argv: JSON mode reads piped stdin as the first prompt. ``cwd`` is validated but
    cannot be an argv flag because Pi documents no working-directory option; the launcher must start the process in
    that directory. ``system_prompt_path`` is the one documented ``--system-prompt <text|path>`` argument, and the
    adapter accepts only a path so an arbitrary instruction string cannot be injected into argv.

    Defaults match the research note's safe launch shape: no project trust (``--no-approve``), no discovered
    context/skills/templates/extensions/themes, no MCP, offline, and only the four default tools.

    Raises :class:`ValueError` for an invalid prompt, model, cwd, provider, thinking level, tool, session id, path or
    non-boolean switch.
    """
    _validate_prompt(prompt_path_or_text)
    model = _validate_model(model)
    _validate_worktree(cwd)
    provider = _validate_optional(provider, "provider", _PROVIDER_RE)
    if thinking is not None and thinking not in THINKING_LEVELS:
        raise ValueError(f"invalid pi thinking level {thinking!r}; supported: {', '.join(THINKING_LEVELS)}")
    session_id = _validate_session_id(session_id)
    tool_list = _validate_tools(tools)
    system_prompt_path = _validate_optional_path(system_prompt_path, "system prompt")
    agent_dir = _validate_optional_path(agent_dir, "agent dir")
    session_dir = _validate_optional_path(session_dir, "session dir")

    for name, value in (("offline", offline), ("no_session", no_session), ("no_mcp", no_mcp),
                        ("no_approve", no_approve), ("no_context_files", no_context_files),
                        ("no_skills", no_skills), ("no_prompt_templates", no_prompt_templates),
                        ("no_extensions", no_extensions), ("no_themes", no_themes)):
        _validate_bool(name, value)

    argv = ["pi", "--mode", "json"]
    if provider is not None:
        argv += ["--provider", provider]
    argv += ["--model", model]
    if thinking is not None:
        argv += ["--thinking", thinking]
    if offline:
        argv.append("--offline")
    if agent_dir is not None:
        argv += ["--agent-dir", agent_dir]
    if session_dir is not None:
        argv += ["--session-dir", session_dir]
    if session_id is not None:
        argv += ["--session-id", session_id]
    if no_session:
        argv.append("--no-session")
    if no_approve:
        argv.append("--no-approve")
    if no_context_files:
        argv.append("--no-context-files")
    if no_skills:
        argv.append("--no-skills")
    if no_prompt_templates:
        argv.append("--no-prompt-templates")
    if no_extensions:
        argv.append("--no-extensions")
    if no_mcp:
        argv.append("--no-mcp")
    if no_themes:
        argv.append("--no-themes")
    if tool_list:
        argv += ["--tools", ",".join(tool_list)]
    if system_prompt_path is not None:
        argv += ["--system-prompt", system_prompt_path]

    _refuse_danger_flags(argv)
    return argv


def _validate_model(value: object) -> str:
    if not isinstance(value, str) or not _MODEL_RE.fullmatch(value):
        raise ValueError(f"invalid pi model {value!r}")
    return value


def _validate_optional(value: object, name: str, pattern: re.Pattern[str]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"invalid pi {name} {value!r}")
    return value


def _validate_session_id(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _SESSION_ID_RE.fullmatch(value):
        raise ValueError(f"invalid pi session id {value!r}")
    return value


def _validate_tools(value: object) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("tools must be a non-empty list or tuple")
    out: list[str] = []
    for tool in value:
        if not isinstance(tool, str) or tool not in TOOLS:
            raise ValueError(f"invalid pi tool {tool!r}; supported: {', '.join(sorted(TOOLS))}")
        out.append(tool)
    return tuple(out)


def _validate_worktree(value: object) -> str:
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"invalid pi cwd {value!r}")
    if value.startswith("-") or any(ord(ch) < 32 for ch in value):
        raise ValueError(f"invalid pi cwd {value!r}")
    return value


def _validate_optional_path(value: object, name: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"invalid pi {name} {value!r}")
    if value.startswith("-") or "\x00" in value or "\n" in value or "\r" in value:
        raise ValueError(f"invalid pi {name} {value!r}")
    return value


def _validate_bool(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean, got {value!r}")
    return value


def _refuse_danger_flags(argv: list[str]) -> None:
    for token in argv:
        lowered = token.lower()
        if lowered in DANGER_FLAGS or lowered.startswith("--dangerously-"):
            raise ValueError(f"refusing to build a Pi command with danger flag {token!r}")


# ---------------------------------------------------------------------------------------------------- environment


def _is_stripped(name: str) -> bool:
    upper = name.upper()
    return upper in _STRIP_UPPER or any(upper.startswith(prefix) for prefix in _STRIP_PREFIXES)


def child_env(base_env: Mapping[str, str] | None) -> dict[str, str]:
    """A copy of *base_env* without every documented provider-key variable; no key is added.

    Removal is case-insensitive on every platform (stricter than Windows needs) and also removes the documented
    ``AWS_CONTAINER_CREDENTIALS_*`` family. ``PATH`` and other non-credential variables are preserved, and a name
    that merely contains a credential name (for example ``MY_OPENAI_API_KEY_BACKUP``) is not removed.
    """
    env = dict(base_env or {})
    for key in list(env):
        if _is_stripped(str(key)):
            del env[key]
    return env


# ---------------------------------------------------------------------------------------------------- route check


def route_check(model: str, routes: Mapping | list | tuple | set | str | None) -> str | None:
    """Refuse a model that is not on a NEXUS-authorized Pi route, or return ``None``.

    ``model`` is the Pi model reference (``provider/id``). ``routes`` is the owner's authorization table, accepted in
    the shapes NEXUS already uses: a provider->descriptor mapping, an ``{"providers": [...]}`` mapping (the
    ``authroute`` shape), or a list/set of provider names. A missing table, a missing provider entry, a bare model or
    any provider outside :data:`AUTHORIZED_CLOUD_PROVIDERS` / :data:`LOCAL_PROVIDERS` is a refusal with one of the
    stable reasons in this module. A local model is authorized only when its entry is not explicitly refused;
    DeepSeek needs an entry that names the existing route/API-key authorization.
    """
    if not isinstance(model, str) or not model.strip():
        return REASON_MISSING_MODEL
    model = model.strip()
    provider, sep, name = model.partition("/")
    if not sep or not provider or not name:
        # Pi would choose a provider itself for a bare id; NEXUS refuses the same way D72 refuses a bare Kilo model.
        return REASON_PROVIDER_REQUIRED
    provider = provider.lower()

    table = _route_table(routes)
    if not table or provider not in table:
        return REASON_MISSING_ROUTE
    entry = table[provider]

    if provider in LOCAL_PROVIDERS:
        return None if not _route_refused(entry) else REASON_ROUTE_NOT_AUTHORIZED
    if provider not in AUTHORIZED_CLOUD_PROVIDERS:
        return REASON_ROUTE_NOT_AUTHORIZED
    return None if _deepseek_route(entry) else REASON_ROUTE_NOT_AUTHORIZED


_ROUTE_META_KEYS = frozenset({"providers", "routes", "allowed", "version", "schema"})


def _route_table(routes: object) -> dict[str, object]:
    """A lower-case provider -> descriptor view; an unreadable/empty table is empty (a refusal)."""
    table: dict[str, object] = {}
    if isinstance(routes, str):
        if routes.strip():
            table[routes.strip().lower()] = True
        return table
    if isinstance(routes, Mapping):
        providers = routes.get("providers")
        if isinstance(providers, (list, tuple, set)):
            for item in providers:
                if isinstance(item, str) and item.strip():
                    table[item.strip().lower()] = True
        nested = routes.get("routes")
        if isinstance(nested, Mapping):
            for key, value in nested.items():
                if isinstance(key, str) and key.strip():
                    table.setdefault(key.strip().lower(), value)
        for key, value in routes.items():
            if isinstance(key, str) and key.lower() not in _ROUTE_META_KEYS:
                table.setdefault(key.strip().lower(), value)
        return table
    if isinstance(routes, (list, tuple, set)):
        for item in routes:
            if isinstance(item, str) and item.strip():
                table[item.strip().lower()] = True
            elif isinstance(item, Mapping):
                name = item.get("provider") or item.get("name")
                if isinstance(name, str) and name.strip():
                    table[name.strip().lower()] = dict(item)
        return table
    return table


def _route_refused(entry: object) -> bool:
    if entry is None or entry is False:
        return True
    if entry is True:
        return False
    if isinstance(entry, Mapping):
        for key in ("authorized", "allowed", "enabled"):
            if entry.get(key) is False:
                return True
        if entry.get("unauthorized") is True:
            return True
        return False
    if isinstance(entry, str):
        return entry.strip().lower() in {"", "false", "no", "none", "denied", "refused", "disabled",
                                          "blocked", "unconfigured"}
    return True


_DEEPSEEK_ROUTE_TOKENS = frozenset({"deepseek", "existing", "existing_route", "api_key", "apikey", "authorized",
                                    "allowed", "subscription"})


def _deepseek_route(entry: object) -> bool:
    if entry is None or entry is False:
        return False
    if entry is True:
        return True
    if isinstance(entry, Mapping):
        for key in ("authorized", "allowed", "enabled"):
            if entry.get(key) is True:
                return True
        for key in ("route", "auth", "auth_route", "provider", "mode"):
            value = entry.get(key)
            if isinstance(value, str) and value.strip().lower() in _DEEPSEEK_ROUTE_TOKENS:
                return True
        return False
    if isinstance(entry, str):
        return entry.strip().lower() in _DEEPSEEK_ROUTE_TOKENS
    return False


# --------------------------------------------------------------------------------------------------------- detect


def detect(which: Callable[[str], str | None] = shutil.which, run: Run | None = None) -> dict:
    """Locate ``pi`` and read its version through injected tools.

    ``which("pi")`` decides presence; ``run(["pi", "--version"])`` provides the version. Tests inject both and never
    launch Pi. A found executable with an unreadable version reports ``version: None`` and
    ``reason: "version_probe_failed"``; a missing executable reports ``{"found": False}`` and runs nothing.
    """
    if not callable(which):
        raise ValueError("which must be callable")
    try:
        found = which("pi")
    except OSError:
        found = None
    if not found:
        return {"found": False, "path": None, "version": None}

    path = os.fspath(found)
    if not isinstance(path, str):
        path = str(path)
    runner = run or _default_run
    version = None
    try:
        result = runner(["pi", "--version"])
    except OSError:
        result = None
    if isinstance(result, tuple) and len(result) == 3:
        _returncode, stdout, stderr = result
        match = _VERSION_RE.search(_output_text(stdout) + "\n" + _output_text(stderr))
        if match:
            version = match.group(1)
    detected = {"found": True, "path": path, "version": version}
    if version is None:
        detected["reason"] = "version_probe_failed"
    return detected


def _output_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value if isinstance(value, str) else ""


def _default_run(argv: list[str]) -> tuple[int, str, str]:
    """Production runner boundary. It is never reached by the tests, which inject their own runner."""
    try:
        completed = subprocess.run(
            argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=10, check=False, env=child_env(os.environ),
        )
        return completed.returncode, completed.stdout or "", completed.stderr or ""
    except (OSError, subprocess.SubprocessError):
        return 1, "", ""
