"""D146 (owner mandate MUTATE): every owner-only `dcc` command refuses a managed principal and a managed worker with
its own reason (before any effect), and the owner's legitimate path still works (D26). Before this file, about 13 of
the 22 refusals had no test. The refusal is cooperative while agents run at Medium (G25)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"

# (argv, the action named in the refusal)
CASES = [
    (["project", "archive", "alpha"], "archive a project"),
    (["project", "init", "--id", "alpha", "--repo", "C:/nowhere", "--worker-model", "m/x",
      "--architect-model", "a"], "register a project"),
    (["runtime", "snapshot"], "create a runtime snapshot"),
    (["runtime", "promote", "abc123"], "promote a runtime"),
    (["service", "use-current"], "select the service interpreter"),
    (["api", "start"], "start the API"),
    (["supervisor", "start", "alpha"], "start a supervisor"),
    (["supervisor", "stop", "alpha"], "stop a supervisor"),
    (["terminal-host", "alpha", "T1"], "start a terminal host"),
    (["security", "agent-python", "provision", "3.14.10"], "manage the dedicated Python runtime"),
    (["security", "agent-git", "provision"], "manage the agent Git copy"),
    (["security", "labels", "apply"], "change security labels"),
    (["remote", "enable"], "remote enable"),
    (["remote", "serve"], "serve the remote gateway"),
    (["service", "autostart", "on"], "change the sign-in start"),
    (["gate", "run-anyway", "--reason", "x"], "override a waiting gate"),
    (["gate", "run", "--run-anyway", "x"], "run a gate on a busy host"),
    (["autonomy", "resume"], "resume all autonomy"),
    (["keeper", "run", "--once"], "run the keeper"),
    (["keeper", "enable"], "enable the keeper"),
    (["credentials", "set", "groq", "--stdin"], "set a provider credential"),
    (["credentials", "remove", "groq"], "remove a provider credential"),
    (["integrate", "alpha", "T1"], "integrate a task"),
    (["provider", "resume", "deepseek"], "resume a provider"),
    (["security", "host-labels", "apply"], "change host security labels"),
]


def dcc(root: Path, argv: list[str], **env_extra) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env.update(DCC_DATA_ROOT=str(root), **env_extra)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), *argv], capture_output=True, text=True, env=env,
                          input="", timeout=120)


@pytest.mark.parametrize("argv,action", CASES, ids=[a for _, a in CASES])
def test_an_owner_only_command_refuses_a_principal_and_a_worker(tmp_path, argv, action):
    root = tmp_path / "data"
    root.mkdir()
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    r = dcc(root, argv, ADCC_ROLE="principal")
    assert r.returncode != 0 and f"refusing to {action} from a managed principal session" in r.stderr, \
        (r.returncode, r.stdout[-300:], r.stderr[-300:])
    r = dcc(root, argv, ADCC_TASK_ID="T9")
    assert r.returncode != 0 and f"refusing to {action} from inside managed task T9" in r.stderr, r.stderr[-300:]
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == before   # no effect at all


def test_the_owner_path_still_works_for_safe_commands(tmp_path):
    """D26: the same commands without an agent identity are not refused (only side-effect-free ones run here)."""
    root = tmp_path / "data"
    root.mkdir()
    r = dcc(root, ["autonomy", "pause", "--reason", "owner test"])
    assert r.returncode == 0 and json.loads(r.stdout)["paused"] is True
    r = dcc(root, ["autonomy", "resume"])
    assert r.returncode == 0 and json.loads(r.stdout)["paused"] is False
    r = dcc(root, ["gate", "run-anyway", "--reason", "owner test"])
    assert r.returncode == 0 and json.loads(r.stdout)["by"] == "owner"
    r = dcc(root, ["credentials", "remove", "groq"])
    assert r.returncode == 0 and json.loads(r.stdout)["removed"] is False and "refusing" not in r.stderr
