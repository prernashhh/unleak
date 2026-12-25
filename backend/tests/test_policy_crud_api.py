"""Phase 5D.1 integration tests for workspace-scoped Policy CRUD API and local-only guards."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from app.config import Settings
from app.db.models import ProviderConfig, Workspace
from app.db.seed import seed_default_workspace
from app.db.session import get_db_session
from app.detection import injection
from app.gateway.schemas import AssistantMessage, ChatChoice
from app.main import create_app
from app.policies.configuration import create_policy, get_policy
from app.policies.schemas import PolicyConfig, StoredPolicy
from app.providers.mock import MockProvider
from app.workspaces.keys import create_key

POLICIES_PATH = "/api/v1/policies"
CHAT_PATH = "/v1/chat/completions"
PEPPER = "synthetic-only-" * 3
MODEL = "mock-echo-v1"


@pytest.fixture
def seeded_env(db_session, monkeypatch):
    slug = f"local-{uuid4().hex[:8]}"
    settings = Settings(
        env="test",
        default_workspace_slug=slug,
        default_model=MODEL,
        gateway_key_pepper=PEPPER,
    )
    seeded = seed_default_workspace(db_session, settings)
    _, gateway_token = create_key(db_session, seeded.workspace.id, "gateway-key", PEPPER)

    app = create_app(settings)
    app.dependency_overrides[get_db_session] = lambda: db_session
    monkeypatch.setattr(injection, "load_horizon", lambda: lambda text: (2.0, 0.0))

    with TestClient(app) as client:
        yield client, db_session, seeded, gateway_token, settings


def test_policy_crud_lifecycle_and_deterministic_ordering(seeded_env):
    client, db_session, seeded, _, _ = seeded_env

    # Initial list contains seeded default-baseline
    initial = client.get(POLICIES_PATH)
    assert initial.status_code == 200
    items = TypeAdapter(list[StoredPolicy]).validate_json(initial.text)
    assert len(items) == 1
    baseline = items[0]
    assert baseline.workspace_id == seeded.workspace.id
    assert baseline.config == PolicyConfig(
        name="default-baseline",
        description=baseline.config.description,
    )

    # Create higher-priority enabled policy and disabled policy
    create_high = client.post(
        POLICIES_PATH,
        json={
            "name": "  strict-edge  ",
            "description": "Higher priority rule",
            "priority": 10,
            "pii": {"action": "block"},
            "injection": {"threshold": 0.75},
        },
    )
    assert create_high.status_code == 201
    high = StoredPolicy.model_validate_json(create_high.text)
    assert high.config.name == "strict-edge"
    assert high.config.priority == 10
    assert high.config.credential.action == "block"
    assert high.config.pii.action == "block"
    assert high.config.injection.threshold == 0.75

    create_disabled = client.post(
        POLICIES_PATH,
        json={"name": "draft-disabled", "priority": 1, "is_enabled": False},
    )
    assert create_disabled.status_code == 201
    draft = StoredPolicy.model_validate_json(create_disabled.text)

    # Deterministic order: priority ASC (draft=1, high=10, baseline=100)
    listed = client.get(POLICIES_PATH)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [str(draft.id), str(high.id), str(baseline.id)]

    # enabled_only filters out draft
    enabled = client.get(f"{POLICIES_PATH}?enabled_only=true")
    assert enabled.status_code == 200
    assert [item["id"] for item in enabled.json()] == [str(high.id), str(baseline.id)]

    # Retrieve single policy
    fetched = client.get(f"{POLICIES_PATH}/{high.id}")
    assert fetched.status_code == 200
    assert StoredPolicy.model_validate_json(fetched.text) == high

    # Partial PATCH preserves untouched rule fields
    patched = client.patch(
        f"{POLICIES_PATH}/{high.id}",
        json={"description": None, "injection": {"threshold": 0.85}},
    )
    assert patched.status_code == 200
    patched_obj = StoredPolicy.model_validate_json(patched.text)
    assert patched_obj.config.description is None
    assert patched_obj.config.injection.threshold == 0.85
    assert patched_obj.config.pii.action == "block"

    # Full PUT replacement
    replaced = client.put(
        f"{POLICIES_PATH}/{high.id}",
        json={
            "name": "strict-edge-v2",
            "priority": 25,
            "is_enabled": True,
            "inspect_response": True,
            "credential": {"enabled": True, "action": "redact"},
            "pii": {"enabled": True, "action": "allow"},
            "injection": {"enabled": False, "action": "allow", "threshold": 0.5},
        },
    )
    assert replaced.status_code == 200
    replaced_obj = StoredPolicy.model_validate_json(replaced.text)
    assert replaced_obj.config.name == "strict-edge-v2"
    assert replaced_obj.config.priority == 25
    assert replaced_obj.config.credential.action == "redact"
    assert replaced_obj.config.injection.enabled is False

    # Duplicate name on POST and PUT returns 409
    dup_post = client.post(POLICIES_PATH, json={"name": "default-baseline"})
    assert dup_post.status_code == 409
    dup_put = client.put(f"{POLICIES_PATH}/{high.id}", json={"name": "default-baseline"})
    assert dup_put.status_code == 409

    # Delete non-sole policies succeeds
    assert client.delete(f"{POLICIES_PATH}/{draft.id}").status_code == 204
    assert client.delete(f"{POLICIES_PATH}/{high.id}").status_code == 204
    assert client.get(f"{POLICIES_PATH}/{high.id}").status_code == 404
    assert client.delete(f"{POLICIES_PATH}/{high.id}").status_code == 404

    # Tie-breaker ordering: priority -> created_at -> id
    p1 = StoredPolicy.model_validate_json(client.post(POLICIES_PATH, json={"name": "tie-a", "priority": 5}).text)
    p2 = StoredPolicy.model_validate_json(client.post(POLICIES_PATH, json={"name": "tie-b", "priority": 5}).text)
    row_a = get_policy(db_session, seeded.workspace.id, p1.id)
    assert row_a is not None
    from app.db.models import Policy
    orm_a = db_session.get(Policy, p1.id)
    orm_b = db_session.get(Policy, p2.id)
    assert orm_a is not None and orm_b is not None
    base_time = datetime.now(UTC)
    orm_a.created_at = base_time + timedelta(seconds=10)
    orm_b.created_at = base_time
    db_session.flush()
    tie_list = client.get(POLICIES_PATH).json()
    assert [item["id"] for item in tie_list[:2]] == [str(p2.id), str(p1.id)]


@pytest.mark.parametrize("payload", [
    {"name": "   "},
    {"name": "ok", "priority": "10"},
    {"name": "ok", "priority": -1},
    {"name": "ok", "is_enabled": 1},
    {"name": "ok", "injection": {"threshold": 1.2}},
    {"name": "ok", "pii": {"action": "drop"}},
    {"name": "ok", "custom_patterns": []},
    {"name": "ok", "workspace_id": str(uuid4())},
    {
        "name": "empty-enabled",
        "is_enabled": True,
        "credential": {"enabled": False},
        "pii": {"enabled": False},
        "injection": {"enabled": False},
    },
])
def test_policy_validation_rejects_invalid_inputs(seeded_env, payload):
    client, _, _, _, _ = seeded_env
    resp = client.post(POLICIES_PATH, json=payload)
    assert resp.status_code == 422


@pytest.mark.parametrize("headers", [
    {"Origin": "null"},
    {"Origin": ""},
    {"Origin": "http://localhost:5173.invalid"},
    {"Origin": "http://localhost:5173/"},
    {"Origin": "http://localhost:5174"},
    {"Host": "localhost.invalid:8000"},
    {"Host": "127.0.0.1:8001"},
    {"Host": "localhost:8000@untrusted.invalid"},
    {"Sec-Fetch-Site": "cross-site"},
    [("Origin", "http://localhost:5173"), ("Origin", "null")],
    [("Host", "localhost:8000"), ("Host", "untrusted.invalid")],
])
def test_console_boundary_precedes_body_parsing(seeded_env, headers):
    client, *_ = seeded_env
    for path in (POLICIES_PATH, "/api/v1/playground/inspect"):
        response = client.post(path, headers=headers, content=b"{")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "untrusted_console_request"
    for path in ("/api/v1/overview", "/api/v1/requests", "/api/v1/events"):
        assert client.get(path, headers=headers).status_code == 403


def test_console_frontend_preflight_and_cli(seeded_env):
    client, *_ = seeded_env
    headers = {"Host": "127.0.0.1:8000", "Origin": "http://localhost:5173"}
    preflight = {**headers, "Access-Control-Request-Method": "POST"}
    assert client.options(POLICIES_PATH, headers=preflight).status_code == 200
    assert client.options(POLICIES_PATH, headers={**preflight, "Origin": "null"}).status_code == 403
    response = client.get(POLICIES_PATH, headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == headers["Origin"]
    for host in ("localhost:8000", "127.0.0.1:8000", "[::1]:8000"):
        assert client.get(POLICIES_PATH, headers={"Host": host}).status_code == 200


def test_console_rejects_nonlocal_origins_even_if_cors_allows_them(db_session):
    settings = Settings(env="test", cors_origins=["*", "null", "https://untrusted.invalid"])
    app = create_app(settings)
    app.dependency_overrides[get_db_session] = lambda: pytest.fail("unexpected database access")
    client = TestClient(app)
    for origin in settings.cors_origins:
        assert client.get(POLICIES_PATH, headers={"Origin": origin}).status_code == 403


def test_policy_errors_suppress_input_and_exception_text(seeded_env, monkeypatch):
    from app.policies.configuration import PolicyConflictError

    client, _, seeded, _, _ = seeded_env
    marker = "private-fixture@example.org"
    path = f"{POLICIES_PATH}/{seeded.default_policy.id}"
    responses = [
        client.post(POLICIES_PATH, json={marker: marker}),
        client.put(path, json={"name": marker, "pii": {"action": marker}}),
        client.patch(path, json={"name": marker, "priority": None}),
        client.get(POLICIES_PATH, params={"enabled_only": marker}),
        client.get(f"{POLICIES_PATH}/{marker}"),
        client.post(POLICIES_PATH, content="{", headers={"Content-Type": "application/json"}),
    ]
    for response in responses:
        assert response.status_code == 422
        assert response.json() == {"error": {
            "type": "invalid_request_error", "code": "invalid_parameters",
            "message": "Invalid request parameters.", "param": None,
        }}

    def conflict(*args):
        raise PolicyConflictError(marker)

    monkeypatch.setattr("app.api.policies.create_workspace_policy", conflict)
    response = client.post(POLICIES_PATH, json={"name": "synthetic"})
    assert response.status_code == 409 and marker not in response.text


def test_prevents_leaving_required_inspection_policies_unusable(seeded_env, monkeypatch):
    client, _, seeded, gateway_token, _ = seeded_env
    baseline_id = seeded.default_policy.id

    # Cannot delete the sole enabled policy
    delete_last = client.delete(f"{POLICIES_PATH}/{baseline_id}")
    assert delete_last.status_code == 409

    # Cannot disable the sole enabled policy
    disable_last = client.patch(f"{POLICIES_PATH}/{baseline_id}", json={"is_enabled": False})
    assert disable_last.status_code == 409

    # Cannot disable response inspection on the sole response-inspecting policy
    no_resp_inspect = client.patch(f"{POLICIES_PATH}/{baseline_id}", json={"inspect_response": False})
    assert no_resp_inspect.status_code == 409

    # Cannot disable both credential and pii on the sole response-inspecting policy
    no_resp_rules = client.put(
        f"{POLICIES_PATH}/{baseline_id}",
        json={
            "name": "default-baseline",
            "credential": {"enabled": False},
            "pii": {"enabled": False},
            "injection": {"enabled": True, "action": "block"},
        },
    )
    assert no_resp_rules.status_code == 409

    # Gateway remains usable and enforces policy changes made through CRUD
    backup = client.post(
        POLICIES_PATH,
        json={"name": "backup-block-pii", "priority": 50, "pii": {"action": "block"}},
    )
    assert backup.status_code == 201
    backup_id = backup.json()["id"]

    # Now disabling baseline is allowed because backup covers request + response inspection
    assert client.patch(f"{POLICIES_PATH}/{baseline_id}", json={"is_enabled": False}).status_code == 200

    # Gateway enforces the active backup policy (blocks PII with 403)
    call = AsyncMock(return_value=ChatChoice(index=0, message=AssistantMessage(content="OK"), finish_reason="stop"))
    monkeypatch.setattr(MockProvider, "complete", call)
    chat_resp = client.post(
        CHAT_PATH,
        json={"model": MODEL, "messages": [{"role": "user", "content": "Email synthetic@example.org"}]},
        headers={"Authorization": f"Bearer {gateway_token}"},
    )
    assert chat_resp.status_code == 403
    call.assert_not_awaited()

    # Cannot delete backup while baseline is disabled
    assert client.delete(f"{POLICIES_PATH}/{backup_id}").status_code == 409


def test_local_only_and_gateway_key_authorization_guards(seeded_env):
    client, db_session, seeded, gateway_token, settings = seeded_env
    baseline_id = seeded.default_policy.id

    # Ordinary gateway API keys must never grant console management access
    auth_headers = {"Authorization": f"Bearer {gateway_token}"}
    for method, path, body in (
        ("GET", POLICIES_PATH, None),
        ("POST", POLICIES_PATH, {"name": "via-gateway-key"}),
        ("GET", f"{POLICIES_PATH}/{baseline_id}", None),
        ("PUT", f"{POLICIES_PATH}/{baseline_id}", {"name": "default-baseline"}),
        ("PATCH", f"{POLICIES_PATH}/{baseline_id}", {"priority": 10}),
        ("DELETE", f"{POLICIES_PATH}/{baseline_id}", None),
    ):
        resp = client.request(method, path, json=body, headers=auth_headers)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "console_auth_rejected"

    # Proxy-forwarded headers rejected
    for header in (
        {"X-Forwarded-For": "127.0.0.1"},
        {"Forwarded": "for=127.0.0.1"},
        {"X-Real-IP": "127.0.0.1"},
        {"X-Forwarded-Host": "localhost"},
    ):
        resp = client.get(POLICIES_PATH, headers=header)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "local_console_only"

    # Non-loopback remote client rejected
    remote_client = TestClient(client.app, client=("203.0.113.10", 51234))
    remote_resp = remote_client.get(POLICIES_PATH)
    assert remote_resp.status_code == 403
    assert remote_resp.json()["error"]["code"] == "local_console_only"

    # Non-local deployment setting without console auth fails closed (503)
    non_local_settings = settings.model_copy(update={"console_local_only": False})
    non_local_app = create_app(non_local_settings)
    non_local_app.dependency_overrides[get_db_session] = lambda: db_session
    with TestClient(non_local_app) as non_local_client:
        resp = non_local_client.get(POLICIES_PATH)
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "console_auth_required"


def test_workspace_isolation_across_crud_endpoints(seeded_env):
    client, db_session, seeded, _, _ = seeded_env

    # Create a second isolated workspace with its own policy sharing the same name
    other_ws = Workspace(name="Other Workspace", slug=f"other-{uuid4().hex[:8]}")
    db_session.add(other_ws)
    db_session.flush()
    db_session.add(ProviderConfig(
        workspace_id=other_ws.id, provider_type="mock", default_model=MODEL, is_active=True
    ))
    other_policy = create_policy(db_session, other_ws.id, PolicyConfig(name="isolated-rule", priority=5))

    # Local console lists only seeded workspace policies
    listed = client.get(POLICIES_PATH)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [str(seeded.default_policy.id)]

    # Cross-workspace read/update/delete all return 404 and leave other_ws untouched
    assert client.get(f"{POLICIES_PATH}/{other_policy.id}").status_code == 404
    assert client.put(f"{POLICIES_PATH}/{other_policy.id}", json={"name": "tampered"}).status_code == 404
    assert client.patch(f"{POLICIES_PATH}/{other_policy.id}", json={"priority": 99}).status_code == 404
    assert client.delete(f"{POLICIES_PATH}/{other_policy.id}").status_code == 404

    still_there = get_policy(db_session, other_ws.id, other_policy.id)
    assert still_there is not None
    assert still_there.config.name == "isolated-rule"
    assert still_there.config.priority == 5

    # Local workspace can create a policy with the same name as other_ws
    same_name = client.post(POLICIES_PATH, json={"name": "isolated-rule"})
    assert same_name.status_code == 201
    assert same_name.json()["workspace_id"] == str(seeded.workspace.id)
