from fastapi import APIRouter
from locoloco_domain.catalog import Catalog
from locoloco_persistence.repositories import CatalogRepository

from locoloco_api.deps import CatalogDep, SessionDep

router = APIRouter(tags=["catalog"])


@router.get("/furniture-catalog", response_model=Catalog)
def get_catalog(catalog: CatalogDep, session: SessionDep) -> Catalog:
    CatalogRepository(session).ensure(catalog)
    return catalog
