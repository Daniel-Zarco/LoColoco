"""End-to-end benchmark for the single Render Free service.

The API and worker run in one container limited to 0.1 CPU / 512 MB. This
script submits real jobs through the public API and measures queue + solve
time, result status and container memory.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence" / "render"
API = os.getenv("RENDER_API_URL", "http://127.0.0.1:8100/api/v1").rstrip("/")
CONTAINER = os.getenv("RENDER_CONTAINER", "locoloco-render")

CASES = (
    ("moderna", "living", 3, "redistribute", ["room_living"], 30),
    ("moderna", "swap_bed2_bed3", 3, "swap", ["room_bed_2", "room_bed_3"], 60),
    ("clasica", "living", 3, "redistribute", ["room_living"], 30),
    ("clasica", "swap_bed1_bed2", 3, "swap", ["room_bed_1", "room_bed_2"], 60),
)


def request(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{API}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


def context() -> dict[str, Any]:
    projects = request("GET", "/projects")
    project = next(item for item in projects if item["name"] == "Viviendas de ejemplo")
    detail = request("GET", f"/projects/{project['id']}")
    plans: dict[str, Any] = {}
    for plan in detail["plans"]:
        plan_detail = request("GET", f"/plans/{plan['id']}")
        version = plan_detail["headVersion"]
        plans[plan["name"]] = {
            "version_id": version["id"],
            "rooms": [
                room["id"] for room in request("GET", f"/plan-versions/{version['id']}")["rooms"]
            ],
        }
    return plans


def container_memory() -> float | None:
    try:
        completed = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", CONTAINER],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    value = completed.stdout.strip().split("/", 1)[0].strip()
    if not value:
        return None
    if value.endswith("GiB"):
        return round(float(value.removesuffix("GiB")) * 1024, 2)
    return round(float(value.removesuffix("MiB")), 2)


def submit(
    plan: dict[str, Any],
    alternatives: int,
    mode: str,
    room_ids: list[str],
    max_solve_seconds: int,
) -> dict[str, Any]:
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
    state: dict[str, Any] = {}
    while True:
        state = request("GET", f"/redistributions/{redistribution_id}")
        if state["status"] in {"succeeded", "failed", "cancelled"}:
            break
        if time.perf_counter() - started > max_solve_seconds + 120:
            break
        time.sleep(0.5)
    elapsed = time.perf_counter() - started
    alternatives_payload = (
        request("GET", f"/redistributions/{redistribution_id}/alternatives")
        if state["status"] == "succeeded"
        else []
    )
    return {
        "elapsed_seconds": round(elapsed, 3),
        "status": state["status"],
        "result_status": state.get("resultStatus"),
        "error_code": state.get("errorCode"),
        "alternatives": len(alternatives_payload),
        "scores": [item["score"] for item in alternatives_payload],
        "memory_mib": container_memory(),
    }


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    plans = context()
    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "api": API,
        "container": CONTAINER,
        "cpu_limit": "0.1 vCPU",
        "memory_limit_mib": 512,
        "cases": [],
    }
    for home, label, alternatives, mode, room_ids, seconds in CASES:
        name = "Vivienda moderna" if home == "moderna" else "Vivienda clásica"
        case = submit(plans[name], alternatives, mode, room_ids, seconds)
        case.update(
            {
                "home": home,
                "label": label,
                "mode": mode,
                "room_ids": room_ids,
                "alternatives_requested": alternatives,
            }
        )
        results["cases"].append(case)
        print(
            f"{home:8s} {label:22s} {case['elapsed_seconds']:7.2f}s "
            f"{case['status']:10s} alts={case['alternatives']} "
            f"mem={case['memory_mib']} MiB"
        )
    output = EVIDENCE / "service-benchmark.json"
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"written={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
