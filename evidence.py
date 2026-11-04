"""Grounding check: is each answer backed by a real sentence in the document?"""

import logging

from schemas import PolicyWithEvidence

log = logging.getLogger(__name__)


def _norm(text: str) -> str:
    """Lowercase, collapse whitespace, and drop a trailing period so small
    differences in the model's quote don't count as a mismatch."""
    return " ".join(text.lower().split()).rstrip(".")


def check_grounding(result: PolicyWithEvidence, document: str) -> list[str]:
    problems = []
    doc = _norm(document)

    # 1. every quote must really appear in the document
    for field, quote in result.evidence.model_dump().items():
        if _norm(quote) not in doc:
            problems.append(f"{field}: quote not found in document -> {quote!r}")

    # 2. numeric values should appear in their own quote
    #    (a warning, not proof: "two days" is correct but contains no "2")
    for field in ("remote_days", "notice_period_days"):
        value = str(getattr(result, field))
        if value not in getattr(result.evidence, field):
            problems.append(f"{field}: value {value} not in its quote (check manually)")

    for p in problems:
        log.warning("Grounding: %s", p)
    if not problems:
        log.info("Grounding: all quotes found in the document")

    return problems
