import json
import sys
from pathlib import Path
from typing import Any

from spacemind_domain.catalog import Catalog
from spacemind_domain.plan import PlanDocument

from spacemind_solver import SolverOptions, solve_redistribution


def run(payload: dict[str, Any]) -> dict[str, Any]:
    plan = PlanDocument.model_validate(payload["plan"])
    catalog = Catalog.model_validate(payload["catalog"])
    options = SolverOptions.model_validate(payload["options"])
    result = solve_redistribution(plan, catalog, options)
    return result.model_dump(by_alias=True, mode="json")


def main(argv: list[str] | None = None) -> int:
    arguments = argv or sys.argv[1:]
    if len(arguments) != 2:
        print("usage: solver_runner INPUT OUTPUT", file=sys.stderr)
        return 2
    input_path = Path(arguments[0])
    output_path = Path(arguments[1])
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    result = run(payload)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
