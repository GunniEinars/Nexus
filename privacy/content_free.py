"""Content-free probe guard and output sanitizer for agent sessions.

Agent tool output is sent to the model provider. Real source material (confidential documents, installed
application data, acceptance work directories, agent session stores, raw worker transcripts) must never reach
it as text. This module enforces that *before* output reaches model context:

* ``guard``: a tool call that references a protected location (see the guard configuration
  ``protected_roots.json``) is refused unless it is a single wrapped invocation
  ``python <privacy>/content_free.py run -- <program> <args...>``. File reads, searches and listings of
  protected locations are always refused (file names can carry confidential identifiers). A command that
  runs a script file which itself references a protected location is treated the same way.
* ``run``: executes the program without a shell and prints its output through the sanitizer;
  ``--raw-out FILE`` additionally keeps the unfiltered output in a local file that must not be opened in an
  agent session.
* sanitizer: keeps numbers, hashes, booleans, configured family codes and words that are code identifiers of
  the configured repository (``identifier_vocab.json``, built locally); every other word (titles, names,
  paths, file names, any non-ASCII word) is replaced by ``<.>``.

Entry points:
  content_free.py run [--raw-out FILE] -- PROGRAM [ARGS...]
  content_free.py filter                      (stdin -> sanitized stdout)
  content_free.py hook-claude                 (Claude Code PreToolUse hook)
  content_free.py check-json                  (Kilo plugin: {"tool","args"} -> verdict)
  content_free.py authorized-corpus ALIAS     (verify a registered corpus)
  content_free.py mark-protected PATH         (create .content-protected)
  content_free.py build-vocab                 (rebuild the identifier vocabulary from vocab_sources)
  content_free.py selftest
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOCAB_FILE = HERE / "identifier_vocab.json"  # local, gitignored (derived from the configured repository)
MASK = "<.>"

try:
    import privacy_rules
except ImportError:  # loaded by file path from tests
    sys.path.insert(0, str(HERE))
    import privacy_rules

WRAPPED = re.compile(
    # The interpreter may be a quoted path with spaces.
    r"""^\s*(?:&\s*)?(?:"[^"]*python(?:3)?(?:\.exe)?"|'[^']*python(?:3)?(?:\.exe)?'|[^\s"']*python(?:3)?(?:\.exe)?)\s+"""
    r"""(?:"[^"]*content_free\.py"|'[^']*content_free\.py'|[^\s"']*content_free\.py)\s+run\s"""
    r"""(?:\s*--raw-out\s+("[^"]+"|'[^']+'|\S+))?\s*--\s""",
    re.I,
)
CD_PREFIX = re.compile(r"""^\s*cd\s+("[^"]+"|'[^']+'|[^\s;&|]+)\s*(?:&&|;)\s*""")
SHELL_META = re.compile(r"[;|`\n\r<>]|&&|\$\(|\$\{|%[A-Za-z_]+%")
SCRIPT_TOKEN = re.compile(r"""["']?([^\s"']+\.(?:py|ps1|psm1|sh|bat|cmd|js|mjs|cjs|ts|sql))["']?""", re.I)
DEFAULT_SOURCE_EXTENSIONS = ["pdf", "dwg", "dxf", "docx", "xlsx", "xlsm", "doc", "xls", "ifc"]

KEEP_WORDS = {
    "true", "false", "none", "null", "ok", "pass", "passed", "fail", "failed", "error",
    "errors", "warning", "skipped", "xfail", "xpassed", "total", "count", "pages", "page",
    "sheets", "files", "rows", "findings", "yes", "no", "min", "max", "mean", "median",
    "sec", "ms", "mb", "kb", "gb", "in", "of", "and", "or", "not", "the", "a", "to", "on",
    "per", "with", "without", "by", "is", "are", "was", "at", "from", "for", "new", "lost",
    "gained", "same", "changed", "missing", "added", "removed", "before", "after",
    "traceback", "exception", "line", "file", "exit", "code", "status", "selected",
}
DEFAULT_FAMILY = r"\b(?:R-[A-Z]{1,2}\d{0,2}|[A-Z]{2,6}-\d+[A-Z]?(?:-[A-Z0-9]+)*)\b"
TOKEN = re.compile(r"[^\W\d_](?:[^\W_]|_)*|_\w*|\d+(?:[.,]\d+)*", re.UNICODE)
HEX = re.compile(r"^[0-9a-fA-F]{7,64}$")


def _cfg() -> dict:
    return privacy_rules.guard_config()


