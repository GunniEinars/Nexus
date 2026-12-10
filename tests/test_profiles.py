"""D46: execution profiles — capability manifests, layered resolution with origins, exact-token validation (refuse,
never translate), out-of-band environment handling, isolation, and the supervisor contract (frozen at dispatch,
unsupported never launches, applied configuration recorded on run.ended). Stub workers only; no provider calls."""
from __future__ import annotations

import json

import pytest

import orch
import profiles
import store as st

SQLITE = {"event_store": True, "project_id": "p-prof", "scheduler_authority": "sqlite"}


def test_manifests_are_valid_and_match_installed_help_tokens():
    cc = profiles.load_manifest("claude-code")
    kilo = profiles.load_manifest("kilo")
    assert cc["controls"]["reasoning_effort"]["values"] == ["low", "medium", "high", "xhigh", "max"]
    assert cc["controls"]["reasoning_effort"]["cli"] == "--effort"
    assert kilo["controls"]["reasoning_effort"]["cli"] == "--variant"
    assert kilo["controls"]["reasoning_effort"]["models"]["deepseek/deepseek-flash"]["values"] == ["low", "medium", "high"]
    assert profiles.load_manifest("no-such-harness") is None


def test_resolution_precedence_and_origin():
    r = profiles.resolve([("task", "T1", {"reasoning_effort": "high"}), ("global", "g", {"reasoning_effort": "low"}),
                          ("project", "p", {"reasoning_effort": None})])           # None = inherit
    assert r["reasoning_effort"] == {"value": "high", "level": "task", "origin": "T1"}
    assert profiles.resolve([("global", "g", {"reasoning_effort": "low"})])["reasoning_effort"]["level"] == "global"
    assert profiles.resolve([]) == {}
    with pytest.raises(ValueError):
        profiles.resolve([("galaxy", "x", {"reasoning_effort": "low"})])
    with pytest.raises(ValueError):
        profiles.resolve([("task", "x", {"temperature": 0.2})])                   # not a declared control


def test_nothing_requested_applies_nothing_and_claims_nothing():
    """A7: the current configuration (no effort flag) is preserved and reported truthfully."""
    for harness, model in (("claude-code", "opus"), ("kilo", "deepseek/deepseek-flash"), (None, None)):
        argv, recs = profiles.apply(harness, model, {})
        assert argv == []
        assert recs[0]["applied"]["state"] == "not_set" and recs[0]["requested"] is None
        assert recs[0]["confirmed"] == {"value": None, "state": "unknown", "evidence": recs[0]["confirmed"]["evidence"]}


def test_exact_tokens_are_applied_and_unsupported_values_refused_never_translated():
    req = lambda v: {"reasoning_effort": {"value": v, "level": "role", "origin": "principal"}}
    argv, recs = profiles.apply("claude-code", "opus", req("xhigh"))
    assert argv == ["--effort", "xhigh"] and recs[0]["applied"] == {"value": "xhigh", "via": "--effort xhigh", "state": "applied"}
    assert recs[0]["requested_from"] == "role:principal" and recs[0]["confirmed"]["state"] == "unknown"
    with pytest.raises(profiles.Unsupported, match="supported: low, medium, high, xhigh, max"):
        profiles.apply("claude-code", "opus", req("ultra"))
    argv, recs = profiles.apply("kilo", "deepseek/deepseek-flash", req("medium"))
    assert argv == ["--variant", "medium"]                                          # exact token, not "high"
    assert recs[0]["provider_effective_documented"] == "high" and "maps medium to high" in recs[0]["warning"]
    with pytest.raises(profiles.Unsupported):                                       # provider has max; harness does not
        profiles.apply("kilo", "deepseek/deepseek-flash", req("max"))
    with pytest.raises(profiles.Unsupported, match="not supported for kilo / other/model"):
        profiles.apply("kilo", "other/model", req("high"))                          # undeclared model
    with pytest.raises(profiles.Unsupported):
        profiles.apply(None, "x", req("high"))                                      # unknown harness


