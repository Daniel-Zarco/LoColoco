import threading

import pytest
from spacemind_worker import main as worker
from sqlalchemy.exc import SQLAlchemyError

from spacemind_persistence import create_database_engine


@pytest.fixture
def engine() -> object:
    return create_database_engine("sqlite+pysqlite:///:memory:")


def test_wait_for_database_retries_until_success(
    monkeypatch: pytest.MonkeyPatch, engine: object
) -> None:
    attempts = {"count": 0}

    def flaky_check(_: object) -> None:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise SQLAlchemyError("not ready")

    monkeypatch.setattr(worker, "check_database", flaky_check)
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)

    assert worker.wait_for_database(engine) is True
    assert attempts["count"] == 3


def test_wait_for_database_returns_false_after_attempts(
    monkeypatch: pytest.MonkeyPatch, engine: object
) -> None:
    def always_fail(_: object) -> None:
        raise SQLAlchemyError("down")

    monkeypatch.setattr(worker, "check_database", always_fail)
    monkeypatch.setattr(worker.time, "sleep", lambda _: None)

    assert worker.wait_for_database(engine, attempts=3) is False


def test_run_worker_returns_error_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, engine: object
) -> None:
    monkeypatch.setattr(worker, "wait_for_database", lambda _: False)

    assert worker.run_worker(engine, poll_seconds=1) == 1


def test_run_worker_exits_when_stop_event_is_set(
    monkeypatch: pytest.MonkeyPatch, engine: object
) -> None:
    monkeypatch.setattr(worker, "wait_for_database", lambda _: True)
    stop_event = threading.Event()
    stop_event.set()

    assert worker.run_worker(engine, poll_seconds=1, stop_event=stop_event) == 0


def test_main_builds_engine_and_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPACEMIND_DATABASE_URL", "postgresql+psycopg://user:pass@db:5432/db")
    monkeypatch.setenv("SPACEMIND_WORKER_POLL_SECONDS", "1")
    monkeypatch.setattr(worker, "create_database_engine", lambda _: object())
    monkeypatch.setattr(worker, "run_worker", lambda *_, **__: 0)
    monkeypatch.setattr(worker.signal, "signal", lambda *_, **__: None)

    assert worker.main() == 0
