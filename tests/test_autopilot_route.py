"""D185 (plan item 6): the Autopilot preflight route answers the fixed checklist from the project's real state; a paused
project or a parked principal fails the start, and an ordinary ready project passes with a run limit set."""
from test_api import get, served  # noqa: F401 - fixture

ORDER = ["principal_wakes", "keys_present", "toolchain", "preconditions", "budget", "run_until"]


def items(body):
    return {i["key"]: i for i in body["items"]}


def test_a_ready_project_passes_preflight_with_a_run_limit(served):  # noqa: F811
    srv, _, state = served
    code, body, _ = get(srv, "/v1/projects/proj/autopilot/preflight?run_until=hours&hours=8")
    assert code == 200 and [i["key"] for i in body["items"]] == ORDER
    got = items(body)
    assert got["principal_wakes"]["state"] != "fail" and got["run_until"]["state"] == "ok"
    assert got["preconditions"]["state"] == "ok"
    assert body["ok"] is True                                                    # D26: the legitimate path


def test_a_paused_project_fails_the_start(served):  # noqa: F811
    srv, _, state = served
    (state / "PAUSE").write_text("2026-12-15T01:00:00+00:00", encoding="utf-8")
    code, body, _ = get(srv, "/v1/projects/proj/autopilot/preflight?run_until=back")
    assert code == 200 and body["ok"] is False and items(body)["principal_wakes"]["state"] == "fail"


def test_a_parked_principal_fails_the_start_and_says_until_when(served):  # noqa: F811
    import json
    import time
    srv, _, state = served
    (state / "PRINCIPAL_LIMIT").write_text(json.dumps({"type": "weekly_reserve", "resets_at": time.time() + 3600}),
                                           encoding="utf-8")
    code, body, _ = get(srv, "/v1/projects/proj/autopilot/preflight?run_until=back")
    item = items(body)["principal_wakes"]
    assert body["ok"] is False and item["state"] == "fail" and "UTC" in item["detail"]


def test_an_unknown_project_is_404(served):  # noqa: F811
    srv, _, _ = served
    code, _, _ = get(srv, "/v1/projects/nope/autopilot/preflight")
    assert code == 404


def test_the_budget_line_reads_the_launchers_balance_file(served):  # noqa: F811
    """The launcher writes `total` (deepseek_balance); the 16 Dec preflight showed "not reported" because the route
    read `total_balance`. Found by running the preflight against the installed runtime."""
    import json
    srv, _, state = served
    f = state.parents[2] / "providers" / "deepseek-balance.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"available": True, "balances": [{"currency": "USD", "total": "14.10"}]}), encoding="utf-8")
    code, body, _ = get(srv, "/v1/projects/proj/autopilot/preflight?run_until=back")
    item = items(body)["budget"]
    assert code == 200 and "not reported" not in item["detail"] and "14.10" in item["detail"]
