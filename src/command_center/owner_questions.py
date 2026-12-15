"""The principal's parked questions for the owner (``<state>/owner-decisions.md``), read-only (N44).

:func:`parse` returns exactly the ``OwnerQuestions`` shape the app declares in
``apps/desktop/src/api/bridge.ts``::

    {"questions": [{"id": "42", "date": "2026-12-11", "title": "...", "text": "...", "answered": False,
                    "owner_only": True, "route_why": "..."}]}

``owner_only`` and ``route_why`` come from :func:`escalation.classify` on the question's title plus its text; a
question the classifier cannot be asked about fails towards the owner (``owner_only`` true).

The file is Markdown written by the principal. A question starts at

* a heading ``## #<n> (<date>[, <topic>]) <title>`` -- the date comes from the parenthetical, the title is the rest;
* a plain heading ``## #<n> <title>`` -- no date;
* a heading numbered with a dot, ``## <n>. <title>`` -- the date comes from a trailing parenthetical that contains an
  ISO date (it is removed from the title), otherwise there is no date;
* a numbered list item whose title is bold, ``<n>. **<title>**`` -- the bold part is the title, any text after the
  closing ``**`` on the same line starts the body, and the date comes from the title when it contains one.

``id`` is the number as a string, ``title`` the rest of the heading with ``**`` bold markers removed, ``text`` the
section body up to the next question (trimmed) with later ``Update to #<n>`` paragraphs and ``### <n> (update, ...)``
sub-sections appended, and ``answered`` true when a later line names the question as ``#<n>:`` (for example
``- #42: done.`` under an ``Answers`` heading) or as ``#<n> RESOLVED``.

Decisions taken alone (the assignment left them open):

* Newest first means the numeric question id descending, because every date is optional while the principal numbers
  questions in order. The order is compared as digits, not converted with ``int``, so a malformed, very long number
  cannot raise; leading zeros are dropped (``007`` is question ``7``).
* Only a numbered list item that leads with a ``**bold**`` title starts a question; text after the closing ``**`` is
  that question's first body line. An ordinary numbered line inside a body (``3. run the tests``) therefore stays
  body text.
* A repeated id is malformed input: the first occurrence wins and a later duplicate is ordinary text, so the contract
  never carries two questions with the same id.
* A level-2 heading that is not a question (``## Answers``) ends the current body, so the last question does not
  swallow an answers list; deeper subheadings (``### ...``) stay in the body. Every later line is still searched for
  ``#<n>:``, so answers under such a heading still set ``answered``.
* An unclosed parenthetical is not guessed at: no date is extracted and the whole rest (parentheses included) becomes
  the title; parsing never raises.
* An ``Update to #<n>`` paragraph and a ``### <n> (update, ...)`` sub-section are appended to question ``<n>`` only
  when they appear after that question starts; both are removed from the body of whichever section they sit in, so an
  update is never duplicated. An update for an id that is not a question is ignored.
* An update is not answer evidence (it is not a later section or list item), so its ``#<n>:`` text alone does not set
  ``answered``. Any other later line that mentions ``#<n>:`` or ``#<n> RESOLVED`` does.
* ``text`` is at most 4000 characters after the updates are appended, so the field stays bounded; a section body
  alone is limited to the same 4000.

Standard library only; nothing here reads a file, a message, a transcript or a log.
"""
from __future__ import annotations

import re

MAX_TEXT = 4000
ROUTE_WHY_FALLBACK = "Not classified; shown to the owner."

