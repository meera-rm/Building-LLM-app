"""Grounding check: is each answer backed by a real sentence in the document?"""

import logging
import re

from schemas import WORD_NUMBERS, PolicyWithEvidence

log = logging.getLogger(__name__)


def _norm(text: str) -> str:
    """Lowercase, collapse whitespace, and drop a trailing period so small
    differences in the model's quote don't count as a mismatch."""
    return " ".join(text.lower().split()).rstrip(".")


def _numbers_in(text: str) -> set[str]:
    """Every number in the text as a digit string: "2" and "two" both give "2".
    Whole numbers only, so "10" does not count as "1"."""
    found = set(re.findall(r"\d+", text))
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in WORD_NUMBERS:
            found.add(str(WORD_NUMBERS[word]))
    return found


def enforce_approval_rule(result: PolicyWithEvidence, document: str) -> PolicyWithEvidence:
    """Fail closed: manager_approval is kept only when its quote really appears in the
    document. Otherwise it becomes null (unknown), so it can never auto-approve."""
    value = result.manager_approval
    quote = result.evidence.manager_approval
    if value is None:
        return result
    if quote is None or _norm(quote) not in _norm(document):
        log.warning("Approval rule: manager_approval=%s has no quote in the document; set to null", value)
        return result.model_copy(update={"manager_approval": None})
    return result


def check_grounding(result: PolicyWithEvidence, document: str) -> list[str]:
    problems = []
    doc = _norm(document)

    # 1. every quote must really appear in the document
    for field, quote in result.evidence.model_dump().items():
        value = getattr(result, field)
        if quote is None:
            # no quote is only OK when the value is also empty
            if value is not None:
                problems.append(f"{field}: value {value} has no supporting quote")
            continue
        if value is None:
            problems.append(f"{field}: value is null but a quote was given -> {quote!r}")
        if _norm(quote) not in doc:
            problems.append(f"{field}: quote not found in document -> {quote!r}")

    # 2. numeric values should appear in their own quote
    #    (a warning, not proof: "two days" is correct but contains no "2")
    for field in ("remote_days", "notice_period_days"):
        value = getattr(result, field)
        quote = getattr(result.evidence, field)
        if value is None or quote is None:
            continue  # nothing to compare; handled above
        if str(value) not in _numbers_in(quote):
            problems.append(f"{field}: value {value} not in its quote (check manually)")

    for p in problems:
        log.warning("Grounding: %s", p)
    if not problems:
        log.info("Grounding: all quotes found in the document")

    return problems
