"""Routing of a question: owner-only decisions versus what the canonical principal can decide.

Plan APP_VISION_GAP section 5 ("Ask the owner less"): the headless principal asks the canonical principal before the
owner, and only the owner's decisions reach the owner. :func:`classify` returns the shape the app and the routing
inspect::

    {"owner_only": True, "category": "billing", "why": "..."}

Owner-only categories (exact names):

* ``billing``    -- a new paid route, credits, spending above a set budget, enabling a provider that bills;
* ``safety``     -- loosening or disabling any safety rule, guard, sandbox, integrity level or privacy rule;
* ``delete``     -- archiving or deleting state, evidence, branches, repositories or data;
* ``install``    -- updating, rolling back or reinstalling the installed NEXUS app;
* ``push``       -- any push other than the routine backup push;
* ``credentials`` -- keys, tokens, accounts, sign-in.

Everything else is the canonical principal's: ``{"owner_only": False, "category": "principal",
"why": "the canonical principal can decide this"}``.

Decisions taken alone (the assignment left them open):

* A keyword or phrase match is the only evidence used: no keyword means the principal decides. When several
  categories match, the first category in :data:`RULES` (the order the specification lists them) wins, so the
  result is deterministic.
* The plain routine backup push is not an owner question: only the exact phrases "routine backup push" and
  "the backup push" are removed from the text before the push rules run, so "do the routine backup push" stays
  with the principal while any other push mention in the same question still makes it owner-only.
* Exemption breakers (:data:`EXEMPTION_BREAKERS`) are checked on the original text before the exemption applies.
  A question that mentions the backup push together with force/--force/-f, a new or named remote or URL, an
  origin/main/master target, deleting a remote branch or a tag stays owner-only push.
* Negations are not parsed: "should we not push?" contains the push keyword and stays owner-only.
* Non-string input is treated like empty text (the principal decides); the function never raises.
* ``why`` is a fixed plain-English sentence per category, with no match excerpt, so the field never echoes text that
  could contain sensitive content.

Standard library only; nothing here reads a file, a message, a transcript, a log or the environment.
"""
from __future__ import annotations

import re

PRINCIPAL = {
    "owner_only": False,
    "category": "principal",
    "why": "the canonical principal can decide this",
}

#: Case-insensitive "exemption breakers": a question that mentions the plain routine backup push together with any
#: of these is still an owner-only push. Checked on the original text before the exemption phrase is removed.
EXEMPTION_BREAKERS: tuple[tuple[str, str], ...] = (
    ("force option or force-push",
     r"(?<![\w-])(?:--force(?:-with-lease)?|-f)(?![\w-])|\bforc(?:e|ed|es|ing)\b|"
     r"\bforce[- ]?push(?:es|ed|ing)?\b"),
    ("explicit remote or URL",
     r"\bremotes?\b|\burls?\b|\bhttps?://\S+|\bssh://\S+|\bgit@[\w.-]+:"),
    ("named target branch or remote",
     r"\borigin\b|\bmain\b|\bmaster\b"),
    ("deleting a remote branch",
     r"\b(?:delet(?:e|es|ed|ing|ion)|remov(?:e|es|ed|ing)|drop(?:s|ped|ping)?|prun(?:e|es|ed|ing))\b"
     r"(?:\s+\w+){0,5}\s+\bbranch(?:es)?\b"),
    ("tag",
     r"\btags?\b|\btagg(?:ed|ing)\b"),
)

