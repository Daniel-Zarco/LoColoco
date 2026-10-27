import os

import pytest
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from sqlalchemy import text

from locoloco_persistence import create_database_engine

pytestmark = pytest.mark.integration


def database_url() -> str:
    url = os.getenv("LOCOLOCO_TEST_DATABASE_URL") or os.getenv("SPACEMIND_TEST_DATABASE_URL")
    if not url:
        pytest.skip("LOCOLOCO_TEST_DATABASE_URL is not configured")
    return url


def test_postgres_select_one() -> None:
    engine = create_database_engine(database_url())

    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


def test_ready_endpoint_with_postgres() -> None:
    settings = Settings(database_url=database_url())
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["checks"]["database"] == "ok"
