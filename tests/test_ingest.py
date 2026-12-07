"""Ingester: cursors, partial lines, malformed lines, normalizer faults, idempotent re-ingest, truncation."""
import json

import pytest

import contracts as c
import ingest
import store as st


def fake_normalize(obj, line_no, ctx):
    if obj.get("boom"):
        raise RuntimeError("normalizer bug")
    if obj.get("sessionID"):
        ctx.session_id = obj["sessionID"]
    if obj.get("type") == "text":
        return [ctx.event("message.final", line_no, {"role": "assistant", "chars": len(obj["text"])},
                          content=obj["text"])]
    if obj.get("type") == "invalid":
        return [{"kind": "garbage"}]
    return [ctx.event("provider.unknown", line_no, {"provider_type": str(obj.get("type"))})]


@pytest.fixture
def env(tmp_path):
    s = st.Store(tmp_path / "dcc.sqlite3", "p1")
    log = tmp_path / "T1-1.jsonl"

    def ctx():
        return c.RunContext("p1", "T1", 1, "T1-1", "kilo", "deepseek/deepseek-flash", "worker", "T1-1.jsonl")
    yield s, log, ctx
    s.close()


def write(log, *lines, mode="ab"):
    with open(log, mode) as f:
        for ln in lines:
            f.write(ln if isinstance(ln, bytes) else (json.dumps(ln) + "\n").encode())


def test_partial_line_waits_and_reingest_is_idempotent(env):
    s, log, ctx = env
    write(log, {"type": "text", "text": "hi", "sessionID": "ses_1"}, b'{"type": "text", "te')
    r1 = ingest.ingest_log(s, log, ctx(), fake_normalize)
    assert r1["lines"] == 1 and r1["events"] == 1 and r1["pending_bytes"] > 0
    write(log, b'xt": "second"}\n')
    r2 = ingest.ingest_log(s, log, ctx(), fake_normalize)
    assert r2["lines"] == 1 and r2["events"] == 1 and r2["pending_bytes"] == 0
    assert ingest.ingest_log(s, log, ctx(), fake_normalize)["lines"] == 0      # nothing new
    s.db.execute("DELETE FROM ingest_cursors")                                   # lost cursor: full re-read
    assert ingest.ingest_log(s, log, ctx(), fake_normalize)["events"] == 0      # ... adds no duplicates
    evs = s.read_since(0, include_content=True)
    assert [e["content"] for e in evs] == ["hi", "second"]
    assert evs[1]["session_id"] == "ses_1"   # session id restored across passes


def test_malformed_unknown_faults_and_invalid_output_are_recorded(env):
    s, log, ctx = env
    write(log, b"not json\n", b"[1,2]\n", b"\n", {"type": "mystery"}, {"boom": 1}, {"type": "invalid"},
          b"\xff\xfe garbage\r\n")
    r = ingest.ingest_log(s, log, ctx(), fake_normalize)
    kinds = [e["kind"] for e in s.read_since(0)]
    assert r["malformed"] == 3 and r["faults"] == 2 and r["lines"] == 7
    assert kinds.count("provider.malformed") == 3 and kinds.count("error.supervisor") == 2
    assert "provider.unknown" in kinds
    mal = [e for e in s.read_since(0) if e["kind"] == "provider.malformed"][0]
    assert set(mal["payload"]) == {"offset", "length"}          # no raw content copied


def test_truncated_log_is_reported_not_reread(env):
    s, log, ctx = env
    write(log, {"type": "text", "text": "abc"}, {"type": "text", "text": "def"})
    ingest.ingest_log(s, log, ctx(), fake_normalize)
    write(log, {"type": "text", "text": "x"}, mode="wb")         # replaced by a shorter file
    r = ingest.ingest_log(s, log, ctx(), fake_normalize)
    assert r["faults"] == 1 and s.read_since(0)[-1]["payload"]["category"] == "log_truncated"


def test_missing_log_is_quiet(env):
    s, log, ctx = env
    assert ingest.ingest_log(s, log, ctx(), fake_normalize)["lines"] == 0