def _source_ext() -> re.Pattern:
    exts = _cfg().get("source_file_extensions") or DEFAULT_SOURCE_EXTENSIONS
    return re.compile(r"\.(" + "|".join(re.escape(e) for e in exts) + r")\b", re.I)


def _family() -> re.Pattern:
    return re.compile(_cfg().get("family_code_pattern") or DEFAULT_FAMILY)


# --------------------------------------------------------------------------- roots
def _expand(p: str) -> str:
    p = os.path.expandvars(os.path.expanduser(p))
    return os.path.normcase(os.path.normpath(p)).replace("\\", "/").rstrip("/")


def protected_roots() -> list[str]:
    roots = []
    for entry in _cfg().get("roots", []):
        if str(entry).strip().startswith("<"):
            continue  # placeholder in the example configuration
        e = _expand(entry)
        if "%" not in e and "$" not in e:
            roots.append(e)
    return roots


def protected_markers() -> list[str]:
    return [m.lower() for m in _cfg().get("markers", []) if m and not str(m).startswith("<")]


def _norm_text(s: str) -> str:
    s = s.replace("\\\\", "/").replace("\\", "/")
    s = re.sub(r"(?i)^/([a-z])/", r"\1:/", s)
    s = re.sub(r"(?i)(?<=[\s\"'=(])/([a-z])/", r"\1:/", s)
    return s.lower()


#: A closing quote, an optional concatenation/list operator and an opening quote
#: (``'a' + 'b'``, ``"a""b"``, ``'a' 'b'``, ``'a','b'``). Removing it joins the literal pieces so a protected
#: path cannot be assembled past the guard.
_QUOTE_JOIN = re.compile(r"[\"']\s*(?:\+|\.|&|,)?\s*[\"']")


def references_protected(text: str, cwd: str | None = None) -> str | None:
    """Return the matching root/marker if TEXT (a command, path or pattern) names a protected location,
    else None. Quoted pieces joined by concatenation are also matched as one string."""
    extra = privacy_rules.additional_protected_hit(text, cwd)
    if extra:
        return extra
    t = _norm_text(text)
    joined = _QUOTE_JOIN.sub("", t)
    for root in protected_roots():
        if root.lower() in t or root.lower() in joined:
            return root
    for marker in protected_markers():
        if marker in t or marker in joined:
            return marker
    if cwd:
        c = _expand(cwd).lower()
        for root in protected_roots():
            if c.startswith(root.lower()):
                return root
    return None


def scripts_referencing_protected(command: str, cwd: str | None) -> str | None:
    for m in SCRIPT_TOKEN.finditer(command):
        p = Path(m.group(1))
        if not p.is_absolute() and cwd:
            p = Path(cwd) / p
        try:
            if p.is_file() and p.stat().st_size < 2_000_000 and p.name != "content_free.py":
                hit = references_protected(p.read_text(encoding="utf-8", errors="ignore"))
                if hit:
                    return f"{hit} (inside a script the command runs)"
        except OSError:
            continue
    return None


# --------------------------------------------------------------------------- guard
REFUSAL = (
    "CONTENT-FREE GUARD: this call touches a protected location ({hit}). "
    "Tool output is sent to the model provider, so real-source text, titles, numbers and "
    "file names must not appear in it. {how}"
)
HOW_SHELL = (
    "Run the probe as ONE wrapped command with no shell operators, e.g. "
    "python <privacy>/content_free.py run -- python my_probe.py ARGS "
    "(put pipes/loops inside the script; print counts, booleans and family codes only). "
    "Use --raw-out FILE before -- to keep full output in a local file you must not open."
)
HOW_FILE = (
    "Reading, searching or listing protected locations is not allowed. Write a probe script "
    "that prints counts only and run it through content_free.py run --."
)
HOW_ENUM = (
    "Recursive enumeration or copying of a user folder (Documents, Desktop, Downloads, "
    "OneDrive) or the user profile root is never allowed, wrapped or unwrapped. Name one "
    "authorised corpus root explicitly, or use the authorised-corpus helper."
)
HOW_APP = (
    "An application/native command (configured app executable, bridge or CDP/WebView2 automation) against "
    "a protected location must be ONE wrapped invocation: python <privacy>/content_free.py "
    "run -- PROGRAM ARGS."
)


