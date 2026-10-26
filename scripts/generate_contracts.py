import json
import sys
from pathlib import Path

from pydantic import BaseModel
from spacemind_domain.catalog import Catalog
from spacemind_domain.plan import PlanDocument

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts"


def schema_for(model: type[BaseModel]) -> dict[str, object]:
    schema = model.model_json_schema(by_alias=True)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **schema,
    }


def render(schema: dict[str, object]) -> str:
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def generate() -> dict[Path, str]:
    return {
        CONTRACTS / "plan.schema.json": render(schema_for(PlanDocument)),
        CONTRACTS / "catalog.schema.json": render(schema_for(Catalog)),
    }


def main() -> int:
    check = "--check" in sys.argv
    failed = False
    for path, content in generate().items():
        if check:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != content:
                print(f"outdated: {path.relative_to(ROOT)}")
                failed = True
            continue
        path.write_text(content, encoding="utf-8")
        print(f"written: {path.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
