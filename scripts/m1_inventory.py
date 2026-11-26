"""Inventario reproducible de proyectos y planos huérfanos de desarrollo.

Solo lectura. Escribe CSV y un resumen en docs/evidence/m1-inventory.
La clasificación de proyectos históricos se basa en la procedencia confirmada
durante la auditoría M1; el flag `is_test` es la identificación explícita que
consume la aplicación.
"""

import csv
import json
import os
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/m1-inventory"
DATABASE_URL = os.getenv(
    "LOCOLOCO_DATABASE_URL",
    "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind",
)
LEGITIMATE_PROJECTS = {"Viviendas de ejemplo", "Viviendas de ejemplo LoColoco"}
THREE_D_TEST = re.compile(r"^3D .* \d{10,}-[0-9a-f]+$", re.IGNORECASE)


def classify(name: str) -> tuple[str, str]:
    if name in LEGITIMATE_PROJECTS:
        return "legitimate_example", "Proyecto de ejemplo del producto"
    if (
        "evidence" in name.lower()
        or "evidencia" in name.lower()
        or name.startswith("3D Fase 2 perf")
    ):
        return "test_evidence", "Captura o benchmark de validación"
    if "smoke" in name.lower() or name.startswith("P6 UI E2E"):
        return "test_smoke", "Smoke/manual de pruebas"
    if name.startswith("P7 E2E"):
        return "test_p7", "Seed de la suite Playwright P7"
    if name.startswith("Ejemplos E2E"):
        return "test_examples", "Seed de la suite Playwright de ejemplos"
    if THREE_D_TEST.match(name):
        return "test_3d", "Seed de las suites Playwright 3D"
    return "review", "Revisar manualmente antes de cualquier limpieza"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        projects = (
            connection.execute(
                text(
                    """
                    SELECT p.id::text AS id,
                           p.name,
                           p.created_at,
                           p.is_test,
                           (SELECT count(*) FROM plans pl WHERE pl.project_id = p.id) AS plans,
                           (SELECT count(*)
                              FROM plan_versions v
                              JOIN plans pl ON pl.id = v.plan_id
                             WHERE pl.project_id = p.id) AS versions
                      FROM projects p
                     ORDER BY p.created_at, p.id
                    """
                )
            )
            .mappings()
            .all()
        )
        orphan_plans = (
            connection.execute(
                text(
                    """
                    SELECT pl.id::text AS id,
                           pl.project_id::text AS project_id,
                           pl.name,
                           pl.created_at,
                           (SELECT count(*)
                              FROM plan_versions v
                             WHERE v.plan_id = pl.id) AS versions
                      FROM plans pl
                     WHERE NOT EXISTS (SELECT 1 FROM projects p WHERE p.id = pl.project_id)
                     ORDER BY pl.created_at, pl.id
                    """
                )
            )
            .mappings()
            .all()
        )

    project_rows = []
    for row in projects:
        classification, reason = classify(row["name"])
        project_rows.append(
            {
                "id": row["id"],
                "name": row["name"],
                "classification": classification,
                "is_test": classification.startswith("test_"),
                "reason": reason,
                "created_at": row["created_at"].isoformat(),
                "plans": row["plans"],
                "versions": row["versions"],
            }
        )

    projects_csv = OUTPUT / "projects.csv"
    with projects_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(project_rows[0]) if project_rows else [])
        writer.writeheader()
        writer.writerows(project_rows)

    orphan_rows = [
        {
            "id": row["id"],
            "project_id": row["project_id"],
            "name": row["name"],
            "created_at": row["created_at"].isoformat(),
            "versions": row["versions"],
        }
        for row in orphan_plans
    ]
    orphan_csv = OUTPUT / "orphan-plans.csv"
    with orphan_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(orphan_rows[0]) if orphan_rows else [])
        writer.writeheader()
        writer.writerows(orphan_rows)

    counts = Counter(row["classification"] for row in project_rows)
    test_count = sum(1 for row in project_rows if row["is_test"])
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "database": engine.url.database,
        "total_projects": len(project_rows),
        "test_projects": test_count,
        "legitimate_projects": len(project_rows) - test_count,
        "by_classification": dict(sorted(counts.items())),
        "orphan_plans": len(orphan_rows),
    }
    (OUTPUT / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# Inventario M1 de proyectos y planos huérfanos",
        "",
        f"Generado: {summary['generated_at']}",
        "",
        "| Clasificación | Proyectos |",
        "|---|---:|",
    ]
    for classification, count in sorted(counts.items()):
        lines.append(f"| `{classification}` | {count} |")
    lines.extend(
        [
            "",
            f"- Total de proyectos: **{summary['total_projects']}**.",
            f"- Proyectos marcados como prueba: **{test_count}**.",
            f"- Proyectos legítimos: **{len(project_rows) - test_count}**.",
            f"- Planos huérfanos: **{len(orphan_rows)}**.",
            "",
            "CSV completos: `projects.csv` y `orphan-plans.csv`.",
            "No se ha borrado ningún registro.",
        ]
    )
    (OUTPUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
