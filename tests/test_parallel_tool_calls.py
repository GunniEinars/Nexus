"""DS1 (parallel tool calls): every guard gives the same verdict when many calls arrive at once as when they arrive
one by one, and no shared state leaks between calls (D26: normal path and every refusal/edge case).

The guards are exercised through their real public entry points: path_boundary's allowlist builders, the privacy
guard's references_protected, integrate.in_scope, budget.check, stall_watch.blockers and the JavaScript
path-boundary plugin's exported hook (driven under Node through tests/js/path_boundary_parallel.mjs when node is
available).
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import budget
import integrate
import path_boundary
import stall_watch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "src" / "command_center" / "kilo_plugins" / "nexus-path-boundary.js"
JS_RUNNER = ROOT / "tests" / "js" / "path_boundary_parallel.mjs"
NODE = shutil.which("node") or str(Path.home() / "nodejs" / "node.exe")
NODE_AVAILABLE = bool(shutil.which("node")) or Path(NODE).exists()
WORKERS = 8


def _parallel(fn, items):
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(fn, items))


def _allowed_by_external_rules(rules: dict[str, str], path: str) -> bool:
    for rule, verdict in rules.items():
        if rule == "*" or verdict != "allow":
            continue
        if rule.endswith("/*"):
            if path.startswith(rule[:-1]):
                return True
        elif path == rule:
            return True
    return rules.get("*") == "allow"


def test_path_boundary_allowlist_verdicts_are_stable_under_parallel_calls(tmp_path):
    """path_boundary.py's Python side is its allowlist builder (it has no per-path judge); 50 mixed allowed/refused
    paths are classified through external_allowlist's rules from 8 threads, matching sequential verdicts, and the
    builders keep no shared state (with_boundary copies each config)."""
    done = tmp_path / "state" / "done" / "T1.json"
    lock = tmp_path / "locks" / "HEAVY.lock"
    module_dir = tmp_path / "src"
    privacy_dir = tmp_path / "privacy"
    python_dir = tmp_path / "py"
    temp_dir = tmp_path / "tmp"

    allowed = [
        done,
        done.parent / "T2.json",
        lock,
        lock.parent / "HEAVY.queue" / "slot.json",
    ]
    allowed += [module_dir / f"mod{i}.py" for i in range(7)]
    allowed += [privacy_dir / f"file{i}.py" for i in range(5)]
    allowed += [python_dir / f"lib{i}.py" for i in range(4)]
    allowed += [temp_dir / f"work{i}.tmp" for i in range(5)]
    assert len(allowed) == 25

    refused = [
        done.parent,
        lock.parent / "OTHER.lock",
        module_dir.parent / "elsewhere.py",
    ]
    refused += [tmp_path / "outside" / f"item{i}.txt" for i in range(22)]
    assert len(refused) == 25
    paths = allowed + refused
    assert len(paths) == 50

    def verdict(path: Path) -> bool:
        rules = path_boundary.external_allowlist(done, [lock], module_dir, privacy_dir, python_dir, str(temp_dir))
        return _allowed_by_external_rules(rules, path.as_posix())

    sequential = [verdict(path) for path in paths]
    concurrent = _parallel(verdict, paths)
    assert sequential == [True] * 25 + [False] * 25
    assert concurrent == sequential
    assert not any(concurrent[25:])

    configs = [{"plugin": [f"existing-{i}"]} for i in range(50)]
    snapshot = copy.deepcopy(configs)
    sequential_cfg = [path_boundary.with_boundary(cfg) for cfg in configs]
    concurrent_cfg = _parallel(path_boundary.with_boundary, configs)
    assert concurrent_cfg == sequential_cfg
    assert all(item["plugin"] == [path_boundary.plugin_url(), f"existing-{i}"]
               for i, item in enumerate(concurrent_cfg))
    assert configs == snapshot


def test_privacy_guard_references_protected_is_stable_under_parallel_calls(tmp_path, monkeypatch):
    """references_protected against a temporary protected-roots config (never the real one): 50 mixed protected and
    harmless texts/cwds give the same verdict concurrently as sequentially; protected stays refused."""
    protected = tmp_path / "secret-root"
    protected.mkdir()
    normal = tmp_path / "normal"
    normal.mkdir()
    cfg = {
        "roots": [str(protected)],
        "markers": ["zz-private-marker"],
        "protected_path_patterns": [r"(?:^|[/\\\s\"'])qual-secret[^/\\\s\"']*"],
    }
    cfg_file = tmp_path / "roots.json"
    cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setenv("ADCC_PRIVACY_CONFIG", str(cfg_file))
    import content_free

    p = protected.as_posix()
    n = normal.as_posix()
    protected_texts = [str(protected / f"file{i}.txt") for i in range(10)]
    protected_texts += [f'Get-Content "{p}/f{i}.txt"' for i in range(5)]
    protected_texts += [
        "zz-private-marker",
        "prefix zz-private-marker suffix",
        "ZZ-PRIVATE-MARKER",
        "xzz-private-markerx",
        "qual-secret-1",
        "/tmp/qual-secret-2/x",
        f"cd {p}",
        f"Write-Output {p}/a",
    ]
    assert len(protected_texts) == 23
    protected_cases = [(text, None) for text in protected_texts] + [
        (f"{n}/a.txt", p),
        ("echo ok", p),
    ]
    harmless_texts = [
        f"{n}/a.txt",
        "pytest tests -q",
        "rg -n TODO src",
        "git status",
        "python -m pytest -q tests",
        "echo hello",
        "git diff --stat",
    ] + [f"scan {n}/file{i}.py" for i in range(16)]
    assert len(harmless_texts) == 23
    harmless_cases = [(text, None) for text in harmless_texts] + [
        (f"{n}/b.txt", n),
        ("echo ok", n),
    ]
    cases = protected_cases + harmless_cases
    assert len(cases) == 50

    def verdict(case: tuple[str, str | None]) -> str | None:
        text, cwd = case
        return content_free.references_protected(text, cwd)

    sequential = [verdict(case) for case in cases]
    concurrent = _parallel(verdict, cases)
    assert len(concurrent) == len(cases)
    assert concurrent == sequential
    assert all(sequential[:25]) and all(verdict(case) is not None for case in protected_cases)
    assert all(item is None for item in sequential[25:])


def test_scope_check_in_scope_is_stable_under_parallel_calls():
    """integrate.in_scope gives the same verdict for in-scope and out-of-scope paths concurrently and sequentially."""
    patterns = ["src/feature.py", "tests/test_*.py", "docs/**", "reports/"]
    inside = [
        "src/feature.py",
        "SRC/Feature.py",
        "src\\feature.py",
        "src/feature.py/part",
        "tests/test_alpha.py",
        "tests/test_b.py",
        "docs/guide.md",
        "docs/sub/x.txt",
        "reports/DS1.md",
        "reports\\DS1.md",
        "./src/feature.py",
        "src/feature.py/sub/deep.py",
    ]
    outside = [
        "src/other.py",
        "README.md",
        "tests/other.py",
        "tests/test_alpha.txt",
        "docsx/guide.md",
        "other/src/feature.py",
        "src/featurex.py",
        "reportsx/DS1.md",
        "src/feature.pyc",
        "src/feature",
        "other/reports/DS1.md",
        "docs",
    ]
    cases = [inside[i % len(inside)] for i in range(25)] + [outside[i % len(outside)] for i in range(25)]
    assert len(cases) == 50
    snapshot = list(patterns)

    def verdict(path: str) -> bool:
        return integrate.in_scope(path, patterns)

    sequential = [verdict(path) for path in cases]
    concurrent = _parallel(verdict, cases)
    assert sequential == [True] * 25 + [False] * 25
    assert concurrent == sequential
    assert patterns == snapshot


def test_budget_check_is_deterministic_and_does_not_mutate_inputs():
    """budget.check on copies of one goal/usage gives identical results from 8 threads and leaves every input dict
    (goal, nested budget, usage) unchanged."""
    scenarios = [
        (
            {"id": "g1", "budget": {"principal_activations": 5, "worker_hours": 2, "deepseek_usd": 2.0,
                                    "until_utc": "2026-12-12T00:00:00Z"}},
            {"principal_activations": 1, "worker_seconds": 3600},
            "2026-12-11T00:00:00Z",
        ),
        (
            {"id": "g2", "budget": {"principal_activations": 5, "worker_hours": 2, "deepseek_usd": 2.0,
                                    "until_utc": "2026-12-12T00:00:00Z"}},
            {"principal_activations": 5, "deepseek_cost": 2.5},
            "2026-12-12T00:00:01Z",
        ),
    ]
    for goal, usage, now in scenarios:
        snapshot_goal = copy.deepcopy(goal)
        snapshot_usage = copy.deepcopy(usage)
        budget.check(goal, usage, now)
        assert goal == snapshot_goal and usage == snapshot_usage

    def run_copy(scenario):
        goal, usage, now = scenario
        g, u = copy.deepcopy(goal), copy.deepcopy(usage)
        before_g, before_u = copy.deepcopy(g), copy.deepcopy(u)
        result = budget.check(g, u, now)
        return result, g == before_g, u == before_u

    sequential = [run_copy(scenario) for scenario in scenarios]
    assert sequential[0][0] == {"ok": True, "exceeded": [], "reason": ""}
    assert sequential[1][0]["ok"] is False and sequential[1][0]["exceeded"]
    assert all(goal_ok and usage_ok for _, goal_ok, usage_ok in sequential)

    tasks = [scenarios[i % len(scenarios)] for i in range(32)]
    concurrent = _parallel(run_copy, tasks)
    assert len(concurrent) == 32
    assert all(item[1] and item[2] for item in concurrent)
    expected = [sequential[i % len(scenarios)][0] for i in range(32)]
    assert [item[0] for item in concurrent] == expected


NOW = 1_800_000_000.0


def test_stall_watch_blockers_is_stable_under_parallel_calls_on_the_same_task_table():
    """blockers on the same task dict from 8 threads gives identical results and leaves every input unchanged."""
    tasks = {
        "T1": {"state": "READY", "depends_on": ["T2"], "write_scope": ["src/a.py"], "hold_reason": None},
        "T2": {"state": "WORKER_DONE", "depends_on": [], "write_scope": ["src/a.py"], "hold_reason": None},
        "T3": {"state": "HOLD", "depends_on": [], "write_scope": [], "hold_reason": "Waiting for owner approval #12"},
        "T4": {"state": "ACCEPTED", "depends_on": [], "write_scope": ["src/b.py"], "hold_reason": None},
        "T5": {"state": "RUNNING", "depends_on": [], "write_scope": ["src/b.py"], "hold_reason": None},
        "T6": {"state": "READY", "depends_on": ["T1"], "write_scope": ["src/c.py"], "hold_reason": None},
        "T7": {"state": "HOLD", "depends_on": [], "write_scope": [], "hold_reason": ""},
    }
    principal = {"active": False, "since_epoch": NOW - 3600.0}
    limit = {"type": "weekly_reserve", "resume_utc": "2026-12-14T20:00:00Z", "reason": "reserve reached"}
    running: list[str] = []
    snapshot = copy.deepcopy((tasks, running, principal, limit))

    def call(_=None):
        return stall_watch.blockers(tasks, NOW, running_workers=running, gate=None, principal=principal,
                                    limit=limit, last_progress_epoch=NOW - 900.0, quiet_after_s=600.0)

    sequential = call()
    assert sequential["stuck"] is True
    assert sequential["blockers"]
    assert (tasks, running, principal, limit) == snapshot

    concurrent = _parallel(call, range(32))
    assert len(concurrent) == 32
    assert all(result == sequential for result in concurrent)
    assert (tasks, running, principal, limit) == snapshot


@pytest.mark.skipif(not NODE_AVAILABLE,
                    reason="node is not available; the JavaScript path-boundary concurrency runner cannot run")
def test_js_path_boundary_plugin_gives_identical_verdicts_under_promise_all():
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("ONEDRIVE")}
    result = subprocess.run([NODE, str(JS_RUNNER), str(PLUGIN)], capture_output=True, text=True,
                            timeout=60, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    out = json.loads(result.stdout.strip().splitlines()[-1])
    assert out["ok"] is True
    assert out["mismatches"] == 0 and out["wrong"] == 0
    assert out["refused"] > 0 and out["allowed"] > 0
    assert out["total"] == out["refused"] + out["allowed"]
