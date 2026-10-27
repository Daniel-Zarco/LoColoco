import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from locoloco_api.config import Settings
from locoloco_api.main import create_app
from scripts.test_database_guard import (
    UnsafeTestDatabaseError,
    validate_test_database_url,
)
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data/catalog/furniture-catalog.json"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.getenv("LOCOLOCO_TEST_DATABASE_URL") or os.getenv("SPACEMIND_TEST_DATABASE_URL")
    if not url:
        pytest.skip("LOCOLOCO_TEST_DATABASE_URL is not configured")
    try:
        return validate_test_database_url(
            url,
            development_url=(
                os.getenv("LOCOLOCO_DATABASE_URL") or os.getenv("SPACEMIND_DATABASE_URL")
            ),
        )
    except UnsafeTestDatabaseError as exc:
        pytest.fail(str(exc))


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> str:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", test_database_url)
    command.upgrade(config, "head")
    return test_database_url


@pytest.fixture(scope="session")
def test_engine(migrated_database: str) -> Iterator[Engine]:
    engine = create_engine(migrated_database)

    yield engine

    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(test_engine: Engine) -> Iterator[None]:
    with test_engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE alternative_moves, alternatives, jobs, "
                "redistributions, plan_versions, plans, projects, "
                "furniture_instances, openings, walls, rooms, furniture_catalog "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture
def client(migrated_database: str, test_engine: Engine) -> Iterator[TestClient]:
    settings = Settings(database_url=migrated_database, catalog_path=str(CATALOG))
    app = create_app(settings=settings, database_engine=test_engine)

    with TestClient(app) as test_client:
        yield test_client
