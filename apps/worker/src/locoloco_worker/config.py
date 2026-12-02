import os
import socket
from dataclasses import dataclass
from uuid import uuid4

DEFAULT_DATABASE_URL = "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5432/spacemind"
DEFAULT_CATALOG_PATH = "data/catalog/furniture-catalog.json"


def _env(name: str, default: str) -> str:
    return os.getenv(f"LOCOLOCO_{name}") or os.getenv(f"SPACEMIND_{name}") or default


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
    demo_cleanup_ttl_hours: int = 24
    demo_cleanup_interval_seconds: int = 3600

    @classmethod
    def from_env(cls) -> "WorkerSettings":
        worker_id = _env(
            "WORKER_ID",
            f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}",
        )
        return cls(
            database_url=_env("DATABASE_URL", DEFAULT_DATABASE_URL),
            catalog_path=_env("CATALOG_PATH", DEFAULT_CATALOG_PATH),
            worker_id=worker_id,
            poll_seconds=int(_env("WORKER_POLL_SECONDS", "5")),
            job_lock_timeout_seconds=int(_env("WORKER_LOCK_TIMEOUT_SECONDS", "30")),
            heartbeat_seconds=int(_env("WORKER_HEARTBEAT_SECONDS", "5")),
            backoff_seconds=int(_env("WORKER_BACKOFF_SECONDS", "5")),
            max_attempts=int(_env("WORKER_MAX_ATTEMPTS", "2")),
            hard_timeout_margin_seconds=int(_env("WORKER_HARD_TIMEOUT_MARGIN_SECONDS", "30")),
            demo_cleanup_ttl_hours=int(_env("DEMO_CLEANUP_TTL_HOURS", "24")),
            demo_cleanup_interval_seconds=int(_env("DEMO_CLEANUP_INTERVAL_SECONDS", "3600")),
        )
