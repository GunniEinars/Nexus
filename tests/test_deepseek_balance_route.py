"""F02 (D26): the DeepSeek balance route's legitimate paths.

The route itself never loads a key (R22GO): a fresh key-free answer on disk is served as-is with nothing spawned,
and a missing answer is refreshed by running the launcher once, exactly as the owner would, whose silence leaves the
calm error. Synthetic answers only; nothing here calls a provider or the real launcher."""
import json
import subprocess
import sys
from pathlib import Path

from test_api import get, served  # noqa: F401 - fixture

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
LAUNCHER = SRC / "dcc.py"
ANSWER = {"available": True, "balances": [{"currency": "USD", "total": "7.42"}],
          "checked_utc": "2026-12-14T00:00:00Z", "error": None}


def test_a_fresh_key_free_answer_is_served_without_starting_the_launcher(served, monkeypatch):  # noqa: F811
    srv, _, state = served
    root = state.parent.parent.parent
    f = root / "providers" / "deepseek-balance.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(ANSWER), encoding="utf-8")

    def refuse(*args, **kwargs):
        raise AssertionError("the route started the launcher while a fresh key-free answer was present")

    monkeypatch.setattr(subprocess, "run", refuse)
    code, body, _ = get(srv, "/v1/providers/deepseek/balance")
    assert code == 200 and body == ANSWER


def test_without_an_answer_the_route_runs_the_launcher_once_and_serves_the_calm_error(served, monkeypatch):  # noqa: F811
    srv, _, state = served
    root = state.parent.parent.parent
    assert not (root / "providers" / "deepseek-balance.json").exists()
    calls = []

    class Done:
        returncode = 0

    def fake_run(argv, *args, **kwargs):
        calls.append({"argv": list(argv), **kwargs})
        return Done()                                                    # writes no answer, like a failed check

    monkeypatch.setattr(subprocess, "run", fake_run)
    code, body, _ = get(srv, "/v1/providers/deepseek/balance")
    assert code == 200 and body == {"available": None, "balances": [], "checked_utc": None,
                                    "error": "The balance could not be checked just now."}
    assert len(calls) == 1
    argv = calls[0]["argv"]
    assert len(argv) == 5 and argv[0] == sys.executable
    assert Path(argv[1]).resolve() == LAUNCHER.resolve()                 # same launcher, whichever sys.path form named it
    assert argv[2:] == ["provider", "balance", "deepseek"]
    assert calls[0]["env"]["DCC_DATA_ROOT"] == str(root)                 # the launcher answers about this data root
    assert calls[0]["timeout"] == 30 and calls[0]["stdin"] is subprocess.DEVNULL
