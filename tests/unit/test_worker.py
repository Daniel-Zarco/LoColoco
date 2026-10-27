import sys
import threading
import time

import pytest
from locoloco_worker import main as worker
from locoloco_worker.config import WorkerSettings
from sqlalchemy.exc import SQLAlchemyError

from locoloco_persistence import create_database_engine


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


def test_solver_subprocess_hard_timeout() -> None:
    started = time.monotonic()
    result = worker.run_solver_process(
        {},
        hard_timeout_seconds=0.2,
        status_callback=lambda: "running",
        command=[sys.executable, "-c", "import time; time.sleep(5)"],
    )

    assert result.outcome == "timeout"
    assert result.result is None
    assert time.monotonic() - started < 3


def test_solver_subprocess_cancellation_and_stop() -> None:
    cancelled = worker.run_solver_process(
        {},
        hard_timeout_seconds=5,
        status_callback=lambda: "cancelled",
        command=[sys.executable, "-c", "import time; time.sleep(5)"],
    )
    stopped = worker.run_solver_process(
        {},
        hard_timeout_seconds=5,
        status_callback=lambda: "stopping",
        command=[sys.executable, "-c", "import time; time.sleep(5)"],
    )

    assert cancelled.outcome == "cancelled"
    assert stopped.outcome == "stopped"


def test_worker_accepts_legacy_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOCOLOCO_WORKER_POLL_SECONDS", raising=False)
    monkeypatch.delenv("LOCOLOCO_DATABASE_URL", raising=False)
    monkeypatch.delenv("LOCOLOCO_CATALOG_PATH", raising=False)
    monkeypatch.setenv("SPACEMIND_WORKER_POLL_SECONDS", "9")
    monkeypatch.setenv(
        "SPACEMIND_DATABASE_URL", "postgresql+psycopg://legacy:legacy@localhost/legacy"
    )
    monkeypatch.setenv("SPACEMIND_CATALOG_PATH", "legacy/catalog.json")

    settings = WorkerSettings.from_env()

    assert settings.poll_seconds == 9
    assert "legacy" in settings.database_url
    assert settings.catalog_path == "legacy/catalog.json"


def test_main_builds_engine_and_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCOLOCO_DATABASE_URL", "postgresql+psycopg://user:pass@db:5432/db")
    monkeypatch.setenv("LOCOLOCO_WORKER_POLL_SECONDS", "1")
    monkeypatch.setattr(worker, "create_database_engine", lambda _: object())
    monkeypatch.setattr(worker, "run_worker", lambda *_, **__: 0)
    monkeypatch.setattr(worker.signal, "signal", lambda *_, **__: None)

    assert worker.main() == 0
