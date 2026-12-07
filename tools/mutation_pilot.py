"""Mutation-testing pilot (R14E, mission R14).

Copies ``src/command_center/`` and ``tests/`` into a temporary folder, then runs one named test file against a single
mutation of one named function at a time. The repository and any runtime snapshot are only read: every mutated file
lives under the temporary copy and is restored after each run.

Operators (stdlib ``ast``, no third-party dependency):

* ``flip_comparison`` -- ``==`` -> ``!=``, ``<`` -> ``>=``, ``in`` -> ``not in``, ... (one operator at a time);
* ``negate_condition`` -- replace an ``if``/``while`` test with ``not (<test>)`` (or drop an existing ``not``);
* ``boolean_return`` -- replace ``return True``/``return False`` with the opposite constant;
* ``delete_guard`` -- delete an ``if ...: raise`` whose body is exactly the raise.

A mutant is *killed* when the named test file exits non-zero, *survived* when it exits zero, ``timeout`` when the
per-mutant limit was hit, and ``invalid`` when the mutation could not be parsed (it is not run). The process is
bounded by ``max_mutants`` and by a wall-clock budget checked between mutants; the defaults are 40 mutants and ten
minutes. The test file is run with ``--maxfail=1``: mutation testing only needs the first failing test, and the two
pilot test files are slow on Windows.

Run::

    python tools/mutation_pilot.py                 # both pilot targets, JSON on stdout
    python tools/mutation_pilot.py --out report.json

The test environment has ``DCC_DATA_ROOT``, ``ADCC_CONFIG``, ``ADCC_ROLE``, ``ADCC_TASK_ID`` and ``PYTEST_*``
removed, because the supervisor exports some of them and the copied suite would otherwise read the live installation.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

COPY_DIRS = ("src/command_center", "tests")
COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".pytest_cache")

DEFAULT_TARGETS = (
    {"module": "integrate", "function": "check", "test": "tests/test_integrate.py"},
    {"module": "orch", "function": "principal_breaker", "test": "tests/test_network_resilience.py"},
)

#: Environment variables a nested pytest must not inherit from a supervisor-started process (D8/D28, R14E).
SCRUBBED_ENV = ("DCC_DATA_ROOT", "ADCC_CONFIG", "ADCC_ROLE", "ADCC_TASK_ID")


class PilotError(RuntimeError):
    """The pilot refuses to run: a target escapes the copy, a function is missing, a mutation is unusable."""


@dataclass(frozen=True)
class Mutation:
    id: str
    module: str
    function: str
    operator: str
    lineno: int
    col: int
    end_lineno: int
    end_col: int
    replacement: str
    description: str


# ------------------------------------------------------------------ paths and isolation

def _inside(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _refuse_escape(raw: str, what: str) -> None:
    if not raw or not str(raw).strip():
        raise PilotError(f"{what} is empty")
    parts = Path(str(raw)).parts
    text = str(raw).replace("\\", "/")
    if Path(str(raw)).is_absolute() or text.startswith("/") or text.startswith("//"):
        raise PilotError(f"{what} {raw!r} is outside the temporary copy")
    if ".." in parts or ".." in text.split("/"):
        raise PilotError(f"{what} {raw!r} is outside the temporary copy")


def resolve_module(copy_root: Path, module: str) -> Path:
    """The module file inside the copy; refuses any path that leaves ``<copy>/src/command_center``."""
    raw = str(module)
    _refuse_escape(raw, "module")
    root = Path(copy_root) / "src" / "command_center"
    name = raw if raw.endswith(".py") else raw + ".py"
    path = (root / name).resolve()
    if not _inside(root, path):
        raise PilotError(f"module {raw!r} is outside the temporary copy")
    if not path.is_file():
        raise PilotError(f"module {raw!r} does not exist in the temporary copy")
    return path


def resolve_test(copy_root: Path, test: str) -> Path:
    """The test file inside the copy; refuses any path that leaves ``<copy>/tests`` or is absolute."""
    raw = str(test)
    _refuse_escape(raw, "test")
    root = Path(copy_root) / "tests"
    path = (Path(copy_root) / raw).resolve()
    if not _inside(root, path):
        raise PilotError(f"test {raw!r} is outside the temporary copy")
    if not path.is_file():
        raise PilotError(f"test {raw!r} does not exist in the temporary copy")
    return path


def copy_repository(repo_root: Path, copy_root: Path) -> None:
    """Copy only the two trees the pilot needs. Nothing in ``repo_root`` is written."""
    repo_root = Path(repo_root)
    for rel in COPY_DIRS:
        src = repo_root / rel
        if not src.is_dir():
            raise PilotError(f"{rel} is missing from {repo_root}")
        dst = Path(copy_root) / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, ignore=COPY_IGNORE)


# ------------------------------------------------------------------ AST mutation candidates

_COMPARISON_TEXT = {
    ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
    ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in",
}

_COMPARISON_FLIP = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE, ast.GtE: ast.Lt,
    ast.Gt: ast.LtE, ast.LtE: ast.Gt,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}


def _segment(source: str, node: ast.AST) -> str:
    text = ast.get_source_segment(source, node)
    if text is None:
        raise PilotError(f"no source segment for {type(node).__name__} on line {getattr(node, 'lineno', '?')}")
    return text


def _find_function(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise PilotError(f"function {name!r} was not found in the module")


def _walk_function(function: ast.FunctionDef | ast.AsyncFunctionDef):
    """Source-order traversal of one function; nested function/lambda bodies are not mutated."""
    yield function
    for child in ast.iter_child_nodes(function):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield from _walk_function_node(child)


def _walk_function_node(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield from _walk_function_node(child)


def _node_span(node: ast.AST) -> tuple[int, int, int, int]:
    if getattr(node, "end_lineno", None) is None or getattr(node, "end_col_offset", None) is None:
        raise PilotError(f"{type(node).__name__} on line {getattr(node, 'lineno', '?')} has no end position")
    return node.lineno, node.col_offset, node.end_lineno, node.end_col_offset


def mutations_for(module: str, function_name: str, source: str, tree: ast.Module) -> list[Mutation]:
    """Every applicable single-point mutation inside ``function_name``, in stable source order."""
    function = _find_function(tree, function_name)
    found: list[tuple[int, int, int, int, str, str, str]] = []   # span, operator, replacement, description

    for node in _walk_function(function):
        if node is function:
            continue
        if isinstance(node, ast.Compare):
            left = _segment(source, node.left)
            for index, (op, comparator) in enumerate(zip(node.ops, node.comparators)):
                flipped = _COMPARISON_FLIP.get(type(op))
                if flipped is None:
                    continue
                if len(node.ops) == 1:
                    replacement = f"({left} {_COMPARISON_TEXT[flipped]} {_segment(source, comparator)})"
                else:
                    parts = [left]
                    for j, (other, comp) in enumerate(zip(node.ops, node.comparators)):
                        chosen = flipped if j == index else type(other)
                        parts.append(_COMPARISON_TEXT[chosen])
                        parts.append(_segment(source, comp))
                    replacement = "(" + " ".join(parts) + ")"
                found.append((*_node_span(node), "flip_comparison", replacement,
                              f"{_COMPARISON_TEXT[type(op)]} -> {_COMPARISON_TEXT[flipped]}"))
        if isinstance(node, (ast.If, ast.While)):
            test = node.test
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                replacement = _segment(source, test.operand)
                description = "drop the not from the condition"
            else:
                replacement = f"not ({_segment(source, test)})"
                description = "negate the condition"
            found.append((*_node_span(test), "negate_condition", replacement, description))
            if (isinstance(node, ast.If) and not node.orelse and len(node.body) == 1
                    and isinstance(node.body[0], ast.Raise)):
                found.append((*_node_span(node), "delete_guard", "pass", "delete the if ...: raise guard"))
        if (isinstance(node, ast.Return) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, bool)):
            replacement = "False" if node.value.value else "True"
            found.append((*_node_span(node.value), "boolean_return", replacement,
                          f"return {node.value.value} -> {replacement}"))

    found.sort(key=lambda item: item[:6])
    mutations: list[Mutation] = []
    seen: set[tuple[int, int, int, int, str]] = set()
    for ordinal, (lineno, col, end_lineno, end_col, operator, replacement, description) in enumerate(found):
        key = (lineno, col, end_lineno, end_col, replacement)
        if key in seen:      # e.g. a negated test that equals another operator's replacement
            continue
        seen.add(key)
        mutations.append(Mutation(
            id=f"{module}.{function_name}:{ordinal:03d}:{operator}:{lineno}",
            module=module, function=function_name, operator=operator,
            lineno=lineno, col=col, end_lineno=end_lineno, end_col=end_col,
            replacement=replacement, description=description,
        ))
    return mutations


def _offset(lines: list[str], lineno: int, byte_col: int) -> int:
    """Character offset of an AST (line, UTF-8-byte-column) position in ``source``."""
    if lineno < 1 or lineno > len(lines):
        raise PilotError(f"line {lineno} is outside the source")
    prefix = sum(len(line) for line in lines[:lineno - 1])
    line = lines[lineno - 1]
    try:
        char_col = len(line.encode("utf-8")[:byte_col].decode("utf-8"))
    except UnicodeDecodeError as exc:  # pragma: no cover - a malformed AST column; never expected
        raise PilotError(f"column {byte_col} is not a character boundary on line {lineno}") from exc
    return prefix + char_col


def apply_mutation(source: str, mutation: Mutation) -> str:
    """Replace exactly one source span. Raises ``PilotError`` when the result does not parse."""
    lines = source.splitlines(keepends=True)
    start = _offset(lines, mutation.lineno, mutation.col)
    end = _offset(lines, mutation.end_lineno, mutation.end_col)
    mutated = source[:start] + mutation.replacement + source[end:]
    try:
        ast.parse(mutated)
    except SyntaxError as exc:
        raise PilotError(f"{mutation.id} produces invalid Python: {exc.msg} (line {exc.lineno})") from exc
    return mutated


# ------------------------------------------------------------------ running

def _test_env(copy_root: Path) -> dict[str, str]:
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("PYTEST_") or key in SCRUBBED_ENV:
            env.pop(key, None)
    existing = env.get("PYTHONPATH")
    roots = [str(copy_root / "src" / "command_center")]
    if existing:
        roots.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(roots)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def run_test_file(copy_root: Path, test_path: Path, timeout_seconds: float) -> tuple[int | None, str, float, bool]:
    """Run the named test file against the copy. Returns (exit_code, output_tail, seconds, timed_out)."""
    cmd = [sys.executable, "-m", "pytest", str(test_path), "-q", "--maxfail=1", "-p", "no:cacheprovider",
           "--no-header"]
    started = time.monotonic()
    try:
        completed = subprocess.run(cmd, cwd=str(copy_root), env=_test_env(copy_root), capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=timeout_seconds,
                                   stdin=subprocess.DEVNULL)
        output = (completed.stdout or "") + (completed.stderr or "")
        return completed.returncode, output[-1200:], time.monotonic() - started, False
    except subprocess.TimeoutExpired as exc:
        output = ""
        for chunk in (exc.stdout, exc.stderr):
            if chunk:
                output += chunk if isinstance(chunk, str) else chunk.decode("utf-8", "replace")
        return None, output[-1200:], time.monotonic() - started, True


def _plan(targets, copy_root: Path) -> list[dict]:
    plan = []
    for target in targets:
        module_path = resolve_module(copy_root, target["module"])
        test_path = resolve_test(copy_root, target["test"])
        source = module_path.read_bytes().decode("utf-8")
        tree = ast.parse(source)
        mutations = mutations_for(target["module"], target["function"], source, tree)
        plan.append({"target": target, "module_path": module_path, "test_path": test_path,
                     "source": source, "mutations": mutations})
    return plan


def run_pilot(*, repo_root: Path | str = REPO_ROOT, targets=DEFAULT_TARGETS, max_mutants: int = 40,
              timeout_seconds: float = 120.0, total_seconds: float = 600.0, workdir: Path | str | None = None,
              keep_workdir: bool = False) -> dict:
    """Run the pilot and return its JSON-ready report. The repository is only read."""
    repo_root = Path(repo_root).resolve()
    if not (repo_root / "src" / "command_center").is_dir():
        raise PilotError(f"{repo_root} is not a command-center repository")
    if max_mutants < 1:
        raise PilotError("max_mutants must be at least 1")
    for target in targets:
        for key in ("module", "function", "test"):
            if not target.get(key):
                raise PilotError(f"target is missing {key!r}: {target!r}")
        # Shape checks happen before any copy is made, so an escaping target cannot even create a directory.
        _refuse_escape(str(target["module"]), "module")
        _refuse_escape(str(target["test"]), "test")

    base_dir: Path | None = None
    if workdir is not None:
        wd = Path(workdir).resolve()
        if wd == repo_root or _inside(repo_root, wd):
            raise PilotError("the work directory for the copy must be outside the repository")
        wd.mkdir(parents=True, exist_ok=True)
        base_dir = Path(tempfile.mkdtemp(prefix="dcc-mutation-", dir=str(wd)))
    else:
        base_dir = Path(tempfile.mkdtemp(prefix="dcc-mutation-"))
    copy_root = base_dir / "copy"
    started = time.monotonic()
    try:
        copy_repository(repo_root, copy_root)
        plan = _plan(targets, copy_root)

        flat = []
        for entry in plan:
            for mutation in entry["mutations"]:
                flat.append((entry, mutation))
        selected = flat[:max_mutants]

        results: list[dict] = []
        for index, (entry, mutation) in enumerate(selected):
            elapsed = time.monotonic() - started
            if elapsed >= total_seconds:
                results.append(_skipped(mutation, "time budget exhausted before this mutant ran"))
                continue
            remaining = max(1.0, total_seconds - elapsed)
            original = entry["source"]
            module_path: Path = entry["module_path"]
            try:
                module_path.write_bytes(apply_mutation(original, mutation).encode("utf-8"))
                code, tail, duration, timed_out = run_test_file(
                    copy_root, entry["test_path"], min(timeout_seconds, remaining))
            except PilotError as exc:
                code, tail, duration, timed_out = None, str(exc), 0.0, False
                status = "invalid"
            else:
                status = "timeout" if timed_out else ("killed" if code != 0 else "survived")
            finally:
                module_path.write_bytes(original.encode("utf-8"))
            results.append({
                "id": mutation.id,
                "module": mutation.module,
                "function": mutation.function,
                "test": entry["target"]["test"],
                "operator": mutation.operator,
                "description": mutation.description,
                "line": mutation.lineno,
                "status": status,
                "exit_code": code,
                "duration_seconds": round(duration, 2),
                "output_tail": tail,
            })

        for (entry, mutation) in flat[max_mutants:]:
            results.append(_skipped(mutation, f"beyond max_mutants={max_mutants}"))

        summary = _summary(results)
        per_target = []
        for entry in plan:
            target = entry["target"]
            rows = [r for r in results if r["module"] == target["module"] and r["function"] == target["function"]]
            per_target.append({
                "module": target["module"], "function": target["function"], "test": target["test"],
                "candidates": len(entry["mutations"]), "executed": sum(1 for r in rows if r["status"] != "skipped"),
                "killed": sum(1 for r in rows if r["status"] == "killed"),
                "survived": sum(1 for r in rows if r["status"] == "survived"),
                "timeout": sum(1 for r in rows if r["status"] == "timeout"),
                "invalid": sum(1 for r in rows if r["status"] == "invalid"),
                "skipped": sum(1 for r in rows if r["status"] == "skipped"),
            })
        return {
            "schema": "dcc.mutation-pilot/1",
            "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "interpreter": sys.executable,
            "repo_root": str(repo_root),
            "limits": {"max_mutants": max_mutants, "timeout_seconds": timeout_seconds,
                       "total_seconds": total_seconds},
            "duration_seconds": round(time.monotonic() - started, 2),
            "targets": per_target,
            "summary": summary,
            "mutants": results,
        }
    finally:
        if keep_workdir:
            # Leave the copy for inspection; the caller owns it. Never write into the repository.
            print(f"mutation pilot copy kept at {copy_root}", file=sys.stderr)
        else:
            shutil.rmtree(base_dir, ignore_errors=True)


def _skipped(mutation: Mutation, reason: str) -> dict:
    return {
        "id": mutation.id, "module": mutation.module, "function": mutation.function,
        "operator": mutation.operator, "description": mutation.description, "line": mutation.lineno,
        "status": "skipped", "exit_code": None, "duration_seconds": 0.0, "reason": reason, "output_tail": "",
    }


def _summary(results: list[dict]) -> dict:
    counts = {"killed": 0, "survived": 0, "timeout": 0, "invalid": 0, "skipped": 0}
    for row in results:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    definitive = counts["killed"] + counts["survived"]
    return {
        "total": len(results),
        **counts,
        "kill_rate": round(counts["killed"] / definitive, 4) if definitive else None,
        "kill_rate_note": "killed / (killed + survived), timeouts/invalid/skipped excluded",
    }


# ------------------------------------------------------------------ CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mutation-testing pilot on isolated copies (R14E).")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help="repository to copy (read-only)")
    parser.add_argument("--out", help="write the JSON report here instead of only stdout")
    parser.add_argument("--max-mutants", type=int, default=40)
    parser.add_argument("--timeout-seconds", type=float, default=120.0, help="per mutant")
    parser.add_argument("--total-seconds", type=float, default=600.0, help="whole run budget")
    parser.add_argument("--only", action="append", choices=[t["module"] for t in DEFAULT_TARGETS],
                        help="restrict to one target module (repeatable)")
    parser.add_argument("--keep-workdir", action="store_true", help="keep the temporary copy for inspection")
    args = parser.parse_args(argv)

    targets = [t for t in DEFAULT_TARGETS if not args.only or t["module"] in args.only]
    try:
        report = run_pilot(repo_root=Path(args.repo_root), targets=targets, max_mutants=args.max_mutants,
                           timeout_seconds=args.timeout_seconds, total_seconds=args.total_seconds,
                           keep_workdir=args.keep_workdir)
    except PilotError as exc:
        print(f"mutation pilot refused: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
