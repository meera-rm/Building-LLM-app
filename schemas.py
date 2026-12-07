"""The shape of the data we expect back from the model."""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

WORD_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


class Policy(BaseModel):
    # reject extra fields so a misspelled key like "remote_day" doesn't slip through
    model_config = ConfigDict(extra="forbid")

    policy_name: str = Field(min_length=1, description="The name of the policy")
    remote_days: int | None = Field(default=None, ge=0, le=7, description="Remote days allowed per week, or null if the document does not say")
    notice_period_days: int | None = Field(default=None, ge=0, le=30, description="Days of notice required, or null if the document does not say")
    # None means the document does not say, which is different from False (approval not required)
    manager_approval: bool | None = None

    # optional: the document may not mention these
    approval_process: str | None = None
    office_color: str | None = None

    # before Pydantic's type check: turn "" into None
    @field_validator("approval_process", "office_color", "remote_days", "notice_period_days", "manager_approval", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    # before Pydantic's int check: turn "3 days" or "two" into a number
    @field_validator("remote_days", "notice_period_days", mode="before")
    @classmethod
    def pull_number(cls, v):
        if isinstance(v, str):
            match = re.search(r"\d+", v)
            if match:
                return int(match.group())
            for word, number in WORD_NUMBERS.items():
                if re.search(rf"\b{word}\b", v.lower()):
                    return number
        return v


    @property
    def approval_state(self) -> str:
        """Three states, so 'not stated' is never mistaken for 'not required'.
        Returns "required", "not_required", or "unknown"."""
        if self.manager_approval is None:
            return "unknown"
        return "required" if self.manager_approval else "not_required"


class Evidence(BaseModel):
    """The exact sentence from the document that supports each value."""
    # reject unexpected keys, like Policy does
    model_config = ConfigDict(extra="forbid")

    remote_days: str | None = None
    notice_period_days: str | None = None
    manager_approval: str | None = None
    approval_process: str | None = None
    office_color: str | None = None


class PolicyWithEvidence(Policy):
    evidence: Evidence
