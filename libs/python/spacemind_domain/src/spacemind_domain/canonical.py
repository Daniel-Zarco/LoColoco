import hashlib
import json
from typing import Any

from spacemind_domain.plan import PlanDocument

STRUCTURAL_KEYS = (
    "schemaVersion",
    "catalogVersion",
    "units",
    "coordinateSystem",
    "id",
    "name",
    "rooms",
    "walls",
)


def canonical_payload(plan: PlanDocument, include_metadata: bool = False) -> dict[str, Any]:
    payload = plan.model_dump(by_alias=True, exclude_none=True, mode="json")
    if not include_metadata:
        payload.pop("metadata", None)

    for key in ("rooms", "walls", "furniture"):
        entries = payload.get(key)
        if isinstance(entries, list):
            entries.sort(key=lambda entry: entry["id"])

    for wall in payload.get("walls", []):
        wall["openings"].sort(key=lambda opening: opening["id"])

    return payload


def structure_payload(plan: PlanDocument) -> dict[str, Any]:
    payload = canonical_payload(plan)
    return {key: payload[key] for key in STRUCTURAL_KEYS if key in payload}


def payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def content_hash(plan: PlanDocument) -> str:
    return payload_hash(canonical_payload(plan, include_metadata=True))


def structure_hash(plan: PlanDocument) -> str:
    return payload_hash(structure_payload(plan))


def canonical_json(plan: PlanDocument, include_metadata: bool = True) -> str:
    return json.dumps(
        canonical_payload(plan, include_metadata=include_metadata),
        sort_keys=True,
        indent=2,
        ensure_ascii=False,
    )
