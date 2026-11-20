"""Projets, compétences par catégorie, qualités, informations personnelles, pays du CV.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-20
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # `server_default` remplit les lignes existantes ; mode batch pour SQLite.
    with op.batch_alter_table("profiles") as batch:
        batch.add_column(sa.Column("projects", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("skill_groups", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("qualities", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("nationality", sa.String(length=100), nullable=False, server_default=""))
        batch.add_column(sa.Column("birth_date", sa.String(length=30), nullable=False, server_default=""))
        batch.add_column(sa.Column("work_permit", sa.String(length=200), nullable=False, server_default=""))
    with op.batch_alter_table("cv_versions") as batch:
        batch.add_column(sa.Column("country", sa.String(length=2), nullable=False, server_default="FR"))


def downgrade() -> None:
    with op.batch_alter_table("cv_versions") as batch:
        batch.drop_column("country")
    with op.batch_alter_table("profiles") as batch:
        for column in ("work_permit", "birth_date", "nationality", "qualities", "skill_groups", "projects"):
            batch.drop_column(column)
