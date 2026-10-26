from scripts.generate_contracts import generate


def test_committed_schemas_are_generated_from_models() -> None:
    for path, expected in generate().items():
        assert path.read_text(encoding="utf-8") == expected
