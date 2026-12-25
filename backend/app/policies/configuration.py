"""Workspace-scoped policy configuration. The caller owns the transaction."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Policy
from app.policies.evaluation import evaluate_policies
from app.policies.schemas import (
    CredentialRule,
    InjectionRule,
    PIIRule,
    PolicyConfig,
    PolicyUpdate,
    StoredPolicy,
    merge_policy_config,
)


class PolicyNotFoundError(Exception):
    """Raised when a policy does not exist in the target workspace."""


class PolicyConflictError(Exception):
    """Raised on duplicate policy names or conflicting state."""


class UnusablePolicySetError(Exception):
    """Raised when a change would leave required inspection policies unusable."""


def create_policy(session: Session, workspace_id: UUID, config: PolicyConfig) -> Policy:
    config = PolicyConfig.model_validate(config)
    row = Policy(
        workspace_id=workspace_id, name=config.name, description=config.description,
        priority=config.priority, is_enabled=config.is_enabled, inspect_response=config.inspect_response,
        detect_credentials=config.credential.enabled, credential_action=config.credential.action,
        detect_pii=config.pii.enabled, pii_action=config.pii.action,
        detect_injection=config.injection.enabled, injection_action=config.injection.action,
        injection_threshold=config.injection.threshold,
    )
    session.add(row)
    session.flush()
    return row


def _read(row: Policy) -> StoredPolicy:
    if row.custom_patterns != []:
        raise ValueError("Custom policy patterns are not supported")
    config = PolicyConfig(
        name=row.name, description=row.description, priority=row.priority,
        is_enabled=row.is_enabled, inspect_response=row.inspect_response,
        credential=CredentialRule(enabled=row.detect_credentials, action=row.credential_action),
        pii=PIIRule(enabled=row.detect_pii, action=row.pii_action),
        injection=InjectionRule(enabled=row.detect_injection, action=row.injection_action,
                                threshold=row.injection_threshold),
    )
    return StoredPolicy(id=row.id, workspace_id=row.workspace_id, created_at=row.created_at, config=config)


def get_policy(session: Session, workspace_id: UUID, policy_id: UUID) -> StoredPolicy | None:
    row = session.scalar(select(Policy).where(Policy.workspace_id == workspace_id, Policy.id == policy_id))
    return _read(row) if row is not None else None


def list_policies(session: Session, workspace_id: UUID, *, enabled_only: bool = False) -> list[StoredPolicy]:
    query = select(Policy).where(Policy.workspace_id == workspace_id)
    if enabled_only:
        query = query.where(Policy.is_enabled.is_(True))
    return [_read(row) for row in session.scalars(query.order_by(Policy.priority, Policy.created_at, Policy.id))]


def _lock_workspace_policies(session: Session, workspace_id: UUID) -> list[Policy]:
    return list(
        session.scalars(
            select(Policy)
            .where(Policy.workspace_id == workspace_id)
            .order_by(Policy.priority, Policy.created_at, Policy.id)
            .with_for_update()
        )
    )


def _ensure_usable_policy_set(workspace_id: UUID, policies: list[StoredPolicy]) -> None:
    request_check = evaluate_policies(workspace_id, policies, [], direction="request")
    if request_check.action == "block":
        raise UnusablePolicySetError("Change would leave required request inspection policies unusable.")
    response_check = evaluate_policies(workspace_id, policies, [], direction="response")
    if response_check.action == "block":
        raise UnusablePolicySetError("Change would leave required response inspection policies unusable.")


def create_workspace_policy(session: Session, workspace_id: UUID, config: PolicyConfig) -> StoredPolicy:
    config = PolicyConfig.model_validate(config)
    duplicate = session.scalar(
        select(Policy.id).where(Policy.workspace_id == workspace_id, Policy.name == config.name)
    )
    if duplicate is not None:
        raise PolicyConflictError("Policy with this name already exists.")
    try:
        with session.begin_nested():
            row = create_policy(session, workspace_id, config)
    except IntegrityError:
        raise PolicyConflictError("Policy with this name already exists.") from None
    return _read(row)


def update_workspace_policy(
    session: Session,
    workspace_id: UUID,
    policy_id: UUID,
    update: PolicyConfig | PolicyUpdate,
) -> StoredPolicy:
    rows = _lock_workspace_policies(session, workspace_id)
    target = next((row for row in rows if row.id == policy_id), None)
    if target is None:
        raise PolicyNotFoundError("Policy not found.")

    current_stored = _read(target)
    next_config = (
        PolicyConfig.model_validate(update)
        if isinstance(update, PolicyConfig)
        else merge_policy_config(current_stored.config, update)
    )

    if any(row.id != policy_id and row.name == next_config.name for row in rows):
        raise PolicyConflictError("Policy with this name already exists.")

    simulated = [
        StoredPolicy(
            id=row.id,
            workspace_id=row.workspace_id,
            created_at=row.created_at,
            config=next_config,
        )
        if row.id == policy_id
        else _read(row)
        for row in rows
    ]
    _ensure_usable_policy_set(workspace_id, simulated)

    target.name = next_config.name
    target.description = next_config.description
    target.priority = next_config.priority
    target.is_enabled = next_config.is_enabled
    target.inspect_response = next_config.inspect_response
    target.detect_credentials = next_config.credential.enabled
    target.credential_action = next_config.credential.action
    target.detect_pii = next_config.pii.enabled
    target.pii_action = next_config.pii.action
    target.detect_injection = next_config.injection.enabled
    target.injection_action = next_config.injection.action
    target.injection_threshold = next_config.injection.threshold

    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError:
        raise PolicyConflictError("Policy with this name already exists.") from None
    return _read(target)


def delete_workspace_policy(session: Session, workspace_id: UUID, policy_id: UUID) -> None:
    rows = _lock_workspace_policies(session, workspace_id)
    target = next((row for row in rows if row.id == policy_id), None)
    if target is None:
        raise PolicyNotFoundError("Policy not found.")

    remaining = [_read(row) for row in rows if row.id != policy_id]
    _ensure_usable_policy_set(workspace_id, remaining)

    session.delete(target)
    session.flush()
