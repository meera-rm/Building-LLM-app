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


# 5. Numbers written as words give a warning, not a false pass
def test_number_as_word_gives_check_manually_warning():
    document = "Remote Work Policy\nStaff may work from home two days a week."
    result = make_result(evidence={
        "remote_days": "Staff may work from home two days a week.",
        "notice_period_days": "Staff may work from home two days a week.",
        "manager_approval": "Staff may work from home two days a week.",
    })
    problems = check_grounding(result, document)
    assert "remote_days: value 2 not in its quote (check manually)" in problems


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



