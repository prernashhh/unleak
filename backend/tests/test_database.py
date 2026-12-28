from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    ApiKey,
    DetectionFinding,
    Policy,
    ProviderConfig,
    SecurityEvent,
    Workspace,
)
from app.db.seed import DEFAULT_POLICY_NAME, seed_default_workspace
from app.db.session import check_database_connection


def test_database_connectivity_and_schema_tables(test_engine: Engine) -> None:
    assert check_database_connection(test_engine) is True
    table_names = set(inspect(test_engine).get_table_names())
    assert {
        "workspaces",
        "api_keys",
        "provider_configs",
        "policies",
        "security_events",
        "detection_findings",
        "alembic_version",
    }.issubset(table_names)


def test_default_workspace_seed_is_idempotent(db_session: Session) -> None:
    settings = Settings(
        default_workspace_name="Local Default",
        default_workspace_slug="local-default",
    )

    first = seed_default_workspace(db_session, settings)
    second = seed_default_workspace(db_session, settings)

    assert first.workspace.id == second.workspace.id
    assert first.provider_config.id == second.provider_config.id
    assert first.default_policy.id == second.default_policy.id
    assert second.created_workspace is False
    assert second.created_provider_config is False
    assert second.created_policy is False
    assert second.default_policy.name == DEFAULT_POLICY_NAME


def test_workspace_slug_unique_and_fk_constraints(db_session: Session) -> None:
    slug = f"test-ws-{uuid.uuid4().hex[:8]}"
    db_session.add(Workspace(name="Test Workspace 1", slug=slug))
    db_session.flush()

    db_session.add(Workspace(name="Test Workspace 2", slug=slug))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    orphan_key = ApiKey(
        workspace_id=uuid.uuid4(),
        name="orphan",
        key_prefix="ul_live_orphan",
        key_hash=f"hash_{uuid.uuid4().hex}",
    )
    db_session.add(orphan_key)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_check_constraints_and_single_active_provider(db_session: Session) -> None:
    ws = Workspace(name="Constraint WS", slug=f"constraint-{uuid.uuid4().hex[:8]}")
    db_session.add(ws)
    db_session.flush()

    db_session.add(
        Policy(
            workspace_id=ws.id,
            name="bad-threshold",
            injection_threshold=1.5,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    ws = Workspace(name="Constraint WS 2", slug=f"constraint-{uuid.uuid4().hex[:8]}")
    db_session.add(ws)
    db_session.flush()

    db_session.add(
        ProviderConfig(
            workspace_id=ws.id,
            provider_type="mock",
            default_model="mock-echo-v1",
            is_active=True,
        )
    )
    db_session.flush()
    db_session.add(
        ProviderConfig(
            workspace_id=ws.id,
            provider_type="groq",
            default_model="llama-3.1-8b-instant",
            is_active=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    ws = Workspace(name="Constraint WS 3", slug=f"constraint-{uuid.uuid4().hex[:8]}")
    db_session.add(ws)
    db_session.flush()
    db_session.add(
        SecurityEvent(
            workspace_id=ws.id,
            source="gateway",
            provider_type="mock",
            model="mock-echo-v1",
            decision="bypass",
            latency_ms=10,
            status_code=200,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_metadata_event_and_finding_cascade(db_session: Session) -> None:
    ws = Workspace(name="Cascade WS", slug=f"cascade-{uuid.uuid4().hex[:8]}")
    db_session.add(ws)
    db_session.flush()

    event = SecurityEvent(
        workspace_id=ws.id,
        source="gateway",
        provider_type="mock",
        model="mock-echo-v1",
        decision="block",
        prompt_char_count=42,
        latency_ms=12,
        status_code=403,
    )
    db_session.add(event)
    db_session.flush()

    finding = DetectionFinding(
        event_id=event.id,
        workspace_id=ws.id,
        stage="request_credential",
        category="AWS_ACCESS_KEY",
        severity="critical",
        action_taken="blocked",
        match_count=1,
    )
    db_session.add(finding)
    db_session.flush()

    finding_id = finding.id
    db_session.delete(ws)
    db_session.flush()

    assert db_session.scalar(select(DetectionFinding).where(DetectionFinding.id == finding_id)) is None


@pytest.mark.parametrize("target", ["unleak", "unleak_test?dbname=unleak", "dbname=unleak application_name=x_test"])
def test_database_tests_reject_non_test_database(monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    from tests.conftest import resolve_isolated_test_database_url

    monkeypatch.setenv(
        "UNLEAK_TEST_DATABASE_URL",
        f"postgresql+psycopg://unleak:unleak@127.0.0.1:5435/{target}",
    )
    with pytest.raises(RuntimeError, match="non-test database"):
        resolve_isolated_test_database_url()
