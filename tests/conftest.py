import json
from pathlib import Path
from typing import Any

import pytest
from locoloco_domain.catalog import Catalog
from locoloco_domain.plan import PlanDocument

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PLAN = ROOT / "data/examples/apartment_3_bedrooms.json"
REFERENCE_PLAN = ROOT / "data/examples/apartment_8_rooms_reference.json"
MODERN_PLAN = ROOT / "data/examples/casa_moderna_3_dormitorios.json"
CATALOG = ROOT / "data/catalog/furniture-catalog.json"


@pytest.fixture(scope="session")
def catalog_path() -> Path:
    return CATALOG


@pytest.fixture(scope="session")
def sample_plan_data() -> dict[str, Any]:
    return json.loads(SAMPLE_PLAN.read_text(encoding="utf-8"))


@pytest.fixture
def sample_plan(sample_plan_data: dict[str, Any]) -> PlanDocument:
    return PlanDocument.model_validate(sample_plan_data)


@pytest.fixture(scope="session")
def reference_plan_data() -> dict[str, Any]:
    return json.loads(REFERENCE_PLAN.read_text(encoding="utf-8"))


@pytest.fixture
def reference_plan(reference_plan_data: dict[str, Any]) -> PlanDocument:
    return PlanDocument.model_validate(reference_plan_data)


@pytest.fixture(scope="session")
def modern_plan_data() -> dict[str, Any]:
    return json.loads(MODERN_PLAN.read_text(encoding="utf-8"))


@pytest.fixture
def modern_plan(modern_plan_data: dict[str, Any]) -> PlanDocument:
    return PlanDocument.model_validate(modern_plan_data)


@pytest.fixture(scope="session")
def catalog() -> Catalog:
    return Catalog.model_validate(json.loads(CATALOG.read_text(encoding="utf-8")))
