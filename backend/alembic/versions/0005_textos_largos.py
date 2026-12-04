"""Método y datos del dispositivo de una observación como texto sin límite.

PostgreSQL rechazaba métodos de más de 200 caracteres (SQLite no los limita), como el del caso de Palomino.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("observations") as b:
        b.alter_column("method", type_=sa.Text(), existing_type=sa.String(200), existing_nullable=False)
        b.alter_column("device_info", type_=sa.Text(), existing_type=sa.String(300), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("observations") as b:
        b.alter_column("method", type_=sa.String(200), existing_type=sa.Text(), existing_nullable=False)
        b.alter_column("device_info", type_=sa.String(300), existing_type=sa.Text(), existing_nullable=False)
