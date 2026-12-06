"""Codex CLI adapter groundwork without authentication (R4D; APPR4 §3; DECISIONS D90).

The pinned research note is ``docs/research/codex.md`` (Codex 0.174.0, tag ``rust-v0.174.0``). This module is
deliberately small and side-effect free:

* :func:`build_argv` builds the ``codex exec --json`` command line. It validates every value that enters the
  argument list, refuses unknown model/effort strings instead of translating them, and has no code path that can
  emit a danger/bypass flag.
* :func:`child_env` returns a copy of the caller's environment with the OpenAI credential selectors removed. It
  never reads the process environment and never adds a key.
* :func:`auth_status` classifies ``codex login status`` through an injected runner. Only the ChatGPT route is
  legitimate; an API-key login is reported with ``refusal == "api_key_route_not_authorized"``. Credential file
  contents are never read.
* :func:`detect` locates ``codex`` with an injected ``which`` callable and reads the version with an injected
  runner.

No test launches Codex. No provider is called and no credential value is accepted, stored or returned.

Deliberate limits (recorded in ``reports/R4D.md``): the adapter is not wired into dispatch, and the ``-o`` output
file and ``--ignore-user-config`` neutralisation recommended by the research draft are not part of the task's
documented invocation. The principal wires those after native qualification.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping

#: Reasoning-effort tokens in the pinned source enum (``codex-rs`` ``ReasoningEffort``). The note states that a
#: given model may accept only a subset; NEXUS must take the per-model list from ``model/list`` before a live run.
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent", "custom")

#: Source enum default.
DEFAULT_EFFORT = "medium"

#: Credential selectors removed from every Codex child environment. Names only; values are never inspected.
CREDENTIAL_ENV = ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")

#: Flags the adapter must never emit (research note §6). ``--full-auto`` is no longer supported by Codex.
DANGER_FLAGS = frozenset({
    "--dangerously-bypass-approvals-and-sandbox",
    "--dangerously-bypass-hook-trust",
    "--yolo",
    "--full-auto",
    "--danger-full-access",
})

_STRIP_UPPER = frozenset(name.upper() for name in CREDENTIAL_ENV)

# A model id is one argv token and never begins with a dash. The exact catalogue is provider-side and unverified
# on this host; lexical validation is what keeps an invalid or flag-injecting value out of argv.
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/+\-]{0,127}$")

# A resume id is a thread id/name token; ``--last`` is handled separately as the documented selector.
_RESUME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,199}$")

_VERSION_RE = re.compile(r"(?<![0-9A-Za-z._-])(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)")

# Stable marker sets for ``codex login status`` output. Codex is not installed on this host, so classification is
# intentionally conservative: only a recognised marker yields a route, and anything else is ``unknown``.
_NONE_MARKERS = (
    "not logged in",
    "logged out",
    "no credentials",
    "no account",
    "not signed in",
    "not authenticated",
    "unauthenticated",
    "login required",
)
_API_KEY_RE = re.compile(r"\bapi[\s_-]?key\b")
_CHATGPT_MARKERS = ("chatgpt", "chat gpt")

Run = Callable[[list[str]], tuple[int, str, str]]


# --------------------------------------------------------------------------------------------------------- argv


def build_argv(model: str, effort: str, worktree: str | os.PathLike[str],
               prompt_via_stdin: bool = True, resume: str | None = None,
               ephemeral: bool = False) -> list[str]:
    """Build the ``codex exec --json`` argv for one non-interactive run.

    Order (the order the note documents): ``exec --json``, ``--sandbox workspace-write``, ``-m <model>``,
    ``-c model_reasoning_effort=<effort>``, ``--cd <worktree>``, optional ``--ephemeral``, optional
    ``resume <id>``, and the ``-`` prompt placeholder that reads instructions from stdin. Options precede
    ``resume`` because the note says ``--cd``/``--sandbox`` must appear before the subcommand to override the
    saved values. The prompt text itself is never an argv element.

    Raises :class:`ValueError` for an invalid model, effort, worktree, resume id or non-boolean switch.
    """
    model = _validate_model(model)
    if effort not in EFFORTS:
        raise ValueError(f"invalid codex reasoning effort {effort!r}; supported: {', '.join(EFFORTS)}")
    worktree = _validate_worktree(worktree)
    prompt_via_stdin = _validate_bool("prompt_via_stdin", prompt_via_stdin)
    ephemeral = _validate_bool("ephemeral", ephemeral)
    resume = _validate_resume(resume)

    argv = [
        "codex", "exec", "--json",
        "--sandbox", "workspace-write",
        "-m", model,
        "-c", f"model_reasoning_effort={effort}",
        "--cd", worktree,
    ]
    if ephemeral:
        argv.append("--ephemeral")
    if resume is not None:
        argv += ["resume", resume]
    if prompt_via_stdin:
        argv.append("-")

    _refuse_danger_flags(argv)
    return argv


def _validate_model(value: object) -> str:
    if not isinstance(value, str) or not _MODEL_RE.fullmatch(value):
        raise ValueError(f"invalid codex model {value!r}")
    return value


def _validate_worktree(value: object) -> str:
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"invalid codex worktree {value!r}")
    if value.startswith("-") or any(ord(ch) < 32 for ch in value):
        raise ValueError(f"invalid codex worktree {value!r}")
    return value


def _validate_bool(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean, got {value!r}")
    return value


def _validate_resume(value: object) -> str | None:
    if value is None:
        return None
    if value == "--last":  # the documented newest-session selector, allowed exactly
        return value
    if not isinstance(value, str) or not _RESUME_RE.fullmatch(value):
        raise ValueError(f"invalid codex resume id {value!r}")
    return value


def _refuse_danger_flags(argv: list[str]) -> None:
    for token in argv:
        lowered = token.lower()
        if lowered in DANGER_FLAGS or lowered.startswith("--dangerously-"):
            raise ValueError(f"refusing to build a Codex command with danger flag {token!r}")


# ---------------------------------------------------------------------------------------------------- environment


def child_env(base_env: Mapping[str, str] | None) -> dict[str, str]:
    """A copy of *base_env* without the OpenAI credential selectors; no key is added.

    Removal is case-insensitive on every platform. That is stricter than Windows needs, but a leaked credential
    must not survive because a caller supplied a differently cased key on a case-sensitive host.
    """
    env = dict(base_env or {})
    for key in list(env):
        if str(key).upper() in _STRIP_UPPER:
            del env[key]
    return env


# ----------------------------------------------------------------------------------------------------------- auth


def auth_status(run: Run) -> dict:
    """Run ``codex login status`` through *run* and classify the active authentication route.

    Returns ``{"route": "chatgpt"|"api_key"|"none"|"unknown", "refusal": str|None}``. Only a ChatGPT login is
    usable by NEXUS; an API-key login carries ``refusal = "api_key_route_not_authorized"``. The runner's output
    is never returned, logged or stored (it can contain a key), and credential file contents are never read.
    """
    if not callable(run):
        raise ValueError("run must be callable")
    try:
        result = run(["codex", "login", "status"])
    except OSError:
        return {"route": "unknown", "refusal": None}

    if not isinstance(result, tuple) or len(result) != 3:
        return {"route": "unknown", "refusal": None}
    returncode, stdout, stderr = result
    text = (_output_text(stdout) + "\n" + _output_text(stderr)).lower()

    if any(marker in text for marker in _NONE_MARKERS):
        return {"route": "none", "refusal": None}
    if not isinstance(returncode, int) or isinstance(returncode, bool) or returncode != 0:
        # The documented contract is exit 0 when logged in. A failure without a "not logged in" message is not
        # enough evidence to claim any route.
        return {"route": "unknown", "refusal": None}
    if _API_KEY_RE.search(text):
        return {"route": "api_key", "refusal": "api_key_route_not_authorized"}
    if any(marker in text for marker in _CHATGPT_MARKERS):
        return {"route": "chatgpt", "refusal": None}
    return {"route": "unknown", "refusal": None}


def _output_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value if isinstance(value, str) else ""


# --------------------------------------------------------------------------------------------------------- detect


def detect(which: Callable[[str], str | None] = shutil.which, run: Run | None = None) -> dict:
    """Locate ``codex`` and read its version through injected tools.

    ``which("codex")`` decides presence; ``run(["codex", "--version"])`` provides the version. Tests inject both
    and never launch Codex. A found executable with unreadable output reports ``version: None``.
    """
    if not callable(which):
        raise ValueError("which must be callable")
    try:
        found = which("codex")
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
        result = runner(["codex", "--version"])
    except OSError:
        result = None
    if isinstance(result, tuple) and len(result) == 3:
        _returncode, stdout, stderr = result
        match = _VERSION_RE.search(_output_text(stdout) + "\n" + _output_text(stderr))
        if match:
            version = match.group(1)
    return {"found": True, "path": path, "version": version}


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
