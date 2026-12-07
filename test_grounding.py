"""Tests for check_grounding. No LLM needed: we build the model's answer by hand."""

from evidence import check_grounding
from schemas import PolicyWithEvidence

DOCUMENT = """Remote Work Policy

Employees can work remotely up to 2 days per week.
Remote work requests should be submitted at least 5 days in advance.
Employees do not need manager approval."""

GOOD_EVIDENCE = {
    "remote_days": "Employees can work remotely up to 2 days per week.",
    "notice_period_days": "Remote work requests should be submitted at least 5 days in advance.",
    "manager_approval": "Employees do not need manager approval.",
}


def make_result(**changes):
    """A correct answer, with any field or quote swapped out."""
    data = {
        "policy_name": "Remote Work Policy",
        "remote_days": 2,
        "notice_period_days": 5,
        "manager_approval": False,
        "evidence": {**GOOD_EVIDENCE, **changes.pop("evidence", {})},
        **changes,
    }
    return PolicyWithEvidence.model_validate(data)


# 1. A correct, grounded answer passes
def test_correct_answer_has_no_problems():
    assert check_grounding(make_result(), DOCUMENT) == []


# 2. Small formatting differences are not flagged
def test_quote_with_different_case_spacing_and_no_period_passes():
    result = make_result(evidence={
        "remote_days": "employees can work   remotely up to 2 days per week"
    })
    assert check_grounding(result, DOCUMENT) == []


# 3. An invented quote is caught
def test_invented_quote_is_flagged():
    result = make_result(evidence={"notice_period_days": "Requests need 5 days notice."})
    problems = check_grounding(result, DOCUMENT)
    assert len(problems) == 1
    assert "notice_period_days: quote not found" in problems[0]


# 4. A real quote with the wrong value is caught (hallucinated number)
def test_wrong_value_with_real_quote_is_flagged():
    result = make_result(remote_days=3)
    problems = check_grounding(result, DOCUMENT)
    assert problems == ["remote_days: value 3 not in its quote (check manually)"]


# 5. A number written as a word counts as its digit
def test_number_as_word_is_recognised():
    document = "Remote Work Policy\nStaff may work from home two days a week."
    result = make_result(evidence={
        "remote_days": "Staff may work from home two days a week.",
        "notice_period_days": "Staff may work from home two days a week.",
        "manager_approval": "Staff may work from home two days a week.",
    })
    problems = check_grounding(result, document)
    assert not any("remote_days" in p and "check manually" in p for p in problems)


# 5b. A wrong number word is still flagged
def test_wrong_number_word_is_flagged():
    document = "Remote Work Policy\nStaff may work from home two days a week."
    result = make_result(remote_days=3, evidence={
        "remote_days": "Staff may work from home two days a week.",
        "notice_period_days": "Staff may work from home two days a week.",
        "manager_approval": "Staff may work from home two days a week.",
    })
    problems = check_grounding(result, document)
    assert "remote_days: value 3 not in its quote (check manually)" in problems


# 5c. "10" is not a match for 1
def test_digit_inside_a_longer_number_is_not_a_match():
    document = "Remote Work Policy\nNotice of 10 days is required."
    result = make_result(notice_period_days=1, evidence={
        "notice_period_days": "Notice of 10 days is required.",
        "remote_days": "Employees can work remotely up to 2 days per week.",
        "manager_approval": "Employees do not need manager approval.",
    })
    problems = check_grounding(result, document)
    assert "notice_period_days: value 1 not in its quote (check manually)" in problems


# 6. Known gap: a quote from the WRONG sentence is not caught
def test_quote_from_wrong_sentence_is_not_caught():
    result = make_result(evidence={
        "manager_approval": "Employees can work remotely up to 2 days per week."
    })
    assert check_grounding(result, DOCUMENT) == []   # documents a limitation

# 7. A value with no supporting quote is flagged (invented number)
def test_value_without_quote_is_flagged():
    result = make_result(notice_period_days=0, evidence={"notice_period_days": None})
    assert check_grounding(result, DOCUMENT) == [
        "notice_period_days: value 0 has no supporting quote"
    ]





# 9. Missing values are allowed when their quote is also missing
def test_missing_values_with_no_quotes_pass():
    result = make_result(
        remote_days=None,
        manager_approval=None,
        evidence={"remote_days": None, "manager_approval": None},
    )
    assert check_grounding(result, DOCUMENT) == []


# 10. A null value that still has a quote is flagged
def test_null_value_with_quote_is_flagged():
    result = make_result(manager_approval=None)  # evidence still quotes the approval sentence
    problems = check_grounding(result, DOCUMENT)
    assert any("manager_approval: value is null but a quote was given" in p for p in problems)


# 11. Evidence with an unexpected key is rejected
def test_evidence_with_unknown_key_is_rejected():
    from pydantic import ValidationError
    try:
        make_result(evidence={"bogus_field": "Employees do not need manager approval."})
    except ValidationError:
        return
    raise AssertionError("unknown evidence key was accepted")


# 12. A text field's quote is checked like the others
def test_text_field_quote_not_in_document_is_flagged():
    result = make_result(
        approval_process="Supervisor sign-off is required.",
        evidence={"approval_process": "Supervisor sign-off is needed before working remotely."},
    )
    problems = check_grounding(result, DOCUMENT)
    assert any("approval_process: quote not found in document" in p for p in problems)


# 13. Approval rule: a True/False with no quote becomes null
def test_approval_without_quote_becomes_null():
    from evidence import enforce_approval_rule
    result = make_result(manager_approval=True, evidence={"manager_approval": None})
    assert enforce_approval_rule(result, DOCUMENT).manager_approval is None


# 14. Approval rule: a quote that isn't in the document also becomes null
def test_approval_with_invented_quote_becomes_null():
    from evidence import enforce_approval_rule
    result = make_result(
        manager_approval=True,
        evidence={"manager_approval": "Manager approval is required for all requests."},
    )
    assert enforce_approval_rule(result, DOCUMENT).manager_approval is None


# 15. Approval rule: a grounded answer is left alone, including False
def test_grounded_approval_is_kept():
    from evidence import enforce_approval_rule
    result = make_result(manager_approval=False)
    assert enforce_approval_rule(result, DOCUMENT).manager_approval is False
