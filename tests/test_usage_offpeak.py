"""DeepSeek off-peak half-price estimates: pure window helper and summarize adjustments.

Temporary databases only; no provider is launched, no real files are read.
"""
import pytest

import contracts as c
import store as st
import usage_report as ur

KILO = "estimated (Kilo price table)"
OFFPEAK = "estimated (Kilo price table, DeepSeek off-peak half price applied)"
CLAUDE = "estimated by Claude Code (subscription; not billed per token)"
UNKNOWN = "estimated (basis not reported)"

TUESDAY = "2026-12-08"   # weekday used for peak/off-peak boundary checks
SATURDAY = "2026-12-12"


def usage(task_id, role, provider, model, observed_at, *, source, key, basis="provider_reported", **payload):
    payload.setdefault("cost_basis", basis)
    return c.make_event(
        "usage.observed", project_id="p1", source=source, actor_role=role, payload=payload,
        task_id=task_id, provider=provider, model=model, observed_at_utc=observed_at,
        idempotency_key=key)


def build_store(path, events):
    s = st.Store(path, "p1")
    try:
        assert s.append(events)["inserted"] == len(events)
    finally:
        s.close()
    return path


# ------------------------------------------------------------------ helper


@pytest.mark.parametrize("clock,expected", [
    ("00:59:59", True),   # before the first peak window
    ("01:00:00", False),  # peak begins
    ("03:59:59", False),  # still peak
    ("04:00:00", True),   # off-peak boundary
    ("05:59:59", True),
    ("06:00:00", False),  # second peak window begins
    ("09:59:59", False),
    ("10:00:00", True),   # off-peak after the second window
])
def test_window_edges_on_a_weekday(clock, expected):
    assert ur.deepseek_offpeak(f"{TUESDAY}T{clock}Z") is expected
    assert ur.deepseek_offpeak(f"{TUESDAY}T{clock}.000Z") is expected
    assert ur.deepseek_offpeak(f"{TUESDAY}T{clock}+00:00") is expected


def test_weekend_is_offpeak_all_day():
    assert ur.deepseek_offpeak(f"{SATURDAY}T02:00:00Z") is True
    assert ur.deepseek_offpeak("2026-12-13T08:00:00Z") is True   # Sunday


def test_listed_holiday_is_offpeak_all_day():
    assert ur.deepseek_offpeak(f"{TUESDAY}T02:00:00Z") is False
    assert ur.deepseek_offpeak(f"{TUESDAY}T02:00:00Z", frozenset({TUESDAY})) is True
    assert ur.deepseek_offpeak(f"{TUESDAY}T08:30:00Z", frozenset({TUESDAY})) is True
    assert ur.deepseek_offpeak(f"{TUESDAY}T02:00:00Z", frozenset({"2026-12-09"})) is False


@pytest.mark.parametrize("bad", ["", "not a time", "2026-13-40T99:00Z", f"{TUESDAY}T02:00:00",
                                 f"{TUESDAY}T02:00:00Z trailing", None])
def test_malformed_timestamp_charges_full_price(bad):
    assert ur.deepseek_offpeak(bad) is False


def test_pricing_note_names_the_source_and_holiday_limit():
    note = ur.DEEPSEEK_PRICING_NOTE
    assert isinstance(note, str) and "\n" not in note
    assert "pricing page" in note and "holiday" in note.lower()


# --------------------------------------------------------------- summarize


