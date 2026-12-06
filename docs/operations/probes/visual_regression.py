"""WS3 visual-regression probe (mission R1, task C).

For each target it captures a screenshot into a run folder, compares it with
``tools/visual/baselines/<name>.png`` and writes ``<name>.diff.png`` plus one ``report.json``.

The capture step is injectable: :func:`run` takes a ``capture(target, destination)`` callable. The
real path (:func:`capture_with_edge`) starts a headless Edge in an ``ownedjob.OwnedJob`` (the D34
mechanism already used by the gallery probes) and drives it with ``capture_drive.mjs`` over the
loopback DevTools port. Tests and qualification runs pass their own callable and never start Edge.

Usage:
    python docs/operations/probes/visual_regression.py --run-dir OUT --base-url http://127.0.0.1:5173
    python docs/operations/probes/visual_regression.py --run-dir OUT --base-url ... --update

Exit codes: 0 all identical/tolerated (or updated), 1 any changed/missing, 2 capture/harness error.
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src" / "command_center"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tools.visual import pngdiff  # noqa: E402

TOOL_DIR = REPO / "tools" / "visual"
DEFAULT_BASELINES = TOOL_DIR / "baselines"
DEFAULT_RUNS = TOOL_DIR / "runs"
DRIVER = TOOL_DIR / "capture_drive.mjs"
EDGE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)

# Fixed targets: the desktop web build at two viewports and the mobile app at a phone viewport.
TARGETS = (
    {"name": "desktop-1440x900", "width": 1440, "height": 900, "path": "/", "mobile": False},
    {"name": "desktop-1024x768", "width": 1024, "height": 768, "path": "/", "mobile": False},
    {"name": "mobile-390x844", "width": 390, "height": 844, "path": "/app", "mobile": True},
)


class CaptureError(RuntimeError):
    """The real Edge capture could not produce a screenshot."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _find_edge(explicit: str | None = None) -> Path:
    candidates = ([Path(explicit)] if explicit else []) + list(EDGE_CANDIDATES)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise CaptureError("Microsoft Edge was not found; pass --edge or install Edge in its default location")


def _wait_cdp(port: int, timeout: float) -> None:
    url = f"http://127.0.0.1:{port}/json/version"
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if json.loads(response.read()):
                    return
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(0.25)
    raise CaptureError(f"Edge DevTools endpoint did not come up on port {port}")