_HEADING_RE = re.compile(r"^##(?!#)[ \t]*#(?P<num>\d+)\b(?P<rest>.*)$")
_NUMBER_HEADING_RE = re.compile(r"^##(?!#)[ \t]*(?P<num>\d+)\.[ \t]+(?P<title>.+?)[ \t]*$")
_LIST_ITEM_RE = re.compile(r"^[ \t]*(?P<num>\d+)\.[ \t]+\*\*(?P<title>.+?)\*\*(?P<rest>.*)$")
_PAREN_RE = re.compile(r"^[ \t]*\((?P<inside>[^)]*)\)[ \t]*(?P<title>.*)$")
_TRAILING_PAREN_RE = re.compile(r"[ \t]*\((?P<inside>[^)]*)\)[ \t]*$")
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_UPDATE_RE = re.compile(r"^update[ \t]+to[ \t]+#(?P<num>\d+)\b", re.IGNORECASE)
_UPDATE_HEADING_RE = re.compile(
    r"^###(?!#)[ \t]*(?P<num>\d+)[ \t]*\([^)]*\bupdate\b[^)]*\)[ \t]*$", re.IGNORECASE)
_MENTION_RE = re.compile(r"(?<![\w#])#(?P<num>\d+)[ \t]*:")
_RESOLVED_RE = re.compile(r"(?<![\w#])#(?P<num>\d+)[ \t]+RESOLVED\b", re.IGNORECASE)
_BOLD_RE = re.compile(r"\*\*")
_BULLET_RE = re.compile(r"^[-*+>][ \t]+")
_ANY_HEADING_RE = re.compile(r"^#{1,6}(?!#)[ \t]")
_SECTION_RE = re.compile(r"^##(?!#)")


def _title(raw: str) -> str:
    """A heading's title: Markdown bold markers removed, surrounding whitespace trimmed."""
    return _BOLD_RE.sub("", raw).strip()


def _normal_id(num: str) -> str:
    """A question number as a string without leading zeros; avoids huge-number ``int`` conversion in sorting."""
    return num.lstrip("0") or "0"


def _id_key(num: str) -> tuple[int, str]:
    """Numeric order for a normalised id without converting it to an int (which can refuse very long numbers)."""
    return len(num), num


def _date_in(text: str) -> str | None:
    """The first ISO date in ``text``, or ``None``."""
    found = _DATE_RE.search(text)
    return found.group(0) if found is not None else None


def _route(title: str, text: str) -> tuple[bool, str]:
    """``(owner_only, route_why)`` from the escalation classifier, failing towards the owner."""
    try:
        import escalation
        verdict = escalation.classify(f"{title}\n{text}")
        return bool(verdict["owner_only"]), str(verdict["why"])
    except Exception:  # noqa: BLE001 - an unavailable or failing classifier must never hide a question from the owner
        return True, ROUTE_WHY_FALLBACK


def _question(num: str, date: str | None, title: str, prefix: str = "") -> dict:
    """One question start; ``prefix`` is body text that shares the start line (a numbered list item's rest)."""
    return {"id": _normal_id(num), "date": date, "title": title, "prefix": prefix}


def _question_at(line: str) -> dict | None:
    """The question a single line starts, or ``None`` when the line is not a question start."""
    heading = _HEADING_RE.match(line)
    if heading is not None:
        rest = heading.group("rest")
        paren = _PAREN_RE.match(rest)
        if paren is None:
            return _question(heading.group("num"), None, _title(rest))
        return _question(heading.group("num"), _date_in(paren.group("inside")), _title(paren.group("title")))
    numbered = _NUMBER_HEADING_RE.match(line)
    if numbered is not None:
        title = numbered.group("title").strip()
        trailing = _TRAILING_PAREN_RE.search(title)
        date = _date_in(trailing.group("inside")) if trailing is not None else None
        if date is not None:
            title = title[:trailing.start()].strip()
        return _question(numbered.group("num"), date, _title(title))
    item = _LIST_ITEM_RE.match(line)
    if item is not None:
        title = _title(item.group("title"))
        return _question(item.group("num"), _date_in(title), title, item.group("rest").strip())
    return None


def _starts(lines: list[str]) -> list[dict]:
    """Every question start in document order, first occurrence of an id only."""
    starts: list[dict] = []
    seen: set[str] = set()
    for index, line in enumerate(lines):
        question = _question_at(line)
        if question is None or question["id"] in seen:
            continue
        seen.add(question["id"])
        question["index"] = index
        starts.append(question)
    return starts


