"""Unit tests that need no model: validators, JSON parsing, and the retry loop.
The retry tests use a fake client, so they run without Ollama."""

import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import extractor
from schemas import Policy

VALID = {
    "policy_name": "Remote Work Policy",
    "remote_days": 2,
    "notice_period_days": 5,
    "manager_approval": False,
    "approval_process": None,
    "office_color": None,
    "evidence": {"remote_days": None, "notice_period_days": None, "manager_approval": None},
}


def policy(**changes):
    data = {"policy_name": "Remote Work Policy", "remote_days": 2,
            "notice_period_days": 5, "manager_approval": False}
    data.update(changes)
    return Policy.model_validate(data)


# --- validators in schemas.py ---

@pytest.mark.parametrize("raw, expected", [
    ("two", 2), ("3 days", 3), ("Four days a week", 4), (" 5 ", 5),
])
def test_number_text_is_converted(raw, expected):
    assert policy(remote_days=raw).remote_days == expected


def test_empty_strings_become_none():
    p = policy(remote_days="", notice_period_days="", manager_approval="",
               approval_process="   ", office_color="")
    assert p.remote_days is None
    assert p.notice_period_days is None
    assert p.manager_approval is None
    assert p.approval_process is None
    assert p.office_color is None


def test_missing_values_are_accepted():
    p = policy(remote_days=None, notice_period_days=None, manager_approval=None)
    assert p.approval_state == "unknown"


def test_out_of_range_values_are_rejected():
    with pytest.raises(ValidationError):
        policy(remote_days=99)
    with pytest.raises(ValidationError):
        policy(notice_period_days=-1)


def test_unexpected_field_is_rejected():
    with pytest.raises(ValidationError):
        policy(remote_day=2)


# --- JSON extraction in extractor.py ---

def test_extract_json_strips_think_block_and_code_fence():
    text = '<think>let me reason</think>\n```json\n{"a": 1}\n```'
    assert extractor.extract_json(text) == {"a": 1}


def test_extract_json_finds_object_inside_extra_text():
    assert extractor.extract_json('Sure! Here it is: {"x": "y"} hope it helps') == {"x": "y"}


def test_extract_json_without_object_raises():
    with pytest.raises(ValueError):
        extractor.extract_json("no json here")


# --- retry loop, with a fake client ---

class FakeClient:
    """Returns scripted answers and records the messages sent on each call."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, model, messages, temperature):
        self.calls.append([dict(m) for m in messages])   # snapshot before later mutation
        message = SimpleNamespace(content=self.answers.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def use_fake(monkeypatch, answers):
    fake = FakeClient(answers)
    monkeypatch.setattr(extractor, "client", fake)
    return fake


BAD = json.dumps({**VALID, "remote_days": 99})   # breaks the le=7 rule


def test_first_good_answer_needs_no_retry(monkeypatch):
    fake = use_fake(monkeypatch, [json.dumps(VALID)])
    extractor.extract_policy("doc")
    assert extractor.last_attempts == 1
    assert len(fake.calls) == 1


def test_retry_recovers_and_sends_the_error_back(monkeypatch):
    fake = use_fake(monkeypatch, [BAD, json.dumps(VALID)])
    result = extractor.extract_policy("doc")
    assert result.remote_days == 2
    assert extractor.last_attempts == 2
    assert len(fake.calls) == 2
    second_call = fake.calls[1]
    assert second_call[-2] == {"role": "assistant", "content": BAD}
    assert second_call[-1]["role"] == "user"
    assert "invalid" in second_call[-1]["content"]


def test_gives_up_after_three_attempts(monkeypatch):
    fake = use_fake(monkeypatch, [BAD, BAD, BAD])
    with pytest.raises(RuntimeError, match="after 3 attempts"):
        extractor.extract_policy("doc")
    assert extractor.last_attempts == 3
    assert len(fake.calls) == 3


def test_null_fields_survive_the_whole_pipeline(monkeypatch):
    answer = {**VALID, "remote_days": None, "notice_period_days": None, "manager_approval": None}
    use_fake(monkeypatch, [json.dumps(answer)])
    result = extractor.extract_policy("doc")
    assert result.remote_days is None
    assert result.approval_state == "unknown"
