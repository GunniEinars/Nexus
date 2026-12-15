"""D193: the launcher's DeepSeek model check records only the alias DeepSeek reports and its system fingerprint (never
the key, even when the call fails), and each dispatched deepseek worker carries that check in its receipt."""
import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "command_center"
sys.path.insert(0, str(SRC))
import credstore  # noqa: E402
import dcc  # noqa: E402
import orch  # noqa: E402

KEY = "sk-test-SECRET-123"


def test_the_probe_keeps_the_model_and_fingerprint_but_never_the_key(tmp_path, monkeypatch):
    monkeypatch.setattr(credstore, "get_secret", lambda root, name: KEY)
    seen = {}

    def post(url, data, headers):
        seen.update(headers=headers, body=json.loads(data))
        return 200, json.dumps({"model": "deepseek-flash", "system_fingerprint": "fp_abc", "choices": []})
    out = dcc.provider_model_probe(tmp_path, post=post)
    assert out["answered_model"] == "deepseek-flash" and out["system_fingerprint"] == "fp_abc" and out["error"] is None
    assert seen["body"]["max_tokens"] == 1 and seen["headers"]["Authorization"] == f"Bearer {KEY}"
    saved = (tmp_path / "providers" / "deepseek-model.json").read_text(encoding="utf-8")
    assert KEY not in saved and KEY not in json.dumps(out)


def test_a_failing_call_never_echoes_the_key(tmp_path, monkeypatch):
    monkeypatch.setattr(credstore, "get_secret", lambda root, name: KEY)

    def post(url, data, headers):
        raise RuntimeError(f"connection failed with {headers['Authorization']}")
    out = dcc.provider_model_probe(tmp_path, post=post)
    assert out["error"] and KEY not in json.dumps(out)
    assert KEY not in (tmp_path / "providers" / "deepseek-model.json").read_text(encoding="utf-8")


def test_a_deepseek_worker_receipt_carries_the_check(make_env, tmp_path, monkeypatch):
    monkeypatch.setenv("DCC_DATA_ROOT", str(tmp_path))
    make_env()
    (tmp_path / "providers").mkdir()
    (tmp_path / "providers" / "deepseek-model.json").write_text(json.dumps(
        {"answered_model": "deepseek-flash", "system_fingerprint": "fp_abc", "checked_utc": "2026-12-15T22:59:27Z"}),
        encoding="utf-8")
    assert orch.provider_model_receipt("deepseek/deepseek-flash") == {
        "alias": "deepseek-flash", "system_fingerprint": "fp_abc", "checked_utc": "2026-12-15T22:59:27Z"}
    assert orch.provider_model_receipt("anthropic/claude-x") is None                    # D26: others untouched
