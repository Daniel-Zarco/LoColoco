"""Renombra el proyecto y los planos de ejemplo sin borrar ni recrear datos.

Conserva IDs, geometría, mobiliario, versiones e historial. Solo actualiza
`projects.name` y `plans.name` del proyecto legítimo de ejemplo.

Uso:
    .venv\\Scripts\\python.exe scripts\\m1_rename_examples.py
"""

import os

from sqlalchemy import create_engine, text

OLD_PROJECT_NAME = "Viviendas de ejemplo LoColoco"
NEW_PROJECT_NAME = "Viviendas de ejemplo"
PLAN_RENAMES = {
    "Vivienda de referencia residencial": "Vivienda clásica",
    "Casa moderna — 3 dormitorios": "Vivienda moderna",
}
DATABASE_URL = os.getenv(
    "LOCOLOCO_DATABASE_URL",
    "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind",
)


def main() -> None:
    engine = create_engine(DATABASE_URL)
    with engine.begin() as connection:
        projects = (
            connection.execute(
                text(
                    "SELECT id, name FROM projects WHERE name IN (:old_name, :new_name)",
                ),
                {"old_name": OLD_PROJECT_NAME, "new_name": NEW_PROJECT_NAME},
            )
            .mappings()
            .all()
        )
        if len(projects) != 1:
            raise SystemExit(
                "Renombrado cancelado: se esperaba un único proyecto de ejemplo "
                f"({OLD_PROJECT_NAME!r} o {NEW_PROJECT_NAME!r}) y hay {len(projects)}."
            )

        project_id = str(projects[0]["id"])
        connection.execute(
            text(
                "UPDATE projects SET name = :new_name, updated_at = now() "
                "WHERE id = CAST(:project_id AS uuid)",
            ),
            {"new_name": NEW_PROJECT_NAME, "project_id": project_id},
        )

        updated_plans = 0
        for old_name, new_name in PLAN_RENAMES.items():
            result = connection.execute(
                text(
                    "UPDATE plans SET name = :new_name "
                    "WHERE project_id = CAST(:project_id AS uuid) AND name = :old_name",
                ),
                {
                    "new_name": new_name,
                    "old_name": old_name,
                    "project_id": project_id,
                },
            )
            updated_plans += result.rowcount or 0

        plan_names = set(
            connection.execute(
                text(
                    "SELECT name FROM plans WHERE project_id = CAST(:project_id AS uuid)",
                ),
                {"project_id": project_id},
            )
            .scalars()
            .all()
        )
        missing = sorted(set(PLAN_RENAMES.values()) - plan_names)
        if missing:
            raise SystemExit(f"Renombrado cancelado: faltan los planos {missing}.")

    print(
        f"Proyecto renombrado: {OLD_PROJECT_NAME!r} -> {NEW_PROJECT_NAME!r} "
        f"({project_id}). Planos actualizados: {updated_plans}."
    )


if __name__ == "__main__":
    main()
