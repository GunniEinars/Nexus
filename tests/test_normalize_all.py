"""Normalizer registry: every recorded provider fixture through `normalize.normalize_line` (DCC-01 wave 1, pkg 7)."""
import json
from pathlib import Path

import pytest

import contracts
import normalize

FIXTURES = Path(__file__).parent / "fixtures" / "providers"
FILES = sorted(FIXTURES.glob("*.jsonl"))
ROLE = {"kilo": "worker", "claude": "principal"}


def provider_of(path: Path) -> str:
    return path.name.split("_", 1)[0]


def run_fixture(path: Path):
    provider = provider_of(path)
    ctx = contracts.RunContext("p1", "T1", 1, "T1-1", provider, None, ROLE[provider], path.name)
    events = []
    with path.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            if line.strip():
                events.extend(normalize.normalize_line(provider, json.loads(line), line_no, ctx))
    return ctx, events


def test_registry_covers_every_fixture_provider():
    assert FILES, "no provider fixtures found"
    assert {provider_of(p) for p in FILES} <= set(normalize.NORMALIZERS)
    assert set(normalize.NORMALIZERS) == {"kilo", "claude"}


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_fixture_event_is_valid_and_keys_unique(path):
    ctx, events = run_fixture(path)
    assert events
    for ev in events:
        assert contracts.validate(ev) == [], ev
        assert ev["source"] == provider_of(path) and ev["run_id"] == "T1-1"
        assert ev["raw_ref"]["log"] == path.name
    keys = [ev["idempotency_key"] for ev in events]
    assert len(keys) == len(set(keys))
    kinds = [ev["kind"] for ev in events]
    assert kinds[0] == "session.started" and kinds.count("session.started") == 1
    assert ctx.session_id


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_reingesting_a_fixture_yields_identical_keys(path):
    _, first = run_fixture(path)
    _, second = run_fixture(path)
    assert [e["idempotency_key"] for e in first] == [e["idempotency_key"] for e in second]
    assert [e["kind"] for e in first] == [e["kind"] for e in second]


def test_unknown_provider_raises_key_error():
    ctx = contracts.RunContext("p1", "T1", 1, "T1-1", "kilo", None, "worker", "x.jsonl")
    with pytest.raises(KeyError):
        normalize.normalize_line("openrouter", {"type": "text"}, 1, ctx)
