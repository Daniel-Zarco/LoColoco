import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT / "data/examples/apartment_8_rooms_reference.json"
WEB_COPY = ROOT / "apps/web/public/data/apartment_8_rooms_reference.json"


def test_web_fixture_matches_canonical_reference() -> None:
    canonical = json.loads(CANONICAL.read_text(encoding="utf-8"))
    web_copy = json.loads(WEB_COPY.read_text(encoding="utf-8"))

    assert web_copy == canonical
