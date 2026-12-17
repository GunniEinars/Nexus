"""Shared fixtures: a disposable synthetic git repository, a temporary state dir and stub worker/architect.

No test launches the real worker (Kilo) or architect (Claude): both commands point at tests/stubs/*.py and
auto_architect is false unless a test switches it on with the stub architect.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

pytest_plugins = ["flaky_plugin"]  # D167: one tracked retry for tests labelled known_flaky

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "command_center"
STUBS = Path(__file__).resolve().parent / "stubs"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(ROOT / "privacy"))

import nowindow  # noqa: E402
import orch  # noqa: E402
import pi_adapter  # noqa: E402

nowindow.install()  # D201: every spawn of the suite and the code it imports is windowless and runaway-guarded

#: The user home as it was when this suite started, captured before any fixture redirects it. Only a test marked
#: ``real_home`` may see it, and the regression tests compare against it.
REAL_HOME = Path.home()

#: D110: variables a NEXUS supervisor exports to its runners and principal. A suite run from such a context (a
#: worker's or the principal's own `pytest`) inherited them, so every dispatching test took and released slots in the
#: LIVE `<data root>/slots` (2026-12-07: the live slot files vanished while three workers ran, and the cross-project
#: cap stopped holding). Every test starts without them; a test that needs a data root sets its own.
NEXUS_RUNTIME_VARS = ("DCC_DATA_ROOT", "DCC_PROJECT_ID", "DCC_RUNTIME", "ADCC_SLOT", "ADCC_TASK_ID", "ADCC_ROLE",
                      "ADCC_ATTEMPT", "ADCC_DONE_FILE", "ADCC_STATE_DIR", "ADCC_BROKER_PIPE", "ADCC_BROKER_CLIENT")

#: Configuration pointers a supervisor also exports. Inheriting them lets a test resolve the live installation
#: (real worktrees, real executables, the live privacy registry), so they are removed as well (D110 extension).
NEXUS_CONFIG_VARS = ("ADCC_CONFIG", "ADCC_PRIVACY_CONFIG", "KILO_CONFIG", "CLAUDE_CONFIG_DIR")

#: User-folder selectors the privacy guard reads from the ambient environment. Cleared so a test never resolves a
#: live OneDrive root; the guard's own user-folder protection still applies to the temporary home.
USER_FOLDER_VARS = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")

#: Provider credentials and route selectors (R16A): the Pi adapter already keeps the authoritative provider table.
#: Names only; values are never read, printed or stored.
CREDENTIAL_ENV = tuple(dict.fromkeys((*pi_adapter.CREDENTIAL_ENV, "CLAUDE_CODE_USE_BEDROCK",
                                      "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_MESSAGING_TOKEN")))
_CREDENTIAL_UPPER = frozenset(name.upper() for name in CREDENTIAL_ENV)
#: Environment variable families removed by prefix (ambient cloud credential sources, as the Pi adapter does).
_CREDENTIAL_PREFIXES = ("AWS_CONTAINER_CREDENTIALS_",)
#: Names that the autouse fixture creates for every test, so the audit test can name them without guessing.
TEMP_HOME_SUFFIXES = ("", "AppData", "AppData/Local", "AppData/Roaming")

def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "real_home(reason): run this test against the real user home instead of the per-test temporary home; "
        "a non-empty reason string is required")
    config.addinivalue_line(
        "markers",
        "needs_medium: needs the Medium integrity level (it sets integrity labels or proves a Low boundary from "
        "Medium); skipped only when the suite itself runs at Low, as dcc-auto's merge gate does since D150, and "
        "always run by the canonical gate at Medium (D158)")
    _wait_for_no_gate()


def running_at_low() -> bool:
    """D158: whether this test process runs below Medium integrity (a Low verification sandbox)."""
    if sys.platform != "win32":
        return False
    import ctypes
    import broker
    rid = broker.integrity_rid(ctypes.windll.kernel32.GetCurrentProcess())
    return rid is not None and rid < 0x2000


def pytest_collection_modifyitems(config, items):
    if not running_at_low():
        return
    skip = pytest.mark.skip(reason="needs Medium integrity: run by the canonical gate at Medium (D158)")
    for item in items:
        if item.get_closest_marker("needs_medium"):
            item.add_marker(skip)


def _wait_for_no_gate() -> None:
    """D144/D146: an ad-hoc test session never runs while a gate, a promotion or a mutation run holds the host heavy
    lane (2026-12-08: the principal's ad-hoc runs starved a gate's vitest). Runs started by the lane holder carry
    NEXUS_IN_HOST_LANE=1. The lane is read from the real data root, before any test redirects DCC_DATA_ROOT."""
    if os.environ.get("NEXUS_IN_HOST_LANE") == "1":
        return
    import hostlane
    root = Path(os.environ.get("DCC_DATA_ROOT") or (Path.home() / ".dcc"))
    try:
        held = hostlane.holder(root)
    except Exception:  # noqa: BLE001 - an unreadable lane must not hide the suite; the gate itself is authoritative
        return
    if held and held.get("pid") != os.getpid():
        pytest.exit(f"the host heavy lane is held by {held.get('holder')} (pid {held.get('pid')}); ad-hoc tests "
                    f"wait for it (D144). Check with `dcc gate lane`.", returncode=4)


def _real_home_marker_reason(request) -> str | None:
    """Return the marker reason, or None when the test did not opt out. An opt-out without a reason is an error."""
    marker = request.node.get_closest_marker("real_home")
    if marker is None:
        return None
    if len(marker.args) != 1 or not isinstance(marker.args[0], str) or not marker.args[0].strip():
        pytest.fail("@pytest.mark.real_home requires one non-empty reason string, e.g. "
                    "@pytest.mark.real_home(\"needs the owner's installed runtime\")")
    return marker.args[0].strip()


@pytest.fixture(autouse=True)
def _hermetic_nexus_env(request, monkeypatch):
    """D110 + R16A: no test reaches live NEXUS state through the ambient environment.

    Every test starts with a fresh temporary home (``USERPROFILE``, ``HOME``, ``APPDATA``, ``LOCALAPPDATA``) so
    ``Path.home()`` and ``expanduser`` resolve outside the owner's profile; a test that genuinely needs the owner's
    home opts out with the reasoned ``real_home`` marker. Supervisor variables, live configuration pointers and
    provider credentials are always removed, including on the opt-out path.

    The home is created beside the system temp directory, not under ``tmp_path``: pytest's temp path contains
    ``pytest-of-...`` and the privacy guard's ``_inside_repo_fixtures`` exemption treats any path containing
    ``pytest`` as an in-repo test fixture, so a home under it would silently disable the guard's source-document
    refusal. It is removed when the test finishes.
    """
    reason = _real_home_marker_reason(request)
    created = None
    if reason is None:
        created = Path(tempfile.mkdtemp(prefix="nexus-test-home-"))
        for suffix in TEMP_HOME_SUFFIXES:
            (created / suffix).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("USERPROFILE", str(created))
        monkeypatch.setenv("HOME", str(created))
        monkeypatch.setenv("APPDATA", str(created / "AppData" / "Roaming"))
        monkeypatch.setenv("LOCALAPPDATA", str(created / "AppData" / "Local"))
    for name in (*NEXUS_RUNTIME_VARS, *NEXUS_CONFIG_VARS, *USER_FOLDER_VARS):
        monkeypatch.delenv(name, raising=False)
    for name in list(os.environ):
        upper = name.upper()
        if upper in _CREDENTIAL_UPPER or upper.startswith(_CREDENTIAL_PREFIXES):
            monkeypatch.delenv(name, raising=False)
    try:
        yield
    finally:
        if created is not None:
            shutil.rmtree(created, ignore_errors=True)

GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]


def git(*args, cwd=None):
    return subprocess.run(["git", *GIT_ID, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Env:
    def __init__(self, tmp: Path, runtime: dict | None = None, extra: dict | None = None):
        self.tmp = tmp
        self.repo = tmp / "repo"
        self.ws = tmp / "ws"
        self.repo.mkdir()
        self.ws.mkdir()
        git("init", "-q", "-b", "main", str(self.repo))
        (self.repo / "README.md").write_text("synthetic repository\n", encoding="utf-8")
        git("add", "README.md", cwd=self.repo)
        git("commit", "-q", "-m", "initial", cwd=self.repo)
        rt = {"tick_seconds": 0.2, "max_workers": 3, "auto_architect": False, "fast_fail_seconds": 30,
              "max_auto_retries": 2, "retry_backoff_seconds": [0.3, 0.6], "model": "stub/model",
              "architect_model": "stub-architect", "housekeeping_every_ticks": 1000000,
              "allowed_worker_providers": ["deepseek", "ollama", "lmstudio", "llamacpp", "stub"],
              "security_profile": "mode0"}  # synthetic projects run their stubs at Medium unless a test chooses Low
        rt.update(runtime or {})
        cfg = {
            "root": str(self.ws), "state_dir": "state", "repo": str(self.repo), "base_branch": "main",
            "main_checkout": str(self.repo), "python": sys.executable,
            "worker_command": [sys.executable, str(STUBS / "stub_worker.py")],
            "architect_command": [sys.executable, str(STUBS / "stub_architect.py")],
            "session_process_names": ["no-such-session-process.exe"],
            "guard_loaded_marker": str(tmp / "guard.loaded"),
            "state_lock_timeout_seconds": 2, "wait_event_poll_seconds": 0.2,
            "runtime": rt,
        }
        cfg.update(extra or {})
        self.config_file = self.ws / "command_center.json"
        self.config_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        orch.configure(self.config_file)
        orch.ensure_dirs()
        self.state = orch.STATE

    # ------------------------------------------------------------ helpers
    def prompt(self, name: str, mode: str) -> str:
        p = self.state / "prompts" / f"{name}.md"
        p.write_text(f"Synthetic task {name}.\nSTUB-MODE: {mode}\n", encoding="utf-8")
        return str(p)

    def task(self, tid: str, mode: str = "done", depends=(), priority=50, **kw) -> dict:
        t = {"id": tid, "kind": "synthetic", "priority": priority,
             "worktree": str(self.ws / f"wt-{tid.lower()}"), "branch": tid.lower(), "base": "main",
             "prompt_file": self.prompt(tid, mode), "depends_on": list(depends)}
        t.update(kw)
        return t

    def add(self, *tasks):
        for t in tasks:
            orch.add_task(dict(t))

    def tasks(self) -> dict:
        return orch.load_tasks()

    def state_of(self, tid: str) -> str:
        return self.tasks()[tid]["state"]

    def events(self, kind: str | None = None, task: str | None = None) -> list[dict]:
        out = []
        for p in sorted((self.state / "events").glob("*.json")):
            ev = json.loads(p.read_text(encoding="utf-8"))
            if (kind is None or ev["kind"] == kind) and (task is None or ev["task"] == task):
                out.append(ev)
        return out

    def drive(self, pred, timeout: float = 40.0, step: float = 0.1):
        """Run supervisor ticks in-process until pred() is true."""
        end = time.time() + timeout
        while time.time() < end:
            orch.tick(orch.config())
            if pred():
                return True
            time.sleep(step)
        raise AssertionError("condition not reached within timeout; states: "
                             + json.dumps({k: v.get("state") for k, v in self.tasks().items()}))

    def cli(self, *args, timeout: float = 60) -> subprocess.CompletedProcess:
        env = dict(os.environ, ADCC_CONFIG=str(self.config_file))
        return subprocess.run([sys.executable, str(SRC / "orch.py"), *args], capture_output=True, text=True,
                              env=env, timeout=timeout)

    def wait_runners_gone(self, timeout: float = 60.0) -> None:
        """Every runner the test started must have exited by itself before cleanup (nothing is killed)."""
        end = time.time() + timeout
        while time.time() < end:
            live = [t for t in self.tasks().values()
                    if t.get("runner_pid") and orch.alive(t["runner_pid"], t.get("runner_start"))]
            if not live:
                return
            time.sleep(0.2)
        raise AssertionError("runner processes still alive after timeout")


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.wait_runners_gone()


@pytest.fixture
def make_env(tmp_path):
    made = []

    def factory(runtime=None, extra=None, sub="e"):
        d = tmp_path / sub
        d.mkdir()
        e = Env(d, runtime, extra)
        made.append(e)
        return e

    yield factory
    for e in made:
        e.wait_runners_gone()
