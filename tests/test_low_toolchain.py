"""D138 (H1.2): the Low toolchain. A Low worker's PATH holds only the owner's listed folders (never adb, the emulator
or tailscale, never the owner's PATH); JDK, Gradle (offline, read-only dependency cache, Gradle home in the agent
folder) and the Android SDK (environment only) are provided; `node_modules` is linked read-only and its target is never
relabelled; Kilo's bash denies adb. Each refusal has its legitimate path (D26). Synthetic folders only."""
import fnmatch
import os
import sys
from pathlib import Path

import pytest

import orch
from test_mode1_preview import m1_env

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity levels")


def fake_toolchain(tmp_path: Path) -> dict:
    tc = tmp_path / "tc"
    for d in ("jdk17/bin", "gradle-8.11.1/bin", "node", "sdk/platform-tools", "sdk/emulator", "sdk/build-tools/34.0.0",
              "gradle-cache/modules-2", "ts"):
        (tc / d).mkdir(parents=True, exist_ok=True)
    (tc / "sdk/platform-tools/adb.exe").write_bytes(b"")
    (tc / "sdk/emulator/emulator.exe").write_bytes(b"")
    (tc / "ts/tailscale.exe").write_bytes(b"")
    (tc / "node/node.exe").write_bytes(b"")
    return {"java_home": str(tc / "jdk17"), "gradle_home": str(tc / "gradle-8.11.1"),
            "gradle_ro_dep_cache": str(tc / "gradle-cache"), "android_sdk": str(tc / "sdk"),
            "path_dirs": [str(tc / "node"), str(tc / "sdk/platform-tools"), str(tc / "sdk/emulator"), str(tc / "ts")],
            "ro_links": {"apps/desktop/node_modules": str(tmp_path / "main" / "node_modules"), "../escape": "C:/x"}}


def test_only_listed_folders_and_never_a_device_or_tailnet_tool(tmp_path):
    out = orch.low_toolchain({"low_toolchain": fake_toolchain(tmp_path)})
    tc = tmp_path / "tc"
    assert out["path_dirs"] == [str(tc / "jdk17" / "bin"), str(tc / "gradle-8.11.1" / "bin"), str(tc / "node")]
    assert set(out["refused"]) >= {str(tc / "sdk/platform-tools"), str(tc / "sdk/emulator"), str(tc / "ts"),
                                   "ro_link ../escape"}
    assert out["env"]["JAVA_HOME"] == str(tc / "jdk17") and out["env"]["ANDROID_HOME"] == str(tc / "sdk")
    assert out["env"]["GRADLE_RO_DEP_CACHE"] == str(tc / "gradle-cache") and out["gradle"] is True
    assert list(out["ro_links"]) == [str(Path("apps/desktop/node_modules"))]
    assert orch.low_toolchain({}) == {"path_dirs": [], "env": {}, "refused": [], "ro_links": {}, "gradle": False}


def test_the_low_path_is_an_explicit_allowlist(make_env, tmp_path):
    m1_env(make_env, tmp_path, low_toolchain=fake_toolchain(tmp_path))
    ad = tmp_path / "agents" / "x"
    (ad / "home").mkdir(parents=True)
    env = orch.low_worker_env({"PATH": r"C:\owner\everything;C:\Android\platform-tools"}, ad)
    entries = env["PATH"].split(os.pathsep)
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    tc = tmp_path / "tc"
    allowed = {*orch.S.extra_path, str(ad / "bin"), str(tc / "jdk17" / "bin"), str(tc / "gradle-8.11.1" / "bin"),
               str(tc / "node"), str(Path(sysroot) / "System32"), sysroot,
               str(Path(sysroot) / "System32" / "WindowsPowerShell" / "v1.0")}
    git_dir = [e for e in entries if e not in allowed]
    assert len(git_dir) <= 1 and all(Path(g, "git.exe").exists() or Path(g, "git.cmd").exists() for g in git_dir), \
        git_dir                                                         # the only other entry: the agents' Git
    for e in entries:
        low = e.lower().replace("\\", "/")
        assert "platform-tools" not in low and "emulator" not in low and "tailscale" not in low, e
        assert not any(Path(e, x).exists() for x in orch.LOW_PATH_FORBIDDEN), e
    assert r"C:\owner\everything" not in entries                         # never the owner's PATH
    assert env["JAVA_HOME"] == str(tc / "jdk17") and env["ANDROID_HOME"] == str(tc / "sdk")
    assert env["GRADLE_USER_HOME"] == str(ad / "home" / ".gradle")       # Low-writable, inside the agent folder
    init = (ad / "home" / ".gradle" / "init.d" / "nexus-offline.gradle").read_text(encoding="utf-8")
    assert "gradle.startParameter.offline = true" in init
    assert env["GRADLE_RO_DEP_CACHE"] == str(tc / "gradle-cache")
    assert env["NEXUS_VITE_CACHE_DIR"].startswith(str(ad))
    assert env["ANDROID_USER_HOME"] == str(ad / "home" / ".android")    # never the owner's ~/.android (H1.2)


