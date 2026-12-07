"""Per-harness transcript discovery (R13A; CONSOL §30; docs/research/conversation-checkpoints.md §2.2.2/§2.3.1).

Every test uses a disposable home under ``tmp_path``.  The module is asserted to construct paths and ``stat``
only: no transcript or SQLite database is opened, read or hashed.  Refusals are checked with their legitimate
counterparts (D26).
"""
import builtins
import io
import os
import pathlib
import sqlite3

import pytest

import checkpoints as cp
import transcripts as tr

SESSION = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def fake_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return home


def claude_path(home, cwd, session=SESSION):
    encoded = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in cwd)
    return home / ".claude" / "projects" / encoded / f"{session}.jsonl"


def make_claude(home, cwd, session=SESSION):
    path = claude_path(home, cwd, session)
    path.parent.mkdir(parents=True)
    path.write_text("synthetic transcript, never read\n", encoding="utf-8")
    return path


def assert_refused(code, fn, *args, **kwargs):
    with pytest.raises(cp.CheckpointRefused) as caught:
        fn(*args, **kwargs)
    assert caught.value.code == code, caught.value.detail
    return caught.value


# ----------------------------------------------------------------------------------------------- Claude Code
def test_claude_supported_path_is_derived_and_content_never_opened(fake_home, monkeypatch):
    cwd = r"C:\work\example-project"
    expected = make_claude(fake_home, cwd)

    def forbidden(*args, **kwargs):
        raise AssertionError("transcript content was opened or read")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(io, "open", forbidden)
        patch.setattr(pathlib.Path, "open", forbidden)
        patch.setattr(pathlib.Path, "read_text", forbidden)
        patch.setattr(pathlib.Path, "read_bytes", forbidden)
        result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)

    assert result == {
        "harness": "claude-code",
        "session_id": SESSION,
        "support": tr.SUPPORTED,
        "locator": str(expected),
        "kind": "jsonl",
        "reason": tr.REASON_CLAUDE_FOUND,
    }
    assert expected.read_text(encoding="utf-8") == "synthetic transcript, never read\n"


def test_claude_project_key_replaces_every_non_alphanumeric_character(fake_home):
    cwd = r"C:\Users\test_user\my project!"
    expected = fake_home / ".claude" / "projects" / "C--Users-test-user-my-project-" / f"{SESSION}.jsonl"
    expected.parent.mkdir(parents=True)
    expected.write_text("synthetic\n", encoding="utf-8")
    result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)
    assert result["locator"] == str(expected)


def test_claude_absent_path_is_still_reported(fake_home):
    cwd = r"C:\work\absent"
    result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)
    expected = claude_path(fake_home, cwd)
    assert result["support"] == tr.SUPPORTED
    assert result["locator"] == str(expected)
    assert result["kind"] == "jsonl"
    assert result["reason"] == tr.REASON_CLAUDE_ABSENT
    assert not expected.exists()


def test_claude_non_regular_path_is_reported(fake_home):
    cwd = r"C:\work\directory"
    path = claude_path(fake_home, cwd)
    path.mkdir(parents=True)                       # a directory, not a transcript file
    result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)
    assert result["support"] == tr.SUPPORTED
    assert result["locator"] == str(path)
    assert result["reason"] == tr.REASON_CLAUDE_NOT_REGULAR


def test_claude_missing_cwd_is_partial(fake_home):
    result = tr.locate("claude-code", SESSION, home=fake_home)
    assert result["support"] == tr.PARTIAL
    assert result["locator"] is None
    assert result["kind"] == "jsonl"
    assert result["reason"] == tr.REASON_CLAUDE_NO_CWD


def test_claude_oversized_project_key_is_partial(fake_home):
    cwd = "C:\\" + ("a" * 220)
    result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)
    assert result["support"] == tr.PARTIAL
    assert result["locator"] is None
    assert result["reason"] == tr.REASON_CLAUDE_LONG


def test_claude_reserved_encoded_component_is_refused(fake_home):
    assert_refused(cp.INVALID_INPUT, tr.locate, "claude-code", SESSION, cwd="CON", home=fake_home)


def test_claude_accepts_a_pathlib_cwd(fake_home):
    cwd = pathlib.Path(r"C:\work\pathlib")
    expected = make_claude(fake_home, str(cwd))
    result = tr.locate("claude-code", SESSION, cwd=cwd, home=fake_home)
    assert result["locator"] == str(expected)
    assert result["reason"] == tr.REASON_CLAUDE_FOUND


# ----------------------------------------------------------------------------------------------- Kilo
def test_kilo_is_partial_store_locator_when_present(fake_home):
    store = fake_home / ".local" / "share" / "kilo"
    store.mkdir(parents=True)
    result = tr.locate("kilo", "ses_abc123", home=fake_home)
    assert result == {
        "harness": "kilo",
        "session_id": "ses_abc123",
        "support": tr.PARTIAL,
        "locator": str(store),
        "kind": "sqlite",
        "reason": tr.REASON_KILO_PRESENT,
    }


def test_kilo_is_partial_store_locator_when_absent(fake_home):
    result = tr.locate("kilo", "ses_abc123", home=fake_home)
    assert result["support"] == tr.PARTIAL
    assert result["locator"] == str(fake_home / ".local" / "share" / "kilo")
    assert result["kind"] == "sqlite"
    assert result["reason"] == tr.REASON_KILO_ABSENT


def test_kilo_non_directory_store_is_reported_absent(fake_home):
    store = fake_home / ".local" / "share" / "kilo"
    store.parent.mkdir(parents=True)
    store.write_text("not a directory\n", encoding="utf-8")
    result = tr.locate("kilo", "ses_abc123", home=fake_home)
    assert result["locator"] == str(store)
    assert result["reason"] == tr.REASON_KILO_ABSENT