#: Case-insensitive keyword and phrase rules, in precedence order. Each entry has the exact category name, the
#: regular-expression triggers compiled with ``re.IGNORECASE``, an optional ``exempt`` phrase removed from the text
#: before the triggers run (unless a breaker matches the original text), and the plain-English reason in ``why``.
RULES: tuple[dict, ...] = (
    {
        "category": "billing",
        "patterns": (
            r"\bbill(?:s|ed|ing)?\b",
            r"\bcredits?\b",
            r"\bspend(?:s|ing)?\b",
            r"\bspent\b",
            r"\bpaid\b",
            r"\bpay(?:s|ing|ment|ments)?\b",
            r"\bpric(?:e|es|ing|ed)\b",
            r"\bcosts?\b",
            r"\bbudgets?\b",
            r"\bmoney\b",
            r"\bdollars?\b",
            r"\bsubscriptions?\b",
            r"\binvoices?\b",
            r"\bfees?\b",
        ),
        "why": "Only the owner decides billing, credits, spending and paid routes.",
    },
    {
        "category": "safety",
        "patterns": (
            r"\bsafety\b",
            r"\bguards?\b",
            r"\bsandbox\w*\b",
            r"\bintegrity\b",
            r"\bprivacy\b",
            r"\bsecurity\s+(?:rule|guard|check|policy)\b",
            r"\b(?:disable|disabling|loosen|loosening|weaken|weakening|relax|relaxing|bypass|bypassing|"
            r"override|overriding|turn(?:ing)?\s+off)\b(?:\s+\w+){0,5}\s+"
            r"\b(?:safety|guard|sandbox|integrity|privacy|rule|check)\b",
        ),
        "why": "Only the owner may loosen or disable a safeguard, sandbox, integrity level or privacy rule.",
    },
    {
        "category": "delete",
        "patterns": (
            r"\bdelet(?:e|es|ed|ing|ion)\b",
            r"\barchiv(?:e|es|ed|ing)\b",
            r"\bpurge(?:s|d|ing)?\b",
            r"\bwip(?:e|es|ed|ing)\b",
            r"\beras(?:e|es|ed|ing)\b",
            r"\bprun(?:e|es|ed|ing)\b",
            r"\bdestroy(?:s|ed|ing)?\b",
            r"\b(?:drop|dropping|remove|removing|clear|clearing)\s+(?:out\s+)?(?:the\s+)?"
            r"(?:\w+\s+){0,2}(?:state|evidence|branch(?:es)?|repos?(?:itory|itories)?|data|archive|database|"
            r"backups?|logs?)\b",
        ),
        "why": "Only the owner may archive or delete state, evidence, branches, repositories or data.",
    },
    {
        "category": "install",
        "patterns": (
            r"\b(?:re)?install(?:s|ed|ing)?\b",
            r"\buninstall(?:s|ed|ing)?\b",
            r"\broll(?:s|ed|ing)?\s*back\b",
            r"\brollback(?:s|ed|ing)?\b",
            r"\bdowngrad(?:e|es|ed|ing)\b",
            r"\b(?:updat(?:e|es|ed|ing)|upgrad(?:e|es|ed|ing))\b(?:\s+\S+){0,4}\s+"
            r"\b(?:app|nexus|installed|installation|desktop|runtime|snapshot|version)\b",
        ),
        "why": "Only the owner may update, roll back or reinstall the installed NEXUS app.",
    },
    {
        "category": "push",
        "patterns": (
            r"\bpush(?:es|ed|ing)?\b",
            r"\bforce[- ]?push\b",
        ),
        "exempt": (
            r"\b(?:routine|the)\s+backup\s+push\b",
        ),
        "topic": r"\bbackup\s+push\w*\b",
        "breakers": EXEMPTION_BREAKERS,
        "why": "Only the owner may push beyond the routine backup push.",
    },
    {
        "category": "credentials",
        "patterns": (
            r"\bkeys?\b",
            r"\btokens?\b",
            r"\baccounts?\b",
            r"\bsign[- ]?in\b",
            r"\bsign[- ]?on\b",
            r"\blog[- ]?in\b",
            r"\bpasswords?\b",
            r"\bpasscodes?\b",
            r"\bsecrets?\b",
            r"\bcredentials?\b",
            r"\boauth\b",
            r"\bauthenticat(?:e|es|ed|ing|ion)\b",
            r"\b(?:2fa|mfa)\b",
        ),
        "why": "Only the owner decides keys, tokens, accounts and sign-in.",
    },
)

_COMPILED = tuple(
    (
        rule["category"],
        tuple(re.compile(pattern, re.IGNORECASE) for pattern in rule["patterns"]),
        tuple(re.compile(pattern, re.IGNORECASE) for pattern in rule.get("exempt", ())),
        tuple(re.compile(pattern, re.IGNORECASE)
              for _name, pattern in rule.get("breakers", ())),
        re.compile(rule["topic"], re.IGNORECASE) if "topic" in rule else None,
        rule["why"],
    )
    for rule in RULES
)


def classify(question: str) -> dict:
    """Classify ``question`` as an owner-only decision (by category) or a principal decision."""
    text = question if isinstance(question, str) else ""
    if not text.strip():
        return dict(PRINCIPAL)
    for category, _patterns, _exempt, breakers, topic, why in _COMPILED:
        if topic is not None and breakers and topic.search(text) and any(
                breaker.search(text) for breaker in breakers):
            return {"owner_only": True, "category": category, "why": why}
    for category, patterns, exempt, breakers, _topic, why in _COMPILED:
        candidate = text
        if exempt and not any(breaker.search(text) for breaker in breakers):
            for pattern in exempt:
                candidate = pattern.sub(" ", candidate)
        if any(pattern.search(candidate) for pattern in patterns):
            return {"owner_only": True, "category": category, "why": why}
    return dict(PRINCIPAL)
