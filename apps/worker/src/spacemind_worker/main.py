import logging
import os
import signal
import threading
import time

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from spacemind_persistence import check_database, create_database_engine
from spacemind_solver import __version__ as solver_version

logger = logging.getLogger("spacemind.worker")

DEFAULT_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
DEFAULT_POLL_SECONDS = 5
STARTUP_ATTEMPTS = 5
STARTUP_RETRY_SECONDS = 2


def wait_for_database(
    engine: Engine,
    attempts: int = STARTUP_ATTEMPTS,
    retry_seconds: int = STARTUP_RETRY_SECONDS,
) -> bool:
    for attempt in range(1, attempts + 1):
        try:
            check_database(engine)
        except SQLAlchemyError:
            if attempt == attempts:
                logger.exception("Database is unavailable; worker cannot start")
                return False
            logger.warning("Database not ready (attempt %s/%s)", attempt, attempts)
            time.sleep(retry_seconds)
            continue
        return True
    return False


def run_worker(
    engine: Engine,
    poll_seconds: int,
    stop_event: threading.Event | None = None,
) -> int:
    stop = stop_event or threading.Event()

    if not wait_for_database(engine):
        return 1

    logger.info("SpaceMind worker P0 ready (solver=%s); no jobs are processed yet", solver_version)
    while not stop.wait(poll_seconds):
        logger.debug("Worker idle")
    logger.info("SpaceMind worker stopped")
    return 0


def main() -> int:
    logging.basicConfig(
        level=os.getenv("SPACEMIND_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    database_url = os.getenv("SPACEMIND_DATABASE_URL", DEFAULT_DATABASE_URL)
    poll_seconds = int(os.getenv("SPACEMIND_WORKER_POLL_SECONDS", str(DEFAULT_POLL_SECONDS)))
    engine = create_database_engine(database_url)
    stop_event = threading.Event()

    def request_shutdown(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; stopping worker", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    return run_worker(engine, poll_seconds, stop_event)


if __name__ == "__main__":
    raise SystemExit(main())
