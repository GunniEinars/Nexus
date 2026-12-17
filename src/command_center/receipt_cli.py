"""N58 (G1V wiring): check a worker's receipt from the command line.

``python receipt_cli.py <project id> <task id> <done.json> <worktree> [--base main]`` reads the worker's done file,
the files its branch changed against the base (``git -C <worktree> diff --name-only <base>...HEAD``) and the text of
the changed test files, then asks :func:`receipt_check.verify` whether the claims hold and whether the change is
exercised. Every rerunnable pytest command is repeated at Low through NEXUS's task sandbox
(``dcc orch <project> sandbox <task> python ...``); the verifier itself runs nothing.

Findings are printed one per line, then ``RECEIPT OK`` (exit 0) or ``RECEIPT MISMATCH (<n> findings)`` (exit 1). When
the receipt cannot be read or git cannot list the changes, nothing was checked at all: the plain reason is printed
and the exit code is 2.

Read-only and standard-library only. The runner is injected, so tests replace the sandbox with a fake and none of
them starts one.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import receipt_check  # noqa: E402

#: The ``dcc.py`` beside this file; sandbox runs go through it, never through this process.
DCC = HERE / "dcc.py"

DEFAULT_BASE = "main"

EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_ERROR = 2


def is_test_file(path: str) -> bool:
    """Whether a repository-relative path is a pytest test file (``test_*.py`` or ``*_test.py``)."""
    text = str(path).replace("\\", "/")
    name = text.rsplit("/", 1)[-1]
    return text.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def changed_files(worktree, base: str = DEFAULT_BASE) -> list[str]:
    """Repository-relative paths this worktree's HEAD changed against its merge base with ``base``."""
    r = subprocess.run(["git", "-C", str(worktree), "-c", "core.quotepath=false", "diff", "--name-only",
                        f"{base}...HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        lines = [line.strip() for line in (r.stderr or "").splitlines() if line.strip()]
        reason = lines[-1] if lines else "git diff failed"
        raise RuntimeError(f"cannot list the changed files against {base!r}: {reason}")
    return [line for line in r.stdout.splitlines() if line.strip()]


def test_texts(worktree, files: list[str]) -> dict[str, str]:
    """The text of every changed/added test file that still exists under ``worktree``.

    Deleted files, files outside the worktree and files that are not pytest tests are skipped. The repository path is
    kept forward-slashed, the form :mod:`receipt_check` reports.
    """
    root = Path(worktree).resolve()
    out: dict[str, str] = {}
    for rel in files:
        if not is_test_file(rel):
            continue
        path = (root / rel).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        out[str(rel).replace("\\", "/")] = path.read_text(encoding="utf-8", errors="replace")
    return out


def sandbox_argv(project_id: str, task_id: str, argv: list[str], dcc_py=None) -> list[str]:
    """The exact command that repeats one rerunnable pytest argv (``argv[0]`` is the literal ``python``).

    It is ``[sys.executable, <dcc.py beside this file>, "orch", <project>, "sandbox", <task>, "python", *argv[1:]]``:
    dcc.py owns the Low-integrity sandbox, so this process never executes worker-written code itself.
    """
    dcc = Path(dcc_py) if dcc_py is not None else DCC
    return [sys.executable, str(dcc), "orch", project_id, "sandbox", task_id, "python", *argv[1:]]


def sandbox_runner(project_id: str, task_id: str):
    """A ``runner(argv) -> (exit code, output)`` backed by the NEXUS task sandbox.

    The exit code and the combined stdout/stderr of the sandbox process are returned; pytest's summary line travels
    in that output, where :func:`receipt_check.parse_pytest_summary` finds it.
    """
    def run_cmd(argv):
        proc = subprocess.run(sandbox_argv(project_id, task_id, argv), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    return run_cmd


def verify_receipt(project_id: str, task_id: str, done_path, worktree, base: str = DEFAULT_BASE,
                   run_cmd=None) -> dict:
    """Read the receipt, the changed files and the changed test texts, then return the verifier's result.

    ``run_cmd`` is injected; when it is omitted, every rerunnable command goes through
    :func:`sandbox_runner` for this project and task. Raises when the receipt or the git diff cannot be read, so the
    caller can report that nothing was checked.
    """
    receipt = json.loads(Path(done_path).read_text(encoding="utf-8"))
    changed = changed_files(worktree, base)
    texts = test_texts(worktree, changed)
    runner = run_cmd if run_cmd is not None else sandbox_runner(project_id, task_id)
    return receipt_check.verify(receipt, changed, texts, runner)


def main(argv=None, run_cmd=None) -> int:
    ap = argparse.ArgumentParser(
        prog="receipt_cli.py",
        description="Check a worker's receipt and whether its tests exercise the change (G1V).")
    ap.add_argument("project_id", help="the NEXUS project id (used by the sandbox command)")
    ap.add_argument("task_id", help="the task id / sandbox ref (a branch name also works)")
    ap.add_argument("done", help="the worker's done.json receipt")
    ap.add_argument("worktree", help="the worker's git worktree to diff")
    ap.add_argument("--base", default=DEFAULT_BASE,
                    help=f"base branch or ref to diff against (default {DEFAULT_BASE})")
    ns = ap.parse_args(argv)
    try:
        result = verify_receipt(ns.project_id, ns.task_id, ns.done, ns.worktree, ns.base, run_cmd=run_cmd)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"RECEIPT ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR
    for finding in result["findings"]:
        print(finding)
    if result["ok"]:
        print("RECEIPT OK")
        return EXIT_OK
    print(f"RECEIPT MISMATCH ({len(result['findings'])} findings)")
    return EXIT_MISMATCH


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    sys.exit(main())
