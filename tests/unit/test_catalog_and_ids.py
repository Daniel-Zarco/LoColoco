import json
import uuid
from pathlib import Path

import pytest
from spacemind_domain.errors import CatalogError
from spacemind_domain.ids import uuid7

from spacemind_importers import load_catalog


def test_catalog_is_versioned_and_unique(catalog_path: Path) -> None:
    catalog = load_catalog(catalog_path)

    assert catalog.catalog_version == "2026.10"
    assert len(catalog.items) == 26
    assert len({item.code for item in catalog.items}) == 26
    assert all(item.default_width_mm > 0 for item in catalog.items)
    assert all(item.default_depth_mm > 0 for item in catalog.items)
    assert all(item.default_height_mm > 0 for item in catalog.items)


def test_uuid7_has_expected_version_and_variant() -> None:
    values = [uuid7() for _ in range(20)]

    assert all(value.version == 7 for value in values)
    assert all(value.variant == uuid.RFC_4122 for value in values)
    assert len(set(values)) == len(values)


def test_invalid_catalog_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "catalog.json"
    path.write_text(
        json.dumps(
            {
                "catalogVersion": "2026.10",
                "items": [
                    {
                        "code": "bad",
                        "name": "Malo",
                        "category": "test",
                        "roomTypes": ["bedroom"],
                        "defaultWidthMm": 0,
                        "defaultDepthMm": 100,
                        "defaultHeightMm": 100,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(CatalogError):
        load_catalog(path)
