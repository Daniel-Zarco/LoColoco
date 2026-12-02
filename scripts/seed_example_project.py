"""Crea o actualiza el proyecto de ejemplo con las dos viviendas del catálogo."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from locoloco_domain.canonical import content_hash
from locoloco_domain.plan import PlanDocument

ROOT = Path(__file__).resolve().parents[1]
API_BASE = os.getenv("LOCOLOCO_API_URL", "http://127.0.0.1:8080/api/v1").rstrip("/")
PROJECT_NAME = "Viviendas de ejemplo"
EXAMPLES = [
    ROOT / "data/examples/casa_moderna_3_dormitorios.json",
    ROOT / "data/examples/apartment_8_rooms_reference.json",
]


def request(method: str, path: str, payload: dict | None = None) -> dict | list:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    admin_token = os.getenv("LOCOLOCO_ADMIN_TOKEN") or os.getenv("LOCOLOCO_DEMO_ADMIN_TOKEN")
    if admin_token:
        headers["X-Admin-Token"] = admin_token
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"{method} {path} -> {exc.code}: {detail}") from exc


def local_hash(document: dict[str, Any]) -> str:
    return content_hash(PlanDocument.model_validate(document))


def main() -> None:
    projects = request("GET", "/projects")
    project = next((item for item in projects if item["name"] == PROJECT_NAME), None)
    if project is None:
        project = request("POST", "/projects", {"name": PROJECT_NAME})
        print(f"Proyecto creado: {PROJECT_NAME}")
    else:
        print(f"Proyecto existente: {PROJECT_NAME}")

    detail = request("GET", f"/projects/{project['id']}")
    plans = {plan["name"]: plan for plan in detail["plans"]}
    for path in EXAMPLES:
        document = json.loads(path.read_text(encoding="utf-8"))
        plan = plans.get(document["name"])
        if plan is None:
            request("POST", f"/projects/{project['id']}/plans/import", document)
            print(f"Plano importado: {document['name']}")
            continue

        plan_detail = request("GET", f"/plans/{plan['id']}")
        head = plan_detail["headVersion"]
        if head["contentHash"] == local_hash(document):
            print(f"Plano ya actualizado: {document['name']}")
            continue
        request(
            "POST",
            f"/plans/{plan['id']}/versions",
            {
                "baseVersionId": head["id"],
                "plan": document,
                "note": "Actualización del catálogo de ejemplos",
            },
        )
        print(f"Plano actualizado con nueva versión: {document['name']}")


if __name__ == "__main__":
    main()
