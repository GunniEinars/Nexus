"""WS3 visual-regression probe (mission R1, task C).

For each target it captures a screenshot into a run folder, compares it with
``tools/visual/baselines/<name>.png`` and writes ``<name>.diff.png`` plus one ``report.json``.

Two capture modes exist:

* **native attach** (mission R4F): ``--cdp-attach 127.0.0.1:<port>`` attaches to an already-running
  WebView2 (the desktop app) with the loopback-only client and allow-list from ``cdp_inspect`` and
  captures the window's CSS-size viewport with ``Page.captureScreenshot``.  ``--sections`` captures
  the desktop sections through a guarded same-origin ``#<section>`` navigation.
* **headless Edge**: :func:`capture_with_edge` starts an ``ownedjob.OwnedJob`` (D34) and drives
  ``capture_drive.mjs`` over the loopback DevTools port.  Tests never use this path.

The capture step is injectable: :func:`run` takes a ``capture(target, destination)`` callable. Tests
and qualification runs pass their own callable and never start Edge or a browser.

Usage:
    python docs/operations/probes/visual_regression.py --run-dir OUT --base-url http://127.0.0.1:5173
    python docs/operations/probes/visual_regression.py --run-dir OUT --base-url ... --update
    python docs/operations/probes/visual_regression.py --run-dir OUT --cdp-attach 127.0.0.1:9222
    python docs/operations/probes/visual_regression.py --run-dir OUT --cdp-attach 127.0.0.1:9222 --sections

Exit codes: 0 all identical/tolerated (or updated), 1 any changed/missing, 2 capture/harness error.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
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
from urllib.parse import urlsplit, urlunsplit

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src" / "command_center"
PROBES = Path(__file__).resolve().parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(PROBES) not in sys.path:
    sys.path.insert(0, str(PROBES))

from tools.visual import pngdiff  # noqa: E402
import cdp_inspect  # noqa: E402  (the loopback validation, websocket client and allow-list)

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


#: Desktop section ids from ``apps/desktop/src/App.tsx`` (read-only reference).
SECTIONS = (
    "mission",
    "principal",
    "team",
    "activity",
    "plan",
    "runs",
    "visual",
    "quality",
    "projects",
    "connections",
    "teambuilder",
    "settings",
    "terminal",
)

#: Exact method set for the native attach mode.  ``Page.navigate`` is accepted only by the
#: connection guard, which requires a same-origin, fragment-only change (see
#: :func:`validate_hash_navigation`).  There is no ``Runtime.evaluate`` and no ``Input.*``.
VISUAL_METHODS = frozenset({"Page.getLayoutMetrics", "Page.captureScreenshot", "Page.navigate"})
SECTION_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
MAX_SCREENSHOT_BYTES = 64 * 1024 * 1024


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


def parse_cdp_attach(value: str) -> tuple[str, int]:
    """Parse ``host:port`` for ``--cdp-attach`` and enforce the loopback rule.

    Only the already-running native desktop (WebView2) is targeted.  The host validation is the
    same one the inspector uses; a URL, a path or a non-loopback address is refused.
    """
    if not isinstance(value, str) or not value.strip():
        raise cdp_inspect.SecurityError("--cdp-attach needs host:port")
    if "://" in value or "/" in value or "\\" in value:
        raise cdp_inspect.SecurityError("--cdp-attach takes host:port, not a URL")
    host, separator, port_text = value.strip().rpartition(":")
    if not separator or not host:
        raise cdp_inspect.SecurityError("--cdp-attach needs host:port")
    host = cdp_inspect.validate_host(host)
    try:
        port = int(port_text, 10)
    except (TypeError, ValueError) as exc:
        raise cdp_inspect.SecurityError("--cdp-attach port must be an integer") from exc
    try:
        cdp_inspect._validate_port(port)
    except cdp_inspect.CdpError as exc:
        raise cdp_inspect.SecurityError(str(exc)) from exc
    return host, port


def _url_parts(url: str):
    if not isinstance(url, str) or not url.strip():
        raise cdp_inspect.SecurityError("navigation URL is missing")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise cdp_inspect.SecurityError("navigation URL must use http or https")
    if not parts.hostname:
        raise cdp_inspect.SecurityError("navigation URL has no host")
    if parts.username is not None or parts.password is not None:
        raise cdp_inspect.SecurityError("navigation URL must not contain credentials")
    try:
        parts.port
    except ValueError as exc:
        raise cdp_inspect.SecurityError("navigation URL has an invalid port") from exc
    return parts


def validate_hash_navigation(current_url: str, target_url: str) -> str:
    """Accept only a same-origin, fragment-only navigation and return the fragment.

    The native desktop has no hash router yet (``App.tsx`` keeps the section in React state), so
    this mode uses ``Page.navigate`` to a ``#<section>`` fragment.  This function is the complete
    navigation guard: scheme, host, port, path and query must be identical, and the new fragment
    must be a plain section token.  Any other navigation is refused *before* a CDP frame is sent.
    """
    current = _url_parts(current_url)
    target = _url_parts(target_url)
    if (current.scheme.lower(), (current.hostname or "").lower(), current.port) != (
        target.scheme.lower(),
        (target.hostname or "").lower(),
        target.port,
    ):
        raise cdp_inspect.SecurityError("navigation must stay on the same origin")
    if current.path != target.path:
        raise cdp_inspect.SecurityError("navigation must not change the path")
    if current.query != target.query:
        raise cdp_inspect.SecurityError("navigation must not change the query")
    fragment = target.fragment
    if not fragment:
        raise cdp_inspect.SecurityError("navigation must add a section fragment")
    if not SECTION_RE.fullmatch(fragment):
        raise cdp_inspect.SecurityError("section fragment is not a plain section token")
    return fragment


def build_hash_url(current_url: str, section: str) -> str:
    """Return ``current_url`` with its fragment replaced by ``section`` (no other change)."""
    if not isinstance(section, str) or not SECTION_RE.fullmatch(section):
        raise cdp_inspect.SecurityError("section must be a plain section token")
    parts = _url_parts(current_url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, section))


class VisualCaptureSession:
    """Capture the already-running native WebView2 over a loopback CDP endpoint.

    The connection carries :data:`VISUAL_METHODS` and a guard; ``Page.navigate`` is refused unless
    it is a same-origin hash change relative to the last known target URL.
    """

    def __init__(self, connection, target: dict):
        self.connection = connection
        self.target = target
        url = target.get("url") if isinstance(target, dict) else None
        self.current_url = url if isinstance(url, str) else ""

    @classmethod
    def connect(cls, host: str, port: int, *, target_id: str | None = None,
                timeout: float = 10.0, max_message: int = cdp_inspect.MAX_MESSAGE_BYTES):
        cdp_inspect.validate_host(host)
        cdp_inspect._validate_port(port)
        targets = cdp_inspect.fetch_targets(host, port, timeout=timeout)
        target = cdp_inspect.pick_target(targets, target_id)
        websocket = cdp_inspect.WebSocket.connect(
            target["webSocketDebuggerUrl"], timeout=timeout, max_message=max_message
        )
        session = cls.__new__(cls)
        session.target = target
        url = target.get("url") if isinstance(target, dict) else None
        session.current_url = url if isinstance(url, str) else ""
        session.connection = cdp_inspect.CdpConnection(
            websocket,
            timeout=timeout,
            allowed=VISUAL_METHODS,
            guard=session._guard_request,
        )
        return session

    def _guard_request(self, method: str, params: dict) -> None:
        if method == "Page.navigate":
            validate_hash_navigation(self.current_url, params.get("url"))

    def layout_metrics(self) -> dict:
        return self.connection.call("Page.getLayoutMetrics")

    def layout(self) -> dict:
        return cdp_inspect.layout_mapping(self.layout_metrics())

    def navigate_section(self, section: str) -> str:
        url = build_hash_url(self.current_url, section)
        validate_hash_navigation(self.current_url, url)
        self.connection.call("Page.navigate", {"url": url})
        self.current_url = url
        return url

    def capture(self, destination: Path) -> dict:
        """Capture the current viewport at its CSS size and write a PNG.

        ``Page.captureScreenshot`` is given a CSS-pixel clip derived only from
        ``Page.getLayoutMetrics`` (no ``Runtime`` call), so the image is the window's CSS size
        regardless of the device-pixel ratio.
        """
        destination = Path(destination)
        mapping = self.layout()
        clip = {
            "x": 0,
            "y": 0,
            "width": mapping["width"],
            "height": mapping["height"],
            "scale": 1,
        }
        result = self.connection.call(
            "Page.captureScreenshot", {"format": "png", "fromSurface": True, "clip": clip}
        )
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, str) or not data:
            raise CaptureError("Page.captureScreenshot returned no image data")
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError as exc:
            raise CaptureError("Page.captureScreenshot data is not valid base64") from exc
        if len(raw) > MAX_SCREENSHOT_BYTES:
            raise CaptureError("screenshot exceeds the size limit")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
        try:
            image = pngdiff.load_png(destination)
        except pngdiff.PngError as exc:
            raise CaptureError(f"screenshot is not a usable PNG: {exc}") from exc
        return {"mapping": mapping, "width": image.width, "height": image.height}

    def close(self) -> None:
        self.connection.close()


def run_cdp_attach(attach: str, run_dir, baseline_dir, *, sections: bool = False,
                   only=None, target_id: str | None = None, update: bool = False,
                   pixel_tol: int = pngdiff.DEFAULT_PIXEL_TOL,
                   ratio_tol: float = pngdiff.DEFAULT_RATIO_TOL,
                   timeout: float = 10.0) -> tuple[dict, int]:
    """Attach to a running WebView2, capture one target (or every section) and compare."""
    host, port = parse_cdp_attach(attach)
    session = VisualCaptureSession.connect(host, port, target_id=target_id, timeout=timeout)
    try:
        mapping = session.layout()
        width = max(1, int(round(mapping["width"])))
        height = max(1, int(round(mapping["height"])))
        if sections:
            wanted = [name for name in SECTIONS if not only or f"native-{name}" in only]
            targets = [
                {"name": f"native-{name}", "width": width, "height": height,
                 "path": "", "mobile": False, "section": name}
                for name in wanted
            ]
        else:
            targets = [{"name": "native", "width": width, "height": height,
                        "path": "", "mobile": False}]
            if only:
                targets = [target for target in targets if target["name"] in only]
        if not targets:
            raise CaptureError("no matching targets")

        def capture(target: dict, destination: Path) -> None:
            if target.get("section"):
                session.navigate_section(target["section"])
            session.capture(destination)

        report, code = run(targets, Path(run_dir), Path(baseline_dir), capture, update=update,
                           pixel_tol=pixel_tol, ratio_tol=ratio_tol)
        report["cdp_attach"] = {
            "host": host,
            "port": port,
            "target": cdp_inspect._target_view(session.target),
            "layout": mapping,
            "sections": sections,
        }
        (Path(run_dir) / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report, code
    finally:
        session.close()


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
    parser.add_argument("--cdp-attach", help="host:port of an already-running WebView2 (loopback only), e.g. 127.0.0.1:9222")
    parser.add_argument("--target", help="CDP page target id for --cdp-attach (default: first page target)")
    parser.add_argument("--sections", action="store_true",
                        help="with --cdp-attach: capture every desktop section through a same-origin hash change")
    parser.add_argument("--update", action="store_true", help="refresh baselines from this run's captures")
    parser.add_argument("--only", action="append", help="limit to a target name (repeatable)")
    parser.add_argument("--edge", help="path to msedge.exe")
    parser.add_argument("--pixel-tol", type=int, default=pngdiff.DEFAULT_PIXEL_TOL)
    parser.add_argument("--ratio-tol", type=float, default=pngdiff.DEFAULT_RATIO_TOL)
    args = parser.parse_args(argv)

    if args.sections and not args.cdp_attach:
        parser.error("--sections needs --cdp-attach (the headless Edge path has no CDP session)")
    if args.cdp_attach and args.base_url:
        parser.error("choose either --cdp-attach or --base-url")
    if args.cdp_attach and capture is not None:
        parser.error("--cdp-attach cannot be combined with an injected capture callable")

    run_dir = Path(args.run_dir) if args.run_dir else _default_run_dir()
    if args.cdp_attach:
        try:
            report, code = run_cdp_attach(
                args.cdp_attach,
                run_dir,
                Path(args.baseline_dir),
                sections=args.sections,
                only=args.only,
                target_id=args.target,
                update=args.update,
                pixel_tol=args.pixel_tol,
                ratio_tol=args.ratio_tol,
            )
        except (cdp_inspect.CdpError, CaptureError) as exc:
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False),
                  file=sys.stderr)
            return 2
        summary = {entry["name"]: entry["verdict"] for entry in report["targets"]}
        print(json.dumps({"report": str(run_dir / "report.json"), "verdicts": summary, "exit": code}, indent=2))
        return code

    selected = [t for t in (targets or TARGETS) if not args.only or t["name"] in args.only]
    if not selected:
        parser.error("no matching targets")
    run_capture = capture
    if run_capture is None:
        if not args.base_url:
            print("visual_regression: real capture needs --base-url (the app must already be served); "
                  "tests inject a capture callable", file=sys.stderr)
            return 2
        run_capture = lambda target, destination: capture_with_edge(  # noqa: E731
            target, destination, args.base_url, edge=args.edge)

    report, code = run(selected, run_dir, Path(args.baseline_dir), run_capture, update=args.update,
                       pixel_tol=args.pixel_tol, ratio_tol=args.ratio_tol)
    summary = {entry["name"]: entry["verdict"] for entry in report["targets"]}
    print(json.dumps({"report": str(run_dir / "report.json"), "verdicts": summary, "exit": code}, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
