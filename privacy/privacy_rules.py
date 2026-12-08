"""Shared confidentiality rules for agent tool calls.

One rule table consumed by both development environments: the Claude Code PreToolUse hook and the Kilo
plugin both call :mod:`content_free`, which calls these functions. Nothing here talks to a provider or reads
project content.

All installation-specific values come from the guard configuration (see ``guard_config()``):
``protected_roots.json`` beside this file (local, gitignored), or the file named by ``ADCC_PRIVACY_CONFIG``,
else the committed ``protected_roots.example.json``.

Rules:

* a directory containing ``.content-protected`` at any depth above a referenced path is protected;
* every path matching a configured ``protected_path_patterns`` regex is protected (e.g. real-source
  qualification roots);
* optional sqlite rule: a directory holding the configured database whose stored source-root column is not
  under an allow-listed synthetic marker is protected (only that column is read, read-only, fail closed);
* an unwrapped application/native command (configured ``app_command_patterns``, CDP/WebView2 automation
  scripts) that touches a protected location is refused;
* recursive enumeration and copying of the user profile root, ``Documents``, ``Desktop``, ``Downloads`` or
  ``OneDrive*`` is refused, wrapped or not;
* an authorised corpus is returned only after its ``SHA256SUMS`` verify.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: Local, gitignored registry of real authorised corpora. Only the synthetic example is committed.
CORPORA_FILE = HERE / "authorized_corpora.json"
CORPORA_EXAMPLE = HERE / "authorized_corpora.example.json"
CONFIG_ENV = "ADCC_PRIVACY_CONFIG"
CONFIG_FILE = HERE / "protected_roots.json"
CONFIG_EXAMPLE = HERE / "protected_roots.example.json"

MARKER_NAME = ".content-protected"

_MAX_CANDIDATES = 200
_MAX_SCRIPT_BYTES = 2_000_000

_QUOTED = re.compile(r'"([^"]*)"|\'([^\']*)\'')
_SPLIT = re.compile(r"[\s,;|&()\[\]{}<>`]+")
_DRIVE = re.compile(r"^[A-Za-z]:[/\\]")

_CONFIG_CACHE: dict[str, tuple[float, dict]] = {}


def config_file() -> Path:
    env = os.environ.get(CONFIG_ENV)
    if env:
        return Path(env)
    return CONFIG_FILE if CONFIG_FILE.is_file() else CONFIG_EXAMPLE


def guard_config() -> dict:
    """The guard configuration (cached per file modification time)."""
    path = config_file()
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return {}
    cached = _CONFIG_CACHE.get(str(path))
    if cached and cached[0] == stamp:
        return cached[1]
    data = json.loads(path.read_text(encoding="utf-8"))
    _CONFIG_CACHE[str(path)] = (stamp, data)
    return data


#: Recursive enumeration forms. ``-Depth N`` recurses too, PowerShell accepts any unambiguous parameter
#: prefix (``-rec``), ``ls`` flags combine (``-lR``) and ``tree`` walks the whole tree.
_ENUM_MARKER = re.compile(
    r"(?:\bget-childitem\b|\bgci\b)[^\n;|]*?"
    r"-(?:r(?:e(?:c(?:u(?:r(?:s(?:e)?)?)?)?)?)?|de(?:p(?:t(?:h)?)?)?)\b"
    r"|\bdir\b[^\n;|]*?/s\b"
    r"|\bfind(?:\.exe)?\s"
    r"|\bls\b[^\n;|]*\s-r\b"
    r"|\bls\b[^\n;|]*\s-(?-i:[A-Za-z]*R[A-Za-z]*)\b"
    r"|(?:^|[\s;&|(\"'])tree(?:\.com)?\s"
    r"|\bos\.walk\s*\("
    r"|\.rglob\s*\("
    r"|\.glob\s*\(\s*['\"][^'\"]*\*\*"
    r"|\bglob\.(?:glob|iglob)\s*\(\s*['\"][^'\"]*\*\*"
    r"|\bscandir\s*\("
    # D114 (2026-12-07 incident): recursive content searches walk a tree just like a listing does.
    r"|(?:^|[\s;&|(\"'])rg(?:\.exe)?(?=\s|$)"
    r"|\bgrep\b[^\n;|]*\s-(?:[A-Za-z]*[rR][A-Za-z]*|-recursive)\b"
    r"|\bfindstr\b[^\n;|]*\s/s\b"
    r"|\bselect-string\b[^\n;|]*-r(?:e(?:c(?:u(?:r(?:s(?:e)?)?)?)?)?)?\b",
    re.I | re.S,
)

#: D133: the tailscale CLI, in any spelling an agent shell could use (path, .exe, quoted, after an operator).
TAILSCALE_CLI = re.compile(r"(?:^|[\s;&|(\"'/\\])tailscale(?:\.exe)?(?=[\s\"';&|)]|$)", re.I)

#: Copying a user-folder tree.
_COPY_MARKER = re.compile(
    r"\bcopy-item\b|\bcopytree\s*\(|\bshutil\.copy\w*\s*\(|\brobocopy\b|\bxcopy\b|\bcp\s|\bcopy\s",
    re.I,
)

#: Explicit home references have no literal path to classify.
_HOME_SHORTHAND = re.compile(
    r"path\.home\s*\(|expanduser\s*\(\s*['\"]~"
    r"|%userprofile%|\$home\b|\$env:userprofile"
    r"|os\.environ(?:\.get)?\s*\(\s*['\"]userprofile",
    re.I,
)


# --------------------------------------------------------------------- paths
def norm_text(text: str) -> str:
    """Slash-normalised, lower-case form used by every matcher."""
    value = text.replace("\\\\", "/").replace("\\", "/")
    value = re.sub(r"(?i)^/([a-z])/", r"\1:/", value)
    value = re.sub(r"(?i)(?<=[\s\"'=(])/([a-z])/", r"\1:/", value)
    return value.lower()


def _expand_value(value: str) -> str:
    text = value.strip().strip("\"'")

    def env(match: re.Match) -> str:
        return os.environ.get(match.group(1), "")

    text = re.sub(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", env, text, flags=re.I)
    text = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", env, text)
    if re.search(r"\$home\b", text, re.I) and not os.environ.get("HOME"):
        text = re.sub(r"\$home\b", os.environ.get("USERPROFILE", "~"), text, flags=re.I)
    text = re.sub(
        r"\$([A-Za-z_][A-Za-z0-9_]*)",
        lambda m: os.environ.get(m.group(1), m.group(0)),
        text,
    )
    text = os.path.expandvars(os.path.expanduser(text))
    if re.match(r"^/([A-Za-z])/", text):
        text = text[1].upper() + ":" + text[2:]
    return text


def _to_path(value: str, cwd: str | None = None) -> Path | None:
    expanded = _expand_value(value)
    if not expanded:
        return None
    try:
        path = Path(expanded)
    except (OSError, ValueError):
        return None
    if not path.is_absolute() and cwd:
        base = _expand_value(cwd)
        if base:
            path = Path(base) / path
    return path


def _strip_glob(path: Path) -> Path:
    while path.parent != path and any(ch in path.name for ch in "*?["):
        path = path.parent
    return path


def _ancestors(path: Path):
    current = path
    for _ in range(64):
        yield current
        parent = current.parent
        if parent == current:
            return
        current = parent


def _clean_token(token: str) -> str:
    token = token.strip().strip("\"'")
    token = token.lstrip("-")
    if "=" in token and not token.startswith("/"):
        token = token.split("=", 1)[1]
    token = token.rstrip(".,;:)]}")
    return token.strip()


def _looks_path(token: str) -> bool:
    if not token or len(token) > 4096:
        return False
    if _DRIVE.match(token):
        return True
    if token.startswith(("/", "~", "./", "../", "%", "$")):
        return True
    return "/" in token or "\\" in token


def path_candidates(text: str) -> list[str]:
    """Path-like tokens in a command, argument or script (best effort)."""
    if not text:
        return []
    found: list[str] = []
    for match in _QUOTED.finditer(text):
        value = match.group(1) or match.group(2) or ""
        found.append(value)
        found.extend(_SPLIT.split(value))
    remainder = _QUOTED.sub(" ", text)
    found.extend(_SPLIT.split(remainder))
    cleaned: list[str] = []
    for token in found:
        candidate = _clean_token(token)
        if _looks_path(candidate) and candidate not in cleaned:
            cleaned.append(candidate)
        if len(cleaned) >= _MAX_CANDIDATES:
            break
    return cleaned


# ------------------------------------------------------------------- markers
def mark_protected(path: str | os.PathLike[str]) -> Path:
    """Create ``.content-protected`` in PATH (or its parent for a file)."""
    target = Path(path)
    if target.suffix and not target.is_dir():
        target = target.parent
    target.mkdir(parents=True, exist_ok=True)
    marker = target / MARKER_NAME
    marker.write_text("content-protected directory (privacy guard)\n", encoding="utf-8", newline="\n")
    return marker


def marker_above(value: str | os.PathLike[str], cwd: str | None = None) -> Path | None:
    path = _to_path(str(value), cwd)
    if path is None:
        return None
    path = _strip_glob(path)
    for current in _ancestors(path):
        if (current / MARKER_NAME).is_file():
            return current
    return None


# -------------------------------------------------------------------- sqlite (optional rule)
_DB_CACHE: dict[str, tuple[float, list[str | None] | None]] = {}


def _sqlite_rule() -> dict | None:
    rule = guard_config().get("sqlite_rule") or {}
    return rule if rule.get("db_name") and rule.get("query") else None


def _read_source_roots(db: Path, query: str) -> list[str | None] | None:
    try:
        stamp = db.stat().st_mtime
    except OSError:
        return None
    cached = _DB_CACHE.get(str(db))
    if cached and cached[0] == stamp:
        return cached[1]
    try:
        uri = db.resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=1.0)
        try:
            rows = con.execute(query).fetchall()
        finally:
            con.close()
        roots = [row[0] for row in rows]
    except (sqlite3.Error, OSError):
        roots = None
    _DB_CACHE[str(db)] = (stamp, roots)
    return roots


def is_synthetic_source(source_root: str | None) -> bool:
    if not source_root:
        return True
    rule = _sqlite_rule() or {}
    text = norm_text(str(source_root))
    return any(marker.lower() in text for marker in rule.get("synthetic_source_markers", []))


def sqlite_protects(value: str | os.PathLike[str], cwd: str | None = None) -> bool:
    rule = _sqlite_rule()
    if rule is None:
        return False
    path = _to_path(str(value), cwd)
    if path is None:
        return False
    path = _strip_glob(path)
    if path.is_dir():
        start = path
    elif path.is_file():
        start = path.parent
    else:
        start = path.parent if path.suffix else path
    for current in _ancestors(start):
        db = current / rule["db_name"]
        if not db.is_file():
            continue
        roots = _read_source_roots(db, rule["query"])
        if roots is None:
            return True
        if any(not is_synthetic_source(root) for root in roots):
            return True
    return False


# ----------------------------------------------------------- protected patterns
def _pattern_list(key: str) -> list[re.Pattern]:
    return [re.compile(p, re.I) for p in guard_config().get(key, []) or []]


def additional_protected_hit(text: str, cwd: str | None = None) -> str | None:
    """Marker, pattern or sqlite rule hit for TEXT (None when clean)."""
    if not text and not cwd:
        return None
    normalised = norm_text(text or "")
    patterns = _pattern_list("protected_path_patterns")
    if any(p.search(normalised) for p in patterns):
        return "a protected path pattern"
    if cwd and any(p.search(norm_text(cwd)) for p in patterns):
        return "a protected path pattern"
    for candidate in path_candidates(text or ""):
        if marker_above(candidate, cwd) is not None:
            return "a directory marked .content-protected"
        if sqlite_protects(candidate, cwd):
            return "a directory whose stored runs use a non-synthetic source root"
    if cwd:
        if marker_above(cwd) is not None:
            return "a directory marked .content-protected"
        if sqlite_protects(cwd):
            return "a directory whose stored runs use a non-synthetic source root"
    return None


# --------------------------------------------------------- user-folder rules
def _user_roots() -> list[Path]:
    home = Path.home()
    roots = [home / "Documents", home / "Desktop", home / "Downloads"]
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(name)
        if value:
            roots.append(Path(value))
    try:
        roots.extend(home.glob("OneDrive*"))
    except OSError:
        pass
    unique: dict[str, Path] = {}
    for root in roots:
        unique.setdefault(norm_text(str(root)), root)
    return list(unique.values())


def user_target(value: str | os.PathLike[str], cwd: str | None = None) -> str | None:
    """Return a generic reason when VALUE is a user folder/profile root."""
    path = _to_path(str(value), cwd)
    if path is None:
        return None
    path = _strip_glob(path)
    text = norm_text(str(path)).rstrip("/")
    home = norm_text(str(Path.home())).rstrip("/")
    if text == home:
        return "the user profile root"
    if re.fullmatch(r"[a-z]:", text):  # D114: a drive root holds every profile
        return "a drive root"
    if re.fullmatch(r"[a-z]:/users(?:/[^/]+)?", text):
        return "the Users folder or a user profile root"
    for root in _user_roots():
        base = norm_text(str(root)).rstrip("/")
        if text == base or text.startswith(base + "/"):
            return "a user folder (Documents/Desktop/Downloads/OneDrive)"
    return None


def recursive_enumeration_hit(text: str, cwd: str | None = None) -> str | None:
    if not text or not _ENUM_MARKER.search(text):
        return None
    targets = path_candidates(text)
    if _HOME_SHORTHAND.search(text):
        targets.append(str(Path.home()))
    if not targets and cwd:
        targets = [cwd]
    for target in targets:
        reason = user_target(target, cwd)
        if reason:
            return "recursive enumeration of " + reason
    return None


def copy_hit(text: str, cwd: str | None = None) -> str | None:
    if not text or not _COPY_MARKER.search(text):
        return None
    targets = path_candidates(text)
    if _HOME_SHORTHAND.search(text):
        targets.append(str(Path.home()))
    if not targets and cwd:
        targets = [cwd]
    for target in targets:
        reason = user_target(target, cwd)
        if reason:
            return "copying from " + reason
    return None


def _program_scripts(command: str) -> list[str]:
    """The executable scripts a shell command actually runs (not arguments)."""
    text = command or ""
    match = re.search(
        r"content_free\.py['\"]?\s+run\s+(?:--raw-out\s+(?:\"[^\"]+\"|'[^']+'|\S+)\s+)?--\s+(.*)$",
        text,
        re.I | re.S,
    )
    rest = match.group(1) if match else text
    tokens = [token for token in _SPLIT.split(rest) if token]
    if not tokens:
        return []
    index = 0
    executable = Path(tokens[0].strip("\"'"))
    if executable.name.lower() in {"python", "python.exe", "python3", "python3.exe", "py", "py.exe"}:
        index = 1
        if index >= len(tokens) or tokens[index].startswith("-"):
            return []
        executable = Path(tokens[index].strip("\"'"))
    elif executable.name.lower() in {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}:
        for position, token in enumerate(tokens):
            if token.lower() in {"-file", "-f"} and position + 1 < len(tokens):
                executable = Path(tokens[position + 1].strip("\"'"))
                break
        else:
            return []
    if executable.suffix.lower() not in {".py", ".ps1", ".psm1", ".sh", ".bat", ".cmd", ".js", ".mjs", ".cjs", ".ts"}:
        return []
    return [str(executable)]


def scripts_user_folder_operations(command: str, cwd: str | None) -> str | None:
    """Refuse a script the command runs that enumerates/copies user folders."""
    guard_modules = {"content_free.py", "privacy_rules.py"}
    for raw in _program_scripts(command):
        path = Path(raw)
        if not path.is_absolute() and cwd:
            path = Path(cwd) / path
        try:
            if path.name.lower() in guard_modules:
                head = path.read_text(encoding="utf-8", errors="ignore")[:400].lower()
                if "content_free" in head:
                    continue
            if not path.is_file() or path.stat().st_size > _MAX_SCRIPT_BYTES:
                continue
            source = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hit = recursive_enumeration_hit(source) or copy_hit(source)
        if hit:
            return hit + " (inside a script the command runs)"
    return None


def listing_hit(tool: str, args: dict, cwd: str | None = None) -> str | None:
    """Broad listing/search of a user folder is refused for every front end."""
    tool_l = str(tool).lower()
    if tool_l not in {"glob", "grep", "list", "ls", "search", "file_search"}:
        return None
    values = [
        args.get(key)
        for key in ("path", "file_path", "pattern", "glob", "include", "cwd")
        if isinstance(args.get(key), str)
    ]
    targets = [value for value in values if _looks_path(value)]
    if not targets and cwd:
        targets = [cwd]
    if _HOME_SHORTHAND.search(" ".join(values)):
        targets.append(str(Path.home()))
    for target in targets:
        reason = user_target(target, cwd)
        if reason:
            return "broad listing of " + reason
    return None


# ------------------------------------------------------------ native commands
_CDP_SCRIPT = re.compile(
    r"(?:^|[\s/\\\"'])(?:cdp|webview2?|remote[-_]?debug\w*|devtools)"
    r"[^/\s\"']*\.(?:py|ps1|psm1|js|mjs|cjs|ts)\b",
    re.I,
)


def is_application_command(command: str) -> bool:
    """True for the configured application executables/bridges and CDP/WebView2 automation scripts."""
    text = command or ""
    if _CDP_SCRIPT.search(text):
        return True
    return any(p.search(text) for p in _pattern_list("app_command_patterns"))


# ------------------------------------------------------------ corpus allow-list
class CorpusAuthorizationError(RuntimeError):
    """An alias is unknown, unregistered or fails its SHA256SUMS check."""


def authorized_corpora() -> dict:
    if not CORPORA_FILE.is_file():
        raise CorpusAuthorizationError(
            "local authorised-corpus registry is absent: copy "
            "authorized_corpora.example.json to authorized_corpora.json and fill the real roots"
        )
    try:
        data = json.loads(CORPORA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CorpusAuthorizationError(f"authorised corpus file unreadable: {type(exc).__name__}") from exc
    return data if isinstance(data, dict) else {}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def authorized_corpus(alias: str) -> Path:
    """Return ALIAS's root only after every ``SHA256SUMS`` entry verifies."""
    data = authorized_corpora()
    entry = data.get(alias)
    if not isinstance(entry, dict):
        raise CorpusAuthorizationError(f"alias {alias!r} is not registered")
    if entry.get("sha256sums") is not True:
        raise CorpusAuthorizationError(f"alias {alias!r} does not require SHA256SUMS")
    root_value = entry.get("root")
    if not isinstance(root_value, str) or not root_value.strip():
        raise CorpusAuthorizationError(f"alias {alias!r} has no registered root")
    if root_value.strip().startswith("<"):
        raise CorpusAuthorizationError(
            f"alias {alias!r} is only a placeholder; fill its root in the local registry"
        )
    root = _to_path(root_value)
    if root is None or not root.is_dir():
        raise CorpusAuthorizationError(f"alias {alias!r} root is not a directory")
    sums = root / "SHA256SUMS"
    if not sums.is_file():
        raise CorpusAuthorizationError(f"alias {alias!r} has no SHA256SUMS")
    try:
        lines = sums.read_text(encoding="utf-8", errors="strict").splitlines()
    except (OSError, UnicodeError) as exc:
        raise CorpusAuthorizationError(f"alias {alias!r} SHA256SUMS unreadable") from exc
    verified = 0
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise CorpusAuthorizationError(f"alias {alias!r} has a malformed SHA256SUMS line")
        expected, name = parts[0].upper(), parts[1].strip()
        if not re.fullmatch(r"[0-9A-F]{64}", expected):
            raise CorpusAuthorizationError(f"alias {alias!r} has a malformed digest")
        target = (root / name).resolve()
        if target != root.resolve() and root.resolve() not in target.parents:
            raise CorpusAuthorizationError(f"alias {alias!r} SHA256SUMS escapes the root")
        if not target.is_file():
            raise CorpusAuthorizationError(f"alias {alias!r} SHA256SUMS lists a missing file")
        if _sha256(target).upper() != expected:
            raise CorpusAuthorizationError(f"alias {alias!r} SHA256SUMS mismatch")
        verified += 1
    if verified == 0:
        raise CorpusAuthorizationError(f"alias {alias!r} SHA256SUMS is empty")
    return root
