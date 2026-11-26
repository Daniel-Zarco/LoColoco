"""Limpieza definitiva de los proyectos de prueba de M1.

Requiere autorización expresa. Solo opera sobre `spacemind` (desarrollo) o sobre
`spacemind_m1_rehearsal` con `--rehearsal`. No toca el stack E2E.

La transacción verifica inventario, backup, proyecto protegido, dependencias,
triggers de inmutabilidad, borra exclusivamente los IDs marcados como test y
vuelve a validar las claves foráneas antes del commit. Cualquier fallo hace
rollback.
"""

import argparse
import csv
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/evidence/m1-inventory/projects.csv"
ORPHANS = ROOT / "docs/evidence/m1-inventory/orphan-plans.csv"
MANIFEST = ROOT / "docs/evidence/m1-backup/manifest.json"
REPORT_DIR = ROOT / "docs/evidence/m1-cleanup"
EXAMPLE_PROJECT_NAME = "Viviendas de ejemplo"
EXAMPLE_PLAN_NAMES = {
    "Vivienda clásica",
    "Vivienda moderna",
    "Vivienda de referencia residencial",
    "Casa moderna — 3 dormitorios",
}
IMMUTABILITY_TABLES = (
    "plan_versions",
    "rooms",
    "walls",
    "openings",
    "furniture_instances",
)


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_inventory() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    with INVENTORY.open(encoding="utf-8", newline="") as handle:
        projects = list(csv.DictReader(handle))
    with ORPHANS.open(encoding="utf-8", newline="") as handle:
        orphans = list(csv.DictReader(handle))
    return projects, orphans


def scalar(connection: Any, query: str, **params: Any) -> Any:
    return connection.execute(text(query), params).scalar_one()


