"""Routing fields on parsed owner questions (WR1): owner_only and route_why from escalation.classify."""
import escalation
import owner_questions as oq


def test_billing_question_is_owner_only_with_the_billing_reason():
    text = "## #12 (2026-12-12) Top up the account?\nThis needs more credits.\n"

    question = oq.parse(text)["questions"][0]

    assert question["owner_only"] is True
    assert question["route_why"] == "Only the owner decides billing, credits, spending and paid routes."


def test_task_order_question_is_not_owner_only():
    text = "## #13 (2026-12-12) Which task runs next?\nRun the janitor task before the supervisor task.\n"

    question = oq.parse(text)["questions"][0]

    assert question["owner_only"] is False
    assert question["route_why"] == "the canonical principal can decide this"


def test_title_and_body_are_both_classified():
    text = "## #14 (2026-12-12) Should we push?\nOrdinary question body.\n"

    question = oq.parse(text)["questions"][0]

    assert question["owner_only"] is True
    assert question["route_why"] == "Only the owner may push beyond the routine backup push."


def test_existing_fields_are_unchanged_for_a_sample_file():
    text = """# Owner decisions

## #43 (2026-12-12, budget) Raise the worker cap?
Two more workers would halve the night.
Not before the credit top-up.

## #42 (2026-12-11) Cache the toolchain probe
Probe output is stable.

## Answers
- #42: done.
"""

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["43", "42"]
    assert [{k: q[k] for k in ("id", "date", "title", "text", "answered")} for q in questions] == [
        {"id": "43", "date": "2026-12-12", "title": "Raise the worker cap?",
         "text": "Two more workers would halve the night.\nNot before the credit top-up.", "answered": False},
        {"id": "42", "date": "2026-12-11", "title": "Cache the toolchain probe",
         "text": "Probe output is stable.", "answered": True},
    ]
    assert questions[0]["owner_only"] is True
    assert questions[1]["owner_only"] is False
    assert questions[1]["route_why"] == escalation.classify("Cache the toolchain probe\nProbe output is stable.")["why"]


def test_classify_failure_falls_back_to_owner(monkeypatch):
    def boom(_question):
        raise RuntimeError("classifier failed")

    monkeypatch.setattr(escalation, "classify", boom)
    text = "## #15 (2026-12-12) Which task runs next?\nRun the janitor task first.\n"

    question = oq.parse(text)["questions"][0]

    assert question["owner_only"] is True
    assert question["route_why"] == "Not classified; shown to the owner."
    assert question["title"] == "Which task runs next?"
    assert question["text"] == "Run the janitor task first."
