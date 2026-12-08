"""D148 (owner mandate CREDIT): a provider's "insufficient balance" refusal is "out of credit", not a generic failure.
The task is parked (no retry, no backoff), dispatch to that provider pauses host-wide while others continue, the owner
sees an alert, and one owner action after a top-up resumes the parked work. Stubbed responses only."""
import json
import os
import subprocess
import sys
from pathlib import Path

import credit
import orch

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
KILO_402 = json.dumps({"type": "error", "error": {"name": "APIError", "data": {"message": "Insufficient Balance",
                                                                                "statusCode": 402}}})


def test_only_a_provider_error_reporting_no_credit_counts():
    assert credit.scan_text(KILO_402).startswith("out_of_credit: ")
    assert credit.scan_text(json.dumps({"type": "error", "error": {"name": "APIError", "statusCode": 402}}))
    assert credit.scan_text(json.dumps({"error": {"message": "Insufficient Balance", "code": "invalid_request"}}))
    # legitimate paths: other provider errors, and the agent's own words, are not "out of credit"
    assert credit.scan_text(json.dumps({"type": "error", "error": {"name": "APIError", "data": {
        "message": "Rate limit reached", "statusCode": 429}}})) is None
    assert credit.scan_text(json.dumps({"type": "error", "error": {"message": "failed at line 402 of parser.py"}})) is None
    assert credit.scan_text(json.dumps({"type": "text", "part": {"text": "handle Insufficient Balance (402)"}})) is None
    assert credit.scan_text("Insufficient Balance") is None                 # not a JSON error line


def dcc(root, *args, **env_extra):
    env = {k: v for k, v in os.environ.items() if k not in ("ADCC_ROLE", "ADCC_TASK_ID")}
    env.update(DCC_DATA_ROOT=str(root), **env_extra)
    return subprocess.run([sys.executable, str(SRC / "dcc.py"), *args], capture_output=True, text=True, env=env,
                          timeout=120)


def test_out_of_credit_parks_the_task_holds_the_provider_and_one_owner_action_resumes(make_env, tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env(runtime={"max_workers": 1})
    ds = "deepseek/deepseek-flash"
    e.add(e.task("D1", "nocredit", priority=10, model=ds))
    e.drive(lambda: e.state_of("D1") == "HOLD")
    t = e.tasks()["D1"]
    assert t["hold_reason"] == "out_of_credit:deepseek" and not t.get("auto_retries")   # parked, never retried
    h = credit.hold(root, "deepseek")
    assert h and h["message"] == "DeepSeek credit exhausted: top up to continue" and h["first"].endswith("/D1")
    alert = e.events("provider_out_of_credit", task="D1")
    assert len(alert) == 1 and alert[0]["provider"] == "deepseek"
    assert not e.events("worker_failed", task="D1") and not e.events("worker_fast_fail_retry", task="D1")

    # further DeepSeek dispatch pauses; another provider's task still runs (legitimate path)
    e.add(e.task("D2", "done", priority=20, model=ds), e.task("M1", "done", priority=30))
    e.drive(lambda: e.state_of("M1") == "WORKER_DONE")
    assert e.state_of("D2") == "READY" and e.events("provider_hold_wait", task="D2")
    for _ in range(3):
        orch.tick(orch.config())
    assert e.state_of("D1") == "HOLD"                                      # no retry while the hold stands

    # the owner's one action after a top-up (here: the stub now succeeds)
    Path(t["prompt_file"]).write_text(Path(t["prompt_file"]).read_text(encoding="utf-8")
                                      .replace("STUB-MODE: nocredit", "STUB-MODE: done"), encoding="utf-8")
    assert dcc(root, "provider", "resume", "deepseek", ADCC_ROLE="principal").returncode != 0   # owner only
    r = dcc(root, "provider", "resume", "deepseek", "--reason", "topped up")
    assert r.returncode == 0 and json.loads(r.stdout)["was_held"] is True
    assert credit.hold(root, "deepseek") is None
    e.drive(lambda: e.state_of("D1") == "WORKER_DONE" and e.state_of("D2") == "WORKER_DONE")
    assert e.events("provider_credit_resumed", task="D1")
    audit = [json.loads(l) for l in (root / "provider-holds" / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert audit[-1]["by"] == "owner" and audit[-1]["reason"] == "topped up" and audit[-1]["refusals"] == 1
    e.wait_runners_gone()


def test_other_failures_keep_their_handling_and_set_no_hold(make_env, tmp_path, monkeypatch):
    """D26: an ordinary fast failure (even one whose text mentions 402) still auto-retries, and holds nothing."""
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setenv("DCC_DATA_ROOT", str(root))
    e = make_env()
    e.add(e.task("D3", "textcredit", model="deepseek/deepseek-flash"))
    e.drive(lambda: e.tasks()["D3"].get("auto_retries"))
    assert e.state_of("D3") != "HOLD" and credit.hold(root, "deepseek") is None
    assert not e.events("provider_out_of_credit")
    e.wait_runners_gone()
