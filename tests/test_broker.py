"""T2 capability broker prototype (D76): caller authentication by Job Object membership + Low integrity, issuer from
the pipe, closed verb set. Each refusal is paired with the legitimate path (D26)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="named pipes, jobs and integrity levels")

SRC = os.path.join(os.path.dirname(__file__), "..", "src", "command_center")
sys.path.insert(0, SRC)
import broker  # noqa: E402
import lowil  # noqa: E402
import ownedjob  # noqa: E402

CLIENT = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import broker
out = []
for verb, args in json.loads(open(sys.argv[3], encoding='utf-8').read()):
    try:
        out.append(broker.request(sys.argv[2], verb, args))
    except Exception as exc:
        out.append({"client_error": type(exc).__name__})
print(json.dumps(out))
'''


@pytest.fixture
def served(tmp_path):
    calls, audit = [], []

    def handler(issuer, verb, args):
        calls.append((issuer, verb, args))
        return {"verb": verb, "seen_issuer": issuer}

    job = ownedjob.OwnedJob()
    b = broker.Broker(job.handle, "worker:T1", {"status", "report"}, handler, audit.append).start()
    script = tmp_path / "client.py"
    script.write_text(CLIENT, encoding="utf-8")
    work = tmp_path / "w"
    work.mkdir()
    lowil.set_label(work, "LW", no_write_up=True)
    yield b, job, script, work, calls, audit
    b.close()
    job.terminate()
    job.close()


def run_client(spawn, script, work, pipe, reqs, tmp_path, name):
    out = tmp_path / f"{name}.json"
    reqf = work / f"{name}.req.json"
    reqf.write_text(json.dumps(reqs), encoding="utf-8")
    with open(out, "w", encoding="utf-8") as f:
        p = spawn([sys.executable, str(script), SRC, pipe, str(reqf)], str(work), f)
        code = p.wait(60)
    return json.loads(out.read_text(encoding="utf-8")), code


def test_low_client_in_the_runs_job_is_served_with_the_pipe_issuer(served, tmp_path):
    b, job, script, work, calls, audit = served
    reqs = [["status", {"issuer": "owner"}], ["report", {"note": "hi"}], ["approve", {"scope": "plan:x"}],
            ["set_state", {}]]
    res, _ = run_client(lambda a, cwd, f: job.spawn_low(a, cwd=cwd, env=dict(os.environ), stdout=f),
                        script, work, b.name, reqs, tmp_path, "in_job")
    assert res[0]["ok"] and res[0]["issuer"] == "worker:T1" and res[0]["result"]["seen_issuer"] == "worker:T1"
    assert res[1]["ok"]
    assert not res[2]["ok"] and "not allowed" in res[2]["error"]           # owner-only verb never brokered
    assert not res[3]["ok"] and "not allowed" in res[3]["error"]           # outside this run's verb set
    assert [c[1] for c in calls] == ["status", "report"]
    assert all(c[0] == "worker:T1" for c in calls)                         # a claimed issuer in args is ignored


def test_low_client_outside_the_job_is_refused(served, tmp_path):
    b, job, script, work, calls, audit = served
    res, _ = run_client(lambda a, cwd, f: lowil.spawn_low(a, cwd=cwd, env=dict(os.environ), stdout=f),
                        script, work, b.name, [["status", {}]], tmp_path, "no_job")
    assert res[0] == {"ok": False, "error": "unauthenticated"} and not calls
    assert any(r.get("reason") == "client is not in this run's job" for r in audit)


@pytest.mark.needs_medium
def test_medium_client_in_the_job_is_refused(served, tmp_path):
    b, job, script, work, calls, audit = served

    def spawn_medium(a, cwd, f):
        return job.spawn(a, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
    res, _ = run_client(spawn_medium, script, work, b.name, [["status", {}]], tmp_path, "medium")
    assert res[0] == {"ok": False, "error": "unauthenticated"} and not calls
    assert any(r.get("reason") == "client is not Low integrity" for r in audit)


def test_oversized_request_is_refused(served, tmp_path):
    b, job, script, work, calls, audit = served
    res, _ = run_client(lambda a, cwd, f: job.spawn_low(a, cwd=cwd, env=dict(os.environ), stdout=f),
                        script, work, b.name, [["report", {"note": "x" * 70_000}]], tmp_path, "big")
    assert not res[0].get("ok") and not calls


def test_owner_only_verbs_cannot_be_configured():
    job = ownedjob.OwnedJob()
    try:
        with pytest.raises(ValueError):
            broker.Broker(job.handle, "principal", {"status", "approve"}, lambda *a: {})
    finally:
        job.close()


def test_powershell_client_from_a_shell_in_the_job_is_served(served, tmp_path):
    """Agents call broker.ps1 from their PowerShell shell (a normal executable, so it stays in the run's job)."""
    b, job, script, work, calls, audit = served
    ps = os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    ps1 = os.path.join(SRC, "broker.ps1")
    out = tmp_path / "ps.txt"
    env = dict(os.environ, ADCC_BROKER_PIPE=b.name)
    with open(out, "w", encoding="utf-8") as f:
        p = job.spawn_low([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                           f"& '{ps1}' report note=hello"], cwd=str(work), env=env, stdout=f)
        p.wait(60)
    res = json.loads(out.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert res["ok"] and res["issuer"] == "worker:T1"
    assert calls == [("worker:T1", "report", {"note": "hello"})]
