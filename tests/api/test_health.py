from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr("locoloco_api.main.check_database", lambda _: None)
    app = create_app(settings=Settings(database_url="sqlite+pysqlite:///:memory:"))
    with TestClient(app) as test_client:
        yield test_client


def test_legacy_spacemind_environment_is_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOCOLOCO_CORS_ORIGINS", raising=False)
    monkeypatch.setenv("SPACEMIND_CORS_ORIGINS", "http://legacy.local")

    assert Settings().cors_origins == "http://legacy.local"


@pytest.mark.parametrize("path", ["/health", "/health/live"])
def test_health_returns_ok(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "0.1.0"


@pytest.mark.parametrize("path", ["/ready", "/health/ready"])
def test_ready_returns_ok_when_database_responds(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


def test_ready_returns_503_when_database_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: object) -> None:
        raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr("locoloco_api.main.check_database", fail)
    app = create_app(settings=Settings(database_url="sqlite+pysqlite:///:memory:"))

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"database": "error"}}