def test_summarize_halves_only_offpeak_deepseek_kilo_table_rows(tmp_path):
    events = [
        # DeepSeek model through Kilo, off-peak: halved.
        usage("A", "worker", "kilo", "deepseek/deepseek-flash", "2026-12-08T22:00:00.000Z",
              source="kilo", key="a1", cost=0.004, input_tokens=100, output_tokens=50),
        # Same model, weekday peak: full price.
        usage("A", "worker", "kilo", "deepseek/deepseek-flash", "2026-12-08T02:00:00.000Z",
              source="kilo", key="a2", cost=0.004, input_tokens=10, output_tokens=5),
        # Provider ``deepseek`` directly, off-peak: halved.
        usage("B", "worker", "deepseek", "deepseek-chat", "2026-12-08T22:30:00.000Z",
              source="kilo", key="b1", cost=0.010, input_tokens=20, output_tokens=10),
        # Another provider's provider_reported cost, off-peak: unchanged (D26 positive path).
        usage("C", "worker", "kilo", "qwen/qwen3", "2026-12-08T22:45:00.000Z",
              source="kilo", key="c1", cost=0.020, input_tokens=1, output_tokens=1),
        # Claude provider_reported cost, off-peak: unchanged.
        usage("D", "principal", "claude", "claude-sonnet", "2026-12-08T23:00:00.000Z",
              source="claude", key="d1", cost=4.0, input_tokens=2, output_tokens=1),
        # DeepSeek off-peak but basis is not the Kilo price table: unchanged.
        usage("E", "worker", "kilo", "deepseek/deepseek-flash", "2026-12-08T23:15:00.000Z",
              source="kilo", key="e1", basis="unknown", cost=0.006, input_tokens=1, output_tokens=1),
    ]
    db = build_store(tmp_path / "dcc.sqlite3", events)

    report = ur.summarize(db)

    totals = report["totals"]
    assert totals["steps"] == 6
    assert totals["offpeak_steps"] == 2
    assert totals["cost"] == pytest.approx(0.002 + 0.004 + 0.005 + 0.020 + 4.0 + 0.006)
    assert totals["cost_label"] == "estimated (mixed sources)"

    deepseek_kilo = report["by_model"]["kilo/deepseek/deepseek-flash"]
    assert deepseek_kilo["steps"] == 3
    assert deepseek_kilo["offpeak_steps"] == 1
    assert deepseek_kilo["cost"] == pytest.approx(0.002 + 0.004 + 0.006)
    assert deepseek_kilo["cost_label"] == "estimated (mixed sources)"

    direct = report["by_model"]["deepseek/deepseek-chat"]
    assert direct["steps"] == 1 and direct["offpeak_steps"] == 1
    assert direct["cost"] == pytest.approx(0.005)
    assert direct["cost_label"] == OFFPEAK

    other = report["by_task"]["C"]
    assert other["offpeak_steps"] == 0
    assert other["cost"] == pytest.approx(0.020)
    assert other["cost_label"] == KILO

    claude = report["by_task"]["D"]
    assert claude["offpeak_steps"] == 0
    assert claude["cost"] == pytest.approx(4.0)
    assert claude["cost_label"] == CLAUDE

    unknown = report["by_task"]["E"]
    assert unknown["offpeak_steps"] == 0
    assert unknown["cost"] == pytest.approx(0.006)
    assert unknown["cost_label"] == UNKNOWN

    # Group counts add up and every group carries the new key.
    assert report["by_role"]["worker"]["offpeak_steps"] == 2
    assert report["by_task"]["A"]["offpeak_steps"] == 1
    assert report["by_task"]["B"]["offpeak_steps"] == 1
    for group in [totals, *report["by_role"].values(), *report["by_model"].values(), *report["by_task"].values()]:
        assert "offpeak_steps" in group and "cost_label" in group and "steps" in group


def test_all_offpeak_deepseek_group_gets_the_offpeak_label(tmp_path):
    events = [
        usage("A", "worker", "kilo", "deepseek/deepseek-flash", "2026-12-12T02:00:00.000Z",
              source="kilo", key="w1", cost=0.008, input_tokens=10, output_tokens=20,
              reasoning_tokens=1, cache_read_tokens=2, cache_write_tokens=3),
    ]
    db = build_store(tmp_path / "dcc.sqlite3", events)

    report = ur.summarize(db)
    for group in [report["totals"], report["by_role"]["worker"],
                  report["by_model"]["kilo/deepseek/deepseek-flash"], report["by_task"]["A"]]:
        assert group["steps"] == 1
        assert group["offpeak_steps"] == 1
        assert group["cost"] == pytest.approx(0.004)
        assert group["cost_label"] == OFFPEAK
        assert group["tokens_label"] == "measured"
    assert report["totals"]["input_tokens"] == 10
    assert report["totals"]["output_tokens"] == 20
    assert report["totals"]["reasoning_tokens"] == 1
    assert report["totals"]["cache_read_tokens"] == 2
    assert report["totals"]["cache_write_tokens"] == 3


def test_peak_deepseek_keeps_kilo_label_and_full_cost(tmp_path):
    events = [
        usage("A", "worker", "kilo", "deepseek/deepseek-flash", "2026-12-08T06:30:00.000Z",
              source="kilo", key="p1", cost=0.010, input_tokens=10, output_tokens=5),
    ]
    db = build_store(tmp_path / "dcc.sqlite3", events)

    totals = ur.summarize(db)["totals"]
    assert totals["offpeak_steps"] == 0
    assert totals["cost"] == pytest.approx(0.010)
    assert totals["cost_label"] == KILO
