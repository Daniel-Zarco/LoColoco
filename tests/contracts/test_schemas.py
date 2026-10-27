from locoloco_api.config import Settings
from locoloco_api.main import create_app
from scripts.generate_contracts import generate


def test_committed_schemas_are_generated_from_models() -> None:
    for path, expected in generate().items():
        assert path.read_text(encoding="utf-8") == expected


def test_p4_openapi_contains_async_generation_routes() -> None:
    settings = Settings(database_url="sqlite+pysqlite:///:memory:")
    app = create_app(settings=settings)
    paths = app.openapi()["paths"]

    assert "/api/v1/redistributions" in paths
    assert "/api/v1/redistributions/{redistribution_id}" in paths
    assert "/api/v1/redistributions/{redistribution_id}/cancel" in paths
    assert "/api/v1/redistributions/{redistribution_id}/alternatives" in paths
    assert "/api/v1/alternatives/{alternative_id}" in paths
    assert "/api/v1/alternatives/{alternative_id}/accept" in paths
    schemas = app.openapi()["components"]["schemas"]
    assert "proposedSnapshot" in schemas["AlternativeResponse"]["properties"]
    app.state.database_engine.dispose()