def guard(tool: str, args: dict, cwd: str | None = None) -> tuple[bool, str]:
    tool_l = tool.lower()
    strings = [v for v in _walk_strings(args)]
    if tool_l in {"bash", "powershell", "shell"}:
        command = args.get("command") or ""
        workdir = args.get("workdir") or args.get("cwd") or cwd
        if privacy_rules.TAILSCALE_CLI.search(command):  # D133: agents never run the tailscale CLI (no wrapping)
            return False, ("NEXUS: agents may not run the tailscale CLI (D133). The owner configures Tailscale; "
                           "NEXUS verifies it with `dcc remote tailnet-check` from the owner's keeper.")
        user_ops = privacy_rules.recursive_enumeration_hit(command, workdir)
        user_ops = user_ops or privacy_rules.copy_hit(command, workdir)
        user_ops = user_ops or privacy_rules.scripts_user_folder_operations(command, workdir)
        if user_ops:
            return False, REFUSAL.format(hit=user_ops, how=HOW_ENUM)
        # The single wrapped invocation is the disclosure boundary. Once the user-folder rules pass, a
        # wrapped command is allowed without the protected-path or application-command rules (its output
        # is sanitized).
        inner = CD_PREFIX.sub("", command, count=1)
        if WRAPPED.search(inner) and not SHELL_META.search(WRAPPED.sub("", inner, count=1)):
            return True, "wrapped"
        hit = references_protected(command, args.get("workdir") or args.get("cwd"))
        hit = hit or scripts_referencing_protected(command, workdir)
        if not hit:
            return True, ""
        how = HOW_APP if privacy_rules.is_application_command(command) else HOW_SHELL
        return False, REFUSAL.format(hit=hit, how=how)
    listing = privacy_rules.listing_hit(tool_l, args or {}, cwd)
    if listing:
        return False, REFUSAL.format(hit=listing, how=HOW_ENUM)
    hit = None
    for s in strings:
        hit = references_protected(s)
        if hit:
            break
    if not hit and tool_l in {"read", "grep", "glob", "list", "ls", "notebookedit", "edit", "write"}:
        ext = _source_ext()
        for s in strings:
            if ext.search(s) and not _inside_repo_fixtures(s):
                hit = "a source document outside the repository's test fixtures"
                break
    if hit:
        return False, REFUSAL.format(hit=hit, how=HOW_FILE)
    return True, ""


def _inside_repo_fixtures(s: str) -> bool:
    t = _norm_text(s)
    return "/tests/" in t or "/fixtures/" in t or "tmp_path" in t or "pytest" in t


def _walk_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk_strings(v)