def _update_paragraphs(lines: list[str]) -> list[tuple[str, int, int, str]]:
    """``(id, first line, last line, text)`` for every ``Update to #<n>`` paragraph, in document order."""
    paragraphs: list[tuple[str, int, int, str]] = []
    index = 0
    while index < len(lines):
        heading = _UPDATE_HEADING_RE.match(lines[index].strip())
        if heading is not None:
            end = index
            while end + 1 < len(lines):
                following = lines[end + 1]
                if _ANY_HEADING_RE.match(following) or _question_at(following) is not None:
                    break
                end += 1
            paragraphs.append((_normal_id(heading.group("num")), index, end,
                               "\n".join(lines[index + 1:end + 1]).strip()))
            index = end + 1
            continue
        probe = _BULLET_RE.sub("", _BOLD_RE.sub("", lines[index]).strip()).strip()
        update = _UPDATE_RE.match(probe)
        if update is None:
            index += 1
            continue
        end = index
        while end + 1 < len(lines):
            following = lines[end + 1]
            if not following.strip() or _ANY_HEADING_RE.match(following):
                break
            if _question_at(following) is not None:
                break
            end += 1
        paragraphs.append((_normal_id(update.group("num")), index, end,
                           "\n".join(lines[index:end + 1]).strip()))
        index = end + 1
    return paragraphs


def _body(lines: list[str], start: int, stop: int, spans: list[tuple[int, int]], prefix: str) -> str:
    """The section body between one question start and the next, without updates, trimmed."""
    kept: list[str] = [prefix] if prefix else []
    for index in range(start + 1, stop):
        if any(first <= index <= last for first, last in spans):
            continue
        kept.append(lines[index])
    return "\n".join(kept).strip()


def _section_end(lines: list[str], start: int) -> int:
    """The next level-2 heading after ``start`` (a question or, say, an ``Answers`` section), or the end."""
    for index in range(start + 1, len(lines)):
        if _SECTION_RE.match(lines[index]):
            return index
    return len(lines)


def _mentions(lines: list[str], spans: list[tuple[int, int]]) -> list[tuple[int, str]]:
    """``(line index, id)`` for every ``#<n>:`` mention outside update paragraphs."""
    found: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        if any(first <= index <= last for first, last in spans):
            continue
        for pattern in (_MENTION_RE, _RESOLVED_RE):
            found.extend((index, _normal_id(match.group("num"))) for match in pattern.finditer(line))
    return found


def parse(text: str) -> dict:
    """Parse ``owner-decisions.md`` text into the ``OwnerQuestions`` shape (see the module docstring)."""
    if not isinstance(text, str):
        return {"questions": []}
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalised.split("\n")
    starts = _starts(lines)
    updates = _update_paragraphs(lines)
    spans = [(first, last) for _num, first, last, _text in updates]
    mentions = _mentions(lines, spans)

    questions: list[dict] = []
    for position, start in enumerate(starts):
        following = starts[position + 1]["index"] if position + 1 < len(starts) else len(lines)
        stop = min(following, _section_end(lines, start["index"]))
        body = _body(lines, start["index"], stop, spans, start["prefix"])[:MAX_TEXT]
        extra = [paragraph for num, index, _last, paragraph in updates
                 if num == start["id"] and index > start["index"]]
        combined = "\n\n".join(part for part in [body, *extra] if part)
        question_text = combined[:MAX_TEXT]
        owner_only, route_why = _route(start["title"], question_text)
        questions.append({
            "id": start["id"],
            "date": start["date"],
            "title": start["title"],
            "text": question_text,
            "answered": any(num == start["id"] and index > start["index"] for index, num in mentions),
            "owner_only": owner_only,
            "route_why": route_why,
        })

    questions.sort(key=lambda question: _id_key(question["id"]), reverse=True)
    return {"questions": questions}
