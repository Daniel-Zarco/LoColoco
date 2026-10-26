import pytest
from scripts.test_database_guard import (
    UnsafeTestDatabaseError,
    validate_test_database_url,
)

SAFE = "postgresql+psycopg://user:pass@127.0.0.1:5432/spacemind_test"


def test_safe_test_database_is_accepted() -> None:
    assert validate_test_database_url(SAFE) == SAFE


def test_missing_test_database_is_rejected() -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(None)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://user:pass@127.0.0.1:5432/spacemind",
        "postgresql+psycopg://user:pass@127.0.0.1:5432/postgres",
        "postgresql+psycopg://user:pass@127.0.0.1:5432/spacemind_prod",
        "postgresql+psycopg://user:pass@127.0.0.1:5432/production",
        "postgresql+psycopg://user:pass@db.example.com:5432/spacemind_test",
        "sqlite+pysqlite:///:memory:",
        "not-a-url",
    ],
)
def test_unsafe_test_database_is_rejected(url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(url)


def test_test_database_equal_to_development_is_rejected() -> None:
    development = "postgresql+psycopg://user:pass@127.0.0.1:5432/spacemind_test"

    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(SAFE, development_url=development)


def test_different_development_database_is_allowed() -> None:
    development = "postgresql+psycopg://user:pass@127.0.0.1:5432/spacemind"

    assert validate_test_database_url(SAFE, development_url=development) == SAFE


def test_invalid_development_url_aborts() -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(SAFE, development_url="not-a-url")
