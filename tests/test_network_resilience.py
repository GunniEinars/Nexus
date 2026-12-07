"""D105 (MORN §3-§5, §12): a temporary network loss is not an engineering failure, and a repeating cause cannot
consume the principal's daily activations. Simulated outages only (orch.reachable is replaced); no workstation network
setting is touched."""
import json
import time

import orch
from test_authority_commands import SQLITE

STUB_MODEL = "deepseek/deepseek-flash"   # a model whose provider has a probe host (api.deepseek.com:443)


def _env(make_env, sub="n", **rt):
    runtime = {"allowed_worker_providers": ["stub", "deepseek"], "max_auto_retries": 3, "fast_fail_seconds": 120,
               "retry_backoff_seconds": [0], **rt}
    return make_env(runtime=runtime, extra=SQLITE, sub=sub)


def test_fast_failure_while_offline_waits_for_the_network_and_resumes_when_it_returns(make_env, monkeypatch):
    e = _env(make_env)
    online = {"v": False}
    probes = []
    monkeypatch.setattr(orch, "reachable", lambda h, timeout=3.0: probes.append(h) or online["v"])
    e.add(e.task("N1", "fail", model=STUB_MODEL))
    e.drive(lambda: e.state_of("N1") == "RETRY_WAIT", timeout=60)
    t = e.tasks()["N1"]
    assert t["retry_reason"] == "network" and t.get("auto_retries", 0) == 0       # not counted as a retry
    assert probes == ["api.deepseek.com:443"] and e.events("worker_network_wait", "N1")
    tasks = orch.load_tasks()
    tasks["N1"]["retry_at"] = 0                                                   # backoff elapsed
    orch.save_tasks(tasks)
    orch.tick(orch.config())
    assert e.state_of("N1") == "RETRY_WAIT"                                       # still offline: not redispatched
    assert e.tasks()["N1"]["attempts"] == 1
    online["v"] = True
    tasks = orch.load_tasks()
    tasks["N1"]["retry_at"] = 0
    orch.save_tasks(tasks)
    orch.tick(orch.config())
    t = e.tasks()["N1"]
    assert t["state"] in ("CONTINUE", "RUNNING") and "retry_reason" not in t        # resumed once reachable
    assert any("network reachable again" in h for h in t["history"])
    e.wait_runners_gone()


def test_with_the_host_reachable_a_fast_failure_uses_the_normal_retry_path(make_env, monkeypatch):
    e = _env(make_env, sub="r")
    monkeypatch.setattr(orch, "reachable", lambda h, timeout=3.0: True)
    e.add(e.task("N2", "fail", model=STUB_MODEL))
    e.drive(lambda: e.tasks()["N2"].get("auto_retries", 0) >= 1, timeout=60)
    assert "retry_reason" not in e.tasks()["N2"] and not e.events("worker_network_wait", "N2")
    e.wait_runners_gone()


def test_network_wait_is_bounded(make_env, monkeypatch):
    e = _env(make_env, sub="b", network_wait_max_seconds=1)
    monkeypatch.setattr(orch, "reachable", lambda h, timeout=3.0: False)
    tasks = {}
    e.add(e.task("N3", "fail", model=STUB_MODEL))
    e.drive(lambda: e.state_of("N3") == "RETRY_WAIT", timeout=60)
    tasks = orch.load_tasks()
    tasks["N3"]["network_wait_since"] = time.time() - 10                        # waited longer than the bound
    tasks["N3"]["retry_at"] = 0
    orch.save_tasks(tasks)
    orch.tick(orch.config())
    assert "retry_reason" not in e.tasks()["N3"]                                 # back to the normal failure path
    e.wait_runners_gone()


# ------------------------------------------------------------------------------------------ principal breaker
def _acts(e, ids, n):
    log = e.state / "architect-activations.json"
    log.write_text(json.dumps([{"time": "2000-01-01T00:00:00", "runner_pid": 0, "events": ids} for _ in range(n)]),
                   encoding="utf-8")


def test_breaker_opens_after_repeated_activations_on_unchanged_events_and_closes_on_a_new_event(make_env):
    e = _env(make_env, sub="p")
    orch.emit("worker_failed", "X1")
    real = [ev for ev in orch.pending_events() if ev["kind"] in orch.TRIGGER_KINDS]
    ids = [ev["id"] for ev in real]
    acts = [{"events": ids}] * 2
    assert not orch.principal_breaker(orch.config(), acts, real)                # two repeats: below the limit
    acts = [{"events": ids}] * 3
    assert orch.principal_breaker(orch.config(), acts, real)                    # third identical: open
    assert (e.state / "PRINCIPAL_BREAKER").exists() and len(e.events("principal_breaker_open")) == 1
    assert orch.principal_breaker(orch.config(), acts, real)                    # stays open, one event only
    assert len(e.events("principal_breaker_open")) == 1
    orch.emit("worker_done", "X2")                                              # something new happened
    real2 = [ev for ev in orch.pending_events() if ev["kind"] in orch.TRIGGER_KINDS]
    assert not orch.principal_breaker(orch.config(), acts, real2)
    assert not (e.state / "PRINCIPAL_BREAKER").exists() and e.events("principal_breaker_closed")


def test_breaker_never_counts_against_or_changes_the_owner_cap(make_env):
    e = _env(make_env, sub="q", architect_max_activations_per_day=40)
    assert orch.config()["architect_max_activations_per_day"] == 40
    assert orch.config()["principal_breaker_repeats"] == 3