def test_observed_model_survives_later_passes_and_never_uses_alias(tmp_path):
    """D29: events tailed after the first pass carry the model the provider reported, not a configured alias."""
    import normalize
    s = st.Store(tmp_path / "dcc.sqlite3", "p1")
    log = tmp_path / "architect-1.jsonl"

    def ctx():
        return c.RunContext("p1", None, None, "arch-1", "claude", None, "principal", log.name)
    write(log, {"type": "system", "subtype": "init", "session_id": "s1", "model": "claude-opus-5-5", "apiKeySource": "none"})
    ingest.ingest_log(s, log, ctx(), normalize.NORMALIZERS["claude"])
    write(log, {"type": "assistant", "session_id": "s1", "message": {"content": [{"type": "text", "text": "hi"}]}})
    ingest.ingest_log(s, log, ctx(), normalize.NORMALIZERS["claude"])
    models = {e["kind"]: e["model"] for e in s.read_since(0)}
    assert models["session.started"] == "claude-opus-5-5" and models["message.final"] == "claude-opus-5-5"
    s.close()


def test_reprocessing_supersedes_without_rewriting_history(tmp_path):
    """D39: an improved normalizer re-derives events; originals stay (queryable), are linked as superseded, and a
    second reprocess at the same version adds nothing."""
    s = st.Store(tmp_path / "dcc.sqlite3", "p1")
    log = tmp_path / "T1-1.jsonl"
    write(log, {"type": "text", "text": "same"}, {"type": "future_thing", "x": 1})

    def ctx():
        return c.RunContext("p1", "T1", 1, "T1-1", "kilo", "m", "worker", "T1-1.jsonl")
    ingest.ingest_log(s, log, ctx(), fake_normalize)
    before = s.read_since(0, limit=100, include_superseded=True)
    assert [e["kind"] for e in before] == ["message.final", "provider.unknown"]

    def better(obj, line_no, cx):  # v2 understands the new type; unchanged for text
        if obj.get("type") == "future_thing":
            return [cx.event("resource.observed", line_no, {"resource": "future_thing"})]
        return fake_normalize(obj, line_no, cx)
    r1 = ingest.reprocess_log(s, log, ctx(), better, 2)
    assert r1 == {"lines": 2, "lines_changed": 1, "replaced": 1, "added": 1}
    assert ingest.reprocess_log(s, log, ctx(), better, 2)["added"] == 0           # idempotent
    current = [e["kind"] for e in s.read_since(0, limit=100)]
    full = [e["kind"] for e in s.read_since(0, limit=100, include_superseded=True)]
    assert current == ["message.final", "resource.observed"]
    assert full == ["message.final", "provider.unknown", "resource.observed"]     # history kept
    sup = s.db.execute("SELECT reason, normalizer_version FROM event_supersessions").fetchall()
    assert [tuple(x) for x in sup] == [("re-derived by kilo normalizer v2", 2)]
    assert s.check()["ok"]
    s.close()


def test_a_coalesced_message_at_the_end_of_a_batch_is_stored_and_reprocessing_files_it_under_its_first_line(tmp_path):
    """R15A/D115: the ACP normalizer holds a message run until it ends; the ingester drains it at the end of every pass
    (the worker's probe stored 0 of 3 chunks before this), re-ingest adds nothing, and re-derivation keeps the run
    under its own first line."""
    import normalize_acp
    s = st.Store(tmp_path / "dcc.sqlite3", "p1")
    log = tmp_path / "T1-1.jsonl"

    def ctx():
        return c.RunContext("p1", "T1", 1, "T1-1", "acp", "deepseek/deepseek-flash", "worker", "T1-1.jsonl")

    def chunk(text):
        return json.dumps({"nexus_acp": {"kind": "message.final", "payload": {"role": "assistant",
                                                                             "chars": len(text)}, "content": text}})
    log.write_text("\n".join(chunk(t) for t in ("Hello ", "brave ", "world")) + "\n", encoding="utf-8")
    r = ingest.ingest_log(s, log, ctx(), normalize_acp.normalize)
    assert r["events"] == 1 and r["faults"] == 0
    rows = [dict(x) for x in s.db.execute("SELECT kind, payload_json, raw_ref_json FROM events WHERE run_id='T1-1'")]
    assert len(rows) == 1 and rows[0]["kind"] == "message.final"
    assert json.loads(rows[0]["payload_json"])["chars"] == len("Hello brave world")
    assert json.loads(rows[0]["raw_ref_json"])["line"] == 1
    assert ingest.ingest_log(s, log, ctx(), normalize_acp.normalize)["events"] == 0        # no duplicates
    with log.open("a", encoding="utf-8") as f:                                              # the next batch
        f.write(chunk("again") + "\n")
    assert ingest.ingest_log(s, log, ctx(), normalize_acp.normalize)["events"] == 1        # no loss at the boundary
    out = ingest.reprocess_log(s, log, ctx(), normalize_acp.normalize, 2)
    assert out["lines"] == 4
