import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = [
    "apartment_8_rooms_reference.json",
    "casa_moderna_3_dormitorios.json",
]


def test_web_fixtures_match_canonical_examples() -> None:
    for name in EXAMPLES:
        canonical = json.loads((ROOT / "data/examples" / name).read_text(encoding="utf-8"))
        web_copy = json.loads((ROOT / "apps/web/public/data" / name).read_text(encoding="utf-8"))
        assert web_copy == canonical, name
