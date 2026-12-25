"""The development port accepts one Docker gateway peer, never its subnet."""

import sys
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api import auth
from app.config import Settings
from app.db.models import Workspace
from app.db.session import get_db_session
from app.main import create_app

PEER = "172.21.0.1"
GATEWAY = int.from_bytes(bytes([172, 21, 0, 1]), sys.byteorder)
ROUTE = f"eth0 00000000 {GATEWAY:08X} 0003 0 0 0 00000000 0 0 0\n"
BASE = "http://127.0.0.1:8000"
ORIGIN = "http://localhost:5173"
PATH = "/api/v1/overview"


@pytest.fixture
def bridge(monkeypatch):
    path = Mock()
    path.return_value.is_file.return_value = True
    path.return_value.read_text.return_value = "Iface Destination Gateway Flags\n" + ROUTE
    monkeypatch.setattr(auth, "Path", path)
    return path.return_value


def settings(**changes):
    return Settings(
        env="development", console_local_only=True, console_docker_bridge=True,
        cors_origins=[ORIGIN], default_workspace_slug=uuid4().hex,
    ).model_copy(update=changes)


@pytest.mark.parametrize("changes", [
    {"console_docker_bridge": False}, {"env": "production"},
    {"env": "test"}, {"console_local_only": False},
])
def test_bridge_requires_explicit_local_development(bridge, changes):
    assert auth.docker_console_peer(settings(**changes)) is None


def test_not_in_docker_or_route_unreadable(bridge):
    bridge.is_file.return_value = False
    assert auth.docker_console_peer(settings()) is None
    bridge.is_file.return_value = True
    bridge.read_text.side_effect = OSError
    assert auth.docker_console_peer(settings()) is None


@pytest.mark.parametrize("routes", [
    "", "bad", ROUTE * 2, ROUTE.replace("0003", "0001"),
    ROUTE.replace(f"{GATEWAY:08X}", "08080808"), ROUTE.replace(f"{GATEWAY:08X}", "00000000"),
])
def test_invalid_or_ambiguous_route_fails_closed(bridge, routes):
    bridge.read_text.return_value = "header\n" + routes
    assert auth.docker_console_peer(settings()) is None


def test_exact_peer_retains_console_guards_and_workspace_scope(bridge, db_session):
    config = settings()
    db_session.add(Workspace(name="Local", slug=config.default_workspace_slug))
    db_session.flush()
    app = create_app(config)
    app.dependency_overrides[get_db_session] = lambda: db_session

    def client(host):
        return TestClient(app, base_url=BASE, client=(host, 51234))

    local = client(PEER)
    assert local.get(PATH, headers={"Origin": ORIGIN}).status_code == 200
    assert local.get(PATH).status_code == 200
    assert client("127.0.0.1").get(PATH).status_code == 200
    for host in ("172.21.0.2", "192.168.1.1", "10.0.0.1", "203.0.113.10"):
        assert client(host).get(PATH, headers={"Origin": ORIGIN}).status_code == 403
    for headers in (
        {"Origin": "null"}, {"Origin": "https://untrusted.invalid"}, {"Host": "other.invalid"},
        {"Authorization": "Bearer synthetic"}, {"X-Forwarded-For": PEER},
        {"Forwarded": "for=127.0.0.1"}, {"X-Forwarded-Proto": "https"}, {"X-Real-IP": PEER},
    ):
        assert local.get(PATH, headers=headers).status_code == 403
    assert local.get("/api/v1/requests", params={"workspace_id": str(uuid4())}).status_code == 422
    assert local.post("/v1/chat/completions", json={}).status_code == 401
