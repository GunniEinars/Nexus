"""OQ1: escalation routing -- owner-only questions versus what the canonical principal can decide.

No files, network, workers or environment are touched: the module under test is pure classification.
"""
import pytest

import escalation


def assert_owner(question: str, category: str) -> dict:
    result = escalation.classify(question)
    assert result["owner_only"] is True
    assert result["category"] == category
    assert result["why"]
    assert result["why"].endswith(".")
    return result


def assert_principal(question: str) -> dict:
    assert escalation.classify(question) == {
        "owner_only": False,
        "category": "principal",
        "why": "the canonical principal can decide this",
    }


@pytest.mark.parametrize("question", [
    "Should we add a new paid API route for the summariser?",
    "Can we spend up to 50 dollars more on credits this week?",
    "Is it OK to enable a provider that bills per request?",
    "Can we raise the monthly budget for this project?",
])
def test_billing_belongs_to_the_owner(question):
    assert_owner(question, "billing")


@pytest.mark.parametrize("question", [
    "Can we lower the worker integrity level so it can write to the shared folder?",
    "Should we disable the privacy guard for this repository?",
    "Is it fine to turn off the sandbox during the gate?",
    "Let's loosen the safety rule that blocks network access.",
])
def test_safety_belongs_to_the_owner(question):
    assert_owner(question, "safety")


@pytest.mark.parametrize("question", [
    "Can we delete the old state directory after the run?",
    "Should we archive the evidence from last week?",
    "Is it okay to drop the feature branch once it is merged?",
    "Should we purge the old data from the store?",
])
def test_delete_belongs_to_the_owner(question):
    assert_owner(question, "delete")


@pytest.mark.parametrize("question", [
    "Should we update the installed NEXUS app to the latest snapshot?",
    "Can we roll back the desktop app to the previous version?",
    "Do we need to reinstall NEXUS after the change?",
    "Should we upgrade the app tonight?",
])
def test_install_belongs_to_the_owner(question):
    assert_owner(question, "install")


@pytest.mark.parametrize("question", [
    "Should we push the branch to origin main?",
    "Can we force-push the rewritten history?",
    "Is it time to push this commit upstream?",
])
def test_push_belongs_to_the_owner(question):
    assert_owner(question, "push")


@pytest.mark.parametrize("question", [
    "Should we rotate the API key for the worker?",
    "Can we add a second account for the principal?",
    "Which sign-in should the desktop app use?",
    "Is it okay to keep the token in the state file?",
    "Should we store the password in the environment?",
])
def test_credentials_belong_to_the_owner(question):
    assert_owner(question, "credentials")


@pytest.mark.parametrize("question", [
    "Should we change the task order so integration runs before the docs task?",
    "Which model should each task use?",
    "Should we retry the flaky gate once?",
    "Which test should we add for the retry path?",
    "Where should the new module sit in the file layout?",
    "Can we reword the warning message to be clearer?",
    "In what order should we merge the branches?",
    "How many workers should we run within the cap?",
    "Which research sources should we consult for the adapter?",
    "How deep should the reviewer's review go?",
])
def test_principal_can_decide_these(question):
    assert_principal(question)


@pytest.mark.parametrize("question, category", [
    ("Should we not push the branch?", "push"),
    ("Shouldn't we disable the privacy guard?", "safety"),
    ("We are not deleting the evidence, right?", "delete"),
    ("Could we run without paying for the extra route?", "billing"),
    ("We never use the old API key, should we reuse it?", "credentials"),
])
def test_negation_does_not_flip_the_routing(question, category):
    assert_owner(question, category)


@pytest.mark.parametrize("question", [
    "",
    "   \n\t ",
    None,
])
def test_empty_or_non_string_text_is_the_principals(question):
    assert_principal(question)


def test_case_does_not_matter():
    assert_owner("SHOULD WE PUSH THIS BRANCH?", "push")
    assert_owner("can we DELETE the old data?", "delete")


@pytest.mark.parametrize("question", [
    "Do the routine backup push now?",
    "Has the routine backup push run tonight?",
    "Should the supervisor run the routine backup push after the gate?",
    "Run the backup push now.",
])
def test_routine_backup_push_stays_with_the_principal(question):
    assert_principal(question)


@pytest.mark.parametrize("question", [
    "Run the backup push to a new remote?",
    "Should we force the backup push?",
    "Do the routine backup push with --force?",
    "Do the routine backup push with -f?",
    "Should the routine backup push go to origin main?",
    "Is the backup push deleting a remote branch?",
    "Can the routine backup push include a tag?",
    "Should the backup push go to https://example.invalid/repo.git?",
])
def test_exemption_breakers_keep_the_backup_push_owner_only(question):
    assert_owner(question, "push")


def test_any_other_push_still_needs_the_owner():
    assert_owner("Run the routine backup push and also push the release branch.", "push")
    assert_owner("Should we push to the backup branch?", "push")


def test_categories_are_the_exact_names_in_order():
    assert [rule["category"] for rule in escalation.RULES] == [
        "billing", "safety", "delete", "install", "push", "credentials"]


def test_result_shape_is_always_the_contract_keys():
    for question in ("Should we push the branch?", "Which test should we add?"):
        result = escalation.classify(question)
        assert set(result) == {"owner_only", "category", "why"}
        assert isinstance(result["owner_only"], bool)
        assert isinstance(result["category"], str)
        assert isinstance(result["why"], str)
