"""Amenazas que se vigilan en cada área (catálogo en app/catalog/amenazas.json).

Revision ID: 0016
Revises: 0015
"""
import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("areas", sa.Column("hazards", sa.JSON(), nullable=True))
    op.execute("UPDATE areas SET hazards = '[]'")


def downgrade() -> None:
    op.drop_column("areas", "hazards")
