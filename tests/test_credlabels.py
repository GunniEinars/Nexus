"""G21 (D98): harness credential-folder labelling on SCRATCH homes with synthetic secrets only. Each protection is
paired with the legitimate path (D26): the Medium owner keeps reading and refreshing, rollback restores access."""
import json
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows integrity labels")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "command_center"))
import credlabels  # noqa: E402
import lowil  # noqa: E402

SECRET = '{"tokens": {"refresh_token": "synthetic-not-a-real-token"}}'


def fake_home(tmp_path):
    home = tmp_path / "home"
    (home / ".codex" / "sessions").mkdir(parents=True)
    (home / ".codex" / "auth.json").write_text(SECRET)
    (home / ".codex" / "sessions" / "r.jsonl").write_text("{}")
    (home / ".claude").mkdir()
    (home / ".claude" / ".credentials.json").write_text(SECRET)
    (home / "AppData" / "Roaming" / "Antigravity").mkdir(parents=True)
    (home / "AppData" / "Roaming" / "Antigravity" / "state.json").write_text(SECRET)
    (home / "Documents").mkdir()
    (home / "Documents" / "not-a-target.txt").write_text("x")
    return home


@pytest.fixture(autouse=True)
def _owner_env(monkeypatch):
    monkeypatch.delenv("ADCC_TASK_ID", raising=False)
    monkeypatch.delenv("ADCC_ROLE", raising=False)


@pytest.mark.needs_medium
def test_apply_closes_folders_to_low_keeps_owner_and_refresh_then_rollback_restores(tmp_path):
    home = fake_home(tmp_path)
    base = credlabels.verify(home, tmp_path / "s0")
    assert any(p.endswith("auth.json") for p in base["exposed"])            # G21 as found: Low can open the token
    assert {i["path"] for i in credlabels.plan(home)} == {".codex", ".claude", "AppData/Roaming/Antigravity"}

    r = credlabels.apply(home)
    assert set(r["labelled"]) == {".codex", ".claude", "AppData/Roaming/Antigravity"}
    assert credlabels.manifest_path(home).is_file()
    v = credlabels.verify(home, tmp_path / "s1")
    assert v["checked"] >= 7 and v["exposed"] == []                          # folders and existing files closed

    auth = home / ".codex" / "auth.json"                                    # legitimate path: the Medium owner
    assert json.loads(auth.read_text())["tokens"]["refresh_token"].startswith("synthetic")
    tmp = auth.with_suffix(".tmp")                                          # a token refresh by file replacement
    tmp.write_text(SECRET.replace("synthetic", "synthetic-refreshed"))
    os.replace(tmp, auth)
    assert "refreshed" in auth.read_text()
    assert "NR" in lowil.label_of(auth)                                     # the replacement inherited the label
    assert credlabels.verify(home, tmp_path / "s2")["exposed"] == []

    assert "ML;" not in lowil.label_of(home / "Documents")                          # nothing outside the targets changed

    credlabels.rollback(home)
    assert not credlabels.manifest_path(home).exists()
    assert "ML;" not in lowil.label_of(home / ".codex")
    again = credlabels.verify(home, tmp_path / "s3")
    assert any(p.endswith("auth.json") for p in again["exposed"])            # rollback really restores access


@pytest.mark.needs_medium
def test_apply_refuses_twice_and_inside_agents_and_rollback_needs_a_manifest(tmp_path, monkeypatch):
    home = fake_home(tmp_path)
    with pytest.raises(RuntimeError, match="nothing to roll back"):
        credlabels.rollback(home)
    credlabels.apply(home, (".codex",))
    with pytest.raises(RuntimeError, match="applied before"):
        credlabels.apply(home, (".codex",))
    monkeypatch.setenv("ADCC_TASK_ID", "T1")
    with pytest.raises(RuntimeError, match="inside an agent"):
        credlabels.rollback(home)
    monkeypatch.delenv("ADCC_TASK_ID")
    assert credlabels.rollback(home)["restored"] == [".codex"]


@pytest.mark.needs_medium
def test_only_selected_targets_are_labelled_and_explicit_children_are_reported(tmp_path):
    home = fake_home(tmp_path)
    low_child = home / ".claude" / "lowdir"
    low_child.mkdir()
    lowil.set_label(low_child, "LW", no_write_up=True)                       # an explicit label does not inherit
    p = {i["path"]: i for i in credlabels.plan(home, (".claude",))}
    assert list(p) == [".claude"] and any(c.startswith("lowdir ") for c in p[".claude"]["explicit_children"])
    credlabels.apply(home, (".claude",))
    assert "ML;" not in lowil.label_of(home / ".codex")                             # not selected, not touched
    credlabels.rollback(home)


def test_cli_requires_confirmation_and_known_targets(tmp_path, capsys):
    home = fake_home(tmp_path)
    with pytest.raises(SystemExit):
        credlabels.main(["apply", "--home", str(home)])
    with pytest.raises(SystemExit):
        credlabels.main(["plan", "--home", str(home), "--only", "Documents"])
    assert credlabels.main(["plan", "--home", str(home)]) == 0
    assert ".codex" in capsys.readouterr().out
