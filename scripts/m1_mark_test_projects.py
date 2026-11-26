"""Marca explícitamente los proyectos de prueba del inventario M1.

Lee docs/evidence/m1-inventory/projects.csv. Solo actualiza `projects.is_test`
para los IDs inventariados. No borra ni renombra proyectos.
"""

import csv
import os
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/evidence/m1-inventory/projects.csv"
DATABASE_URL = os.getenv(
    "LOCOLOCO_DATABASE_URL",
    "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind",
)


def main() -> None:
    with INVENTORY.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    test_rows = [row for row in rows if row["is_test"] == "True"]
    legitimate_rows = [row for row in rows if row["classification"] == "legitimate_example"]
    review_rows = [row for row in rows if row["classification"] == "review"]
    if len(rows) != 446 or len(test_rows) != 445 or len(legitimate_rows) != 1:
        raise SystemExit(
            "Marcado cancelado: inventario inesperado "
            f"(total={len(rows)}, test={len(test_rows)}, legítimos={len(legitimate_rows)}, "
            f"revisar={len(review_rows)})."
        )

    engine = create_engine(DATABASE_URL)
    with engine.begin() as connection:
        for row in rows:
            connection.execute(
                text(
                    "UPDATE projects SET is_test = :is_test WHERE id = CAST(:project_id AS uuid)",
                ),
                {
                    "is_test": row["is_test"] == "True",
                    "project_id": row["id"],
                },
            )

        counts = dict(
            connection.execute(
                text(
                    "SELECT is_test, count(*) FROM projects GROUP BY is_test ORDER BY is_test",
                )
            ).all()
        )

    print(
        f"Marcado completado: {len(test_rows)} proyectos de prueba, "
        f"{len(legitimate_rows)} legítimo(s), {len(review_rows)} sin clasificar. "
        f"Conteo DB: {counts}."
    )


if __name__ == "__main__":
    main()
