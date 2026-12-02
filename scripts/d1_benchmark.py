"""Read-only deployment benchmark for D1.

Creates jobs in the isolated E2E stack, polls them through the public API and
samples Docker stats while they run. It never touches the development database.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence" / "d1"
API = os.getenv("D1_API_URL", "http://127.0.0.1:8090/api/v1").rstrip("/")
STACK = os.getenv("D1_STACK", "locoloco-e2e")
CONTAINERS = {
    "web": f"{STACK}-web-1",
    "api": f"{STACK}-api-1",
    "db": f"{STACK}-db-1",
    "worker": f"{STACK}-worker-1",
}
STATS_FORMAT = "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}"


def request(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{API}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * fraction))
    return ordered[index]


def sample_stats() -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    try:
        completed = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", STATS_FORMAT, *CONTAINERS.values()],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return result
    for line in completed.stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        name, cpu, memory = parts
        memory_value = memory.split("/", 1)[0].strip()
        result[name] = {
            "cpu_percent": float(cpu.rstrip("%") or 0),
            "memory_mib": float(memory_value.removesuffix("MiB").removesuffix("GiB").strip() or 0)
            * (1024 if "GiB" in memory_value else 1),
        }
    return result


class Sampler:
    def __init__(self) -> None:
        self.stop = threading.Event()
        self.samples: list[dict[str, dict[str, float]]] = []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self.stop.is_set():
            sample = sample_stats()
            if sample:
                self.samples.append(sample)
            self.stop.wait(1.0)

    def start(self) -> None:
        self.thread.start()

    def finish(self) -> dict[str, Any]:
        self.stop.set()
        self.thread.join(timeout=5)
        peaks: dict[str, dict[str, float]] = {}
        for name in CONTAINERS.values():
            values = [sample.get(name, {}) for sample in self.samples]
            cpus = [value.get("cpu_percent", 0.0) for value in values]
            memories = [value.get("memory_mib", 0.0) for value in values]
            peaks[name] = {
                "cpu_peak_percent": round(max(cpus, default=0.0), 2),
                "cpu_p95_percent": round(percentile(cpus, 0.95), 2),
                "memory_peak_mib": round(max(memories, default=0.0), 2),
                "samples": len(self.samples),
            }
        return peaks


def plan_context() -> dict[str, Any]:
    projects = request("GET", "/projects")
    project = next(item for item in projects if item["name"] == "Viviendas de ejemplo")
    detail = request("GET", f"/projects/{project['id']}")
    plans: dict[str, Any] = {}
    for plan in detail["plans"]:
        plan_detail = request("GET", f"/plans/{plan['id']}")
        version = plan_detail["headVersion"]
        document = request("GET", f"/plan-versions/{version['id']}")
        plans[plan["name"]] = {
            "plan_id": plan["id"],
            "version_id": version["id"],
            "rooms": {room["id"]: room for room in document["rooms"]},
            "furniture": len(document["furniture"]),
        }
    return {"project_id": project["id"], "plans": plans}


def submit_and_wait(
    *,
    home: str,
    label: str,
    plan: dict[str, Any],
    room_ids: list[str],
    mode: str,
    alternatives: int,
    max_solve_seconds: int,
) -> dict[str, Any]:
    sampler = Sampler()
    sampler.start()
    started = time.perf_counter()
    created = request(
        "POST",
        "/redistributions",
        {
            "planVersionId": plan["version_id"],
            "mode": mode,
            "roomIds": room_ids,
            "lockedFurnitureIds": [],
            "options": {
                "alternatives": alternatives,
                "profile": "balanced",
                "allowRotationDeg": [0, 90, 180, 270],
                "minAisleMm": 600,
                "doorClearanceMm": 800,
                "minDiversityMm": 300,
                "keepItemsInRoom": mode == "redistribute",
                "preserveRoomFunction": True,
                "maxSolveSeconds": max_solve_seconds,
                "seed": 42,
            },
        },
    )
    redistribution_id = created["redistributionId"]
    first_running_at: float | None = None
    state: dict[str, Any] = {}
    while True:
        state = request("GET", f"/redistributions/{redistribution_id}")
        if state["status"] == "running" and first_running_at is None:
            first_running_at = time.perf_counter()
        if state["status"] in {"succeeded", "failed", "cancelled"}:
            break
        if time.perf_counter() - started > max_solve_seconds + 120:
            break
        time.sleep(0.5)
    finished = time.perf_counter()
    alternatives_payload: list[dict[str, Any]] = []
    if state["status"] == "succeeded":
        alternatives_payload = request("GET", f"/redistributions/{redistribution_id}/alternatives")
    peaks = sampler.finish()
    return {
        "home": home,
        "label": label,
        "mode": mode,
        "room_ids": room_ids,
        "alternatives_requested": alternatives,
        "max_solve_seconds": max_solve_seconds,
        "job_id": created["jobId"],
        "redistribution_id": redistribution_id,
        "status": state["status"],
        "result_status": state.get("resultStatus"),
        "error_code": state.get("errorCode"),
        "queue_until_running_seconds": (
            round(first_running_at - started, 3) if first_running_at else None
        ),
        "elapsed_seconds": round(finished - started, 3),
        "alternatives": [
            {
                "rank": item["rank"],
                "score": item["score"],
                "soft": item["scoreBreakdown"].get("softViolationCodes", []),
            }
            for item in alternatives_payload
        ],
        "peaks": peaks,
    }


def concurrency_probe(plan: dict[str, Any], room_ids: list[str]) -> dict[str, Any]:
    sampler = Sampler()
    sampler.start()
    started = time.perf_counter()

    def submit() -> str:
        created = request(
            "POST",
            "/redistributions",
            {
                "planVersionId": plan["version_id"],
                "mode": "redistribute",
                "roomIds": room_ids,
                "lockedFurnitureIds": [],
                "options": {
                    "alternatives": 1,
                    "profile": "balanced",
                    "allowRotationDeg": [0, 90, 180, 270],
                    "minAisleMm": 600,
                    "doorClearanceMm": 800,
                    "minDiversityMm": 300,
                    "keepItemsInRoom": True,
                    "preserveRoomFunction": True,
                    "maxSolveSeconds": 30,
                    "seed": 42,
                },
            },
        )
        return created["redistributionId"]

    with ThreadPoolExecutor(max_workers=3) as executor:
        ids = list(executor.map(lambda _: submit(), range(3)))
    states: dict[str, Any] = {}
    while len(states) < len(ids):
        for redistribution_id in ids:
            if redistribution_id in states:
                continue
            state = request("GET", f"/redistributions/{redistribution_id}")
            if state["status"] in {"succeeded", "failed", "cancelled"}:
                states[redistribution_id] = {
                    "status": state["status"],
                    "result_status": state.get("resultStatus"),
                    "error_code": state.get("errorCode"),
                }
        time.sleep(0.5)
        if time.perf_counter() - started > 180:
            break
    peaks = sampler.finish()
    return {
        "submitted": len(ids),
        "completed": len(states),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "states": list(states.values()),
        "peaks": peaks,
    }


def timeout_probe(plan: dict[str, Any]) -> dict[str, Any]:
    return submit_and_wait(
        home="modern",
        label="timeout-1s",
        plan=plan,
        room_ids=["room_living"],
        mode="redistribute",
        alternatives=1,
        max_solve_seconds=1,
    )


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    context = plan_context()
    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "api": API,
        "stack": STACK,
        "plans": {
            name: {
                "plan_id": plan["plan_id"],
                "version_id": plan["version_id"],
                "furniture": plan["furniture"],
                "rooms": list(plan["rooms"]),
            }
            for name, plan in context["plans"].items()
        },
        "idle": {},
        "jobs": [],
        "concurrency": None,
        "timeout": None,
    }
    results["idle"] = sample_stats()

    # Warm the API and static frontend before measuring idle/steady state.
    request("GET", "/meta")
    request("GET", "/furniture-catalog")
    results["idle_after_warm"] = sample_stats()

    for home_name, plan in context["plans"].items():
        for index, room_id in enumerate(plan["rooms"]):
            results["jobs"].append(
                submit_and_wait(
                    home=home_name,
                    label=f"room-{room_id}",
                    plan=plan,
                    room_ids=[room_id],
                    mode="redistribute",
                    alternatives=2,
                    max_solve_seconds=30,
                )
            )
            if index >= 2:
                # Keep the audit bounded: three representative rooms per home
                # are enough to compare CPU/RAM/latency across both homes.
                break

    for home_name, plan, room_a, room_b in (
        ("clásica", context["plans"]["Vivienda clásica"], "room_bed_1", "room_bed_2"),
        ("moderna", context["plans"]["Vivienda moderna"], "room_bed_2", "room_bed_3"),
    ):
        results["jobs"].append(
            submit_and_wait(
                home=home_name,
                label=f"swap-{room_a}-{room_b}",
                plan=plan,
                room_ids=[room_a, room_b],
                mode="swap",
                alternatives=1,
                max_solve_seconds=90,
            )
        )

    results["concurrency"] = concurrency_probe(
        context["plans"]["Vivienda moderna"],
        ["room_living"],
    )
    results["timeout"] = timeout_probe(context["plans"]["Vivienda moderna"])
    (EVIDENCE / "benchmark.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
