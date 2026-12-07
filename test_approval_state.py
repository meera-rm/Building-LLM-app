"""approval_state must keep 'not stated' separate from 'not required'."""

from schemas import Policy


def make(manager_approval):
    return Policy(policy_name="Remote Work Policy", remote_days=2,
                  notice_period_days=5, manager_approval=manager_approval)


def test_required():
    assert make(True).approval_state == "required"


def test_not_required():
    assert make(False).approval_state == "not_required"


def test_not_stated_is_unknown_not_not_required():
    assert make(None).approval_state == "unknown"
