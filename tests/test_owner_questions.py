"""Parsing the principal's parked questions (N44): every accepted question form, bodies, updates, answers, the
newest-first order and malformed text that must never raise.

Every fixture is written here as a string; no test reads a real state folder, message content, a transcript or a log.
"""
import owner_questions as oq

DECISIONS = """# Owner decisions

## #43 (2026-12-12, budget) Raise the worker cap?
Two more workers would halve the night.
Not before the credit top-up.

## #42 (2026-12-11, desktop dependencies) @git-diff-view/react is pinned but not installed
It is in package.json but absent from node_modules.
Install it or drop the pin?

## #7 Cache the toolchain probe
Probe output is stable for a day.

## Answers
- #42: done. Pinned, then installed.
- #7: no; the probe follows the PATH.
"""


def test_headings_dates_titles_bodies_answers_and_newest_first():
    result = oq.parse(DECISIONS)

    assert set(result) == {"questions"}
    questions = result["questions"]
    assert [q["id"] for q in questions] == ["43", "42", "7"]
    assert [set(q) for q in questions] == [{"id", "date", "title", "text", "answered"}] * 3

    newest, middle, oldest = questions
    assert newest == {
        "id": "43",
        "date": "2026-12-12",
        "title": "Raise the worker cap?",
        "text": "Two more workers would halve the night.\nNot before the credit top-up.",
        "answered": False,
    }
    assert middle["date"] == "2026-12-11"
    assert middle["title"] == "@git-diff-view/react is pinned but not installed"
    assert middle["text"] == ("It is in package.json but absent from node_modules.\n"
                              "Install it or drop the pin?")
    assert middle["answered"] is True
    assert oldest["date"] is None
    assert oldest["title"] == "Cache the toolchain probe"
    assert oldest["text"] == "Probe output is stable for a day."
    assert oldest["answered"] is True


def test_plain_heading_numbered_list_item_and_bold_title():
    text = """## Older questions

7. **Cache the toolchain probe**
Probe output is stable.

8. **Which log level?**
Warn, not debug.

## #9 **Keep** the bold marker test
Body.

## Answers
- #7: yes, cached.
"""

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["9", "8", "7"]
    assert [q["date"] for q in questions] == [None, None, None]
    assert [q["title"] for q in questions] == ["Keep the bold marker test", "Which log level?",
                                               "Cache the toolchain probe"]
    assert questions[0]["text"] == "Body."
    assert questions[1]["text"] == "Warn, not debug."
    assert questions[2]["text"] == "Probe output is stable."
    assert [q["answered"] for q in questions] == [False, False, True]


def test_numeric_order_not_lexicographic():
    text = "## #9 nine\n\n## #100 hundred\n\n## #42 forty-two\n"

    assert [q["id"] for q in oq.parse(text)["questions"]] == ["100", "42", "9"]


def test_parenthetical_without_a_date_keeps_the_whole_title():
    text = "## #4 (desktop dependencies) Which package manager?\nBody.\n"

    question = oq.parse(text)["questions"][0]

    assert question["date"] is None
    assert question["title"] == "Which package manager?"


def test_update_paragraphs_are_appended_and_not_duplicated():
    text = """## #5 (2026-12-10) Which provider?
DeepSeek.

Update to #5: the owner picked DeepSeek on 2026-12-11.

## #6 (2026-12-10) Second question
Second body.

Update to #5: and the cap stays at 4.
"""

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["6", "5"]
    assert questions[0]["text"] == "Second body."
    assert questions[1]["text"] == ("DeepSeek.\n\n"
                                    "Update to #5: the owner picked DeepSeek on 2026-12-11.\n\n"
                                    "Update to #5: and the cap stays at 4.")
    assert questions[1]["answered"] is False


def test_update_to_an_unknown_question_is_ignored():
    text = "## #1 Only question\nBody.\n\nUpdate to #99: nobody asked this.\n"

    assert oq.parse(text)["questions"][0]["text"] == "Body."


def test_a_later_question_body_can_answer_an_earlier_one():
    text = """## #1 First question
Body.

## #2 Second question
- #1: answered in passing.
"""

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["2", "1"]
    assert questions[1]["answered"] is True


def test_mention_without_a_colon_does_not_answer():
    text = "## #1 Question about #1 refs\nSee #1 and #12 for context.\n\n## #12 Other\nBody.\n"

    questions = oq.parse(text)["questions"]

    assert questions[0]["id"] == "12"
    assert questions[0]["answered"] is False
    assert questions[1]["answered"] is False


def test_text_is_capped_at_4000_characters():
    text = "## #1 Big\n" + "a" * 5000 + "\n"

    assert len(oq.parse(text)["questions"][0]["text"]) == oq.MAX_TEXT == 4000


def test_crlf_and_trailing_whitespace_are_normalised():
    text = "## #2 (2026-12-11) Second\r\n  Body line.  \r\n\r\n## #1 First\r\nOne.\r\n"

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["2", "1"]
    assert questions[0]["text"] == "Body line."
    assert questions[1]["text"] == "One."


def test_leading_zeros_are_the_same_question_number():
    text = "## #007 Zero padded\nBody.\n\n## #7 Same question\nOther.\n"

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["7"]
    assert questions[0]["title"] == "Zero padded"


def test_a_very_long_question_number_never_raises():
    huge = "9" * 5000
    text = f"## #{huge} Huge number\nBody.\n"

    questions = oq.parse(text)["questions"]

    assert questions[0]["id"] == huge
    assert questions[0]["title"] == "Huge number"


def test_unclosed_parenthetical_never_raises():
    text = "## #9 (2026-12-12 broken title\nBody.\n"

    question = oq.parse(text)["questions"][0]

    assert question["id"] == "9"
    assert question["date"] is None
    assert question["title"] == "(2026-12-12 broken title"
    assert question["text"] == "Body."


def test_heading_without_a_title_and_malformed_headings():
    text = """## #3
Body.

### #4 Not a question heading
## #abc not a number
## # 5 space after the hash
"""

    questions = oq.parse(text)["questions"]

    assert [q["id"] for q in questions] == ["3"]
    assert questions[0]["title"] == ""
    assert questions[0]["text"] == "Body.\n\n### #4 Not a question heading"


def test_empty_and_non_text_input_gives_an_empty_contract():
    assert oq.parse("") == {"questions": []}
    assert oq.parse("plain prose without any question\n\n- #42: not a question heading\n") == {"questions": []}
    assert oq.parse(None) == {"questions": []}
    assert oq.parse(42) == {"questions": []}
