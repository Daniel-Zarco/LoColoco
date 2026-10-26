"""canonical plan metadata

Revision ID: 672e4600b606
Revises: 1f46ee564f11
Create Date: 2026-10-26 13:51:23.330565

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "672e4600b606"
down_revision: str | None = "1f46ee564f11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plan_versions",
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("plan_versions", "metadata")