def capture_with_edge(target: dict, destination: Path, base_url: str, *, edge: str | None = None,
                      timeout: float = 90.0) -> None:
    """Real capture: start headless Edge in an owned job, drive it, write ``destination`` as PNG.

    The app must already be served at ``base_url`` (the probe never starts a dev server). The
    process tree is ended only through the owned job that started it (D34).
    """
    import ownedjob  # D72: import lazily so tests never touch the native layer

    destination = Path(destination)
    executable = _find_edge(edge)
    port = _free_port()
    profile = tempfile.mkdtemp(prefix="nexus-visual-edge-")
    job = ownedjob.OwnedJob()
    try:
        job.spawn([str(executable), "--headless=new", f"--remote-debugging-port={port}",
                   f"--user-data-dir={profile}", "--no-first-run", "--disable-extensions",
                   "--hide-scrollbars", "about:blank"],
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _wait_cdp(port, timeout)
        url = base_url.rstrip("/") + target["path"]
        result = subprocess.run(
            ["node", str(DRIVER), str(port), str(destination), url,
             str(target["width"]), str(target["height"]), "1" if target.get("mobile") else "0"],
            capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            raise CaptureError(f"capture driver failed ({result.returncode}): {result.stderr.strip()[-500:]}")
        if not destination.is_file():
            raise CaptureError("capture driver produced no screenshot")
    except CaptureError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported as a capture error by run()
        raise CaptureError(f"{type(exc).__name__}: {exc}") from exc
    finally:
        job.terminate()
        job.close()
        shutil.rmtree(profile, ignore_errors=True)


def _entry(target: dict) -> dict:
    return {"name": target["name"], "width": target["width"], "height": target["height"],
            "capture": None, "baseline": None, "diff": None, "verdict": "error",
            "same_size": None, "changed_pixels": None, "ratio": None, "max_delta": None,
            "captured_at": None, "baseline_updated": False, "error": None}


def run(targets, run_dir, baseline_dir, capture, *, update: bool = False,
        pixel_tol: int = pngdiff.DEFAULT_PIXEL_TOL, ratio_tol: float = pngdiff.DEFAULT_RATIO_TOL) -> tuple[dict, int]:
    """Capture, compare and report. Returns ``(report, exit_code)``.

    ``capture`` is a callable ``capture(target, destination: Path)`` that writes the screenshot.
    A missing baseline is reported as ``missing`` and is never created without ``update=True``.
    """
    run_dir = Path(run_dir)
    baseline_dir = Path(baseline_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    error = False
    for target in targets:
        entry = _entry(target)
        destination = run_dir / f"{target['name']}.png"
        baseline_path = baseline_dir / f"{target['name']}.png"
        entry["capture"] = str(destination)
        entry["baseline"] = str(baseline_path)
        try:
            capture(target, destination)
            entry["captured_at"] = _now()
            if not destination.is_file():
                raise CaptureError("capture callable wrote no file")
            current = pngdiff.load_png(destination)
        except Exception as exc:  # noqa: BLE001 - reported per target
            entry["verdict"] = "error"
            entry["error"] = f"{type(exc).__name__}: {exc}"
            error = True
            entries.append(entry)
            continue
        entry["width"], entry["height"] = current.width, current.height

        if not baseline_path.is_file():
            if update:
                baseline_dir.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(destination, baseline_path)
                entry.update(verdict="updated", same_size=True, changed_pixels=0, ratio=0.0,
                             max_delta=0, baseline_updated=True)
            else:
                entry["verdict"] = "missing"
            entries.append(entry)
            continue
        try:
            baseline = pngdiff.load_png(baseline_path)
        except Exception as exc:  # noqa: BLE001 - an unreadable baseline is a harness error
            entry["verdict"] = "error"
            entry["error"] = f"baseline: {type(exc).__name__}: {exc}"
            error = True
            entries.append(entry)
            continue
        comparison = pngdiff.compare(baseline, current, pixel_tol=pixel_tol, ratio_tol=ratio_tol)
        entry.update(comparison)
        if update:
            shutil.copyfile(destination, baseline_path)
            entry["previous_verdict"] = comparison["verdict"]
            entry["verdict"] = "updated"
            entry["baseline_updated"] = True
        elif comparison["verdict"] == "changed":
            diff_path = run_dir / f"{target['name']}.diff.png"
            try:
                pngdiff.save_png(diff_path, pngdiff.make_diff(baseline, current, pixel_tol=pixel_tol))
                entry["diff"] = str(diff_path)
            except Exception as exc:  # noqa: BLE001
                entry["error"] = f"diff: {type(exc).__name__}: {exc}"
                error = True
        entries.append(entry)

    report = {"generated_at": _now(), "run_dir": str(run_dir), "baseline_dir": str(baseline_dir),
              "pixel_tol": pixel_tol, "ratio_tol": ratio_tol, "update": update, "targets": entries}
    (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if error:
        return report, 2
    if any(entry["verdict"] in ("changed", "missing") for entry in entries):
        return report, 1
    return report, 0


def _default_run_dir() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return DEFAULT_RUNS / stamp


def main(argv=None, capture=None, targets=None) -> int:
    parser = argparse.ArgumentParser(description="WS3 visual-regression probe: capture, compare, report.")
    parser.add_argument("--run-dir", help="folder for captures, diff images and report.json (default: tools/visual/runs/<stamp>)")
    parser.add_argument("--baseline-dir", default=str(DEFAULT_BASELINES), help="baseline folder (default: tools/visual/baselines)")
    parser.add_argument("--base-url", help="URL the app is served at, e.g. http://127.0.0.1:5173 (needed for real capture)")
    parser.add_argument("--update", action="store_true", help="refresh baselines from this run's captures")
    parser.add_argument("--only", action="append", help="limit to a target name (repeatable)")
    parser.add_argument("--edge", help="path to msedge.exe")
    parser.add_argument("--pixel-tol", type=int, default=pngdiff.DEFAULT_PIXEL_TOL)
    parser.add_argument("--ratio-tol", type=float, default=pngdiff.DEFAULT_RATIO_TOL)
    args = parser.parse_args(argv)

    targets = [t for t in (targets or TARGETS) if not args.only or t["name"] in args.only]
    if not targets:
        parser.error("no matching targets")
    run_dir = Path(args.run_dir) if args.run_dir else _default_run_dir()
    run_capture = capture
    if run_capture is None:
        if not args.base_url:
            print("visual_regression: real capture needs --base-url (the app must already be served); "
                  "tests inject a capture callable", file=sys.stderr)
            return 2
        run_capture = lambda target, destination: capture_with_edge(  # noqa: E731
            target, destination, args.base_url, edge=args.edge)

    report, code = run(targets, run_dir, Path(args.baseline_dir), run_capture, update=args.update,
                       pixel_tol=args.pixel_tol, ratio_tol=args.ratio_tol)
    summary = {entry["name"]: entry["verdict"] for entry in report["targets"]}
    print(json.dumps({"report": str(run_dir / "report.json"), "verdicts": summary, "exit": code}, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
