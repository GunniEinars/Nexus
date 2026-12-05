"""D82: the principal's narrowly scoped broker operations. Validation, the owner gates (D66, D72) and MERGED only via
the hardened integrate are tested on both paths (D26). Under Option B these bind the channel, not a Medium principal."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import orch

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="named pipes and jobs")


def H():
    return orch.principal_broker_handler()


def test_register_task_validates_and_registers(make_env):
    make_env()
    h = H()
    r = h("principal", "register_task", {"id": "PB1", "branch": "pb1-work", "write_scope": ["src/"],
                                         "prompt": "Synthetic task.\nSTUB-MODE: done\n"})
    assert r["registered"] == "PB1"
    t = orch.load_tasks()["PB1"]
    assert t["write_scope"] == ["src/**"] and t["registered_by"] == "principal"
    assert Path(t["prompt_file"]).read_text(encoding="utf-8").startswith("Synthetic task")
    for bad in ({"id": "pb1", "branch": "x", "prompt": "p"}, {"id": "PB2", "branch": "../main", "prompt": "p"},
                {"id": "PB3", "branch": "ok", "write_scope": ["../etc"], "prompt": "p"},
                {"id": "PB4", "branch": "ok", "prompt": ""}, {"id": "PB1", "branch": "dup", "prompt": "p"}):
        with pytest.raises(ValueError):
            h("principal", "register_task", bad)


def test_set_state_keeps_the_owner_gates(make_env):
    e = make_env()
    h = H()
    h("principal", "register_task", {"id": "PB5", "branch": "pb5", "prompt": "STUB-MODE: done\n"})
    with pytest.raises(ValueError, match="MERGED only via integrate"):
        h("principal", "set_state", {"id": "PB5", "state": "MERGED"})
    assert h("principal", "set_state", {"id": "PB5", "state": "HOLD"})["state"] == "HOLD"
    tasks = orch.load_tasks()
    tasks["PB5"]["plan_hold"] = "MSG-1"
    orch.save_tasks(tasks)
    with pytest.raises(ValueError, match="owner"):
        h("principal", "set_state", {"id": "PB5", "state": "READY"})            # D66: only the owner releases


def test_integrate_merges_a_clean_task_and_refuses_a_violation(make_env):
    e = make_env()
    e.add(e.task("PI", "done"), e.task("PV", "done", write_scope=["src/"]))
    e.drive(lambda: e.state_of("PI") == "WORKER_DONE" and e.state_of("PV") == "WORKER_DONE")
    h = H()
    r = h("principal", "integrate", {"id": "PI"})
    assert e.state_of("PI") == "MERGED"
    log = subprocess.run(["git", "-C", str(e.repo), "log", "--oneline", "-1"], capture_output=True, text=True).stdout
    assert "Merge PI" in log and (e.repo / "stub-output.txt").exists() and r["merged"]
    with pytest.raises(ValueError, match="scope"):                              # D72 gate holds through the broker
        h("principal", "integrate", {"id": "PV"})
    assert e.state_of("PV") == "WORKER_DONE"


def test_medium_principal_in_its_job_is_served_and_outsiders_are_refused(make_env, tmp_path):
    make_env()
    import broker
    import ownedjob
    job = ownedjob.OwnedJob()
    audit = []
    b = broker.Broker(job.handle, "principal", orch.PRINCIPAL_BROKER_VERBS, H(), audit.append, require_low=False).start()
    src = Path(orch.__file__).parent
    client = tmp_path / "c.py"
    client.write_text("import json, sys\nsys.path.insert(0, sys.argv[1])\nimport broker\n"
                      "print(json.dumps(broker.request(sys.argv[2], 'status', {})))\n", encoding="utf-8")
    try:
        out = tmp_path / "in.txt"
        with open(out, "w") as f:
            p = job.spawn([sys.executable, str(client), str(src), b.name], stdout=f, stderr=subprocess.STDOUT)
            p.wait(60)
        assert json.loads(out.read_text().strip().splitlines()[-1])["ok"]
        r = subprocess.run([sys.executable, str(client), str(src), b.name], capture_output=True, text=True, timeout=60)
        assert json.loads(r.stdout.strip().splitlines()[-1]) == {"ok": False, "error": "unauthenticated"}
    finally:
        b.close()
        job.terminate()
        job.close()
