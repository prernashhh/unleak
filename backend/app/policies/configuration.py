"""Workspace-scoped policy configuration. The caller owns the transaction."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Policy
from app.policies.schemas import CredentialRule, InjectionRule, PIIRule, PolicyConfig, StoredPolicy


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