# --------------------------------------------------------------------------- sanitizer
def build_vocab() -> set[str]:
    """Identifier vocabulary from the configured ``vocab_sources`` (code identifiers only, no literals)."""
    vocab: set[str] = set()
    cfg_dir = privacy_rules.config_file().resolve().parent
    ident = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{1,}\b")
    for source in _cfg().get("vocab_sources", []) or []:
        base = Path(os.path.expandvars(os.path.expanduser(str(source.get("dir", "")))))
        if str(source.get("dir", "")).startswith("<"):
            continue
        if not base.is_absolute():
            base = cfg_dir / base
        if not base.is_dir():
            continue
        mode = source.get("mode", "identifiers")
        for p in base.rglob(source.get("pattern", "*.py")):
            try:
                src = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if mode == "python":
                try:
                    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                        if tok.type == tokenize.NAME and tok.string.isascii():
                            vocab.add(tok.string.lower())
                            vocab.update(x for x in tok.string.lower().split("_") if x)
                except (tokenize.TokenError, IndentationError, SyntaxError):
                    continue
            else:
                # identifiers outside string literals only
                src = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`[^`]*`', " ", src)
                for w in ident.findall(src):
                    vocab.add(w.lower())
                    vocab.update(x for x in w.lower().split("_") if x)
    vocab = {w for w in vocab if len(w) >= 2 and w.isascii()}
    VOCAB_FILE.write_text(json.dumps(sorted(vocab)), encoding="utf-8")
    return vocab


_VOCAB: set[str] | None = None


def vocab() -> set[str]:
    global _VOCAB
    if _VOCAB is None:
        if VOCAB_FILE.is_file():
            _VOCAB = set(json.loads(VOCAB_FILE.read_text(encoding="utf-8")))
        elif _cfg().get("vocab_sources"):
            _VOCAB = build_vocab()
        else:
            _VOCAB = set()  # no repository configured: only KEEP_WORDS survive
        _VOCAB |= KEEP_WORDS
    return _VOCAB


def sanitize_line(line: str, stats: dict) -> str:
    if len(line) > 600:
        line = line[:600]
        stats["truncated"] += 1
    keep_spans = [m.span() for m in _family().finditer(line)]
    v = vocab()

    def repl(m: re.Match) -> str:
        s, e = m.span()
        if any(a <= s and e <= b for a, b in keep_spans):
            return m.group(0)
        w = m.group(0)
        if w[0].isdigit() or HEX.match(w) or (len(w) == 1 and w.isascii()):
            return w
        if w.isascii() and (w.lower() in v or w.lower().split("_")[0] in v and "_" in w):
            return w
        stats["masked"] += 1
        return MASK

    out = TOKEN.sub(repl, line)
    out = re.sub(r"(?:<\.>[\s/\\.:\-_,'\"()\[\]]*){2,}", MASK + " ", out)
    # quoted spans and paths are content regardless of their words
    out = re.sub(r"[A-Za-z]:[/\\]\S*", MASK, out)
    return out


def sanitize(text: str) -> tuple[str, dict]:
    stats = {"masked": 0, "truncated": 0, "lines": 0}
    lines = []
    for line in text.splitlines():
        stats["lines"] += 1
        lines.append(sanitize_line(line, stats))
    return "\n".join(lines), stats


# --------------------------------------------------------------------------- commands
def cmd_run(argv: list[str]) -> int:
    raw_out = None
    if argv and argv[0] == "--raw-out":
        raw_out, argv = argv[1], argv[2:]
    if not argv or argv[0] != "--":
        print("usage: content_free.py run [--raw-out FILE] -- PROGRAM [ARGS...]", file=sys.stderr)
        return 2
    argv = argv[1:]
    if argv and Path(argv[0]).name.lower() in {"python", "python.exe", "python3", "py"}:
        argv[0] = sys.executable if argv[0].lower() in {"python", "python3", "py"} else argv[0]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    popen: dict = {}
    if os.name == "nt":
        popen["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(argv, capture_output=True, env=env, **popen)
    raw = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
    if raw_out:
        Path(raw_out).parent.mkdir(parents=True, exist_ok=True)
        Path(raw_out).write_text(raw, encoding="utf-8")
    text, stats = sanitize(raw)
    sys.stdout.write(text + ("\n" if text else ""))
    sys.stdout.write(
        f"[content_free: exit={proc.returncode} lines={stats['lines']} masked_words={stats['masked']}"
        f" truncated_lines={stats['truncated']}{' raw_kept_locally' if raw_out else ''}]\n"
    )
    return proc.returncode


def cmd_hook_claude() -> int:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
        ok, why = guard(data.get("tool_name", ""), data.get("tool_input") or {}, data.get("cwd"))
    except Exception as exc:  # fail closed only for calls that look protected
        try:
            tool_name = str(json.loads(raw).get("tool_name", "")).lower()
        except Exception:
            tool_name = ""
        if tool_name in {"bash", "powershell", "shell"}:
            print(
                f"CONTENT-FREE GUARD error ({type(exc).__name__}); refusing a shell call.",
                file=sys.stderr,
            )
            return 2
        try:
            markers = protected_markers()
        except Exception:  # noqa: BLE001 - configuration unreadable: refuse anything path-like
            markers = []
            if "/" in _norm_text(raw):
                print(f"CONTENT-FREE GUARD error ({type(exc).__name__}); configuration unreadable.",
                      file=sys.stderr)
                return 2
        if any(m in _norm_text(raw) for m in markers):
            print(f"CONTENT-FREE GUARD error ({type(exc).__name__}); refusing a protected-looking call.",
                  file=sys.stderr)
            return 2
        return 0
    if ok:
        return 0
    print(why, file=sys.stderr)
    return 2


def cmd_check_json() -> int:
    data = json.load(sys.stdin)
    ok, why = guard(data.get("tool", ""), data.get("args") or {}, data.get("cwd"))
    touched = bool(why) or any(references_protected(s) for s in _walk_strings(data.get("args") or {}))
    print(json.dumps({"allow": ok, "reason": why, "sanitize_output": touched}))
    return 0


def cmd_markers() -> int:
    """Print the configured markers as JSON (used by the Kilo plugin at load time)."""
    print(json.dumps(protected_markers()))
    return 0


def cmd_filter() -> int:
    text, stats = sanitize(sys.stdin.read())
    sys.stdout.write(text + "\n")
    sys.stdout.write(f"[content_free: masked_words={stats['masked']}]\n")
    return 0


def cmd_selftest() -> int:
    """Self-test against a temporary protected root (a temporary guard configuration plus a
    .content-protected marker), independent of the installation's configured roots."""
    tmp = Path(tempfile.mkdtemp(prefix="adcc-guard-selftest-"))
    previous = os.environ.get(privacy_rules.CONFIG_ENV)
    try:
        prot = tmp / "protected"
        privacy_rules.mark_protected(prot)
        cfg = dict(_cfg())
        cfg["roots"] = [prot.as_posix()]
        (tmp / "selftest_roots.json").write_text(json.dumps(cfg), encoding="utf-8")
        os.environ[privacy_rules.CONFIG_ENV] = str(tmp / "selftest_roots.json")
        acc = (prot / "x").as_posix()
        docs = Path.home() / "Documents"
        cases = [
            ("Bash", {"command": "pytest tests -q"}, True),
            ("Bash", {"command": f'ls "{acc}"'}, False),
            ("Bash", {"command": f'python -c "print(open(r\'{acc}\').read())"'}, False),
            ("Bash", {"command": f'python privacy/content_free.py run -- python probe.py "{acc}"'}, True),
            ("Bash", {"command": f'python privacy/content_free.py run -- python probe.py "{acc}" | head'}, False),
            ("Bash", {"command": f'python privacy/content_free.py run -- python probe.py "{acc}"; cat x'}, False),
            ("Bash", {"command": f'cd /c/x && python privacy/content_free.py run -- python p.py "{acc}"'}, True),
            ("Read", {"file_path": acc + "/a.txt"}, False),
            ("Read", {"file_path": str(docs / "plan.pdf")}, False),
            ("Read", {"file_path": str(tmp / "repo" / "tests" / "fixtures" / "a.pdf")}, True),
            ("Glob", {"pattern": "**/*", "path": acc}, False),
            ("Bash", {"command": "python -c \"print('a' + 'b')\""}, True),
            ("Bash", {"command": f'Get-ChildItem "{docs}" -Recurse'}, False),
            ("Bash", {"command": f'python privacy/content_free.py run -- powershell -Command "Get-ChildItem {docs} -Recurse"'}, False),
            ("Glob", {"pattern": "**/*", "path": str(docs)}, False),
        ]
        bad = 0
        for index, (tool, args, want) in enumerate(cases):
            got, _ = guard(tool, args)
            if got != want:
                bad += 1
                print(f"FAIL guard case={index} {tool} want={want} got={got}")
        sample = "R-J8 findings=4 sheets 12 page_count 7 Zorblax Quimtel Q50.001 deadbeefcafe 448.2 s True"
        s, st = sanitize(sample)
        for must_keep in ("R-J8", "findings", "4", "12", "7", "448.2", "deadbeefcafe", "True"):
            if must_keep not in s:
                bad += 1
                print("FAIL sanitizer dropped a content-free token")
        if "Zorblax" in s or "Q50" in s:
            bad += 1
            print("FAIL sanitizer kept free text")
        print(f"selftest: {len(cases) + 2} checks, {bad} failed; masked={st['masked']}")
        return 1 if bad else 0
    finally:
        import shutil
        if previous is None:
            os.environ.pop(privacy_rules.CONFIG_ENV, None)
        else:
            os.environ[privacy_rules.CONFIG_ENV] = previous
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    # A cp1252 console cannot encode every character the sanitizer passes through; crashing there loses the
    # (already sanitized) output.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if cmd == "run":
        return cmd_run(rest)
    if cmd == "filter":
        return cmd_filter()
    if cmd == "hook-claude":
        return cmd_hook_claude()
    if cmd == "check-json":
        return cmd_check_json()
    if cmd == "markers":
        return cmd_markers()
    if cmd == "authorized-corpus":
        if not rest:
            print("usage: content_free.py authorized-corpus ALIAS", file=sys.stderr)
            return 2
        try:
            privacy_rules.authorized_corpus(rest[0])
        except privacy_rules.CorpusAuthorizationError as exc:
            print(f"corpus refused: {exc}", file=sys.stderr)
            return 2
        print(f"authorized {rest[0]} verified")
        return 0
    if cmd == "mark-protected":
        if not rest:
            print("usage: content_free.py mark-protected PATH", file=sys.stderr)
            return 2
        privacy_rules.mark_protected(rest[0])
        print("marked")
        return 0
    if cmd == "build-vocab":
        print(f"vocab words: {len(build_vocab())}")
        return 0
    if cmd == "selftest":
        return cmd_selftest()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