def test_out_of_band_env_never_silently_outranks_an_applied_value():
    req = {"reasoning_effort": {"value": "high", "level": "project", "origin": "p"}}
    _, recs = profiles.apply("claude-code", "opus", req)
    env = {"CLAUDE_CODE_EFFORT_LEVEL": "low", "PATH": "x"}
    profiles.adjust_env(env, recs)
    assert "CLAUDE_CODE_EFFORT_LEVEL" not in env and recs[0]["out_of_band_removed"] == "CLAUDE_CODE_EFFORT_LEVEL"
    _, recs = profiles.apply("claude-code", "opus", {})
    env = {"CLAUDE_CODE_EFFORT_LEVEL": "low"}
    profiles.adjust_env(env, recs)
    assert env == {"CLAUDE_CODE_EFFORT_LEVEL": "low"}                               # not ours to change (A7)
    assert recs[0]["out_of_band"]["value"] == "low"                                 # but recorded: it decides
    assert profiles.adjust_env({}, recs) == {}


def test_overrides_do_not_leak_between_tasks_roles_or_projects():
    p1 = {"project_id": "p1", "execution": {"worker": {"reasoning_effort": "high"}}}
    p2 = {"project_id": "p2"}
    t_over = {"id": "A", "execution": {"reasoning_effort": "low"}}
    t_plain = {"id": "B"}
    res = lambda role, cfg, t=None: profiles.resolve(profiles.layers_for(role, cfg, {}, t)).get("reasoning_effort")
    assert res("worker", p1, t_over)["value"] == "low" and res("worker", p1, t_plain)["value"] == "high"
    assert res("worker", p2, t_plain) is None                                       # other project unaffected
    assert res("principal", p1) is None                                             # other role unaffected
    g = {"execution": {"principal": {"reasoning_effort": "medium"}}}
    assert profiles.resolve(profiles.layers_for("principal", p2, g))["reasoning_effort"]["level"] == "global"


def test_supervisor_unsupported_profile_never_launches(make_env):
    e = make_env(extra=SQLITE, runtime={"execution": {"worker": {"reasoning_effort": "high"}}})  # stub: no manifest
    e.add(e.task("U1", "done"))
    e.drive(lambda: e.state_of("U1") == "DISPATCH_FAILED")
    t = orch.load_tasks()["U1"]
    assert "execution profile" in json.dumps(t.get("history"))
    assert not (e.state / "runs" / "U1-1.json").exists() and t.get("attempts", 0) == 0


def test_supervisor_records_applied_configuration_on_run_ended(make_env):
    """Positive path (D26): with nothing configured the task runs exactly as before and its run says so."""
    e = make_env(extra=SQLITE)
    e.add(e.task("P1", "done"))
    e.drive(lambda: e.state_of("P1") == "WORKER_DONE")
    t = orch.load_tasks()["P1"]
    assert t["execution_applied"]["argv"] == []
    s = st.Store(e.state / "dcc.sqlite3", "p-prof")
    try:
        ended = [x for x in s.read_since(0, limit=500) if x["kind"] == "run.ended" and x["run_id"] == "P1-1"]
        assert ended and ended[0]["payload"]["execution"][0]["applied"]["state"] == "not_set"
    finally:
        s.close()


def test_set_execution_command_validates_stores_and_resets(make_env, monkeypatch):
    """D50: the owner command refuses undeclared values, stores declared ones as project overrides, and an omitted
    value returns to Model default. Applied at the next dispatch/activation; nothing running is changed."""
    from test_authority_commands import cmd
    e = make_env(extra=SQLITE)
    monkeypatch.setattr(orch.S, "architect_command", ["C:/x/claude.exe"])   # validation only; nothing is launched
    cmd(e, "set_execution", {"role": "principal", "control": "reasoning_effort", "value": "ultra"}, cid="c-exec-bad1")
    cmd(e, "set_execution", {"role": "principal", "control": "reasoning_effort", "value": "xhigh"}, cid="c-exec-ok01")
    e.drive(lambda: all(c["state"] in ("succeeded", "rejected", "failed")
                        for c in st.Store(e.state / "dcc.sqlite3", "p-prof").commands()))
    s = st.Store(e.state / "dcc.sqlite3", "p-prof")
    try:
        by = {c["command_id"]: c for c in s.commands()}
    finally:
        s.close()
    assert by["c-exec-bad1"]["state"] == "rejected" and "supported: low, medium, high, xhigh, max" in by["c-exec-bad1"]["result"]["error"]
    assert by["c-exec-ok01"]["state"] == "succeeded" and "next principal activation" in by["c-exec-ok01"]["result"]["applies"]
    assert json.loads((e.state / "config.json").read_text(encoding="utf-8"))["execution"]["principal"] == {"reasoning_effort": "xhigh"}
    argv, recs = orch.principal_execution(orch.config())
    assert argv == ["--effort", "xhigh"] and recs[0]["requested_from"].startswith("project:")
    cmd(e, "set_execution", {"role": "principal", "control": "reasoning_effort"}, cid="c-exec-def1")   # back to default
    e.drive(lambda: st.Store(e.state / "dcc.sqlite3", "p-prof").get_command("c-exec-def1")["state"] == "succeeded")
    assert orch.principal_execution(orch.config())[0] == []


