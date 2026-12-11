"""CP17/N65: the Claude account identity reader.

Every test uses a temporary folder with synthetic settings. No test reads a real Claude config folder, sign-in,
transcript or log. The never-read test proves that ``.credentials.json`` is never opened and that ``.claude.json``
is the only file the module touches.
"""
import builtins
import json
import os
from pathlib import Path

import account_identity as ai


def write_settings(folder: Path, document: object) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ".claude.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def account(**fields) -> dict:
    return {"oauthAccount": fields}


# ------------------------------------------------------------------ identity


def test_identity_returns_the_recorded_account(tmp_path):
    write_settings(tmp_path, account(emailAddress="owner@example.com", organizationName="Acme Labs",
                                     billingType="stripe_subscription"))

    assert ai.identity(tmp_path) == {"email": "owner@example.com", "organization": "Acme Labs",
                                     "billing": "stripe_subscription"}


def test_identity_trims_string_values(tmp_path):
    write_settings(tmp_path, account(emailAddress=" owner@example.com ", organizationName=" Acme Labs ",
                                     billingType=" stripe_subscription "))

    assert ai.identity(tmp_path) == {"email": "owner@example.com", "organization": "Acme Labs",
                                     "billing": "stripe_subscription"}


def test_identity_is_none_without_a_settings_file(tmp_path):
    assert ai.identity(tmp_path) is None
    assert ai.identity(tmp_path / "missing") is None


def test_identity_is_none_when_the_settings_path_is_a_directory(tmp_path):
    (tmp_path / ".claude.json").mkdir()

    assert ai.identity(tmp_path) is None


def test_identity_is_none_for_malformed_json(tmp_path):
    (tmp_path / ".claude.json").write_text("{not json", encoding="utf-8")

    assert ai.identity(tmp_path) is None


def test_identity_is_none_for_a_non_object_or_accountless_document(tmp_path):
    write_settings(tmp_path, ["not", "an", "object"])
    assert ai.identity(tmp_path) is None

    write_settings(tmp_path, {"projects": {}})
    assert ai.identity(tmp_path) is None

    write_settings(tmp_path, {"oauthAccount": "owner@example.com"})
    assert ai.identity(tmp_path) is None

    write_settings(tmp_path, {"oauthAccount": None})
    assert ai.identity(tmp_path) is None


def test_identity_reports_missing_fields_as_none(tmp_path):
    write_settings(tmp_path, account())

    assert ai.identity(tmp_path) == {"email": None, "organization": None, "billing": None}


def test_identity_does_not_invent_non_string_fields(tmp_path):
    write_settings(tmp_path, account(emailAddress=7, organizationName=["Acme"], billingType=True,
                                     extra="ignored"))

    assert ai.identity(tmp_path) == {"email": None, "organization": None, "billing": None}


def test_identity_handles_a_non_path_argument(tmp_path):
    assert ai.identity(None) is None
    assert ai.identity(123) is None


def test_identity_never_reads_the_credentials_file(tmp_path, monkeypatch):
    write_settings(tmp_path, account(emailAddress="owner@example.com", organizationName="Acme Labs",
                                     billingType="stripe_subscription"))
    (tmp_path / ".credentials.json").write_text("TOP-SECRET", encoding="utf-8")
    (tmp_path / "other.json").write_text("also irrelevant", encoding="utf-8")
    opened: list[str] = []

    def note(name: str | None) -> None:
        if name is not None:
            opened.append(name)
        if name == ".credentials.json":
            raise AssertionError("the credentials file must never be opened or read")

    real_open = Path.open
    real_read_text = Path.read_text
    real_read_bytes = Path.read_bytes
    real_builtin_open = builtins.open

    def guarded_open(self, *args, **kwargs):
        note(Path(self).name)
        return real_open(self, *args, **kwargs)

    def guarded_read_text(self, *args, **kwargs):
        note(Path(self).name)
        return real_read_text(self, *args, **kwargs)

    def guarded_read_bytes(self, *args, **kwargs):
        note(Path(self).name)
        return real_read_bytes(self, *args, **kwargs)

    def guarded_builtin_open(file, *args, **kwargs):
        try:
            name = Path(os.fspath(file)).name
        except TypeError:
            name = None
        note(name)
        return real_builtin_open(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    monkeypatch.setattr(builtins, "open", guarded_builtin_open)

    assert ai.identity(tmp_path)["email"] == "owner@example.com"
    assert set(opened) == {".claude.json"}


def test_identity_ignores_backup_settings_files(tmp_path):
    write_settings(tmp_path, account(emailAddress="current@example.com", organizationName="Acme Labs"))
    (tmp_path / ".claude.json.backup").write_text(
        json.dumps(account(emailAddress="old@example.com", organizationName="Other Org")), encoding="utf-8")

    assert ai.identity(tmp_path)["email"] == "current@example.com"


# -------------------------------------------------------------- same_account


def identity_row(email, organization=None, billing=None) -> dict:
    return {"email": email, "organization": organization, "billing": billing}


def test_same_account_ignores_case_and_billing():
    a = identity_row("Owner@Example.COM", "Acme Labs", "stripe_subscription")
    b = identity_row(" owner@example.com ", "ACME LABS", "invoice")

    assert ai.same_account(a, b) is True


def test_same_account_with_both_organizations_absent():
    assert ai.same_account(identity_row("owner@example.com"), identity_row("OWNER@example.com", "")) is True


def test_different_email_or_organization_is_not_the_same_account():
    a = identity_row("owner@example.com", "Acme Labs")

    assert ai.same_account(a, identity_row("other@example.com", "Acme Labs")) is False
    assert ai.same_account(a, identity_row("owner@example.com", "Other Org")) is False
    assert ai.same_account(a, identity_row("owner@example.com", "Acme Labs", "invoice")) is True


def test_same_account_needs_a_reported_email_on_both_sides():
    missing = identity_row(None, "Acme Labs")

    assert ai.same_account(missing, missing) is False
    assert ai.same_account(identity_row("", "Acme Labs"), identity_row("", "Acme Labs")) is False
    assert ai.same_account(identity_row("owner@example.com"), missing) is False


def test_same_account_rejects_non_identities():
    row = identity_row("owner@example.com", "Acme Labs")

    assert ai.same_account(None, row) is False
    assert ai.same_account(row, None) is False
    assert ai.same_account(None, None) is False
    assert ai.same_account("owner@example.com", row) is False
