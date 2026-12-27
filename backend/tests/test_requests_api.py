"""Local console integration against the isolated PostgreSQL audit tables."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.audit.schemas import AuditFindingRecord, SecurityEventRecord
from app.audit.service import record_security_event
from app.config import Settings
from app.db.models import DetectionFinding, SecurityEvent, Workspace
from app.db.session import get_db_session
from app.main import create_app

OVERVIEW = "/api/v1/overview"
REQUESTS = "/api/v1/requests"


@pytest.fixture
def console(db_session):
    local, other = [Workspace(name=name, slug=uuid4().hex) for name in ("Local", "Other")]
    db_session.add_all([local, other])
    db_session.flush()
    app = create_app(Settings(env="test", default_workspace_slug=local.slug))
    app.dependency_overrides[get_db_session] = lambda: db_session
    return TestClient(app), local.id, other.id


def record(session, workspace_id, decision="allow", latency=10, **kwargs):
    return record_security_event(session, SecurityEventRecord(
        workspace_id=workspace_id, request_id=uuid4(), decision=decision,
        model="mock-echo-v1", latency_ms=latency, status_code=200, **kwargs,
    ))


def test_overview_only_counts_local_terminal_events(console, db_session):
    client, local, other = console
    record(db_session, other, "block", 500)
    assert client.get(OVERVIEW).json() == {
        "total_requests": 0, "redacted_requests": 0, "blocked_requests": 0,
        "completed_requests": 0, "incomplete_requests": 0, "failed_requests": 0,
        "average_latency_ms": None, "allowed_requests": 0, "groq_replies": 0,
    }
    for index, decision in enumerate(("allow", "redact", "block", "error")):
        record(db_session, local, decision, index)
    record(db_session, local, "error", 900, failure_reason="audit_incomplete")
    record(db_session, other, "error", 900, failure_reason="audit_incomplete")
    record(db_session, local, "error", 900, source="playground")
    assert client.get(OVERVIEW).json() == {
        "total_requests": 4, "redacted_requests": 1, "blocked_requests": 1,
        "completed_requests": 2, "incomplete_requests": 1, "failed_requests": 1,
        "average_latency_ms": 1.5, "allowed_requests": 1, "groq_replies": 0,
    }


def test_filtered_pagination_is_stable_and_workspace_scoped(console, db_session):
    client, local, other = console
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(days=1)
    ids = [record(db_session, local, "block", source="playground") for _ in range(3)]
    for index, key in enumerate(ids):
        db_session.get(SecurityEvent, key).created_at = start if index < 2 else end
    for workspace, decision, source in (
        (other, "block", "playground"), (local, "allow", "playground"), (local, "block", "gateway"),
    ):
        key = record(db_session, workspace, decision, source=source)
        db_session.get(SecurityEvent, key).created_at = start
    db_session.flush()
    assert client.get(REQUESTS).json()["total"] == 5
    params = dict(page_size=1, decision="block", source="playground", start=start, end=end)
    for page, expected in enumerate(sorted(ids[:2], reverse=True), 1):
        body = client.get(REQUESTS, params=dict(params, page=page)).json()
        assert body["total"] == 2
        assert body["workspace_name"] == "Local"
        assert body["items"][0]["request_number"] == ids.index(expected) + 1
        assert [item["request_id"] for item in body["items"]] == [str(expected)]
    assert client.get(REQUESTS, params=dict(params, page=3)).json()["items"] == []


def test_numbers_survive_finalization_and_deletion(console, db_session):
    client, local, other = console
    foreign = record(db_session, other)
    key = record(db_session, local, "error", failure_reason="audit_incomplete")
    assert db_session.get(SecurityEvent, foreign).request_number == 1
    assert client.get(f"{REQUESTS}/{key}").json()["request_number"] == 1
    record_security_event(db_session, SecurityEventRecord(
        workspace_id=local, request_id=key, decision="allow", model="mock-echo-v1",
        latency_ms=11, status_code=200,
    ), finalize=True)
    assert client.get(f"{REQUESTS}/{key}").json()["request_number"] == 1
    second = record(db_session, local, source="playground")
    assert db_session.get(SecurityEvent, second).request_number == 2
    db_session.delete(db_session.get(SecurityEvent, second))
    db_session.flush()
    third = record(db_session, local)
    assert client.get(f"{REQUESTS}/{third}").json()["request_number"] == 3


def test_concurrent_inserts_allocate_independent_workspace_numbers(test_engine):
    ids = [uuid4(), uuid4()]
    with Session(test_engine) as session, session.begin():
        session.add_all(Workspace(id=key, name="Synthetic", slug=key.hex) for key in ids)
    gate = Barrier(6, timeout=15)

    def insert(workspace):
        with Session(test_engine) as session, session.begin():
            gate.wait()
            key = record(session, workspace)
            return session.get(SecurityEvent, key).request_number

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            numbers = list(pool.map(insert, ids * 3))
        assert sorted(numbers[::2]) == sorted(numbers[1::2]) == [1, 2, 3]
    finally:
        with Session(test_engine) as session, session.begin():
            session.execute(delete(Workspace).where(Workspace.id.in_(ids)))


def test_inspector_projects_only_local_metadata(console, db_session):
    client, local, other = console
    foreign = record(db_session, other)
    missing = client.get(f"{REQUESTS}/{uuid4()}")
    denied = client.get(f"{REQUESTS}/{foreign}")
    assert denied.status_code == missing.status_code == 404
    assert denied.json() == missing.json()
    policy = uuid4()
    finding = AuditFindingRecord(
        stage="request_pii", category="EMAIL_ADDRESS", severity="medium",
        action_taken="redacted", confidence=0.9, match_count=2,
    )
    key = record(
        db_session, local, "redact", matched_policy_ids=(policy,), findings=(finding,),
        reason_codes=("pii_redact", "synthetic-marker"),
        stage_timings={"stages": {
            "validation": {"status": "ok", "duration_ms": 2, "extra": "synthetic-marker"},
            "provider": {"status": "synthetic-marker", "duration_ms": 3},
            "synthetic-marker": {"status": "ok", "duration_ms": 1},
        }},
    )
    db_session.add(DetectionFinding(event_id=key, workspace_id=other, **finding.model_dump()))
    db_session.flush()
    body = client.get(f"{REQUESTS}/{key}").json()
    assert body["findings"] == [finding.model_dump()]
    assert body["matched_policy_ids"] == [str(policy)]
    assert body["reason_codes"] == ["pii_redact"]
    assert body["stage_timings"] == {"validation": {"status": "ok", "duration_ms": 2}}
    for path in (REQUESTS, f"{REQUESTS}/{key}", f"/api/v1/events/{key}"):
        response = client.get(path)
        assert response.status_code == 200
        for excluded in ("synthetic-marker", "workspace_id", "api_key_id", str(other)):
            assert excluded not in response.text


def test_category_filter_scopes_findings_before_pagination(console, db_session):
    client, local, other = console
    finding = AuditFindingRecord(
        stage="request_pii", category="PERSON", severity="medium", action_taken="redacted",
    )
    pair = (finding, finding.model_copy(update={"stage": "response_inspection"}))
    first = record(db_session, local, "redact", findings=pair)
    record(db_session, local, "redact", findings=pair)
    record(db_session, other, "redact", findings=pair)
    record(db_session, local, "redact", source="playground", findings=pair)
    unmatched = record(db_session, local, "redact")
    db_session.add(DetectionFinding(event_id=unmatched, workspace_id=other, **finding.model_dump()))
    db_session.flush()
    page = client.get(REQUESTS, params=dict(
        category="PERSON", decision="redact", source="gateway", page=2, page_size=1,
    )).json()
    assert page["total"] == 2
    assert [row["request_id"] for row in page["items"]] == [str(first)]


def test_incomplete_and_failed_are_distinct(console, db_session):
    client, local, _ = console
    for decision, code in (("incomplete", "audit_incomplete"), ("error", "inspection_failed")):
        record(db_session, local, "error", failure_reason=code)
    for decision, code in (("incomplete", "audit_incomplete"), ("error", "inspection_failed")):
        page = client.get(REQUESTS, params={"decision": decision}).json()
        assert page["total"] == 1
        row, = page["items"]
        detail = client.get(f"{REQUESTS}/{row['request_id']}").json()
        assert row["incomplete"] == detail["incomplete"] == (decision == "incomplete")
        assert detail["reason_codes"] == [code]


@pytest.mark.parametrize("params", [
    {"page": 0}, {"page_size": 101}, {"decision": "synthetic-marker"}, {"category": "synthetic-marker"},
    {"source": "synthetic-marker"}, {"workspace_id": "synthetic-marker"},
    {"start": "2026-01-01T00:00:00"}, {"start": "2026-01-02T00:00Z", "end": "2026-01-01T00:00Z"},
])
def test_invalid_filters_are_sanitized(console, params):
    client, _, _ = console
    response = client.get(REQUESTS, params=params)
    assert response.status_code == 422
    assert "synthetic-marker" not in response.text


@pytest.mark.parametrize("path", [OVERVIEW, REQUESTS, f"{REQUESTS}/{uuid4()}", "/api/v1/events"])
def test_local_console_only(console, path):
    client, _, _ = console
    remote = TestClient(client.app, client=("203.0.113.1", 1234))
    assert remote.get(path).status_code == 403
    assert client.get(path, headers={"Authorization": "Bearer synthetic"}).status_code == 403
    assert client.get(path, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
