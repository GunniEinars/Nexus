"""CP17/N65: which Claude account a Claude Code folder is signed into, without reading its sign-in.

The owner keeps isolated Claude Code config folders (D166). Claude Code records the signed-in account in its
settings file ``<folder>/.claude.json``, in the ``oauthAccount`` object. This module is read-only and
standard-library only:

* :func:`identity` reads ONLY ``<folder>/.claude.json`` and returns ``{"email", "organization", "billing"}`` from
  ``oauthAccount.emailAddress``, ``oauthAccount.organizationName`` and ``oauthAccount.billingType``. It never opens
  ``.credentials.json`` (credential material) or any other file in the folder: the sign-in token is not needed to
  say which account is signed in, and must not leave the folder. A missing or unreadable settings file, malformed
  JSON, or a missing/non-object ``oauthAccount`` yields ``None``.
* :func:`same_account` compares two identities case-insensitively on email and organization. Billing type is not
  part of the comparison: the same account can change its billing without becoming a different account.

The three keys are always present in a returned identity; a field that is absent, blank or not a string is ``None``
rather than an invented value.
"""
from __future__ import annotations

import json
from pathlib import Path

SETTINGS_FILE = ".claude.json"

#: Output key -> key inside ``oauthAccount``.
_FIELDS = (
    ("email", "emailAddress"),
    ("organization", "organizationName"),
    ("billing", "billingType"),
)


def _text(value: object) -> str | None:
    """A non-blank string as text (trimmed), or ``None`` for anything else."""
    if isinstance(value, str):
        text = value.strip()
        if text:
            return text
    return None


def _key(value: object) -> str | None:
    """A comparable account fact: trimmed and casefolded, or ``None`` when not reported."""
    text = _text(value)
    return text.casefold() if text is not None else None


def identity(folder: Path) -> dict | None:
    """The account recorded in ``<folder>/.claude.json``, or ``None`` when it cannot be read.

    Only that one file is opened. The result always carries ``email``, ``organization`` and ``billing``; each is a
    trimmed string when the settings file reports it and ``None`` otherwise. ``None`` is returned for a missing,
    unreadable or non-UTF-8-tolerant file, malformed JSON, a non-object document, or a document without an
    ``oauthAccount`` object.
    """
    try:
        raw = (Path(folder) / SETTINGS_FILE).read_text(encoding="utf-8", errors="replace")
    except (OSError, TypeError, ValueError):
        return None
    try:
        settings = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(settings, dict):
        return None
    account = settings.get("oauthAccount")
    if not isinstance(account, dict):
        return None
    return {out_key: _text(account.get(account_key)) for out_key, account_key in _FIELDS}


def same_account(a: dict | None, b: dict | None) -> bool:
    """Whether two identities name the same account: email and organization equal, ignoring case.

    Both arguments must be identity dictionaries with a non-blank email that matches after trimming and
    casefolding. Organizations are compared the same way, with an absent/blank organization on both sides counting
    as equal. Billing is ignored. Anything else (``None``, a non-dict, or a missing email) is not the same account.
    """
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    email = _key(a.get("email"))
    if email is None or email != _key(b.get("email")):
        return False
    return _key(a.get("organization")) == _key(b.get("organization"))
