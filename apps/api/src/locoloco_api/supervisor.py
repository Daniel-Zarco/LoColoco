"""Run API and worker in one container for single-service free hosting.

The two processes stay separate so the existing FastAPI and worker code paths,
including the subprocess solver, remain unchanged. The supervisor only forwards
signals and exits if either child dies, allowing the platform to restart the
service.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time


def _terminate(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> int:
    port = os.getenv("PORT", "8000")
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "locoloco_api.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
            "--proxy-headers",
            "--forwarded-allow-ips=*",
        ]
    )
    worker = subprocess.Popen(
        [sys.executable, "-m", "locoloco_worker.main"],
    )
    children = (api, worker)
    stopping = False

    def request_shutdown(signum: int, _frame: object) -> None:
        nonlocal stopping
        if stopping:
            return
        stopping = True
        for child in children:
            _terminate(child)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    try:
        while True:
            api_code = api.poll()
            worker_code = worker.poll()
            if api_code is not None:
                _terminate(worker)
                return api_code
            if worker_code is not None:
                _terminate(api)
                return worker_code
            time.sleep(0.5)
    finally:
        for child in children:
            _terminate(child)


if __name__ == "__main__":
    raise SystemExit(main())
