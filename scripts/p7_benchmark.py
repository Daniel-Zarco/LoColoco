import json
import os
import statistics
import time
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument

from locoloco_solver import CandidateLimits, CandidateOptions, SolverOptions, solve_redistribution

ROOT = Path(__file__).resolve().parents[1]
API_BASE = os.getenv("P7_API_BASE", "http://127.0.0.1:8080").rstrip("/")
REFERENCE = ROOT / "data/examples/apartment_8_rooms_reference.json"
CATALOG = ROOT / "data/catalog/furniture-catalog.json"
API_ITERATIONS = 25
SOLVER_RUNS = 3


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * fraction)))
    return ordered[index]


def fetch_json(path: str) -> Any:
    with urlopen(Request(f"{API_BASE}{path}", headers={"Accept": "application/json"})) as response:
        return json.loads(response.read())


def measure_api(paths: list[str]) -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    for path in paths:
        fetch_json(path)
        timings: list[float] = []
        for _ in range(API_ITERATIONS):
            started = time.perf_counter()
            fetch_json(path)
            timings.append((time.perf_counter() - started) * 1000)
        results[path] = {
            "p50_ms": round(statistics.median(timings), 2),
            "p95_ms": round(percentile(timings, 0.95), 2),
            "max_ms": round(max(timings), 2),
        }
    return results


def representative_paths() -> list[str]:
    paths = ["/api/v1/meta", "/api/v1/projects"]
    projects = fetch_json("/api/v1/projects")
    for project in reversed(projects):
        detail = fetch_json(f"/api/v1/projects/{project['id']}")
        if detail["plans"]:
            plan = detail["plans"][-1]
            plan_detail = fetch_json(f"/api/v1/plans/{plan['id']}")
            paths.append(f"/api/v1/plans/{plan['id']}")
            head = plan_detail["headVersion"]
            if head is not None:
                paths.append(f"/api/v1/plan-versions/{head['id']}")
            break
    return paths


def measure_solver() -> dict[str, Any]:
    plan = PlanDocument.model_validate_json(REFERENCE.read_text(encoding="utf-8"))
    catalog = Catalog.model_validate_json(CATALOG.read_text(encoding="utf-8"))
    options = SolverOptions(
        candidates=CandidateOptions(
            room_ids=["room_bed_2", "room_bed_3"],
            mode="swap",
            limits=CandidateLimits(),
        ),
        alternatives=3,
        min_diversity_mm=300,
        time_limit_seconds=20,
        random_seed=42,
    )
    timings: list[float] = []
    statuses: list[str] = []
    alternatives: list[int] = []
    for _ in range(SOLVER_RUNS):
        started = time.perf_counter()
        result = solve_redistribution(plan, catalog, options)
        timings.append((time.perf_counter() - started) * 1000)
        statuses.append(result.status)
        alternatives.append(len(result.alternatives))
    return {
        "scenario": "reference_8_rooms / 2 bedrooms / swap / 3 alternatives",
        "runs": SOLVER_RUNS,
        "p50_ms": round(statistics.median(timings), 2),
        "p95_ms": round(percentile(timings, 0.95), 2),
        "max_ms": round(max(timings), 2),
        "statuses": statuses,
        "alternatives": alternatives,
    }


def main() -> int:
    report = {
        "api_base": API_BASE,
        "api": measure_api(representative_paths()),
        "solver": measure_solver(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