def test_harness_is_identified_by_file_name_never_by_directory():
    r"""D54 (found while reviewing R2A): paths such as ...\Temp\claude\... or ...\kilo-cache\... must not change
    attribution; the executable's (or interpreted script's) file name decides."""
    assert profiles.harness_id([r"C:\Users\x\.local\bin\claude.exe"]) == "claude-code"
    assert profiles.harness_id([r"C:\x\kilocode.kilo-code-7.8.40-win32-x64\bin\kilo.exe"]) == "kilo"
    assert profiles.harness_id(["claude"]) == "claude-code" and profiles.harness_id(["kilo"]) == "kilo"
    assert profiles.harness_id([r"C:\Temp\claude\scratch\python.exe", r"C:\Temp\claude\repo\tests\stubs\stub_worker.py"]) is None
    assert profiles.harness_id([r"C:\kilo\tools\python.exe", r"D:\kilo-runs\stub_architect.py"]) is None
    assert profiles.harness_id([r"C:\Temp\claude\w.exe"]) is None
    assert profiles.harness_id([]) is None


def test_harness_also_recognises_codex_and_the_antigravity_cli_agy():
    """R4D: attribute the Codex and agy executables to their manifests, still by file name only. ``agy`` maps to
    the ``antigravity`` harness id used by the R4E manifest, not to the executable's own name."""
    assert profiles.harness_id(["codex"]) == "codex"
    assert profiles.harness_id([r"C:\Users\x\AppData\Roaming\npm\codex.cmd"]) == "codex"
    assert profiles.harness_id([r"C:\Tools\codex-cli.exe"]) == "codex"
    assert profiles.harness_id(["agy"]) == "antigravity"
    assert profiles.harness_id([r"C:\Users\x\AppData\Local\agy\bin\agy.exe"]) == "antigravity"
    assert profiles.harness_id(["antigravity"]) == "antigravity"
    # Existing attribution is unchanged.
    assert profiles.harness_id(["claude"]) == "claude-code" and profiles.harness_id(["kilo"]) == "kilo"
    # Directory names still never attribute, including the new names.
    assert profiles.harness_id([r"C:\codex\scratch\python.exe", r"C:\codex\repo\tests\stubs\stub_worker.py"]) is None
    assert profiles.harness_id([r"D:\agy\tools\python.exe", r"D:\agy-runs\stub_architect.py"]) is None
    assert profiles.harness_id([r"C:\Temp\agy\w.exe"]) is None


def test_codex_manifest_is_a_draft_with_no_credentials_and_the_documented_invocation():
    """R4D: the manifest loads through the same schema as kilo/claude, is explicitly unqualified, and documents
    exactly the argv shape the adapter builds. It contains environment variable *names* only, never values."""
    m = profiles.load_manifest("codex")
    assert m is not None
    assert m["schema"] == "nexus.exec-capabilities/1"
    assert m["qualified"] is False
    assert m["harness"]["id"] == "codex"
    assert m["harness"]["tested_version"] is None
    assert m["harness"]["draft"] == "not qualified"
    assert m["roles"] == ["worker"]
    assert m["invocation"]["command"] == [
        "codex", "exec", "--json", "--sandbox", "workspace-write",
        "-m", "<model>", "-c", "model_reasoning_effort=<effort>", "--cd", "<worktree>", "-",
    ]
    assert m["invocation"]["resume_command"][-3:] == ["resume", "<thread_id>", "-"]
    assert m["invocation"]["prompt"] == "stdin" and m["invocation"]["ephemeral_flag"] == "--ephemeral"
    assert m["auth"]["required_route"] == "chatgpt"
    assert m["auth"]["refused_routes"] == ["api_key"]
    assert m["auth"]["refusal"] == "api_key_route_not_authorized"
    assert m["auth"]["detection"]["credential_contents_read"] is False
    assert m["environment"]["strip"] == ["OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"]
    assert m["environment"]["adds"] == []
    assert m["controls"]["reasoning_effort"]["values"] == [
        "none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent", "custom",
    ]
