"""Syntax gate for the native-lane UI drivers (mission R8, WS4).

Every driver listed in ``DRIVERS`` must exist and parse as an ECMAScript module. ``node --check`` only parses;
it executes nothing and opens no socket. Each R8 task appends its driver here (R8A: ``preview_drive.mjs``).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Runtime snapshots carry only src/ and tests/: the drivers live under docs/, so promotion runs skip this module.
pytestmark = pytest.mark.skipif(not (REPO_ROOT / "docs" / "operations" / "probes").is_dir(),
                                reason="probe drivers are not part of a runtime snapshot")

# One repository-relative path per driver. R8B and R8C append one entry each; R9A adds the refreshed gallery; R9B adds
# the file and worktree inspection driver; R9C adds the native element inspection driver; R14D re-checks the refreshed
# gallery, which gains the service health panel, the Codex card and the optional Checkpoints panel.
DRIVERS = [
    "docs/operations/probes/preview_drive.mjs",
    "docs/operations/probes/goals_drive.mjs",
    "docs/operations/probes/visual_import_drive.mjs",
    "docs/operations/probes/gallery_drive.mjs",
    "docs/operations/probes/mobile_gallery_drive.mjs",
    "docs/operations/probes/files_drive.mjs",
    "docs/operations/probes/inspect_drive.mjs",
]

GALLERY_DRIVER = "docs/operations/probes/gallery_drive.mjs"
# R14D: each screen the refreshed gallery must drive. Checked as source markers so the list cannot silently regress;
# node --check above proves the file still parses as an ES module.
GALLERY_R14D_MARKERS = (
    "Service health",
    "button.set-nav-item",
    "data-harness-detail='codex'",
    "Checkpoints",
    "settings-service-health",
    "connections-codex",
)


def _node_major(node: str) -> int | None:
    """Major version reported by ``node --version``; None when it cannot be read."""
    try:
        result = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    match = re.match(r"v(\d+)\.", result.stdout.strip())
    return int(match.group(1)) if match else None


@pytest.mark.parametrize("driver", DRIVERS, ids=lambda path: Path(path).stem)
def test_driver_syntax(driver: str) -> None:
    path = REPO_ROOT / driver
    assert path.is_file(), f"driver is listed but does not exist: {driver}"
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not on PATH")
    major = _node_major(node)
    if major is None or major < 22:
        pytest.skip(f"Node.js >= 22 is required; found {major if major is not None else 'unknown'}")
    result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, f"node --check failed for {driver}:\n{result.stderr or result.stdout}"


def test_gallery_driver_covers_r14d_screens() -> None:
    """The refreshed gallery keeps the R14D screens: service health, the Codex card, the optional checkpoints panel."""
    source = (REPO_ROOT / GALLERY_DRIVER).read_text(encoding="utf-8")
    missing = [marker for marker in GALLERY_R14D_MARKERS if marker not in source]
    assert not missing, f"{GALLERY_DRIVER} is missing R14D screen hooks: {', '.join(missing)}"