def test_without_a_toolchain_the_low_path_is_unchanged(make_env, tmp_path):
    """D26: a project without `low_toolchain` keeps its earlier Low environment (no Gradle, no SDK)."""
    m1_env(make_env, tmp_path)
    ad = tmp_path / "agents" / "y"
    (ad / "home").mkdir(parents=True)
    env = orch.low_worker_env({"PATH": "C:/owner"}, ad)
    assert "GRADLE_USER_HOME" not in env and "ANDROID_HOME" not in env and "JAVA_HOME" not in env


def test_kilo_bash_denies_adb_but_not_ordinary_commands():
    denied = lambda c: any(fnmatch.fnmatchcase(c, p) for p in orch.LOW_BASH_DENY)
    for c in ("adb devices", "adb", "gradle installDebug && adb install app.apk",
              r"C:\Users\x\Android\platform-tools\adb.exe shell", "fastboot flash boot x.img"):
        assert denied(c), c
    for c in ("gradle --offline testDebugUnitTest assembleDebug", "cat docs/adb-notes.md", "git status"):
        assert not denied(c), c


@pytest.mark.needs_medium
def test_node_modules_is_linked_read_only_and_never_relabelled(make_env, tmp_path):
    import lowil
    nm = tmp_path / "main" / "node_modules"
    (nm / "pkg").mkdir(parents=True)
    (nm / "pkg" / "index.js").write_text("module.exports = 1\n", encoding="utf-8")
    before = lowil.label_of(nm)
    m1_env(make_env, tmp_path, low_toolchain={"ro_links": {"apps/desktop/node_modules": str(nm)}})
    repo = tmp_path / "clone" / "repo"
    (repo / "apps" / "desktop").mkdir(parents=True)
    lowil.set_label(repo, "LW", no_write_up=True)                          # as ensure_agent_clone does, first
    assert orch.link_ro(repo, orch.config()) == [str(Path("apps/desktop/node_modules"))]
    link = repo / "apps" / "desktop" / "node_modules"
    assert (link / "pkg" / "index.js").read_text(encoding="utf-8") == "module.exports = 1\n"   # readable
    assert lowil.label_of(nm) == before                                    # the target keeps its own label
    assert "LW" not in lowil.label_of(nm)
    assert orch.link_ro(repo, orch.config()) == []                         # idempotent


def test_workers_are_at_low_by_default_and_mode0_is_an_explicit_choice():
    """D138 (H1.2): no profile means restricted-workers (fails closed to Low); mode0 must be chosen."""
    assert orch.security_profile({}) == orch.RESTRICTED_WORKERS
    assert orch.security_profile({"security_profile": None}) == orch.RESTRICTED_WORKERS
    assert orch.security_profile({"security_profile": "mode0"}) == "mode0"      # legitimate path (D26)


def test_a_new_project_is_registered_at_low_unless_mode0_is_chosen(tmp_path):
    import json
    import subprocess
    src = Path(__file__).resolve().parents[1] / "src" / "command_center" / "dcc.py"
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env["DCC_DATA_ROOT"] = str(tmp_path / "data")
    for name, extra, want in (("lowp", [], "restricted-workers"), ("devp", ["--security-profile", "mode0"], "mode0")):
        repo = tmp_path / name
        repo.mkdir()
        for a in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                                 "commit", "-q", "--allow-empty", "-m", "init"]):
            subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
        r = subprocess.run([sys.executable, str(src), "project", "init", "--id", name, "--repo", str(repo),
                            "--worker-model", "deepseek/deepseek-flash", "--architect-model", "opus",
                            "--worker-command", "w.exe", "--architect-command", "a.exe", *extra],
                           capture_output=True, text=True, env=env, timeout=120)
        assert r.returncode == 0, r.stderr
        cfg = json.loads((tmp_path / "data" / "projects" / name / "command_center.json").read_text(encoding="utf-8"))
        assert cfg["runtime"]["security_profile"] == want, name
