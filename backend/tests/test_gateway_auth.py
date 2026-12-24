"""Exercise the dependency on a test-only route."""

import sys
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.auth import require_gateway_key
from app.config import Settings
from app.db.models import ApiKey, Workspace
from app.db.session import get_db_session
from app.main import create_app
from app.workspaces import cli, keys

PEPPER = "synthetic-test-only-" * 3


@pytest.fixture
def client(db_session: Session) -> TestClient:
    app = create_app(Settings(env="test", gateway_key_pepper=PEPPER))
    app.dependency_overrides[get_db_session] = lambda: db_session

    @app.get("/protected")
    def protected(identity: keys.GatewayIdentity = Depends(require_gateway_key)):
        return identity

    return TestClient(app)


def workspace(session):
    row = Workspace(name="Synthetic", slug=str(uuid4()))
    session.add(row)
    session.flush()
    return row


def test_workspace_identity_and_revocation(db_session, client, monkeypatch, caplog):
    first, second = workspace(db_session), workspace(db_session)
    monkeypatch.setattr(keys.secrets, "token_hex", lambda n: "abcd1234")
    for tenant in (first, second):
        key_id, token = keys.create_key(db_session, tenant.id, "Synthetic", PEPPER)
        row = db_session.get(ApiKey, key_id)
        assert row.key_prefix == token[:16]
        assert row.key_hash == keys.key_digest(token, PEPPER)
        assert token not in repr(vars(row))
        headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": str(first.id)}
        response = client.get("/protected", headers=headers)
        assert response.json() == {"workspace_id": str(tenant.id), "api_key_id": str(key_id)}
        assert row.last_used_at is not None
        assert token not in caplog.text

    assert not keys.revoke_key(db_session, first.id, key_id)
    assert client.get("/protected", headers=headers).status_code == 200
    assert keys.revoke_key(db_session, second.id, key_id)
    response = client.get("/protected", headers=headers)
    assert response.status_code == 401
    assert token not in response.text + caplog.text


def test_invalid_credentials(db_session, client, caplog):
    key_id, token = keys.create_key(db_session, workspace(db_session).id, "Synthetic", PEPPER)
    wrong = token[:-1] + ("A" if token[-1] != "A" else "B")
    for value in ("", "Bearer malformed", f"Basic {token}", f"Bearer {wrong}"):
        response = client.get("/protected", headers={"Authorization": value} if value else {})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.json()["error"]["code"] == "invalid_api_key"
        assert token not in response.text and wrong not in response.text
    row = db_session.get(ApiKey, key_id)
    assert row.last_used_at is None
    row.expires_at = datetime.now(UTC)
    db_session.flush()
    assert client.get("/protected", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert wrong not in caplog.text and token not in caplog.text


def test_cli_lifecycle(test_engine, test_database_url, monkeypatch, capsys, caplog):
    with Session(test_engine) as session:
        tenant = workspace(session)
        slug = tenant.slug
        session.commit()
        settings = Settings(env="test", database_url=test_database_url,
                            default_workspace_slug=slug, gateway_key_pepper=PEPPER)
        monkeypatch.setattr(cli, "get_settings", lambda: settings)
        try:
            monkeypatch.setattr(sys, "argv", ["cli", "create", "synthetic"])
            cli.main()
            output = capsys.readouterr()
            token = output.out.strip()
            key_id = UUID(output.err.removeprefix("Key ID: ").strip())
            assert keys.authenticate(session, token, PEPPER) == keys.GatewayIdentity(tenant.id, key_id)
            session.rollback()
            monkeypatch.setattr(sys, "argv", ["cli", "revoke", str(key_id)])
            cli.main()
            assert keys.authenticate(session, token, PEPPER) is None
            assert token not in output.err + caplog.text + capsys.readouterr().out
        finally:
            session.delete(tenant)
            session.commit()
