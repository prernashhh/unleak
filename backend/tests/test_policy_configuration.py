"""Phase 5A schema and PostgreSQL workspace boundary checks."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.models import Workspace
from app.db.seed import seed_default_workspace
from app.policies.configuration import create_policy, get_policy, list_policies
from app.policies.schemas import ACTION_PRECEDENCE, InjectionRule, PolicyConfig


def test_secure_defaults_and_explicit_precedence():
    policy = PolicyConfig(name="  baseline  ")
    assert policy.name == "baseline"
    assert policy.is_enabled and policy.inspect_response and policy.priority == 100
    assert policy.credential.enabled and policy.credential.action == "block"
    assert policy.pii.enabled and policy.pii.action == "redact"
    assert policy.injection.enabled and policy.injection.action == "block"
    assert policy.injection.threshold == 0.50
    assert ACTION_PRECEDENCE == ("block", "redact", "allow")


@pytest.mark.parametrize(("category", "actions"), [
    ("credential", {"block", "redact"}),
    ("pii", {"block", "redact", "allow"}),
    ("injection", {"block", "allow"}),
])
def test_action_constraints(category, actions):
    for action in ("allow", "redact", "block", "unknown"):
        data = {"name": "check", category: {"action": action}}
        if action in actions:
            assert getattr(PolicyConfig.model_validate(data), category).action == action
        else:
            with pytest.raises(ValidationError):
                PolicyConfig.model_validate(data)


@pytest.mark.parametrize("value", [-0.001, 1.001, float("inf"), float("nan"), True, "0.5", None])
def test_invalid_threshold(value):
    with pytest.raises(ValidationError):
        InjectionRule(threshold=value)


@pytest.mark.parametrize("value", [0, 0.5, 1])
def test_inclusive_threshold(value):
    assert InjectionRule(threshold=value).threshold == value


@pytest.mark.parametrize("change", [
    {"name": "   "}, {"name": "x" * 121}, {"workspace_id": uuid4()}, {"priority": -1},
    {"priority": 2**31}, {"priority": 1.5}, {"priority": True}, {"priority": "10"},
    {"is_enabled": 1}, {"inspect_response": "false"}, {"credential": {"enabled": None}},
    {"pii": {"enabled": 0}}, {"injection": {"enabled": "true"}},
    {"pii": {"threshold": 0.7}}, {"unknown": {}}, {"custom_patterns": []},
])
def test_invalid_configuration(change):
    with pytest.raises(ValidationError):
        PolicyConfig.model_validate({"name": "check", **change})


def test_no_active_rules_requires_disabled_policy():
    rules = {key: {"enabled": False} for key in ("credential", "pii", "injection")}
    with pytest.raises(ValidationError):
        PolicyConfig(name="empty", **rules)
    assert not PolicyConfig(name="draft", is_enabled=False, **rules).is_enabled


def workspace(session):
    row = Workspace(name="Synthetic", slug=str(uuid4()))
    session.add(row)
    session.flush()
    return row.id


def test_round_trip_and_workspace_isolation(db_session):
    a, b = workspace(db_session), workspace(db_session)
    custom = PolicyConfig(
        name="shared", priority=0, description="Synthetic", inspect_response=False,
        credential={"action": "redact"}, pii={"action": "allow", "enabled": False},
        injection={"action": "allow", "threshold": 0.91},
    )
    first = create_policy(db_session, a, custom)
    second = create_policy(db_session, b, PolicyConfig(name="shared"))
    db_session.expire_all()
    assert get_policy(db_session, a, first.id).config == custom
    assert get_policy(db_session, b, first.id) is None
    assert get_policy(db_session, a, second.id) is None
    assert [p.id for p in list_policies(db_session, a)] == [first.id]
    assert [p.id for p in list_policies(db_session, b, enabled_only=True)] == [second.id]


def test_priority_time_uuid_order_and_enabled_filter(db_session):
    scope = workspace(db_session)
    rows = [
        create_policy(db_session, scope, PolicyConfig(name=str(i), priority=p, is_enabled=i != 0))
        for i, p in enumerate([0, 2, 1, 1, 1])
    ]
    now = datetime.now(UTC)
    for i, row in enumerate(rows):
        row.created_at = now + timedelta(seconds=int(i == 2))
    db_session.flush()
    expected = sorted([rows[3].id, rows[4].id]) + [rows[2].id, rows[1].id]
    assert [p.id for p in list_policies(db_session, scope)] == [rows[0].id, *expected]
    assert [p.id for p in list_policies(db_session, scope, enabled_only=True)] == expected


def test_seed_keeps_existing_workspace_configuration(db_session):
    settings = Settings(env="test", default_workspace_slug=str(uuid4()))
    seeded = seed_default_workspace(db_session, settings)
    row = seeded.default_policy
    assert get_policy(db_session, seeded.workspace.id, row.id).config == PolicyConfig(
        name=row.name, description=row.description
    )
    row.priority = 7
    db_session.flush()
    again = seed_default_workspace(db_session, settings)
    assert not again.created_policy and again.default_policy.priority == 7


def test_invalid_stored_config_cannot_be_silently_ignored(db_session):
    scope = workspace(db_session)
    row = create_policy(db_session, scope, PolicyConfig(name="invalid"))
    row.priority = -1
    db_session.flush()
    with pytest.raises(ValidationError):
        list_policies(db_session, scope)
    row.priority = 1
    row.custom_patterns = [{"unsupported": True}]
    db_session.flush()
    with pytest.raises(ValueError, match="Custom policy"):
        get_policy(db_session, scope, row.id)
