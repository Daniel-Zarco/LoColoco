"""Render Free solver benchmark (0.1 CPU / 512 MB).

Runs the real solver in-process with the same candidate limits the API stores
for production jobs. It does not need a database or network access, so it can
run inside a CPU-limited container:

    docker run --rm --cpus=0.1 --memory=512m \
      -v "$PWD/scripts/render_benchmark.py:/tmp/render_benchmark.py:ro" \
      locoloco-e2e-worker:latest python /tmp/render_benchmark.py --label before

The resulting JSON is written under docs/evidence/render/.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument

from locoloco_solver import SolverOptions, solve_redistribution

ROOT = Path(os.getenv("LOCOLOCO_BENCH_ROOT", str(Path(__file__).resolve().parents[1])))
EVIDENCE = ROOT / "docs" / "evidence" / "render"
CATALOG = ROOT / "data/catalog/furniture-catalog.json"
PLANS = {
    "moderna": ROOT / "data/examples/casa_moderna_3_dormitorios.json",
    "clasica": ROOT / "data/examples/apartment_8_rooms_reference.json",
}

# (home, label, room_ids, mode, alternatives, time_limit)
CASES: tuple[tuple[str, str, list[str], str, int, float], ...] = (
    ("moderna", "living", ["room_living"], "redistribute", 3, 30),
    ("moderna", "kitchen", ["room_kitchen"], "redistribute", 3, 30),
    ("moderna", "bed_1", ["room_bed_1"], "redistribute", 3, 30),
    ("moderna", "bath_1", ["room_bath_1"], "redistribute", 3, 30),
    ("moderna", "swap_bed2_bed3", ["room_bed_2", "room_bed_3"], "swap", 1, 60),
    ("moderna", "swap_bed2_bed3_3", ["room_bed_2", "room_bed_3"], "swap", 3, 60),
    ("clasica", "living", ["room_living"], "redistribute", 3, 30),
    ("clasica", "kitchen", ["room_kitchen"], "redistribute", 3, 30),
    ("clasica", "bed_1", ["room_bed_1"], "redistribute", 3, 30),
    ("clasica", "bath_1", ["room_bath_1"], "redistribute", 3, 30),
    ("clasica", "swap_bed1_bed2", ["room_bed_1", "room_bed_2"], "swap", 1, 60),
    ("clasica", "swap_bed1_bed2_3", ["room_bed_1", "room_bed_2"], "swap", 3, 60),
)


def options(
    room_ids: list[str],
    mode: str,
    alternatives: int,
    time_limit: float,
) -> SolverOptions:
    return SolverOptions.model_validate(
        {
            "candidates": {
                "roomIds": room_ids,
                "mode": mode,
                "rotations": [0, 90, 180, 270],
                "preserveRoomFunction": True,
                "limits": {
                    "maxCandidatesPerItem": 30,
                    "maxTotalCandidates": 600,
                },
            },
            "alternatives": alternatives,
            "minDiversityMm": 300,
            "timeLimitSeconds": time_limit,
            "randomSeed": 42,
            "maxValidationRetries": 40,
        }
    )


def peak_rss_mib() -> float:
    # Linux reports KiB, macOS bytes; the benchmark runs on Linux.
    value = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return round(value / 1024.0, 2)


def run_case(
    home: str,
    label: str,
    room_ids: list[str],
    mode: str,
    alternatives: int,
    time_limit: float,
    plan: PlanDocument,
    catalog: Catalog,
) -> dict[str, Any]:
    usage_before = resource.getrusage(resource.RUSAGE_SELF)
    started = time.perf_counter()
    result = solve_redistribution(plan, catalog, options(room_ids, mode, alternatives, time_limit))
    elapsed = time.perf_counter() - started
    usage_after = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "home": home,
        "label": label,
        "mode": mode,
        "room_ids": room_ids,
        "alternatives_requested": alternatives,
        "time_limit_seconds": time_limit,
        "elapsed_seconds": round(elapsed, 3),
        "solver_elapsed_ms": result.elapsed_ms,
        "cpu_user_seconds": round(usage_after.ru_utime - usage_before.ru_utime, 3),
        "cpu_system_seconds": round(usage_after.ru_stime - usage_before.ru_stime, 3),
        "status": result.status,
        "reason": result.reason,
        "alternatives": len(result.alternatives),
        "valid_alternatives": sum(
            1 for alternative in result.alternatives if alternative.validation.valid
        ),
        "scores": [alternative.score.total for alternative in result.alternatives],
        "candidate_count": result.stats.candidate_count,
        "conflict_count": result.stats.conflict_count,
        "validation_retries": result.stats.validation_retries,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="after")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    catalog = Catalog.model_validate_json(CATALOG.read_text(encoding="utf-8"))
    plans = {
        name: PlanDocument.model_validate_json(path.read_text(encoding="utf-8"))
        for name, path in PLANS.items()
    }
    results: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "label": args.label,
        "cpu_limit": "0.1 vCPU",
        "memory_limit_mib": 512,
        "candidate_limits": {"per_item": 30, "total": 600},
        "max_validation_retries": 40,
        "cases": [],
    }
    for home, label, room_ids, mode, alternatives, time_limit in CASES:
        case = run_case(
            home,
            label,
            room_ids,
            mode,
            alternatives,
            time_limit,
            plans[home],
            catalog,
        )
        results["cases"].append(case)
        print(
            f"{home:8s} {label:24s} {case['elapsed_seconds']:7.2f}s "
            f"{case['status']:10s} {case['reason']:20s} "
            f"alts={case['alternatives']} retries={case['validation_retries']}"
        )
    results["peak_rss_mib"] = peak_rss_mib()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    output = Path(args.output) if args.output else EVIDENCE / f"benchmark-{args.label}.json"
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"peak_rss_mib={results['peak_rss_mib']}")
    print(f"written={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
