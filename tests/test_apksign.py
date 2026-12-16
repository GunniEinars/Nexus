"""D192 (CP13, owner mandate SIGN 1): NEXUS's trusted code signs a built APK with the owner's debug key, delivers it
only when it carries the owner's certificate, logs hashes only, and a worker can neither submit the signing command
nor reach the owner's keystore."""
import json
import subprocess
from pathlib import Path

import pytest

import apksign
import orch
from test_authority_commands import cmd
from test_goals import SQLITE


def fake_run(digest):
    def run(argv, **kw):
        if "sign" in argv:
            out = Path(argv[argv.index("--out") + 1])
            out.write_bytes(Path(argv[-1]).read_bytes() + b"SIGNED")
            assert not any(a.startswith("pass:") for a in argv)          # the password never on a command line
            assert argv[argv.index("--ks-pass") + 1] == argv[argv.index("--key-pass") + 1] == "env:NEXUS_KS_PASS"
            assert kw["env"]["NEXUS_KS_PASS"] == "android"
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.CompletedProcess(argv, 0, f"Signer #1 certificate SHA-256 digest: {digest}\n", "")
    return run


@pytest.fixture
def parts(tmp_path):
    repo = tmp_path / "AndroidControl-nexus"
    apk = repo / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b"APK")
    ks = tmp_path / "debug.keystore"
    ks.write_bytes(b"KS")
    return repo, apk, ks


def test_a_build_signed_with_the_owners_key_is_delivered_and_logged(parts, tmp_path):
    repo, apk, ks = parts
    out = apksign.output_path(repo, "m2-stage1", apk)
    rec = apksign.sign(apk, out, java=Path("java"), jar=Path("apksigner.jar"), keystore=ks,
                       run=fake_run(apksign.OWNER_CERT_PREFIX))
    assert rec["ok"] and out.is_file() and out.parent == tmp_path / "AndroidControl-nexus-builds" / "m2-stage1"
    assert out.name == "app-debug-signed.apk" and rec["output_sha256"] == apksign.sha256(out)
    apksign.log(tmp_path, rec)
    logged = json.loads((tmp_path / "signing" / "signing.jsonl").read_text(encoding="utf-8"))
    assert set(logged) >= {"input_sha256", "output_sha256", "cert_sha256"} and "pass" not in json.dumps(logged)


def test_a_build_without_the_owners_certificate_is_not_delivered(parts):
    repo, apk, ks = parts
    out = apksign.output_path(repo, "m2", apk)
    rec = apksign.sign(apk, out, java=Path("java"), jar=Path("apksigner.jar"), keystore=ks,
                       run=fake_run("d4bcf96f" + "0" * 56))  # same prefix, another key
    assert not rec["ok"] and "owner's certificate" in rec["refused"] and not out.exists()


def test_only_an_apk_inside_the_project_is_signed(parts):
    repo, apk, _ = parts
    assert apksign.resolve_apk(repo, "app/build/outputs/apk/debug/app-debug.apk") == apk.resolve()
    for bad in ("../x.apk", str(apk), "app/build.gradle", "missing.apk"):
        with pytest.raises(apksign.SignError):
            apksign.resolve_apk(repo, bad)
    with pytest.raises(apksign.SignError):
        apksign.output_path(repo, "../escape", apk)


def test_a_worker_may_not_submit_the_signing_command(make_env, monkeypatch):
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_TASK_ID", "T1")
    r, _ = cmd(e, "android_sign", {"apk": "app/x.apk", "label": "m2"})
    assert r.returncode != 0 and "never available to a worker" in (r.stdout + r.stderr)


def test_the_principal_may_submit_it(make_env, monkeypatch):
    """D26: NEXUS's own principal requests signing after a passing build (automatic, no hand step)."""
    e = make_env(extra=SQLITE)
    monkeypatch.setenv("ADCC_ROLE", "principal")
    r, out = cmd(e, "android_sign", {"apk": "app/x.apk", "label": "m2"})
    assert r.returncode == 0 and out["state"] == "accepted"


def test_a_worker_never_gets_the_owners_android_home(make_env):
    """The keystore never enters a worker's environment: workers have their own ANDROID_USER_HOME (D153)."""
    make_env()
    owner = str(Path.home() / ".android")
    src = Path(orch.__file__).read_text(encoding="utf-8")
    assert 'out["ANDROID_USER_HOME"] = str(home / ".android")' in src
    assert owner.lower() not in src.lower()
