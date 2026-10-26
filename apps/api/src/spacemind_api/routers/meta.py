from fastapi import APIRouter
from spacemind_domain.validation import PlanLimits

from spacemind_api.deps import CatalogDep, SettingsDep
from spacemind_api.schemas import MetaResponse

router = APIRouter(tags=["meta"])


@router.get("/meta", response_model=MetaResponse)
def get_meta(settings: SettingsDep, catalog: CatalogDep) -> MetaResponse:
    return MetaResponse(
        schema_version=settings.schema_version,
        catalog_version=catalog.catalog_version,
        catalog_items=len(catalog.items),
        limits=PlanLimits(
            max_rooms_per_plan=settings.max_rooms_per_plan,
            max_furniture_per_plan=settings.max_furniture_per_plan,
        ),
        scoring={
            "circulation": 0.35,
            "freeSpace": 0.30,
            "functionality": 0.25,
            "visualBalance": 0.10,
        },
        diversity={"minDiversityMm": settings.min_diversity_mm},
        environment=settings.environment,
        api_version=settings.api_version,
    )
