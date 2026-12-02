"""Housekeeping for anonymous demo clones.

The canonical example projects have ``owner_id = NULL`` and are never selected.
A clone is removed only when it has been inactive for the configured TTL and
has no queued or running job. Historical jobs and alternatives are removed
before the plans so the restrictive foreign keys remain satisfiable.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def cleanup_demo_sessions(
    session: Session,
    *,
    ttl_hours: int = 24,
    now: datetime | None = None,
) -> int:
    cutoff = (now or datetime.now(UTC)) - timedelta(hours=ttl_hours)
    project_ids: list[UUID] = list(
        session.execute(
            text(
                """
                SELECT p.id
                FROM projects p
                WHERE p.owner_id IS NOT NULL
                  AND p.updated_at < :cutoff
                  AND NOT EXISTS (
                      SELECT 1
                      FROM plans pl
                      JOIN plan_versions pv ON pv.plan_id = pl.id
                      JOIN redistributions r ON r.plan_version_id = pv.id
                      JOIN jobs j ON j.ref_id = r.id
                      WHERE pl.project_id = p.id
                        AND j.status IN ('queued', 'running')
                  )
                  AND GREATEST(
                      p.updated_at,
                      COALESCE(
                          (
                              SELECT MAX(pv.created_at)
                              FROM plans pl
                              JOIN plan_versions pv ON pv.plan_id = pl.id
                              WHERE pl.project_id = p.id
                          ),
                          p.updated_at
                      ),
                      COALESCE(
                          (
                              SELECT MAX(j.updated_at)
                              FROM plans pl
                              JOIN plan_versions pv ON pv.plan_id = pl.id
                              JOIN redistributions r ON r.plan_version_id = pv.id
                              JOIN jobs j ON j.ref_id = r.id
                              WHERE pl.project_id = p.id
                          ),
                          p.updated_at
                      )
                  ) < :cutoff
                """
            ),
            {"cutoff": cutoff},
        ).scalars()
    )
    if not project_ids:
        session.commit()
        return 0

    identifiers = {"ids": project_ids}
    session.execute(
        text(
            """
            DELETE FROM alternative_moves
            WHERE alternative_id IN (
                SELECT a.id
                FROM alternatives a
                JOIN redistributions r ON r.id = a.redistribution_id
                JOIN plan_versions pv ON pv.id = r.plan_version_id
                JOIN plans pl ON pl.id = pv.plan_id
                WHERE pl.project_id = ANY(:ids)
            )
            """
        ),
        identifiers,
    )
    session.execute(
        text(
            """
            DELETE FROM alternatives
            WHERE redistribution_id IN (
                SELECT r.id
                FROM redistributions r
                JOIN plan_versions pv ON pv.id = r.plan_version_id
                JOIN plans pl ON pl.id = pv.plan_id
                WHERE pl.project_id = ANY(:ids)
            )
            """
        ),
        identifiers,
    )
    session.execute(
        text(
            """
            DELETE FROM jobs
            WHERE ref_id IN (
                SELECT r.id
                FROM redistributions r
                JOIN plan_versions pv ON pv.id = r.plan_version_id
                JOIN plans pl ON pl.id = pv.plan_id
                WHERE pl.project_id = ANY(:ids)
            )
            """
        ),
        identifiers,
    )
    session.execute(
        text(
            """
            DELETE FROM redistributions
            WHERE plan_version_id IN (
                SELECT pv.id
                FROM plan_versions pv
                JOIN plans pl ON pl.id = pv.plan_id
                WHERE pl.project_id = ANY(:ids)
            )
            """
        ),
        identifiers,
    )
    # Version rows are protected by user immutability triggers. Disable only
    # those USER triggers inside this transaction; PostgreSQL DDL is
    # transactional, so a rollback restores them. Templates are never selected.
    protected_tables = (
        "plan_versions",
        "rooms",
        "walls",
        "openings",
        "furniture_instances",
    )
    for table in protected_tables:
        session.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
    try:
        # Children first: parent_version_id uses RESTRICT for the self FK.
        version_ids: list[UUID] = list(
            session.execute(
                text(
                    """
                    SELECT pv.id
                    FROM plan_versions pv
                    JOIN plans pl ON pl.id = pv.plan_id
                    WHERE pl.project_id = ANY(:ids)
                    ORDER BY pv.version_no DESC
                    """
                ),
                identifiers,
            ).scalars()
        )
        for version_id in version_ids:
            session.execute(
                text("DELETE FROM plan_versions WHERE id = :id"),
                {"id": version_id},
            )
    finally:
        for table in protected_tables:
            session.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
    session.execute(
        text("DELETE FROM plans WHERE project_id = ANY(:ids)"),
        identifiers,
    )
    session.execute(
        text("DELETE FROM projects WHERE id = ANY(:ids) AND owner_id IS NOT NULL"),
        identifiers,
    )
    session.commit()
    return len(project_ids)