def test_kilo_never_opens_the_database(fake_home, monkeypatch):
    (fake_home / ".local" / "share" / "kilo").mkdir(parents=True)

    def forbidden(*args, **kwargs):
        raise AssertionError("the Kilo SQLite database was opened")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", forbidden)
        result = tr.locate("kilo", "ses_abc123", home=fake_home)
    assert result["support"] == tr.PARTIAL
    assert result["kind"] == "sqlite"


# ----------------------------------------------------------------------------------------------- Codex / others
def test_codex_is_partial_with_date_based_layout(fake_home):
    result = tr.locate("codex", SESSION, home=fake_home)
    assert result["harness"] == "codex"
    assert result["support"] == tr.PARTIAL
    assert result["locator"] is None
    assert result["kind"] == "jsonl"
    assert "sessions/<YYYY>/<MM>/<DD>/rollout-" in result["reason"]
    assert "<session_id>.jsonl" in result["reason"]


def test_antigravity_alias_is_unsupported(fake_home):
    result = tr.locate("agy", "conversation-1", home=fake_home)
    assert result["harness"] == "antigravity"
    assert result["support"] == tr.UNSUPPORTED
    assert result["locator"] is None
    assert result["kind"] is None
    assert result["reason"] == tr.REASON_ANTIGRAVITY


@pytest.mark.parametrize("harness,reason", [
    ("pi", tr.REASON_PI),
    ("acp", tr.REASON_ACP),
])
def test_pi_and_acp_are_unsupported(fake_home, harness, reason):
    result = tr.locate(harness, "session-1", home=fake_home)
    assert result["harness"] == harness
    assert result["support"] == tr.UNSUPPORTED
    assert result["locator"] is None
    assert result["kind"] is None
    assert result["reason"] == reason


def test_unknown_harness_is_unsupported(fake_home):
    result = tr.locate("gemini", "session-1", home=fake_home)
    assert result["harness"] == "gemini"
    assert result["support"] == tr.UNSUPPORTED
    assert result["locator"] is None
    assert result["kind"] is None
    assert result["reason"] == tr.REASON_UNKNOWN


# ----------------------------------------------------------------------------------------------- aliases / input
@pytest.mark.parametrize("alias,canonical", [
    ("claude", "claude-code"),
    ("Claude-Code", "claude-code"),
    ("KILO", "kilo"),
    ("CODEX", "codex"),
    ("AGY", "antigravity"),
    ("Antigravity", "antigravity"),
    ("Pi", "pi"),
    ("ACP", "acp"),
])
def test_harness_names_are_case_insensitive_and_aliased(fake_home, alias, canonical):
    result = tr.locate(alias, "session-1", home=fake_home)
    assert result["harness"] == canonical


@pytest.mark.parametrize("session_id", [
    "",
    "   ",
    "a/b",
    "a\\b",
    "a b",
    "a\tb",
    "a\nb",
    "a\x00b",
    "..",
    ".",
    "-flag",
    ".hidden",
    "trailing.",
    "trailing ",
    "CON",
    "nul.txt",
    "LPT1",
    "café",
    "a:b",
    "a" * (cp.MAX_ID + 1),
])
def test_non_token_session_ids_are_refused(fake_home, session_id):
    assert_refused(cp.INVALID_INPUT, tr.locate, "claude-code", session_id, cwd="C:\\work", home=fake_home)


@pytest.mark.parametrize("session_id", [SESSION, "ses_abc123", "thread.1-2_3"])
def test_plain_tokens_are_accepted(fake_home, session_id):
    result = tr.locate("kilo", session_id, home=fake_home)
    assert result["session_id"] == session_id


@pytest.mark.parametrize("bad_harness", [None, 1, 3.5, ["kilo"], b"kilo"])
def test_non_text_harness_is_refused(fake_home, bad_harness):
    assert_refused(cp.INVALID_INPUT, tr.locate, bad_harness, "session-1", home=fake_home)


@pytest.mark.parametrize("bad_path", [1, object(), ""])
def test_non_path_cwd_is_refused(fake_home, bad_path):
    assert_refused(cp.INVALID_INPUT, tr.locate, "claude-code", SESSION, cwd=bad_path, home=fake_home)


def test_cwd_control_character_is_refused(fake_home):
    assert_refused(cp.INVALID_INPUT, tr.locate, "claude-code", SESSION, cwd="C:\\work\n", home=fake_home)


@pytest.mark.parametrize("bad_home", [1, "", "bad\x00home"])
def test_non_path_or_unsafe_home_is_refused(bad_home):
    assert_refused(cp.INVALID_INPUT, tr.locate, "kilo", "ses_abc", home=bad_home)


# ----------------------------------------------------------------------------------------------- I/O contract
def test_discovery_never_lists_a_directory(fake_home, monkeypatch):
    (fake_home / ".local" / "share" / "kilo").mkdir(parents=True)

    def forbidden(*args, **kwargs):
        raise AssertionError("discovery listed a directory")

    with monkeypatch.context() as patch:
        patch.setattr(os, "listdir", forbidden)
        patch.setattr(os, "scandir", forbidden)
        patch.setattr(os, "walk", forbidden)
        patch.setattr(os, "open", forbidden)
        claude = tr.locate("claude-code", SESSION, cwd=r"C:\work\io", home=fake_home)
        kilo = tr.locate("kilo", "ses_abc", home=fake_home)
    assert claude["support"] == tr.SUPPORTED
    assert kilo["support"] == tr.PARTIAL
