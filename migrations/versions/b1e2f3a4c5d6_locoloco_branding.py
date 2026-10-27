"""locoloco branding

Revision ID: b1e2f3a4c5d6
Revises: 59f0a3377eb4
Create Date: 2026-10-27 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "b1e2f3a4c5d6"
down_revision: str | None = "59f0a3377eb4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE p.proname = 'spacemind_reject_mutation'
                  AND n.nspname = current_schema()
            ) THEN
                ALTER FUNCTION spacemind_reject_mutation()
                    RENAME TO locoloco_reject_mutation;
            END IF;
        END
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION locoloco_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'LoColoco plan versions are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE p.proname = 'locoloco_reject_mutation'
                  AND n.nspname = current_schema()
            ) THEN
                ALTER FUNCTION locoloco_reject_mutation()
                    RENAME TO spacemind_reject_mutation;
            END IF;
        END
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION spacemind_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'SpaceMind plan versions are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