def id_set(connection: Any, query: str, **params: Any) -> set[str]:
    values: list[Any] = list(connection.execute(text(query), params).scalars().all())
    return {str(value) for value in values}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehearsal", action="store_true")
    args = parser.parse_args()

    url = make_url(
        os.getenv(
            "LOCOLOCO_DATABASE_URL",
            "postgresql+psycopg://spacemind:spacemind_dev@127.0.0.1:5433/spacemind",
        )
    )
    expected_database = "spacemind_m1_rehearsal" if args.rehearsal else "spacemind"
    if (
        url.database != expected_database
        or url.host not in {"127.0.0.1", "localhost"}
        or url.port != 5433
    ):
        raise SystemExit(
            f"Base no permitida: {url.database} en {url.host}:{url.port}. "
            f"Se esperaba {expected_database} en 127.0.0.1:5433."
        )

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    backup = ROOT / manifest["dump_file"]
    if not backup.exists() or hash_file(backup) != manifest["dump_sha256"]:
        raise SystemExit("Backup ausente o SHA-256 distinto al manifiesto.")
    if hash_file(INVENTORY) != manifest["inventory"]["projects_csv_sha256"]:
        raise SystemExit("projects.csv no coincide con el checksum del manifiesto.")
    if hash_file(ORPHANS) != manifest["inventory"]["orphan_plans_csv_sha256"]:
        raise SystemExit("orphan-plans.csv no coincide con el checksum del manifiesto.")

    projects, orphans = load_inventory()
    test_ids = {row["id"] for row in projects if row["is_test"] == "True"}
    legitimate_ids = {row["id"] for row in projects if row["is_test"] != "True"}
    orphan_ids = {row["id"] for row in orphans}
    if len(projects) != 446 or len(test_ids) != 445 or len(legitimate_ids) != 1:
        raise SystemExit("El inventario no tiene 445 test + 1 legítimo.")
    if len(orphans) != 4:
        raise SystemExit("El inventario no contiene 4 planos huérfanos.")

    engine = create_engine(url)
    report: dict[str, Any] = {
        "mode": "rehearsal" if args.rehearsal else "production",
        "database": url.database,
        "started_at": datetime.now(UTC).isoformat(),
        "backup_sha256": manifest["dump_sha256"],
        "inventory_rows": len(projects),
        "orphan_rows": len(orphans),
    }

    with engine.begin() as connection:
        if scalar(connection, "SELECT current_database()") != expected_database:
            raise SystemExit("La base conectada no coincide con la esperada.")

        before = (
            connection.execute(
                text(
                    """
                SELECT count(*) AS projects,
                       count(*) FILTER (WHERE is_test) AS test_projects,
                       count(*) FILTER (WHERE NOT is_test) AS legitimate_projects,
                       (SELECT count(*) FROM plans) AS plans,
                       (SELECT count(*) FROM plan_versions) AS versions,
                       (SELECT count(*) FROM rooms) AS rooms,
                       (SELECT count(*) FROM walls) AS walls,
                       (SELECT count(*) FROM openings) AS openings,
                       (SELECT count(*) FROM furniture_instances) AS furniture,
                       (SELECT count(*) FROM redistributions) AS redistributions,
                       (SELECT count(*) FROM alternatives) AS alternatives,
                       (SELECT count(*) FROM jobs) AS jobs,
                       (SELECT count(*) FROM furniture_catalog) AS catalog
                  FROM projects
                """
                )
            )
            .mappings()
            .one()
        )
        report["before"] = dict(before)

        db_test_ids = id_set(connection, "SELECT id FROM projects WHERE is_test")
        db_legitimate_ids = id_set(connection, "SELECT id FROM projects WHERE NOT is_test")
        if db_test_ids != test_ids or db_legitimate_ids != legitimate_ids:
            raise SystemExit("Los IDs de la base no coinciden exactamente con el inventario.")

        example_row = (
            connection.execute(
                text(
                    "SELECT id::text AS id, name, created_at FROM projects "
                    "WHERE name = :name AND NOT is_test"
                ),
                {"name": EXAMPLE_PROJECT_NAME},
            )
            .mappings()
            .one_or_none()
        )
        if example_row is None or example_row["id"] not in legitimate_ids:
            raise SystemExit("No se encontró el proyecto legítimo protegido.")
        example_id = example_row["id"]
        report["example_project"] = {"id": example_id, "name": example_row["name"]}

        example_plan_ids = id_set(
            connection,
            "SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)",
            pid=example_id,
        )
        example_versions = (
            connection.execute(
                text(
                    "SELECT id::text AS id, content_hash, version_no "
                    "FROM plan_versions WHERE plan_id IN "
                    "(SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)) "
                    "ORDER BY version_no"
                ),
                {"pid": example_id},
            )
            .mappings()
            .all()
        )
        if len(example_plan_ids) != 2 or len(example_versions) != 2:
            raise SystemExit("El proyecto protegido no conserva 2 planos y 2 versiones.")
        report["example_plans"] = sorted(example_plan_ids)
        report["example_versions"] = [
            {"id": row["id"], "hash": row["content_hash"], "number": row["version_no"]}
            for row in example_versions
        ]

        example_counts = (
            connection.execute(
                text(
                    """
                SELECT
                  (SELECT count(*) FROM rooms WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS rooms,
                  (SELECT count(*) FROM walls WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS walls,
                  (SELECT count(*) FROM openings WHERE wall_id IN
                    (SELECT id FROM walls WHERE plan_version_id IN
                      (SELECT id FROM plan_versions WHERE plan_id IN
                        (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid))))) AS openings,
                  (SELECT count(*) FROM furniture_instances WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS furniture
                """
                ),
                {"pid": example_id},
            )
            .mappings()
            .one()
        )
        report["example_children_before"] = dict(example_counts)

        orphan_rows = (
            connection.execute(
                text(
                    "SELECT id::text AS id, project_id::text AS project_id, name, created_at "
                    "FROM plans pl WHERE NOT EXISTS "
                    "(SELECT 1 FROM projects p WHERE p.id = pl.project_id)"
                )
            )
            .mappings()
            .all()
        )
        if {row["id"] for row in orphan_rows} != orphan_ids:
            raise SystemExit("Los planos huérfanos no coinciden con el inventario.")
        for row in orphan_rows:
            if row["name"] not in EXAMPLE_PLAN_NAMES:
                raise SystemExit(f"Plano huérfano no reconocido: {row['name']}")
            if row["created_at"] >= example_row["created_at"]:
                raise SystemExit("Un plano huérfano es posterior al seed legítimo.")
        report["orphan_plans"] = [
            {
                **dict(row),
                "created_at": row["created_at"].isoformat(),
            }
            for row in orphan_rows
        ]

        if (
            scalar(
                connection,
                "SELECT count(*) FROM redistributions WHERE plan_version_id IN "
                "(SELECT id FROM plan_versions WHERE plan_id IN "
                "(SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))",
                pid=example_id,
            )
            != 0
        ):
            raise SystemExit("Hay redistribuciones asociadas al proyecto protegido.")

        # Create the working sets before deleting anything.
        connection.execute(
            text(
                "CREATE TEMP TABLE m1_test_projects ON COMMIT DROP AS "
                "SELECT id FROM projects WHERE is_test"
            )
        )
        connection.execute(
            text("CREATE TEMP TABLE m1_orphan_plans (id uuid PRIMARY KEY) ON COMMIT DROP")
        )
        for orphan_id in sorted(orphan_ids):
            connection.execute(
                text("INSERT INTO m1_orphan_plans (id) VALUES (CAST(:id AS uuid))"),
                {"id": orphan_id},
            )
        connection.execute(
            text(
                "CREATE TEMP TABLE m1_test_plans ON COMMIT DROP AS "
                "SELECT id FROM plans WHERE project_id IN (SELECT id FROM m1_test_projects) "
                "UNION SELECT id FROM m1_orphan_plans"
            )
        )
        connection.execute(
            text(
                "CREATE TEMP TABLE m1_test_versions ON COMMIT DROP AS "
                "SELECT id FROM plan_versions WHERE plan_id IN (SELECT id FROM m1_test_plans)"
            )
        )
        connection.execute(
            text(
                "CREATE TEMP TABLE m1_test_redistributions ON COMMIT DROP AS "
                "SELECT id FROM redistributions WHERE plan_version_id IN "
                "(SELECT id FROM m1_test_versions)"
            )
        )
        connection.execute(
            text(
                "CREATE TEMP TABLE m1_test_alternatives ON COMMIT DROP AS "
                "SELECT id FROM alternatives WHERE redistribution_id IN "
                "(SELECT id FROM m1_test_redistributions)"
            )
        )

        for name, query in {
            "redistributions": "SELECT count(*) FROM redistributions",
            "alternatives": "SELECT count(*) FROM alternatives",
            "jobs": "SELECT count(*) FROM jobs",
            "moves": "SELECT count(*) FROM alternative_moves",
        }.items():
            source = scalar(connection, query)
            covered = scalar(
                connection,
                {
                    "redistributions": "SELECT count(*) FROM m1_test_redistributions",
                    "alternatives": "SELECT count(*) FROM m1_test_alternatives",
                    "jobs": "SELECT count(*) FROM jobs WHERE ref_id IN "
                    "(SELECT id FROM m1_test_redistributions)",
                    "moves": "SELECT count(*) FROM alternative_moves WHERE alternative_id IN "
                    "(SELECT id FROM m1_test_alternatives)",
                }[name],
            )
            if source != covered:
                raise SystemExit(
                    f"Hay {name} fuera de los proyectos de prueba "
                    f"({source} total, {covered} cubiertos); se cancela."
                )

        enabled_triggers = (
            connection.execute(
                text(
                    "SELECT tgrelid::regclass::text AS table_name, tgname, tgenabled "
                    "FROM pg_trigger WHERE NOT tgisinternal "
                    "AND tgrelid IN ('plan_versions'::regclass, 'rooms'::regclass, "
                    "'walls'::regclass, 'openings'::regclass, 'furniture_instances'::regclass)"
                )
            )
            .mappings()
            .all()
        )
        if any(row["tgenabled"] != "O" for row in enabled_triggers):
            raise SystemExit("Hay triggers de inmutabilidad deshabilitados antes de empezar.")
        report["triggers_before"] = [dict(row) for row in enabled_triggers]

        connection.execute(
            text(
                "LOCK TABLE projects, plans, plan_versions, rooms, walls, openings, "
                "furniture_instances, redistributions, alternatives, alternative_moves, jobs "
                "IN ACCESS EXCLUSIVE MODE"
            )
        )
        for table in IMMUTABILITY_TABLES:
            connection.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))

        deleted: dict[str, int] = {}
        delete_statements = {
            "alternative_moves": "DELETE FROM alternative_moves WHERE alternative_id IN "
            "(SELECT id FROM m1_test_alternatives)",
            "alternatives": "DELETE FROM alternatives WHERE id IN "
            "(SELECT id FROM m1_test_alternatives)",
            "jobs": "DELETE FROM jobs WHERE ref_id IN (SELECT id FROM m1_test_redistributions)",
            "redistributions": "DELETE FROM redistributions WHERE id IN "
            "(SELECT id FROM m1_test_redistributions)",
            "furniture_instances": "DELETE FROM furniture_instances WHERE plan_version_id IN "
            "(SELECT id FROM m1_test_versions)",
            "openings": "DELETE FROM openings WHERE wall_id IN "
            "(SELECT id FROM walls WHERE plan_version_id IN (SELECT id FROM m1_test_versions)) "
            "OR room_id IN "
            "(SELECT id FROM rooms WHERE plan_version_id IN (SELECT id FROM m1_test_versions))",
            "walls": "DELETE FROM walls WHERE plan_version_id IN (SELECT id FROM m1_test_versions)",
            "rooms": "DELETE FROM rooms WHERE plan_version_id IN (SELECT id FROM m1_test_versions)",
            "version_parents": "UPDATE plan_versions SET parent_version_id = NULL "
            "WHERE id IN (SELECT id FROM m1_test_versions)",
            "plan_versions": "DELETE FROM plan_versions WHERE id IN "
            "(SELECT id FROM m1_test_versions)",
            "plans": "DELETE FROM plans WHERE id IN (SELECT id FROM m1_test_plans)",
            "projects": "DELETE FROM projects WHERE id IN (SELECT id FROM m1_test_projects)",
        }
        for name, statement in delete_statements.items():
            deleted[name] = connection.execute(text(statement)).rowcount or 0

        for table in IMMUTABILITY_TABLES:
            connection.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))

        connection.execute(text("ALTER TABLE plans DROP CONSTRAINT fk_plans_project_id_projects"))
        connection.execute(
            text(
                "ALTER TABLE plans ADD CONSTRAINT fk_plans_project_id_projects "
                "FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE NOT VALID"
            )
        )
        connection.execute(
            text("ALTER TABLE plans VALIDATE CONSTRAINT fk_plans_project_id_projects")
        )

        after = (
            connection.execute(
                text(
                    """
                SELECT count(*) AS projects,
                       count(*) FILTER (WHERE is_test) AS test_projects,
                       count(*) FILTER (WHERE NOT is_test) AS legitimate_projects,
                       (SELECT count(*) FROM plans) AS plans,
                       (SELECT count(*) FROM plan_versions) AS versions,
                       (SELECT count(*) FROM rooms) AS rooms,
                       (SELECT count(*) FROM walls) AS walls,
                       (SELECT count(*) FROM openings) AS openings,
                       (SELECT count(*) FROM furniture_instances) AS furniture,
                       (SELECT count(*) FROM redistributions) AS redistributions,
                       (SELECT count(*) FROM alternatives) AS alternatives,
                       (SELECT count(*) FROM jobs) AS jobs,
                       (SELECT count(*) FROM furniture_catalog) AS catalog
                  FROM projects
                """
                )
            )
            .mappings()
            .one()
        )
        report["after"] = dict(after)
        report["deleted"] = deleted

        if (
            after["projects"] != 1
            or after["test_projects"] != 0
            or after["legitimate_projects"] != 1
            or after["plans"] != 2
            or after["versions"] != 2
            or after["redistributions"] != 0
            or after["alternatives"] != 0
            or after["jobs"] != 0
        ):
            raise SystemExit("Conteos posteriores inesperados; rollback.")
        if dict(after)["catalog"] != before["catalog"]:
            raise SystemExit("El catálogo global cambió; rollback.")

        if (
            scalar(
                connection,
                "SELECT count(*) FROM projects WHERE id = CAST(:pid AS uuid) AND NOT is_test",
                pid=example_id,
            )
            != 1
        ):
            raise SystemExit("El proyecto protegido desapareció; rollback.")
        if (
            id_set(
                connection,
                "SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)",
                pid=example_id,
            )
            != example_plan_ids
        ):
            raise SystemExit("Los planos del proyecto protegido cambiaron; rollback.")
        example_versions_after = (
            connection.execute(
                text(
                    "SELECT id::text AS id, content_hash FROM plan_versions WHERE plan_id IN "
                    "(SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid))"
                ),
                {"pid": example_id},
            )
            .mappings()
            .all()
        )
        if {row["id"]: row["content_hash"] for row in example_versions_after} != {
            row["id"]: row["content_hash"] for row in example_versions
        }:
            raise SystemExit("Las versiones del proyecto protegido cambiaron; rollback.")
        if (
            scalar(
                connection,
                "SELECT count(*) FROM plans pl WHERE NOT EXISTS "
                "(SELECT 1 FROM projects p WHERE p.id = pl.project_id)",
            )
            != 0
        ):
            raise SystemExit("Quedan planos huérfanos; rollback.")

        fk_violations = (
            connection.execute(
                text(
                    """
                SELECT
                  (SELECT count(*) FROM plans pl WHERE NOT EXISTS
                    (SELECT 1 FROM projects p WHERE p.id = pl.project_id)) AS plans_projects,
                  (SELECT count(*) FROM plan_versions v WHERE NOT EXISTS
                    (SELECT 1 FROM plans p WHERE p.id = v.plan_id)) AS versions_plans,
                  (SELECT count(*) FROM rooms r
                    WHERE NOT EXISTS (
                      SELECT 1 FROM plan_versions v
                       WHERE v.id = r.plan_version_id
                    )) AS rooms_versions,
                  (SELECT count(*) FROM walls w
                    WHERE NOT EXISTS (
                      SELECT 1 FROM plan_versions v
                       WHERE v.id = w.plan_version_id
                    )) AS walls_versions,
                  (SELECT count(*) FROM openings o
                    WHERE NOT EXISTS (
                      SELECT 1 FROM walls w WHERE w.id = o.wall_id
                    )) AS openings_walls,
                  (SELECT count(*) FROM furniture_instances f
                    WHERE NOT EXISTS (
                      SELECT 1 FROM plan_versions v
                       WHERE v.id = f.plan_version_id
                    )) AS furniture_versions,
                  (SELECT count(*) FROM redistributions r
                    WHERE NOT EXISTS (
                      SELECT 1 FROM plan_versions v
                       WHERE v.id = r.plan_version_id
                    )) AS redistributions_versions,
                  (SELECT count(*) FROM alternatives a
                    WHERE NOT EXISTS (
                      SELECT 1 FROM redistributions r
                       WHERE r.id = a.redistribution_id
                    )) AS alternatives_redistributions,
                  (SELECT count(*) FROM jobs j
                    WHERE NOT EXISTS (
                      SELECT 1 FROM redistributions r WHERE r.id = j.ref_id
                    )) AS jobs_redistributions,
                  (SELECT count(*) FROM alternative_moves m
                    WHERE NOT EXISTS (
                      SELECT 1 FROM alternatives a WHERE a.id = m.alternative_id
                    )) AS moves_alternatives
                """
                )
            )
            .mappings()
            .one()
        )
        if any(int(value) != 0 for value in fk_violations.values()):
            raise SystemExit(f"Quedan violaciones de integridad: {dict(fk_violations)}")
        invalid_fk = scalar(
            connection,
            "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated",
        )
        if invalid_fk != 0:
            raise SystemExit("Quedan claves foráneas sin validar; rollback.")
        report["fk_violations"] = dict(fk_violations)
        report["invalid_fks"] = invalid_fk

        triggers_after = (
            connection.execute(
                text(
                    "SELECT tgrelid::regclass::text AS table_name, tgname, tgenabled "
                    "FROM pg_trigger WHERE NOT tgisinternal "
                    "AND tgrelid IN ('plan_versions'::regclass, 'rooms'::regclass, "
                    "'walls'::regclass, 'openings'::regclass, 'furniture_instances'::regclass)"
                )
            )
            .mappings()
            .all()
        )
        if any(row["tgenabled"] != "O" for row in triggers_after):
            raise SystemExit("Los triggers de inmutabilidad no quedaron habilitados; rollback.")
        report["triggers_after"] = [dict(row) for row in triggers_after]

        example_counts_after = (
            connection.execute(
                text(
                    """
                SELECT
                  (SELECT count(*) FROM rooms WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS rooms,
                  (SELECT count(*) FROM walls WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS walls,
                  (SELECT count(*) FROM openings WHERE wall_id IN
                    (SELECT id FROM walls WHERE plan_version_id IN
                      (SELECT id FROM plan_versions WHERE plan_id IN
                        (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid))))) AS openings,
                  (SELECT count(*) FROM furniture_instances WHERE plan_version_id IN
                    (SELECT id FROM plan_versions WHERE plan_id IN
                      (SELECT id FROM plans WHERE project_id = CAST(:pid AS uuid)))) AS furniture
                """
                ),
                {"pid": example_id},
            )
            .mappings()
            .one()
        )
        if dict(example_counts_after) != dict(example_counts):
            raise SystemExit("Las dependencias del proyecto protegido cambiaron; rollback.")
        report["example_children_after"] = dict(example_counts_after)

    report["finished_at"] = datetime.now(UTC).isoformat()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_name = "rehearsal-report.json" if args.rehearsal else "report.json"
    (REPORT_DIR / report_name).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
