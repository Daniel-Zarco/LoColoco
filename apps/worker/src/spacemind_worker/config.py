import os
import socket
from dataclasses import dataclass
from uuid import uuid4

DEFAULT_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
DEFAULT_CATALOG_PATH = "data/catalog/furniture-catalog.json"


@dataclass(frozen=True)
class WorkerSettings:
    database_url: str
    catalog_path: str
    worker_id: str
    poll_seconds: int = 5
    job_lock_timeout_seconds: int = 30
    heartbeat_seconds: int = 5
    backoff_seconds: int = 5
    max_attempts: int = 2
    hard_timeout_margin_seconds: int = 30

    @classmethod
    def from_env(cls) -> "WorkerSettings":
        worker_id = os.getenv(
            "SPACEMIND_WORKER_ID",
            f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}",
        )
        return cls(
            database_url=os.getenv("SPACEMIND_DATABASE_URL", DEFAULT_DATABASE_URL),
            catalog_path=os.getenv("SPACEMIND_CATALOG_PATH", DEFAULT_CATALOG_PATH),
            worker_id=worker_id,
            poll_seconds=int(os.getenv("SPACEMIND_WORKER_POLL_SECONDS", "5")),
            job_lock_timeout_seconds=int(os.getenv("SPACEMIND_WORKER_LOCK_TIMEOUT_SECONDS", "30")),
            heartbeat_seconds=int(os.getenv("SPACEMIND_WORKER_HEARTBEAT_SECONDS", "5")),
            backoff_seconds=int(os.getenv("SPACEMIND_WORKER_BACKOFF_SECONDS", "5")),
            max_attempts=int(os.getenv("SPACEMIND_WORKER_MAX_ATTEMPTS", "2")),
            hard_timeout_margin_seconds=int(
                os.getenv("SPACEMIND_WORKER_HARD_TIMEOUT_MARGIN_SECONDS", "30")
            ),
        )
