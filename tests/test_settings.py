"""The configuration interface: location, relative-path resolution, placeholder refusal, runtime layering."""
import json
import os

import pytest

import adcc_settings


def test_env_var_relative_paths_and_pinning(tmp_path, monkeypatch):
    cfg = tmp_path / "cc.json"
    cfg.write_text(json.dumps({"root": "ws", "repo": "repo", "worker_command": ["w.exe"],
                               "architect_command": ["a.exe"], "runtime": {"max_workers": 7}}), encoding="utf-8")
    monkeypatch.setenv("ADCC_CONFIG", str(cfg))
    s = adcc_settings.load()
    assert s.root == (tmp_path / "ws").resolve()
    assert s.state == (tmp_path / "state").resolve()            # beside the config file
    assert s.heavy_lock == s.root / "locks" / "HEAVY.lock"
    assert s.worktree_parent == s.root and s.main_checkout == s.repo
    assert s.session_process_names == {"w.exe", "a.exe"}
    assert s.runtime_defaults["max_workers"] == 7 and s.runtime_defaults["tick_seconds"] == 30
    assert os.environ["ADCC_CONFIG"] == str(cfg.resolve())


def test_default_file_in_cwd(tmp_path, monkeypatch):
    (tmp_path / "command_center.json").write_text("{}", encoding="utf-8")
    monkeypatch.delenv("ADCC_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    assert adcc_settings.load().config_file == (tmp_path / "command_center.json").resolve()


def test_missing_configuration_is_reported(tmp_path, monkeypatch):
    monkeypatch.delenv("ADCC_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="no configuration"):
        adcc_settings.load()


def test_placeholders_refused(tmp_path):
    cfg = tmp_path / "cc.json"
    cfg.write_text(json.dumps({"_comment": "<fine>", "runtime": {"model": "<provider/model>"}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="runtime.model"):
        adcc_settings.load(cfg)


def test_example_config_is_valid_json_with_placeholders():
    from pathlib import Path
    example = Path(__file__).resolve().parents[1] / "config" / "command_center.example.json"
    with pytest.raises(SystemExit, match="placeholder"):
        adcc_settings.load(example)   # loading the unedited example must fail fast
